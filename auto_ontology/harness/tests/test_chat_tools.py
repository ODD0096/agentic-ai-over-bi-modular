"""Tools chosen in the chat composer (ADR-20): the selection is enforced by the chat route, Data alone marks the turn
as a data question, and a tool the organisation switched off can be neither chosen nor used."""

from __future__ import annotations

import json
import os
import uuid
from types import SimpleNamespace

import pytest

os.environ.setdefault("ECL_AGENT_TASKS_WORKER", "0")

from auto_ontology.server.chat import tools as chat_tools  # noqa: E402

U = {"x-auto-ontology-user-id": "u1"}


def _avail(off: set[str] = frozenset()):  # noqa: ANN202
    def f(user_id, lang="en"):  # noqa: ANN001, ANN202
        return [
            {
                "id": t["id"],
                "title": t["title"][lang],
                "detail": "",
                "available": t["id"] not in off,
                "reason": "Switched off for your organisation (Admin → Tools)."
                if t["id"] in off
                else "",
            }  # fmt: skip
            for t in chat_tools.TOOLS
        ]

    return f


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_llm_client", lambda *a, **k: None
    )
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_non_reasoning_llm_client",
        lambda *a, **k: None,
    )
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auto_ontology.server.chat import router as chat_router

    state = SimpleNamespace(
        saved=[], submitted=[], replies=[], docs=0, defs=0, ledgers=[]
    )
    monkeypatch.setattr(chat_tools, "availability", _avail())
    monkeypatch.setattr(chat_tools, "saved", lambda uid: list(state.saved))
    monkeypatch.setattr(
        chat_tools,
        "_q",
        lambda sql, args=(), one=False: state.__setattr__("saved", json.loads(args[1]))
        if args
        else None,
    )
    monkeypatch.setattr(
        chat_router,
        "prepare_conversation",
        lambda **kw: SimpleNamespace(history=[], analytics_id="a"),
    )
    monkeypatch.setattr(
        chat_router,
        "persist_assistant_result",
        lambda **kw: state.replies.append(kw["response"]),
    )
    monkeypatch.setattr(
        chat_router.chat_sql, "previous_answer_used_sql", lambda c, u: False
    )

    def docs(u, q, c):  # noqa: ANN001, ANN202
        state.docs += 1
        return "From your organisation's documents: …"

    def defs(u, q):  # noqa: ANN001, ANN202
        state.defs += 1
        return None

    monkeypatch.setattr(chat_router.chat_documents, "document_answer", docs)
    monkeypatch.setattr(chat_router.chat_definitions, "definition_answer", defs)
    monkeypatch.setattr(
        chat_router.chat_general, "answer", lambda u, q, **kw: "I'm the Chief of Staff."
    )

    class FakeWorker:
        def submit(self, *a, **kw):  # noqa: ANN002, ANN003, ANN202
            state.submitted.append(kw)

        def events(self):  # noqa: ANN202
            return iter([{"type": "result", "answer": {"response": "ok"}}])

    class FakePool:
        def acquire(self):  # noqa: ANN202
            return FakeWorker()

        def return_alive(self, w):  # noqa: ANN001, ANN202
            pass

        def replace(self, w):  # noqa: ANN001, ANN202
            pass

    monkeypatch.setattr(chat_router, "get_pool", lambda: FakePool())
    monkeypatch.setattr(chat_router, "semantic_layer_calculated", lambda: True)
    monkeypatch.setattr(chat_router, "_resolve_chat_target_db", lambda t: None)
    monkeypatch.setattr(
        "auto_ontology.server.tenancy.tenant_database", lambda u, t: "db1"
    )

    def ledger(user, conv, q, decision):  # noqa: ANN001, ANN202
        state.ledgers.append(decision)
        return None

    monkeypatch.setattr(chat_router.chat_sql, "SqlLedger", ledger)
    app = FastAPI()
    app.include_router(chat_router.router, prefix="/api")
    app.include_router(chat_tools.router, prefix="/api")
    return TestClient(app), state, monkeypatch


