"""The Decision Optimization façade (spec 02 §3, §4, §6–§8, §11; slices O2–O5).

Every solve runs on an **explicitly pinned** simulation baseline (``fpa_simulation_baseline``, the frozen engine input
the person chose; never the mutable working plan) and, optionally, a pinned scenario revision on that baseline (e.g.
a downside case). The problem is an immutable revision: objective, levers, entity scope, facility cap, and the
eligibility version whose approved records bound every lever value. The solver is the hardened kernel
(``engine/optimize.py``); every option it returns is re-verified by ``verifier.py`` before it can be called
verified; a person — never an agent — decides on one in Work.

Truthfulness (spec §4.4, §5.6): Qarnet's baselines are QUALIFIED planning bridges with FY2027 covered January–October
only; the reporting window, the horizon end (the last modelled month) and the provisional-bridge label are stated on
every result, and nothing is extrapolated. An optimization result is a draft proposal (`is_official: false`).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import optimize as OPT
from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import data, settings
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV

from . import common, eligibility, flags, registry, store, verifier

log = logging.getLogger(__name__)

SCHEMA = "optimization.problem.v1"
MAX_RUNS_PER_HOUR = 30
DEFAULT_DEFER_MONTHS = 3
KERNEL_KIND = {"capex_defer": "capex_deferral", "discretionary_opex_reduce": "opex_cut"}
LEVER_KIND = {v: k for k, v in KERNEL_KIND.items()}
P0_OBJECTIVES = ("min_intervention_amount", "min_ebitda_disruption", "max_net_cash_end")

_busy: dict[str, threading.Lock] = {}
_busy_guard = threading.Lock()

err = common.err


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _names(tenant_id: str) -> dict[str, str]:
    ents = data.hierarchy(tenant_id)["entities"]
    return {
        k: str(v.get("name") or v.get("entity_name") or v.get("legal_name") or k)
        for k, v in ents.items()
    }


def _money(v: float | None, ccy: str) -> str:
    if v is None:
        return "unavailable"
    return f"{ccy} {v / 1e6:,.1f} million"


# ----------------------------------------------------------------------------------------------- state, catalog


def state(tenant_id: str, user_id: str) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    return {
        **flags.state(),
        "permissions": sorted(p for p in s.perms if p.startswith("fpa:optimization")),
        "group_scope": s.all,
        "currency": common.ccy(tenant_id),
    }


def catalog(tenant_id: str, user_id: str) -> dict[str, Any]:
    common.scope(tenant_id, user_id)
    return registry.catalog()


# ----------------------------------------------------------------------------------------------- problem definition


def _scenario(
    tenant_id: str, ref: dict[str, Any] | None, row: dict[str, Any]
) -> dict[str, Any] | None:
    if not ref:
        return None
    sid, rev = str(ref.get("scenario_id") or ""), ref.get("revision")
    if not sid or not isinstance(rev, int):
        raise err(422, "MISSING_INPUT", "scenario_ref needs scenario_id and revision.")
    r = store.q(
        "SELECT * FROM fpa_scenario_revision WHERE tenant_id=%s AND scenario_id=%s AND revision=%s",
        (tenant_id, sid, rev),
        one=True,
    )
    if not r:
        raise err(404, "NOT_FOUND", "No such scenario revision.")
    if r["baseline_id"] != row["id"] or r["base_hash"] != row["base_hash"]:
        raise err(
            409,
            "NOT_COMPARABLE",
            "The scenario revision was saved on another baseline: pin that baseline or rebase the scenario.",
        )
    return r


def _period_months(row: dict[str, Any]) -> list[str]:
    return list(row["periods_reported_covered"])


def _build(tenant_id: str, body: dict[str, Any], *, for_write: bool) -> dict[str, Any]:
    """Resolve and validate a problem request. Returns the definition, the validation report (§7.5) and the loaded
    artifacts. Never fabricates a source: a missing one is a blocker."""
    blockers: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    missing: list[str] = []

    def block(code: str, message: str, **x: Any) -> None:
        blockers.append({"code": code, "message": message, **x})

    def warn(code: str, message: str, **x: Any) -> None:
        warnings.append({"code": code, "message": message, **x})

    baseline_id = str(body.get("baseline_id") or "")
    if not baseline_id:
        raise err(
            422,
            "BASELINE_REQUIRED",
            "Name the baseline explicitly (baseline_id and expected_base_hash): there is no latest or working "
            "default.",
        )
    row = BL.get_row(tenant_id, baseline_id)
    expected = str(body.get("expected_base_hash") or "")
    if not expected:
        raise err(
            422,
            "BASELINE_REQUIRED",
            "Give expected_base_hash: the baseline you looked at is pinned by its hash.",
        )
    if row["status"] == "BLOCKED" or not row.get("engine_input"):
        block("BLOCKED_NO_BASELINE", "The baseline is blocked: it has no usable input.")
    if row["base_hash"] != expected:
        block(
            "STALE_SOURCE_VERSION",
            "The baseline's hash is not the one you validated against.",
        )
    stale = SV.baseline_stale(tenant_id, row)
    if stale["stale"]:
        block(
            "STALE_SOURCE_VERSION",
            f"The baseline's sources changed since it was frozen: {stale['reason']}. Freeze a new baseline.",
        )
    scenario = _scenario(tenant_id, body.get("scenario_ref"), row)
    if row["basis"] != "APPROVED_OUTLOOK":
        if body.get("accept_provisional_bridge") is True:
            warn(
                "PROVISIONAL_BRIDGE_NOT_OFFICIAL",
                f"Conditional — the Nov–Dec {int(row['fiscal_year']) - 1} bridge is a working estimate "
                f"({row['source_plan_id']}, {row['source_plan_status']}), not a released outlook. Every option "
                "is a provisional experiment.",
            )
        else:
            missing.append("VERIFIED_BRIDGE_OR_POLICY_EXCEPTION")
            block(
                "BLOCKED_MISSING_BRIDGE",
                "No released outlook bridges the cutoff to the fiscal year: confirm a provisional experiment "
                "(accept_provisional_bridge) or wait for a released outlook.",
            )
    covered = _period_months(row)
    calc = list(row["periods_calculated"])
    if row["coverage"] != "COMPLETE":
        warn(
            "FY_PARTIAL_COVERAGE",
            f"FY{row['fiscal_year']} is covered {BL.month_label(covered[0]) if covered else '—'}–"
            f"{BL.month_label(covered[-1]) if covered else '—'} only "
            f"({', '.join(BL.month_label(p) for p in row['missing_reported'])} not modelled): constraints are "
            f"checked through {BL.month_label(calc[-1])}, the cash objective is read at "
            f"{BL.month_label(calc[-1])}, nothing is extrapolated.",
            missing_months=row["missing_reported"],
        )
    if not covered:
        block("FY_COVERAGE_GAP", "No month of the fiscal year is covered.")
    inp = None
    base = None
    if not any(b["code"] == "BLOCKED_NO_BASELINE" for b in blockers):
        try:
            inp = verifier.problem_input(row, scenario)
            base = S.run(inp)
        except HTTPException:
            raise
        except (S.EngineInputError, ValueError) as exc:
            block("ENGINE_INPUT_INVALID", str(exc))
    ents_in_model = {e.entity_id for e in inp.entities} if inp else set()
    scope_list = body.get("entity_scope")
    if not isinstance(scope_list, list) or not scope_list:
        raise err(
            422,
            "SCOPE_REQUIRED",
            "Name the entities whose levers may move (entity_scope): there is no all-entities default.",
        )
    entity_scope = sorted({str(e) for e in scope_list})
    unknown = [e for e in entity_scope if inp and e not in ents_in_model]
    if unknown:
        raise err(422, "UNKNOWN_ENTITY", f"Not in the baseline: {', '.join(unknown)}.")
    oid = str(body.get("objective") or "")
    if not registry.objective(oid):
        o = registry.OBJECTIVES.get(oid)
        raise err(
            422,
            "OBJECTIVE_NOT_ENABLED",
            f"{oid or 'The objective'} is not a P0 objective"
            + (f" (gate: {o['gate']})" if o and o.get("gate") else "")
            + f". P0: {', '.join(P0_OBJECTIVES)}.",
        )
    pol_limit = inp.policies.facility_limit if inp else None
    cons = body.get("constraints") or {}
    if cons.get("cash_floor", True) is not True:
        raise err(
            422,
            "CONSTRAINT_RELAXATION_REFUSED",
            "The cash floor is a hard control: it is never switched off.",
        )
    cap = pol_limit
    if cons.get("max_facility") is not None:
        mf = cons["max_facility"]
        if (
            isinstance(mf, bool)
            or not isinstance(mf, (int, float))
            or mf != mf
            or mf < 0
        ):
            raise err(422, "OUT_OF_RANGE", "max_facility is a number >= 0.")
        if pol_limit is not None and mf > pol_limit:
            raise err(
                422,
                "CONSTRAINT_RELAXATION_REFUSED",
                f"max_facility can only tighten the treasury facility limit ({pol_limit:,.0f}).",
            )
        cap = float(mf)
    if inp and inp.policies.max_net_debt_to_ebitda is None:
        warn(
            "COVENANT_NOT_SET",
            "No net debt / EBITDA limit is configured: the covenant check reads NOT_SET, never PASS.",
        )
    if inp and not inp.eliminations:
        warn(
            "GROUP_NOT_CERTIFIED",
            "Group figures are the sum of the entities without intercompany eliminations: the group outcome is "
            "NOT_CERTIFIED and no option can be official.",
        )
    warn(
        "OPERATIONAL_FEASIBILITY_NOT_CERTIFIED",
        "Financially feasible only: no operating capacity or contract model is checked.",
    )
    records, ev_version = eligibility.snapshot(tenant_id)
    lever_req = body.get("levers")
    if not isinstance(lever_req, list) or not lever_req:
        raise err(422, "MISSING_INPUT", "Choose at least one lever.")
    seen: set[str] = set()
    variables: dict[str, Any] = {}
    levers_out: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    defer_months: int | None = None
    total_values = 0
    for lv in lever_req:
        kind = str((lv or {}).get("kind") or "")
        if kind in seen:
            raise err(422, "DUPLICATE_LEVER", f"{kind} is listed twice.")
        seen.add(kind)
        meta = registry.lever(kind)
        if not meta:
            m = registry.LEVERS.get(kind)
            raise err(
                422,
                "LEVER_NOT_ENABLED",
                f"{kind or 'That lever'} is not available in P0"
                + (f" (gate: {m['gate']})" if m and m.get("gate") else "")
                + ".",
            )
        lents = sorted({str(e) for e in (lv.get("entities") or entity_scope)})
        outside_scope = [e for e in lents if e not in entity_scope]
        if outside_scope:
            block(
                "SCOPE_DENIED",
                f"{kind}: {', '.join(outside_scope)} is outside the problem's entity scope.",
            )
            continue
        explicit_periods = lv.get("periods")
        months = list(explicit_periods or covered)
        if len(set(months)) != len(months):
            raise err(422, "DUPLICATE_PERIOD", f"{kind}: a month is listed twice.")
        bad = [p for p in months if p not in covered]
        if bad:
            block(
                "OUT_OF_HORIZON",
                f"{kind}: {', '.join(bad)} are not reported months of the fiscal year in this baseline "
                f"(levers move {BL.month_label(covered[0])}–{BL.month_label(covered[-1])} only; closed and "
                "bridge months are not decided here).",
            )
            months = [p for p in months if p in covered]
        dm = None
        if kind == "capex_defer":
            dm = lv.get("defer_months", DEFAULT_DEFER_MONTHS)
            if isinstance(dm, bool) or not isinstance(dm, int) or not 1 <= dm <= 12:
                raise err(
                    422,
                    "OUT_OF_RANGE",
                    "defer_months is a whole number of months, 1 to 12.",
                )
            defer_months = dm
            late = [p for p in months if S.add_months(p, dm) not in calc]
            if late and explicit_periods:
                block(
                    "DEFERRED_OUTSIDE_HORIZON",
                    f"Deferring {', '.join(late)} by {dm} months lands after {BL.month_label(calc[-1])}, the last "
                    "modelled month: a deferral is never turned into a cancellation. Choose earlier months or "
                    "fewer months of deferral.",
                    months=late,
                )
            elif late:
                warn(
                    "DEFERRAL_MONTHS_LIMITED",
                    f"Capex deferral offered for {BL.month_label(months[0])}–"
                    f"{BL.month_label(S.add_months(calc[-1], -dm))} only, so every deferred payment lands by "
                    f"{BL.month_label(calc[-1])} (the obligation is moved, never dropped).",
                    months=late,
                )
            months = [p for p in months if p not in late]
        table: dict[str, dict[str, float]] = {}
        k_entities: list[str] = []
        for e in lents:
            if (
                kind == "discretionary_opex_reduce"
                and inp
                and "other_opex" not in inp.entity(e).drivers
            ):
                block(
                    "UNBOUND_LEVER",
                    f"{e}: other opex has no engine binding for this entity.",
                )
                continue
            for p in months:
                planned = (
                    float(inp.capex.get(e, {}).get(p, 0.0))
                    if kind == "capex_defer" and inp
                    else (
                        -float(base.entities[e]["other_opex"][p] or 0.0)
                        if base
                        else 0.0
                    )
                )
                if planned <= 0:
                    continue
                rec = eligibility.record_for(records, kind, e, p)
                if rec is None:
                    excluded.append({"kind": kind, "entity_id": e, "period": p})
                    continue
                amt = eligibility.bound(rec, planned)
                if amt <= 0:
                    continue
                table.setdefault(e, {})[p] = round(amt, 2)
            if e in table:
                k_entities.append(e)
        n = sum(len(v) for v in table.values())
        total_values += n
        levers_out.append(
            {
                "kind": kind,
                "entities": lents,
                "periods": months,
                "defer_months": dm,
                "eligible_values": n,
                "eligible_total": round(
                    sum(v for r in table.values() for v in r.values()), 2
                ),
            }
        )
        if n:
            kk = KERNEL_KIND[kind]
            spec: dict[str, Any] = {
                "entities": k_entities,
                "periods": sorted({p for r in table.values() for p in r}),
            }
            if kk == "capex_deferral":
                spec.update({"mode": "defer", "defer_months": dm, "max_amount": table})
            else:
                spec["max_cut"] = table
            variables[kk] = spec
    if excluded:
        warn(
            "UNVERIFIED_LEVER_ELIGIBILITY",
            f"{len(excluded)} entity-months have no approved eligibility record and cannot move (unknown spend "
            "is not discretionary).",
            count=len(excluded),
            sample=excluded[:12],
        )
    if not total_values:
        block(
            "UNVERIFIED_LEVER_ELIGIBILITY",
            "No lever value has an approved eligibility record in the chosen scope and months: ask the budget "
            "owner to propose, and the Financial Controller to approve, the discretionary or deferrable amounts.",
        )
    if total_values > OPT.MAX_LEVERS:
        block(
            "QUOTA_EXCEEDED",
            f"{total_values} lever values exceed the limit of {OPT.MAX_LEVERS}: narrow the scope or months.",
        )
    window = covered
    definition = {
        "schema_version": SCHEMA,
        "baseline_id": row["id"],
        "base_hash": row["base_hash"],
        "source_fingerprint": row["source_fingerprint"],
        "scenario_ref": (
            {
                "scenario_id": scenario["scenario_id"],
                "revision": scenario["revision"],
                "branch_hash": scenario["branch_hash"],
            }
            if scenario
            else None
        ),
        "reporting_period": {"from": window[0], "to": window[-1]} if window else None,
        "calculation_period": {"from": calc[0], "to": calc[-1]},
        "entity_scope": entity_scope,
        "objective": oid,
        "levers": levers_out,
        "defer_months": defer_months,
        "facility_cap": cap,
        "policy_facility_limit": pol_limit,
        "accept_provisional_bridge": body.get("accept_provisional_bridge") is True,
        "eligibility_version": ev_version,
        "constraints": [
            {"id": k, "level": v["level"]}
            for k, v in registry.CONSTRAINTS.items()
            if v["level"] not in ("NOT_MODELLED", "ADVISORY")
        ],
        "kernel_variables": variables,
    }
    svh = store.sha256(
        {
            "base": row["base_hash"],
            "fp": row["source_fingerprint"],
            "scenario": definition["scenario_ref"],
            "eligibility": ev_version,
            "engine": S.ENGINE_VERSION,
            "solver": OPT.SOLVER_BUILD,
        }
    )
    status = "BLOCKED" if blockers else ("QUALIFIED" if warnings else "READY")
    validation = {
        "schema_version": "optimization.validation.v1",
        "ready_to_solve": not blockers,
        "ready_for_human_submission": not blockers,
        "status": status,
        "missing": missing,
        "hard_blockers": blockers,
        "warnings": warnings,
        "label": (
            "Blocked — " + blockers[0]["message"]
            if blockers
            else "Conditional — provisional bridge"
            if definition["accept_provisional_bridge"]
            else "Simulation · verified candidates only"
        ),
        "horizon": {
            "calculated": calc,
            "reported_covered": covered,
            "missing_reported": list(row["missing_reported"]),
            "window_label": SV._window_label(row),  # noqa: SLF001
            "objective_month": calc[-1],
        },
        "excluded_without_eligibility": len(excluded),
        "eligible_values": total_values,
        "source_versions_hash": svh,
        "checked_at": _now(),
    }
    return {
        "definition": definition,
        "validation": validation,
        "row": row,
        "scenario": scenario,
        "records": records,
        "input": inp,
        "base": base,
        "stale": stale,
    }


def validate(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Pure validation (spec §7.3 ``problems/validate``): readiness, warnings, hard blockers. Writes nothing."""
    s = common.scope(tenant_id, user_id, "fpa:optimization:problem:create")
    common.need_group(s, "A liquidity optimization")
    b = _build(tenant_id, body, for_write=False)
    return {
        **b["validation"],
        "definition": {
            k: v for k, v in b["definition"].items() if k != "kernel_variables"
        },
    }


