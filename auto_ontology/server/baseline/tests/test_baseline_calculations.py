"""Pure arithmetic of the baseline (Step 05 §3.3, §5): periods, formulas, signs, bridges, balance sheet, drivers,
hashes. No database. Test ids are the spec's BL-0xx."""

from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from auto_ontology.server.baseline import calc

D = Decimal
ROOT = Path(__file__).resolve().parents[4]


def _cal(
    start: str = "2025-01",
    n: int = 36,
    fy_start: int = 1,
    closed_to: str = "2026-10",
    open_: str = "2026-11",
) -> list[dict]:
    out = []
    y, m = int(start[:4]), int(start[5:7])
    for _ in range(n):
        p = f"{y}-{m:02d}"
        fy = y if fy_start == 1 else (y + 1 if m >= fy_start else y)
        out.append(
            {
                "period": p,
                "fiscal_year": fy,
                "status": "closed"
                if p <= closed_to
                else ("open" if p == open_ else "future"),
            }
        )
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


# ----------------------------------------------------------------------------------------------- periods


def test_bl013_bl014_bl015_bl016_bl026_periods_of_qarnet_calendar():
    p = calc.fiscal_periods(_cal(), "2026-10", 1, 2027)
    assert not p["errors"]
    assert p["current_ytd"] == [
        f"2026-{m:02d}" for m in range(1, 11)
    ]  # BL-015: ten months, no full year
    assert p["prior_ytd"] == [
        f"2025-{m:02d}" for m in range(1, 11)
    ]  # BL-016: the same fiscal months
    assert "2026-11" not in p["current_ytd"] and p["missing_outlook"] == [
        "2026-11",
        "2026-12",
    ]  # BL-013/014
    assert p["open_or_future"] == {"2026-11": "open", "2026-12": "future"}
    assert p["target_horizon"] == [
        f"2027-{m:02d}" for m in range(1, 13)
    ]  # BL-026: Jan–Dec, not cutoff + 12
    assert p["labels"]["current_ytd"] == "FY2026 YTD · Jan 2026 – Oct 2026"


def test_bl014_open_cutoff_is_an_error_not_an_actual():
    p = calc.fiscal_periods(_cal(), "2026-11", 1)
    assert any("not closed" in e for e in p["errors"])


def test_bl017_prior_full_year_only_when_twelve_closed_months():
    assert calc.fiscal_periods(_cal(), "2026-10")["prior_fy_complete"] is True
    short = [r for r in _cal() if r["period"] != "2025-06"]
    p = calc.fiscal_periods(short, "2026-10")
    assert p["prior_fy_complete"] is False and any(
        "not contiguous" in e for e in p["errors"]
    )
    assert "2025-06" in p["prior_ytd_missing"]


def test_bl018_non_january_fiscal_year_uses_the_calendar_mapping():
    cal = _cal(
        "2024-04", 48, fy_start=4, closed_to="2026-10"
    )  # FY runs Apr–Mar, named by its end year
    p = calc.fiscal_periods(cal, "2026-10", 4)
    assert not p["errors"], p["errors"]
    assert (
        p["fiscal_year"] == 2027
        and p["current_ytd"][0] == "2026-04"
        and p["current_ytd"][-1] == "2026-10"
    )
    assert p["prior_ytd"] == [f"2025-{m:02d}" for m in range(4, 11)]
    assert p["missing_outlook"] == [
        "2026-11",
        "2026-12",
        "2027-01",
        "2027-02",
        "2027-03",
    ]
    # the company row disagreeing with the calendar is an error, never a silent January
    assert any(
        "starts in" in e for e in calc.fiscal_periods(cal, "2026-10", 1)["errors"]
    )


def test_duplicate_fiscal_period_is_rejected():
    cal = _cal() + [{"period": "2026-03", "fiscal_year": 2026, "status": "closed"}]
    assert any("duplicate" in e for e in calc.fiscal_periods(cal, "2026-10")["errors"])


# ----------------------------------------------------------------------------------------------- formulas and signs


def _rows(**lines: float) -> list[dict]:
    return [
        {"period": "2026-01", "entity_id": "e1", "bu_id": "b1", "line": ln, "amount": v}
        for ln, v in lines.items()
    ]


def test_bl027_ebitda_uses_four_lines_only():
    k = calc.kpis(
        calc.pl_lines(
            _rows(
                revenue=1000,
                cogs=-400,
                personnel=-100,
                other_opex=-50,
                depreciation=-70,
                interest=-20,
                tax=-30,
            ),
            ["2026-01"],
        )
    )
    assert (
        k["ebitda"] == D(450)
        and k["ebit"] == D(380)
        and k["pbt"] == D(360)
        and k["net_profit"] == D(330)
    )
    assert k["gross_profit"] == D(600) and k["ebitda_margin_pct"] == D(45)


