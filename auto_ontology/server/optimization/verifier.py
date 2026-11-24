"""Independent verification of an optimization candidate (spec 02 §6.4, §8.2; slice O3).

Deterministic, no language model, and independent of the optimizer's own helpers: it rebuilds the problem input from
the immutable artifacts (the frozen baseline row, re-hashed, and the pinned scenario revision's deltas), applies the
candidate's lever values with its own code, re-runs the three-statement engine and evaluates every control through
the canonical constraint registry (``scenario.evaluate_constraints``) plus its own checks. It shares only the finance
engine (the single financial authority, §6.4).

A candidate is ``VERIFIED`` only when every HARD control passes. ``NOT_SET`` and ``NOT_CERTIFIED`` are never ``PASS``:
they are qualifications a person sees and must acknowledge. The receipt carries the tolerances, the input and output
hashes and its own hash; it is stored immutably with the candidate.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.simulation import baseline as BL

from . import eligibility, store

VERIFIER_VERSION = "opt-verifier-1.0.0"
TOL_CURRENCY = (
    0.01  # currency units: the engine's own tie-out tolerance, for cash and balances
)
TOL_OBJECTIVE_REL = (
    1e-6  # relative, for the objective and KPI parity (same engine, same input)
)

HARD = "HARD"


def problem_input(row: dict[str, Any], scenario: dict[str, Any] | None) -> S.ModelInput:
    """The problem's input rebuilt from immutable artifacts: the frozen baseline (hash re-checked by
    ``frozen_input``) and, when pinned, the scenario revision's ordered deltas (base hash re-checked)."""
    inp = BL.frozen_input(row)
    if scenario:
        if scenario["base_hash"] != row["base_hash"]:
            raise ValueError("the scenario revision was saved on another baseline")
        inp = SC.apply_deltas(inp, list(scenario["deltas"]))
    return inp


def _apply(
    inp: S.ModelInput,
    base: S.ModelResult,
    values: Mapping[str, Mapping[str, Mapping[str, float]]],
    defer_months: int | None,
) -> tuple[S.ModelInput, list[str]]:
    """The verifier's own lever application. Returns the candidate input and the deferrals that would land outside
    the modelled months (never applied, never dropped)."""
    out = inp.copy()
    outside: list[str] = []
    for eid, by_p in (values.get("capex_deferral") or {}).items():
        cap = out.capex.setdefault(eid, {})
        for p, amount in sorted(by_p.items()):
            target = S.add_months(p, int(defer_months or 0))
            if not defer_months or target not in out.periods:
                outside.append(f"{eid} {p}→{target}")
                continue
            cap[p] = cap.get(p, 0.0) - float(amount)
            cap[target] = cap.get(target, 0.0) + float(amount)
    for eid, by_p in (values.get("opex_cut") or {}).items():
        ent = out.entity(eid)
        for p, amount in sorted(by_p.items()):
            idx = base.entities[eid]["inflation_index"][p] or 1.0
            ent.drivers["other_opex"][p] = (
                ent.drivers["other_opex"][p] - float(amount) / idx
            )
    return out, outside


def objective_of(
    objective: str,
    inp: S.ModelInput,
    base: S.ModelResult,
    cand: S.ModelResult,
    values: Mapping[str, Any],
    window: list[str],
) -> float:
    if objective == "min_intervention_amount":
        return float(
            sum(
                v
                for rows in values.values()
                for by_p in rows.values()
                for v in by_p.values()
            )
        )
    if objective == "min_ebitda_disruption":
        return abs(
            sum(cand.group["ebitda"][p] or 0.0 for p in window)
            - sum(base.group["ebitda"][p] or 0.0 for p in window)
        )
    last = inp.periods[-1]
    return float(cand.group["closing_cash"][last] - cand.group["facility"][last])


def _c(
    cid: str, level: str, status: str, detail: str, **evidence: Any
) -> dict[str, Any]:
    return {"id": cid, "level": level, "status": status, "detail": detail, **evidence}


