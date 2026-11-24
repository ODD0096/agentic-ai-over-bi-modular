"""Runs the real AutoGluon fit (inside the worker's own environment or image)."""

import math

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def _series(n: int = 48) -> dict:
    ds = pd.date_range("2022-01-01", periods=n, freq="MS")
    v = 100 + np.arange(n) * 1.5 + 10 * np.sin(np.arange(n) * 2 * math.pi / 12)
    return {"dates": [d.date().isoformat() for d in ds], "values": v.round(3).tolist()}


def test_fit_predict_returns_ordered_quantiles_and_a_form() -> None:
    r = client.post("/fit_predict", json={**_series(), "h": 6})
    assert r.status_code == 200, r.text
    out = r.json()
    assert len(out["mean"]) == 6 and out["dates"][0] == "2026-01-01"
    for k in range(6):
        assert out["lo95"][k] <= out["lo80"][k] <= out["hi80"][k] <= out["hi95"][k]
    assert out["form"]["engine"] == "autogluon" and out["form"]["models"]


def test_refit_trains_only_the_pinned_models_and_refuses_others() -> None:
    r = client.post("/fit_predict", json={**_series(), "h": 3, "models": ["ETS"]})
    assert r.status_code == 200 and r.json()["form"]["models"] == ["ETS"]
    bad = client.post("/fit_predict", json={**_series(), "h": 3, "models": ["Chronos"]})
    assert bad.status_code == 422
