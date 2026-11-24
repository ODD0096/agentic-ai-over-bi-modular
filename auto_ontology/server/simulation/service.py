"""The Scenario Simulation façade (spec 01 §7, §8; slices SIM-A, SIM-D, SIM-E, SIM-F).

Every calculation runs on a baseline's **frozen** engine input (``baseline.frozen_input``), never on the mutable
working plan, through the existing engines: ``scenario.preview`` for what-if, ``scenario.apply_deltas`` +
``statements.run`` for stress and sensitivity shocks (the same deltas ``sensitivity.one_way`` builds), and the Monte
Carlo engine's own sampling functions for the seeded simulation. The only thing the façade adds to the numbers is the
**reporting window**: fiscal-year flows are summed over the fiscal year's covered months only, positions are read at
the fiscal year's December, and a total the window does not fully cover is ``UNAVAILABLE`` with its reason (the
covered part is shown under its own label, never as the year). With the window set to the whole calculation window,
the façade's figures equal the engine functions' figures exactly (tests: ``test_parity_*``).

Identity and immutability (§7): ``fpa_scenario`` is the scenario; each edit is a new ``fpa_scenario_revision``
(optimistic ``expected_revision``; a conflict is 409); each recorded computation is a ``fpa_scenario_run`` with its
base, branch, adjusted-input and result hashes, engine version and seed. A run is never rewritten: when its baseline's
sources change it reads as ``STALE`` and a new revision/run is made (explicit rebase).

Authority (§12): reading needs ``fpa:read`` and a data scope; a preview or analysis ``fpa:scenario:preview``; saving
and selecting ``fpa:scenario:save``. Figures are per legal entity: a person with an entity scope sees those entities
only (no group figure); a business-unit-only scope sees no simulated figure (the engine has no BU split); group-wide
changes, sensitivity, stress and Monte Carlo (group KPIs) need a group-wide scope. Every write is one Work-ledger event.
"""

from __future__ import annotations

import logging
import platform
import threading
import time
from typing import Any

import numpy as np
import psycopg
from fastapi import HTTPException

from modules.budgeting_fpa.engine import montecarlo as MC
from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import data, settings
from auto_ontology.server.fpa import scope as sc

from . import baseline as BL
from . import drivers as DR
from . import flags, store

log = logging.getLogger(__name__)

SIM_KINDS = {
    "BASE": "base",
    "CONSERVATIVE": "downside",
    "STRETCH": "upside",
    "CUSTOM": "custom",
}
MODES = {
    "WHAT_IF": "preview",
    "STRESS": "stress",
    "SENSITIVITY": "sensitivity",
    "TWO_WAY": "two_way",
    "MONTE_CARLO": "montecarlo",
}
MAX_COMPARE = 6
MAX_SYNC_SECONDS = 90.0  # a synchronous run may not hold an API worker longer than this
TENANT_ITERATIONS_PER_HOUR = 60_000
STATEMENT_LINES = (
    "revenue",
    "cogs",
    "personnel",
    "other_opex",
    "ebitda",
    "depreciation",
    "interest",
    "tax",
    "net_profit",
    "cash",
    "ar",
    "inventory",
    "ppe",
    "ap",
    "debt",
    "facility",
    "equity",
    "cfo",
    "capex",
    "cfi",
    "cff",
    "closing_cash",
)
KPI_DEFS = (  # key, label, registered metric, engine line, basis, unit
    ("revenue", "Revenue", "revenue", "revenue", "flow", "currency"),
    ("ebitda", "EBITDA", "ebitda", "ebitda", "flow", "currency"),
    ("ebitda_margin_pct", "EBITDA margin", "ebitda_margin", None, "ratio", "percent"),
    ("net_profit", "Net profit", "net_profit", "net_profit", "flow", "currency"),
    ("capex", "Capital expenditure (cash flow)", None, "capex", "flow", "currency"),
    ("cfo", "Operating cash flow", None, "cfo", "flow", "currency"),
    ("closing_cash", "Closing cash", "cash", "closing_cash", "stock", "currency"),
    ("debt", "Term debt", None, "debt", "stock", "currency"),
    ("facility", "Facility drawn", None, "facility", "stock", "currency"),
    (
        "min_closing_cash",
        "Lowest month-end cash",
        None,
        "closing_cash",
        "min",
        "currency",
    ),
)
ANALYSIS_KPIS = ("revenue", "ebitda", "net_profit", "closing_cash", "min_closing_cash")

_mc_lock = threading.Semaphore(2)
_tenant_busy: dict[str, threading.Lock] = {}
_tenant_busy_guard = threading.Lock()
_stale_memo: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_STALE_TTL = 30.0


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def require_enabled() -> None:
    if not flags.enabled():
        raise _err(
            503,
            "NOT_ENABLED",
            "Scenario simulation is switched off (FF_SIMULATION_V1=0). The legacy "
            "scenario services stay available.",
        )


# ----------------------------------------------------------------------------------------------- access


def scope(tenant_id: str, user_id: str, perm: str = "fpa:read") -> sc.Scope:
    require_enabled()
    return sc.require(tenant_id, user_id, perm)


def allowed_entities(tenant_id: str, s: sc.Scope) -> set[str] | None:
    """None = the whole group; else the legal entities the person sees in full. A business-unit-only scope has none:
    the engine works per legal entity, so it sees no simulated figure (never a widened or guessed split)."""
    if s.all:
        return None
    ents = set(s.allowed_entities(data.hierarchy(tenant_id)))
    if not ents:
        raise _err(
            403,
            "SCOPE_GRANULARITY",
            "Simulated statements are per legal entity; your FP&A scope is business "
            "units only. Ask your administrator for an entity scope to see simulated figures.",
        )
    return ents


def _need_group(s: sc.Scope, what: str) -> None:
    if not s.all:
        raise _err(
            403,
            "GROUP_SCOPE_REQUIRED",
            f"{what} reports group figures and needs a group-wide FP&A scope.",
        )


def _ccy(tenant_id: str) -> str:
    return sc.tenant_of(tenant_id).reporting_currency


# ----------------------------------------------------------------------------------------------- idempotency


