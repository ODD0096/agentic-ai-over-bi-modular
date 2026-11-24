"""Sensitivities (M05-F02): one-way tornado order, a reproducible two-way grid, stress tests."""

from __future__ import annotations

import pytest

from modules.budgeting_fpa.engine.scenario import Delta, apply_deltas
from modules.budgeting_fpa.engine.sensitivity import one_way, stress, two_way
from modules.budgeting_fpa.engine.statements import EngineInputError, run
from modules.budgeting_fpa.engine.tests import make_input

DRIVERS = ["dso_days", "price", "cogs_pct", "other_opex", "cost_per_fte_month", "volume"]


def test_M05_F02_one_way_is_a_sorted_reproducible_tornado() -> None:
    inp = make_input()
    out = one_way(inp, DRIVERS, pct=10)
    assert out == one_way(make_input(), DRIVERS, pct=10)  # identical, including the hash
    rows = out["rows"]
    swings = [r["kpis"]["ebitda_fy"]["swing"] for r in rows]
    assert swings == sorted(swings, reverse=True)
    assert rows[0]["driver_id"] == "cogs_pct"
    assert {r["driver_id"] for r in rows[1:3]} == {"price", "volume"}  # same revenue effect, same swing
    assert rows[1]["kpis"]["ebitda_fy"]["swing"] == pytest.approx(rows[2]["kpis"]["ebitda_fy"]["swing"])
    dso = next(r for r in rows if r["driver_id"] == "dso_days")
    assert dso["kpis"]["ebitda_fy"]["swing"] == 0.0  # DSO moves cash, not EBITDA
    assert dso["kpis"]["closing_cash_end"]["swing"] > 0
    assert dso["low_value"] == pytest.approx(dso["base_value"] * 0.9)
    assert dso["high_value"] == pytest.approx(dso["base_value"] * 1.1)
    price = next(r for r in rows if r["driver_id"] == "price")
    base_ebitda = run(inp).kpi("ebitda_fy")
    high = run(apply_deltas(inp, [Delta(driver_id="price", period_from="2026-11", pct_change=10.0)])).kpi("ebitda_fy")
    assert price["kpis"]["ebitda_fy"]["base"] == pytest.approx(base_ebitda)
    assert price["kpis"]["ebitda_fy"]["impact_high"] == pytest.approx(high - base_ebitda)
    assert price["kpis"]["ebitda_fy"]["impact_low"] < 0 < price["kpis"]["ebitda_fy"]["impact_high"]
    with pytest.raises(EngineInputError):
        one_way(inp, ["no_such_driver"])


def test_M05_F02_two_way_grid_is_reproducible_and_matches_single_runs() -> None:
    inp = make_input()
    steps1, steps2 = [-5.0, 0.0, 5.0], [-2.0, 0.0, 2.0, 4.0]
    out = two_way(inp, "price", "cogs_pct", steps1, steps2, kpi="ebitda_fy")
    again = two_way(make_input(), "price", "cogs_pct", steps1, steps2, kpi="ebitda_fy")
    assert out["grid"] == again["grid"] and out["result_hash"] == again["result_hash"]
    assert len(out["grid"]) == 3 and all(len(row) == 4 for row in out["grid"])
    assert out["grid"][1][1] == pytest.approx(out["base"])
    assert out["delta_grid"][1][1] == pytest.approx(0.0)
    manual = run(apply_deltas(inp, [Delta(driver_id="price", period_from="2026-11", pct_change=5.0),
                                    Delta(driver_id="cogs_pct", period_from="2026-11", pct_change=-2.0)]))
    assert out["grid"][2][0] == pytest.approx(manual.kpi("ebitda_fy"))
    # monotone where the economics say so: higher price up, higher cost share down
    assert out["grid"][0][1] < out["grid"][1][1] < out["grid"][2][1]
    assert out["grid"][1][0] > out["grid"][1][1] > out["grid"][1][2]
    absolute = two_way(inp, "dso_days", "dpo_days", [0.0, 10.0], [0.0, 10.0], kpi="closing_cash_end",
                       mode="abs_change")
    assert absolute["grid"][1][0] < absolute["grid"][0][0] < absolute["grid"][0][1]


def test_stress_reports_kpis_constraints_and_feasibility() -> None:
    inp = make_input(facility_limit=0.0)
    out = stress(inp, [
        [Delta(driver_id="price", period_from="2027-01", pct_change=-5.0)],
        [{"driver_id": "dso_days", "period_from": "2027-01", "abs_change": 60.0},
         {"driver_id": "other_opex", "period_from": "2027-01", "pct_change": 20.0}],
    ], names=["price -5 %", "collections freeze"])
    first, second = out["results"]
    assert first["name"] == "price -5 %" and first["feasible"] is True
    assert first["delta_vs_base"]["ebitda_fy"] < 0
    assert second["feasible"] is False and second["constraints"]["cash_floor"] == "BREACH"
    assert second["checks_pass"] is True  # a breach is a result, not a broken model
    assert out == stress(make_input(facility_limit=0.0), [
        [Delta(driver_id="price", period_from="2027-01", pct_change=-5.0)],
        [{"driver_id": "dso_days", "period_from": "2027-01", "abs_change": 60.0},
         {"driver_id": "other_opex", "period_from": "2027-01", "pct_change": 20.0}],
    ], names=["price -5 %", "collections freeze"])
