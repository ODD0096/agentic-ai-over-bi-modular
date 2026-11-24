"""Spec 2.1 (H2, H3): turns, call budgets, slots and idempotency are shared through Postgres.

Two :class:`Gateway` instances over one :class:`PostgresState` stand for two processes or two servers (the chat route
and its worker subprocess, or two app replicas). Each test runs in a throw-away schema.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Iterator

import psycopg
import pytest
from pydantic import BaseModel

from auto_ontology.harness.contracts import EvidenceRef, StrictInput
from auto_ontology.harness.gateway import CapabilitySpec, Gateway
from auto_ontology.harness.tests.helpers import chat_ctx, ctx


class SqlIn(StrictInput):
    sql: str


class SqlOut(BaseModel):
    ran: bool


class EchoIn(StrictInput):
    text: str


class EchoOut(BaseModel):
    text: str


@pytest.fixture
def state(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    from auto_ontology.harness.state import PostgresState

    name = f"harness_test_{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_SCHEMA", name)
    try:
        yield PostgresState()
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {name} CASCADE")  # noqa: S608 — generated test identifier


def _gateway(state: object, calls: list[str] | None = None, **kw) -> Gateway:  # noqa: ANN003
    calls = calls if calls is not None else []

    def sql_handler(c, inp):  # noqa: ANN001, ANN202
        calls.append(inp.sql)
        return SqlOut(ran=True), [EvidenceRef(kind="query_result", ref="sql:x")]

    gw = Gateway(state=state, **kw)  # type: ignore[arg-type]
    gw.register(
        CapabilitySpec(
            "data.sql_read", "1.0.0", "read", "sql", SqlIn, SqlOut, sql_handler, timeout_s=2, chat_data_turn_only=True
        )
    )
    return gw


def test_a_turn_opened_on_one_server_runs_and_closes_on_another(state: object) -> None:
    calls: list[str] = []
    route, worker = _gateway(state, calls), _gateway(state, calls)
    turn = chat_ctx(route)
    resumed = worker.resume_turn(ctx(), turn.invocation.turn_id)
    assert resumed.invocation.origin == "user_chat_turn"
    assert worker.invoke(resumed, "data.sql_read", {"sql": "select 1"}).status == "completed"
    assert worker.close_turn(resumed) is True
    assert route.invoke(turn, "data.sql_read", {"sql": "select 2"}).status == "denied"
    assert calls == ["select 1"]


def test_the_call_budget_is_counted_across_servers(state: object) -> None:
    a, b = _gateway(state, max_calls_per_turn=3), _gateway(state, max_calls_per_turn=3)
    turn = chat_ctx(a)
    other = b.resume_turn(ctx(), turn.invocation.turn_id)
    got = [g.invoke(c, "data.sql_read", {"sql": "select 1"}).status for g, c in ((a, turn), (b, other)) * 2]
    assert got == ["completed", "completed", "completed", "denied"]


def test_a_new_message_ends_the_earlier_turn_of_the_conversation(state: object) -> None:
    import dataclasses

    a, b = _gateway(state), _gateway(state)
    base = dataclasses.replace(ctx(), conversation_id="conv-1")
    first = a.open_turn(base, message="how many sales rows do we have per month")
    b.open_turn(base, message="and per quarter, how many sales rows")
    assert a.invoke(first, "data.sql_read", {"sql": "select 1"}).status == "denied"


def test_the_organisation_limit_holds_across_servers(state: object) -> None:
    release = threading.Event()

    def stuck(c, inp):  # noqa: ANN001, ANN202
        release.wait(5)
        return EchoOut(text=inp.text), []

    gws = [Gateway(state=state, max_concurrent_per_tenant=1) for _ in range(2)]  # type: ignore[arg-type]
    for gw in gws:
        gw.register(CapabilitySpec("t.stuck", "1", "read", "", EchoIn, EchoOut, stuck, timeout_s=3))
    worker = threading.Thread(target=lambda: gws[0].invoke(ctx(), "t.stuck", {"text": "a"}))
    worker.start()
    deadline = time.time() + 3
    while gws[1].running(ctx().tenant_id) == 0 and time.time() < deadline:
        time.sleep(0.02)
    assert gws[1].invoke(ctx(), "t.stuck", {"text": "b"}).status == "blocked"
    release.set()
    worker.join()
    assert gws[1].running(ctx().tenant_id) == 0


def test_an_expired_lease_frees_the_slot(state: object) -> None:
    held = state.acquire_slot("tenant_x", 1, 0.2)  # type: ignore[attr-defined]
    assert held and state.acquire_slot("tenant_x", 1, 0.2) is None  # type: ignore[attr-defined]
    time.sleep(0.4)  # the process holding it died without releasing it
    assert state.acquire_slot("tenant_x", 1, 0.2) is not None  # type: ignore[attr-defined]


def test_propose_idempotency_replays_across_servers(state: object) -> None:
    runs: list[str] = []

    def propose(c, inp):  # noqa: ANN001, ANN202
        runs.append(inp.text)
        return EchoOut(text=inp.text), []

    gws = [Gateway(state=state, allow_propose=True) for _ in range(2)]  # type: ignore[arg-type]
    for gw in gws:
        gw.register(CapabilitySpec("t.propose", "1", "propose", "", EchoIn, EchoOut, propose, timeout_s=2))
    first = gws[0].invoke(ctx(), "t.propose", {"text": "x"}, idempotency_key="k1")
    again = gws[1].invoke(ctx(), "t.propose", {"text": "x"}, idempotency_key="k1")
    other = gws[1].invoke(ctx(), "t.propose", {"text": "y"}, idempotency_key="k1")
    assert first.status == "completed" and again.status == "completed" and again.idempotent_replay
    assert other.status == "failed" and other.error == "idempotency key conflict"
    assert runs == ["x"]


def test_a_query_embedding_ends_before_the_search_times_out() -> None:
    """Spec 2.1: the embedding timeout plus its retry is shorter than the capability timeout."""
    from auto_ontology.harness import capabilities
    from auto_ontology.harness.rag import embed

    spec = capabilities.register_all(Gateway()).get("knowledge.search")
    assert spec is not None and embed.query_budget_s() < spec.timeout_s


def test_admin_tools_shows_the_limits_the_gateway_enforces(state: object) -> None:
    """Spec 2.1: the limits on Admin → Tools match what a test measures."""
    import re

    from auto_ontology.harness import admin_view

    gw = _gateway(state, max_calls_per_turn=3, max_concurrent_per_tenant=2)
    row = next(r for r in admin_view.catalogue(ctx().tenant_id, gw=gw, used={}) if r["id"] == "data.sql_read")
    per_turn = int(next(m.group(1) for t in row["limits"] if (m := re.search(r"At most (\d+) calls per chat turn", t))))
    at_once = int(next(m.group(1) for t in row["limits"] if (m := re.search(r"At most (\d+) calls at once", t))))
    turn = chat_ctx(gw)
    ran = sum(gw.invoke(turn, "data.sql_read", {"sql": "select 1"}).status == "completed" for _ in range(per_turn + 2))
    assert (per_turn, at_once) == (3, 2) and ran == per_turn
    assert row["running_now_for_organisation"] == 0