# ----------------------------------------------------------------------------------------------- problems


def _project_visible(tenant_id: str, user_id: str, project_id: str) -> None:
    SV._project_visible(tenant_id, user_id, project_id)  # noqa: SLF001


def _definition_hash(definition: dict[str, Any]) -> str:
    return store.sha256(definition)


def _revision_out(r: dict[str, Any]) -> dict[str, Any]:
    d = dict(r["definition"])
    d.pop("kernel_variables", None)
    return {
        "problem_id": r["problem_id"],
        "revision": r["revision"],
        "definition": d,
        "definition_hash": r["definition_hash"],
        "baseline_id": r["baseline_id"],
        "base_hash": r["base_hash"],
        "eligibility_version": r["eligibility_version"],
        "scenario_ref": r["scenario_ref"],
        "validation": r["validation"],
        "rationale": r["rationale"],
        "created_by": r["created_by"],
        "created_at": r["created_at"],
    }


def create_problem(
    tenant_id: str, user_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id, "fpa:optimization:problem:create")
    common.need_group(s, "A liquidity optimization")
    project_id = body.get("project_id")
    if project_id:
        _project_visible(tenant_id, user_id, project_id)
    title = str(body.get("title") or "").strip()
    rationale = str(body.get("rationale") or "").strip()
    if not 3 <= len(title) <= 160:
        raise err(422, "MISSING_INPUT", "A title of 3 to 160 characters.")
    if len(rationale) < 10:
        raise err(422, "MISSING_INPUT", "Give a rationale of at least 10 characters.")
    b = _build(tenant_id, body, for_write=True)
    if b["validation"]["status"] == "BLOCKED":
        raise err(
            422,
            "PROBLEM_BLOCKED",
            b["validation"]["hard_blockers"][0]["message"],
            validation=b["validation"],
        )
    d = b["definition"]
    dh = _definition_hash(d)
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {"d": dh, "title": title, "rationale": rationale, "project": project_id}
    )

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            pid = store.next_id(cur, tenant_id, "fpa_opt_problem", "op")
            cur.execute(
                "INSERT INTO fpa_opt_problem (tenant_id, id, project_id, title, created_by) VALUES (%s,%s,%s,%s,%s)",
                (tenant_id, pid, project_id, title, user_id),
            )
            _insert_revision(cur, tenant_id, user_id, pid, 1, b, dh, rationale)
            store.event(
                cur,
                tenant_id,
                "optimization_problem_created",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-problem:{pid}",
                origin_service="optimization",
                reason=rationale[:300],
                after_state=b["validation"]["status"],
                payload={
                    "problem": pid,
                    "revision": 1,
                    "definition_hash": dh,
                    "baseline": d["baseline_id"],
                    "base_hash": d["base_hash"],
                    "objective": d["objective"],
                    "eligibility_version": d["eligibility_version"],
                    "project": project_id,
                },
                idempotency_key=key,
            )
            resp = {"problem_id": pid, "revision": 1, "definition_hash": dh}
            common.remember(cur, tenant_id, key, "problem:create", req, user_id, resp)
        return resp

    out = common.once(tenant_id, key, "problem:create", req, go)
    return {
        **get_revision(tenant_id, user_id, out["problem_id"], out["revision"]),
        "replayed": bool(out.get("replayed")),
    }