def verify(
    *,
    row: dict[str, Any],
    scenario: dict[str, Any] | None,
    definition: dict[str, Any],
    records: list[dict[str, Any]],
    eligibility_version: str,
    current_eligibility_version: str,
    baseline_stale: dict[str, Any],
    values: Mapping[str, Mapping[str, Mapping[str, float]]],
    reported: Mapping[str, Any],
    objective: str,
) -> dict[str, Any]:
    """Verify one candidate; return the immutable receipt (controls, verdict, hashes, recomputed figures)."""
    controls: list[dict[str, Any]] = []
    inp = problem_input(row, scenario)
    base = S.run(inp)
    scope = set(definition["entity_scope"])
    window = list(row["periods_reported_covered"]) or list(inp.periods)
    allowed_months = set(window)
    defer_months = definition.get("defer_months")
    cap = float(definition["facility_cap"])
    # 1. the exact base artifact
    ok_hash = (
        base.input_hash == reported.get("base_hash")
        and row["base_hash"] == definition["base_hash"]
    )
    controls.append(
        _c(
            "BASE_INPUT_HASH",
            HARD,
            "PASS" if ok_hash else "FAIL",
            "The rebuilt problem input hashes to the run's base hash and the baseline is the pinned one.",
            expected=reported.get("base_hash"),
            rebuilt=base.input_hash,
        )
    )
    # 2. lever bounds, scope and evidence at entity-month grain
    kinds = {"capex_deferral": "capex_defer", "opex_cut": "discretionary_opex_reduce"}
    over: list[str] = []
    no_record: list[str] = []
    out_of_scope: list[str] = []
    bad_month: list[str] = []
    for kk, rows in values.items():
        lk = kinds.get(kk)
        for eid, by_p in rows.items():
            for p, v in by_p.items():
                if eid not in scope:
                    out_of_scope.append(f"{eid} {p}")
                if p not in allowed_months:
                    bad_month.append(f"{eid} {p}")
                rec = eligibility.record_for(records, lk or "", eid, p)
                if rec is None or not rec.get("evidence_ref"):
                    no_record.append(f"{lk} {eid} {p}")
                    continue
                planned = (
                    inp.capex.get(eid, {}).get(p, 0.0)
                    if kk == "capex_deferral"
                    else -float(base.entities[eid]["other_opex"][p] or 0.0)
                )
                if (
                    v < -TOL_CURRENCY
                    or v > eligibility.bound(rec, planned) + TOL_CURRENCY
                ):
                    over.append(
                        f"{eid} {p}: {v:,.2f} > {eligibility.bound(rec, planned):,.2f}"
                    )
    controls.append(
        _c(
            "FIN_TENANT_SCOPE",
            HARD,
            "FAIL" if out_of_scope else "PASS",
            "Every lever value is inside the problem's entity scope.",
            violations=out_of_scope[:20],
        )
    )
    controls.append(
        _c(
            "LEVER_BOUNDS",
            HARD,
            "FAIL" if over or bad_month else "PASS",
            "Every value lies between 0 and its approved eligible amount, in a reported month.",
            violations=(over + bad_month)[:20],
        )
    )
    controls.append(
        _c(
            "GOV_EVIDENCE_COMPLETE",
            HARD,
            "FAIL" if no_record else "PASS",
            "Every lever value rests on an approved eligibility record with evidence.",
            missing=no_record[:20],
        )
    )
    cand_inp, outside = _apply(inp, base, values, defer_months)
    cand = S.run(cand_inp)
    # 3. closed months, opening balances and untouched drivers
    same_actuals = all(
        e.actuals == c.actuals and e.opening == c.opening
        for e, c in zip(inp.entities, cand_inp.entities, strict=True)
    )
    other_drivers_same = (
        all(
            {d: v for d, v in e.drivers.items() if d != "other_opex"}
            == {d: v for d, v in c.drivers.items() if d != "other_opex"}
            for e, c in zip(inp.entities, cand_inp.entities, strict=True)
        )
        and inp.workforce == cand_inp.workforce
    )
    controls.append(
        _c(
            "FIN_CUTOFF_LOCK",
            HARD,
            "PASS" if same_actuals and cand.actuals == base.actuals else "FAIL",
            "Closed actuals and opening balances are identical before and after the levers.",
        )
    )
    controls.append(
        _c(
            "OPS_PROTECTED_SPEND",
            HARD,
            "PASS" if other_drivers_same else "FAIL",
            "Only capex timing and evidenced discretionary opex moved; every other driver and the workforce plan "
            "are unchanged.",
        )
    )
    # 4. deferred obligations preserved, inside the horizon
    totals_ok = all(
        abs(
            sum(inp.capex.get(e, {}).values()) - sum(cand_inp.capex.get(e, {}).values())
        )
        <= TOL_CURRENCY
        for e in {*inp.capex, *cand_inp.capex}
    )
    controls.append(
        _c(
            "PLAN_CAPEX_TIMING",
            HARD,
            "PASS" if not outside and totals_ok else "FAIL",
            "Every deferred unit lands inside the modelled months and each entity's total capex is unchanged.",
            outside=outside[:20],
        )
    )
    # 5. financial controls on the full calculation window
    cons = SC.evaluate_constraints(cand_inp, cand)
    breaches = [
        f"{e.entity_id} {p}"
        for e in cand_inp.entities
        for p in cand_inp.periods
        if cand.entities[e.entity_id]["closing_cash"][p]
        < cand_inp.policies.floor_for(e.entity_id) - TOL_CURRENCY
    ]
    controls.append(
        _c(
            "FIN_CASH_FLOOR",
            HARD,
            "FAIL" if breaches else "PASS",
            f"Every entity at or above its floor in all {len(cand_inp.periods)} modelled months.",
            breaches=breaches[:20],
            worst=cons["cash_floor"]["worst_period"],
            headroom=cons["cash_floor"]["headroom"],
        )
    )
    peak = max(cand.group["facility"][p] for p in cand_inp.periods)
    controls.append(
        _c(
            "FIN_FACILITY_LIMIT",
            HARD,
            "PASS" if peak <= cap + TOL_CURRENCY else "FAIL",
            "Group facility drawn within the cap every month.",
            peak=peak,
            cap=cap,
        )
    )
    controls.append(
        _c(
            "FIN_NO_UNFUNDED",
            HARD,
            "PASS" if cons["unfunded_shortfall"]["status"] == "PASS" else "FAIL",
            "No unfunded shortfall.",
            months=cons["unfunded_shortfall"]["months_short"],
        )
    )
    checks = {c["control_id"]: c["status"] for c in cand.checks}
    controls.append(
        _c(
            "FIN_STATEMENT_TIES",
            HARD,
            "PASS" if checks and all(v == "PASS" for v in checks.values()) else "FAIL",
            "P&L, balance sheet and cash-flow tie-outs of the engine.",
            checks=checks,
        )
    )
    lev = cons["net_debt_to_ebitda"]
    controls.append(
        _c(
            "FIN_COVENANT_LIMIT",
            HARD,
            {"PASS": "PASS", "BREACH": "FAIL"}.get(lev["status"], "NOT_SET"),
            "Net debt / EBITDA within the approved ratio"
            + (
                ""
                if lev["limit"] is not None
                else " — no ratio configured (NOT_SET is not PASS)"
            ),
            limit=lev["limit"],
            worst_period=lev["worst_period"],
            value=lev["value"],
        )
    )
    controls.append(
        _c(
            "FIN_GROUP_CONSOLIDATION",
            "QUALIFICATION",
            "PASS" if cand_inp.eliminations else "NOT_CERTIFIED",
            "Group figures are the sum of the entities; intercompany eliminations are "
            + (
                "applied."
                if cand_inp.eliminations
                else "not modelled, so group figures are NOT_CERTIFIED."
            ),
        )
    )
    controls.append(
        _c(
            "OPS_PRODUCTION_MIN",
            "QUALIFICATION",
            "NOT_CERTIFIED",
            "Financially feasible only; operational feasibility is not certified (no operating capacity model).",
        )
    )
    # 6. objective and KPI parity: recomputed, never copied
    mine = objective_of(objective, inp, base, cand, values, window)
    theirs = reported.get("objective_value")
    tol = max(TOL_CURRENCY, TOL_OBJECTIVE_REL * max(1.0, abs(mine)))
    controls.append(
        _c(
            "OBJECTIVE_PARITY",
            HARD,
            "PASS"
            if theirs is not None and abs(mine - float(theirs)) <= tol
            else "FAIL",
            "The objective recomputed by the verifier equals the value the optimizer reports.",
            recomputed=mine,
            reported=theirs,
            tolerance=tol,
        )
    )
    kp_bad = []
    for k, v in (reported.get("kpis_after") or {}).items():
        mine_k = cand.kpi(k)
        if v is None or mine_k is None:
            if v != mine_k:
                kp_bad.append(k)
        elif abs(mine_k - v) > max(TOL_CURRENCY, TOL_OBJECTIVE_REL * abs(mine_k)):
            kp_bad.append(k)
    controls.append(
        _c(
            "KPI_PARITY",
            HARD,
            "FAIL" if kp_bad else "PASS",
            "The optimizer's reported KPIs equal the independent re-run.",
            mismatched=kp_bad,
        )
    )
    # 7. sources current
    current = (
        not baseline_stale.get("stale")
        and eligibility_version == current_eligibility_version
    )
    controls.append(
        _c(
            "SOURCE_CURRENT",
            HARD,
            "PASS" if current else "FAIL",
            "The baseline's sources and the eligibility register are unchanged since the problem revision.",
            baseline_stale=baseline_stale.get("reason"),
            eligibility_changed=eligibility_version != current_eligibility_version,
        )
    )
    hard_fail = [
        c["id"] for c in controls if c["level"] == HARD and c["status"] == "FAIL"
    ]
    qualifications = [
        c["id"] for c in controls if c["status"] in ("NOT_SET", "NOT_CERTIFIED")
    ]
    receipt = {
        "verifier_version": VERIFIER_VERSION,
        "engine_version": S.ENGINE_VERSION,
        "verdict": "FAIL" if hard_fail else "PASS",
        "hard_failures": hard_fail,
        "qualifications": qualifications,
        "controls": controls,
        "tolerances": {
            "currency_units": TOL_CURRENCY,
            "objective_relative": TOL_OBJECTIVE_REL,
            "note": "Tolerances are in the reporting currency's base units; nothing is compared in display "
            "millions.",
        },
        "input_hash": base.input_hash,
        "candidate_input_hash": S.input_hash(cand_inp),
        "output_hash": S.result_hash(cand),
        "baseline_id": row["id"],
        "scenario_ref": (
            {"scenario_id": scenario["scenario_id"], "revision": scenario["revision"]}
            if scenario
            else None
        ),
        "eligibility_version": eligibility_version,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "recomputed_objective": mine,
    }
    receipt["receipt_hash"] = store.sha256(
        {k: v for k, v in receipt.items() if k != "verified_at"}
    )
    return {
        "receipt": receipt,
        "base": base,
        "candidate": cand,
        "input": cand_inp,
        "problem_input": inp,
    }
