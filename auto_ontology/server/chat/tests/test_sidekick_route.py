"""The main chat answered by the Sidekick (ADR-21): steps stream before the result, the answer is saved, a waiting
run is answered through /chat/sidekick/{id}/answer, and without the switches the ordinary chat answers."""

from __future__ import annotations

import json
import uuid
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server import ai_budget, tenancy
    from auto_ontology.server.chat import conversation_dal
    from auto_ontology.server.chat import router as chat_router
    from auto_ontology.server.chat import sidekick_chat

    monkeypatch.setattr(tenancy, "for_user", lambda uid: SimpleNamespace(tenant_id="org", catalog_database="db",
                                                                         databases=lambda: ["db"]) if uid else None)
    monkeypatch.setattr(ai_budget, "for_tenant", lambda *a, **k: nullcontext())
    saved: list[dict] = []
    prepared = SimpleNamespace(history=[], analytics_id="a-1")
    monkeypatch.setattr(conversation_dal, "prepare_conversation", lambda **kw: prepared)
    monkeypatch.setattr(conversation_dal, "persist_assistant_result", lambda **kw: saved.append(kw))
    monkeypatch.setattr(chat_router, "prepare_conversation", lambda **kw: prepared)
    monkeypatch.setattr(chat_router, "persist_assistant_result", lambda **kw: saved.append(kw))
    monkeypatch.setattr(chat_router.chat_sql, "previous_answer_used_sql", lambda c, u: False)
    monkeypatch.setattr(chat_router.chat_documents, "document_answer", lambda u, q, c: None)
    monkeypatch.setattr(chat_router.chat_definitions, "definition_answer", lambda u, q: None)
    monkeypatch.setattr(chat_router.chat_general, "answer", lambda u, q, **kw: "Ordinary chat answer.")
    infos: list[tuple] = []
    monkeypatch.setattr(sidekick_chat, "save_info", lambda mid, conv, uid, info: infos.append((mid, str(conv), uid, info)))
    sidekick_chat._saved_infos = infos  # noqa: SLF001 — read by the tests below
    a = FastAPI()
    a.include_router(chat_router.router, prefix="/api")
    a.include_router(sidekick_chat.router, prefix="/api")
    return TestClient(a), saved, sidekick_chat


def _frames(text: str) -> list[dict]:
    return [json.loads(x[6:]) for x in text.splitlines() if x.startswith("data: {")]


def test_steps_stream_before_the_result_and_the_answer_is_saved(app, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.harness.sidekick import agent

    http, saved, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: True)

    def start(uid, q, conversation_id=None, lang="en", emit=None, context=None):  # noqa: ANN001, ANN202
        emit({"type": "tool_step", "id": "s1", "tool": "data.sql_read", "icon": "database", "label": "Read the data",
              "status": "running", "ms": 0, "detail": ""})
        emit({"type": "tool_step", "id": "s1", "tool": "data.sql_read", "icon": "database", "label": "Read the data",
              "status": "done", "ms": 12, "detail": "select 1"})
        return {"thread_id": "sk_" + "a" * 32, "answer": "Revenue was 412.", "pending": None,
                "steps": [], "tools_used": ["data.sql_read"]}

    monkeypatch.setattr(agent, "start", start)
    conv = str(uuid.uuid4())
    r = http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                  json={"question": "What was revenue in Q3?", "conversation_id": conv})
    frames = _frames(r.text)
    assert [f["type"] for f in frames] == ["tool_step", "tool_step", "result"]
    assert frames[-1]["answer"]["response"] == "Revenue was 412."
    assert frames[-1]["answer"]["sidekick"]["tools_used"] == ["data.sql_read"]
    assert saved and saved[-1]["response"] == "Revenue was 412." and str(saved[-1]["conversation_id"]) == conv
    # the steps and the card are kept with that same saved answer, so a reload shows them again
    mid, kept_conv, uid, info = sidekick_chat._saved_infos[-1]  # noqa: SLF001
    assert (mid, kept_conv, uid) == (saved[-1]["message_id"], conv, "u1") and info["tools_used"] == ["data.sql_read"]


def test_a_waiting_run_is_answered_and_continues(app, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.harness.sidekick import agent

    http, saved, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: True)
    got: list = []
    monkeypatch.setattr(agent, "resume", lambda uid, tid, value, lang="en", emit=None, question_id=None: got.append((uid, tid, value))
                        or {"thread_id": tid, "answer": "Task created.", "pending": None, "steps": [], "tools_used": []})
    tid = "sk_" + "b" * 32
    pid = "pr_" + "c" * 32
    r = http.post(f"/api/chat/sidekick/{tid}/answer", headers={"x-auto-ontology-user-id": "u1"},
                  json={"proposal_id": pid, "keep": True})
    assert _frames(r.text)[-1]["answer"]["response"] == "Task created."
    assert got == [("u1", tid, {"proposal_id": pid, "keep": True})]