def _insert_revision(
    cur: Any,
    tenant_id: str,
    user_id: str,
    pid: str,
    rev: int,
    b: dict[str, Any],
    dh: str,
    rationale: str,
) -> None:
    d = b["definition"]
    cur.execute(
        "INSERT INTO fpa_opt_problem_revision (tenant_id, problem_id, revision, definition, definition_hash, "
        "baseline_id, base_hash, source_fingerprint, scenario_ref, eligibility_version, validation, rationale, "
        "created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            tenant_id,
            pid,
            rev,
            store.j(d),
            dh,
            d["baseline_id"],
            d["base_hash"],
            d["source_fingerprint"],
            store.j(d["scenario_ref"]) if d["scenario_ref"] else None,
            d["eligibility_version"],
            store.j(b["validation"]),
            rationale[:1000],
            user_id,
        ),
    )
    store.event(
        cur,
        tenant_id,
        "optimization_problem_revision_created",
        actor_type="human",
        actor_id=user_id,
        correlation_id=f"opt-problem:{pid}",
        origin_service="optimization",
        reason=rationale[:300],
        payload={
            "problem": pid,
            "revision": rev,
            "definition_hash": dh,
            "validation": b["validation"]["status"],
            "project": _problem_project(cur, tenant_id, pid),
        },
    )
    store.event(
        cur,
        tenant_id,
        "optimization_problem_validated",
        actor_type="system",
        actor_id="optimization.validator",
        on_behalf_of=user_id,
        correlation_id=f"opt-problem:{pid}",
        origin_service="optimization",
        after_state=b["validation"]["status"],
        payload={
            "problem": pid,
            "revision": rev,
            "blockers": [x["code"] for x in b["validation"]["hard_blockers"]],
            "warnings": [x["code"] for x in b["validation"]["warnings"]],
            "source_versions_hash": b["validation"]["source_versions_hash"],
        },
    )


def _problem_project(cur: Any, tenant_id: str, pid: str) -> str | None:
    r = cur.execute(
        "SELECT project_id FROM fpa_opt_problem WHERE tenant_id=%s AND id=%s",
        (tenant_id, pid),
    ).fetchone()
    return r["project_id"] if r else None


def _problem(tenant_id: str, pid: str) -> dict[str, Any]:
    p = store.q(
        "SELECT * FROM fpa_opt_problem WHERE tenant_id=%s AND id=%s",
        (tenant_id, pid),
        one=True,
    )
    if not p:
        raise err(404, "NOT_FOUND", "No such optimization problem.")
    return p


def _revision(tenant_id: str, pid: str, rev: int | None = None) -> dict[str, Any]:
    _problem(tenant_id, pid)
    if rev is None:
        r = store.q(
            "SELECT * FROM fpa_opt_problem_revision WHERE tenant_id=%s AND problem_id=%s "
            "ORDER BY revision DESC LIMIT 1",
            (tenant_id, pid),
            one=True,
        )
    else:
        r = store.q(
            "SELECT * FROM fpa_opt_problem_revision WHERE tenant_id=%s AND problem_id=%s AND revision=%s",
            (tenant_id, pid, rev),
            one=True,
        )
    if not r:
        raise err(404, "NOT_FOUND", "No such problem revision.")
    return r


def get_revision(tenant_id: str, user_id: str, pid: str, rev: int) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading a liquidity optimization")
    p = _problem(tenant_id, pid)
    r = _revision(tenant_id, pid, rev)
    latest = _revision(tenant_id, pid)["revision"]
    return {
        **_revision_out(r),
        "title": p["title"],
        "project_id": p["project_id"],
        "latest_revision": latest,
    }


def create_revision(
    tenant_id: str, user_id: str, pid: str, body: dict[str, Any]
) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id, "fpa:optimization:problem:create")
    common.need_group(s, "A liquidity optimization")
    cur_rev = _revision(tenant_id, pid)
    if body.get("expected_revision") != cur_rev["revision"]:
        raise err(
            409,
            "REVISION_CONFLICT",
            f"The problem is at revision {cur_rev['revision']}: reload before changing it.",
            current_revision=cur_rev["revision"],
        )
    rationale = str(body.get("rationale") or "").strip()
    if len(rationale) < 10:
        raise err(422, "MISSING_INPUT", "Give a rationale of at least 10 characters.")
    b = _build(tenant_id, body, for_write=True)
    if b["validation"]["status"] == "BLOCKED":
        raise err(
            422,
            "PROBLEM_BLOCKED",
            b["validation"]["hard_blockers"][0]["message"],
            validation=b["validation"],
        )
    dh = _definition_hash(b["definition"])
    key = str(body.get("idempotency_key") or "")
    req = store.sha256({"pid": pid, "d": dh, "r": rationale, "e": cur_rev["revision"]})
    rev = cur_rev["revision"] + 1

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"opt-problem:{tenant_id}:{pid}",),
            )
            top = cur.execute(
                "SELECT max(revision) AS n FROM fpa_opt_problem_revision WHERE tenant_id=%s AND problem_id=%s",
                (tenant_id, pid),
            ).fetchone()["n"]
            if top != cur_rev["revision"]:
                raise err(
                    409, "REVISION_CONFLICT", "Another revision was saved meanwhile."
                )
            _insert_revision(cur, tenant_id, user_id, pid, rev, b, dh, rationale)
            resp = {"problem_id": pid, "revision": rev, "definition_hash": dh}
            common.remember(
                cur, tenant_id, key, f"problem:revise:{pid}", req, user_id, resp
            )
        return resp

    out = common.once(tenant_id, key, f"problem:revise:{pid}", req, go)
    return {
        **get_revision(tenant_id, user_id, pid, out["revision"]),
        "replayed": bool(out.get("replayed")),
    }


def list_problems(
    tenant_id: str, user_id: str, project_id: str | None = None
) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading liquidity optimizations")
    if project_id:
        _project_visible(tenant_id, user_id, project_id)
    where, args = ["p.tenant_id=%s"], [tenant_id]
    if project_id:
        where.append("p.project_id=%s")
        args.append(project_id)
    rows = store.q(
        f"""SELECT p.*, (SELECT max(revision) FROM fpa_opt_problem_revision r WHERE r.tenant_id=p.tenant_id
                   AND r.problem_id=p.id) AS latest_revision,
                  (SELECT row_to_json(x) FROM (SELECT id, run_status, outcome, business_eligibility, created_at
                     FROM fpa_opt_run o WHERE o.tenant_id=p.tenant_id AND o.problem_id=p.id
                     ORDER BY created_at DESC LIMIT 1) x) AS latest_run
             FROM fpa_opt_problem p WHERE {" AND ".join(where)} ORDER BY p.created_at DESC LIMIT 50""",  # noqa: S608
        args,
    )
    return {"problems": rows, "is_official": False}


