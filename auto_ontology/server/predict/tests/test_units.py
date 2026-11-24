"""Unit tests for the parts of Predictive Intelligence and dashboard packs that need no database."""

from datetime import date

import numpy as np
import pandas as pd

from auto_ontology.server.packs import dashboards
from auto_ontology.server.predict import engines, governance, pipeline


def test_origins_keep_a_holdout_and_enough_training() -> None:
    orig, hold = engines.origins(36, 6)
    assert hold == 36 - 6 - 1
    assert max(orig) < hold
    assert min(orig) >= 17  # at least half the series to train on
    assert len(orig) <= 6


def test_acceptance_needs_every_criterion() -> None:
    ev = {"backtest": {"rolling": {"wape": 0.03, "coverage80": 0.78, "bias": -0.01}, "holdout": {"wape": 0.03}}}
    base = {"rolling": {"wape": 0.06}, "holdout": {"wape": 0.05}}
    ok = pipeline.acceptance({}, ev, base)
    assert ok["all_pass"]
    biased = {"backtest": {"rolling": {"wape": 0.03, "coverage80": 0.78, "bias": -0.2}, "holdout": {"wape": 0.03}}}
    assert not pipeline.acceptance({}, biased, base)["all_pass"]
    worse_holdout = {"backtest": {"rolling": {"wape": 0.03, "coverage80": 0.8, "bias": 0.0}, "holdout": {"wape": 0.09}}}
    assert not pipeline.acceptance({}, worse_holdout, base)["all_pass"]


def test_backtest_uses_only_periods_known_at_each_origin() -> None:
    periods = pd.date_range("2023-01-01", periods=30, freq="MS")
    df = pd.DataFrame({"period": periods, "value": 100 + np.arange(30, dtype=float),
                       "available_at": [p + pd.offsets.MonthEnd(0) for p in periods]})
    # period 20 arrived very late: it must be excluded at the origins before it was known
    df.loc[20, "available_at"] = periods[25] + pd.offsets.MonthEnd(0)
    bt = engines.backtest("naive", df, 3)
    late = [g for g in bt["gate"] if periods[20].date().isoformat() in g["excluded_late_periods"]]
    assert late, "the late period is reported as excluded"
    assert bt["rolling"]["wape"] is not None


def _trend_df(n: int = 36) -> pd.DataFrame:
    periods = pd.date_range("2022-01-01", periods=n, freq="MS")
    rng = np.random.default_rng(1)
    y = 1000 + 5 * np.arange(n) + rng.normal(0, 8, n)
    return pd.DataFrame({"period": periods, "value": y, "available_at": [p + pd.offsets.MonthEnd(0) for p in periods]})


def test_conformal_intervals_contain_the_forecast() -> None:
    bt = engines.backtest("gbm_lags", _trend_df(), 3)
    with_interval = [r for r in bt["rows"] + bt["holdout"]["rows"] if r["lo80"] is not None]
    assert with_interval
    for r in with_interval:
        assert r["lo80"] <= r["forecast"] <= r["hi80"]
        if r["lo95"] is not None:
            assert r["lo95"] <= r["lo80"] + 1e-9


