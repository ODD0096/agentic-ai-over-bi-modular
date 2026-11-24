"""Constraint optimisation (M05-F04, FIN-09; spec 02 slice O1): INFEASIBLE is visible, solutions are verified by an
engine re-run, and the §1.3 risks (OPT-R01…R08, R14, R16) are closed with a test each."""

from __future__ import annotations

import math

import pytest

from modules.budgeting_fpa.engine import optimize as OPT
from modules.budgeting_fpa.engine.optimize import SOLVER, optimize
from modules.budgeting_fpa.engine.statements import EngineInputError, ModelInput, add_months, run
from modules.budgeting_fpa.engine.tests import PERIODS, make_input

TOL = 0.01
ENTS = ["E1", "E2"]


def _cuts(inp: ModelInput, pct: float, entities: list[str] = ENTS, periods: list[str] | None = None) -> dict:
    """A synthetic eligibility table: pct of each month's other opex is documented as discretionary (test data)."""
    base = run(inp)
    return {e: {p: -base.entities[e]["other_opex"][p] * pct / 100.0 for p in (periods or PERIODS)} for e in entities}


def _levers(inp: ModelInput, *, defer_months: int = 6, pct: float = 20.0) -> dict:
    periods = [p for p in PERIODS if add_months(p, defer_months) in PERIODS]
    return {"capex_deferral": {"entities": ENTS, "periods": periods, "mode": "defer", "defer_months": defer_months},
            "opex_cut": {"entities": ENTS, "max_cut": _cuts(inp, pct)}}


def _tight() -> ModelInput:
    """E1 starts with little cash and no facility: the base dips below the 200,000 floor around the capex."""
    return make_input(cash_floor=200_000.0, facility_limit=0.0, e1_cash=150_000.0)


def _apply_by_hand(inp: ModelInput, values: dict, defer_months: int | None) -> ModelInput:
    """Apply reported lever values independently of the optimiser's own code."""
    out = inp.copy()
    base = run(inp)
    for eid, rows in values.get("capex_deferral", {}).items():
        for p, amount in rows.items():
            out.capex[eid][p] -= amount
            if defer_months:
                target = add_months(p, defer_months)
                assert target in out.periods
                out.capex[eid][target] = out.capex[eid].get(target, 0.0) + amount
    for eid, rows in values.get("opex_cut", {}).items():
        for p, amount in rows.items():
            index = base.entities[eid]["inflation_index"][p]
            out.entity(eid).drivers["other_opex"][p] -= amount / index
    return out


def test_FIN09_infeasible_is_reported_never_relaxed_and_not_called_proof() -> None:  # OPT-036, OPT-038
    inp = make_input(cash_floor=5_000_000.0, facility_limit=0.0)
    out = optimize(inp, {"objective": "min_intervention", "variables": {
        "capex_deferral": {"entities": ENTS, "mode": "cancel", "cancellation_authorized": True},
        "opex_cut": {"entities": ENTS, "max_cut": _cuts(inp, 10)}}})
    assert out["solution_status"] == "INFEASIBLE"
    assert out["solver_status"] == "INFEASIBLE_SURROGATE"
    assert out["outcome"] == "NO_FEASIBLE_IN_SURROGATE" and out["infeasibility_claim"] == "NO_FEASIBLE_IN_SURROGATE"
    assert out["optimality_claim"] == "NO_VALID_CANDIDATE"
    assert out["values"] is None and out["objective_value"] is None
    assert "not relaxed" in out["explanation"] and "not a proof" in out["explanation"]
    assert out["verification"]["status"] == "FAIL" and out["verification"]["cash_floor_breaches"]
    assert out["solver"] == SOLVER and SOLVER.startswith("scipy-highs ")
    assert out["constraints"]["max_facility"] == 0.0