# ----------------------------------------------------------------------------------------------- solve


def _tenant_lock(tenant_id: str) -> threading.Lock:
    with _busy_guard:
        return _busy.setdefault(tenant_id, threading.Lock())


def _figures(
    tenant_id: str,
    row: dict[str, Any],
    inp: S.ModelInput,
    base: S.ModelResult,
    cand: S.ModelResult,
    values: dict[str, Any],
    records: list[dict[str, Any]],
    defer_months: int | None,
    cap: float,
    names: dict[str, str],
) -> dict[str, Any]:
    """The verified figures of one option, all from the independent re-run (never from the LP)."""
    window = list(row["periods_reported_covered"])
    calc = list(inp.periods)
    mv = (row["versions"] or {}).get("metrics") or {}
    kpis = SV.kpi_rows(base.group, cand.group, row, mv)
    cb = SC.evaluate_constraints(inp, base)
    levers = []
    totals = {"capex_defer": 0.0, "discretionary_opex_reduce": 0.0}
    for kk, rows in values.items():
        lk = LEVER_KIND[kk]
        for eid, by_p in sorted(rows.items()):
            for p, v in sorted(by_p.items()):
                rec = eligibility.record_for(records, lk, eid, p) or {}
                totals[lk] += v
                levers.append(
                    {
                        "kind": lk,
                        "label": registry.LEVERS[lk]["label"],
                        "entity_id": eid,
                        "entity": names.get(eid, eid),
                        "period": p,
                        "period_label": BL.month_label(p),
                        "amount": round(v, 2),
                        "target_period": S.add_months(p, defer_months)
                        if lk == "capex_defer" and defer_months
                        else None,
                        "eligibility_record": rec.get("id"),
                        "eligibility_label": rec.get("label"),
                        "evidence_ref": rec.get("evidence_ref"),
                    }
                )
    cc = SC.evaluate_constraints(_cand_input(inp, base, values, defer_months), cand)
    ents = []
    for e in inp.entities:
        eid = e.entity_id
        ents.append(
            {
                "entity_id": eid,
                "entity": names.get(eid, eid),
                "floor": inp.policies.floor_for(eid),
                "baseline": SV._entity_floor(inp, base.entities[eid], eid, calc),  # noqa: SLF001
                "candidate": SV._entity_floor(inp, cand.entities[eid], eid, calc),  # noqa: SLF001
            }
        )
    objectives = {
        o: {
            "baseline": verifier.objective_of(o, inp, base, base, {}, window),
            "candidate": verifier.objective_of(o, inp, base, cand, values, window),
        }
        for o in P0_OBJECTIVES
    }
    return {
        "window_label": SV._window_label(row),  # noqa: SLF001
        "kpis": kpis,
        "objectives": objectives,
        "levers": levers,
        "lever_totals": {
            **{k: round(v, 2) for k, v in totals.items()},
            "total": round(sum(totals.values()), 2),
        },
        "headroom": {
            "entities": ents,
            "group_min_headroom": {
                p: {
                    "baseline": cb["cash_floor"]["per_period_min_headroom"][p],
                    "candidate": cc["cash_floor"]["per_period_min_headroom"][p],
                }
                for p in calc
            },
            "facility": {
                "cap": cap,
                "baseline_peak": cb["facility_headroom"]["peak_drawn"],
                "candidate_peak": cc["facility_headroom"]["peak_drawn"],
            },
            "covenant": {
                "limit": cc["net_debt_to_ebitda"]["limit"],
                "status": cc["net_debt_to_ebitda"]["status"],
                "worst_period": cc["net_debt_to_ebitda"]["worst_period"],
                "value": cc["net_debt_to_ebitda"]["value"],
            },
        },
        "cash_series": [
            {
                "period": p,
                "label": BL.month_label(p),
                "baseline": base.group["closing_cash"][p],
                "candidate": cand.group["closing_cash"][p],
                "baseline_net": base.group["closing_cash"][p]
                - base.group["facility"][p],
                "candidate_net": cand.group["closing_cash"][p]
                - cand.group["facility"][p],
            }
            for p in calc
        ],
        "capex_series": [
            {
                "period": p,
                "label": BL.month_label(p),
                "baseline": base.group["capex"][p],
                "candidate": cand.group["capex"][p],
            }
            for p in calc
        ],
        "statements": SV._statements(base.group, cand.group, window),  # noqa: SLF001
    }


def _cand_input(
    inp: S.ModelInput,
    base: S.ModelResult,
    values: dict[str, Any],
    defer_months: int | None,
) -> S.ModelInput:
    cand, _outside = verifier._apply(inp, base, values, defer_months)  # noqa: SLF001
    return cand


def _dominance(cands: list[dict[str, Any]]) -> None:
    """Mark verified options that another verified option beats or equals on every objective (§6.3)."""
    ver = [c for c in cands if c["status"] == "VERIFIED"]

    def vec(c: dict[str, Any]) -> tuple[float, float, float]:
        o = c["verified"]["objectives"]
        return (
            -o["min_intervention_amount"]["candidate"],
            -o["min_ebitda_disruption"]["candidate"],
            o["max_net_cash_end"]["candidate"],
        )

    for c in ver:
        for d in ver:
            if d is c:
                continue
            a, b = vec(d), vec(c)
            if all(x >= y - 1e-6 for x, y in zip(a, b)) and any(
                x > y + 1e-6 for x, y in zip(a, b)
            ):
                c["dominated_by"] = d["candidate_key"]
                break


def solve(
    tenant_id: str, user_id: str, pid: str, rev: int, body: dict[str, Any]
) -> dict[str, Any]:
    """Solve one immutable problem revision (spec §7.8): re-check authority and sources at execution, bounded and
    idempotent, the primary objective and (by default) the alternatives on the same frozen input, each option
    independently verified, everything persisted append-only with its hashes and ledger events."""
    s = common.scope(tenant_id, user_id, "fpa:optimization:solve")
    common.require_enabled("solve")
    common.need_group(s, "A liquidity optimization")
    p = _problem(tenant_id, pid)
    r = _revision(tenant_id, pid, rev)
    if p["project_id"]:
        _project_visible(tenant_id, user_id, p["project_id"])
    key = str(body.get("idempotency_key") or "")
    alternatives = body.get("alternatives", True) is not False
    req = store.sha256({"pid": pid, "rev": rev, "alt": alternatives})
    hit = common._replay(tenant_id, key, f"solve:{pid}:{rev}", req)  # noqa: SLF001
    if hit:
        return {**get_run(tenant_id, user_id, hit["run_id"]), "replayed": True}
    row = BL.get_row(tenant_id, r["baseline_id"])
    stale = SV.baseline_stale(tenant_id, row)
    records, ev_now = eligibility.snapshot(tenant_id)
    if stale["stale"] or row["base_hash"] != r["base_hash"]:
        raise err(
            409,
            "STALE_SOURCE_VERSION",
            f"The baseline's sources changed since this revision was validated ({stale.get('reason')}): "
            "rebase into a new revision on a fresh baseline. The old runs stay as they are.",
        )
    if ev_now != r["eligibility_version"]:
        raise err(
            409,
            "STALE_SOURCE_VERSION",
            "The lever eligibility register changed since this revision was validated: save a new revision "
            "(its bounds are re-read) and solve that.",
        )
    hour = store.q(
        "SELECT count(*) AS n FROM fpa_opt_run WHERE tenant_id=%s AND created_at > now() - interval '1 hour'",
        (tenant_id,),
        one=True,
    )["n"]
    if hour >= MAX_RUNS_PER_HOUR:
        raise err(
            429,
            "QUOTA_EXCEEDED",
            f"At most {MAX_RUNS_PER_HOUR} optimization runs per organisation per hour.",
        )
    lock = _tenant_lock(tenant_id)
    if not lock.acquire(blocking=False):
        raise err(
            429,
            "BUSY",
            "Another optimization of your organisation is running: try again in a moment.",
        )
    try:
        return _solve_locked(
            tenant_id,
            user_id,
            p,
            r,
            row,
            stale,
            records,
            ev_now,
            key,
            req,
            alternatives,
        )
    finally:
        lock.release()


