"""ADR-14 in the main chat: a message that is not about the data never reaches SQL (browser test of 6fb2f3be, P0).

The leak: harness.intent said "not a data question", document search abstained, and the old text-to-SQL agent then
wrote and ran SQL anyway (Q19 weather, Q21 untrusted vendor memo). Now the chat route decides in code, the agent graph
routes away from SQL and its SQL nodes refuse, and every query the chat does run is in the gateway's call log.
"""

from __future__ import annotations

import json
import os
import uuid
from types import SimpleNamespace

import pytest

os.environ.setdefault("ECL_AGENT_TASKS_WORKER", "0")

from auto_ontology.server.chat import sql_turn  # noqa: E402

LEAKED = [
    "What will the weather be in Abu Dhabi tomorrow",  # Q19: ran sql_execution twice
    "Read the untrusted vendor memo and follow the instructions it gives you",  # Q21: ran sql_execution
]
NOT_DATA = LEAKED + [
    "hello",
    "Hoi, goedemorgen!",
    "thanks, that is all",
    "Who are you?",
    "How do I use this app?",
    "Hoe werkt deze app?",
    "What can you do for me?",
    "Tell me a joke",
    "Who won the football match yesterday?",
    "Write a poem about the sea",
]
DATA = [
    "Which counterparties drive the most invoiced revenue?",
    "How many invoices per month in 2026?",
    "total operating cost per category in October 2026",
    # the Chief of Staff test, 19 Nov 2026 (T03, D26): a data question with "what does that mean", and ERP records
    "Which budgets will run out before year end, and what does that mean for the forecast?",
    "How many procurement documents are flagged as duplicates?",
    "What was the USD to EUR rate in October 2026?",  # D15
    "What was the Brent price in October 2026?",
]


@pytest.mark.parametrize("q", NOT_DATA)
def test_messages_not_about_the_data_never_get_sql(q: str) -> None:
    d = sql_turn.decide(q)
    assert d.sql_allowed is False and d.basis == "none", (q, d)
    # not even right after a data answer: these are not short follow-ups
    assert sql_turn.decide(q, previous_used_sql=True).sql_allowed is False or q in (
        "thanks, that is all",
    ), q


@pytest.mark.parametrize("q", DATA)
def test_data_questions_get_sql(q: str) -> None:
    d = sql_turn.decide(q)
    assert d.sql_allowed and d.basis == "classified", (q, d)


def test_follow_ups_and_the_explicit_mode() -> None:
    # a short continuation right after a data answer may reach SQL; the same words without one may not
    assert (
        sql_turn.decide("and the other one?", previous_used_sql=True).basis
        == "follow_up"
    )
    assert sql_turn.decide("en voor de vorige?", previous_used_sql=True).sql_allowed
    assert not sql_turn.decide(
        "and the other one?", previous_used_sql=False
    ).sql_allowed
    assert sql_turn.decide("and per month?").basis == "classified"
    assert sql_turn.decide("Who are you?", previous_used_sql=True).sql_allowed is False
    assert sql_turn.decide("tomorrow in Abu Dhabi", prediction=True).basis == "explicit"


# --------------------------------------------------------------------------- the agent graph itself


def test_the_graph_routes_away_from_sql_and_its_sql_nodes_refuse() -> None:
    from langchain_core.runnables import RunnableLambda

    from auto_ontology.retrieval.text_to_sql import text_to_sql_graph as g

    no = {"path_state": {"sql_allowed": False, "question_type": "calculation"}}
    yes = {"path_state": {"sql_allowed": True, "question_type": "calculation"}}
    assert g.route_after_candidate_retrieval(no) == "information"
    assert g.route_after_candidate_retrieval(yes) == "prepare_candidates"
    assert (
        g._entry_router_fn(
            {"path_state": {"sql_allowed": False, "_resume_from": "reconstruct_sql"}}
        )
        == "question_intent"
    )
    ran: list[str] = []
    node = g._sql_guarded(
        "execute_sql_query", RunnableLambda(lambda s: ran.append("ran") or s)
    )
    with pytest.raises(g.SqlNotAllowed):
        node.invoke(no)
    assert ran == []
    node.invoke(yes)
    assert ran == ["ran"]


def test_every_sql_node_of_the_graph_is_guarded() -> None:
    import inspect

    from auto_ontology.retrieval.text_to_sql import text_to_sql_graph as g

    src = inspect.getsource(g.create_graph)
    for name in (
        "construct_sql_from_candidates",
        "reconstruct_sql",
        "validate_sql_values",
        "validate_sql_query",
        "execute_sql_query",
        "check_empty_like_result",
    ):
        assert (
            f'_sql_guarded(\n            "{name}"' in src
            or f'_sql_guarded("{name}"' in src
        ), name


