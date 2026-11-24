"""M4 FF-PF-06 (PF-P1-02): the evidence behind an interval is stated per level and required for production."""

from __future__ import annotations

import pytest

from auto_ontology.server.predict import engines, pipeline


def _rows(origins: int, h: int, lv: int = 80, bound: float | None = 5.0) -> list[dict]:
    return [{"origin": f"o{o}", "step": k, "actual": 10.0, f"lo{lv}": bound, f"hi{lv}": 15.0}
            for o in range(origins) for k in range(1, h + 1)]


@pytest.mark.parametrize(("origins", "h", "status"), [(0, 3, "unavailable"), (2, 1, "thin"), (2, 12, "thin"),
                                                       (3, 6, "thin"), (4, 3, "supported"), (6, 12, "supported")])
def test_support_counts_origins_per_forecast_month(origins: int, h: int, status: str) -> None:
    s = engines.interval_support(_rows(origins, h), h)["80"]
    assert s["status"] == status and s["origins_per_month"] == origins and s["points"] == origins * h


def test_the_weakest_month_decides_and_missing_bounds_do_not_count() -> None:
    rows = [r for r in _rows(6, 3) if not (r["step"] == 3 and r["origin"] > "o1")]
    assert engines.interval_support(rows, 3)["80"]["status"] == "thin"
    assert engines.interval_support(_rows(6, 3, bound=None), 3)["80"]["status"] == "unavailable"
    assert engines.interval_support(_rows(6, 3), 3)["95"]["status"] == "unavailable"


def _ev(rows: list[dict]) -> dict:
    m = {"wape": .1, "bias": 0, "coverage80": .8}
    return {"backtest": {"rolling": m, "holdout": m}, "backtest_rows": rows}


def _crit(acc: dict, lv: int) -> dict:
    return next(c for c in acc["criteria"] if c["criterion"].startswith(f"{lv}% interval backtested"))


def test_production_needs_support_at_the_required_levels() -> None:
    cfg = {"horizon_months": 3, "approval_tier": 2}
    assert not pipeline.acceptance(cfg, _ev(_rows(2, 3)), None)["all_pass"]
    good = pipeline.acceptance(cfg, _ev(_rows(6, 3)), None)
    assert good["all_pass"] and _crit(good, 80)["observed"] == 6
    material = pipeline.acceptance({**cfg, "required_interval_levels": [80, 95]}, _ev(_rows(6, 3)), None)
    assert not material["all_pass"] and not _crit(material, 95)["pass"]
    exploratory = pipeline.acceptance({**cfg, "approval_tier": 1}, _ev(_rows(2, 3)), None)
    assert not any("interval backtested" in c["criterion"] for c in exploratory["criteria"])


def test_new_evaluations_hold_the_80_range_within_ten_points_even_on_a_wider_stored_spec() -> None:
    base = {"rolling": {"wape": 0.2}, "holdout": {"wape": 0.2}}
    cfg = {"approval_tier": 1, "acceptance": {"max_coverage_gap": 0.20}}

    def met(cov: float) -> bool:
        ev = {"backtest": {"rolling": {"wape": 0.1, "bias": 0, "coverage80": cov}, "holdout": {"wape": 0.1}}}
        c = next(x for x in pipeline.acceptance(cfg, ev, base)["criteria"] if "80% interval covers" in x["criterion"])
        assert "± 10%" in c["criterion"]
        return c["pass"]

    assert met(0.70) and met(0.90)
    assert not met(0.69) and not met(0.91)
