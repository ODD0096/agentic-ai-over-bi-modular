"""The AutoGluon engine's client side (ADR-0002): availability, what it sends the AutoML worker, the forecast it reads
back and the pinned refit. The worker itself (real AutoGluon) is tested in workers/automl/tests."""

from typing import Any

import httpx
import numpy as np
import pandas as pd
import pytest

from auto_ontology.server.predict import engines


def _y(n: int = 36) -> pd.Series:
    return pd.Series(
        100 + np.arange(n, dtype=float),
        index=pd.date_range("2023-01-01", periods=n, freq="MS"),
    )


class _Worker:
    """A stand-in for the worker: records the bodies it receives and answers with a fixed form."""

    def __init__(self, best: str = "ETS") -> None:
        self.bodies: list[dict[str, Any]] = []
        self.best = best

    def post(self, url: str, json: dict[str, Any], timeout: float) -> httpx.Response:
        self.bodies.append(json)
        h = json["h"]
        ds = pd.date_range(
            pd.Timestamp(json["dates"][-1]) + pd.offsets.MonthBegin(1),
            periods=h,
            freq="MS",
        )
        m = [200.0] * h
        models = json.get("models") or ["ETS", "Theta"]
        return httpx.Response(
            200,
            json={
                "dates": [d.date().isoformat() for d in ds],
                "mean": m,
                "lo80": [190.0] * h,
                "hi80": [210.0] * h,
                "lo95": [180.0] * h,
                "hi95": [220.0] * h,
                "form": {
                    "engine": "autogluon",
                    "best_model": self.best,
                    "models": sorted(models),
                },
                "leaderboard": [{"model": "ETS", "score_val": -0.1}],
            },
        )


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> _Worker:
    w = _Worker()
    monkeypatch.setenv("AUTOML_URL", "http://automl:8080")
    monkeypatch.setattr(httpx, "post", w.post)
    monkeypatch.setattr(
        httpx, "get", lambda url, timeout: httpx.Response(200, json={"ok": True})
    )
    engines._automl_health.clear()
    return w


def test_unavailable_without_a_configured_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUTOML_URL", raising=False)
    engines._automl_health.clear()
    info = {e.id: e for e in engines.engine_catalog(48)}["autogluon"]
    assert not info.available and "not configured" in info.note


def test_available_with_a_worker_and_enough_history(worker: _Worker) -> None:
    cat = {e.id: e for e in engines.engine_catalog(48)}
    assert cat["autogluon"].available and cat["autogluon"].family == "AutoML"
    assert not {e.id: e for e in engines.engine_catalog(20)}["autogluon"].available


def test_fit_sends_only_dates_and_values_and_reads_intervals(worker: _Worker) -> None:
    m, fc = engines.fit_predict("autogluon", _y(), 3)
    assert set(worker.bodies[0]) == {"dates", "values", "h"}
    assert list(fc.columns) == ["mean", "lo80", "hi80", "lo95", "hi95"] and len(fc) == 3
    assert engines.model_form("autogluon", m) == {
        "engine": "autogluon",
        "best_model": "ETS",
        "models": ["ETS", "Theta"],
    }
    with pytest.raises(ValueError, match="fitted for 3"):
        m.predict(6)


def test_official_refit_pins_the_models_and_refuses_a_changed_form(
    worker: _Worker,
) -> None:
    pinned, _ = engines.fit_predict("autogluon", _y(), 3)
    m, fc, rec = engines.refit_checked("autogluon", _y(37), 3, pinned)
    assert worker.bodies[-1]["models"] == ["ETS", "Theta"] and not rec["form_changes"]
    worker.best = "Theta"
    with pytest.raises(engines.RefitRefused, match="best_model"):
        engines.refit_checked("autogluon", _y(38), 3, pinned)
