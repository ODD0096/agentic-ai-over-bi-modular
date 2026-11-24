"""Spec 2.1 (H1): every query of a chat data turn goes through ``Gateway.invoke("data.sql_read")``.

The chat worker sets the turn (``chat_sql.set_harness_turn``); ``execute_chat_sql`` then runs the statement with the
agent's own connector inside the gateway, so the switch, the budget, the limit and the call log are the gateway's.
"""

from __future__ import annotations

from typing import Any, Iterator

import pandas as pd
import pytest

from auto_ontology.harness import capabilities, identity, runtime
from auto_ontology.harness.gateway import CapabilitySpec, Gateway
from auto_ontology.harness.tests.helpers import chat_ctx, ctx
from auto_ontology.retrieval.text_to_sql import chat_sql


class _Connector:
    dialect = "duckdb"
    database_name = "energy_wh"
    supports_statement_timeout = True

    def __init__(self, error: Exception | None = None) -> None:
        self.ran: list[str] = []
        self.error = error

    def execute(self, sql: str, timeout_s: float | None = None) -> pd.DataFrame:  # noqa: ARG002
        self.ran.append(sql)
        if self.error is not None:
            raise self.error
        return pd.DataFrame({"n": [3]})


@pytest.fixture
def gw(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Gateway, list[Any]]]:
    recorded: list[Any] = []
    allowed = {"on": True}
    g = Gateway(
        max_calls_per_turn=2,
        recorder=lambda c, r, h: recorded.append(r),
        org_switch=lambda t, cap: allowed["on"],
    )
    g.register(
        CapabilitySpec(
            "data.sql_read",
            "1.0.0",
            "read",
            "sql",
            capabilities.SqlReadIn,
            capabilities.SqlReadOut,
            lambda c, i: pytest.fail("the registered handler must not run for the chat agent"),  # type: ignore[arg-type,return-value]
            timeout_s=5,
            chat_data_turn_only=True,
        )
    )
    g.allowed = allowed  # type: ignore[attr-defined]
    monkeypatch.setattr(runtime, "gateway", lambda: g)
    monkeypatch.setattr(identity, "context_for_user", lambda user_id: ctx(user=user_id))
    yield g, recorded
    chat_sql.set_harness_turn(None)


def _start(g: Gateway) -> None:
    turn = chat_ctx(g)
    chat_sql.set_harness_turn((turn.user_id, turn.invocation.turn_id, None))


def test_a_chat_query_runs_through_the_gateway_and_is_logged(gw) -> None:  # noqa: ANN001
    g, recorded = gw
    _start(g)
    con = _Connector()
    df = chat_sql.execute_chat_sql(con, "select count(*) as n from sales")
    assert list(df["n"]) == [3] and con.ran == ["select count(*) as n from sales"]
    assert [(r.capability_id, r.status) for r in recorded] == [("data.sql_read", "completed")]


def test_the_turn_budget_stops_the_agent(gw) -> None:  # noqa: ANN001
    g, _ = gw
    _start(g)
    con = _Connector()
    chat_sql.execute_chat_sql(con, "select 1")
    chat_sql.execute_chat_sql(con, "select 2")
    with pytest.raises(chat_sql.GatewayRefused, match="denied"):
        chat_sql.execute_chat_sql(con, "select 3")
    assert con.ran == ["select 1", "select 2"]


def test_the_organisation_switch_stops_the_agent(gw) -> None:  # noqa: ANN001
    g, _ = gw
    _start(g)
    g.allowed["on"] = False  # type: ignore[attr-defined]
    con = _Connector()
    with pytest.raises(chat_sql.GatewayRefused, match="Admin"):
        chat_sql.execute_chat_sql(con, "select 1")
    assert con.ran == []


def test_the_database_message_reaches_the_agent(gw) -> None:  # noqa: ANN001
    g, _ = gw
    _start(g)
    with pytest.raises(ValueError, match='column "amout" does not exist'):
        chat_sql.execute_chat_sql(_Connector(ValueError('column "amout" does not exist')), "select amout from sales")


def test_a_closed_turn_runs_nothing(gw) -> None:  # noqa: ANN001
    g, _ = gw
    turn = chat_ctx(g)
    chat_sql.set_harness_turn((turn.user_id, turn.invocation.turn_id, None))
    g.close_turn(turn)
    con = _Connector()
    with pytest.raises(chat_sql.GatewayRefused):
        chat_sql.execute_chat_sql(con, "select 1")
    assert con.ran == []


def test_without_a_turn_nothing_changes() -> None:
    chat_sql.set_harness_turn(None)
    con = _Connector()
    assert list(chat_sql.execute_chat_sql(con, "select 1")["n"]) == [3]


def test_a_data_question_without_its_gateway_turn_runs_no_sql() -> None:
    """Review, 19 Nov 2026: the turn could not be opened (harness store down) → refuse, never run unrecorded."""
    chat_sql.set_harness_turn(None, required=True)
    con = _Connector()
    try:
        with pytest.raises(chat_sql.GatewayRefused, match="no gateway turn"):
            chat_sql.execute_chat_sql(con, "select 1")
    finally:
        chat_sql.set_harness_turn(None)


def test_a_process_on_per_process_state_picks_up_the_shared_store_again(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.harness.state import MemoryState, PostgresState

    gw = Gateway(state=MemoryState())
    shared = object.__new__(PostgresState)
    monkeypatch.setattr(runtime, "_state", lambda: shared)
    monkeypatch.setattr(runtime, "_state_retry_at", 0.0)
    runtime._retry_shared_state(gw)  # noqa: SLF001
    assert gw._state is shared  # noqa: SLF001


def test_the_database_timeout_is_shorter_than_the_gateways(gw, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    """An admin's 300 s query timeout no longer outlives the gateway's slot: the statement gets SQL_TIMEOUT_S."""
    g, _ = gw
    _start(g)
    seen: list[float] = []
    monkeypatch.setattr(chat_sql, "get_sql_query_timeout_seconds", lambda: 300)
    real = chat_sql._run  # noqa: SLF001
    monkeypatch.setattr(chat_sql, "_run", lambda con, sql, *, kind, timeout_s: (seen.append(timeout_s),
                                                                                 real(con, sql, kind=kind, timeout_s=timeout_s))[1])
    chat_sql.execute_chat_sql(_Connector(), "select count(*) as n from sales")
    assert seen == [capabilities.SQL_TIMEOUT_S]
