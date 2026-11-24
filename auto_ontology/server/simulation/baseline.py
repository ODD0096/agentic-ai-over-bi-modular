"""The immutable simulation baseline (spec 01 §4, slice SIM-B).

A baseline is resolved from an **explicitly chosen** forecast or outlook version (never "the newest draft"), the closed
actuals at the cutoff and the organisation's treasury policies, through the existing model builder
(``fpa/model.build_input``). The resolver:

1. reads the cutoff (the last closed month) and refuses a fiscal year that contains a closed month;
2. computes the calculation window: the months from the cutoff + 1 to the fiscal year's December (for cutoff 2026-10
   and FY2027: 2026-11 … 2027-12, 14 months) and the reported months (FY2027: 2027-01 … 2027-12);
3. measures which of those months the chosen version actually covers for **every** entity (revenue path, required
   drivers, the optional drivers it carries, workforce rows) — the longest unbroken run from the cutoff. Nothing is
   zero-filled or carried forward:

   - the bridge months before the fiscal year not covered → ``BLOCKED`` / ``BRIDGE_MISSING``;
   - fiscal-year months not covered → coverage ``PARTIAL``: the run covers what exists, full-year totals are
     ``UNAVAILABLE`` and the missing months are listed (``FY_COVERAGE_GAP``);
4. freezes the trimmed engine input in ``fpa_simulation_baseline`` (with its input hash), runs the engine once and
   records the tie-out checks; a failed hard check → ``BLOCKED``;
5. states the basis honestly: ``APPROVED_OUTLOOK`` only for an approved/published outlook version while the forecast
   readiness says an outlook was released; anything else is a ``QUALIFIED_PLANNING_BRIDGE`` labelled
   "Working estimate · Not approved". Uncertified warehouse data, a missing released outlook and absent opening lines
   are listed as limitations: the status is then ``QUALIFIED``, never ``VALIDATED``.

The same content resolves to the same baseline row (idempotent); a changed source gives a new baseline, and every run
on the old one reads as stale (``staleness``), while the old row stays as it was.
"""

from __future__ import annotations

import calendar
import logging
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import data, model, provenance, settings
from auto_ontology.server.fpa import scope as sc

from . import store

log = logging.getLogger(__name__)

BRIDGE_LABEL = "Working estimate · Not approved"
REVENUE_PAIR = ("volume", "price")


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def month_label(period: str) -> str:
    return f"{calendar.month_abbr[int(period[5:7])]} {period[:4]}"


def fy_periods(fiscal_year: int) -> list[str]:
    return [f"{fiscal_year}-{m:02d}" for m in range(1, 13)]


def calc_periods(cutoff: str, fiscal_year: int) -> list[str]:
    out, p = [], S.add_months(cutoff, 1)
    while p <= f"{fiscal_year}-12":
        out.append(p)
        p = S.add_months(p, 1)
    return out


def _period_covered(inp: S.ModelInput, p: str) -> list[str]:
    """What the version lacks for month ``p`` (empty: every entity has every input the engine reads)."""
    gaps: list[str] = []
    for ent in inp.entities:
        d = ent.drivers
        if all(k in d for k in REVENUE_PAIR):
            gaps += [f"{ent.entity_id}:{k}" for k in REVENUE_PAIR if p not in d[k]]
        elif "revenue" in d:
            if p not in d["revenue"]:
                gaps.append(f"{ent.entity_id}:revenue")
        else:
            gaps.append(f"{ent.entity_id}:revenue path")
        gaps += [
            f"{ent.entity_id}:{k}" for k in S.REQUIRED_DRIVERS if p not in d.get(k, {})
        ]
        gaps += [
            f"{ent.entity_id}:{k}"
            for k in S.OPTIONAL_DRIVERS
            if k in d and p not in d[k]
        ]
        wf = inp.workforce.get(ent.entity_id)
        if wf is None or p not in wf:
            gaps.append(f"{ent.entity_id}:workforce")
    return gaps