def _solve_locked(
    tenant_id: str,
    user_id: str,
    p: dict[str, Any],
    r: dict[str, Any],
    row: dict[str, Any],
    stale: dict[str, Any],
    records: list[dict[str, Any]],
    ev_now: str,
    key: str,
    req: str,
    alternatives: bool,
) -> dict[str, Any]:
    d = r["definition"]
    pid, rev = p["id"], r["revision"]
    hit = common._replay(tenant_id, key, f"solve:{pid}:{rev}", req)  # noqa: SLF001
    if hit:
        return {**get_run(tenant_id, user_id, hit["run_id"]), "replayed": True}
    scenario = None
    if d.get("scenario_ref"):
        scenario = _scenario(tenant_id, d["scenario_ref"], row)
    inp = verifier.problem_input(row, scenario)
    base = S.run(inp)
    window = list(row["periods_reported_covered"])
    cfg = settings.model(tenant_id).scenarios
    time_limit = float(cfg.optimisation_time_limit_s)
    objectives = [d["objective"]] + (
        [o for o in P0_OBJECTIVES if o != d["objective"]] if alternatives else []
    )
    cache: dict[Any, Any] = {}
    attempts: list[dict[str, Any]] = []
    started = time.monotonic()
    names = _names(tenant_id)
    cap = float(d["facility_cap"])
    error_code = None
    for o in objectives:
        kp = {
            "objective": o,
            "variables": d["kernel_variables"],
            "constraints": {"cash_floor": True, "max_facility": cap},
            "time_limit_s": time_limit,
            "report_periods": window,
        }
        try:
            out = OPT.optimize(inp, kp, cache=cache)
        except S.EngineInputError as exc:
            out = {
                "outcome": "ERROR",
                "solver_status": "ERROR",
                "verification_status": "NOT_RUN",
                "optimality_claim": "UNKNOWN",
                "error": {"code": exc.code, "message": str(exc)},
                "values": None,
            }
            error_code = error_code or exc.code
        attempts.append({"objective": o, "primary": o == d["objective"], "kernel": out})
    # candidates: the no-action column first, then one per verified objective
    raw: list[dict[str, Any]] = []
    base_ver = verifier.verify(
        row=row,
        scenario=scenario,
        definition=d,
        records=records,
        eligibility_version=r["eligibility_version"],
        current_eligibility_version=ev_now,
        baseline_stale=stale,
        values={},
        reported={
            "base_hash": base.input_hash,
            "objective_value": verifier.objective_of(
                d["objective"], inp, base, base, {}, window
            ),
            "kpis_after": {k: base.kpi(k) for k in OPT._VERIFY_KPIS},  # noqa: SLF001
        },
        objective=d["objective"],
    )
    raw.append(
        {
            "candidate_key": "NO_ACTION",
            "objective": d["objective"],
            "primary": False,
            "values": {},
            "status": "NO_ACTION_REQUIRED"
            if base_ver["receipt"]["verdict"] == "PASS"
            else "BLOCKED",
            "ver": base_ver,
            "kernel_outcome": "BASELINE",
        }
    )
    for a in attempts:
        k = a["kernel"]
        if k.get("outcome") != "VERIFIED_FEASIBLE":
            continue
        v = verifier.verify(
            row=row,
            scenario=scenario,
            definition=d,
            records=records,
            eligibility_version=r["eligibility_version"],
            current_eligibility_version=ev_now,
            baseline_stale=stale,
            values=k["values"],
            reported=k,
            objective=a["objective"],
        )
        raw.append(
            {
                "candidate_key": registry.CANDIDATE_KEYS[a["objective"]],
                "objective": a["objective"],
                "primary": a["primary"],
                "values": k["values"],
                "status": "VERIFIED"
                if v["receipt"]["verdict"] == "PASS"
                else "BLOCKED",
                "ver": v,
                "kernel_outcome": k["outcome"],
            }
        )
    seen: dict[str, str] = {}
    for c in raw:
        c["candidate_hash"] = store.sha256(
            {
                "values": {
                    kk: {
                        e: {pp: round(x, 2) for pp, x in bp.items()}
                        for e, bp in rows.items()
                    }
                    for kk, rows in c["values"].items()
                },
                "base_hash": r["base_hash"],
                "definition_hash": r["definition_hash"],
                "scenario": d.get("scenario_ref"),
            }
        )
        c["verified"] = _figures(
            tenant_id,
            row,
            inp,
            base,
            c["ver"]["candidate"],
            c["values"],
            records,
            d.get("defer_months"),
            cap,
            names,
        )
        if c["candidate_key"] != "NO_ACTION" and c["candidate_hash"] in seen:
            c["duplicate_of"] = seen[c["candidate_hash"]]
            c["status"] = "DUPLICATE"
        seen.setdefault(c["candidate_hash"], c["candidate_key"])
    _dominance(raw)
    primary = next(a for a in attempts if a["primary"])["kernel"]
    verified = [c for c in raw if c["status"] == "VERIFIED"]
    no_action = raw[0]["status"] == "NO_ACTION_REQUIRED"
    if primary.get("outcome") == "ERROR":
        run_status = "FAILED"
    elif (
        primary.get("stop_reason") in ("TIME_LIMIT", "EVALUATION_LIMIT")
        and not verified
    ):
        run_status = "TIMEOUT"
    else:
        run_status = "COMPLETED"
    quals = sorted(
        {q for c in verified for q in c["ver"]["receipt"]["qualifications"]}
        | ({"PROVISIONAL_BRIDGE"} if d.get("accept_provisional_bridge") else set())
        | ({"FY_PARTIAL_COVERAGE"} if row["coverage"] != "COMPLETE" else set())
    )
    if no_action and d["objective"] != "max_net_cash_end":
        # the question asked needs no intervention: alternatives stay visible, nothing is proposed (OPT-R16)
        business, outcome = "NOT_APPLICABLE", "NO_ACTION_REQUIRED"
    elif verified:
        business = "QUALIFIED" if quals else "REVIEWABLE"
        outcome = "VERIFIED_CANDIDATES"
    else:
        business, outcome = (
            "BLOCKED_HARD_CONTROL",
            (
                primary.get("outcome")
                if primary.get("outcome") not in (None, "VERIFIED_FEASIBLE")
                else "VERIFICATION_FAILED"
            ),
        )
    verification_status = (
        "PASS"
        if verified
        else ("PASS" if no_action and outcome == "NO_ACTION_REQUIRED" else "FAIL")
    )
    usage = {
        "elapsed_s": round(time.monotonic() - started, 3),
        "engine_evaluations": sum(
            (a["kernel"].get("resource_usage") or {}).get("engine_evaluations", 0)
            for a in attempts
        ),
        "solves": len(attempts),
        "time_limit_s_per_solve": time_limit,
        "max_evaluations_per_solve": OPT.MAX_EVALUATIONS,
        "levers": primary.get("lever_count"),
    }
    input_hash = store.sha256(
        {
            "base_hash": r["base_hash"],
            "definition_hash": r["definition_hash"],
            "eligibility_version": r["eligibility_version"],
            "engine": S.ENGINE_VERSION,
            "solver": OPT.SOLVER_BUILD,
            "alternatives": alternatives,
        }
    )
    attempts_out = [
        {
            "objective": a["objective"],
            "primary": a["primary"],
            **{
                k: a["kernel"].get(k)
                for k in (
                    "outcome",
                    "solver_status",
                    "verification_status",
                    "optimality_claim",
                    "infeasibility_claim",
                    "stop_reason",
                    "explanation",
                    "objective_value",
                    "objective_parity",
                    "resource_usage",
                    "error",
                    "run_id",
                    "objective_label",
                    "lever_count",
                )
            },
            "lp_rounds": (a["kernel"].get("lp") or {}).get("rounds"),
        }
        for a in attempts
    ]
    result = {
        "schema_version": "optimization.run.v1",
        "definition": {k: v for k, v in d.items() if k != "kernel_variables"},
        "validation": r["validation"],
        "attempts": attempts_out,
        "qualifications": quals,
        "horizon": r["validation"]["horizon"],
        "method": "LP surrogate (finite differences on the three-statement engine, HiGHS via scipy), every option "
        "re-run and verified independently",
        "currency": common.ccy(tenant_id),
        "is_official": False,
    }
    result_hash = store.sha256(
        {
            "attempts": attempts_out,
            "candidates": [
                (
                    c["candidate_key"],
                    c["candidate_hash"],
                    c["status"],
                    c["ver"]["receipt"]["receipt_hash"],
                )
                for c in raw
            ],
        }
    )
    primary_status = primary.get("solver_status") or "UNKNOWN"
    claim = primary.get("optimality_claim") or "UNKNOWN"
    if outcome == "NO_ACTION_REQUIRED":
        claim = "NOT_APPLICABLE"

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            run_id = store.next_id(cur, tenant_id, "fpa_opt_run", "orun")
            imm = store.sha256(
                {
                    "id": run_id,
                    "problem": pid,
                    "revision": rev,
                    "input_hash": input_hash,
                    "result_hash": result_hash,
                    "statuses": [
                        run_status,
                        primary_status,
                        verification_status,
                        claim,
                        business,
                        outcome,
                    ],
                    "solver_build": OPT.SOLVER_BUILD,
                    "engine": S.ENGINE_VERSION,
                }
            )
            cur.execute(
                "INSERT INTO fpa_opt_run (tenant_id, id, problem_id, revision, project_id, baseline_id, base_hash, "
                "source_fingerprint, eligibility_version, run_status, solver_status, verification_status, "
                "optimality_claim, business_eligibility, outcome, input_hash, result_hash, immutable_run_hash, "
                "engine_version, solver_build, resource_usage, result, error_code, idempotency_key, request_hash, "
                "created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    run_id,
                    pid,
                    rev,
                    p["project_id"],
                    row["id"],
                    r["base_hash"],
                    row["source_fingerprint"],
                    r["eligibility_version"],
                    run_status,
                    primary_status,
                    verification_status,
                    claim,
                    business,
                    outcome,
                    input_hash,
                    result_hash,
                    imm,
                    S.ENGINE_VERSION,
                    store.j(OPT.SOLVER_BUILD),
                    store.j(usage),
                    store.j(result),
                    error_code,
                    key,
                    req,
                    user_id,
                ),
            )
            ids: dict[str, str] = {}
            for c in raw:
                cid = store.next_id(cur, tenant_id, "fpa_opt_candidate", "ocand")
                ids[c["candidate_key"]] = cid
                rc = c["ver"]["receipt"]
                cur.execute(
                    "INSERT INTO fpa_opt_candidate (tenant_id, id, run_id, candidate_key, objective, primary_option, "
                    "status, duplicate_of, dominated_by, lever_values, verified, receipt, receipt_hash, "
                    "candidate_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        tenant_id,
                        cid,
                        run_id,
                        c["candidate_key"],
                        c["objective"],
                        c["primary"],
                        c["status"],
                        ids.get(c.get("duplicate_of") or ""),
                        c.get("dominated_by"),
                        store.j(c["values"]),
                        store.j(c["verified"]),
                        store.j(rc),
                        rc["receipt_hash"],
                        c["candidate_hash"],
                    ),
                )
                store.event(
                    cur,
                    tenant_id,
                    "optimization_candidate_verified"
                    if c["status"] in ("VERIFIED", "NO_ACTION_REQUIRED")
                    else "optimization_candidate_blocked",
                    actor_type="system",
                    actor_id="optimization.verifier",
                    on_behalf_of=user_id,
                    correlation_id=f"opt-run:{run_id}",
                    origin_service="optimization",
                    after_state=c["status"],
                    payload={
                        "run": run_id,
                        "candidate": cid,
                        "key": c["candidate_key"],
                        "candidate_hash": c["candidate_hash"],
                        "receipt_hash": rc["receipt_hash"],
                        "hard_failures": rc["hard_failures"],
                        "project": p["project_id"],
                    },
                    source_versions={
                        "verifier": verifier.VERIFIER_VERSION,
                        "engine": S.ENGINE_VERSION,
                    },
                )
            store.event(
                cur,
                tenant_id,
                {
                    "COMPLETED": "optimization_run_completed",
                    "FAILED": "optimization_run_failed",
                    "TIMEOUT": "optimization_run_timed_out",
                }[run_status],
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-problem:{pid}",
                origin_service="optimization",
                after_state=outcome,
                payload={
                    "run": run_id,
                    "problem": pid,
                    "revision": rev,
                    "input_hash": input_hash,
                    "result_hash": result_hash,
                    "immutable_run_hash": imm,
                    "solver_status": primary_status,
                    "verification_status": verification_status,
                    "optimality_claim": claim,
                    "business_eligibility": business,
                    "candidates": ids,
                    "project": p["project_id"],
                },
                source_versions={
                    "source_fingerprint": row["source_fingerprint"],
                    "engine": S.ENGINE_VERSION,
                    "solver": OPT.SOLVER,
                    "eligibility_version": r["eligibility_version"],
                },
                idempotency_key=key,
            )
            resp = {"run_id": run_id}
            common.remember(
                cur, tenant_id, key, f"solve:{pid}:{rev}", req, user_id, resp
            )
        return resp

    out = common.once(tenant_id, key, f"solve:{pid}:{rev}", req, go)
    return {
        **get_run(tenant_id, user_id, out["run_id"]),
        "replayed": bool(out.get("replayed")),
    }


