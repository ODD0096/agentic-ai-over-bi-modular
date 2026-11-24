"""Three-statement engine: tie-outs (FIN-03), workforce and bonus timing (FIN-05), ratios from totals, inputs."""

from __future__ import annotations

import json

import pytest

from modules.budgeting_fpa.engine.scenario import evaluate_constraints
from modules.budgeting_fpa.engine.statements import (
    ASSET_LINES,
    ENGINE_VERSION,
    EQUITY_LINES,
    LIABILITY_LINES,
    EngineInputError,
    ModelInput,
    ModelResult,
    days_in_month,
    dependency_path,
    input_hash,
    line_dependencies,
    run,
)
from modules.budgeting_fpa.engine.tests import PERIODS, make_input

TOL = 0.01


def _scopes(result: ModelResult) -> list[str | None]:
    return [*result.entities, None]


def test_FIN03_three_statements_tie_out_every_period() -> None:
    inp = make_input()
    result = run(inp)
    assert result.ok, result.checks
    assert [c["control_id"] for c in result.checks] == [
        "bs_balances", "cash_ties", "fte_rollforward", "no_closed_period_change"]
    openings = {e.entity_id: e.opening for e in inp.entities}
    openings[None] = {k: sum(e.opening[k] for e in inp.entities) for k in inp.entities[0].opening}
    for scope in _scopes(result):
        lines = result.lines(scope)
        previous_cash, previous_equity = openings[scope]["cash"], openings[scope]["equity"]
        previous_ppe = openings[scope]["ppe"]
        for p in result.periods:
            assets = sum(lines[k][p] for k in ASSET_LINES)
            claims = sum(lines[k][p] for k in LIABILITY_LINES + EQUITY_LINES)
            assert assets == pytest.approx(claims, abs=TOL), (scope, p)
            assert lines["opening_cash"][p] == pytest.approx(previous_cash, abs=TOL)
            assert lines["closing_cash"][p] == pytest.approx(
                lines["opening_cash"][p] + lines["cfo"][p] + lines["cfi"][p] + lines["cff"][p], abs=TOL)
            assert lines["cash"][p] == pytest.approx(lines["closing_cash"][p], abs=TOL)
            # no plug: equity moves only by profit and dividends, PPE only by capex and depreciation
            assert lines["equity"][p] - previous_equity == pytest.approx(
                lines["net_profit"][p] - lines["dividends"][p], abs=TOL)
            assert lines["ppe"][p] - previous_ppe == pytest.approx(
                lines["capex"][p] + lines["depreciation"][p], abs=TOL)
            pl = ("revenue", "cogs", "personnel", "other_opex", "depreciation", "interest", "tax")
            assert lines["net_profit"][p] == pytest.approx(sum(lines[k][p] for k in pl), abs=TOL)
            assert lines["unfunded_shortfall"][p] == 0.0
            previous_cash, previous_equity, previous_ppe = (lines["closing_cash"][p], lines["equity"][p],
                                                            lines["ppe"][p])


def test_FIN03_unfunded_shortfall_is_visible_never_plugged() -> None:
    inp = make_input(cash_floor=200_000.0, facility_limit=50_000.0, e1_cash=150_000.0)
    result = run(inp)
    assert result.ok, result.checks  # the statements still tie out
    e1 = result.entities["E1"]
    short = [p for p in PERIODS if e1["unfunded_shortfall"][p] > 0]
    assert short, "the tight case must exhaust the facility"
    for p in PERIODS:
        assert result.group["facility"][p] <= 50_000.0 + TOL
    for p in short:
        # cash is what it is (below the floor), the gap is reported beside it
        assert e1["closing_cash"][p] < 200_000.0
        assert e1["closing_cash"][p] + e1["unfunded_shortfall"][p] == pytest.approx(200_000.0, abs=TOL)
        assert result.group["facility"][p] == pytest.approx(50_000.0, abs=TOL)
    constraints = evaluate_constraints(inp, result)
    assert constraints["unfunded_shortfall"]["status"] == "BREACH"
    assert constraints["cash_floor"]["status"] == "BREACH"
    assert result.kpi("unfunded_shortfall_peak") == pytest.approx(max(e1["unfunded_shortfall"][p] for p in short))


