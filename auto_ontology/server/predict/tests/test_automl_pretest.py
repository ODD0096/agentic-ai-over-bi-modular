"""AutoGluon in the pre-test (slice 7): honest states, bounded origins, the same point-in-time gate and criteria."""

from __future__ import annotations

from typing import Any

import httpx
import numpy as np
import pandas as pd
import pytest

from auto_ontology.server.predict import discovery, engines


def _frame(n: int = 36) -> pd.DataFrame:
    idx = pd.date_range("2023-01-01", periods=n, freq="MS")
    v = 100 + np.arange(n) + 6 * np.sin(np.arange(n) / 12 * 2 * np.pi)
    return pd.DataFrame(
        {"period": idx, "value": v, "available_at": idx + pd.offsets.MonthEnd(1)}
    )


class Worker:
    """Answers like the AutoML worker: a flat forecast at a chosen level, with 80% and 95% bounds."""

    def __init__(self, level: float = 500.0, fail: Exception | None = None) -> None:
        self.level, self.fail, self.bodies = level, fail, []

    def post(self, url: str, json: dict[str, Any], timeout: float) -> httpx.Response:
        self.bodies.append(json)
        if self.fail:
            raise self.fail
        h = json["h"]
        ds = pd.date_range(
            pd.Timestamp(json["dates"][-1]) + pd.offsets.MonthBegin(1),
            periods=h,
            freq="MS",
        )
        m = [self.level] * h
        return httpx.Response(
            200,
            json={
                "dates": [d.date().isoformat() for d in ds],
                "mean": m,
                "lo80": [x - 5 for x in m],
                "hi80": [x + 5 for x in m],
                "lo95": [x - 9 for x in m],
                "hi95": [x + 9 for x in m],
                "form": {"engine": "autogluon", "best_model": "ETS", "models": ["ETS"]},
                "leaderboard": [],
            },
        )


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> Any:
    def make(**kw: Any) -> Worker:
        w = Worker(**kw)
        monkeypatch.setenv("AUTOML_URL", "http://automl:8080")
        monkeypatch.setattr(httpx, "post", w.post)
        monkeypatch.setattr(
            httpx,
            "get",
            lambda url, timeout: httpx.Response(
                200,
                json={
                    "ok": True,
                    "autogluon": "1.6.3",
                    "models": ["ETS"],
                    "time_limit_s": 60,
                },
            ),
        )
        engines._automl_health.clear()
        return w

    return make


def test_states_in_order_of_what_stops_it(
    monkeypatch: pytest.MonkeyPatch, worker: Any
) -> None:
    monkeypatch.delenv("AUTOML_URL", raising=False)
    engines._automl_health.clear()
    assert engines.automl_state(36, True)["state"] == "not_configured"
    worker()
    assert engines.automl_state(36, False)["state"] == "off"
    short = engines.automl_state(20, True)
    assert short["state"] == "too_short" and "at least 24" in short["detail"]
    ready = engines.automl_state(36, True)
    assert (
        ready["state"] == "ready"
        and ready["version"] == "1.6.3"
        and ready["time_limit_s"] == 60
    )
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, timeout: (_ for _ in ()).throw(httpx.ConnectError("down")),
    )
    engines._automl_health.clear()
    assert engines.automl_state(36, True)["state"] == "unreachable"


def test_switched_off_the_pretest_never_calls_the_worker(worker: Any) -> None:
    w = worker()
    res = discovery.pretest(_frame(), 3, {}, automl=engines.automl_state(36, False))
    assert res["automl"]["state"] == "off" and not w.bodies
    assert "autogluon" not in {m["engine"] for m in res["models"]}


def test_bounded_origins_point_in_time_and_failed_acceptance(worker: Any) -> None:
    w = worker(level=500.0)  # far from the actuals: it must fail against the baseline
    df = _frame()
    res = discovery.pretest(df, 3, {}, automl=engines.automl_state(36, True))
    ag = next(m for m in res["models"] if m["engine"] == "autogluon")
    assert (
        res["automl"]["state"] == "tested"
        and res["automl"]["origins"] == engines.AUTOML_PRETEST_ORIGINS
    )
    # the rolling origins and the holdout: one fit each, never more
    assert len(w.bodies) == engines.AUTOML_PRETEST_ORIGINS + 1
    # point in time: each fit ends exactly at its own origin, never in the months it is scored on
    orig, hold = engines.origins(len(df), 3, engines.AUTOML_PRETEST_ORIGINS)
    expected = [df["period"].iloc[o].date().isoformat() for o in [*orig, hold]]
    assert [b["dates"][-1] for b in w.bodies] == expected
    assert ag["passes"] is False and any("baseline" in f for f in ag["failed"])


def test_interval_schema_comes_back_for_every_level(worker: Any) -> None:
    worker(level=120.0)
    bt = engines.backtest("autogluon", _frame(), 3, max_origins=1)
    row = bt["holdout"]["rows"][0]
    for lv in engines.LEVELS:
        assert row[f"lo{lv}"] < row["forecast"] < row[f"hi{lv}"]


def test_a_fit_past_the_time_budget_is_reported_not_hidden(worker: Any) -> None:
    worker(fail=httpx.ReadTimeout("worker took too long"))
    res = discovery.pretest(_frame(), 3, {}, automl=engines.automl_state(36, True))
    assert (
        res["automl"]["state"] == "timeout" and "time budget" in res["automl"]["detail"]
    )
    assert "autogluon" not in {m["engine"] for m in res["models"]}