def test_bl028_bl029_favourable_by_direction_and_display_sign():
    # a cost of -100 that becomes -120: actual − budget = -20, unfavourable (never "+20 favourable")
    c = calc.compare(D(-120), D(-100), "higher_is_better")
    assert c["delta"] == -20.0 and c["favourable"] is False
    k = calc.kpis(
        {"personnel": D(-100), "other_opex": D(-20), "revenue": D(500), "cogs": D(-200)}
    )
    assert k["operating_costs"] == D(120) and k["personnel"] == D(
        -100
    )  # display positive, canonical kept
    up = calc.compare(
        D(130), D(120), "lower_is_better"
    )  # operating costs up 10: unfavourable
    assert up["favourable"] is False


def test_bl036_zero_or_missing_reference_has_no_percentage():
    pct, why = calc.pct_change(D(10), D(0))
    assert pct is None and why == "DENOMINATOR_ZERO"
    assert calc.pct_change(D(-50), D(-100)) == (
        50.0,
        None,
    )  # |reference| in the denominator
    assert calc.compare(D(1), None, "higher_is_better") is None
    assert (
        calc.kpis(
            {"revenue": D(0), "cogs": D(0), "personnel": D(0), "other_opex": D(0)}
        )["ebitda_margin_pct"]
        is None
    )


def test_missing_line_is_none_not_zero():
    k = calc.kpis({"revenue": D(100)})
    assert k["ebitda"] is None and k["cogs"] is None


def test_bl032_bridge_ties_to_actual_ebitda():
    act = {
        "revenue": D("1000.10"),
        "cogs": D("-400.05"),
        "personnel": D(-100),
        "other_opex": D(-50),
    }
    bud = {
        "revenue": D(1100),
        "cogs": D(-450),
        "personnel": D(-90),
        "other_opex": D(-60),
    }
    b = calc.ebitda_bridge(act, bud)
    assert b["status"] == "TIED" and b["residual"] == 0.0
    deltas = [s["value"] for s in b["steps"] if s["kind"] == "delta"]
    assert b["steps"][0]["value"] + sum(deltas) == pytest.approx(
        b["steps"][-1]["value"], abs=0.01
    )
    assert [s["step"] for s in b["steps"][1:-1]] == [
        "Revenue",
        "Cost of sales",
        "Personnel cost",
        "Other operating cost",
    ]
    assert calc.ebitda_bridge(act, {"revenue": D(1)})["status"] == "UNAVAILABLE"


def test_bl013_non_finite_amount_is_an_error():
    for bad in (float("nan"), float("inf"), "x"):
        with pytest.raises(calc.CalcError):
            calc.dec(bad)
    assert calc.dec(0.1) + calc.dec(0.2) == D("0.3")  # exact decimal, no float drift


# ----------------------------------------------------------------------------------------------- balance sheet


def _bs(e: str, p: str, cash: float, debt: float, equity: float) -> list[dict]:
    return [
        {"period": p, "entity_id": e, "line": "cash", "balance": cash},
        {"period": p, "entity_id": e, "line": "debt", "balance": debt},
        {"period": p, "entity_id": e, "line": "equity", "balance": equity},
    ]


def test_bl030_bl031_balance_sheet_per_entity_no_netting():
    rows = (
        _bs("e1", "2026-10", 100, 60, 40)
        + _bs("e2", "2026-10", 100, 60, 45)
        + _bs("e3", "2026-10", 100, 60, 35)
    )
    res = {
        r["entity_id"]: r
        for r in calc.bs_residuals(rows, ["2026-10"], ["e1", "e2", "e3"])
    }
    assert res["e1"]["status"] == "BALANCED"
    # e2 is -5 and e3 is +5: the group nets to zero, each entity still fails
    assert res["e2"]["status"] == res["e3"]["status"] == "UNBALANCED"
    assert res["e2"]["residual"] == -5.0 and res["e3"]["residual"] == 5.0
    assert calc.bs_residuals(rows, ["2026-09"], ["e1"])[0]["status"] == "MISSING"


# ----------------------------------------------------------------------------------------------- drivers


def _drv(
    e: str,
    ps: list[str],
    v: float,
    p: float,
    vu: str = "bbl/month",
    pu: str = "AED/bbl",
) -> list[dict]:
    return [
        r
        for x in ps
        for r in (
            {
                "period": x,
                "entity_id": e,
                "driver_code": "volume",
                "value": v,
                "unit": vu,
            },
            {
                "period": x,
                "entity_id": e,
                "driver_code": "price",
                "value": p,
                "unit": pu,
            },
        )
    ]