def test_driver_bridges_recomputed_independently() -> None:
    inp = make_input()
    result = run(inp)
    e1 = result.entities["E1"]
    opening = inp.entity("E1").opening
    ar, inventory, ap, ppe, debt = (opening[k] for k in ("ar", "inventory", "ap", "ppe", "debt"))
    for i, p in enumerate(PERIODS):
        days = days_in_month(p)
        revenue = 10_000.0 * 140.0
        cogs = revenue * 0.60
        assert e1["revenue"][p] == pytest.approx(revenue)
        assert e1["cogs"][p] == pytest.approx(-cogs)
        closing_ar = revenue * 45.0 / days
        assert e1["ar"][p] == pytest.approx(closing_ar)
        assert e1["collections"][p] == pytest.approx(ar + revenue - closing_ar)
        closing_inv = cogs * 30.0 / days
        purchases = closing_inv - inventory + cogs
        closing_ap = purchases * 40.0 / days
        assert e1["supplier_payments"][p] == pytest.approx(ap + purchases - closing_ap)
        capex = inp.capex["E1"].get(p, 0.0)
        assert e1["depreciation"][p] == pytest.approx(-(ppe + capex / 2) * 0.10 / 12)
        assert e1["interest"][p] == pytest.approx(-debt * 0.05 / 12)  # E1 never draws the facility here
        assert e1["tax"][p] == pytest.approx(-max(0.0, e1["pbt"][p]) * 0.25)
        months_of_inflation = max(0, i - 1)  # inflation_pct is set from 2027-01, the third forward month
        assert e1["inflation_index"][p] == pytest.approx(1.03 ** (months_of_inflation / 12))
        assert e1["other_opex"][p] == pytest.approx(-150_000.0 * 1.03 ** (months_of_inflation / 12))
        ar, inventory, ap = closing_ar, closing_inv, closing_ap
        ppe = ppe + capex + e1["depreciation"][p]
        debt -= 20_000.0
    assert result.entities["E2"]["revenue"]["2027-05"] == 800_000.0  # the revenue driver when no volume x price


def test_FIN05_fte_rollforward_and_bonus_accrual_vs_payment() -> None:
    inp = make_input()
    result = run(inp)
    e1 = result.entities["E1"]
    expected_closing = {"2026-11": 40, "2026-12": 40, "2027-01": 42, "2027-02": 41, "2027-03": 41, "2027-04": 42}
    previous = 40.0
    accrued = inp.entity("E1").opening["accrued_payroll"]
    for p in PERIODS:
        assert e1["opening_fte"][p] == previous
        assert e1["closing_fte"][p] == pytest.approx(
            e1["opening_fte"][p] + e1["hires"][p] - e1["exits"][p] + e1["transfers_in"][p] - e1["transfers_out"][p])
        if p in expected_closing:
            assert e1["closing_fte"][p] == expected_closing[p]
        salary = (e1["opening_fte"][p] + e1["closing_fte"][p]) / 2 * 6_000.0
        accrual = salary * 0.10
        # cost is recognised every month: salary + benefits + bonus accrual
        assert e1["personnel"][p] == pytest.approx(-(salary * 1.20 + accrual))
        accrued += accrual
        if p == "2027-03":  # bonus_payment_month = 3: the whole accrued balance is paid in cash
            assert e1["bonus_paid"][p] == pytest.approx(accrued)
            assert e1["payroll_paid"][p] == pytest.approx(salary * 1.20 + accrued)
            accrued = 0.0
        else:
            assert e1["bonus_paid"][p] == 0.0
            assert e1["payroll_paid"][p] == pytest.approx(salary * 1.20)
        assert e1["accrued_payroll"][p] == pytest.approx(accrued)
        previous = e1["closing_fte"][p]
    assert e1["personnel"]["2026-11"] == pytest.approx(-312_000.0)  # 40 FTE x 6,000 x (1 + 20 % + 10 %)
    assert e1["bonus_paid"]["2027-03"] == pytest.approx(172_100.0)  # 50,000 opening + five monthly accruals
    group = result.group
    assert group["closing_fte"]["2027-03"] == e1["closing_fte"]["2027-03"] + result.entities["E2"]["closing_fte"][
        "2027-03"]
    assert result.check("fte_rollforward")["status"] == "PASS"


