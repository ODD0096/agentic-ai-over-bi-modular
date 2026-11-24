"""Weekly reports are written by an agent, never the instant deck (owner, 19 Nov 2026): "Make it now" and the scheduler
queue a deck with Opus 5.5 (default) or SlidePoise; nothing is built or stored by reports itself."""

from __future__ import annotations

from types import SimpleNamespace

from auto_ontology.server.packs import designed, reports


def test_store_asks_the_agent_and_never_builds_the_instant_deck(monkeypatch):
    asked = {}

    def request_deck(tenant, uid, body):
        asked.update(uid=uid, body=body)
        return {"id": 7, "title": body.title, "status": "queued", "created_at": None, "source_slides": 6}

    def no_instant_deck(*_a, **_k):
        raise AssertionError("the instant deck must not be built for a weekly report")

    monkeypatch.setattr(designed, "request_deck", request_deck)
    monkeypatch.setattr(reports, "build_deck", no_instant_deck)
    out = reports._store(SimpleNamespace(tenant_id="t"), "u1", "Monday report", ["executive", "fields"], "quarter",  # noqa: SLF001
                         "east", "manual", 3, "prompt:52")
    body = asked["body"]
    assert asked["uid"] == "u1" and out["queued"] and out["engine"] == "opus"
    assert (body.engine, body.slides, body.style) == ("opus", 10, "prompt:52")
    assert body.dashboards == ["executive", "fields"] and body.filters == {"division": "east"}


def test_a_schedule_can_choose_slidepoise_and_the_number_of_slides(monkeypatch):
    asked = {}
    monkeypatch.setattr(designed, "request_deck", lambda t, u, b: asked.setdefault("b", b) and {"id": 1, "title": "x", "status": "queued"})
    out = reports._store(SimpleNamespace(tenant_id="t"), "u", "x", ["executive"], "quarter", {}, "schedule", 1,  # noqa: SLF001
                         engine="slidepoise", slides=12)
    assert (asked["b"].engine, asked["b"].slides, out["engine"]) == ("slidepoise", 12, "slidepoise")