def test_FIN09_feasible_solution_is_verified_by_an_engine_rerun() -> None:  # OPT-035, OPT-037, OPT-040
    inp = _tight()
    base = run(inp)
    assert base.kpi("unfunded_shortfall_peak") > 0  # the base breaches the floor
    out = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp)})
    assert out["solution_status"] == "OPTIMAL", out["explanation"]
    assert out["objective"] == "min_intervention_amount" and "not an economic cost" in out["objective_label"]
    assert out["solver_status"] == "OPTIMAL_SURROGATE" and out["verification_status"] == "PASS"
    assert out["optimality_claim"] == "SURROGATE_OPTIMUM_FINANCE_VERIFIED" and out["outcome"] == "VERIFIED_FEASIBLE"
    assert "GLOBAL" not in str(out["optimality_claim"]) and "not a proven global optimum" in out["explanation"]
    assert "finite differences" in out["explanation"]
    rerun = run(_apply_by_hand(inp, out["values"], defer_months=6))
    assert rerun.ok
    for ent in inp.entities:
        for p in PERIODS:
            assert rerun.entities[ent.entity_id]["closing_cash"][p] >= 200_000.0 - TOL
    assert rerun.kpi("unfunded_shortfall_peak") <= TOL
    assert out["kpis_after"]["min_closing_cash"] == pytest.approx(rerun.kpi("min_closing_cash"), abs=TOL)
    total = sum(v for kind in out["values"].values() for rows in kind.values() for v in rows.values())
    assert out["objective_value"] == pytest.approx(total, rel=1e-9)
    assert 0 < total < base.kpi("unfunded_shortfall_peak") * 2  # a targeted fix, not every lever at its maximum
    assert out["objective_parity"]["displayed"].startswith("verified")
    assert out["solver_build"]["scipy"] and "bundled with scipy" in out["solver_build"]["highs"]
    assert out["resource_usage"]["engine_evaluations"] > 1
    again = optimize(_tight(), {"objective": "min_intervention", "variables": _levers(_tight())})
    assert again["run_id"] == out["run_id"] and again["values"] == out["values"]


def test_OPT_R01_no_all_entities_default() -> None:  # OPT-013
    inp = _tight()
    with pytest.raises(EngineInputError, match="entities explicitly") as e:
        optimize(inp, {"variables": {"capex_deferral": {"mode": "defer", "defer_months": 1}}})
    assert e.value.code == "SCOPE_REQUIRED"
    with pytest.raises(EngineInputError, match="unknown entity"):
        optimize(inp, {"variables": {"capex_deferral": {"entities": ["E9"], "mode": "defer", "defer_months": 1}}})
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"variables": {"opex_cut": {"entities": ["E1"], "max_cut": _cuts(inp, 10)}}})
    assert e.value.code == "SCOPE_DENIED"  # an eligibility row of another entity in an E1-only lever


def test_OPT_R02_deferral_outside_the_horizon_is_refused_never_cancelled() -> None:  # OPT-021
    inp = _tight()
    with pytest.raises(EngineInputError, match="outside the modelled months") as e:
        optimize(inp, {"variables": {"capex_deferral": {"entities": ENTS, "mode": "defer", "defer_months": 6}}})
    assert e.value.code == "DEFERRED_OUTSIDE_HORIZON"  # 2027-06 + 6 = 2027-12, beyond 2027-10
    base = run(inp)
    with pytest.raises(EngineInputError) as e:
        OPT.apply_levers(inp, base, {"capex_deferral": {"E1": {"2027-06": 1.0}}},
                         {"capex_deferral": {"defer_months": 6}})
    assert e.value.code == "DEFERRED_OUTSIDE_HORIZON"


def test_OPT_R02_deferral_inside_the_horizon_moves_every_unit() -> None:  # OPT-020, OPT-008, OPT-023
    inp = make_input(cash_floor=200_000.0, facility_limit=0.0, e1_cash=250_000.0)
    before = {e: dict(v) for e, v in inp.capex.items()}
    actuals = {e.entity_id: {p: dict(r) for p, r in e.actuals.items()} for e in inp.entities}
    out = optimize(inp, {"objective": "min_intervention", "variables": {
        "capex_deferral": {"entities": ENTS, "periods": ["2027-01", "2027-03"], "mode": "defer", "defer_months": 3}}})
    assert out["outcome"] == "VERIFIED_FEASIBLE", out["explanation"]
    moved = _apply_by_hand(inp, out["values"], 3)
    for e in ENTS:
        assert sum(moved.capex.get(e, {}).values()) == pytest.approx(sum(before.get(e, {}).values()), abs=1e-6)
    assert inp.capex == before  # the solve never changed its input (no write to the plan)
    assert {e.entity_id: {p: dict(r) for p, r in e.actuals.items()} for e in moved.entities} == actuals


