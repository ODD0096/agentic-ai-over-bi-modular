# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Run the SQL a chat turn issues: logged, and capped in time.

Both behaviours deliberately live here rather than in the connectors. A
connector's ``execute`` is the chokepoint for *all* SQL — ingestion
introspection and column profiling included — where neither behaviour is
wanted: logging there buries a question's few statements under hundreds of
housekeeping queries, and a short timeout would break metadata scans over a
large ``information_schema``, which legitimately take minutes.

Only agent-issued SQL reaches the calls here, so this is also where it is held
to read-only: every statement passes ``harness.sql_guard`` before it is sent,
runs in a read-only transaction that is always rolled back, and returns at most
a capped number of rows, with the truncation recorded on the frame
(``df.attrs["truncated"]``), never silent.

Spec 2.1: when the chat route opened a gateway turn for the question (:func:`set_harness_turn`, set by the chat
worker), every statement goes through ``Gateway.invoke("data.sql_read")`` with this module's own way of running it.
The organisation's switch, the turn's call budget, the organisation's running-call limit, the timeout and the call
log are then the gateway's, the same on every server.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import pandas as pd

from auto_ontology.harness.sql_guard import UnsafeSql, check_read_only_structure
from auto_ontology.infra.feature_flags import get_sql_query_timeout_seconds

logger = logging.getLogger(__name__)

# Generated SQL is normally short, but a pathological statement shouldn't flood
# the log; keep enough to be recognisable and say how much was cut.
_MAX_LOGGED_SQL_CHARS = 4000


def truncate_sql(sql: str) -> str:
    """Return *sql* capped at a length that is safe to log."""
    if len(sql) <= _MAX_LOGGED_SQL_CHARS:
        return sql
    omitted = len(sql) - _MAX_LOGGED_SQL_CHARS
    return f"{sql[:_MAX_LOGGED_SQL_CHARS]}… [{omitted} more chars]"


def log_chat_sql(connector: Any, sql: str, *, kind: str = "chat SQL") -> None:
    """Log one agent-issued statement at INFO, with the credential in use.

    ``auth_mode`` is only exposed by connectors that can run as the calling user
    (currently Databricks); for the rest the credential is fixed and the clause
    is left off rather than stating something misleading.
    """
    database = getattr(connector, "database_name", None) or "unknown"
    auth_mode = getattr(connector, "auth_mode", None)

    if auth_mode:
        logger.info(
            "[%s] Executing %s as %s:\n%s", database, kind, auth_mode, truncate_sql(sql)
        )
    else:
        logger.info("[%s] Executing %s:\n%s", database, kind, truncate_sql(sql))


# (user id, turn id, conversation id) of the gateway turn of the question this process is answering, or None.
# A chat worker answers one question at a time, so one value per process is enough (and survives LangGraph threads).
_harness_turn: tuple[str, str, str | None] | None = None


class GatewayRefused(RuntimeError):
    """The gateway did not run the statement; the message says why (budget, limit, switch, timeout …)."""

    def __init__(self, status: str, reason: str) -> None:
        super().__init__(f"{status}: {reason}")
        self.status = status


# True when this question must run its SQL through the gateway (harness on, the person's own data question): then a
# missing turn refuses the SQL instead of running it unrecorded and unbudgeted (review, 19 Nov 2026: fail closed)
_gateway_required = False


def set_harness_turn(turn: Any, *, required: bool = False) -> None:
    global _harness_turn, _gateway_required
    _harness_turn = tuple(turn) if turn else None  # type: ignore[assignment]
    _gateway_required = required


def chat_sql_max_rows() -> int:
    """Rows one agent-issued statement may return (``AO_CHAT_SQL_MAX_ROWS``, default 10000)."""
    try:
        return max(1, int(os.environ.get("AO_CHAT_SQL_MAX_ROWS", "10000")))
    except ValueError:
        return 10000


def _mark(df: Any, truncated: bool, max_rows: int) -> Any:
    if isinstance(df, pd.DataFrame):
        df.attrs["truncated"] = bool(truncated)
        df.attrs["row_cap"] = max_rows
    return df


def execute_chat_sql(
    connector: Any,
    sql: str,
    *,
    kind: str = "chat SQL",
    timeout_s: float | None = None,
) -> pd.DataFrame:
    """Log and run one agent-issued statement, capped in time.

    A user is waiting on the answer and the pipeline allows one stream at a
    time, so a runaway query would pin the slot. The cap is *timeout_s*, or
    when that is ``None`` the SQL Query Timeout from Settings > Agent Settings
    (30s unless an admin changed it, and always 30s without the frontend).
    Connecting and warehouse scheduling may sit outside it, so expect roughly
    the cap plus a couple of seconds of wall clock.

    Every built-in connector honours the cap -- server side where the engine
    has a statement timeout, client side for DuckDB, SQLite and HeavyDB. One
    that doesn't advertise ``supports_statement_timeout`` is called unchanged,
    so the cap never breaks a connector with no way to honour it.

    Read-only is enforced before anything is sent. A connector with
    ``execute_read_only`` (PostgreSQL) gets the full guard: allow-list check,
    the query regenerated from its checked tree, a READ ONLY transaction that
    always rolls back, row and byte caps. Any other connector gets the
    structural check (one query, no write/DDL/session node) and a client-side
    row cap. A refused statement raises :class:`UnsafeSql` (a ``ValueError``).
    """
    if _harness_turn is not None:
        return _through_gateway(connector, sql, kind=kind, timeout_s=timeout_s)
    if _gateway_required:
        raise GatewayRefused("refused", "no gateway turn for this question (the harness state was not reachable)")
    return _run(connector, sql, kind=kind, timeout_s=timeout_s)