def test_fte_rollforward_flags_an_inconsistent_opening_and_refuses_negative_staff() -> None:
    inp = make_input()
    inp.workforce["E2"]["2027-02"]["opening_fte"] = 30.0  # the roll-forward gives 25
    check = run(inp).check("fte_rollforward")
    assert check["status"] == "FAIL"
    assert {"scope": "E2", "period": "2027-02", "diff": 5.0} in check["where"]
    bad = make_input()
    bad.workforce["E2"]["2026-12"]["exits"] = 30.0
    with pytest.raises(EngineInputError, match="closing FTE"):
        run(bad)


def test_ratios_are_recomputed_from_totals_not_averaged() -> None:
    # constructed case: E1 is large with a thin margin, E2 small with a wide one (low other opex)
    result = run(make_input(e2_other_opex=20_000.0))
    p = "2026-11"
    e1, e2, group = result.entities["E1"], result.entities["E2"], result.group
    assert e1["revenue"][p] > e2["revenue"][p] and e2["ebitda_margin_pct"][p] > 2 * e1["ebitda_margin_pct"][p]
    expected = (e1["ebitda"][p] + e2["ebitda"][p]) / (e1["revenue"][p] + e2["revenue"][p]) * 100
    average = (e1["ebitda_margin_pct"][p] + e2["ebitda_margin_pct"][p]) / 2
    assert group["ebitda_margin_pct"][p] == pytest.approx(expected)
    assert group["ebitda_margin_pct"][p] == pytest.approx(group["ebitda"][p] / group["revenue"][p] * 100)
    assert abs(group["ebitda_margin_pct"][p] - average) > 1.0  # averaging the entity margins would be wrong
    assert group["gross_margin_pct"][p] == pytest.approx(group["gross_profit"][p] / group["revenue"][p] * 100)
    fy_margin = result.kpi("ebitda_margin_fy_pct")
    assert fy_margin == pytest.approx(result.kpi("ebitda_fy") / result.kpi("revenue_fy") * 100)


def test_missing_driver_raises_with_entity_driver_and_period() -> None:
    inp = make_input()
    del inp.entity("E2").drivers["cogs_pct"]["2027-03"]
    with pytest.raises(EngineInputError) as err:
        run(inp)
    assert err.value.code == "MISSING_INPUT"
    assert (err.value.entity_id, err.value.driver_id, err.value.period) == ("E2", "cogs_pct", "2027-03")
    assert "E2" in str(err.value) and "cogs_pct" in str(err.value) and "2027-03" in str(err.value)
    no_price = make_input()
    del no_price.entity("E1").drivers["price"]["2027-07"]  # volume and price both exist: no fallback
    with pytest.raises(EngineInputError, match="price"):
        run(no_price)
    no_revenue = make_input()
    del no_revenue.entity("E2").drivers["revenue"]
    with pytest.raises(EngineInputError, match="no revenue driver"):
        run(no_revenue)
    no_workforce = make_input()
    del no_workforce.workforce["E2"]["2027-04"]["benefits_pct"]
    with pytest.raises(EngineInputError, match="benefits_pct"):
        run(no_workforce)


def test_inputs_the_engine_refuses() -> None:
    unbalanced = make_input()
    unbalanced.entity("E1").opening["cash"] += 1.0
    with pytest.raises(EngineInputError, match="does not balance"):
        run(unbalanced)
    with pytest.raises(EngineInputError, match="fraction"):
        run(make_input(tax_rate=25.0))
    gap = make_input()
    gap.periods = [p for p in PERIODS if p != "2027-02"]
    with pytest.raises(EngineInputError, match="consecutive"):
        run(gap)
    closed = make_input()
    closed.entity("E1").drivers["price"]["2026-10"] = 150.0
    with pytest.raises(EngineInputError) as err:
        run(closed)
    assert err.value.code == "CLOSED_PERIOD"
    unknown = make_input()
    unknown.entity("E1").drivers["fx_rate"] = {"2026-11": 1.1}
    assert any("fx_rate" in w for w in run(unknown).warnings)  # unused drivers are named, not dropped silently


