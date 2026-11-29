"""TS-P1-07 (FF-FF-08): the Chief of Staff reads the three-statement plan through one typed, scoped, read-only
capability that names the version, its input hash and its status, and never shows a failed control's KPIs."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.harness.gateway import CapabilityError
from auto_ontology.harness.sidekick import capabilities as cap
from auto_ontology.server.fpa import data, model, scope as sc

CTX = SimpleNamespace(tenant_id="org", user_id="u", tenant=SimpleNamespace(has_module=lambda m: True))


@pytest.fixture
def plan(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"scope": {"all": True}, "status": "VERIFIED"}
    monkeypatch.setattr(sc, "of", lambda t, u: sc.Scope(t, u, {"fpa:read"}, set(), **w["scope"]))
    monkeypatch.setattr(data, "hierarchy", lambda t: {"entities": {"E1": {}, "E2": {}}, "bus": {}, "cost_centers": {}})
    monkeypatch.setattr(model, "plan_choice", lambda t: {"plan_id": "P1", "reason": "the released outlook"})
    res = SimpleNamespace(input_hash="a" * 64, engine_version="1", checks=[{"control_id": "bs_ties", "status": "PASS"}])
    monkeypatch.setattr(model, "run", lambda t, p: (SimpleNamespace(cutoff="2026-10", periods=["2026-11"]), res))
    monkeypatch.setattr(model, "status", lambda i, r: {"status": w["status"], "failed": [], "missing": []})
    monkeypatch.setattr(model, "kpis", lambda r, e=None: {"ebitda_fy": 10.0 if e is None else 4.0})
    return w


def test_a_group_reader_gets_the_version_hash_status_and_kpis(plan: dict[str, Any]) -> None:
    out, refs = cap.plan_read(CTX, cap.PlanIn(part="kpis"))
    assert out.plan["plan_id"] == "P1" and out.plan["status"] == "VERIFIED" and out.plan["input_hash"] == "a" * 64
    assert out.result == {"kpis": {"ebitda_fy": 10.0}} and refs[0].ref == "fpa_plan:P1@aaaaaaaaaaaa"


def test_a_failed_control_gives_no_kpi(plan: dict[str, Any]) -> None:
    plan["status"] = "FAILED_CONTROL"
    out, _ = cap.plan_read(CTX, cap.PlanIn(part="kpis"))
    assert out.result == {"kpis": None}


def test_an_entity_reader_gets_only_their_entity(plan: dict[str, Any]) -> None:
    plan["scope"] = {"entities": {"E1"}}
    with pytest.raises(CapabilityError):
        cap.plan_read(CTX, cap.PlanIn(part="kpis"))  # the group
    with pytest.raises(CapabilityError):
        cap.plan_read(CTX, cap.PlanIn(part="kpis", entity="E2"))
    out, _ = cap.plan_read(CTX, cap.PlanIn(part="kpis", entity="E1"))
    assert out.result == {"kpis": {"ebitda_fy": 4.0}}


def test_no_scope_no_read(plan: dict[str, Any]) -> None:
    plan["scope"] = {}
    with pytest.raises(CapabilityError):
        cap.plan_read(CTX, cap.PlanIn(part="resolve"))


def test_the_capability_is_read_only() -> None:
    from auto_ontology.harness.gateway import Gateway

    spec = next(s for s in cap.register(Gateway()).specs() if s.id == "fpa.plan.read")
    assert spec.authority == "read"
