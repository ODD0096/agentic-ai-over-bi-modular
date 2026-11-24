"""The chat's general-answer path runs end to end without a model and without a database (roadmap spec 0.6).

On 10 November a question that was not about the data raised a server error in this path (the organisation and the
user id were used before they were assigned) and shipped, because the only route tests of it needed a database
that CI did not have. This test stubs the model's answer and every store the path touches, posts a general question
as a person, and expects the streamed answer.
"""

from __future__ import annotations

import json
import uuid
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("auto_ontology.utils.llm_invoke.get_llm_client", lambda *a, **k: None)
    monkeypatch.setattr("auto_ontology.utils.llm_invoke.get_non_reasoning_llm_client", lambda *a, **k: None)
    from auto_ontology.server import ai_budget, tenancy
    from auto_ontology.server.chat import router as chat_router

    monkeypatch.setattr(tenancy, "for_user", lambda uid: SimpleNamespace(tenant_id="org", catalog_database="db",
                                                                         databases=lambda: ["db"]) if uid else None)
    monkeypatch.setattr(ai_budget, "for_tenant", lambda *a, **k: nullcontext())
    monkeypatch.setattr(chat_router, "prepare_conversation", lambda **kw: SimpleNamespace(history=[], analytics_id="a"))
    saved: list[dict] = []
    monkeypatch.setattr(chat_router, "persist_assistant_result", lambda **kw: saved.append(kw))
    monkeypatch.setattr(chat_router.chat_sql, "previous_answer_used_sql", lambda c, u: False)
    monkeypatch.setattr(chat_router.chat_documents, "document_answer", lambda u, q, c: None)
    monkeypatch.setattr(chat_router.chat_definitions, "definition_answer", lambda u, q: None)
    monkeypatch.setattr(chat_router.chat_general, "answer", lambda u, q, **kw: f"General answer for {u}.")
    monkeypatch.setattr(chat_router, "get_pool",
                        lambda: (_ for _ in ()).throw(AssertionError("the SQL agent ran for a general question")))
    app = FastAPI()
    app.include_router(chat_router.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=True), saved


@pytest.mark.parametrize("question", ["Who are you?", "How do I use this app?", "Hello"])
def test_a_general_question_is_answered_without_a_server_error(client, question: str) -> None:
    http, saved = client
    r = http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                  json={"question": question, "conversation_id": str(uuid.uuid4())})
    assert r.status_code == 200
    frames = [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: {")]
    assert frames and frames[0]["type"] == "result"
    assert frames[0]["answer"]["response"].startswith("General answer for u1.")
    assert saved and saved[0]["sql_code"] is None


def _answer(http, question: str) -> str:  # noqa: ANN001
    r = http.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                  json={"question": question, "conversation_id": str(uuid.uuid4())})
    assert r.status_code == 200
    frames = [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: {")]
    return frames[0]["answer"]["response"]


def test_a_document_search_outage_is_said_and_never_called_a_decline(client, monkeypatch) -> None:  # noqa: ANN001
    """Spec 2.1: a failure says "unavailable"; the general answer is not told that documents were searched."""
    from auto_ontology.server.chat import outcome
    from auto_ontology.server.chat import router as chat_router

    told: dict = {}
    monkeypatch.setattr(chat_router.chat_documents, "document_answer",
                        lambda u, q, c: outcome.failed("ConnectionError"))
    monkeypatch.setattr(chat_router.chat_general, "answer",
                        lambda u, q, **kw: told.update(kw) or "General answer.")
    text = _answer(client[0], "What does the travel policy say about taxis?")
    assert text.startswith(outcome.UNAVAILABLE["en"])
    assert text.splitlines()[-1] == "Tools used: Documents, Definitions — unavailable"
    assert told.get("searched") is False


def test_only_tools_that_ran_are_listed(client, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.chat import outcome
    from auto_ontology.server.chat import router as chat_router

    monkeypatch.setattr(chat_router.chat_documents, "document_answer", lambda u, q, c: outcome.declined())
    monkeypatch.setattr(chat_router.chat_definitions, "definition_answer", lambda u, q: outcome.switched_off())
    text = _answer(client[0], "What is our travel policy?")
    assert "Tools used: Documents — nothing found" in text and "Definitions" not in text