def test_rolling_origins_never_forecast_into_the_holdout() -> None:
    for n, h in ((36, 6), (36, 3), (17, 3), (30, 12), (60, 12)):
        orig, hold = engines.origins(n, h)
        assert len(orig) <= 6
        assert all(o + h <= hold for o in orig), (n, h)  # every rolling target index <= hold
        assert not orig or min(orig) >= max(8, min(24, n // 2)) - 1
    bt = engines.backtest("naive", _trend_df(), 3)
    hold_first = bt["holdout"]["rows"][0]["target"]
    assert all(r["target"] < hold_first for r in bt["rows"])


def test_conformal_rank_rule() -> None:
    res = [9, -1, 5, 3, -7, 2, 8, -4, 6]  # |r| sorted: 1..9, n = 9
    assert engines.conformal_quantile(res, 80) == 8.0  # ceil(10 * 0.8) = 8th smallest
    assert engines.conformal_quantile(res, 95) is None  # ceil(10 * 0.95) = 10 > 9
    assert engines.conformal_quantile([1.0, 2.0, 3.0], 80) is None  # ceil(4 * 0.8) = 4 > 3
    assert engines.conformal_quantile([1.0, 2.0, 3.0, 4.0], 80) == 4.0  # ceil(5 * 0.8) = 4
    assert engines.conformal_quantile([], 80) is None


def test_sequential_conformal_uses_only_earlier_origins() -> None:
    bt = engines.backtest("gbm_lags", _trend_df(), 3)
    origins = [p["origin"] for p in bt["per_origin"]]
    assert len(origins) == 6
    first = [r for r in bt["rows"] if r["origin"] == origins[0]]
    assert first and all(r["lo80"] is None and r["hi80"] is None and r["calibration_n"] == 0 for r in first)
    for i, o in enumerate(origins):
        assert all(r["calibration_n"] == i for r in bt["rows"] if r["origin"] == o)
    # 80% needs 4 earlier origins: ceil((4 + 1) * 0.8) = 4
    assert all(r["lo80"] is None for r in bt["rows"] if r["calibration_n"] < 4)
    assert all(r["lo80"] is not None for r in bt["rows"] if r["calibration_n"] >= 4)
    # coverage is measured only over rows that have an interval
    assert bt["rolling"]["coverage80_n"] == sum(1 for r in bt["rows"] if r["lo80"] is not None)
    # the holdout uses every rolling error; 95% needs 19 and is unavailable
    assert bt["calibration_n"] == {"1": 6, "2": 6, "3": 6}
    assert all(r["lo80"] is not None and r["lo95"] is None for r in bt["holdout"]["rows"])
    assert bt["interval_note"] == "insufficient calibration"
    assert bt["conformal"]["1"]["95"] is None


def test_metrics_ignore_missing_bounds() -> None:
    rows = [{"actual": 10.0, "forecast": 11.0, "lo80": None, "hi80": None, "lo95": float("nan"), "hi95": float("nan")},
            {"actual": 10.0, "forecast": 11.0, "lo80": 9.0, "hi80": 12.0, "lo95": None, "hi95": None}]
    m = engines._metrics(rows)
    assert m["coverage80"] == 1.0 and m["coverage80_n"] == 1
    assert m["coverage95"] is None and m["coverage95_n"] == 0


def test_refit_keeps_the_approved_parameters() -> None:
    df = _trend_df(36)
    y = pd.Series(df["value"].to_numpy(dtype=float), index=df["period"])
    pinned = engines.GbmLags().fit(y.iloc[:24], 3, L=4)
    pinned.resid_q = {1: {80: (-5.0, 5.0), 95: None}}
    m = engines.refit("gbm_lags", y, 3, pinned)
    assert m.L == 4 and m.resid_q == pinned.resid_q and m.last == y.index.max()
    fc = m.predict(3)
    assert np.isnan(fc["lo95"].iloc[0]) and fc["hi80"].iloc[0] - fc["mean"].iloc[0] == 5.0


def test_acceptance_view_with_overrides() -> None:
    acc = {"criteria": [{"criterion": "A", "required": 1, "observed": 1, "pass": True},
                        {"criterion": "B", "required": 0.8, "observed": 0.5, "pass": False},
                        {"criterion": "C", "required": 0.05, "observed": 0.2, "pass": False}], "all_pass": False}
    rows, ok, detail = governance.acceptance_view(acc, [])
    assert not ok and detail == "2 of 3 not met" and all(r["overridden"] is None for r in rows)
    over = [{"criterion": "B", "reason": "Coverage measured on too few rows", "by_user": "admin", "at": "2026-11-08T10:00:00+00:00"}]
    rows, ok, detail = governance.acceptance_view(acc, over)
    assert not ok and detail == "1 of 3 not met"
    assert rows[1]["overridden"] == {"by": "admin", "reason": "Coverage measured on too few rows", "at": "2026-11-08T10:00:00+00:00"}
    over.append({"criterion": "C", "reason": "Bias accepted by the committee", "by_user": "admin", "at": "2026-11-08T10:01:00+00:00"})
    rows, ok, detail = governance.acceptance_view(acc, over)
    assert ok and detail == "met with 2 overrides"
    assert set(rows[0]) == {"criterion", "required", "observed", "pass", "overridden"}
    assert governance.acceptance_view({"criteria": [{"criterion": "A", "pass": True}]}, []) [1:] == (True, "met")
    assert governance.acceptance_view({"criteria": [], "all_pass": False}, [])[1] is False


def test_period_windows() -> None:
    w = dashboards.windows(date(2026, 10, 31), "quarter")
    assert (w["cur_start"], w["prev_start"], w["prev_end"]) == (date(2026, 8, 1), date(2026, 5, 1), date(2026, 7, 31))
    y = dashboards.windows(date(2026, 10, 31), "ytd")
    assert (y["cur_start"], y["prev_start"], y["prev_end"]) == (date(2026, 1, 1), date(2025, 1, 1), date(2025, 10, 31))


def test_tokens_are_quoted_literals_only() -> None:
    sql = "SELECT 1 FROM t WHERE d BETWEEN :cur_start AND :cur_end AND (:division = 'all' OR x = :division) AND y::date = z"
    out = dashboards.render(sql, {"cur_start": date(2026, 8, 1), "cur_end": date(2026, 10, 31), "division": "x' OR '1'='1"})
    assert "DATE '2026-08-01'" in out and "y::date" in out
    assert "'x'' OR ''1''=''1'" in out  # a hostile value stays one quoted literal


def test_default_criteria_allow_a_slightly_worse_holdout() -> None:
    base = {"rolling": {"wape": 0.06}, "holdout": {"wape": 0.05}}
    near = {"backtest": {"rolling": {"wape": 0.058, "coverage80": 0.88, "bias": 0.07}, "holdout": {"wape": 0.054}}}
    assert pipeline.acceptance({}, near, base)["all_pass"]  # 2% better, holdout within +10%, coverage ±10%, bias ≤ 8%
    strict = {"acceptance": {"min_improvement_vs_baseline": 0.05, "holdout_tolerance": 0.0, "max_coverage_gap": 0.15, "max_abs_bias": 0.05}}
    assert not pipeline.acceptance(strict, near, base)["all_pass"]


def test_recommendations_explain_what_the_business_can_do() -> None:
    from auto_ontology.server.predict import discovery

    cfg = {"min_history_periods": 24, "hard_min_periods": 10}
    t = {"table": "ops.x", "measure_column": "y"}
    short = discovery.recommend("insufficient", {"periods": 6, "last_period": "2026-10-01"}, t, cfg)
    assert "below the minimum of 10" in short and "Feb 2027" in short
    below = discovery.recommend("below_criteria", {"periods": 36, "pretest": {"baseline": "naive", "baseline_wape": 0.05,
                                "best": {"wape": 0.06, "failed": ["Holdout WAPE at most 10% worse than the best baseline's"]}}}, t, cfg)
    assert "last month's value" in below and "something changed" in below
    assert discovery.recommend("feasible", {"periods": 36, "missing_periods": 0}, t, cfg) is None