def trim(inp: S.ModelInput, periods: list[str]) -> S.ModelInput:
    """The input restricted to ``periods`` (no value outside the calculation window is kept)."""
    keep = set(periods)
    out = inp.copy()
    out.periods = list(periods)
    for ent in out.entities:
        ent.drivers = {
            k: {p: v for p, v in s.items() if p in keep} for k, s in ent.drivers.items()
        }
        ent.drivers = {k: s for k, s in ent.drivers.items() if s}
    out.workforce = {
        e: {p: r for p, r in rows.items() if p in keep}
        for e, rows in out.workforce.items()
    }
    if periods:
        first = periods[0]
        for e, rows in inp.workforce.items():
            if first in rows and "opening_fte" in rows[first]:
                out.workforce[e][first]["opening_fte"] = rows[first]["opening_fte"]
    out.capex = {
        e: {p: v for p, v in rows.items() if p in keep} for e, rows in out.capex.items()
    }
    return out


def _metric_versions(tenant_id: str) -> dict[str, Any]:
    try:
        from auto_ontology.server.metrics import registry  # noqa: PLC0415

        org = registry.for_tenant(sc.tenant_of(tenant_id))
        out: dict[str, Any] = {}
        for m in (
            "revenue",
            "ebitda",
            "ebitda_margin",
            "net_profit",
            "cash",
            "net_debt",
        ):
            v = org.current(m)
            out[m] = v.version if v is not None else None
        return out
    except Exception as exc:  # noqa: BLE001 — an unreadable registry is a stated gap, never a guessed version
        return {"unavailable": type(exc).__name__}


def _readiness(tenant_id: str) -> dict[str, Any]:
    try:
        from auto_ontology.server.fpa import forecast  # noqa: PLC0415

        r = forecast.readiness(tenant_id)
        return {
            "state": r["state"],
            "outlook_released": r["outlook_released"],
            "official_runs": len(r.get("official_runs") or []),
            "needs": r.get("needs"),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "state": "UNAVAILABLE",
            "outlook_released": False,
            "official_runs": 0,
            "needs": f"readiness unreadable ({type(exc).__name__})",
        }


def _official(plan: dict[str, Any], rd: dict[str, Any]) -> bool:
    """APPROVED_OUTLOOK needs both halves (spec 01 §4.1): an approved/published outlook version (W02 release) AND an
    official Predictive Intelligence run. Neither a model, a forecast screen nor an approved row alone is enough."""
    return (
        plan["kind"] == "outlook"
        and plan["status"] in ("approved", "published")
        and bool(rd["outlook_released"])
        and int(rd.get("official_runs") or 0) > 0
    )


def _opening_absent(tenant_id: str, cutoff: str) -> dict[str, list[str]]:
    """Per entity, the balance-sheet lines with no row at the cutoff (the builder reads them as 0: disclosed)."""
    present: dict[str, set[str]] = {}
    for r in data.read(tenant_id, "bs_balance"):
        if r["period"] == cutoff:
            present.setdefault(r["entity_id"], set()).add(r["line"])
    out = {}
    for e in data.read(tenant_id, "legal_entity"):
        have = present.get(e["entity_id"], set())
        out[e["entity_id"]] = sorted(ln for ln in S.BS_LINES if ln not in have)
    return out