def test_OPT_R03_cancellation_needs_authority() -> None:  # OPT-022
    inp = _tight()
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"variables": {"capex_deferral": {"entities": ENTS}}})
    assert e.value.code == "MISSING_INPUT"  # no default mode
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"variables": {"capex_deferral": {"entities": ENTS, "mode": "cancel"}}})
    assert e.value.code == "CANCEL_NOT_AUTHORIZED"


def test_OPT_R04_opex_cuts_only_from_an_evidenced_discretionary_pool() -> None:  # OPT-018, OPT-019
    inp = _tight()
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"variables": {"opex_cut": {"entities": ENTS, "max_cut_pct": 20}}})
    assert e.value.code == "UNVERIFIED_LEVER_ELIGIBILITY"
    with pytest.raises(EngineInputError, match="max_cut for E1"):
        optimize(inp, {"variables": {"opex_cut": {"entities": ENTS, "max_cut": _cuts(inp, 150)}}})
    pool = _cuts(inp, 30, periods=["2027-01", "2027-02"])  # only two months documented as discretionary
    out = optimize(inp, {"objective": "max_net_cash_end", "variables": {"opex_cut": {"entities": ENTS,
                                                                                     "max_cut": pool}}})
    assert out["outcome"] in ("VERIFIED_FEASIBLE", "NO_FEASIBLE_IN_SURROGATE")
    for e, rows in (out["values"] or {}).get("opex_cut", {}).items():
        for p, v in rows.items():
            assert p in ("2027-01", "2027-02") and v <= pool[e][p] + 1e-6


def test_OPT_R05_coefficients_come_from_the_engine() -> None:  # OPT-031
    inp = _tight()
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"objective": "min_ebitda_loss", "variables": {
            "opex_cut": {"entities": ENTS, "max_cut": _cuts(inp, 20), "ebitda_loss_per_unit": 1.0}}})
    assert e.value.code == "UNAPPROVED_COEFFICIENTS"
    out = optimize(inp, {"objective": "min_ebitda_loss", "variables": _levers(inp)})
    assert out["objective"] == "min_ebitda_disruption" and out["outcome"] == "VERIFIED_FEASIBLE"
    rerun = run(_apply_by_hand(inp, out["values"], 6))
    actual = abs(rerun.kpi("ebitda_fy") - run(inp).kpi("ebitda_fy"))
    assert out["objective_value"] == pytest.approx(actual, abs=TOL)  # the verified objective is the re-run's
    assert "opex_cut" not in out["values"] and out["values"]["capex_deferral"]  # deferral moves no EBITDA
    assert out["kpis_after"]["ebitda_fy"] == pytest.approx(out["kpis_before"]["ebitda_fy"], abs=TOL)


def test_max_net_cash_end_is_the_verified_end_cash_net_of_facility() -> None:  # OPT-032
    inp = make_input(cash_floor=200_000.0, facility_limit=500_000.0, e1_cash=150_000.0)
    assert max(run(inp).series("facility")) > 0  # the base borrows
    out = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp),
                         "constraints": {"max_facility": 0}})
    assert out["outcome"] == "VERIFIED_FEASIBLE"
    assert out["verification"]["max_facility_drawn"] <= TOL
    cash = optimize(inp, {"objective": "max_net_cash_end", "variables": {
        "opex_cut": {"entities": ENTS, "max_cut": _cuts(inp, 10)}}})
    assert cash["outcome"] == "VERIFIED_FEASIBLE"
    cut = sum(v for rows in cash["values"]["opex_cut"].values() for v in rows.values())
    max_cut = sum(-run(inp).entities[e]["other_opex"][p] * 0.10 for e in ENTS for p in PERIODS)
    assert cut == pytest.approx(max_cut, rel=1e-6)  # every cut raises net cash, so all are used
    rerun = run(_apply_by_hand(inp, cash["values"], None))
    last = PERIODS[-1]
    assert cash["objective_value"] == pytest.approx(rerun.group["closing_cash"][last] - rerun.group["facility"][last],
                                                    abs=TOL)