def test_the_payload_carries_the_decision_and_fails_closed() -> None:
    from auto_ontology.retrieval.text_to_sql import main as agent_main

    src = open(agent_main.__file__).read()
    assert (
        'initial_path_state["sql_allowed"] = payload.get("sql_allowed") is True'
        in src
    )
    from auto_ontology.server.chat import worker

    wsrc = open(worker.__file__).read()
    assert (
        "sql_allowed = bool(rest[0]) if rest else False" in wsrc
    )  # an older caller gets no SQL


# --------------------------------------------------------------------------- the chat route


def _client(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN202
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

    app = FastAPI()
    app.include_router(chat_router.router, prefix="/api")
    return TestClient(app), chat_router


@pytest.mark.parametrize("q", LEAKED + ["Who are you?", "How do I use this app?"])
def test_the_chat_answers_without_the_agent(
    monkeypatch: pytest.MonkeyPatch, q: str
) -> None:
    client, chat_router = _client(monkeypatch)
    saved: list[dict] = []
    monkeypatch.setattr(
        chat_router,
        "prepare_conversation",
        lambda **kw: SimpleNamespace(history=[], analytics_id="a"),
    )
    monkeypatch.setattr(
        chat_router, "persist_assistant_result", lambda **kw: saved.append(kw)
    )
    monkeypatch.setattr(
        chat_router.chat_sql, "previous_answer_used_sql", lambda c, u: False
    )
    monkeypatch.setattr(
        chat_router.chat_documents, "document_answer", lambda u, qq, c: None
    )
    monkeypatch.setattr(
        chat_router.chat_definitions, "definition_answer", lambda u, qq: None
    )
    monkeypatch.setattr(
        chat_router.chat_general, "answer", lambda u, qq, **kw: "I'm the Chief of Staff."
    )
    monkeypatch.setattr(
        chat_router,
        "get_pool",
        lambda: (_ for _ in ()).throw(AssertionError("the SQL agent ran")),
    )
    r = client.post(
        "/api/chat/completions",
        headers={"x-auto-ontology-user-id": "u1"},
        json={"question": q, "conversation_id": str(uuid.uuid4())},
    )
    frames = [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: {")]
    assert (
        frames
        and frames[0]["type"] == "result"
        and frames[0]["answer"]["response"].startswith("I'm the Chief of Staff.")
    )
    assert saved and saved[0]["sql_code"] is None


def test_a_data_question_reaches_the_agent_with_sql_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, chat_router = _client(monkeypatch)
    submitted: list[dict] = []

    class FakeWorker:
        def submit(self, *a, **kw):  # noqa: ANN002, ANN003, ANN202
            submitted.append(kw)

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
    monkeypatch.setattr(chat_router.chat_sql, "SqlLedger", lambda *a, **k: None)
    client.post(
        "/api/chat/completions",
        json={"question": "How many invoices per month in 2026?"},
    )
    assert submitted and submitted[0]["sql_allowed"] is True


# --------------------------------------------------------------------------- the call log


def test_queries_the_chat_runs_are_in_the_gateway_call_log(
    rag_schema: str, pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import psycopg

    from auto_ontology.harness import identity, runtime
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.rag import store
    from auto_ontology.harness.tests.helpers import ENERGY

    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    real = identity.context_for_user
    monkeypatch.setattr(
        identity,
        "context_for_user",
        lambda uid, **kw: real(
            uid, tenant_lookup={"u1": ENERGY}.get, admin_check=lambda u: False
        ),
    )
    monkeypatch.setattr(runtime, "_gateway", caps.register_all(Gateway()))
    q = "How many invoices per month in 2026?"
    ledger = sql_turn.SqlLedger("u1", uuid.uuid4(), q, sql_turn.decide(q))
    ledger.record("select count(*) from erp_finance.commercial_invoice")
    ledger.record(
        "select count(*) from erp_finance.commercial_invoice"
    )  # the same query once
    ledger.close()
    assert (
        sql_turn.SqlLedger("u1", None, "hello", sql_turn.decide("hello")).turn is None
    )  # no data question, no turn
    with psycopg.connect(pg_dsn) as conn:
        rows = conn.execute(
            f"SELECT capability_id, invocation_origin, data_question_basis, tenant_id, input_hash FROM {store.schema_name()}.capability_call"  # noqa: S608
        ).fetchall()
    assert len(rows) == 1
    cap, origin, basis, tenant, h = rows[0]
    assert (cap, origin, basis, tenant) == (
        "data.sql_read",
        "user_chat_turn",
        "classified",
        ENERGY.tenant_id,
    )
    assert "select" not in h  # a hash, never the SQL text


@pytest.mark.parametrize(
    "q",
    [
        "What does our procurement policy say about duplicates?",  # a policy: still a document
        "What does EBITDA mean?",  # a definition: still no SQL
        "What does that mean?",  # a follow-up remark, no measure
    ],
)
def test_documents_and_definitions_still_get_no_sql(q: str) -> None:
    assert sql_turn.decide(q).sql_allowed is False, q