def _through_gateway(connector: Any, sql: str, *, kind: str, timeout_s: float | None) -> pd.DataFrame:
    from auto_ontology.harness.capabilities import SQL_TIMEOUT_S, SqlReadOut  # noqa: PLC0415
    from auto_ontology.harness.identity import context_for_user  # noqa: PLC0415
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415
    from auto_ontology.server.packs.tenantdb import _plain  # noqa: PLC0415

    # the database stops the statement before the gateway gives up on it (SQL_TIMEOUT_S + 5): otherwise the slot is
    # freed while the query still runs, and one person can stack running queries (review, 19 Nov 2026)
    timeout_s = min(timeout_s if timeout_s is not None else get_sql_query_timeout_seconds(), SQL_TIMEOUT_S)

    user_id, turn_id, _conversation = _harness_turn  # type: ignore[misc]
    gw = gateway()
    ctx = gw.resume_turn(context_for_user(user_id), turn_id)
    frame: dict[str, Any] = {}

    def run(_ctx: Any, inp: Any) -> tuple[Any, list]:
        try:
            df = _run(connector, inp.sql, kind=kind, timeout_s=timeout_s)
        except Exception as exc:
            frame["error"] = exc  # the agent needs the database's own message to correct its SQL
            raise
        frame["df"] = df
        records = (
            [{str(c): _plain(v) for c, v in zip(df.columns, row)} for row in df.itertuples(index=False)]
            if isinstance(df, pd.DataFrame)
            else []
        )
        out = SqlReadOut(
            columns=[str(c) for c in getattr(df, "columns", [])],
            rows=records,
            row_count=len(records),
            truncated=bool(getattr(df, "attrs", {}).get("truncated")),
        )
        return out, []

    result = gw.invoke(ctx, "data.sql_read", {"sql": sql, "purpose": kind[:300]}, executor=run)
    if result.status != "completed":
        if "error" in frame and result.status == "failed":
            raise frame["error"]
        raise GatewayRefused(result.status, result.error or result.policy.reason or result.status)
    return frame["df"]


_warned_off = False

# the schema an unqualified table is read from, per engine; an engine not listed resolves it its own way (left alone)
_DEFAULT_SCHEMA = {"postgres": "public", "duckdb": "main", "sqlite": "main"}


def check_schema_allowlist(connector: Any, sql: str) -> str:
    """S-4: the statement reads only the warehouse's catalogued schemas; :class:`UnsafeSql` otherwise. Returns the
    statement to run: a table named after its source database is read from the warehouse's copy of its schema
    (:func:`~auto_ontology.harness.sql_guard.drop_source_databases`).

    ``AO_SQL_SCHEMA_ALLOWLIST=0`` switches the check off (an escape hatch for an operator, logged as a warning).
    """
    if os.environ.get("AO_SQL_SCHEMA_ALLOWLIST", "1") == "0":
        global _warned_off
        if not _warned_off:
            logger.warning("schema allow-list switched off (AO_SQL_SCHEMA_ALLOWLIST=0)")
            _warned_off = True
        return sql
    from auto_ontology.harness.sql_guard import check_schemas, drop_source_databases  # noqa: PLC0415
    from auto_ontology.server.packs.tenantdb import catalogued_schemas  # noqa: PLC0415

    database = str(getattr(connector, "database_name", "") or "")
    dialect = str(getattr(connector, "dialect", "") or "postgres")
    try:
        allowed = catalogued_schemas(database)
    except Exception as exc:  # noqa: BLE001 — unknown schemas: nothing runs (fail closed)
        logger.warning("catalogued schemas of %s unreadable", database, exc_info=True)
        raise UnsafeSql(f"the catalogued schemas of {database} could not be read") from exc
    default = _DEFAULT_SCHEMA.get(dialect)
    if default is None:
        allowed = set(allowed) | {"public"}  # unqualified names are the engine's own business; qualified ones still checked
        default = "public"
    sql = drop_source_databases(sql, allowed=allowed, dialect=dialect)
    check_schemas(sql, database=database, allowed=allowed, dialect=dialect, default_schema=default)
    return sql


def _run(connector: Any, sql: str, *, kind: str, timeout_s: float | None) -> pd.DataFrame:
    sql = check_schema_allowlist(connector, sql)
    log_chat_sql(connector, sql, kind=kind)
    max_rows = chat_sql_max_rows()
    if timeout_s is None:
        timeout_s = get_sql_query_timeout_seconds()

    # Looked up on the class: a connector *type* that implements the guarded
    # path (PostgreSQL) always uses it; a mock's auto-attribute does not count.
    if callable(getattr(type(connector), "execute_read_only", None)):
        from auto_ontology.harness.sql_guard import MAX_PLAN_COST  # noqa: PLC0415

        # the agent wrote this SQL: a query the planner estimates too heavy is refused before it runs
        df, truncated = connector.execute_read_only(sql, timeout_s=timeout_s, max_rows=max_rows, max_cost=MAX_PLAN_COST)
    else:
        sql = check_read_only_structure(sql, getattr(connector, "dialect", "") or "")
        if getattr(connector, "supports_statement_timeout", False):
            df = connector.execute(sql, timeout_s=timeout_s)
        else:
            df = connector.execute(sql)
        truncated = isinstance(df, pd.DataFrame) and len(df) > max_rows
        if truncated:
            df = df.head(max_rows).copy()
    if truncated:
        logger.warning(
            "[%s] %s result truncated to %d rows",
            getattr(connector, "database_name", None) or "unknown",
            kind,
            len(df),
        )
    return _mark(df, truncated, max_rows)


__all__ = [
    "GatewayRefused",
    "UnsafeSql",
    "set_harness_turn",
    "chat_sql_max_rows",
    "execute_chat_sql",
    "log_chat_sql",
    "truncate_sql",
]