def test_a_slow_model_ends_in_try_again_and_try_again_continues_the_run(app, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.harness.sidekick import agent

    http, saved, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: True)
    tid = "sk_" + "d" * 32

    def start(uid, q, conversation_id=None, lang="en", emit=None, context=None):  # noqa: ANN001, ANN202
        raise agent.RunError(agent.TOO_SLOW, retry_thread=tid)

    monkeypatch.setattr(agent, "start", start)
    r = http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                  json={"question": "What was revenue in Q3?", "conversation_id": str(uuid.uuid4())})
    err = _frames(r.text)[-1]
    assert err == {"type": "error", "message": agent.TOO_SLOW, "retry_thread": tid}
    got: list = []
    monkeypatch.setattr(agent, "resume", lambda uid, t, value, lang="en", emit=None, question_id=None: got.append(value)
                        or {"thread_id": t, "answer": "Revenue was 412.", "pending": None, "steps": [], "tools_used": []})
    r = http.post(f"/api/chat/sidekick/{tid}/answer", headers={"x-auto-ontology-user-id": "u1"}, json={"retry": True})
    assert _frames(r.text)[-1]["answer"]["response"] == "Revenue was 412." and got == [agent.RETRY]


def test_without_the_switches_the_ordinary_chat_answers(app) -> None:  # noqa: ANN001
    http, _, _ = app
    r = http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                  json={"question": "Who are you?", "conversation_id": str(uuid.uuid4())})
    assert _frames(r.text)[-1]["answer"]["response"].startswith("Ordinary chat answer.")


def test_the_server_flag_is_needed(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.chat import sidekick_chat

    monkeypatch.delenv("FRONTIER_HARNESS_RUNTIME", raising=False)
    assert sidekick_chat.enabled_for("u1") is False


def test_a_reload_gets_the_sidekick_info_of_the_callers_own_conversation(app, monkeypatch) -> None:  # noqa: ANN001
    http, _, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "infos", lambda conv, uid: {"m-1": {"thread_id": "t", "steps": []}}
                        if uid == "u1" else {})
    r = http.get("/api/chat/sidekick/conversations/c-1", headers={"x-auto-ontology-user-id": "u1"})
    assert r.json() == {"messages": {"m-1": {"thread_id": "t", "steps": []}}}


def test_proactive_items_come_from_the_kpi_movements_with_a_question(app, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.packs import home

    http, _, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: True)
    card = {"tile_name": "Executive Overview", "headline": "EBITDA is 15,008 USD m, 9.6% above a year ago.",
            "severity": "low", "href": "/dashboards/x", "derived": "(this − previous) ÷ previous"}
    monkeypatch.setattr(home, "cards", lambda t: [card, dict(card)])
    body = http.get("/api/chat/sidekick/proactive", headers={"x-auto-ontology-user-id": "u1"}).json()
    assert body["enabled"] and len(body["items"]) == 1  # the same movement once
    assert body["items"][0]["prompt"].endswith(card["headline"])
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: False)
    assert http.get("/api/chat/sidekick/proactive", headers={"x-auto-ontology-user-id": "u1"}).json()["items"] == []


def test_the_screen_reaches_the_chief_of_staff_as_context_not_as_the_question(app, monkeypatch) -> None:  # noqa: ANN001
    """Review, 19 Nov 2026: the call notch's screen text was glued to the question (data check, stored question)."""
    from auto_ontology.harness.sidekick import agent

    http, _saved, sidekick_chat = app
    monkeypatch.setattr(sidekick_chat, "enabled_for", lambda uid: True)
    got: dict = {}

    def start(uid, q, conversation_id=None, lang="en", emit=None, context=None):  # noqa: ANN001, ANN202
        got.update(q=q, context=context)
        return {"thread_id": "sk_" + "d" * 32, "answer": "ok", "pending": None, "steps": [], "tools_used": []}

    monkeypatch.setattr(agent, "start", start)
    http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
              json={"question": "what is this?", "conversation_id": str(uuid.uuid4()),
                    "evidence": "Budget Control: 20 budget codes, 4,184 USD m"})
    assert got["q"] == "what is this?"
    assert got["context"] and "Budget Control" in got["context"]
