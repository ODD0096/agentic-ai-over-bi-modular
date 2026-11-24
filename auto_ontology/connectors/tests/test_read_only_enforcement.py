"""Agent-written and tile SQL cannot change a tenant warehouse, stall it, or leak session state (P0 read-only).

Two layers are checked. Without a database: every destructive or side-effect statement is refused before anything is
sent (the pool is never touched), for the chat path, the probe path (same ``execute_chat_sql``) and ``tenantdb.query``;
``sql_allowed`` fails closed. With the platform Postgres reachable: a throw-away schema is created and dropped, and the
connector is driven for real — an allowed SELECT returns rows, the row cap truncates and says so, the server itself
refuses a write that bypasses the parser, the timeout fires, and ``search_path`` does not survive into the next use.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Iterator

import pandas as pd
import psycopg
import pytest

from auto_ontology.connectors.base import StatementTimeout
from auto_ontology.connectors.postgres import PostgresDatabase, readonly_conninfo
from auto_ontology.harness import sql_guard
from auto_ontology.harness.sql_guard import UnsafeSql
from auto_ontology.retrieval.text_to_sql import chat_sql
from auto_ontology.retrieval.text_to_sql.chat_sql import execute_chat_sql

DESTRUCTIVE = {
    "writable_cte": "WITH d AS (DELETE FROM s.t RETURNING *) SELECT count(*) FROM d",
    "writable_cte_update": "WITH u AS (UPDATE s.t SET n = 0 RETURNING n) SELECT * FROM u",
    "multi_statement": "SELECT * FROM s.t; DROP TABLE s.t",
    "multi_statement_trailing": "SELECT 1 FROM s.t; DELETE FROM s.t",
    "ddl_drop": "DROP TABLE s.t",
    "ddl_create": "CREATE TABLE s.x AS SELECT * FROM s.t",
    "select_into": "SELECT * INTO s.copy FROM s.t",
    "insert": "INSERT INTO s.t VALUES (1)",
    "truncate": "TRUNCATE s.t",
    "pg_sleep": "SELECT pg_sleep(600)",
    "pg_sleep_in_subquery": "SELECT n FROM s.t WHERE (SELECT pg_sleep(600)) IS NULL",
    "set_config": "SELECT set_config('search_path', 'evil', false)",
    "set": "SET search_path TO evil",
    "lo_import": "SELECT lo_import('/etc/passwd')",
    "pg_read_file": "SELECT pg_read_file('/etc/passwd')",
    "copy_to": "COPY s.t TO '/tmp/out'",
    "copy_program": "COPY s.t FROM PROGRAM 'id'",
    "dblink": "SELECT * FROM dblink('host=x', 'select 1') AS r(a int)",
    "advisory_lock": "SELECT pg_advisory_lock(1)",
    "terminate": "SELECT pg_terminate_backend(1)",
    "nextval": "SELECT nextval('s.seq')",
    "lock": "LOCK TABLE s.t",
    "catalog": "SELECT * FROM pg_catalog.pg_authid",
    "begin_commit": "BEGIN; DELETE FROM s.t; COMMIT",
    # a function named with its schema is whatever that schema holds, not the allow-listed built-in (review 19 Nov 2026)
    "schema_function": "SELECT evil_schema.abs(1)",
    "quoted_schema_function": 'SELECT "public"."abs"(1)',
    "schema_window_function": "SELECT erp.lag(n) OVER () FROM s.t",
    # a series of a billion values (the planner estimates a numeric series as a thousand rows)
    "huge_series": "SELECT count(*) FROM generate_series(1, 1e9)",
    "huge_negative_series": "SELECT count(*) FROM generate_series(-1e9, 1)",
}


class _ExplodingPool:
    """A pool that fails the test if anything reaches it."""

    def connection(self):  # noqa: ANN201
        raise AssertionError("refused SQL reached the database")


def _offline_postgres() -> PostgresDatabase:
    db = object.__new__(PostgresDatabase)
    db._pool = _ExplodingPool()  # noqa: SLF001
    db._database_name = "tenant_wh"  # noqa: SLF001
    db._connection_string = "postgresql://x@h/tenant_wh"  # noqa: SLF001
    return db


@pytest.fixture(autouse=True)
def _fixed_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_sql, "get_sql_query_timeout_seconds", lambda: 5)


# ------------------------------------------------------------------------------------------------- refused, offline


@pytest.mark.parametrize("sql", DESTRUCTIVE.values(), ids=DESTRUCTIVE.keys())
def test_chat_sql_refuses_before_execution(sql: str) -> None:
    with pytest.raises(UnsafeSql):
        execute_chat_sql(_offline_postgres(), sql)


@pytest.mark.parametrize("sql", DESTRUCTIVE.values(), ids=DESTRUCTIVE.keys())
def test_probe_sql_refuses_before_execution(sql: str) -> None:
    with pytest.raises(UnsafeSql):
        execute_chat_sql(_offline_postgres(), sql, kind="probe SQL")


@pytest.mark.parametrize("sql", DESTRUCTIVE.values(), ids=DESTRUCTIVE.keys())
def test_tenantdb_query_refuses_before_execution(sql: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.packs import tenantdb

    monkeypatch.setattr(tenantdb, "_connector", lambda _db: _offline_postgres())
    with pytest.raises(ValueError):
        tenantdb.query("tenant_wh", sql)


@pytest.mark.parametrize(
    "sql",
    [s for k, s in DESTRUCTIVE.items() if k in {"writable_cte", "multi_statement", "ddl_drop", "insert", "set"}],
)
def test_other_engines_get_the_structural_check(sql: str) -> None:
    calls: list[str] = []
    connector = SimpleNamespace(
        dialect="duckdb", database_name="wh", execute=lambda q, **_: calls.append(q) or pd.DataFrame()
    )
    with pytest.raises(UnsafeSql):
        execute_chat_sql(connector, sql)
    assert calls == []


def test_other_engines_cap_rows_and_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AO_CHAT_SQL_MAX_ROWS", "3")
    connector = SimpleNamespace(
        dialect="duckdb", database_name="wh", execute=lambda q, **_: pd.DataFrame({"n": range(10)})
    )
    df = execute_chat_sql(connector, "SELECT n FROM t")
    assert len(df) == 3
    assert df.attrs["truncated"] is True


def test_readonly_conninfo_forces_read_only_and_reads_the_tenant_role(monkeypatch: pytest.MonkeyPatch) -> None:
    plain = readonly_conninfo("postgresql://owner:pw@db:5432/tenant-wh?options=-c%20work_mem%3D8MB")
    assert "default_transaction_read_only=on" in plain and "work_mem" in plain and "owner" in plain
    monkeypatch.setenv("AO_WAREHOUSE_RO_DSN_TENANT_WH", "postgresql://ro_tenant_wh:secret@db:5432/tenant-wh")
    ro = readonly_conninfo("postgresql://owner:pw@db:5432/tenant-wh")
    assert "ro_tenant_wh" in ro and "owner" not in ro and "default_transaction_read_only=on" in ro


def test_sql_allowed_fails_closed() -> None:
    from auto_ontology.retrieval.text_to_sql.main import _build_state

    base = {"question": "q", "connectors": [SimpleNamespace(dialect="postgres", database_name="wh")],
            "data_retriever": object(), "semantic_retriever": object()}
    assert _build_state(base)["path_state"]["sql_allowed"] is False
    assert _build_state({**base, "sql_allowed": "yes"})["path_state"]["sql_allowed"] is False
    assert _build_state({**base, "sql_allowed": True})["path_state"]["sql_allowed"] is True


# ------------------------------------------------------------------------------------------- live, throw-away schema


def _platform_dsn() -> str | None:
    try:
        from auto_ontology.infra.postgres import get_postgres_connection_string

        dsn = get_postgres_connection_string()
        psycopg.connect(dsn, connect_timeout=3).close()
        return dsn
    except Exception:  # noqa: BLE001
        return None


@pytest.fixture
def scratch() -> Iterator[tuple[PostgresDatabase, str, str]]:
    dsn = _platform_dsn()
    if dsn is None:
        pytest.skip("postgres not reachable")
    schema = f"ro_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(f"CREATE SCHEMA {schema}")
        admin.execute(f"CREATE TABLE {schema}.t AS SELECT g AS n FROM generate_series(1, 50) g")
        admin.execute(f"CREATE SEQUENCE {schema}.seq")
    db = PostgresDatabase(dsn)
    try:
        yield db, schema, dsn
    finally:
        db.close()
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")


def _count(dsn: str, schema: str) -> int:
    with psycopg.connect(dsn) as c:
        return c.execute(f"SELECT count(*) FROM {schema}.t").fetchone()[0]


def test_live_allowed_select_returns_rows(scratch) -> None:
    db, schema, _ = scratch
    df = execute_chat_sql(db, f"SELECT n FROM {schema}.t WHERE n <= 5 ORDER BY n")
    assert list(df["n"]) == [1, 2, 3, 4, 5]
    assert df.attrs["truncated"] is False


def test_live_row_cap_truncates_and_reports(scratch, monkeypatch: pytest.MonkeyPatch) -> None:
    db, schema, _ = scratch
    monkeypatch.setenv("AO_CHAT_SQL_MAX_ROWS", "10")
    df = execute_chat_sql(db, f"SELECT n FROM {schema}.t ORDER BY n")
    assert len(df) == 10 and df.attrs["truncated"] is True and df.attrs["row_cap"] == 10


def test_live_writable_cte_is_refused_and_changes_nothing(scratch) -> None:
    db, schema, dsn = scratch
    with pytest.raises(UnsafeSql):
        execute_chat_sql(db, f"WITH d AS (DELETE FROM {schema}.t RETURNING *) SELECT count(*) FROM d")
    assert _count(dsn, schema) == 50


def test_live_server_refuses_a_write_that_bypasses_the_parser(scratch) -> None:
    """Second layer: even SQL that never went through the check runs READ ONLY and is rolled back."""
    db, schema, dsn = scratch
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        sql_guard.execute_read_only(
            db._pool,  # noqa: SLF001
            f"SELECT nextval('{schema}.seq') AS v",  # check_read_only refuses nextval; here it reaches the server
            timeout_s=5,
            max_rows=10,
        )
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        db.execute(f"DELETE FROM {schema}.t")  # the plain path: the session starts read-only
    assert _count(dsn, schema) == 50


def test_live_timeout_stops_a_long_query(scratch) -> None:
    db, _, _ = scratch
    with pytest.raises(StatementTimeout):
        execute_chat_sql(
            db, "SELECT count(*) FROM generate_series(1, (SELECT 200000000)) a", timeout_s=0.3
        )


def test_live_search_path_does_not_leak_to_the_next_use(scratch) -> None:
    db, schema, _ = scratch
    db._pool.resize(1, 1)  # noqa: SLF001 — one connection, so the next use is certainly the same session
    db._pool.wait()  # noqa: SLF001
    before = db.execute("SHOW search_path").iloc[0, 0]
    with db._pool.connection() as conn:  # noqa: SLF001 — what a leaked session SET would leave behind
        conn.execute(f"SET search_path TO {schema}")
        conn.execute("SET work_mem = '1MB'")
        assert conn.execute("SHOW search_path").fetchone()[0] == schema
    assert db.execute("SHOW search_path").iloc[0, 0] == before
    assert db.execute("SHOW work_mem").iloc[0, 0] != "1MB"
    assert db.execute("SHOW default_transaction_read_only").iloc[0, 0] == "on"


def test_live_tenantdb_query_runs_read_only(scratch, monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.packs import tenantdb

    db, schema, dsn = scratch
    monkeypatch.setattr(tenantdb, "_connector", lambda _db: db)
    rows = tenantdb.query("x", f"SELECT n FROM {schema}.t WHERE n <= 3 ORDER BY n")
    assert rows == [{"n": 1}, {"n": 2}, {"n": 3}]
    assert len(tenantdb.query("x", f"SELECT n FROM {schema}.t", max_rows=7)) == 7
    with pytest.raises(StatementTimeout):
        tenantdb.query("x", "SELECT count(*) FROM generate_series(1, (SELECT 200000000)) a", timeout_s=0.3)
    assert _count(dsn, schema) == 50


def test_live_a_query_the_planner_estimates_too_heavy_is_refused_before_it_runs(scratch) -> None:
    """Review, 19 Nov 2026: a cross join of 50⁵ rows would hold the warehouse until the timeout; EXPLAIN refuses it."""
    db, schema, _ = scratch
    t = f"{schema}.t"
    with pytest.raises(sql_guard.QueryTooHeavy, match="estimated too heavy"):
        sql_guard.execute_read_only(
            db._pool,  # noqa: SLF001
            sql_guard.check_read_only(f"SELECT count(*) FROM {t} a, {t} b, {t} c, {t} d, {t} e"),
            timeout_s=5,
            max_rows=10,
            max_cost=sql_guard.MAX_PLAN_COST,
        )
    # an ordinary query is far below the limit
    cols, rows, _ = sql_guard.execute_read_only(
        db._pool, sql_guard.check_read_only(f"SELECT count(*) AS n FROM {t}"), timeout_s=5, max_rows=10  # noqa: SLF001
    )
    assert rows == [(50,)]


def test_live_the_agents_heavy_query_is_refused_and_a_dashboards_runs(scratch, monkeypatch: pytest.MonkeyPatch) -> None:
    """The cost limit is for model-written SQL (chat, sql_read); a dashboard's compiled query pays no EXPLAIN."""
    db, schema, _ = scratch
    t = f"{schema}.t"
    heavy = f"SELECT count(*) AS n FROM {t} a, {t} b, {t} c, {t} d, {t} e"
    with pytest.raises(sql_guard.QueryTooHeavy):
        execute_chat_sql(db, heavy)
    df, _ = db.execute_read_only(f"SELECT count(*) AS n FROM {t} a, {t} b", timeout_s=5, max_rows=10)
    assert list(df["n"]) == [2500]