# ----------------------------------------------------------------------------------------------- reads


def _run_row(tenant_id: str, run_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_opt_run WHERE tenant_id=%s AND id=%s",
        (tenant_id, run_id),
        one=True,
    )
    if not r:
        raise err(404, "NOT_FOUND", "No such optimization run.")
    return r


def _freshness(tenant_id: str, r: dict[str, Any]) -> dict[str, Any]:
    row = BL.get_row(tenant_id, r["baseline_id"])
    st = SV.baseline_stale(tenant_id, row)
    if st["stale"]:
        return {"stale": True, "reason": f"baseline sources changed: {st['reason']}"}
    if (
        eligibility.version(eligibility.effective(tenant_id))
        != r["eligibility_version"]
    ):
        return {"stale": True, "reason": "the lever eligibility register changed"}
    if r["engine_version"] != S.ENGINE_VERSION:
        return {
            "stale": True,
            "reason": f"engine {r['engine_version']} → {S.ENGINE_VERSION}",
        }
    return {"stale": False, "reason": None}


def _cand_out(c: dict[str, Any], full: bool = False) -> dict[str, Any]:
    rc = c["receipt"]
    out = {
        "candidate_id": c["id"],
        "candidate_key": c["candidate_key"],
        "objective": c["objective"],
        "objective_label": (registry.OBJECTIVES.get(c["objective"]) or {}).get("label"),
        "primary": c["primary_option"],
        "status": c["status"],
        "duplicate_of": c["duplicate_of"],
        "dominated_by": c["dominated_by"],
        "candidate_hash": c["candidate_hash"],
        "receipt_hash": c["receipt_hash"],
        "verdict": rc["verdict"],
        "hard_failures": rc["hard_failures"],
        "qualifications": rc["qualifications"],
        "verified": c["verified"],
        "label": {
            "VERIFIED": "Simulation · verified feasible option",
            "NO_ACTION_REQUIRED": "No intervention required",
            "BLOCKED": "Blocked — a hard control fails",
            "DUPLICATE": "Same as another option",
        }[c["status"]],
    }
    if full:
        out["receipt"] = rc
        out["lever_values"] = c["lever_values"]
    return out


def get_run(tenant_id: str, user_id: str, run_id: str) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading a liquidity optimization")
    r = _run_row(tenant_id, run_id)
    cands = store.q(
        "SELECT * FROM fpa_opt_candidate WHERE tenant_id=%s AND run_id=%s ORDER BY id",
        (tenant_id, run_id),
    )
    p = _problem(tenant_id, r["problem_id"])
    sub = store.q(
        "SELECT s.*, d.route, d.decided_by, d.decided_at FROM fpa_opt_submission s LEFT JOIN fpa_opt_decision d "
        "ON d.tenant_id=s.tenant_id AND d.submission_id=s.id WHERE s.tenant_id=%s AND s.run_id=%s",
        (tenant_id, run_id),
    )
    fresh = _freshness(tenant_id, r)
    return {
        "run_id": r["id"],
        "problem_id": r["problem_id"],
        "title": p["title"],
        "revision": r["revision"],
        "project_id": r["project_id"],
        "baseline_id": r["baseline_id"],
        "base_hash": r["base_hash"],
        "eligibility_version": r["eligibility_version"],
        "run_status": r["run_status"],
        "solver_status": r["solver_status"],
        "verification_status": r["verification_status"],
        "optimality_claim": r["optimality_claim"],
        "business_eligibility": r["business_eligibility"],
        "outcome": "STALE_SOURCE_VERSION" if fresh["stale"] else r["outcome"],
        "recorded_outcome": r["outcome"],
        "freshness": fresh,
        "input_hash": r["input_hash"],
        "result_hash": r["result_hash"],
        "immutable_run_hash": r["immutable_run_hash"],
        "engine_version": r["engine_version"],
        "solver_build": r["solver_build"],
        "resource_usage": r["resource_usage"],
        "error_code": r["error_code"],
        "created_by": r["created_by"],
        "created_at": r["created_at"],
        "result": r["result"],
        "candidates": [_cand_out(c) for c in cands],
        "submissions": sub,
        "currency": r["result"].get("currency"),
        "is_official": False,
        "disclosure": {
            "method": "LP surrogate",
            "solver": OPT.SOLVER,
            "engine_version": r["engine_version"],
            "optimality": "Verified feasible options; the best of the evaluated options, not a proven global "
            "optimum.",
            "terminal_obligations": "Deferred capex lands inside the modelled months (P0 refuses later "
            "deferrals); nothing beyond the last modelled month is modelled.",
            "stress": "No downside stress has been run on these options unless a scenario revision is pinned.",
            "operational": "Financially feasible only; operational feasibility not certified.",
        },
    }


def run_verification(tenant_id: str, user_id: str, run_id: str) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading a liquidity optimization")
    _run_row(tenant_id, run_id)
    cands = store.q(
        "SELECT id, candidate_key, status, receipt, receipt_hash, candidate_hash FROM fpa_opt_candidate "
        "WHERE tenant_id=%s AND run_id=%s ORDER BY id",
        (tenant_id, run_id),
    )
    return {
        "run_id": run_id,
        "receipts": cands,
        "verifier_version": verifier.VERIFIER_VERSION,
    }


def _candidate(tenant_id: str, cid: str) -> dict[str, Any]:
    c = store.q(
        "SELECT * FROM fpa_opt_candidate WHERE tenant_id=%s AND id=%s",
        (tenant_id, cid),
        one=True,
    )
    if not c:
        raise err(404, "NOT_FOUND", "No such optimization candidate.")
    return c


def candidate_evidence(tenant_id: str, user_id: str, cid: str) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading a liquidity optimization")
    c = _candidate(tenant_id, cid)
    r = _run_row(tenant_id, c["run_id"])
    row = BL.get_row(tenant_id, r["baseline_id"])
    rev = _revision(tenant_id, r["problem_id"], r["revision"])
    return {
        "candidate": _cand_out(c, full=True),
        "run": {
            k: r[k]
            for k in (
                "id",
                "input_hash",
                "result_hash",
                "immutable_run_hash",
                "solver_build",
                "engine_version",
                "created_at",
                "created_by",
            )
        },
        "problem_revision": _revision_out(rev),
        "baseline": BL._row_out(row),  # noqa: SLF001
        "freshness": _freshness(tenant_id, r),
        "is_official": False,
    }


