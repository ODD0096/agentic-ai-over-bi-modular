"""The model facts the dashboards read come from the governed engine (owner, 26 Nov 2026: "Yes, fix it"): per
prediction the model deployed for its latest published run, the candidates of that model's experiment with their rolling
back-test, and no driver sensitivity or price case for a model on its own history. No database: the engine's records
are stubbed."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.predict import warehouse_models as W


def _bt(actuals: list[float], forecasts: list[float], origin: str) -> list[dict[str, Any]]:
    return [{"origin": origin, "actual": a, "forecast": f} for a, f in zip(actuals, forecasts)]


VERSIONS = {
    # experiment 7: the deployed auto_arima and two other candidates (one engine twice, an older run)
    101: {"id": 101, "experiment_id": 7, "engine": "auto_arima", "version_label": "v2.1", "is_baseline": False,
          "metrics": {"rolling": {"wape": 0.003}},
          "evidence": {"backtest_rows": _bt([100, 100], [101, 99], "2025-01-01") + _bt([200], [190], "2025-02-01")}},
    102: {"id": 102, "experiment_id": 7, "engine": "gbm_drivers", "version_label": "v2.1", "is_baseline": False,
          "metrics": {"rolling": {"wape": 0.04}}, "evidence": {"backtest_rows": _bt([100], [96], "2025-01-01")}},
    103: {"id": 103, "experiment_id": 7, "engine": "auto_arima", "version_label": "v2.0", "is_baseline": False,
          "metrics": {"rolling": {"wape": 0.01}}, "evidence": {"backtest_rows": []}},
}
RUNS = {35: {"model_version_id": 101, "published_at": "2026-11-25", "created_at": "2026-11-25"},
        12: {"model_version_id": 103, "published_at": "2026-11-18", "created_at": "2026-11-18"}}


@pytest.fixture(autouse=True)
def engine(monkeypatch: pytest.MonkeyPatch) -> None:
    # two specs of one prediction: the dashboards show the highest run (35), so its model is the deployed one
    monkeypatch.setattr(W.approved, "latest", lambda t: [{"prediction": "Group EBITDA", "forecast_run_id": 12},
                                                        {"prediction": "Group EBITDA", "forecast_run_id": 35}])

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "FROM pi_forecast_run" in sql:
            return RUNS.get(args[0])
        if "FROM pi_model_version WHERE id=" in sql:
            return VERSIONS.get(args[0])
        if "experiment_id=%s" in sql:
            return [v for v in VERSIONS.values() if v["experiment_id"] == args[1]]
        raise AssertionError(sql)

    monkeypatch.setattr(W.store, "q", q)


def test_the_deployed_model_of_the_latest_run_is_promoted_with_its_candidates() -> None:
    f = W.model_facts("t")
    rows = {(r[1], r[2]): r for r in f["model_candidate"]}
    assert set(rows) == {("auto_arima", "v2.1"), ("gbm_drivers", "v2.1")}  # one row per engine; v2.0 lost to v2.1
    dep = rows[("auto_arima", "v2.1")]
    assert dep[3] is True and dep[4] == pytest.approx(99.7) and dep[6] == pytest.approx(0.3) and dep[7] == 2
    assert rows[("gbm_drivers", "v2.1")][3] is False


def test_back_test_by_origin_and_no_sensitivity_for_a_model_on_its_own_history() -> None:
    f = W.model_facts("t")
    per = {(r[1], str(r[3])): r[4] for r in f["backtest_origin"]}
    assert per[("auto_arima", "2025-01-01")] == pytest.approx(1.0)  # (1 + 1) / 200
    assert per[("auto_arima", "2025-02-01")] == pytest.approx(5.0)
    assert f["driver_sensitivity"] == [] and f["price_case"] == []


def test_rmse_share() -> None:
    assert W._rmse_pct(_bt([100, 100], [110, 90], "x")) == pytest.approx(10.0)  # noqa: SLF001
    assert W._rmse_pct([]) is None  # noqa: SLF001