def candidates(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    """The forecast and outlook versions a baseline can be resolved from, with their status and stored coverage. No
    default is picked: a person chooses (spec 01 §1.1 hazard: the newest draft is not an approved baseline)."""
    plans = store.q(
        "SELECT id, kind, status, fiscal_year, name, cutoff, version, created_at FROM fpa_plan "
        "WHERE tenant_id=%s AND kind IN ('forecast','outlook') AND status <> 'superseded' "
        "ORDER BY created_at",
        (tenant_id,),
    )
    cov = {
        r["plan_id"]: r
        for r in store.q(
            "SELECT plan_id, min(period) AS first, max(period) AS last, count(*) AS n FROM fpa_driver_value "
            "WHERE tenant_id=%s GROUP BY plan_id",
            (tenant_id,),
        )
    }
    rd = _readiness(tenant_id)
    out = []
    for p in plans:
        c = cov.get(p["id"]) or {}
        official = _official(p, rd)
        out.append(
            {
                "plan_id": p["id"],
                "name": p["name"],
                "kind": p["kind"],
                "status": p["status"],
                "fiscal_year": p["fiscal_year"],
                "version": p["version"],
                "driver_periods": {
                    "first": c.get("first"),
                    "last": c.get("last"),
                    "values": c.get("n", 0),
                },
                "basis": "APPROVED_OUTLOOK"
                if official
                else "QUALIFIED_PLANNING_BRIDGE",
                "label": f"Released outlook · {p['name']}"
                if official
                else BRIDGE_LABEL,
            }
        )
    return {
        "cutoff": data.cutoff(tenant_id),
        "outlook_readiness": rd,
        "candidates": out,
        "note": "Choose the version explicitly: no draft is used as a baseline by default.",
    }


def _resolve_content(
    tenant_id: str, plan: dict[str, Any], fiscal_year: int
) -> dict[str, Any]:
    """Everything a baseline row holds, computed from the current sources (pure read; nothing is written)."""
    cut = data.cutoff(tenant_id)
    blockers: list[dict[str, Any]] = []
    limitations: list[str] = []
    if not cut:
        raise _err(
            409,
            "BLOCKED",
            "No closed month in the warehouse: a baseline needs closed actuals.",
        )
    if fiscal_year <= int(cut[:4]):
        raise _err(
            422,
            "FY_HAS_CLOSED_MONTHS",
            f"FY{fiscal_year} contains closed months (cutoff {cut}): simulate a "
            "fiscal year after the cutoff year. Closed months are actuals, never simulated.",
        )
    calc = calc_periods(cut, fiscal_year)
    reported = fy_periods(fiscal_year)
    bridge = [p for p in calc if p < reported[0]]
    rd = _readiness(tenant_id)
    official = _official(plan, rd)
    basis = "APPROVED_OUTLOOK" if official else "QUALIFIED_PLANNING_BRIDGE"
    prov = provenance.describe(tenant_id)
    versions = {
        "engine": S.ENGINE_VERSION,
        "settings": settings.current(tenant_id)["version"],
        "metrics": _metric_versions(tenant_id),
        "plan": {
            "id": plan["id"],
            "status": plan["status"],
            "version": plan["version"],
        },
    }
    inp: S.ModelInput | None = None
    covered: list[str] = []
    gaps: dict[str, list[str]] = {}
    try:
        full = model.build_input(tenant_id, plan["id"])
        full.periods = list(calc)
        for p in calc:
            g = _period_covered(full, p)
            if g:
                gaps[p] = g
                break
            covered.append(p)
        inp = trim(full, covered) if covered else None
    except data.NeedsSetup as exc:
        blockers.append({"code": "MISSING_INPUT", "message": str(exc)})
    except S.EngineInputError as exc:
        blockers.append(
            {
                "code": getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT",
                "message": str(exc),
            }
        )
    reported_covered = [p for p in covered if p in reported]
    missing_reported = [p for p in reported if p not in covered]
    if not blockers:
        if any(p not in covered for p in bridge):
            first_gap = next(p for p in bridge if p not in covered)
            blockers.append(
                {
                    "code": "BRIDGE_MISSING",
                    "message": f"No bridge for {first_gap}: the version {plan['id']} does not cover every entity's "
                    f"inputs for the months between the cutoff {cut} and FY{fiscal_year} "
                    f"({', '.join(gaps.get(first_gap, [])[:4])}). The FY{fiscal_year} simulation needs "
                    "a released outlook or a versioned working bridge.",
                    "periods": bridge,
                }
            )
        elif not reported_covered:
            blockers.append(
                {
                    "code": "FY_COVERAGE_GAP",
                    "message": f"The version {plan['id']} covers no month of "
                    f"FY{fiscal_year}.",
                    "periods": reported,
                }
            )
    if missing_reported and not blockers:
        first = missing_reported[0]
        limitations.append(
            f"FY{fiscal_year} coverage is partial: {plan['id']} has inputs through "
            f"{month_label(reported_covered[-1])} only; {', '.join(month_label(p) for p in missing_reported)} are not "
            f"covered ({', '.join(gaps.get(first, [])[:3])}…). Full-year totals and the December position are "
            "UNAVAILABLE; nothing is extrapolated."
        )
    if basis == "QUALIFIED_PLANNING_BRIDGE":
        limitations.append(
            f"The bridge {month_label(bridge[0])}–{month_label(bridge[-1])} and the FY{fiscal_year} inputs come from "
            f"{plan['name']} ({plan['status']}): {BRIDGE_LABEL}. It is not an official FY{cut[:4]} outlook "
            f"(forecast readiness: {rd['state']})."
            if bridge
            else f"The inputs come from {plan['name']} ({plan['status']}): {BRIDGE_LABEL}."
        )
    if not prov["certified"]:
        limitations.append(
            f"Actuals through {month_label(cut)}: {prov['label']} ({prov['tier']}), not certified "
            "by Finance."
        )
    if inp is not None and not inp.eliminations:
        limitations.append(
            "Group figures are the sum of the entities with the cash-pool elimination only: no other "
            "intercompany elimination is configured, so group revenue may include intra-group sales."
        )
    checks: list[dict[str, Any]] = []
    base_hash = None
    if inp is not None and not blockers:
        absent = {e: ln for e, ln in _opening_absent(tenant_id, cut).items() if ln}
        no_bs = [e for e, ln in absent.items() if len(ln) == len(S.BS_LINES)]
        if no_bs:
            blockers.append(
                {
                    "code": "OPENING_BS_MISSING",
                    "message": "No opening balance sheet at the cutoff for "
                    + ", ".join(no_bs)
                    + ": the model would start from zero. Nothing is zero-filled.",
                }
            )
        elif absent:
            limitations.append(
                "Opening balance-sheet lines with no row at the cutoff (read as 0 by the model "
                "builder): "
                + "; ".join(f"{e}: {', '.join(ln)}" for e, ln in sorted(absent.items()))
                + "."
            )
    if inp is not None and not blockers:
        try:
            res = S.run(inp)
            base_hash = res.input_hash
            checks = [
                {
                    k: c.get(k)
                    for k in ("control_id", "status", "max_abs_diff", "tolerance")
                }
                for c in res.checks
            ]
            if not res.ok:
                blockers.append(
                    {
                        "code": "HARD_CONTROL_FAILED",
                        "message": "The baseline does not tie out: "
                        + ", ".join(
                            c["control_id"] for c in res.checks if c["status"] != "PASS"
                        )
                        + ".",
                    }
                )
        except S.EngineInputError as exc:
            blockers.append(
                {
                    "code": getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT",
                    "message": str(exc),
                }
            )
    status = (
        "BLOCKED" if blockers else ("VALIDATED" if not limitations else "QUALIFIED")
    )
    coverage = (
        "NONE"
        if not reported_covered
        else ("COMPLETE" if not missing_reported else "PARTIAL")
    )
    fingerprint = S.hash_obj(
        {
            "base_hash": base_hash,
            "plan": versions["plan"],
            "settings": versions["settings"],
            "metrics": versions["metrics"],
            "engine": S.ENGINE_VERSION,
            "cutoff": cut,
            "fy": fiscal_year,
            "blockers": [b["code"] for b in blockers],
        }
    )
    refs = {
        "closed_actuals_ref": {
            "source": "warehouse via the budgeting_fpa binding",
            "cutoff": cut,
            "provenance_tier": prov["tier"],
            "certified": prov["certified"],
        },
        "bridge_ref": {
            "kind": basis,
            "artifact_id": plan["id"],
            "version": plan["version"],
            "status": plan["status"],
            "periods": bridge,
            "label": BRIDGE_LABEL if basis != "APPROVED_OUTLOOK" else plan["name"],
        },
        "prediction_ref": None,
        "outlook_readiness": rd,
        "calendar_ref": f"calendar-months · FY = calendar year {fiscal_year}",
        "policy_version": f"fpa-settings-v{versions['settings']}",
    }
    return {
        "fiscal_year": fiscal_year,
        "actuals_cutoff": cut,
        "basis": basis,
        "status": status,
        "coverage": coverage,
        "periods_calculated": covered if not blockers else calc,
        "periods_reported": reported,
        "periods_reported_covered": reported_covered if not blockers else [],
        "missing_reported": missing_reported,
        "bridge_periods": bridge,
        "base_hash": base_hash,
        "source_fingerprint": fingerprint,
        "versions": versions,
        "refs": refs,
        "limitations": limitations,
        "blockers": blockers,
        "checks": checks,
        "input": inp if not blockers else None,
    }


def _row_out(r: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in r.items() if k != "engine_input"}
    out["label"] = (
        BRIDGE_LABEL
        if r["basis"] == "QUALIFIED_PLANNING_BRIDGE"
        else "Released outlook"
    )
    out["actuals_label"] = f"Actual through {month_label(r['actuals_cutoff'])}"
    out["is_official_forecast"] = False
    return out


def resolve(
    tenant_id: str,
    s: sc.Scope,
    plan_id: str,
    fiscal_year: int,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Freeze a baseline from an explicitly chosen version (idempotent on content)."""
    if not plan_id:
        raise _err(
            422,
            "PLAN_REQUIRED",
            "Choose the forecast or outlook version the baseline is built from.",
        )
    plan = store.q(
        "SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s",
        (tenant_id, plan_id),
        one=True,
    )
    if not plan:
        raise _err(404, "NOT_FOUND", "No such plan version.")
    if plan["kind"] not in ("forecast", "outlook"):
        raise _err(
            422,
            "WRONG_PLAN_KIND",
            f"{plan_id} is a {plan['kind']}: a simulation baseline is built from a "
            "forecast or outlook version (a budget is a comparison, not an input).",
        )
    c = _resolve_content(tenant_id, plan, int(fiscal_year))
    content_hash = S.hash_obj(
        {
            "fingerprint": c["source_fingerprint"],
            "periods": c["periods_calculated"],
            "basis": c["basis"],
            "status": c["status"],
            "project": project_id,
            "plan": plan_id,
            "fy": fiscal_year,
        }
    )
    have = store.q(
        "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s AND content_hash=%s",
        (tenant_id, content_hash),
        one=True,
    )
    if have:
        return _row_out(have)
    inp = c.pop("input")
    with store.tx() as cur:
        bid = store.next_id(cur, tenant_id, "fpa_simulation_baseline", "bl")
        cur.execute(
            "INSERT INTO fpa_simulation_baseline (tenant_id, id, fiscal_year, actuals_cutoff, source_plan_id, "
            "source_plan_status, source_plan_kind, basis, status, coverage, periods_calculated, periods_reported, "
            "periods_reported_covered, missing_reported, bridge_periods, base_hash, source_fingerprint, content_hash, "
            "versions, refs, limitations, blockers, checks, reporting_currency, engine_input, project_id, created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                bid,
                fiscal_year,
                c["actuals_cutoff"],
                plan_id,
                plan["status"],
                plan["kind"],
                c["basis"],
                c["status"],
                c["coverage"],
                store.j(c["periods_calculated"]),
                store.j(c["periods_reported"]),
                store.j(c["periods_reported_covered"]),
                store.j(c["missing_reported"]),
                store.j(c["bridge_periods"]),
                c["base_hash"],
                c["source_fingerprint"],
                content_hash,
                store.j(c["versions"]),
                store.j(c["refs"]),
                store.j(c["limitations"]),
                store.j(c["blockers"]),
                store.j(c["checks"]),
                sc.tenant_of(tenant_id).reporting_currency,
                store.j(inp.to_dict()) if inp else None,
                project_id,
                s.user_id,
            ),
        )
        store.event(
            cur,
            tenant_id,
            "simulation_baseline_resolved",
            actor_type="human",
            actor_id=s.user_id,
            correlation_id=f"sim-baseline:{bid}",
            origin_service="simulation",
            payload={
                "baseline": bid,
                "plan": plan_id,
                "fiscal_year": fiscal_year,
                "status": c["status"],
                "basis": c["basis"],
                "coverage": c["coverage"],
                "base_hash": c["base_hash"],
                "project": project_id,
                "blockers": [b["code"] for b in c["blockers"]],
            },
            source_versions={"source_fingerprint": c["source_fingerprint"]},
        )
    return _row_out(
        store.q(
            "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s AND id=%s",
            (tenant_id, bid),
            one=True,
        )
    )


def get_row(tenant_id: str, baseline_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s AND id=%s",
        (tenant_id, baseline_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such baseline.")
    return r


def get(tenant_id: str, baseline_id: str) -> dict[str, Any]:
    return _row_out(get_row(tenant_id, baseline_id))


def frozen_input(row: dict[str, Any]) -> S.ModelInput:
    """The baseline's frozen engine input; refuses a blocked baseline and a row whose content no longer hashes to the
    recorded base hash (fail closed)."""
    if row["status"] == "BLOCKED" or not row.get("engine_input"):
        b = (row.get("blockers") or [{}])[0]
        raise _err(
            409,
            b.get("code") or "BLOCKED",
            "This baseline is blocked: " + (b.get("message") or "no input."),
            baseline_id=row["id"],
        )
    inp = S.ModelInput.from_dict(row["engine_input"])
    if S.input_hash(inp) != row["base_hash"]:
        raise _err(
            409,
            "BASELINE_INTEGRITY",
            "The stored baseline input does not match its hash.",
            baseline_id=row["id"],
        )
    return inp


def staleness(tenant_id: str, row: dict[str, Any]) -> dict[str, Any]:
    """Whether the sources a baseline was resolved from changed since (a new fingerprint). The baseline itself never
    changes; a stale one is rebased explicitly into a new revision."""
    plan = store.q(
        "SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s",
        (tenant_id, row["source_plan_id"]),
        one=True,
    )
    if not plan:
        return {"stale": True, "reason": "The source version no longer exists."}
    try:
        cur = _resolve_content(tenant_id, plan, int(row["fiscal_year"]))
    except HTTPException as exc:
        return {"stale": True, "reason": str(exc.detail)}
    if cur["source_fingerprint"] == row["source_fingerprint"]:
        return {
            "stale": False,
            "reason": None,
            "current_fingerprint": cur["source_fingerprint"],
        }
    what = []
    if cur["base_hash"] != row["base_hash"]:
        what.append("the resolved input changed (plan values, actuals or policies)")
    if cur["versions"]["plan"] != (row["versions"] or {}).get("plan"):
        what.append("the source version's status changed")
    if cur["versions"]["metrics"] != (row["versions"] or {}).get("metrics"):
        what.append("a metric definition changed")
    if cur["versions"]["settings"] != (row["versions"] or {}).get("settings"):
        what.append("the FP&A policy settings changed")
    return {
        "stale": True,
        "reason": "; ".join(what) or "the source fingerprint changed",
        "current_fingerprint": cur["source_fingerprint"],
        "current_base_hash": cur["base_hash"],
    }


def recent(tenant_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """The organisation's frozen baselines, newest first (metadata only, never the engine input)."""
    rows = store.q(
        "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s ORDER BY created_at DESC LIMIT %s",
        (tenant_id, max(1, min(limit, 50))),
    )
    return [_row_out(r) for r in rows]