def compare_candidate(tenant_id: str, user_id: str, cid: str) -> dict[str, Any]:
    """The candidate with its siblings of the same run (same frozen source, policy and period by construction)."""
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "Reading a liquidity optimization")
    c = _candidate(tenant_id, cid)
    sib = store.q(
        "SELECT * FROM fpa_opt_candidate WHERE tenant_id=%s AND run_id=%s ORDER BY id",
        (tenant_id, c["run_id"]),
    )
    rows = []
    for x in sib:
        o = x["verified"]["objectives"]
        rows.append(
            {
                "candidate_id": x["id"],
                "candidate_key": x["candidate_key"],
                "status": x["status"],
                "dominated_by": x["dominated_by"],
                "intervention": o["min_intervention_amount"]["candidate"],
                "ebitda_change": o["min_ebitda_disruption"]["candidate"],
                "net_cash_end": o["max_net_cash_end"]["candidate"],
                "selected": x["id"] == cid,
            }
        )
    return {"run_id": c["run_id"], "rows": rows, "same_source": True}


# ----------------------------------------------------------------------------------------------- Work hand-over


def _reverify(tenant_id: str, c: dict[str, Any]) -> dict[str, Any]:
    r = _run_row(tenant_id, c["run_id"])
    rev = _revision(tenant_id, r["problem_id"], r["revision"])
    d = rev["definition"]
    row = BL.get_row(tenant_id, r["baseline_id"])
    records, ev_now = eligibility.snapshot(tenant_id)
    scenario = (
        _scenario(tenant_id, d["scenario_ref"], row) if d.get("scenario_ref") else None
    )
    stale = SV.baseline_stale(tenant_id, row)
    inp = verifier.problem_input(row, scenario)
    base = S.run(inp)
    window = list(row["periods_reported_covered"])
    cand_inp = _cand_input(inp, base, c["lever_values"], d.get("defer_months"))
    cand = S.run(cand_inp)
    v = verifier.verify(
        row=row,
        scenario=scenario,
        definition=d,
        records=records,
        eligibility_version=rev["eligibility_version"],
        current_eligibility_version=ev_now,
        baseline_stale=stale,
        values=c["lever_values"],
        reported={
            "base_hash": base.input_hash,
            "objective_value": c["receipt"]["recomputed_objective"],
            "kpis_after": {k: cand.kpi(k) for k in OPT._VERIFY_KPIS},  # noqa: SLF001
        },
        objective=c["objective"],
    )
    rc = v["receipt"]
    same = rc["output_hash"] == c["receipt"]["output_hash"]
    return {
        "verdict": rc["verdict"] if same else "FAIL",
        "hard_failures": rc["hard_failures"]
        + ([] if same else ["CANDIDATE_HASH_DRIFT"]),
        "qualifications": rc["qualifications"],
        "receipt_hash": rc["receipt_hash"],
        "output_hash": rc["output_hash"],
        "checked_at": _now(),
        "run": r,
        "window": window,
    }


def _decision_owner(tenant_id: str, submitter: str, wanted: str | None) -> str:
    from auto_ontology.server.work import permissions  # noqa: PLC0415

    if wanted:
        if "fpa:optimization:approve" not in permissions.permissions_of(
            tenant_id, wanted
        ):
            raise err(
                422,
                "INVALID_DECISION_OWNER",
                "The decision owner must hold the optimization decision authority (Head of FP&A).",
            )
        if wanted == submitter:
            raise err(
                403,
                "SEGREGATION_OF_DUTIES",
                "The submitter cannot be the decision owner of their own proposal.",
            )
        return wanted
    heads = [
        u for u in permissions.people_with_role(tenant_id, "head_fpa") if u != submitter
    ]
    if not heads:
        raise err(
            409,
            "NO_INDEPENDENT_DECIDER",
            "No Head of FP&A other than you can decide this proposal: ask your administrator to assign one.",
        )
    return heads[0]


