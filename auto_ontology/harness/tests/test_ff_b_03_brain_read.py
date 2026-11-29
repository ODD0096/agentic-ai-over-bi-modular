"""M7 B-03: the Chief of Staff reads certified Company Brain facts through one read capability that keeps the Brain's
own access rules — a fact the person may not read is not found, by id or by kind."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.harness.sidekick import capabilities as cap
from auto_ontology.server.brain import facts as brain


def _fact(bid: str, entity: str, metric: str, period: str, value: float) -> brain.Fact:
    return brain.Fact(business_object_id=bid, kind="released_outlook", metric_id=metric, entity_id=entity,
                      period=period, unit="USD", certified_value=value, source_version="h", as_of=None,
                      certification="CERTIFIED", evidence_refs=["fpa_plan_snapshot:P"], owner_module="budgeting_fpa",
                      data_scope={}, content={})


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    rows = [_fact("outlook:P:group:revenue:2026-11", "group", "pl:revenue", "2026-11", 10.0),
            _fact("outlook:P:up:revenue:2026-11", "up", "pl:revenue", "2026-11", 6.0),
            _fact("outlook:P:group:ebitda:2026-11", "group", "pl:ebitda", "2026-11", 4.0)]
    w: dict[str, Any] = {"allowed": True}
    monkeypatch.setattr(brain, "outlook_facts", lambda t, u, p=None: rows if w["allowed"] else [])

    def fact(t: str, u: str, bid: str) -> brain.Fact:
        hit = next((f for f in rows if f.business_object_id == bid), None) if w["allowed"] else None
        if hit is None:
            raise brain.HTTPException(404, "No such fact.")
        return hit

    monkeypatch.setattr(brain, "fact", fact)
    return w


CTX = SimpleNamespace(tenant_id="org", user_id="u")


def test_filters_by_entity_and_metric_with_references(world: dict[str, Any]) -> None:
    out, refs = cap.brain_read(CTX, cap.BrainIn(kind="released_outlook", entity="group", metric="revenue"))
    assert [f["business_object_id"] for f in out.facts] == ["outlook:P:group:revenue:2026-11"]
    assert refs[0].ref == "brain:outlook:P:group:revenue:2026-11" and out.total == 1


def test_one_fact_by_id(world: dict[str, Any]) -> None:
    out, _ = cap.brain_read(CTX, cap.BrainIn(business_object_id="outlook:P:up:revenue:2026-11"))
    assert out.facts[0]["certified_value"] == 6.0


def test_without_access_nothing_is_found_not_even_by_id(world: dict[str, Any]) -> None:
    world["allowed"] = False
    for inp in (cap.BrainIn(kind="released_outlook"), cap.BrainIn(business_object_id="outlook:P:up:revenue:2026-11")):
        out, refs = cap.brain_read(CTX, inp)
        assert out.facts == [] and out.total == 0 and refs == [] and "No certified fact" in out.note


def test_read_only() -> None:
    from auto_ontology.harness.gateway import Gateway

    spec = next(s for s in cap.register(Gateway()).specs() if s.id == "brain.read")
    assert spec.authority == "read"