def _ask(client, q: str, tools=None):  # noqa: ANN001, ANN202
    body = {"question": q, "conversation_id": str(uuid.uuid4())}
    if tools is not None:
        body["tools"] = tools
    r = client.post("/api/chat/completions", headers=U, json=body)
    frames = [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: {")]
    return r, frames


def test_documents_only_never_starts_the_sql_agent(chat) -> None:  # noqa: ANN001
    client, state, _ = chat
    r, frames = _ask(
        client, "How many invoices per month in 2026?", ["documents"]
    )  # a data question
    assert r.status_code == 200 and state.submitted == []
    assert state.docs == 1 and state.defs == 0  # definitions not chosen: not asked
    assert frames[0]["answer"]["response"].endswith("Tools used: Documents")


def test_data_only_marks_the_turn_as_a_data_question(chat) -> None:  # noqa: ANN001
    client, state, _ = chat
    r, frames = _ask(
        client, "and the ones in the north?", ["data"]
    )  # no data cue of its own
    assert state.submitted and state.submitted[0]["sql_allowed"] is True
    assert state.ledgers[0].basis == "explicit" and state.docs == 0
    assert frames[-1]["answer"]["response"].startswith("ok\n\nTools used: Data")


def test_auto_is_todays_routing(chat) -> None:  # noqa: ANN001
    client, state, _ = chat
    _ask(client, "hello", [])
    # not a data question: no agent; the (stubbed) documents answered
    assert state.submitted == [] and state.replies[-1].endswith("Tools used: Documents")
    _ask(client, "How many invoices per month in 2026?", [])
    assert state.submitted and state.ledgers[-1].basis == "classified"


def test_a_switched_off_tool_cannot_be_chosen_or_used(chat) -> None:  # noqa: ANN001
    client, state, monkeypatch = chat
    monkeypatch.setattr(chat_tools, "availability", _avail({"data"}))
    r = client.put("/api/chat/tools", headers=U, json={"tools": ["data"]})
    assert r.status_code == 403 and "Admin → Tools" in r.json()["detail"]
    r, _ = _ask(client, "How many invoices per month in 2026?", ["data"])
    assert r.status_code == 403 and state.submitted == []
    # and in Auto the admin switch still wins: a data question gets the reason, not the agent
    r, frames = _ask(client, "How many invoices per month in 2026?", [])
    assert (
        state.submitted == []
        and "Switched off for your organisation" in frames[0]["answer"]["response"]
    )
    listed = client.get("/api/chat/tools", headers=U).json()
    assert [t["available"] for t in listed["tools"] if t["id"] == "data"] == [False]


def test_unknown_tools_and_the_saved_choice(chat) -> None:  # noqa: ANN001
    client, state, _ = chat
    assert (
        client.put(
            "/api/chat/tools", headers=U, json={"tools": ["sql_everything"]}
        ).status_code
        == 422
    )
    r = client.put(
        "/api/chat/tools",
        headers=U,
        json={"tools": ["definitions", "documents", "documents"]},
    )
    assert r.status_code == 200 and r.json()["selected"] == ["documents", "definitions"]
    # no tools in the request: the saved choice applies, enforced on the server
    _ask(client, "How many invoices per month in 2026?")
    assert state.submitted == [] and state.docs == 1
    assert (
        client.put("/api/chat/tools", headers=U, json={"tools": []}).json()["selected"]
        == []
    )


def test_export_only_when_chosen(chat) -> None:  # noqa: ANN001
    client, state, monkeypatch = chat
    from auto_ontology.server.chat import export

    monkeypatch.setattr(export, "summary", lambda c, u: (1, 1))
    _, frames = _ask(client, "export this as pdf", ["documents"])
    assert "Export is not among the tools you chose" in frames[0]["answer"]["response"]
    _, frames = _ask(client, "export this as pdf", ["export"])
    assert "/api/chat/export?" in frames[0]["answer"]["response"]
    assert frames[0]["answer"]["response"].endswith("Tools used: Export")


def test_labels_in_dutch() -> None:
    assert chat_tools.label(["documents"], "nl") == "Gebruikte tools: Documenten"
    assert chat_tools.label([], "nl").startswith("Gebruikte tools: geen")


def test_a_data_question_without_data_chosen_says_so(chat) -> None:  # noqa: ANN001
    client, state, monkeypatch = chat
    from auto_ontology.server.chat import router as chat_router

    monkeypatch.setattr(
        chat_router.chat_documents, "document_answer", lambda u, q, c: None
    )
    _, frames = _ask(client, "How many invoices per month in 2026?", ["documents"])
    text = frames[0]["answer"]["response"]
    assert "Data is not among the tools you chose" in text
    assert (
        text.endswith("Tools used: Documents — nothing found") and state.submitted == []
    )
