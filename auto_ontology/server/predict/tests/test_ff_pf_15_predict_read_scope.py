"""FF-PF-15 (PF-P1-07): a narrower FP&A scope reads no company forecast — not through /api/predict, not in a dashboard
tile, not as a dashboard's model series."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from auto_ontology.server import tenancy
from auto_ontology.server.fpa import forecast as fpa_forecast
from auto_ontology.server.packs import custom, dashboards
from auto_ontology.server.predict import access
from auto_ontology.server.predict import router as predict_router

TENANT = SimpleNamespace(tenant_id="org", catalog_database="wh")


@pytest.fixture
def limited_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tenancy, "require", lambda _r: TENANT)
    monkeypatch.setattr(fpa_forecast, "limited", lambda _t, uid: uid == "bu-head")


def test_every_predict_route_carries_the_check() -> None:
    deps = [d.dependency for d in predict_router.router.dependencies]
    assert access.forecast_reader in deps


def test_a_narrower_scope_gets_403_on_predict(limited_user: None) -> None:
    app = FastAPI()
    app.include_router(predict_router.router, prefix="/api")
    app.dependency_overrides = {}
    client = TestClient(app)
    r = client.get("/api/predict/forecasts", headers={tenancy.USER_HEADER: "bu-head"})
    assert r.status_code == 403 and fpa_forecast.OUTSIDE_SCOPE in r.text


def test_tile_preview_and_adding_refuse_a_narrower_scope(limited_user: None) -> None:
    with pytest.raises(HTTPException) as e:
        custom._forecasts_in_scope(TENANT, "bu-head")
    assert e.value.status_code == 403
    custom._forecasts_in_scope(TENANT, "cfo")  # a whole-organisation reader passes


def test_model_series_are_hidden_without_forecast_access(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(dashboards, "approved_predictions", lambda _t: {"Group EBITDA"})
    monkeypatch.setattr(dashboards, "_governed_points", lambda _t, ok, _s: seen.append(set(ok)) or {})
    monkeypatch.setattr(dashboards, "_governed_candidates", lambda _t, ok: {})
    dashboards._approved_only(TENANT, [], {"Group EBITDA"}, forecasts=False)
    dashboards._approved_only(TENANT, [], {"Group EBITDA"})
    assert seen == [set(), {"Group EBITDA"}]