def test_input_hash_and_json_round_trip_are_stable() -> None:
    inp = make_input()
    first = run(inp)
    assert first.engine_version == ENGINE_VERSION
    assert len(first.input_hash) == 64 and first.input_hash == input_hash(inp)
    again = ModelInput.from_dict(json.loads(json.dumps(inp.to_dict())))
    assert input_hash(again) == first.input_hash
    assert run(again).to_dict() == first.to_dict()
    assert ModelResult.from_dict(json.loads(json.dumps(first.to_dict()))).to_dict() == first.to_dict()
    changed = make_input()
    changed.entity("E2").drivers["dso_days"]["2027-05"] = 61.0
    assert input_hash(changed) != first.input_hash
    tiny = make_input()
    tiny.entity("E2").drivers["dso_days"]["2027-05"] = 60.0 + 1e-9  # below the 6-dp canonical rounding
    assert input_hash(tiny) == first.input_hash
    with pytest.raises(EngineInputError, match="unknown policy"):
        ModelInput.from_dict({**inp.to_dict(), "policies": {**inp.policies.to_dict(), "tax_rat": 0.2}})


def test_eliminations_are_explicit_and_balanced() -> None:
    plain = run(make_input())
    inp = make_input()
    inp.eliminations = [
        {"rule_id": "IC-sales", "lines": ["revenue", "cogs", "ar", "ap", "collections", "supplier_payments"],
         "amount": 50_000.0},
        {"rule_id": "IC-fee", "lines": ["revenue", "other_opex"], "pct": 2.0, "entity_id": "E2",
         "base_line": "revenue", "periods": ["2027-01"]},
    ]
    result = run(inp)
    assert result.ok, result.checks
    g, b = result.group, plain.group
    assert g["revenue"]["2026-11"] == pytest.approx(b["revenue"]["2026-11"] - 50_000.0)
    assert g["cogs"]["2026-11"] == pytest.approx(b["cogs"]["2026-11"] + 50_000.0)
    assert g["revenue"]["2027-01"] == pytest.approx(b["revenue"]["2027-01"] - 50_000.0 - 16_000.0)
    for p in PERIODS:
        assert g["net_profit"][p] == pytest.approx(b["net_profit"][p])
        assert g["cfo"][p] == pytest.approx(b["cfo"][p])
        assert g["closing_cash"][p] == pytest.approx(b["closing_cash"][p])
    assert result.entities == plain.entities  # entities are untouched; only the group view eliminates
    one_sided = make_input()
    one_sided.eliminations = [{"rule_id": "bad", "lines": ["revenue"], "amount": 1.0}]
    with pytest.raises(EngineInputError, match="not balanced"):
        run(one_sided)


def test_dividends_and_facility_financing() -> None:
    inp = make_input(dividend_schedule={"2027-04": 200_000.0, "2028-04": 1.0})
    result = run(inp)
    e1 = result.entities["E1"]
    assert e1["dividends"]["2027-04"] == 200_000.0
    assert result.entities["E2"]["dividends"]["2027-04"] == 0.0  # paid by the parent (first entity)
    assert e1["cff"]["2027-04"] == pytest.approx(-20_000.0 - 200_000.0)
    assert any("2028-04" in w for w in result.warnings)
    # an opening facility is repaid automatically from cash above the floor
    repay = make_input(facility_limit=500_000.0)
    repay.entity("E2").opening["facility"] = 100_000.0
    repay.entity("E2").opening["cash"] += 100_000.0
    out = run(repay)
    assert out.entities["E2"]["facility_repay"]["2026-11"] == pytest.approx(100_000.0)
    assert out.entities["E2"]["facility"]["2026-11"] == 0.0
    assert out.ok


