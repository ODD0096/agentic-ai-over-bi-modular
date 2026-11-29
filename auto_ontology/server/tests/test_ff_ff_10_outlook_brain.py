"""FF-FF-10: the released outlook's statements are Company Brain facts, certified only from the pinned input, and read
within the person's FP&A scope."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.brain import facts
from auto_ontology.server.fpa import data, model, scope as sc

PIN = "1f" * 32  # a pinned input hash (sha-256), as FF-FF-04 stores it
PLAN = {"id": "P7", "name": "Latest Estimate", "published_by": "cfo", "published_at": "2026-11-25"}


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"rows": [], "hash": PIN, "scope": {"all": True}}

    lines = {None: {"revenue": {"2026-11": 10.0}}, "E1": {"revenue": {"2026-11": 6.0}}, "E2": {"revenue": {"2026-11": 4.0}}}
    res = SimpleNamespace(input_hash=PIN, lines=lambda e=None: lines[e])
    monkeypatch.setattr(model, "run", lambda t, p: (SimpleNamespace(entities=[SimpleNamespace(entity_id="E1"),
                                                                               SimpleNamespace(entity_id="E2")]), res))
    monkeypatch.setattr(data, "read", lambda t, e: [{"reporting_currency": "AED"}])
    monkeypatch.setattr(data, "hierarchy", lambda t: {"entities": {"E1": {}, "E2": {}}, "bus": {}, "cost_centers": {}})
    monkeypatch.setattr(sc, "of", lambda t, u: sc.Scope(t, u, {"fpa:read"}, set(), **w["scope"]))
    monkeypatch.setattr(facts, "_may_read", lambda t, u: True)
    monkeypatch.setattr(facts, "_ensure", lambda: None)
    monkeypatch.setattr(facts, "_outlook_lines", lambda: {"pl": ("revenue",)})

    class Cur:
        rowcount = 0

        def execute(self, sql: str, a: Any) -> "Cur":
            new = not any(r["business_object_id"] == a[1] and r["source_version"] == a[8] for r in w["rows"])
            if new:
                w["rows"].append({"business_object_id": a[1], "metric_id": a[3], "entity_id": a[4], "period": a[5],
                                  "unit": a[6], "certified_value": a[7], "source_version": a[8], "source_ref": a[9],
                                  "approved_by": a[10], "owner_module": "budgeting_fpa", "content": a[11], "projected_at": "now"})
            self.rowcount = int(new)
            return self

    class Tx:
        def __enter__(self) -> Cur:
            return Cur()

        def __exit__(self, *_a: Any) -> None:
            return None

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "FROM fpa_plan_snapshot" in sql:
            return {"input_hash": w["hash"], "cutoff": "2026-10", "pinned_by": "cfo", "how": "released at WS5 G1"}
        if "FROM fpa_plan WHERE" in sql:
            return PLAN
        if "FROM brain_fact" in sql:
            return [r for r in w["rows"] if r["source_ref"] == args[1]]
        raise AssertionError(sql)

    monkeypatch.setattr(facts.store, "q", q)
    monkeypatch.setattr(facts.store, "tx", Tx)
    monkeypatch.setattr(facts.store, "j", lambda x: x)
    monkeypatch.setattr(facts.store, "event", lambda *a, **k: None)
    # the outbox (B-02, tested on its own) projects the released plan; here it projects directly into the fake store
    monkeypatch.setattr(facts.outbox, "catch_up", lambda t: facts.project_outlook(t, PLAN))
    return w


def test_a_released_outlook_is_certified_once_per_entity_and_group(world: dict[str, Any]) -> None:
    got = {f.entity_id: f.certified_value for f in facts.outlook_facts("org", "u")}
    assert got == {"group": 10.0, "E1": 6.0, "E2": 4.0} and len(world["rows"]) == 3
    facts.outlook_facts("org", "u")
    assert len(world["rows"]) == 3


def test_figures_that_are_not_the_pinned_ones_are_never_certified(world: dict[str, Any]) -> None:
    world["hash"] = "other"
    got = facts.outlook_facts("org", "u")  # B-05: released but not certifiable — said so, with no value
    assert [(f.certification, f.certified_value) for f in got] == [("PROJECTION_PENDING", None)] and world["rows"] == []


def test_scope(world: dict[str, Any]) -> None:
    world["scope"] = {"entities": {"E1"}}
    assert {f.entity_id for f in facts.outlook_facts("org", "u")} == {"E1"}
    world["scope"] = {"bus": {"B1"}}
    assert facts.outlook_facts("org", "u") == []