def _replay(
    tenant_id: str, key: str, op: str, request_hash: str
) -> dict[str, Any] | None:
    if not key or len(key) < 8 or len(key) > 120:
        raise _err(
            422,
            "IDEMPOTENCY_KEY_REQUIRED",
            "Give an idempotency_key of 8 to 120 characters.",
        )
    r = store.q(
        "SELECT * FROM fpa_simulation_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )
    if not r:
        return None
    if r["operation"] != op or r["request_hash"] != request_hash:
        raise _err(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This idempotency key was used for a different request: nothing was "
            "written.",
        )
    return {**r["response"], "replayed": True}


def _remember(
    cur: Any,
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    actor: str,
    response: dict[str, Any],
) -> None:
    cur.execute(
        "INSERT INTO fpa_simulation_request (tenant_id, idempotency_key, request_hash, operation, actor, "
        "response) VALUES (%s,%s,%s,%s,%s,%s)",
        (tenant_id, key, request_hash, op, actor, store.j(response)),
    )


def _once(
    tenant_id: str, key: str, op: str, request_hash: str, fn: Any
) -> dict[str, Any]:
    """Run ``fn(cur)`` once per idempotency key: a replay returns the first response; a concurrent duplicate that
    loses the race gets the winner's response."""
    hit = _replay(tenant_id, key, op, request_hash)
    if hit:
        return hit
    try:
        return fn()
    except psycopg.errors.UniqueViolation:
        hit = _replay(tenant_id, key, op, request_hash)
        if hit:
            return hit
        raise


# ----------------------------------------------------------------------------------------------- figures


def _window_label(row: dict[str, Any]) -> str:
    cov = row["periods_reported_covered"]
    if not cov:
        return "no month covered"
    lab = f"{BL.month_label(cov[0])}–{BL.month_label(cov[-1])}"
    if row["coverage"] == "COMPLETE":
        return f"FY{row['fiscal_year']} ({lab})"
    return f"{lab} ({len(cov)} of 12 months of FY{row['fiscal_year']})"


def _kpi_value(
    lines: S.Lines, key: str, line: str | None, basis: str, window: list[str]
) -> float | None:
    if not window:
        return None
    if basis == "flow":
        return float(sum(lines[line][p] or 0.0 for p in window))
    if basis == "stock":
        return lines[line][window[-1]]
    if basis == "min":
        return min(lines[line][p] for p in window)
    rev = sum(lines["revenue"][p] or 0.0 for p in window)
    return (
        None
        if abs(rev) < 1e-12
        else sum(lines["ebitda"][p] or 0.0 for p in window) / rev * 100.0
    )


def kpi_rows(
    base: S.Lines,
    adj: S.Lines | None,
    row: dict[str, Any],
    metric_versions: dict[str, Any],
) -> list[dict]:
    """FY KPI rows for a baseline (and a scenario): the full-year value only when every FY month is covered; the
    covered months' value always, under its own label."""
    window = list(row["periods_reported_covered"])
    complete = row["coverage"] == "COMPLETE"
    label = _window_label(row)
    out = []
    for key, name, metric, line, basis, unit in KPI_DEFS:
        b = _kpi_value(base, key, line, basis, window)
        a = _kpi_value(adj, key, line, basis, window) if adj is not None else None
        fy_ok = complete or basis == "min"
        reason = (
            None
            if fy_ok
            else (
                f"FY{row['fiscal_year']} is covered through {BL.month_label(window[-1])} only "
                f"({', '.join(BL.month_label(p) for p in row['missing_reported'])} missing): the full-year "
                + ("total" if basis in ("flow", "ratio") else "December position")
                + " is not computed."
            )
            if window
            else ("No FY month is covered.")
        )
        r = {
            "kpi": key,
            "label": name,
            "metric_ref": metric,
            "metric_version": metric_versions.get(metric) if metric else None,
            "engine_line": line,
            "basis": basis,
            "unit": unit,
            "status": "AVAILABLE" if fy_ok and window else "UNAVAILABLE",
            "reason": reason,
            "window_label": label
            if basis != "stock"
            else f"at {BL.month_label(window[-1])}"
            if window
            else label,
            "baseline": {"fy": b if fy_ok else None, "covered": b},
        }
        if adj is not None:
            r["scenario"] = {"fy": a if fy_ok else None, "covered": a}
            d = None if a is None or b is None else a - b
            r["delta"] = {"fy": d if fy_ok else None, "covered": d}
        out.append(r)
    return out


def _statements(
    base: S.Lines, adj: S.Lines | None, periods: list[str]
) -> list[dict[str, Any]]:
    out = []
    for ln in STATEMENT_LINES:
        sec = (
            "pl"
            if ln in S.PL_LINES + S.PL_SUBTOTALS
            else ("bs" if ln in S.BS_LINES else "cf")
        )
        r = {"line": ln, "section": sec, "baseline": {p: base[ln][p] for p in periods}}
        if adj is not None:
            r["scenario"] = {p: adj[ln][p] for p in periods}
        out.append(r)
    return out


def _entity_floor(
    inp: S.ModelInput, lines: S.Lines, eid: str, periods: list[str]
) -> dict[str, Any]:
    floor = inp.policies.floor_for(eid)
    worst = min(periods, key=lambda p: (lines["closing_cash"][p], p))
    gap = lines["closing_cash"][worst] - floor
    return {
        "status": "BREACH" if gap < -S.TOLERANCE else "PASS",
        "worst_period": worst,
        "value": lines["closing_cash"][worst],
        "limit": floor,
        "headroom": gap,
    }


def _constraints_public(cons: dict[str, Any]) -> dict[str, Any]:
    return {
        cid: {
            k: c.get(k)
            for k in (
                "status",
                "worst_period",
                "worst_entity",
                "value",
                "limit",
                "headroom",
                "basis",
                "note",
                "months_short",
            )
        }
        for cid, c in cons.items()
    }


def shape(
    pv: dict[str, Any],
    row: dict[str, Any],
    inp: S.ModelInput,
    adj_inp: S.ModelInput,
    metric_versions: dict[str, Any],
) -> dict[str, Any]:
    """The stored result of a what-if: group and per-entity KPI rows and statements over the reported months, checks,
    constraints. Projected per reader on every read (``project``)."""
    window = list(row["periods_reported_covered"])
    calc = list(inp.periods)
    ents = {}
    for e in pv["adjusted"]["entities"]:
        b, a = pv["baseline"]["entities"][e], pv["adjusted"]["entities"][e]
        ents[e] = {
            "kpis": kpi_rows(b, a, row, metric_versions),
            "statements": _statements(b, a, window),
            "cash_floor": {
                "baseline": _entity_floor(inp, b, e, calc),
                "scenario": _entity_floor(adj_inp, a, e, calc),
            },
        }
    changes = pv["changed_drivers"]
    return {
        "group": {
            "kpis": kpi_rows(
                pv["baseline"]["group"], pv["adjusted"]["group"], row, metric_versions
            ),
            "statements": _statements(
                pv["baseline"]["group"], pv["adjusted"]["group"], window
            ),
        },
        "entities": ents,
        "checks": [
            {k: c.get(k) for k in ("control_id", "status", "max_abs_diff", "tolerance")}
            for c in pv["checks"]
        ],
        "constraints": _constraints_public(pv["constraints"]),
        "constraint_window": f"{BL.month_label(calc[0])}–{BL.month_label(calc[-1])} (the calculation window)",
        "engine_valid": all(c["status"] == "PASS" for c in pv["checks"]),
        "constraint_feasible": SC.is_feasible(pv["constraints"]),
        "changed_drivers": changes[:400],
        "changed_drivers_total": len(changes),
        "dependency_path": pv["dependency_path"],
        "changed_lines": pv["changed_lines"],
        "warnings": pv.get("warnings") or [],
    }


def project(result: dict[str, Any], allowed: set[str] | None) -> dict[str, Any]:
    """A stored result as the reader may see it: everything for a group-wide scope; their entities only (no group
    figure, no group constraint, no other entity's changed driver) for an entity scope."""
    if allowed is None:
        return {**result, "scope": "group"}
    return {
        **result,
        "scope": "entities",
        "group": None,
        "entities": {
            e: v for e, v in (result.get("entities") or {}).items() if e in allowed
        },
        "constraints": None,
        "constraint_feasible": None,
        "constraints_note": "Group constraints (facility, leverage, group cash) need a group-wide scope.",
        "changed_drivers": [
            c
            for c in result.get("changed_drivers") or []
            if c.get("entity_id") in allowed
        ],
    }


def run_status(row: dict[str, Any], engine_valid: bool) -> str:
    if row["status"] == "BLOCKED":
        return "BLOCKED"
    if not engine_valid:
        return "BLOCKED"
    return "VALIDATED" if row["status"] == "VALIDATED" else "QUALIFIED"


# ----------------------------------------------------------------------------------------------- baseline + revision


def _baseline_for(
    tenant_id: str, baseline_id: str
) -> tuple[dict[str, Any], S.ModelInput]:
    row = BL.get_row(tenant_id, baseline_id)
    return row, BL.frozen_input(row)


def baseline_stale(tenant_id: str, row: dict[str, Any]) -> dict[str, Any]:
    key = (tenant_id, row["id"])
    now = time.monotonic()
    hit = _stale_memo.get(key)
    if hit and now - hit[0] < _STALE_TTL:
        return hit[1]
    out = BL.staleness(tenant_id, row)
    _stale_memo[key] = (now, out)
    return out


def clear_memo() -> None:
    _stale_memo.clear()


def _scenario(tenant_id: str, sid: str) -> dict[str, Any]:
    x = store.q(
        "SELECT * FROM fpa_scenario WHERE tenant_id=%s AND id=%s",
        (tenant_id, sid),
        one=True,
    )
    if not x or not x.get("baseline_id"):
        raise _err(404, "NOT_FOUND", "No such simulation scenario.")
    return x


def _revision(tenant_id: str, sid: str, rev: int | None) -> dict[str, Any]:
    x = _scenario(tenant_id, sid)
    n = rev or x["current_revision"]
    r = store.q(
        "SELECT * FROM fpa_scenario_revision WHERE tenant_id=%s AND scenario_id=%s AND revision=%s",
        (tenant_id, sid, n),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", f"No revision {n} of {sid}.")
    return {**r, "scenario": x}


def _check_revision_scope(r: dict[str, Any], allowed: set[str] | None) -> None:
    """A revision is readable by an entity-scoped person only when every one of its changes is inside their scope."""
    if allowed is None:
        return
    if r["group_wide"] or any(
        (a.get("entity_id") not in allowed) for a in r["assumptions"]
    ):
        raise _err(404, "NOT_FOUND", "No such simulation scenario.")


def _adjusted(inp: S.ModelInput, deltas: list[dict[str, Any]]) -> S.ModelInput:
    try:
        return SC.apply_deltas(inp, deltas)
    except S.EngineInputError as exc:
        raise _err(
            422, getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT", str(exc)
        ) from exc


def _preview(inp: S.ModelInput, deltas: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        return SC.preview(inp, deltas, base_result=S.run(inp))
    except S.EngineInputError as exc:
        raise _err(
            422, getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT", str(exc)
        ) from exc


def _payload(
    row: dict[str, Any],
    pv: dict[str, Any],
    shaped: dict[str, Any],
    allowed: set[str] | None,
    *,
    scenario_id: str | None = None,
    revision: int | None = None,
    run_id: str | None = None,
    branch_hash: str | None = None,
    stale: dict[str, Any] | None = None,
) -> dict[str, Any]:
    st = run_status(row, shaped["engine_valid"])
    if stale and stale.get("stale"):
        st = "STALE"
    return {
        "scenario_id": scenario_id,
        "revision": revision,
        "run_id": run_id,
        "status": st,
        "value_class": "SIMULATION",
        "baseline_ref": row["id"],
        "baseline_status": row["status"],
        "baseline_label": BL.BRIDGE_LABEL
        if row["basis"] == "QUALIFIED_PLANNING_BRIDGE"
        else "Released outlook",
        "actuals_label": f"Actual through {BL.month_label(row['actuals_cutoff'])}",
        "base_hash": pv["base_hash"],
        "branch_hash": branch_hash,
        "adjusted_input_hash": pv["adjusted_input_hash"],
        "result_hash": pv["result_hash"],
        "engine_version": pv["engine_version"],
        "periods": row["periods_reported"],
        "periods_covered": row["periods_reported_covered"],
        "periods_calculated": row["periods_calculated"],
        "coverage": row["coverage"],
        "window_label": _window_label(row),
        "currency": row["reporting_currency"],
        "amount_unit": "currency_units",
        "limitations": row["limitations"],
        "stale": stale or {"stale": False},
        "result": project(shaped, allowed),
        "is_official_forecast": False,
        "is_approved_target": False,
    }


def preview(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """A what-if computed and shown, never stored (no run row; spec §8.2)."""
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    allowed = allowed_entities(tenant_id, s)
    if body.get("scenario_id"):
        rv = _revision(tenant_id, body["scenario_id"], body.get("revision"))
        _check_revision_scope(rv, allowed)
        row, inp = _baseline_for(tenant_id, rv["baseline_id"])
        base_deltas = list(rv["deltas"])
    else:
        row, inp = _baseline_for(tenant_id, body.get("baseline_id") or "")
        base_deltas = []
    start = _adjusted(inp, base_deltas)
    extra, _norm, _gw = DR.compile_adjustments(
        tenant_id, s, start, body.get("assumptions") or [], allowed, _ccy(tenant_id)
    )
    deltas = base_deltas + extra
    pv = _preview(inp, deltas)
    shaped = shape(
        pv,
        row,
        inp,
        _adjusted(inp, deltas),
        (row["versions"] or {}).get("metrics") or {},
    )
    return _payload(
        row,
        pv,
        shaped,
        allowed,
        scenario_id=body.get("scenario_id"),
        revision=body.get("revision"),
        branch_hash=SC.ScenarioBranch(
            row["base_hash"], tuple(SC.as_delta(d) for d in deltas)
        ).branch_hash,
    )


def _revision_hash(
    sid: str,
    n: int,
    baseline_id: str,
    branch_hash: str,
    assumptions: list[dict[str, Any]],
) -> str:
    return S.hash_obj(
        {
            "scenario": sid,
            "revision": n,
            "baseline": baseline_id,
            "branch_hash": branch_hash,
            "assumptions": assumptions,
        }
    )


def _check_baseline_for_write(
    tenant_id: str, row: dict[str, Any], expected: str | None
) -> None:
    if row["status"] == "BLOCKED":
        raise _err(
            409,
            "BASELINE_BLOCKED",
            "This baseline is blocked: "
            + "; ".join(b["message"] for b in row["blockers"]),
            baseline_id=row["id"],
        )
    if expected is not None and expected != row["base_hash"]:
        raise _err(
            409,
            "BASELINE_MISMATCH",
            "The baseline is not the one you previewed on: reload it.",
            baseline_id=row["id"],
        )
    st = baseline_stale(tenant_id, row)
    if st["stale"]:
        raise _err(
            409,
            "BASELINE_STALE",
            f"The baseline's sources changed ({st['reason']}): resolve a new baseline "
            "and start from it.",
            baseline_id=row["id"],
        )


def create_scenario(
    tenant_id: str, user_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    s = scope(tenant_id, user_id, "fpa:scenario:save")
    allowed = allowed_entities(tenant_id, s)
    name = str(body.get("display_name") or "").strip()
    if not 3 <= len(name) <= 80:
        raise _err(422, "MISSING_INPUT", "A display name of 3 to 80 characters.")
    kind = str(body.get("scenario_kind") or "").upper()
    if kind not in SIM_KINDS:
        raise _err(
            422, "MISSING_INPUT", f"scenario_kind is one of {', '.join(SIM_KINDS)}."
        )
    rationale = str(body.get("rationale") or "").strip()
    if len(rationale) < 10:
        raise _err(
            422,
            "MISSING_INPUT",
            "Give a rationale of at least 10 characters (why this scenario).",
        )
    project_id = body.get("project_id") or None
    if project_id:
        _project_visible(tenant_id, user_id, project_id)
    row, inp = _baseline_for(tenant_id, body.get("baseline_id") or "")
    key = str(body.get("idempotency_key") or "")
    req = S.hash_obj(
        {
            k: body.get(k)
            for k in (
                "project_id",
                "baseline_id",
                "display_name",
                "scenario_kind",
                "assumptions",
                "rationale",
                "expected_baseline_hash",
            )
        }
    )

    def go() -> dict[str, Any]:
        _check_baseline_for_write(tenant_id, row, body.get("expected_baseline_hash"))
        deltas, norm, gw = DR.compile_adjustments(
            tenant_id, s, inp, body.get("assumptions") or [], allowed, _ccy(tenant_id)
        )
        pv = _preview(inp, deltas)
        branch = SC.ScenarioBranch(
            base_hash=row["base_hash"],
            deltas=tuple(SC.as_delta(d) for d in deltas),
            name=name,
        )
        with store.tx() as cur:
            sid = store.next_id(cur, tenant_id, "fpa_scenario", "sc")
            cur.execute(
                "INSERT INTO fpa_scenario (tenant_id, id, name, kind, base_plan_id, base_hash, deltas, branch_hash, "
                "status, owner, note, project_id, baseline_id, sim_kind, current_revision) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,'saved',%s,%s,%s,%s,%s,1)",
                (
                    tenant_id,
                    sid,
                    name,
                    SIM_KINDS[kind],
                    row["source_plan_id"],
                    row["base_hash"],
                    store.j(deltas),
                    branch.branch_hash,
                    user_id,
                    rationale[:1000],
                    project_id,
                    row["id"],
                    kind,
                ),
            )
            rh = _revision_hash(sid, 1, row["id"], branch.branch_hash, norm)
            cur.execute(
                "INSERT INTO fpa_scenario_revision (tenant_id, scenario_id, revision, baseline_id, base_hash, deltas, "
                "assumptions, branch_hash, revision_hash, parent_revision, rebased_from_baseline, group_wide, "
                "rationale, author) VALUES (%s,%s,1,%s,%s,%s,%s,%s,%s,NULL,NULL,%s,%s,%s)",
                (
                    tenant_id,
                    sid,
                    row["id"],
                    row["base_hash"],
                    store.j(deltas),
                    store.j(norm),
                    branch.branch_hash,
                    rh,
                    gw,
                    rationale,
                    user_id,
                ),
            )
            ev = store.event(
                cur,
                tenant_id,
                "simulation_scenario_created",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"sim-scenario:{sid}",
                origin_service="simulation",
                reason=rationale[:300],
                payload={
                    "scenario": sid,
                    "revision": 1,
                    "kind": kind,
                    "baseline": row["id"],
                    "base_hash": row["base_hash"],
                    "branch_hash": branch.branch_hash,
                    "revision_hash": rh,
                    "group_wide": gw,
                    "project": project_id,
                    "adjustments": len(norm),
                },
                idempotency_key=key,
            )
            resp = {
                "scenario_id": sid,
                "revision": 1,
                "branch_hash": branch.branch_hash,
                "revision_hash": rh,
                "baseline_id": row["id"],
                "event_id": ev["id"],
                "result_hash": pv["result_hash"],
                "group_wide": gw,
            }
            _remember(cur, tenant_id, key, "create_scenario", req, user_id, resp)
        return resp

    return _once(tenant_id, key, "create_scenario", req, go)


def create_revision(
    tenant_id: str, user_id: str, sid: str, body: dict[str, Any]
) -> dict[str, Any]:
    """A new immutable revision (edit or explicit rebase). ``expected_revision`` must be the current one (409)."""
    s = scope(tenant_id, user_id, "fpa:scenario:save")
    allowed = allowed_entities(tenant_id, s)
    cur_rev = _revision(tenant_id, sid, None)
    _check_revision_scope(cur_rev, allowed)
    rationale = str(body.get("rationale") or "").strip()
    if len(rationale) < 10:
        raise _err(
            422,
            "MISSING_INPUT",
            "Give a rationale of at least 10 characters (what changed and why).",
        )
    if "expected_revision" not in body:
        raise _err(
            422,
            "MISSING_INPUT",
            "expected_revision is required (optimistic concurrency).",
        )
    new_bid = body.get("baseline_id") or cur_rev["baseline_id"]
    rebase = new_bid != cur_rev["baseline_id"]
    if rebase and not body.get("confirm_rebase"):
        raise _err(
            422,
            "REBASE_NOT_CONFIRMED",
            "A new baseline makes a rebased revision: review the rebase preview and "
            "send confirm_rebase=true.",
        )
    row, inp = _baseline_for(tenant_id, new_bid)
    assumptions = body.get("assumptions")
    if assumptions is None:
        assumptions = [
            {k: a.get(k) for k in DR._KEYS if a.get(k) is not None}  # noqa: SLF001
            for a in cur_rev["assumptions"]
        ]
    key = str(body.get("idempotency_key") or "")
    req = S.hash_obj(
        {
            "sid": sid,
            **{
                k: body.get(k)
                for k in (
                    "assumptions",
                    "rationale",
                    "expected_revision",
                    "baseline_id",
                    "confirm_rebase",
                )
            },
        }
    )

    def go() -> dict[str, Any]:
        _check_baseline_for_write(tenant_id, row, body.get("expected_baseline_hash"))
        deltas, norm, gw = DR.compile_adjustments(
            tenant_id, s, inp, assumptions, allowed, _ccy(tenant_id)
        )
        pv = _preview(inp, deltas)
        branch = SC.ScenarioBranch(
            base_hash=row["base_hash"],
            deltas=tuple(SC.as_delta(d) for d in deltas),
            name=cur_rev["scenario"]["name"],
        )
        with store.tx() as cur:
            x = store.row(
                cur.execute(
                    "SELECT * FROM fpa_scenario WHERE tenant_id=%s AND id=%s FOR UPDATE",
                    (tenant_id, sid),
                ).fetchone()
            )
            if int(body["expected_revision"]) != x["current_revision"]:
                raise _err(
                    409,
                    "REVISION_CONFLICT",
                    f"{sid} is at revision {x['current_revision']}, not "
                    f"{body['expected_revision']}: reload it. Nothing was written.",
                    current_revision=x["current_revision"],
                )
            n = x["current_revision"] + 1
            rh = _revision_hash(sid, n, row["id"], branch.branch_hash, norm)
            cur.execute(
                "INSERT INTO fpa_scenario_revision (tenant_id, scenario_id, revision, baseline_id, base_hash, deltas, "
                "assumptions, branch_hash, revision_hash, parent_revision, rebased_from_baseline, group_wide, "
                "rationale, author) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    sid,
                    n,
                    row["id"],
                    row["base_hash"],
                    store.j(deltas),
                    store.j(norm),
                    branch.branch_hash,
                    rh,
                    n - 1,
                    cur_rev["baseline_id"] if rebase else None,
                    gw,
                    rationale,
                    user_id,
                ),
            )
            cur.execute(
                "UPDATE fpa_scenario SET current_revision=%s, version=version+1, deltas=%s, branch_hash=%s, "
                "base_hash=%s, baseline_id=%s, base_plan_id=%s WHERE tenant_id=%s AND id=%s",
                (
                    n,
                    store.j(deltas),
                    branch.branch_hash,
                    row["base_hash"],
                    row["id"],
                    row["source_plan_id"],
                    tenant_id,
                    sid,
                ),
            )
            ev = store.event(
                cur,
                tenant_id,
                "simulation_revision_created",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"sim-scenario:{sid}",
                origin_service="simulation",
                reason=rationale[:300],
                before_state=f"r{n - 1}",
                after_state=f"r{n}",
                payload={
                    "scenario": sid,
                    "revision": n,
                    "baseline": row["id"],
                    "rebase": rebase,
                    "rebased_from": cur_rev["baseline_id"] if rebase else None,
                    "branch_hash": branch.branch_hash,
                    "revision_hash": rh,
                    "group_wide": gw,
                    "project": x.get("project_id"),
                },
                idempotency_key=key,
            )
            resp = {
                "scenario_id": sid,
                "revision": n,
                "branch_hash": branch.branch_hash,
                "revision_hash": rh,
                "baseline_id": row["id"],
                "rebase": rebase,
                "event_id": ev["id"],
                "result_hash": pv["result_hash"],
            }
            _remember(cur, tenant_id, key, f"revision:{sid}", req, user_id, resp)
        return resp

    return _once(tenant_id, key, f"revision:{sid}", req, go)


def rebase_preview(
    tenant_id: str, user_id: str, sid: str, body: dict[str, Any]
) -> dict[str, Any]:
    """The same assumptions on another baseline, side by side with the current revision (SIM-08). Nothing written."""
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    allowed = allowed_entities(tenant_id, s)
    rv = _revision(tenant_id, sid, body.get("revision"))
    _check_revision_scope(rv, allowed)
    old_row, old_inp = _baseline_for(tenant_id, rv["baseline_id"])
    new_row, new_inp = _baseline_for(tenant_id, body.get("baseline_id") or "")
    old_pv = _preview(old_inp, list(rv["deltas"]))
    assumptions = [
        {k: a.get(k) for k in DR._KEYS if a.get(k) is not None}
        for a in rv["assumptions"]
    ]  # noqa: SLF001
    deltas, _n, _g = DR.compile_adjustments(
        tenant_id, s, new_inp, assumptions, allowed, _ccy(tenant_id)
    )
    new_pv = _preview(new_inp, deltas)
    mv = (new_row["versions"] or {}).get("metrics") or {}
    old_s = shape(old_pv, old_row, old_inp, _adjusted(old_inp, list(rv["deltas"])), mv)
    new_s = shape(new_pv, new_row, new_inp, _adjusted(new_inp, deltas), mv)
    return {
        "scenario_id": sid,
        "revision": rv["revision"],
        "old_baseline": BL.get(tenant_id, old_row["id"]),
        "new_baseline": BL.get(tenant_id, new_row["id"]),
        "old": project(old_s, allowed),
        "new": project(new_s, allowed),
        "old_result_hash": old_pv["result_hash"],
        "new_result_hash": new_pv["result_hash"],
        "stale_old": baseline_stale(tenant_id, old_row),
        "next": "Send a new revision with baseline_id and confirm_rebase=true to keep it; the old revision and "
        "its runs stay as they are.",
        "is_official_forecast": False,
    }


# ----------------------------------------------------------------------------------------------- runs


def _run_insert(
    cur: Any,
    tenant_id: str,
    user_id: str,
    *,
    scenario_id: str | None,
    revision: int | None,
    row: dict[str, Any],
    mode: str,
    status: str,
    input_hash: str,
    result_hash: str,
    branch_hash: str | None,
    config: dict[str, Any],
    summary: dict[str, Any],
    result: dict[str, Any],
    key: str,
    req: str,
    seed: int | None = None,
    error_code: str | None = None,
    project_id: str | None = None,
    versions: dict[str, Any] | None = None,
) -> str:
    rid = store.next_id(cur, tenant_id, "fpa_scenario_run", "run")
    cur.execute(
        "INSERT INTO fpa_scenario_run (tenant_id, id, scenario_id, kind, input_hash, result_hash, engine_version, "
        "config, summary, result, created_by, revision, baseline_id, mode, run_status, base_hash, branch_hash, seed, "
        "idempotency_key, request_hash, error_code, source_fingerprint, versions, project_id) VALUES "
        "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            tenant_id,
            rid,
            scenario_id,
            MODES[mode],
            input_hash,
            result_hash,
            S.ENGINE_VERSION,
            store.j(config),
            store.j(summary),
            store.j(result),
            user_id,
            revision,
            row["id"],
            mode,
            status,
            row["base_hash"],
            branch_hash,
            seed,
            key,
            req,
            error_code,
            row["source_fingerprint"],
            store.j(versions or {}),
            project_id,
        ),
    )
    store.event(
        cur,
        tenant_id,
        "simulation_run_recorded"
        if status not in ("FAILED", "BLOCKED")
        else "simulation_run_failed",
        actor_type="human",
        actor_id=user_id,
        correlation_id=f"sim-scenario:{scenario_id}"
        if scenario_id
        else f"sim-baseline:{row['id']}",
        origin_service="simulation",
        after_state=status,
        payload={
            "run": rid,
            "mode": mode,
            "scenario": scenario_id,
            "revision": revision,
            "baseline": row["id"],
            "base_hash": row["base_hash"],
            "branch_hash": branch_hash,
            "input_hash": input_hash,
            "result_hash": result_hash,
            "status": status,
            "seed": seed,
            "error": error_code,
            "project": project_id,
        },
        source_versions={
            "source_fingerprint": row["source_fingerprint"],
            "engine": S.ENGINE_VERSION,
        },
        idempotency_key=key,
    )
    return rid


def _env_versions() -> dict[str, Any]:
    return {
        "engine": S.ENGINE_VERSION,
        "numpy": np.__version__,
        "python": platform.python_version(),
        "rng": "numpy PCG64",
        "reproducibility": "same seed, configuration, input and versions → same hash",
    }


def record_run(
    tenant_id: str, user_id: str, sid: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Record one computation of a revision (WHAT_IF here; the analyses have their own endpoints)."""
    mode = str(body.get("mode") or "WHAT_IF").upper()
    if mode != "WHAT_IF":
        raise _err(
            422,
            "WRONG_ENDPOINT",
            "Use /sensitivity, /stress or /monte-carlo with scenario_id for analyses.",
        )
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    allowed = allowed_entities(tenant_id, s)
    rv = _revision(tenant_id, sid, body.get("revision"))
    _check_revision_scope(rv, allowed)
    row = BL.get_row(tenant_id, rv["baseline_id"])
    key = str(body.get("idempotency_key") or "")
    req = S.hash_obj({"sid": sid, "revision": rv["revision"], "mode": mode})

    def go() -> dict[str, Any]:
        stale = baseline_stale(tenant_id, row)
        inp = BL.frozen_input(row)
        if rv["base_hash"] != row["base_hash"]:
            raise _err(
                409,
                "BASELINE_INTEGRITY",
                "The revision's base hash is not its baseline's.",
            )
        pv = _preview(inp, list(rv["deltas"]))
        mv = (row["versions"] or {}).get("metrics") or {}
        shaped = shape(pv, row, inp, _adjusted(inp, list(rv["deltas"])), mv)
        status = run_status(row, shaped["engine_valid"])
        summary = {
            "status": status,
            "engine_valid": shaped["engine_valid"],
            "constraint_feasible": shaped["constraint_feasible"],
            "kpis": {
                r["kpi"]: {
                    "fy": r["scenario"]["fy"],
                    "covered": r["scenario"]["covered"],
                    "delta_covered": r["delta"]["covered"],
                }
                for r in shaped["group"]["kpis"]
            },
            "window": _window_label(row),
            "prob_cash_floor_breach": None,
        }
        with store.tx() as cur:
            rid = _run_insert(
                cur,
                tenant_id,
                user_id,
                scenario_id=sid,
                revision=rv["revision"],
                row=row,
                mode=mode,
                status=status,
                input_hash=pv["adjusted_input_hash"],
                result_hash=pv["result_hash"],
                branch_hash=rv["branch_hash"],
                config={"deltas": rv["deltas"]},
                summary=summary,
                result=shaped,
                key=key,
                req=req,
                project_id=rv["scenario"].get("project_id"),
                versions={
                    **_env_versions(),
                    "baseline_fingerprint": row["source_fingerprint"],
                },
            )
            resp = {"run_id": rid, "status": status, "result_hash": pv["result_hash"]}
            _remember(cur, tenant_id, key, f"run:{sid}", req, user_id, resp)
        return {**resp, "stale_at_run": stale}

    out = _once(tenant_id, key, f"run:{sid}", req, go)
    return {
        **get_run(tenant_id, user_id, out["run_id"]),
        "replayed": bool(out.get("replayed")),
    }


def _run_row(tenant_id: str, run_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_scenario_run WHERE tenant_id=%s AND id=%s AND baseline_id IS NOT NULL",
        (tenant_id, run_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such simulation run.")
    return r


def _run_stale(
    tenant_id: str, r: dict[str, Any], row: dict[str, Any]
) -> dict[str, Any]:
    st = baseline_stale(tenant_id, row)
    if st["stale"]:
        return st
    if r["engine_version"] != S.ENGINE_VERSION:
        return {
            "stale": True,
            "reason": f"engine {r['engine_version']} → {S.ENGINE_VERSION}",
        }
    return {"stale": False, "reason": None}


def get_run(tenant_id: str, user_id: str, run_id: str) -> dict[str, Any]:
    s = scope(tenant_id, user_id)
    allowed = allowed_entities(tenant_id, s)
    r = _run_row(tenant_id, run_id)
    if r["scenario_id"]:
        rv = _revision(tenant_id, r["scenario_id"], r["revision"])
        _check_revision_scope(rv, allowed)
    if r["mode"] != "WHAT_IF" and allowed is not None:
        raise _err(404, "NOT_FOUND", "No such simulation run.")
    row = BL.get_row(tenant_id, r["baseline_id"])
    stale = _run_stale(tenant_id, r, row)
    result = project(r["result"], allowed) if r["mode"] == "WHAT_IF" else r["result"]
    return {
        "run_id": r["id"],
        "scenario_id": r["scenario_id"],
        "revision": r["revision"],
        "mode": r["mode"],
        "status": "STALE"
        if stale["stale"] and r["run_status"] not in ("FAILED", "BLOCKED")
        else r["run_status"],
        "recorded_status": r["run_status"],
        "stale": stale,
        "value_class": "SIMULATION",
        "baseline_ref": r["baseline_id"],
        "base_hash": r["base_hash"],
        "branch_hash": r["branch_hash"],
        "adjusted_input_hash": r["input_hash"],
        "result_hash": r["result_hash"],
        "engine_version": r["engine_version"],
        "seed": r["seed"],
        "config": r["config"],
        "summary": r["summary"],
        "periods": row["periods_reported"],
        "periods_covered": row["periods_reported_covered"],
        "coverage": row["coverage"],
        "window_label": _window_label(row),
        "currency": row["reporting_currency"],
        "amount_unit": "currency_units",
        "limitations": row["limitations"],
        "result": result,
        "created_by": r["created_by"],
        "created_at": r["created_at"],
        "is_official_forecast": False,
        "is_approved_target": False,
    }


def run_evidence(tenant_id: str, user_id: str, run_id: str) -> dict[str, Any]:
    """SIM-07 Evidence & Lineage: inputs, versions, hashes, actor and the ledger events of a run."""
    run = get_run(tenant_id, user_id, run_id)
    r = _run_row(tenant_id, run_id)
    row = BL.get(tenant_id, r["baseline_id"])
    rev = None
    if r["scenario_id"]:
        rv = _revision(tenant_id, r["scenario_id"], r["revision"])
        rev = {
            k: rv[k]
            for k in (
                "scenario_id",
                "revision",
                "baseline_id",
                "base_hash",
                "branch_hash",
                "revision_hash",
                "assumptions",
                "rationale",
                "author",
                "created_at",
                "rebased_from_baseline",
                "group_wide",
            )
        }
    events = store.q(
        "SELECT id, event_type, actor_type, actor_id, occurred_at, hash, payload FROM work_event "
        "WHERE tenant_id=%s AND payload->>'run'=%s ORDER BY id",
        (tenant_id, run_id),
    )
    return {
        "run": {
            k: run[k]
            for k in (
                "run_id",
                "mode",
                "status",
                "stale",
                "base_hash",
                "branch_hash",
                "adjusted_input_hash",
                "result_hash",
                "engine_version",
                "seed",
                "created_by",
                "created_at",
            )
        },
        "baseline": {
            k: row[k]
            for k in (
                "id",
                "status",
                "basis",
                "label",
                "actuals_label",
                "coverage",
                "source_plan_id",
                "source_plan_status",
                "source_fingerprint",
                "base_hash",
                "versions",
                "refs",
                "limitations",
                "checks",
                "periods_calculated",
                "periods_reported_covered",
                "missing_reported",
            )
        },
        "revision": rev,
        "versions": r.get("versions") or {},
        "ledger_events": events,
        "lineage": {
            "data_product": "finance.actuals (candidate, not certified)",
            "ontology": "unknown: no versioned ontology link is recorded for simulation runs yet",
        },
        "is_official_forecast": False,
    }


# ----------------------------------------------------------------------------------------------- compare


def compare(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Scenarios side by side on the SAME baseline, keyed by scenario id and revision (never by name)."""
    s = scope(tenant_id, user_id, "fpa:read")
    allowed = allowed_entities(tenant_id, s)
    items = body.get("items") or []
    if not items or len(items) > MAX_COMPARE:
        raise _err(
            422, "MISSING_INPUT", f"Compare 1 to {MAX_COMPARE} scenario revisions."
        )
    revs = []
    for it in items:
        rv = _revision(tenant_id, str(it.get("scenario_id") or ""), it.get("revision"))
        _check_revision_scope(rv, allowed)
        revs.append(rv)
    bases = sorted({rv["baseline_id"] for rv in revs})
    want = body.get("baseline_id") or bases[0]
    if bases != [want]:
        raise _err(
            409,
            "NOT_COMPARABLE",
            "These revisions are on different baselines: rebase them onto one baseline "
            "first.",
            baselines={
                rv["scenario_id"] + f"@r{rv['revision']}": rv["baseline_id"]
                for rv in revs
            },
        )
    row, inp = _baseline_for(tenant_id, want)
    mv = (row["versions"] or {}).get("metrics") or {}
    stale = baseline_stale(tenant_id, row)
    entity = body.get("entity_id")
    if entity and allowed is not None and entity not in allowed:
        raise _err(403, "SCOPE_DENIED", f"{entity} is outside your FP&A data scope.")
    if not entity and allowed is not None:
        entity = sorted(allowed)[0]
    base_res = S.run(inp)
    lines_base = base_res.group if not entity else base_res.entities[entity]
    columns = [
        {
            "key": f"baseline:{row['id']}",
            "label": "Baseline",
            "kind": "BASELINE",
            "scenario_id": None,
            "revision": None,
            "result_hash": S.result_hash(base_res),
            "engine_valid": base_res.ok,
            "constraint_feasible": SC.is_feasible(
                SC.evaluate_constraints(inp, base_res)
            )
            if not entity
            else None,
            "kpis": kpi_rows(lines_base, None, row, mv),
        }
    ]
    for rv in revs:
        pv = _preview(inp, list(rv["deltas"]))
        adj = (
            pv["adjusted"]["group"]
            if not entity
            else pv["adjusted"]["entities"][entity]
        )
        x = rv["scenario"]
        breaches = [
            cid for cid, c in pv["constraints"].items() if c["status"] == "BREACH"
        ]
        columns.append(
            {
                "key": f"{rv['scenario_id']}@r{rv['revision']}",
                "label": f"{x['name']} · r{rv['revision']}",
                "kind": x.get("sim_kind"),
                "scenario_id": rv["scenario_id"],
                "revision": rv["revision"],
                "result_hash": pv["result_hash"],
                "branch_hash": rv["branch_hash"],
                "engine_valid": all(c["status"] == "PASS" for c in pv["checks"]),
                "constraint_feasible": SC.is_feasible(pv["constraints"])
                if not entity
                else None,
                "breaches": breaches if not entity else None,
                "kpis": kpi_rows(lines_base, adj, row, mv),
                "status": "STALE"
                if stale["stale"]
                else run_status(row, all(c["status"] == "PASS" for c in pv["checks"])),
            }
        )
    return {
        "baseline": BL.get(tenant_id, row["id"]),
        "entity_id": entity,
        "scope": "group" if not entity else "entity",
        "columns": columns,
        "window_label": _window_label(row),
        "stale": stale,
        "currency": row["reporting_currency"],
        "value_class": "SIMULATION",
        "ranking": None,
        "ranking_note": "Scenarios are compared, not ranked: the highest EBITDA is not by itself the best choice.",
        "is_official_forecast": False,
    }


# ----------------------------------------------------------------------------------------------- analyses


def _analysis_input(
    tenant_id: str, s: sc.Scope, body: dict[str, Any]
) -> tuple[dict[str, Any], S.ModelInput, dict[str, Any] | None]:
    allowed = allowed_entities(tenant_id, s)
    if body.get("scenario_id"):
        rv = _revision(tenant_id, body["scenario_id"], body.get("revision"))
        _check_revision_scope(rv, allowed)
        row, inp = _baseline_for(tenant_id, rv["baseline_id"])
        return row, _adjusted(inp, list(rv["deltas"])), rv
    row, inp = _baseline_for(tenant_id, body.get("baseline_id") or "")
    return row, inp, None


def _window(row: dict[str, Any], inp: S.ModelInput, which: str | None) -> list[str]:
    return (
        list(inp.periods)
        if which == "CALCULATION"
        else list(row["periods_reported_covered"])
    )


def _kpis_of(
    lines: S.Lines, keys: list[str], window: list[str]
) -> dict[str, float | None]:
    d = {k: (ln, b) for k, _n, _m, ln, b, _u in KPI_DEFS}
    return {k: _kpi_value(lines, k, d[k][0], d[k][1], window) for k in keys}


def _bound_ids(inp: S.ModelInput, ids: list[str]) -> list[str]:
    for d in ids:
        if d not in DR.ENGINE_DRIVERS or not SC.driver_entities(inp, d):
            raise _err(
                422,
                "UNBOUND",
                f"{d} has no engine binding in this baseline: it cannot be shocked.",
                driver_ref=d,
            )
    return ids


def _analysis_record(
    tenant_id: str,
    user_id: str,
    mode: str,
    row: dict[str, Any],
    rv: dict[str, Any] | None,
    inp: S.ModelInput,
    out: dict[str, Any],
    config: dict[str, Any],
    key: str,
    req: str,
    seed: int | None = None,
    summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with store.tx() as cur:
        rid = _run_insert(
            cur,
            tenant_id,
            user_id,
            scenario_id=rv["scenario_id"] if rv else None,
            revision=rv["revision"] if rv else None,
            row=row,
            mode=mode,
            status=run_status(row, True),
            input_hash=S.input_hash(inp),
            result_hash=out["result_hash"],
            branch_hash=rv["branch_hash"] if rv else None,
            config=config,
            summary=summary or {},
            result=out,
            key=key,
            req=req,
            seed=seed,
            project_id=(rv or {}).get("scenario", {}).get("project_id"),
            versions={
                **_env_versions(),
                "baseline_fingerprint": row["source_fingerprint"],
            },
        )
        resp = {"run_id": rid, "result_hash": out["result_hash"]}
        _remember(cur, tenant_id, key, f"analysis:{mode}", req, user_id, resp)
    return resp


def one_way(
    inp: S.ModelInput,
    driver_ids: list[str],
    pct: float,
    kpis: list[str],
    window: list[str],
    period_from: str,
) -> dict[str, Any]:
    """One-way shocks exactly as ``sensitivity.one_way`` builds them (±pct % on every entity with the driver, from
    period_from), with the KPIs read over ``window``."""
    base = S.run(inp)
    base_k = _kpis_of(base.group, kpis, window)
    rows = []
    for d in dict.fromkeys(driver_ids):
        sides = {}
        for side, sign in (("low", -1.0), ("high", 1.0)):
            shocked = SC.apply_deltas(
                inp,
                [
                    SC.Delta(
                        driver_id=d,
                        period_from=period_from,
                        pct_change=sign * pct,
                        reason=f"one-way sensitivity {sign * pct:+g} %",
                    )
                ],
            )
            sides[side] = _kpis_of(
                S.run(shocked, compute_hash=False).group, kpis, window
            )
        imp = {}
        for k in kpis:
            lo, hi, b = sides["low"][k], sides["high"][k], base_k[k]
            imp[k] = {
                "base": b,
                "low": lo,
                "high": hi,
                "impact_low": None if lo is None or b is None else lo - b,
                "impact_high": None if hi is None or b is None else hi - b,
                "swing": None if lo is None or hi is None else abs(hi - lo),
            }
        rows.append(
            {"driver_id": d, "pct": pct, "period_from": period_from, "kpis": imp}
        )
    rows.sort(key=lambda r: (-(r["kpis"][kpis[0]]["swing"] or 0.0), r["driver_id"]))
    out = {
        "kind": "one_way",
        "pct": pct,
        "period_from": period_from,
        "kpis": kpis,
        "sort_kpi": kpis[0],
        "base": base_k,
        "rows": rows,
        "base_hash": base.input_hash,
        "engine_version": S.ENGINE_VERSION,
        "is_official": False,
    }
    out["result_hash"] = S.hash_obj(
        {k: v for k, v in out.items() if k != "result_hash"}
    )
    return out


def sensitivity(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    _need_group(s, "A sensitivity")
    row, inp, rv = _analysis_input(tenant_id, s, body)
    cfg = settings.model(tenant_id).scenarios
    kind = str(body.get("kind") or "ONE_WAY").upper()
    window = _window(row, inp, body.get("window"))
    start = body.get("period_from") or (window[0] if window else inp.periods[0])
    if start not in inp.periods or start <= inp.cutoff:
        raise _err(
            422,
            "OUT_OF_HORIZON",
            f"period_from {start} is not an open month of the calculation window.",
        )
    key = str(body.get("idempotency_key") or "")
    if kind == "ONE_WAY":
        ids = _bound_ids(inp, list(body.get("driver_refs") or []))
        if not 1 <= len(ids) <= 12:
            raise _err(422, "MISSING_INPUT", "One to twelve bound drivers.")
        pct = float(body.get("pct") or cfg.sensitivity_pct)
        if not 0 < pct <= 50:
            raise _err(422, "OUT_OF_RANGE", "pct is in (0, 50].")
        kpis = list(body.get("kpis") or ["ebitda", "closing_cash", "revenue"])
        if any(k not in ANALYSIS_KPIS for k in kpis):
            raise _err(
                422, "UNKNOWN_KPI", f"kpis are among {', '.join(ANALYSIS_KPIS)}."
            )
        cfgd = {
            "kind": kind,
            "drivers": ids,
            "pct": pct,
            "kpis": kpis,
            "period_from": start,
            "window": window,
        }
        req = S.hash_obj(
            {"base": row["base_hash"], "rv": rv and rv["revision_hash"], **cfgd}
        )

        def go() -> dict[str, Any]:
            out = one_way(inp, ids, pct, kpis, window, start)
            out["window_label"] = (
                _window_label(row)
                if window == row["periods_reported_covered"]
                else "the calculation window"
            )
            return _analysis_record(
                tenant_id,
                user_id,
                "SENSITIVITY",
                row,
                rv,
                inp,
                out,
                cfgd,
                key,
                req,
                summary={"rows": len(out["rows"]), "sort_kpi": out["sort_kpi"]},
            )
    elif kind == "TWO_WAY":
        d1, d2 = str(body.get("driver_1") or ""), str(body.get("driver_2") or "")
        _bound_ids(inp, [d1, d2])
        if d1 == d2:
            raise _err(422, "MISSING_INPUT", "Two different drivers.")
        s1, s2 = list(body.get("steps_1") or []), list(body.get("steps_2") or [])
        if not s1 or not s2 or len(s1) > 11 or len(s2) > 11:
            raise _err(
                422,
                "GRID_TOO_LARGE",
                "1 to 11 steps per driver (at most an 11 × 11 grid).",
            )
        for v in s1 + s2:
            DR._finite(v, "step")  # noqa: SLF001
        mode = body.get("mode") or "pct_change"
        if mode not in ("pct_change", "abs_change"):
            raise _err(422, "MISSING_INPUT", "mode is pct_change or abs_change.")
        kpi = body.get("kpi") or "ebitda"
        if kpi not in ANALYSIS_KPIS:
            raise _err(422, "UNKNOWN_KPI", f"kpi is one of {', '.join(ANALYSIS_KPIS)}.")
        cfgd = {
            "kind": kind,
            "driver_1": d1,
            "driver_2": d2,
            "steps_1": s1,
            "steps_2": s2,
            "mode": mode,
            "kpi": kpi,
            "period_from": start,
            "window": window,
        }
        req = S.hash_obj(
            {"base": row["base_hash"], "rv": rv and rv["revision_hash"], **cfgd}
        )

        def go() -> dict[str, Any]:
            base = S.run(inp)
            bv = _kpis_of(base.group, [kpi], window)[kpi]
            grid = []
            for a in s1:
                line = []
                for b in s2:
                    ds = [
                        SC.Delta(
                            driver_id=d,
                            period_from=start,
                            reason="two-way sensitivity",
                            **{mode: float(v)},
                        )
                        for d, v in ((d1, a), (d2, b))
                        if float(v) != 0.0
                    ]
                    res = (
                        S.run(SC.apply_deltas(inp, ds), compute_hash=False)
                        if ds
                        else base
                    )
                    line.append(_kpis_of(res.group, [kpi], window)[kpi])
                grid.append(line)
            # interaction: the grid corner against the sum of the two one-driver moves (non-additivity, §6.5)
            inter = None
            if 0.0 in [float(x) for x in s1] and 0.0 in [float(x) for x in s2]:
                i0, j0 = (
                    [float(x) for x in s1].index(0.0),
                    [float(x) for x in s2].index(0.0),
                )
                inter = [
                    [
                        None
                        if v is None or bv is None
                        else v - grid[i0][j] - grid[i][j0] + bv
                        for j, v in enumerate(rw)
                    ]
                    for i, rw in enumerate(grid)
                ]
            out = {
                "kind": "two_way",
                "driver_1": d1,
                "driver_2": d2,
                "steps_1": [float(x) for x in s1],
                "steps_2": [float(x) for x in s2],
                "mode": mode,
                "kpi": kpi,
                "period_from": start,
                "base": bv,
                "grid": grid,
                "delta_grid": [
                    [None if v is None or bv is None else v - bv for v in rw]
                    for rw in grid
                ],
                "interaction": inter,
                "interaction_note": "interaction = grid − the two single-driver moves; non-zero where the "
                "drivers share a formula (e.g. price × volume)"
                if inter
                else "include a 0 step for both drivers to see the interaction term",
                "base_hash": base.input_hash,
                "engine_version": S.ENGINE_VERSION,
                "is_official": False,
            }
            out["result_hash"] = S.hash_obj(
                {k: v for k, v in out.items() if k != "result_hash"}
            )
            out["window_label"] = _window_label(row)
            return _analysis_record(
                tenant_id,
                user_id,
                "TWO_WAY",
                row,
                rv,
                inp,
                out,
                cfgd,
                key,
                req,
                summary={"kpi": kpi, "cells": len(s1) * len(s2)},
            )
    else:
        raise _err(422, "MISSING_INPUT", "kind is ONE_WAY or TWO_WAY.")
    out = _once(
        tenant_id,
        key,
        f"analysis:{'SENSITIVITY' if kind == 'ONE_WAY' else 'TWO_WAY'}",
        req,
        go,
    )
    return {
        **get_run(tenant_id, user_id, out["run_id"]),
        "replayed": bool(out.get("replayed")),
    }


def stress(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Named adverse cases, each a set of adjustments applied together on the scenario (or baseline): KPIs, change
    against it, constraints and feasibility per case (compositional previews, §6.1)."""
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    _need_group(s, "A stress test")
    row, inp, rv = _analysis_input(tenant_id, s, body)
    shocks = body.get("shocks") or []
    if not 1 <= len(shocks) <= 8:
        raise _err(422, "MISSING_INPUT", "One to eight named shocks.")
    window = _window(row, inp, body.get("window"))
    compiled = []
    for sh in shocks:
        name = str(sh.get("name") or "").strip()
        if not 3 <= len(name) <= 80:
            raise _err(
                422, "MISSING_INPUT", "Each shock needs a name of 3 to 80 characters."
            )
        ds, norm, _gw = DR.compile_adjustments(
            tenant_id, s, inp, sh.get("adjustments") or [], None, _ccy(tenant_id)
        )
        compiled.append((name, ds, norm))
    key = str(body.get("idempotency_key") or "")
    cfgd = {
        "shocks": [{"name": n, "adjustments": a} for n, _d, a in compiled],
        "window": window,
    }
    req = S.hash_obj(
        {"base": row["base_hash"], "rv": rv and rv["revision_hash"], **cfgd}
    )

    def go() -> dict[str, Any]:
        base = S.run(inp)
        bk = _kpis_of(base.group, list(ANALYSIS_KPIS), window)
        res = []
        for i, (name, ds, _n) in enumerate(compiled):
            sinp = SC.apply_deltas(inp, ds)
            sr = S.run(sinp)
            cons = SC.evaluate_constraints(sinp, sr)
            k = _kpis_of(sr.group, list(ANALYSIS_KPIS), window)
            res.append(
                {
                    "index": i,
                    "name": name,
                    "deltas": ds,
                    "kpis": k,
                    "delta_vs_base": {
                        x: None if k[x] is None or bk[x] is None else k[x] - bk[x]
                        for x in k
                    },
                    "constraints": {c: v["status"] for c, v in cons.items()},
                    "worst": {
                        c: {"period": v.get("worst_period"), "value": v.get("value")}
                        for c, v in cons.items()
                        if v["status"] == "BREACH"
                    },
                    "constraint_feasible": SC.is_feasible(cons),
                    "engine_valid": sr.ok,
                    "input_hash": sr.input_hash,
                }
            )
        out = {
            "kind": "stress",
            "kpis": list(ANALYSIS_KPIS),
            "base": bk,
            "results": res,
            "base_hash": base.input_hash,
            "engine_version": S.ENGINE_VERSION,
            "is_official": False,
            "window_label": _window_label(row),
        }
        out["result_hash"] = S.hash_obj(
            {k: v for k, v in out.items() if k != "result_hash"}
        )
        return _analysis_record(
            tenant_id,
            user_id,
            "STRESS",
            row,
            rv,
            inp,
            out,
            cfgd,
            key,
            req,
            summary={
                "shocks": len(res),
                "infeasible": sum(not r["constraint_feasible"] for r in res),
            },
        )

    out = _once(tenant_id, key, "analysis:STRESS", req, go)
    return {
        **get_run(tenant_id, user_id, out["run_id"]),
        "replayed": bool(out.get("replayed")),
    }


def mc_window(
    inp: S.ModelInput,
    dists: dict[str, Any],
    corr: Any,
    iterations: int,
    seed: int,
    kpis: list[str],
    window: list[str],
) -> dict[str, Any]:
    """The Monte Carlo engine's own sampling (validation, Gaussian copula, marginals, PCG64) and per-iteration engine
    runs, with the KPIs read over ``window``. With ``window`` = the calculation window and the engine's KPI
    definitions the figures equal ``montecarlo.monte_carlo`` (test_parity_monte_carlo)."""
    names = list(dists)
    specs = {d: MC._check_dist(d, dists[d], inp) for d in names}  # noqa: SLF001
    matrix, corr_order = MC._corr_matrix(corr, names)  # noqa: SLF001
    factor, method = (
        (np.eye(len(names)), "independent")
        if matrix is None
        else MC.correlation_factor(matrix, names)
    )
    rng = np.random.Generator(np.random.PCG64(seed))
    z = rng.standard_normal((iterations, len(names))) @ factor.T
    samples = {d: MC._marginal(specs[d], z[:, j]) for j, d in enumerate(names)}  # noqa: SLF001
    floors = {e.entity_id: inp.policies.floor_for(e.entity_id) for e in inp.entities}
    values = {k: np.empty(iterations) for k in kpis}
    breaches = np.zeros(iterations, dtype=bool)
    breaches_w = np.zeros(iterations, dtype=bool)
    for i in range(iterations):
        deltas = []
        for d in names:
            spec, x = specs[d], float(samples[d][i])
            change = (
                {"pct_change": x}
                if spec["applies"] == "pct_change"
                else {"new_value": x}
            )
            deltas.append(
                SC.Delta(
                    driver_id=d,
                    entity_id=spec["entity_id"],
                    period_from=spec["period_from"],
                    reason="monte carlo",
                    **change,
                )
            )
        result = S.run(SC.apply_deltas(inp, deltas), compute_hash=False)
        kv = _kpis_of(result.group, kpis, window)
        for k in kpis:
            values[k][i] = kv[k]
        breaches[i] = any(
            result.entities[e]["closing_cash"][p] < floors[e] - 0.01
            for e in floors
            for p in result.periods
        )
        breaches_w[i] = any(
            result.entities[e]["closing_cash"][p] < floors[e] - 0.01
            for e in floors
            for p in window
        )
    checkpoints = sorted({n for n in MC.CHECKPOINTS if n < iterations} | {iterations})
    stats = {k: MC._stats(values[k]) for k in kpis}  # noqa: SLF001
    out = {
        "kind": "monte_carlo",
        "seed": seed,
        "iterations": iterations,
        "rng": "numpy PCG64",
        "config": {
            "dists": {d: specs[d] for d in names},
            "corr": matrix,
            "corr_order": corr_order,
            "corr_factor": method,
            "kpis": list(kpis),
            "window": window,
        },
        "kpis": stats,
        "prob_cash_floor_breach": float(breaches.mean()),
        "breach_count": int(breaches.sum()),
        "prob_cash_floor_breach_window": float(breaches_w.mean()),
        "convergence": {
            "sem": {k: stats[k]["sem"] for k in kpis},
            "relative_sem": {k: stats[k]["relative_sem"] for k in kpis},
            "running_mean": {
                k: [
                    {"n": n, "mean": float(np.mean(values[k][:n]))} for n in checkpoints
                ]
                for k in kpis
            },
        },
        "base_hash": S.input_hash(inp),
        "engine_version": S.ENGINE_VERSION,
        "is_official": False,
        "interpretation": "P5/P50/P95 are percentiles of the simulated outcomes under these assumed distributions, "
        "not confidence intervals for the real outcome and not a calibrated probability forecast.",
    }
    out["result_hash"] = S.hash_obj(
        {k: v for k, v in out.items() if k != "result_hash"}
    )
    return out


def _tenant_lock(tenant_id: str) -> threading.Lock:
    with _tenant_busy_guard:
        return _tenant_busy.setdefault(tenant_id, threading.Lock())


def _used_iterations(tenant_id: str) -> int:
    r = store.q(
        "SELECT coalesce(sum((config->>'iterations')::int), 0) AS n FROM fpa_scenario_run WHERE tenant_id=%s "
        "AND mode='MONTE_CARLO' AND created_at > now() - interval '1 hour'",
        (tenant_id,),
        one=True,
    )
    return int(r["n"])


def monte_carlo(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """A seeded, bounded, synchronous Monte Carlo run (no worker queue in this release: bounded by the Admin
    iteration cap, a runtime estimate, one run per organisation at a time, two platform-wide, and an hourly
    per-organisation iteration budget; an over-budget request is refused, never queued silently)."""
    s = scope(tenant_id, user_id, "fpa:scenario:preview")
    _need_group(s, "A Monte Carlo run")
    row, inp, rv = _analysis_input(tenant_id, s, body)
    cfg = settings.model(tenant_id).scenarios
    iterations = body.get("iterations")
    if (
        isinstance(iterations, bool)
        or not isinstance(iterations, int)
        or iterations < 1
    ):
        raise _err(422, "MISSING_INPUT", "iterations is a positive integer.")
    cap = min(cfg.max_monte_carlo_iterations, MC.MAX_ITERATIONS)
    if iterations > cap:
        raise _err(
            422,
            "ITERATION_CAP",
            f"At most {cap} iterations (Admin setting, engine cap "
            f"{MC.MAX_ITERATIONS}).",
            max_iterations=cap,
        )
    seed = body.get("seed", cfg.default_seed)
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise _err(
            422,
            "MISSING_INPUT",
            "seed is a non-negative integer (required for replay).",
        )
    dists = body.get("distributions") or {}
    if not dists or len(dists) > 8:
        raise _err(
            422,
            "MISSING_INPUT",
            "One to eight driver distributions, each set by a person.",
        )
    _bound_ids(inp, list(dists))
    bad = [
        d
        for d, v in dists.items()
        if (v or {}).get("kind") not in cfg.allowed_distributions
    ]
    if bad:
        raise _err(
            422,
            "DISTRIBUTION_NOT_ALLOWED",
            f"Distribution kind not allowed for: {', '.join(bad)}.",
        )
    for d, v in dists.items():
        if (v or {}).get("applies", "pct_change") == "pct_change":
            for p in ("mean", "low", "high", "mode"):
                if p in v and not (-100.0 < float(v[p]) <= 200.0):
                    raise _err(
                        422,
                        "OUT_OF_RANGE",
                        f"{d}: a percent change of {v[p]} is outside (-100, 200].",
                    )
    window = _window(row, inp, body.get("window"))
    kpis = list(body.get("kpis") or ["ebitda", "closing_cash", "min_closing_cash"])
    if any(k not in ANALYSIS_KPIS for k in kpis):
        raise _err(422, "UNKNOWN_KPI", f"kpis are among {', '.join(ANALYSIS_KPIS)}.")
    corr = body.get("correlation")
    try:  # validate before any budget is spent: a bad matrix is refused with the method's reason (SIM-24)
        if corr is not None:
            matrix, _order = MC._corr_matrix(corr, list(dists))  # noqa: SLF001
            if matrix is not None:
                MC.correlation_factor(matrix, list(dists))
        for d in dists:
            MC._check_dist(d, dists[d], inp)  # noqa: SLF001
    except S.EngineInputError as exc:
        raise _err(422, "INVALID_DISTRIBUTION", str(exc)) from exc
    key = str(body.get("idempotency_key") or "")
    cfgd = {
        "distributions": dists,
        "correlation": corr,
        "iterations": iterations,
        "seed": seed,
        "kpis": kpis,
        "window": window,
    }
    req = S.hash_obj(
        {"base": row["base_hash"], "rv": rv and rv["revision_hash"], **cfgd}
    )
    hit = _replay(tenant_id, key, "analysis:MONTE_CARLO", req)
    if hit:
        return {**get_run(tenant_id, user_id, hit["run_id"]), "replayed": True}
    used = _used_iterations(tenant_id)
    if used + iterations > TENANT_ITERATIONS_PER_HOUR:
        raise _err(
            429,
            "QUOTA_EXCEEDED",
            f"This organisation ran {used} Monte Carlo iterations in the last hour; the "
            f"budget is {TENANT_ITERATIONS_PER_HOUR}. Try fewer iterations or later.",
            used=used,
        )
    t0 = time.perf_counter()
    S.run(inp, compute_hash=False)
    per = max(time.perf_counter() - t0, 1e-4)
    if per * iterations > MAX_SYNC_SECONDS:
        raise _err(
            422,
            "ITERATION_BUDGET",
            f"About {per * iterations:.0f} s for {iterations} iterations exceeds the "
            f"{MAX_SYNC_SECONDS:.0f} s budget of a synchronous run.",
            max_iterations=int(MAX_SYNC_SECONDS / per),
        )
    lock = _tenant_lock(tenant_id)
    if not lock.acquire(blocking=False):
        raise _err(
            429,
            "BUSY",
            "A Monte Carlo run of your organisation is already running: try again when it ends.",
        )
    try:
        if not _mc_lock.acquire(timeout=1.0):
            raise _err(
                429, "BUSY", "The simulation capacity is in use: try again in a minute."
            )
        try:

            def go() -> dict[str, Any]:
                try:
                    out = mc_window(inp, dists, corr, iterations, seed, kpis, window)
                except S.EngineInputError as exc:
                    raise _err(422, "INVALID_DISTRIBUTION", str(exc)) from exc
                out["window_label"] = _window_label(row)
                return _analysis_record(
                    tenant_id,
                    user_id,
                    "MONTE_CARLO",
                    row,
                    rv,
                    inp,
                    out,
                    cfgd,
                    key,
                    req,
                    seed=seed,
                    summary={
                        "prob_cash_floor_breach": out["prob_cash_floor_breach"],
                        "breach_count": out["breach_count"],
                        "iterations": iterations,
                        "seed": seed,
                    },
                )

            out = _once(tenant_id, key, "analysis:MONTE_CARLO", req, go)
        finally:
            _mc_lock.release()
    finally:
        lock.release()
    return {
        **get_run(tenant_id, user_id, out["run_id"]),
        "replayed": bool(out.get("replayed")),
    }


# ----------------------------------------------------------------------------------------------- lists, selection


def _project_visible(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    p, _procs = ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001
    return p


def list_scenarios(
    tenant_id: str,
    user_id: str,
    project_id: str | None = None,
    baseline_id: str | None = None,
) -> dict[str, Any]:
    s = scope(tenant_id, user_id)
    allowed = allowed_entities(tenant_id, s)
    if project_id:
        _project_visible(tenant_id, user_id, project_id)
    where, args = (
        ["tenant_id=%s", "baseline_id IS NOT NULL", "status <> 'withdrawn'"],
        [tenant_id],
    )
    if project_id:
        where.append("project_id=%s")
        args.append(project_id)
    if baseline_id:
        where.append("baseline_id=%s")
        args.append(baseline_id)
    rows = store.q(
        f"SELECT * FROM fpa_scenario WHERE {' AND '.join(where)} ORDER BY created_at",
        args,
    )  # noqa: S608
    out = []
    for x in rows:
        rv = store.q(
            "SELECT * FROM fpa_scenario_revision WHERE tenant_id=%s AND scenario_id=%s AND revision=%s",
            (tenant_id, x["id"], x["current_revision"]),
            one=True,
        )
        try:
            _check_revision_scope(rv, allowed)
        except HTTPException:
            continue
        row = BL.get_row(tenant_id, rv["baseline_id"])
        stale = baseline_stale(tenant_id, row)
        run = store.q(
            "SELECT id, run_status, result_hash, summary, created_at FROM fpa_scenario_run WHERE tenant_id=%s "
            "AND scenario_id=%s AND revision=%s AND mode='WHAT_IF' ORDER BY created_at DESC LIMIT 1",
            (tenant_id, x["id"], x["current_revision"]),
            one=True,
        )
        sel = store.q(
            "SELECT id, project_id, revision, selected_by, selected_at FROM fpa_scenario_selection "
            "WHERE tenant_id=%s AND scenario_id=%s AND status='CANDIDATE' ORDER BY selected_at DESC LIMIT 1",
            (tenant_id, x["id"]),
            one=True,
        )
        summary = (run or {}).get("summary") if allowed is None else None
        out.append(
            {
                "scenario_id": x["id"],
                "display_name": x["name"],
                "scenario_kind": x.get("sim_kind"),
                "revision": x["current_revision"],
                "baseline_id": rv["baseline_id"],
                "owner": x["owner"],
                "project_id": x.get("project_id"),
                "assumptions": rv["assumptions"],
                "rationale": rv["rationale"],
                "branch_hash": rv["branch_hash"],
                "created_at": x["created_at"],
                "latest_run": {
                    **{k: v for k, v in (run or {}).items() if k != "summary"},
                    "summary": summary,
                    "status": "STALE"
                    if run and stale["stale"]
                    else (run or {}).get("run_status"),
                }
                if run
                else None,
                "stale": stale,
                "selection": sel,
                "value_class": "SIMULATION",
            }
        )
    return {"scenarios": out, "is_official_forecast": False}


def select_for_target(
    tenant_id: str, user_id: str, sid: str, body: dict[str, Any]
) -> dict[str, Any]:
    """A person marks a DRAFT scenario revision as the candidate behind a target proposal in a project. It is a
    reference, never an approval: the target gate decides, in Work, with its own controls."""
    s = scope(tenant_id, user_id, "fpa:scenario:save")
    _need_group(s, "Selecting a scenario for a group target")
    project_id = str(body.get("project_id") or "")
    if not project_id:
        raise _err(422, "MISSING_INPUT", "project_id is required.")
    _project_visible(tenant_id, user_id, project_id)
    rationale = str(body.get("rationale") or "").strip()
    if len(rationale) < 10:
        raise _err(
            422,
            "MISSING_INPUT",
            "Give a rationale of at least 10 characters (why this scenario).",
        )
    rv = _revision(tenant_id, sid, body.get("revision"))
    r = _run_row(tenant_id, str(body.get("run_id") or ""))
    if (
        r["scenario_id"] != sid
        or r["revision"] != rv["revision"]
        or r["mode"] != "WHAT_IF"
    ):
        raise _err(
            422,
            "RUN_MISMATCH",
            "The run is not a what-if run of this scenario revision.",
        )
    if r["run_status"] in ("BLOCKED", "FAILED"):
        raise _err(
            409,
            "RUN_NOT_USABLE",
            f"The run is {r['run_status']}: it cannot back a target proposal.",
        )
    row = BL.get_row(tenant_id, r["baseline_id"])
    if _run_stale(tenant_id, r, row)["stale"]:
        raise _err(
            409,
            "STALE",
            "The run is stale: rebase the scenario and run it again before selecting it.",
        )
    key = str(body.get("idempotency_key") or "")
    req = S.hash_obj(
        {
            "sid": sid,
            "rev": rv["revision"],
            "run": r["id"],
            "project": project_id,
            "rationale": rationale,
            "target": body.get("target_proposal_ref"),
        }
    )

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            selid = store.next_id(cur, tenant_id, "fpa_scenario_selection", "sel")
            cur.execute(
                "INSERT INTO fpa_scenario_selection (tenant_id, id, project_id, scenario_id, revision, run_id, "
                "result_hash, baseline_id, target_proposal_ref, status, rationale, selected_by) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,'CANDIDATE',%s,%s)",
                (
                    tenant_id,
                    selid,
                    project_id,
                    sid,
                    rv["revision"],
                    r["id"],
                    r["result_hash"],
                    row["id"],
                    body.get("target_proposal_ref"),
                    rationale,
                    user_id,
                ),
            )
            ev = store.event(
                cur,
                tenant_id,
                "simulation_scenario_selected",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"sim-scenario:{sid}",
                origin_service="simulation",
                reason=rationale[:300],
                after_state="CANDIDATE",
                payload={
                    "selection": selid,
                    "scenario": sid,
                    "revision": rv["revision"],
                    "run": r["id"],
                    "result_hash": r["result_hash"],
                    "baseline": row["id"],
                    "project": project_id,
                    "target_proposal_ref": body.get("target_proposal_ref"),
                    "is_approved_target": False,
                },
                idempotency_key=key,
            )
            resp = {
                "selection_id": selid,
                "status": "CANDIDATE",
                "event_id": ev["id"],
                "project_id": project_id,
                "scenario_id": sid,
                "revision": rv["revision"],
                "run_id": r["id"],
                "is_approved_target": False,
                "next": "A target proposal referencing this scenario goes through the W01 target gate in Work; "
                "this selection approves nothing.",
            }
            _remember(cur, tenant_id, key, f"select:{sid}", req, user_id, resp)
        return resp

    return _once(tenant_id, key, f"select:{sid}", req, go)


def project_activity(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    scope(tenant_id, user_id)
    _project_visible(tenant_id, user_id, project_id)
    ev = store.q(
        "SELECT id, event_type, actor_type, actor_id, occurred_at, reason, payload, hash FROM work_event "
        "WHERE tenant_id=%s AND origin_service='simulation' AND payload->>'project'=%s ORDER BY id DESC "
        "LIMIT 200",
        (tenant_id, project_id),
    )
    return {"project_id": project_id, "events": ev}


def project_references(tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """Project Space references (Artifacts & Evidence): the selected candidate scenarios, as references with their
    status and hashes — never copied figures."""
    try:
        store.ensure()
        rows = store.q(
            """SELECT sel.*, sc.name FROM fpa_scenario_selection sel
                            JOIN fpa_scenario sc ON sc.tenant_id=sel.tenant_id AND sc.id=sel.scenario_id
                           WHERE sel.tenant_id=%s AND sel.project_id=%s ORDER BY sel.selected_at""",
            (tenant_id, project_id),
        )
    except Exception:  # noqa: BLE001 — a missing simulation store is an absent reference, never an error page
        log.warning("simulation references unreadable for %s", tenant_id, exc_info=True)
        return []
    return [
        {
            "type": "scenario_selection",
            "ref": r["id"],
            "title": f"{r['name']} · revision {r['revision']}",
            "status": "draft candidate (simulation, not approved)",
            "hash": r["result_hash"],
            "version": f"{r['scenario_id']}@r{r['revision']} · run {r['run_id']} · baseline {r['baseline_id']}",
            "owner": r["selected_by"],
            "at": r["selected_at"],
            "note": r["rationale"],
        }
        for r in rows
    ]
