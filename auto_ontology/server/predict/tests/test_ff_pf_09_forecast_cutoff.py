"""FF-PF-09 (PF-P1-05): every backtest origin is decided on one business clock, with nothing published after it."""

from __future__ import annotations

import numpy as np
import pandas as pd

from auto_ontology.server.predict import engines


def _frame(delays: list[int] | int, n: int = 40) -> pd.DataFrame:
    idx = pd.date_range("2022-01-01", periods=n, freq="MS")
    d = delays if isinstance(delays, list) else [delays] * n
    ends = idx + pd.offsets.MonthEnd(0)
    return pd.DataFrame({"period": idx, "value": 100 + np.arange(n) + 4 * np.sin(np.arange(n) / 2),
                         "available_at": [e + pd.Timedelta(days=x) for e, x in zip(ends, d)]})


def test_the_clock_is_the_typical_publication_delay_so_a_late_month_stays_unknown() -> None:
    assert engines.forecast_cutoff(_frame([5, 45] + [10] * 38)) == {"days": 10, "basis": "measured publication delay"}


def test_month_end_without_a_delay_is_called_an_assumption() -> None:
    assert engines.forecast_cutoff(_frame(0)) == {"days": 0, "basis": "assumed month end"}


def test_a_configured_clock_wins() -> None:
    assert engines.forecast_cutoff(_frame(30), 10) == {"days": 10, "basis": "configured"}


def test_every_origin_uses_the_same_days_after_month_end() -> None:
    bt = engines.backtest("auto_theta", _frame([3 + i % 7 for i in range(40)]), 3)
    for g in bt["gate"]:
        end = pd.Timestamp(g["origin"]) + pd.offsets.MonthEnd(0)
        assert pd.Timestamp(g["known_at"]) == end + pd.Timedelta(days=bt["cutoff"]["days"])
    assert bt["cutoff"]["days"] == 6


def test_a_month_published_after_the_cutoff_is_not_trained_on() -> None:
    bt = engines.backtest("auto_theta", _frame(45), 3, clock={"days": 10, "basis": "configured"})
    assert all(g["origin"] in g["excluded_late_periods"] for g in bt["gate"])
    assert all(g["last_training_period"] < g["origin"] for g in bt["gate"])
    assert bt["rows"]  # the origin still forecasts its target months, from the last month it knew


def test_a_driver_published_after_the_cutoff_is_not_known_at_the_origin() -> None:
    f = _frame(5)
    f["drv:p"] = np.arange(40.0)
    f["drv_at:p"] = pd.to_datetime(f["available_at"]) + pd.Timedelta(days=40)
    origin = f["period"].iloc[30] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=5)
    _, drv, note = engines.pit_frame(f.iloc[:31], origin, 5)
    assert drv["drv:p"].iloc[-1] < 30 and note["driver_values_not_yet_known"] >= 1


def test_later_publication_delays_never_move_the_clock() -> None:
    calm, later = _frame(5), _frame([5] * 30 + [60] * 10)
    assert engines.backtest_clock(calm, 3)["days"] == engines.backtest_clock(later, 3)["days"] == 5


def test_a_configured_lag_is_not_called_measured() -> None:
    assert engines.forecast_cutoff(_frame(10), measured=False)["basis"] == "configured lag"


def test_a_version_without_a_clock_keeps_each_month_s_own_availability() -> None:
    f = _frame(5)
    f["drv:p"] = np.arange(40.0)
    _, drv, _ = engines.pit_frame(f, f["available_at"].iloc[-1])
    assert drv.attrs["availability"]["origin"] == pd.to_datetime(f["available_at"]).to_numpy("datetime64[ns]").astype("int64").tolist()


def test_the_live_forecast_runs_on_the_tested_clock() -> None:
    f = _frame([5] * 39 + [30])
    now = f["period"].iloc[39] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=12)
    out, rec, known = engines.decided_frame(f, {"days": 10, "basis": "configured"}, now)
    assert len(out) == 39 and rec["lead_months"] == 1  # the last month came out after its decision date
    assert known == f["period"].iloc[39] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=10)
    early, _, _ = engines.decided_frame(f, {"days": 10, "basis": "configured"}, f["period"].iloc[39] + pd.offsets.MonthEnd(0))
    assert len(early) == 39 and pd.Timestamp(early["period"].iloc[-1]) == f["period"].iloc[38]


def test_a_refit_keeps_the_approved_clock() -> None:
    f = _frame(5)
    y = pd.Series(f["value"].to_numpy(), index=f["period"])
    pinned, _ = engines.fit_predict("gbm_lags", y.iloc[:-1], 3)
    pinned.forecast_clock = {"days": 7, "basis": "configured"}
    assert engines.refit("gbm_lags", y, 3, pinned).forecast_clock == pinned.forecast_clock