def test_OPT_R16_no_action_required_is_not_a_saving() -> None:  # OPT-034
    inp = make_input()
    out = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp)})
    assert out["solution_status"] == "NO_ACTION_REQUIRED" and out["outcome"] == "NO_ACTION_REQUIRED"
    assert out["values"] == {} and out["objective_value"] == 0.0 and out["solver_status"] == "NOT_RUN"
    assert "no saving is claimed" in out["explanation"]


def test_OPT_R08_bounded_runs_return_no_unverified_answer() -> None:  # OPT-042, OPT-043
    inp = _tight()
    out = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp), "max_evaluations": 3})
    assert out["outcome"] == "NO_VERIFIED_CANDIDATE" and out["stop_reason"] == "EVALUATION_LIMIT"
    assert out["values"] is None and out["verified_incumbent"] is None
    cancelled = optimize(inp, {"variables": _levers(inp)}, cancel=lambda: True)
    assert cancelled["stop_reason"] == "CANCELED" and cancelled["values"] is None
    assert cancelled["solver_status"] == "CANCELED"


def test_problem_validation() -> None:  # OPT-041
    inp = _tight()
    lv = _levers(inp)
    with pytest.raises(EngineInputError, match="never relaxed"):
        optimize(inp, {"variables": lv, "constraints": {"cash_floor": False}})
    with pytest.raises(EngineInputError, match="objective"):
        optimize(inp, {"objective": "max_happiness", "variables": lv})
    with pytest.raises(EngineInputError, match="lever"):
        optimize(inp, {"variables": {"layoffs": {}}})
    with pytest.raises(EngineInputError, match="max_cut"):
        optimize(inp, {"variables": {"opex_cut": {"entities": ENTS}}})
    with pytest.raises(EngineInputError, match="settings"):
        optimize(inp, {"variables": {"capex_deferral": True}})  # the legacy UI's body
    for bad in (math.nan, math.inf, -1.0):
        with pytest.raises(EngineInputError):
            optimize(inp, {"variables": {"opex_cut": {"entities": ENTS, "max_cut": {"E1": {"2027-01": bad}}}}})
    with pytest.raises(EngineInputError, match="twice"):
        optimize(inp, {"variables": {"capex_deferral": {"entities": ["E1", "E1"], "mode": "defer",
                                                        "defer_months": 1}}})
    with pytest.raises(EngineInputError, match="twice"):
        optimize(inp, {"variables": {"capex_deferral": {"entities": ENTS, "periods": ["2027-01", "2027-01"],
                                                        "mode": "defer", "defer_months": 1}}})
    with pytest.raises(EngineInputError) as e:
        optimize(inp, {"variables": {"capex_deferral": {"entities": ENTS, "periods": ["2026-09"], "mode": "defer",
                                                        "defer_months": 1}}})
    assert e.value.code == "CLOSED_PERIOD"
    with pytest.raises(EngineInputError, match="time_limit_s"):
        optimize(inp, {"variables": lv, "time_limit_s": math.inf})


def test_order_independence_and_shared_linearisation() -> None:  # §6.5 tie-break order, OPT-040
    inp = _tight()
    a = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp)})
    swapped = _levers(inp)
    swapped["capex_deferral"]["entities"] = ["E2", "E1"]
    swapped["opex_cut"]["entities"] = ["E2", "E1"]
    b = optimize(inp, {"objective": "min_intervention", "variables": swapped})
    assert b["outcome"] == a["outcome"]
    assert b["objective_value"] == pytest.approx(a["objective_value"], rel=1e-6)
    cache: dict = {}
    c1 = optimize(inp, {"objective": "min_intervention", "variables": _levers(inp)}, cache=cache)
    n = c1["resource_usage"]["engine_evaluations"]
    c2 = optimize(inp, {"objective": "max_net_cash_end", "variables": _levers(inp)}, cache=cache)
    assert c1["values"] == a["values"]
    assert c2["resource_usage"]["engine_evaluations"] < n  # the first linearisation was reused
