"""Scenario Planning's planner on a small synthetic year (no database): operating cash flow is after income tax (as
Financial Statements shows it), the scenario reaches free cash flow, a next year's plan is compared with this year's
forecast, and the saved scenarios are compared side by side (screen audit, 20 Nov 2026)."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.fpa.cockpit import planner

BUD = {
    "version_id": "BUD-27",
    "version_name": "Budget FY27 v1",
    "version_type": "budget",
    "fiscal_year": 2027,
    "status": "draft",
}
LE = {
    "version_id": "LE-10",
    "version_name": "Latest estimate LE-10",
    "version_type": "latest_estimate",
    "fiscal_year": 2026,
    "status": "working",
}


def _rows(version: str | None, year: int, rev: float) -> list[dict[str, Any]]:
    out = []
    for m in range(1, 13):
        for line, v in (
            ("Revenue", rev),
            ("Cost of sales", -20.0),
            ("Operating cost", -30.0),
        ):
            r = {
                "m": f"{year}-{m:02d}-01",
                "segment": "Upstream",
                "region_id": "gulf",
                "pl_line": line,
                "well": False,
                "v": v,
            }
            out.append({**r, "version_id": version} if version else r)
    return out


@pytest.fixture
def ctx() -> dict[str, Any]:
    months = [f"2027-{m:02d}-01" for m in range(1, 13)]
    vol = {
        d: {f"2026-{m:02d}-01": 80.0 + m for m in range(1, 11)} for d in planner.MARKET
    }
    return {
        "last_month": "2026-10-01",
        "year": 2027,
        "years": [2026, 2027],
        "months": months,
        "baseline_version": BUD,
        "prior_version": LE,
        "plan_version": BUD,
        "plan": _rows("BUD-27", 2027, 100.0) + _rows("LE-10", 2026, 90.0),
        "bridge_version": None,
        "bridge": [],
        "actual": [r for r in _rows(None, 2026, 90.0) if r["m"] <= "2026-10-01"],
        "volumes": vol,
        "regions": {"gulf": "Gulf"},
        "pass_through": {"slope": 0.5, "r2": 0.9, "n": 10},
        "presets": [
            {
                "id": "DOWN",
                "name": "Downturn",
                "description": "",
                "sort": 1,
                "owner": "Noor Haldane",
                "changes": {"Upstream production": -10.0},
            }
        ],
        "capex": [
            {"m": m, "segment": "Upstream", "a": None, "le": None, "b": 5.0}
            for m in months
        ],
        "production": [],
        "tax_rate": 0.3,
    }


def test_operating_cash_flow_is_after_tax_and_reaches_free_cash_flow(
    ctx: dict[str, Any],
) -> None:
    out = planner.evaluate(ctx, "EBITDA")
    t = {r["line"]: r for r in out["table"]}
    ebitda = t["EBITDA"]["working"]
    assert ebitda == pytest.approx(12 * 50.0)
    # the plan's working capital is flat month to month here (the same P&L every month, no month before January), so
    # its year's cash flow is EBITDA less the tax at the year-to-date rate
    assert t["Operating cash flow"]["plan"] == pytest.approx(ebitda * 0.7)
    assert t["Free cash flow"]["plan"] == pytest.approx(
        t["Operating cash flow"]["plan"] - t["Capex"]["plan"]
    )
    assert out["tax_rate"] == 0.3


def test_a_next_years_plan_is_compared_with_this_years_forecast(
    ctx: dict[str, Any],
) -> None:
    t = {r["line"]: r for r in planner.evaluate(ctx, "EBITDA")["table"]}
    # LE-10 is FY26: its own twelve months (90 − 20 − 30 a month) set beside FY27's
    assert t["EBITDA"]["prior"] == pytest.approx(12 * 40.0)
    assert t["Net revenue"]["prior"] == pytest.approx(12 * 90.0)


def test_saved_scenarios_are_compared_with_their_owner(ctx: dict[str, Any]) -> None:
    rows = planner.compare(ctx, "EBITDA")
    assert [r["name"] for r in rows] == ["Downturn"] and rows[0][
        "owner"
    ] == "Noor Haldane"
    # 10% less upstream volume takes 10% of the open months' upstream revenue
    assert rows[0]["vs_baseline"] == pytest.approx(-0.1 * 12 * 100.0)
    assert (
        rows[0]["free_cash_flow"] is not None
        and "not a plan version" in rows[0]["status"]
    )
