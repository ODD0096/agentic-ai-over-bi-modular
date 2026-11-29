"""TS-P1-06/08 (FF-FF-07): the W02 model-policy control passes on the run THIS forecast names (or a named declaration
that it uses none); the dashboards never show an older year's released outlook as the current forecast."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.fpa import data, model, predictive_link as pl


@pytest.fixture
def links(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"link": None, "run": {"id": 26, "spec_id": 91, "model_version_id": 5, "official": True,
                                                "prediction_as_of": "2026-10-01", "spec_name": "Upstream production",
                                                "version_label": "v1.1"}}
    monkeypatch.setattr(pl, "link_of", lambda t, p: w["link"])
    monkeypatch.setattr(pl, "_run", lambda t, r: w["run"] if r == 26 else None)
    return w


def test_no_link_fails_even_when_official_runs_exist(links: dict[str, Any]) -> None:
    ok, code, _ = pl.check("t", "PLAN-1")
    assert (ok, code) == (False, "no_predictive_link")


def test_the_linked_official_run_passes_and_is_named(links: dict[str, Any]) -> None:
    links["link"] = {"kind": "run", "forecast_run_id": 26, "model_version_id": 5, "driver_id": "volume"}
    ok, code, detail = pl.check("t", "PLAN-1")
    assert ok and code == "official_run_linked" and "run 26" in detail and "volume" in detail


def test_a_linked_run_that_lost_its_status_fails(links: dict[str, Any]) -> None:
    links["link"] = {"kind": "run", "forecast_run_id": 26, "model_version_id": 5, "driver_id": "volume"}
    links["run"]["official"] = False
    assert pl.check("t", "PLAN-1")[:2] == (False, "linked_run_not_official")


def test_a_declared_manual_forecast_passes_with_who_and_why(links: dict[str, Any]) -> None:
    links["link"] = {"kind": "manual", "actor_name": "Noor Haldane", "reason": "Volumes from the operations plan"}
    ok, code, detail = pl.check("t", "PLAN-1")
    assert ok and code == "declared_manual" and "Noor Haldane" in detail


def test_an_old_years_released_outlook_is_not_the_current_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    plans = [{"id": "OLD", "status": "published", "fiscal_year": 2025}, {"id": "NEW", "status": "draft", "fiscal_year": 2026}]

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        status = "draft" if "status='draft'" in sql else args[1]
        fy = args[2] if "fiscal_year >=" in sql else None
        hit = [p for p in plans if p["status"] == status and (fy is None or p["fiscal_year"] >= fy)]
        return hit[0] if hit else None

    monkeypatch.setattr(model.store, "q", q)
    monkeypatch.setattr(data, "cutoff", lambda t: "2026-10")
    assert model.plan_choice("t") == {"plan_id": "NEW",
                                      "reason": "the newest draft (no outlook released for the current year)"}
    plans.append({"id": "REL", "status": "published", "fiscal_year": 2026})
    assert model.plan_choice("t")["plan_id"] == "REL"
