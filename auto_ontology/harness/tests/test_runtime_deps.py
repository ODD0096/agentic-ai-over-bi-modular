"""P2 entry gate (ADR-03): the Deep Agents runtime and the Postgres checkpointer work on the pinned versions.

No language model takes part: a fake chat model drives the agent. What is proven:
- ``create_deep_agent`` takes the arguments the P2 runtime relies on (tools, checkpointer, interrupt_on);
- a run stopped before a tool call is stored in Postgres and resumed by a *different* agent and saver instance on a
  new connection (a restart or another server), and the tool runs exactly once, after the approval;
- the checkpoint tables are created in the schema the connection names (here a throw-away one).
"""

from __future__ import annotations

import inspect
import uuid
from typing import Iterator

import psycopg
import pytest
from psycopg.rows import dict_row

from deepagents import create_deep_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command


class _FakeModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):  # noqa: ANN001, ANN003, ARG002 — the scripted replies ignore tools
        return self


def _saver(dsn: str, schema: str) -> PostgresSaver:
    conn = psycopg.connect(
        dsn,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
        options=f"-c search_path={schema}",
    )
    return PostgresSaver(conn)


@pytest.fixture
def checkpoint_schema(pg_dsn: str) -> Iterator[str]:
    name = f"harness_test_cp_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")  # noqa: S608 — generated test identifier
    try:
        yield name
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {name} CASCADE")  # noqa: S608 — generated test identifier


def test_create_deep_agent_takes_the_runtime_arguments() -> None:
    params = inspect.signature(create_deep_agent).parameters
    for name in ("model", "tools", "system_prompt", "subagents", "checkpointer", "interrupt_on", "context_schema"):
        assert name in params, name


def test_interrupted_run_resumes_on_another_saver(pg_dsn: str, checkpoint_schema: str) -> None:
    calls: list[str] = []

    def lookup(q: str) -> str:
        """Look something up."""
        calls.append(q)
        return "42"

    config = {"configurable": {"thread_id": f"t-{uuid.uuid4().hex}"}}

    first_saver = _saver(pg_dsn, checkpoint_schema)
    first_saver.setup()
    first = create_deep_agent(
        model=_FakeModel(
            messages=iter([AIMessage(content="", tool_calls=[{"name": "lookup", "args": {"q": "x"}, "id": "c1"}])])
        ),
        tools=[lookup],
        checkpointer=first_saver,
        interrupt_on={"lookup": True},
    )
    result = first.invoke({"messages": [{"role": "user", "content": "hi"}]}, config)
    assert result.get("__interrupt__"), "the run must stop before the tool call"
    assert calls == []
    first_saver.conn.close()

    second_saver = _saver(pg_dsn, checkpoint_schema)
    second = create_deep_agent(
        model=_FakeModel(messages=iter([AIMessage(content="done")])),
        tools=[lookup],
        checkpointer=second_saver,
        interrupt_on={"lookup": True},
    )
    result = second.invoke(Command(resume={"decisions": [{"type": "approve"}]}), config)
    assert calls == ["x"]
    assert result["messages"][-1].content == "done"
    second_saver.conn.close()

    with psycopg.connect(pg_dsn) as conn:
        stored = conn.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = %s AND table_name = 'checkpoints'",
            (checkpoint_schema,),
        ).fetchone()[0]
    assert stored == 1
