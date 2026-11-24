"""Scenario engine: closed periods (FIN-01), DSO bridge (FIN-02), branching (M05-F01), constraints, ranking
(M05-F08)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from modules.budgeting_fpa.engine.scenario import (
    Delta,
    ScenarioBranch,
    apply_deltas,
    compare,
    preview,
)
from modules.budgeting_fpa.engine.statements import (
    EngineInputError,
    days_in_month,
    input_hash,
    run,
)
from modules.budgeting_fpa.engine.tests import PERIODS, make_input

TOL = 0.01
DSO_PLUS_5 = Delta(driver_id="dso_days", entity_id="E1", period_from="2027-01", abs_change=5.0,
                   reason="customers pay later (test)")


def test_FIN01_scenario_never_changes_closed_periods() -> None:
    inp = make_input()
    out = preview(inp, [DSO_PLUS_5, {"driver_id": "price", "period_from": "2027-03", "pct_change": -10.0}])
    adjusted_inp = apply_deltas(inp, [DSO_PLUS_5])
    assert [e.actuals for e in adjusted_inp.entities] == [e.actuals for e in inp.entities]
    assert run(adjusted_inp).actuals == run(inp).actuals
    closed = next(c for c in out["checks"] if c["control_id"] == "no_closed_period_change")
    assert closed["status"] == "PASS"
    assert all(change["period"] >= "2027-01" for change in out["changed_drivers"])
    # forward months before period_from are untouched too: the model is causal
    for scope in (out["delta"]["group"], out["delta"]["entities"]["E1"]):
        for line, series in scope.items():
            for p in ("2026-11", "2026-12"):
                assert series[p] in (None, 0.0), (line, p)
    for period_from in ("2026-10", "2026-05"):
        with pytest.raises(EngineInputError) as err:
            apply_deltas(inp, [Delta(driver_id="dso_days", period_from=period_from, abs_change=5.0)])
        assert err.value.code == "CLOSED_PERIOD"


def test_FIN02_dso_increase_moves_ar_collections_and_cash_by_the_same_amount() -> None:
    inp = make_input()
    out = preview(inp, [DSO_PLUS_5])
    base, adj, delta = out["baseline"]["entities"]["E1"], out["adjusted"]["entities"]["E1"], \
        out["delta"]["entities"]["E1"]
    jan = "2027-01"
    ar_change = base["revenue"][jan] * 5.0 / days_in_month(jan)
    assert delta["ar"][jan] == pytest.approx(ar_change, abs=TOL)
    assert delta["collections"][jan] == pytest.approx(-ar_change, abs=TOL)
    assert delta["cash_before_financing"][jan] == pytest.approx(-ar_change, abs=TOL)
    assert delta["closing_cash"][jan] - delta["facility_draw"][jan] + delta["facility_repay"][jan] == \
        pytest.approx(-ar_change, abs=TOL)
    assert delta["ebitda"][jan] == pytest.approx(0.0, abs=TOL)  # working capital is cash, not profit
    feb = "2027-02"
    ar_feb = base["revenue"][feb] * 5.0 / days_in_month(feb)
    assert delta["ar"][feb] == pytest.approx(ar_feb, abs=TOL)
    assert delta["collections"][feb] == pytest.approx(ar_change - ar_feb, abs=TOL)
    assert adj["ar"][jan] > base["ar"][jan] and adj["collections"][jan] < base["collections"][jan]
    assert out["dependency_path"][0]["paths"]["closing_cash"] == [
        "dso_days", "ar", "collections", "cfo", "cash_before_financing", "closing_cash"]
    assert {"ar", "collections", "closing_cash"} <= set(out["changed_lines"])
    # a tight treasury: the facility draws within its limit, and what it cannot fund is shown, never hidden
    tight = make_input(cash_floor=200_000.0, facility_limit=120_000.0, e1_cash=150_000.0)
    out = preview(tight, [Delta(driver_id="dso_days", period_from="2027-01", abs_change=5.0)])
    assert all(c["status"] == "PASS" for c in out["checks"])
    adjusted = out["adjusted"]
    for p in PERIODS:
        assert adjusted["group"]["facility"][p] <= 120_000.0 + TOL
        for eid, lines in adjusted["entities"].items():
            short = lines["unfunded_shortfall"][p]
            assert lines["closing_cash"][p] >= 200_000.0 - TOL or short > 0, (eid, p)
            if short > 0:
                assert lines["closing_cash"][p] + short == pytest.approx(200_000.0, abs=TOL)
    jan_delta = out["delta"]["entities"]["E1"]
    tight_ar = out["baseline"]["entities"]["E1"]["revenue"][jan] * 5.0 / days_in_month(jan)
    assert jan_delta["cash_before_financing"][jan] == pytest.approx(-tight_ar, abs=TOL)
    assert out["feasible"] is False
    assert out["constraints"]["unfunded_shortfall"]["status"] == "BREACH"


def test_M05_F01_base_is_never_mutated_and_branch_hash_follows_the_deltas() -> None:
    inp = make_input()
    before = inp.to_dict()
    base_hash = input_hash(inp)
    adjusted = apply_deltas(inp, [DSO_PLUS_5, Delta(driver_id="capex", entity_id="E2", period_from="2027-03",
                                                    pct_change=-50.0)])
    assert inp.to_dict() == before and input_hash(inp) == base_hash
    assert adjusted.entity("E1").drivers["dso_days"]["2027-01"] == 50.0
    assert adjusted.capex["E2"]["2027-03"] == 50_000.0 and inp.capex["E2"]["2027-03"] == 100_000.0
    preview(inp, [DSO_PLUS_5])
    assert inp.to_dict() == before
    branch = ScenarioBranch.from_input(inp, [DSO_PLUS_5], name="slower collections")
    same = ScenarioBranch.from_input(inp, [DSO_PLUS_5], name="renamed")
    changed = branch.with_deltas([Delta(driver_id="dso_days", entity_id="E1", period_from="2027-01",
                                        abs_change=6.0)])
    extended = branch.add({"driver_id": "price", "period_from": "2027-02", "pct_change": 2.0})
    assert branch.base_hash == base_hash
    assert branch.branch_hash == same.branch_hash  # content, not the label
    assert len({branch.branch_hash, changed.branch_hash, extended.branch_hash}) == 3
    assert branch.deltas == (DSO_PLUS_5,)  # the original branch keeps its deltas
    assert ScenarioBranch.from_dict(branch.to_dict()) == branch
    with pytest.raises(FrozenInstanceError):
        branch.deltas = ()  # type: ignore[misc]
    out = branch.preview(inp)
    assert out["branch_hash"] == branch.branch_hash and out["base_hash"] == base_hash
    moved = make_input()
    moved.entity("E2").drivers["cogs_pct"]["2027-05"] = 56.0
    with pytest.raises(EngineInputError) as err:
        branch.materialise(moved)
    assert err.value.code == "STALE_VERSION"


def test_preview_contract() -> None:
    out = preview(make_input(), [DSO_PLUS_5])
    for key in ("baseline", "adjusted", "delta", "changed_drivers", "dependency_path", "checks", "constraints",
                "feasible", "base_hash", "result_hash", "deltas", "kpis", "engine_version"):
        assert key in out, key
    assert out["is_official"] is False
    assert out["changed_drivers"][0] == {"driver_id": "dso_days", "entity_id": "E1", "period": "2027-01",
                                         "baseline": 45.0, "adjusted": 50.0,
                                         "reason": "customers pay later (test)"}
    assert len(out["changed_drivers"]) == 10  # 2027-01 .. 2027-10 for E1 only
    assert set(out["constraints"]) == {"cash_floor", "facility_headroom", "net_debt_to_ebitda", "unfunded_shortfall"}
    assert out["constraints"]["net_debt_to_ebitda"]["status"] == "NOT_SET"
    assert out["feasible"] is True
    assert out["result_hash"] == preview(make_input(), [DSO_PLUS_5])["result_hash"]
    assert out["result_hash"] != preview(make_input(), [])["result_hash"]


def test_net_debt_to_ebitda_states_its_basis() -> None:
    strict = preview(make_input(max_net_debt_to_ebitda=0.5), [])["constraints"]["net_debt_to_ebitda"]
    loose = preview(make_input(max_net_debt_to_ebitda=50.0), [])["constraints"]["net_debt_to_ebitda"]
    assert strict["status"] == "BREACH" and loose["status"] == "PASS"
    per = strict["per_period"]
    assert per["2026-11"]["basis"] == "annualised_from_4m (3 actual, 1 forward)"
    assert per["2027-10"]["basis"] == "trailing_12m"
    last = per["2027-10"]
    assert last["value"] == pytest.approx(last["net_debt"] / last["ebitda_12m"])


def test_delta_validation() -> None:
    inp = make_input()
    with pytest.raises(EngineInputError, match="exactly one"):
        Delta(driver_id="price", period_from="2027-01", pct_change=1.0, abs_change=1.0)
    with pytest.raises(EngineInputError, match="exactly one"):
        Delta(driver_id="price", period_from="2027-01")
    with pytest.raises(EngineInputError, match="unknown driver"):
        apply_deltas(inp, [Delta(driver_id="nonsense", period_from="2027-01", abs_change=1.0)])
    with pytest.raises(EngineInputError, match="after the last forward period"):
        apply_deltas(inp, [Delta(driver_id="price", period_from="2028-01", abs_change=1.0)])
    with pytest.raises(EngineInputError, match="no value"):
        apply_deltas(inp, [Delta(driver_id="inflation_pct", entity_id="E1", period_from="2026-11", pct_change=5.0)])
    with pytest.raises(EngineInputError, match="unknown delta keys"):
        Delta.from_dict({"driver_id": "price", "period_from": "2027-01", "abs_change": 1, "period": "x"})
    # None targets every entity that has the driver; workforce fields and capex are drivers too
    both = apply_deltas(inp, [Delta(driver_id="cogs_pct", period_from="2027-06", abs_change=1.0),
                              Delta(driver_id="hires", entity_id="E2", period_from="2027-05", new_value=2.0)])
    assert both.entity("E1").drivers["cogs_pct"]["2027-06"] == 61.0
    assert both.entity("E2").drivers["cogs_pct"]["2027-06"] == 56.0
    assert both.workforce["E2"]["2027-05"]["hires"] == 2.0 and both.workforce["E2"]["2027-04"]["hires"] == 0.0
    assert run(both).entities["E2"]["closing_fte"]["2027-10"] == 26.0 + 2.0 * 6


def test_compare_ranks_feasible_first_and_flags_the_infeasible() -> None:
    inp = make_input(facility_limit=0.0)
    scenarios = {
        "base": preview(inp, []),
        "upside": preview(inp, [Delta(driver_id="price", period_from="2027-01", pct_change=5.0)]),
        # more EBITDA but cash runs below the floor: it must not rank first
        "aggressive": preview(inp, [Delta(driver_id="price", period_from="2027-01", pct_change=10.0),
                                    Delta(driver_id="dso_days", period_from="2027-01", abs_change=60.0)]),
    }
    assert scenarios["aggressive"]["feasible"] is False
    ranking = compare(scenarios, objective="ebitda", nonfinancial={"upside": ["needs a price list change"]})
    assert [r["name"] for r in ranking] == ["upside", "base", "aggressive"]
    assert ranking[2]["kpis"]["ebitda_fy"] > ranking[0]["kpis"]["ebitda_fy"]
    assert ranking[2]["infeasible_reasons"] and ranking[2]["feasible"] is False
    assert ranking[0]["tradeoffs"]["ebitda_fy"] == 0.0
    assert ranking[1]["tradeoffs"]["ebitda_fy"] < 0
    assert ranking[0]["notes"] == ["needs a price list change"]
    by_cash = compare(scenarios, objective="closing_cash")
    assert by_cash[-1]["name"] == "aggressive"
    with pytest.raises(EngineInputError):
        compare(scenarios, objective="vibes")
