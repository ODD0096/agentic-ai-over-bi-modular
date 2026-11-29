"""TS-P0-01 (FF-FF-01): group figures — the planning KPIs, scenarios, the what-if — need a group-wide FP&A scope."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import overview, plans, scenarios, scope as sc, store


def scope(**kw: Any) -> sc.Scope:
    return sc.Scope("org", "u", {"fpa:read", "fpa:scenario:preview", "fpa:scenario:save"}, {"budget_owner"}, **kw)


@pytest.mark.parametrize("fn", ["scenarios_view", "preview", "save", "sensitivity", "two_way", "monte_carlo", "compare"])
def test_scenarios_refuse_a_business_unit_scope(fn: str) -> None:
    args = {"scenarios_view": (), "preview": ([],), "save": ("n", "what_if", []), "sensitivity": ([],),
            "two_way": ("a", "b", [], [], "ebitda"), "monte_carlo": ({}, None, 10, 1), "compare": ([],)}[fn]
    with pytest.raises(HTTPException) as e:
        getattr(scenarios, fn)("org", scope(bus={"B1"}), *args)
    assert e.value.status_code == 403 and e.value.detail["code"] == "GROUP_SCOPE_REQUIRED"


def test_the_overview_shows_no_group_kpi_to_a_business_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(overview.model, "working_plan_id", lambda t: "p1")
    monkeypatch.setattr(store, "q", lambda *a, **k: {"name": "FY27 forecast", "status": "draft"})
    monkeypatch.setattr(overview.data, "cutoff", lambda t: "2026-10")
    monkeypatch.setattr(plans, "budget_view", lambda t, s: {"fiscal_year": 2027, "tiles": [
        {"id": "open_submissions", "value": 2}]})
    monkeypatch.setattr(overview.model, "run", lambda *a: pytest.fail("the group result was computed"))
    out = overview._planning("org", scope(bus={"B1"}))
    assert [m["value"] for m in out["metrics"]] == [None, None, 2] and out["spark"] == []


def test_the_what_if_tool_refuses_a_narrower_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.harness.sidekick import capabilities as cap
    from auto_ontology.server.fpa import forecast as fpa_forecast

    monkeypatch.setattr(fpa_forecast, "limited", lambda t, u: True)
    ctx = SimpleNamespace(tenant_id="org", user_id="u")
    with pytest.raises(cap.CapabilityError):
        cap.scenario_preview(ctx, cap.ScenarioIn(drivers={}))