def submit(
    tenant_id: str, user_id: str, cid: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Hand one verified candidate to a person in Work as a DRAFT proposal (spec §11.1). Re-verified first; nothing is
    approved, published or changed in the plan."""
    s = common.scope(tenant_id, user_id, "fpa:optimization:submit")
    common.require_enabled("submit")
    common.need_group(s, "Submitting a liquidity proposal")
    c = _candidate(tenant_id, cid)
    run_row = _run_row(tenant_id, c["run_id"])
    if run_row["outcome"] == "NO_ACTION_REQUIRED":
        raise err(
            409,
            "NO_ACTION_REQUIRED",
            "The problem's own objective needs no intervention: nothing is proposed. Solve a revision whose "
            "objective asks for more (e.g. maximise net cash) to propose an option.",
        )
    if c["status"] != "VERIFIED":
        raise err(
            409,
            "NOT_VERIFIED",
            "Only an independently verified option can be submitted: this one is "
            f"{c['status']}. No approval-ready recommendation exists for it.",
        )
    rationale = str(body.get("rationale") or "").strip()
    if len(rationale) < 10:
        raise err(
            422,
            "MISSING_INPUT",
            "Give a rationale of at least 10 characters (why this option).",
        )
    rv = _reverify(tenant_id, c)
    if rv["verdict"] != "PASS":
        code = (
            "STALE_SOURCE_VERSION"
            if "SOURCE_CURRENT" in rv["hard_failures"]
            else "HARD_CONTROL_FAILED"
        )
        raise err(
            409,
            code,
            f"Re-verification failed ({', '.join(rv['hard_failures'])}): the option cannot be submitted.",
            hard_failures=rv["hard_failures"],
        )
    r = rv["run"]
    project_id = body.get("project_id") or r["project_id"]
    if project_id:
        _project_visible(tenant_id, user_id, project_id)
    owner = _decision_owner(tenant_id, user_id, body.get("decision_owner"))
    key = str(body.get("idempotency_key") or "")
    req = store.sha256({"cid": cid, "r": rationale, "p": project_id, "o": owner})
    ccy = r["result"].get("currency") or common.ccy(tenant_id)
    brief = _brief_text(c, r, ccy)

    def go() -> dict[str, Any]:
        from auto_ontology.server.work import items  # noqa: PLC0415

        with store.tx() as cur:
            if cur.execute(
                "SELECT 1 FROM fpa_opt_submission WHERE tenant_id=%s AND candidate_id=%s",
                (tenant_id, cid),
            ).fetchone():
                raise err(
                    409, "ALREADY_SUBMITTED", "This option was already submitted."
                )
            title = f"Review a proposed financial intervention · {(c['verified'].get('window_label') or '')}"[
                :200
            ]
            # the insert mirrors work.items.create: the review task is routed by policy to the decision owner
            wi = cur.execute(
                """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, state, priority,
                       human_owner_id, created_by, labels, impact, source_system, source_id)
                   VALUES (%s,'task',%s,%s,'budgeting_fpa',%s,'READY',2,%s,%s,%s,%s,'frontier',%s) RETURNING *""",
                (
                    tenant_id,
                    title,
                    brief[:4000],
                    project_id,
                    owner,
                    user_id,
                    ["optimization", "draft proposal"],
                    store.j(
                        {
                            "optimization_candidate": cid,
                            "run": c["run_id"],
                            "candidate_hash": c["candidate_hash"],
                            "receipt_hash": c["receipt_hash"],
                            "is_official": False,
                            "is_approved_target": False,
                        }
                    ),
                    f"optimization:{cid}",
                ),
            ).fetchone()
            cur.execute(
                "INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, "
                "assigned_by) VALUES (%s,%s,'human',%s,'accountable',%s)",
                (tenant_id, wi["id"], owner, user_id),
            )
            sid = store.next_id(cur, tenant_id, "fpa_opt_submission", "osub")
            cur.execute(
                "INSERT INTO fpa_opt_submission (tenant_id, id, candidate_id, run_id, project_id, work_item_id, "
                "decision_owner, candidate_hash, receipt_hash, status, rationale, submitted_by) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,'DRAFT_PROPOSAL',%s,%s)",
                (
                    tenant_id,
                    sid,
                    cid,
                    c["run_id"],
                    project_id,
                    wi["id"],
                    owner,
                    c["candidate_hash"],
                    c["receipt_hash"],
                    rationale[:1000],
                    user_id,
                ),
            )
            store.event(
                cur,
                tenant_id,
                "task_created",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-submission:{sid}",
                work_item_id=wi["id"],
                after_state="READY",
                payload={
                    "title": title,
                    "owner": owner,
                    "type": "task",
                    "origin": "optimization",
                },
            )
            ev = store.event(
                cur,
                tenant_id,
                "optimization_candidate_submitted_for_review",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-submission:{sid}",
                work_item_id=wi["id"],
                origin_service="optimization",
                reason=rationale[:300],
                after_state="AWAITING_HUMAN_DECISION",
                payload={
                    "submission": sid,
                    "candidate": cid,
                    "run": c["run_id"],
                    "candidate_hash": c["candidate_hash"],
                    "receipt_hash": c["receipt_hash"],
                    "reverification": rv["receipt_hash"],
                    "decision_owner": owner,
                    "project": project_id,
                    "is_approved_target": False,
                    "is_official": False,
                },
                idempotency_key=key,
            )
            items.notify(
                cur,
                tenant_id,
                owner,
                wi["id"],
                "assigned",
                f"New decision for you: {title}",
                f"assigned:{wi['id']}:{owner}",
            )
            resp = {
                "submission_id": sid,
                "status": "DRAFT_PROPOSAL",
                "work_item_id": wi["id"],
                "decision_owner": owner,
                "event_id": ev["id"],
                "project_id": project_id,
                "next": "AWAITING_HUMAN_DECISION: the decision owner reviews it in the Task Cockpit. A W01 target "
                "proposal referencing it still goes through the W01 G1 gate; nothing is approved or published here.",
                "is_approved_target": False,
                "is_official": False,
            }
            common.remember(cur, tenant_id, key, f"submit:{cid}", req, user_id, resp)
        return resp

    return common.once(tenant_id, key, f"submit:{cid}", req, go)


ROUTES = ("ACCEPT_AS_TARGET_INPUT", "REQUEST_REVISION", "REJECT")


def decide(
    tenant_id: str, user_id: str, sub_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """The decision owner's recorded decision on a submitted option (spec §11.3). Hard controls are re-checked on the
    exact candidate hash; no business authority overrides a failed hard control or a stale source."""
    s = common.scope(tenant_id, user_id, "fpa:optimization:approve")
    common.require_enabled("submit")
    common.need_group(s, "Deciding a liquidity proposal")
    sub = store.q(
        "SELECT * FROM fpa_opt_submission WHERE tenant_id=%s AND id=%s",
        (tenant_id, sub_id),
        one=True,
    )
    if not sub:
        raise err(404, "NOT_FOUND", "No such submission.")
    if sub["submitted_by"] == user_id:
        raise err(
            403,
            "SEGREGATION_OF_DUTIES",
            "Whoever submitted a proposal cannot decide it: the decision owner does.",
        )
    route = str(body.get("route") or "")
    if route not in ROUTES:
        raise err(422, "UNKNOWN_ROUTE", f"The routes are {', '.join(ROUTES)}.")
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 10:
        raise err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    if body.get("override_hard_controls"):
        raise err(
            403,
            "HARD_CONTROL_NOT_OVERRIDABLE",
            "Hard financial controls cannot be overridden by any business authority.",
        )
    key = str(body.get("idempotency_key") or "")
    req = store.sha256({"sub": sub_id, "route": route, "reason": reason})
    hit = common._replay(tenant_id, key, f"decide:{sub_id}", req)  # noqa: SLF001
    if hit:
        return hit
    if store.q(
        "SELECT 1 FROM fpa_opt_decision WHERE tenant_id=%s AND submission_id=%s",
        (tenant_id, sub_id),
        one=True,
    ):
        raise err(
            409, "ALREADY_DECIDED", "This proposal already has a recorded decision."
        )
    c = _candidate(tenant_id, sub["candidate_id"])
    if c["candidate_hash"] != sub["candidate_hash"]:
        raise err(
            409, "STALE_SOURCE_VERSION", "The candidate is not the one submitted."
        )
    rv = _reverify(tenant_id, c)
    override = False
    if route == "ACCEPT_AS_TARGET_INPUT":
        if rv["verdict"] != "PASS":
            code = (
                "STALE_SOURCE_VERSION"
                if "SOURCE_CURRENT" in rv["hard_failures"]
                else "HARD_CONTROL_FAILED"
            )
            raise err(
                409,
                code,
                f"Re-verification failed ({', '.join(rv['hard_failures'])}): it cannot be accepted. Request a "
                "revision or reject it.",
                hard_failures=rv["hard_failures"],
            )
        quals = rv["qualifications"]
        if quals:
            if body.get("acknowledge_qualifications") is not True:
                raise err(
                    422,
                    "QUALIFICATIONS_NOT_ACKNOWLEDGED",
                    f"Acknowledge the qualifications ({', '.join(quals)}) to accept it as a conditional target "
                    "input.",
                    qualifications=quals,
                )
            if "fpa:optimization:override:business" not in s.perms:
                raise err(
                    403,
                    "ACCESS_DENIED",
                    "Accepting a qualified option is a business override: your role does not allow it.",
                )
            override = True

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            did = store.next_id(cur, tenant_id, "fpa_opt_decision", "odec")
            cur.execute(
                "INSERT INTO fpa_opt_decision (tenant_id, id, submission_id, route, reason, business_override, "
                "candidate_hash, reverification, decided_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    sub_id,
                    route,
                    reason[:1000],
                    override,
                    c["candidate_hash"],
                    store.j(
                        {k: v for k, v in rv.items() if k not in ("run", "window")}
                    ),
                    user_id,
                ),
            )
            ev = store.event(
                cur,
                tenant_id,
                "optimization_decision_recorded",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-submission:{sub_id}",
                work_item_id=sub["work_item_id"],
                origin_service="optimization",
                reason=reason[:300],
                before_state="AWAITING_HUMAN_DECISION",
                after_state=route,
                payload={
                    "decision": did,
                    "submission": sub_id,
                    "candidate": c["id"],
                    "candidate_hash": c["candidate_hash"],
                    "reverification": rv["receipt_hash"],
                    "business_override": override,
                    "qualifications": rv["qualifications"],
                    "project": sub["project_id"],
                    "is_approved_target": False,
                    "is_official": False,
                },
                idempotency_key=key,
            )
            resp = {
                "decision_id": did,
                "route": route,
                "business_override": override,
                "event_id": ev["id"],
                "is_approved_target": False,
                "is_official": False,
                "next": {
                    "ACCEPT_AS_TARGET_INPUT": "Recorded as evidence for the W01 G1 target decision. It is not an "
                    "approved target, budget or forecast; the W01 gates decide those.",
                    "REQUEST_REVISION": "The analyst saves a new problem revision and solves again.",
                    "REJECT": "The option is closed; the run and its evidence stay in the audit trail.",
                }[route],
            }
            common.remember(cur, tenant_id, key, f"decide:{sub_id}", req, user_id, resp)
        return resp

    return common.once(tenant_id, key, f"decide:{sub_id}", req, go)


def _brief_text(c: dict[str, Any], r: dict[str, Any], ccy: str) -> str:
    """A short, deterministic decision brief (no model): every figure is a field of the verified result."""
    v = c["verified"]
    o = v["objectives"]
    t = v["lever_totals"]
    lines = [
        "Business question: which permitted levers keep every entity at or above its cash floor "
        f"({v['window_label']}).",
        f"Selected option: {(registry.OBJECTIVES.get(c['objective']) or {}).get('label')} "
        f"({c['candidate_key']}, candidate {c['id']}).",
        f"Capex deferred: {_money(t['capex_defer'], ccy)}; discretionary opex reduced: "
        f"{_money(t['discretionary_opex_reduce'], ccy)}.",
        f"Group net cash at the last modelled month: {_money(o['max_net_cash_end']['candidate'], ccy)} "
        f"(no action: {_money(o['max_net_cash_end']['baseline'], ccy)}).",
        f"EBITDA change over the reporting months: {_money(o['min_ebitda_disruption']['candidate'], ccy)}.",
        f"Hard checks: {c['receipt']['verdict']} (independent re-run). Qualifications: "
        f"{', '.join(c['receipt']['qualifications']) or 'none'}.",
        f"Evidence: run {r['id']} · input {r['input_hash'][:12]} · candidate {c['candidate_hash'][:12]} · "
        f"receipt {c['receipt_hash'][:12]}.",
        "Routes: accept as target input · request revision · reject. Not an approved target, budget or forecast.",
    ]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------- Project Space


def project_references(tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """Project Space references (Artifacts & Evidence): the submitted options and their decisions, as references with
    their hashes — never copied figures."""
    try:
        store.ensure()
        rows = store.q(
            """SELECT s.*, d.route, d.decided_by, d.decided_at, c.candidate_key FROM fpa_opt_submission s
                 JOIN fpa_opt_candidate c ON c.tenant_id=s.tenant_id AND c.id=s.candidate_id
                 LEFT JOIN fpa_opt_decision d ON d.tenant_id=s.tenant_id AND d.submission_id=s.id
                WHERE s.tenant_id=%s AND s.project_id=%s ORDER BY s.submitted_at""",
            (tenant_id, project_id),
        )
    except Exception:  # noqa: BLE001 — a missing optimization store is an absent reference, never an error page
        log.warning(
            "optimization references unreadable for %s", tenant_id, exc_info=True
        )
        return []
    return [
        {
            "type": "optimization_candidate",
            "ref": r["candidate_id"],
            "title": f"Liquidity option {r['candidate_key']} · run {r['run_id']}",
            "status": (
                f"decided: {r['route']}"
                if r["route"]
                else "draft proposal (awaiting the decision owner)"
            ),
            "hash": r["candidate_hash"],
            "version": f"run {r['run_id']} · receipt {r['receipt_hash'][:12]}",
            "owner": r["decision_owner"],
            "at": r["submitted_at"],
            "note": r["rationale"],
        }
        for r in rows
    ]


def latest_run_id(tenant_id: str) -> str | None:
    r = store.q(
        "SELECT id FROM fpa_opt_run WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )
    return r["id"] if r else None
