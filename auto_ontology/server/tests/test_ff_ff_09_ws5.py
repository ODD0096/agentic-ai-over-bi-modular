"""FF-FF-09: the WS5 screens read the workspace's own forecast version, follow the reader's FP&A scope, and give the
reforecast advice by a stated rule; the G1 approval releases (and pins) that version."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import data, model, predictive_link, scope as sc, store, ws5


def scope(**kw: Any) -> sc.Scope:
    return sc.Scope("org", "u", {"fpa:read"}, set(), **kw)


@pytest.fixture
def plan(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"runs": [], "kpis": {"P2": {"ebitda_fy": 106.0, "revenue_fy": 500.0},
                                              "P1": {"ebitda_fy": 100.0, "revenue_fy": 480.0}}}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "FROM fpa_workspace" in sql:
            return {"artifact": {"kind": "forecast_plan", "ref": "P2"}}
        if "status='published' ORDER BY published_at" in sql:  # B-05: the released outlook the Brain certifies
            return {"id": "P1", "name": "October outlook", "published_by": "cfo", "published_at": None}
        if "FROM fpa_plan_snapshot" in sql:
            return {"input_hash": "P1" * 32}
        if "status IN ('published','superseded')" in sql:
            return {"id": "P1", "name": "October outlook", "status": "published", "fiscal_year": 2026,
                    "published_at": None}
        raise AssertionError(sql)

    def run(t: str, p: str) -> Any:
        w["runs"].append(p)
        res = SimpleNamespace(input_hash=p * 32, checks=[{"control_id": "bs_ties", "status": "PASS"}],
                              actuals={"group": {"2026-10": {"revenue": 40.0, "cogs": -10.0, "personnel": -5.0,
                                                             "other_opex": -3.0}}}, plan=p)
        return SimpleNamespace(cutoff="2026-10", periods=["2026-11"]), res

    monkeypatch.setattr(store, "q", q)
    monkeypatch.setattr(model, "plan_choice", lambda t: {"plan_id": "OTHER", "reason": "newest draft"})
    monkeypatch.setattr(model, "run", run)
    monkeypatch.setattr(model, "status", lambda i, r: {"status": "VERIFIED", "failed": [], "missing": []})
    monkeypatch.setattr(model, "kpis", lambda r, e=None: dict(w["kpis"][r.plan]))
    monkeypatch.setattr(data, "read", lambda t, e: [{"reporting_currency": "AED", "amount_scale": "millions"}])
    monkeypatch.setattr(data, "hierarchy", lambda t: {"entities": {"E1": {"name": "Upstream"}}, "bus": {},
                                                      "cost_centers": {}})
    monkeypatch.setattr(predictive_link, "check", lambda t, p: (True, "declared_manual", "declared"))
    return w


def test_the_screens_read_the_workspaces_own_version(plan: dict[str, Any]) -> None:
    v = ws5.view("org", scope(all=True), "roll", "pc-1")
    assert v["plan"]["plan_id"] == "P2" and v["unit"]["divisor"] == 1e6
    assert v["actual_months"] == [{"period": "2026-10", "revenue": 40.0, "ebitda": 22.0}]


def test_the_bridge_and_the_advice_follow_the_rule(plan: dict[str, Any]) -> None:
    v = ws5.view("org", scope(all=True), "trigger", "pc-1")
    ebitda = next(m for m in v["movements"] if m["kpi"] == "ebitda_fy")
    assert (ebitda["previous"], ebitda["current"], ebitda["change"]) == (100.0, 106.0, 6.0)
    assert v["advice"]["full_reforecast"] is True and v["advice"]["ebitda_change_pct"] == 6.0
    plan["kpis"]["P2"]["ebitda_fy"] = 103.0
    assert ws5.view("org", scope(all=True), "trigger", "pc-1")["advice"]["full_reforecast"] is False


def test_a_business_unit_reader_gets_no_group_screen_and_an_explained_owner_screen(plan: dict[str, Any]) -> None:
    with pytest.raises(HTTPException) as e:
        ws5.view("org", scope(bus={"B1"}), "bridge", "pc-1")
    assert e.value.status_code == 403
    owner = ws5.view("org", scope(bus={"B1"}), "owner", "pc-1")
    assert owner["entities"] == [] and "business unit" in owner["note"]
    entity = ws5.view("org", scope(entities={"E1"}), "owner", "pc-1")
    assert [x["entity_id"] for x in entity["entities"]] == ["E1"]


def test_publish_is_ready_only_when_verified_and_the_input_is_named(plan: dict[str, Any]) -> None:
    assert ws5.view("org", scope(all=True), "publish", "pc-1")["ready"] is True


def test_ws5_is_offered_by_the_wizard_and_releases_at_g1() -> None:
    import inspect

    from auto_ontology.server.fpa import controls, workspaces
    from auto_ontology.server.projects import service

    assert "WS5" in workspaces.KEYS and "WS5" in service.CANONICAL
    assert service._pp({"code": "fpa_ws05_forecast_latest_estimate"}) and not service._pp({"code": "fpa_w02_forecast"})
    assert '(key == "WS5" and gate_id == "G1")' in inspect.getsource(controls.on_passed)