def test_shared_facility_is_drawn_in_entity_order() -> None:
    inp = make_input(cash_floor=800_000.0, facility_limit=300_000.0)
    result = run(inp)
    p = "2026-11"
    e1, e2 = result.entities["E1"], result.entities["E2"]
    need_e1 = 800_000.0 - e1["cash_before_financing"][p]
    need_e2 = 800_000.0 - e2["cash_before_financing"][p]
    assert 0 < need_e1 < 300_000.0 < need_e1 + need_e2
    assert e1["facility_draw"][p] == pytest.approx(need_e1)
    assert e2["facility_draw"][p] == pytest.approx(300_000.0 - need_e1)
    assert e2["unfunded_shortfall"][p] == pytest.approx(need_e2 - (300_000.0 - need_e1))
    assert result.ok


def test_line_dependencies_and_paths() -> None:
    deps = line_dependencies()
    assert {"ar", "collections", "cfo", "closing_cash"} <= set(deps["dso_days"])
    assert "revenue" not in deps["dso_days"]
    assert {"revenue", "ebitda", "ar", "closing_cash"} <= set(deps["price"])
    assert {"personnel", "accrued_payroll", "payroll_paid"} <= set(deps["bonus_pct"])
    assert dependency_path("dso_days", "closing_cash") == [
        "dso_days", "ar", "collections", "cfo", "cash_before_financing", "closing_cash"]
    assert dependency_path("price", "ebitda") == ["price", "revenue", "gross_profit", "ebitda"]
    assert dependency_path("dpo_days", "revenue") is None


def test_runs_are_deterministic() -> None:
    assert run(make_input()).to_dict() == run(make_input()).to_dict()


# ----------------------------------------------------------------------------------------------- the group cash pool


def _pool_input():
    from modules.budgeting_fpa.engine.tests import make_input

    inp = make_input()
    parent, sub = inp.entities[0].entity_id, inp.entities[1].entity_id
    # the subsidiary owes the parent 300 through the pool (a payable on its side, a receivable on the parent's)
    inp.entities[1].opening["other_liabilities"] += 300.0
    inp.entities[1].opening["cash"] += 300.0
    inp.entities[0].opening["other_assets"] += 300.0
    inp.entities[0].opening["cash"] -= 300.0
    inp.policies.cash_pool_entity_id = parent
    inp.pool_opening = {sub: -300.0}
    return inp, parent, sub


def test_cash_pool_sweeps_to_the_pool_entity_and_ties_out():
    inp, parent, sub = _pool_input()
    res = run(inp)
    assert all(c["status"] == "PASS" for c in res.checks), res.checks
    for p in res.periods:
        assert abs(res.entities[sub]["closing_cash"][p] - inp.policies.floor_for(sub)) < 1e-6
        assert abs(res.entities[sub]["cash_pool"][p] + res.entities[parent]["cash_pool"][p]) < 1e-6
        assert res.entities[sub]["facility"][p] == 0.0  # only the pool entity borrows


def test_cash_pool_balances_leave_the_group():
    inp, parent, sub = _pool_input()
    res = run(inp)
    last = res.periods[-1]
    gross_oa = res.entities[parent]["other_assets"][last] + res.entities[sub]["other_assets"][last]
    gross_ol = res.entities[parent]["other_liabilities"][last] + res.entities[sub]["other_liabilities"][last]
    elim = res.group["cash_pool_elim"][last]
    assert abs(res.group["other_assets"][last] - (gross_oa - elim)) < 1e-6
    assert abs(res.group["other_liabilities"][last] - (gross_ol - elim)) < 1e-6
    # the parent's receivable and the subsidiary's payable move together: what is left nets to the same elimination
    assert abs(elim - (-res.entities[sub]["cash_pool_balance"][last])) < 1e-6


def test_cash_pool_needs_a_known_pool_entity():
    inp, parent, sub = _pool_input()
    inp.policies.cash_pool_entity_id = "nowhere"
    with pytest.raises(EngineInputError, match="cash_pool_entity_id"):
        run(inp)
