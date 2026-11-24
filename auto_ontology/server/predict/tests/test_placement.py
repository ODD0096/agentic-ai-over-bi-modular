"""Placement and the publish job (placement.py): only real places, never live on a failed step, idempotent."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.predict import insights, placement

TENANT = SimpleNamespace(tenant_id="t1", catalog_database="db")
REQ = {
    "spec_id": 7,
    "kind": "line",
    "title": "Produced water outlook",
    "horizon": 3,
    "placements": ["dashboard:commercial/forecast-row"],
    "audience": "everyone",
    "reason": "Shown on the commercial row",
}


class FakeStore:
    def __init__(self, deployment: dict | None, run: dict | None) -> None:
        self.deployment, self.run = deployment, run
        self.widgets: list[dict[str, Any]] = []
        self.jobs: list[dict[str, Any]] = []
        self.audits: list[str] = []

    def q(self, sql: str, params: tuple = (), one: bool = False) -> Any:
        s = " ".join(sql.split())
        if s.startswith("CREATE"):
            return None
        if "FROM pi_deployment" in s:
            return self.deployment
        if "FROM pi_forecast_run" in s:
            return self.run
        if s.startswith("SELECT * FROM pi_widget"):
            same = [
                w
                for w in self.widgets
                if w["title"] == params[5] and w["kind"] == params[2]
            ]
            return same[-1] if same else None
        if s.startswith("INSERT INTO pi_widget"):
            w = {
                "id": 100 + len(self.widgets),
                "title": params[3],
                "kind": params[2],
                "placements": list(REQ["placements"]),
            }
            self.widgets.append(w)
            return {"id": w["id"]}
        if s.startswith("SELECT 1 FROM pi_widget"):
            return (
                {"x": 1}
                if any(
                    w["id"] == params[0] and not w.get("ended") for w in self.widgets
                )
                else None
            )
        if s.startswith("UPDATE pi_widget"):
            return None
        if "FROM pi_publish_job WHERE tenant_id=%s AND idem_key" in s:
            hit = [j for j in self.jobs if j["idem_key"] == params[1]]
            return hit[0] if hit else None
        if s.startswith("INSERT INTO pi_publish_job"):
            j = {
                "id": len(self.jobs) + 1,
                "idem_key": params[4],
                "status": params[5],
                "steps": params[6],
                "error": params[7],
                "widget_id": params[2],
                "request": REQ,
            }
            self.jobs.append(j)
            return j
        raise AssertionError(f"unexpected SQL: {s[:80]}")

    def j(self, v: Any) -> Any:
        return v

    def audit(self, *a: Any) -> None:
        self.audits.append(a[2])


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Any:
    def make(
        deployment: dict | None, run: dict | None, readback: bool = True
    ) -> FakeStore:
        fs = FakeStore(deployment, run)
        monkeypatch.setattr(placement, "store", fs)
        monkeypatch.setattr(placement, "_ready", True)
        monkeypatch.setattr(placement, "_name", lambda uid: "Hala Nasser")
        monkeypatch.setattr(insights, "_ensure", lambda: None)
        monkeypatch.setattr(
            insights,
            "widgets",
            lambda t, u, p: (
                [{"id": w["id"], "data": {"run_id": run["id"]}} for w in fs.widgets]
                if readback and run
                else []
            ),
        )
        return fs

    return make


DEP = {
    "id": 1,
    "model_version_id": 11,
    "authorized_by": "u9",
    "at": None,
    "version_label": "v1.1",
}


def _states(job: dict) -> dict[str, str]:
    return {s["step"]: s["state"] for s in job["steps"]}


def test_only_places_the_registry_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        placement,
        "registry",
        lambda t, u: [{"id": "forecasts"}, {"id": "dashboard:commercial/forecast-row"}],
    )
    assert placement.validate(TENANT, "u", ["forecasts", "forecasts"]) == ["forecasts"]
    with pytest.raises(HTTPException) as e:
        placement.validate(TENANT, "u", ["dashboard:nope/forecast-row"])
    assert e.value.status_code == 422


def test_live_only_when_every_step_is_done_and_a_repeat_does_nothing_twice(
    fake: Any,
) -> None:
    fs = fake(DEP, {"id": 25, "model_version_id": 11, "prediction_as_of": "2026-09-01"})
    job = placement.run(TENANT, "u1", dict(REQ))
    assert job["status"] == "live" and job["error"] is None
    assert _states(job) == {
        "deployment": "done",
        "official_run": "done",
        "warehouse": "not_applicable",
        "semantic": "not_applicable",
        "widget": "done",
        "placement": "done",
    }
    assert "authorised by Hala Nasser" in job["steps"][0]["detail"]
    again = placement.run(TENANT, "u1", dict(REQ))
    assert again["id"] == job["id"] and len(fs.widgets) == 1 and len(fs.jobs) == 1


def test_a_superseded_versions_run_is_never_published(fake: Any) -> None:
    fs = fake(DEP, {"id": 30, "model_version_id": 9, "prediction_as_of": "2026-08-01"})
    job = placement.run(TENANT, "u1", dict(REQ))
    assert (
        job["status"] == "needs_attention"
        and "another version than the authorised v1.1" in job["error"]
    )
    assert (
        _states(job) == {"deployment": "done", "official_run": "failed"}
        and not fs.widgets
    )


def test_no_deployment_or_no_readback_needs_attention(fake: Any) -> None:
    fake(None, None)
    job = placement.run(TENANT, "u1", dict(REQ))
    assert job["status"] == "needs_attention" and _states(job) == {
        "deployment": "failed"
    }
    fake(
        DEP,
        {"id": 25, "model_version_id": 11, "prediction_as_of": "2026-09-01"},
        readback=False,
    )
    job = placement.run(TENANT, "u1", {**REQ, "title": "Another title"})
    assert job["status"] == "needs_attention" and _states(job)["placement"] == "failed"
