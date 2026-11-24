"""Scenario Planning's driver bridge: each driver's effect is its stated arithmetic over the rows, and the path is the
plan path plus the effects."""

from __future__ import annotations

import pytest

from auto_ontology.server.fpa.cockpit import bridge


def _ctx() -> dict:
    months = ["2026-11-01", "2026-12-01"]
    return {
        "last_month": "2026-10-01",
        "year": 2026,
        "months": months,
        "ytd": 1000.0,
        "plan": {m: {"total": 100.0, "up_rev": 80.0, "costs": -40.0} for m in months},
        "volumes": {
            "Upstream production": {"2025-11-01": 400.0, "2025-12-01": 400.0},
            "Refinery throughput": {"2025-11-01": 150.0, "2025-12-01": 150.0},
            "Midstream throughput": {"2025-11-01": 400.0, "2025-12-01": 400.0},
        },
        "latest": {
            "Brent": 80.0,
            "Crack spread": 10.0,
            "Gas price": 3.0,
            "Upstream production": 430.0,
            "Cost inflation": 110.0,
        },
        "pass_through": {"slope": 0.5, "r2": 0.2, "n": 34},
    }


def test_no_change_is_the_plan_path() -> None:
    out = bridge.evaluate(_ctx())
    assert out["totals"]["next12_plan"] == out["totals"]["next12_scenario"] == 200.0
    assert out["totals"]["fy_this_scenario"] == 1200.0


def test_each_driver_is_its_stated_arithmetic() -> None:
    out = bridge.evaluate(
        _ctx(),
        {
            "Brent": -10,
            "Crack spread": 10,
            "Gas price": 10,
            "Upstream production": -5,
            "Cost inflation": 5,
        },
    )
    eff = {d["driver"]: d["effect"] for d in out["by_driver"]}
    # Brent: pass-through × last year's volume (kboe/d) × 1000 × days × the change (−8 USD/bbl), in USD m
    assert eff["Brent"] == pytest.approx(0.5 * 400 * 1000 * (30 + 31) * -8 / 1e6)
    # crack: throughput (kbbl/d) × 1000 × days × the change (+1 USD/bbl)
    assert eff["Crack spread"] == pytest.approx(150 * 1000 * 61 * 1.0 / 1e6)
    # gas: throughput (mmscf/d) × days × 1,037 MMBtu per mmscf × the change (+0.3 USD/MMBtu)
    assert eff["Gas price"] == pytest.approx(400 * 61 * 1037 * 0.3 / 1e6)
    assert eff["Upstream production"] == pytest.approx(2 * 80 * -0.05)
    assert eff["Cost inflation"] == pytest.approx(2 * -40 * 0.05)
    assert out["totals"]["next12_change"] == pytest.approx(sum(eff.values()))


def test_a_change_is_checked() -> None:
    with pytest.raises(ValueError, match="Not a driver"):
        bridge.check({"Coal": 5})
    with pytest.raises(ValueError, match="at most"):
        bridge.check({"Brent": 80})