def test_bl034_single_product_price_volume_closes_with_residual():
    cur, ref = ["2026-01", "2026-02"], ["2025-01", "2025-02"]
    drv = _drv("e1", cur, 110, 9) + _drv("e1", ref, 100, 10)
    r = calc.price_volume(D(110 * 9 * 2), D(100 * 10 * 2), drv, cur, ref, "e1")
    assert r["status"] == "AVAILABLE"
    assert (
        r["volume_effect"] == 200.0 and r["price_effect"] == -220.0
    )  # (220-200)*10 ; 220*(9-10)
    assert r["volume_effect"] + r["price_effect"] + r["residual"] == pytest.approx(
        r["revenue_change"]
    )
    # a ledger figure that differs from P×V shows as residual, never hidden
    r2 = calc.price_volume(D(110 * 9 * 2 + 50), D(100 * 10 * 2), drv, cur, ref, "e1")
    assert r2["residual"] == 50.0


def test_bl033_no_driver_no_split():
    r = calc.price_volume(D(10), D(9), [], ["2026-01"], ["2025-01"], "e1")
    assert r["status"] == "UNAVAILABLE" and "missing" in r["reason"]


def test_bl035_unit_change_blocks_split_and_units_never_summed():
    cur, ref = ["2026-01"], ["2025-01"]
    drv = _drv("e1", cur, 1, 1, vu="mscf/month") + _drv("e1", ref, 1, 1, vu="bbl/month")
    assert calc.price_volume(D(1), D(1), drv, cur, ref, "e1")["status"] == "UNAVAILABLE"
    ch = calc.driver_changes(drv, cur, ref, {"e1"})
    assert {(c["unit"], c["status"]) for c in ch if c["driver"] == "volume"} == {
        ("mscf/month", "INCOMPLETE"),
        ("bbl/month", "INCOMPLETE"),
    }


def test_bl042_driver_change_is_descriptive():
    cur, ref = ["2026-01"], ["2025-01"]
    ch = calc.driver_changes(
        _drv("e1", cur, 90, 10) + _drv("e1", ref, 100, 10), cur, ref, {"e1"}
    )
    vol = next(c for c in ch if c["driver"] == "volume")
    assert vol["pct"] == -10.0 and vol["basis"] == "sum" and "cause" not in vol


# ----------------------------------------------------------------------------------------------- materiality, hashes


def test_bl043_materiality_is_the_engines():
    from modules.budgeting_fpa.engine import budget as B

    for var, ref in ((D(60), D(1000)), (D(40), D(1000)), (D(6), D(100))):
        assert calc.material(var, ref, 5.0, 50.0) == B.materiality(var, ref, 5.0, 50.0)
    assert calc.material(D(60), D(1000), 5.0, 50.0)[0] is True
    assert (
        calc.material(D(6), D(100), 5.0, 50.0)[0] is False
    )  # 6% but below the absolute threshold


def test_metric_definition_conflict_is_reported_not_overridden():
    assert (
        calc.metric_conflicts(
            {
                "ebitda": {
                    "where": "line IN ('revenue', 'cogs', 'personnel', 'other_opex')"
                }
            }
        )
        == {}
    )
    c = calc.metric_conflicts({"ebitda": {"where": "line IN ('revenue', 'cogs')"}})
    assert set(c) == {"ebitda"}


def test_bl086_canonical_hash_byte_stable_and_parity_with_step01_checker():
    rows = [
        {"period": "2026-01", "amount": D("1.50"), "id": "b"},
        {"period": "2026-01", "amount": D("2"), "id": "a"},
    ]
    same = [
        {"id": "a", "period": "2026-01", "amount": D("2.00")},
        {"id": "b", "amount": D("1.5"), "period": "2026-01"},
    ]
    assert calc.rows_hash(rows, ["id"]) == calc.rows_hash(same, ["id"])
    assert calc.chash({"b": 1.5, "a": [D("2.00")]}) == calc.chash(
        {"a": [2.0], "b": D("1.50")}
    )
    spec = importlib.util.spec_from_file_location(
        "step01_check", ROOT / "scripts/step01/check.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["step01_check"] = (
        mod  # dataclasses resolve annotations through sys.modules
    )
    try:
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
    finally:
        sys.modules.pop("step01_check", None)
    assert calc.rows_hash(rows, ["id"]) == mod.content_hash(
        rows, ["id"]
    )  # no forked normalisation


def test_robust_outliers_method_needs_history():
    s = [(f"2025-{m:02d}", D(100)) for m in range(1, 12)]
    assert calc.robust_outliers(s) == []  # fewer than 12 points: no flag
    s = [(f"2025-{m:02d}", D(100 + m % 3)) for m in range(1, 13)] + [
        ("2026-01", D(500))
    ]
    assert [o["period"] for o in calc.robust_outliers(s)] == ["2026-01"]
