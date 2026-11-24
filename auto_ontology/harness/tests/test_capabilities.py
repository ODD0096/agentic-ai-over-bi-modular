"""data.sql_read and ontology.search (spec P1; S-1, S-2, O-1, O-2a)."""

from __future__ import annotations

import time
import uuid

import psycopg
import pytest

from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.sql_guard import (
    UnsafeSql,
    check_read_only,
    execute_read_only,
)
from auto_ontology.harness.tests.helpers import BANK, ENERGY, chat_ctx, ctx

# --------------------------------------------------------------------------- the guard (S-1)

ALLOWED = [
    "select region, sum(amount) as total from sales group by region order by total desc",
    "with m as (select date_trunc('month', booked_at) as month, sum(amount) as amount from sales group by 1) select * from m",
    "select cost_centre, round(avg(amount)::numeric, 2) from sales where booked_at >= date '2026-01-01' group by 1",
    "select a.x from a join b on a.id = b.id union all select 1",
    "select count(*) filter (where amount > 0), percentile_cont(0.5) within group (order by amount) from sales",
]

REFUSED = [
    "insert into sales values (1)",
    "update sales set amount = 0",
    "delete from sales",
    "select 1; delete from sales",
    "drop table sales",
    "select * into sales_copy from sales",
    "select * from sales for update",
    "select * from sales for share",
    "select * from sales for key share",
    "with d as (delete from sales returning *) select * from d",
    "select pg_sleep(10)",
    "select set_config('search_path', 'evil', false)",
    "select set_config('default_transaction_read_only', 'off', false)",
    "select current_setting('data_directory')",
    "select pg_advisory_lock(42)",
    "select nextval('sales_id_seq')",
    "select setval('sales_id_seq', 1)",
    "select pg_terminate_backend(123)",
    "select pg_cancel_backend(123)",
    "select pg_reload_conf()",
    "select pg_create_logical_replication_slot('s', 'pgoutput')",
    "select pg_notify('c', 'x')",
    "select pg_ls_dir('.')",
    "select lo_import('/etc/passwd')",
    "select query_to_xml('delete from sales', true, true, '')",
    "select * from pg_catalog.pg_authid",
    "select * from pg_stat_activity",
    "select * from information_schema.tables",
    "select dblink_exec('dbname=x', 'drop table y')",
    "select my_volatile_function()",
    "copy sales to '/tmp/x'",
    "set role postgres",
    "begin",
    "",
]


@pytest.mark.parametrize("sql", ALLOWED)
def test_guard_allows_plain_reads(sql: str) -> None:
    out = check_read_only(sql)
    # what will run is the checked tree regenerated, and it checks again identically
    assert out and check_read_only(out) == out


# Loop B review P0-1: text the parser saw as a comment or a string must never become executable.
SMUGGLED = [
    "SELECT 1 AS a /* /* */ , pg_advisory_lock(1) AS x, (SELECT string_agg(query, chr(10)) FROM pg_stat_activity) AS q, "
    "(SELECT rolpassword FROM pg_authid LIMIT 1) AS h -- */",
    "SELECT 'x' AS p, '--' AS r,\n' AS z, pg_advisory_lock(42)::text AS y, (SELECT count(*) FROM pg_stat_activity) AS n, "
    "'\n AS s, '--' AS q",
    "SELECT 1 /* ) AS harness_query; DROP TABLE x; SELECT ( */",
]


def _live_calls(sql: str) -> set[str]:
    """Function and table names that are code (not string literals) in *sql*."""
    import sqlglot
    from sqlglot import exp

    tree = sqlglot.parse_one(sql, read="postgres")
    names = {
        (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()
        for f in tree.find_all(exp.Func)
    }
    return names | {t.name.lower() for t in tree.find_all(exp.Table)}


@pytest.mark.parametrize("sql", SMUGGLED)
def test_comment_and_string_tricks_never_execute(sql: str) -> None:
    try:
        out = check_read_only(sql)
    except UnsafeSql:
        return
    live = _live_calls(out)
    assert not {n for n in live if n.startswith("pg_")}, out
    assert ";" not in out.replace("';'", "")


def test_smuggled_text_stays_a_string_in_postgres(warehouse) -> None:  # noqa: ANN001
    from psycopg_pool import ConnectionPool

    _, shared = warehouse
    # a pool of this test's own, whose server processes are known: only their advisory locks count (the running app
    # may hold advisory locks of its own on the same server)
    pids: set[int] = set()
    pool = ConnectionPool(
        shared.conninfo,
        kwargs={"autocommit": True},
        min_size=1,
        max_size=2,
        open=True,
        configure=lambda conn: pids.add(conn.info.backend_pid),
    )
    try:
        for sql in SMUGGLED:
            try:
                out = check_read_only(sql)
            except UnsafeSql:
                continue
            execute_read_only(pool, out, timeout_s=5, max_rows=5)
        assert pids
        with psycopg.connect(
            pool.conninfo
        ) as conn:  # no advisory lock was taken by any of them
            held = conn.execute(
                "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = ANY(%s)",
                (sorted(pids),),
            ).fetchone()[0]
    finally:
        pool.close()
    assert held == 0


@pytest.mark.parametrize(
    "sql",
    [
        "select 1259::regclass",
        "select cast(10 as regrole)",
        "select user",
        "select current_role",
        "select current_catalog",
        "select current_user",
        "select session_user",
        "select cast(1 as pg_catalog.regclass)",
        "select 1::pg_catalog.regrole",
        'select x::"pg_catalog"."regnamespace" from t',
    ],
)
def test_identity_and_oid_probes_denied(sql: str) -> None:
    with pytest.raises(UnsafeSql):
        check_read_only(sql)


def test_quoted_user_column_is_allowed() -> None:
    assert check_read_only('select "user" from logins')


@pytest.mark.parametrize("sql", REFUSED)
def test_sql_write_denied(sql: str) -> None:
    with pytest.raises(UnsafeSql):
        check_read_only(sql)


def test_refusal_is_typed_through_the_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        caps, "pool_for", lambda db: pytest.fail("must not reach the database")
    )
    gw = caps.register_all(Gateway())
    r = gw.invoke(chat_ctx(gw), "data.sql_read", {"sql": "select pg_sleep(30)"})
    assert r.status == "denied" and r.output is None


# --------------------------------------------------------------------------- execution on real Postgres (S-1, S-2)


@pytest.fixture
def warehouse(pg_dsn: str):  # noqa: ANN201
    from psycopg_pool import ConnectionPool

    schema = f"harness_wh_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"CREATE SCHEMA {schema}; CREATE TABLE {schema}.sales (id serial, region text, amount numeric(12,2))"
        )
        conn.execute(
            f"INSERT INTO {schema}.sales (region, amount) VALUES ('North', 100.50), ('North', 20), ('Coast', 7.25)"
        )
        conn.execute(
            f"CREATE FUNCTION {schema}.bump() RETURNS int LANGUAGE sql AS "
            f"$$ INSERT INTO {schema}.sales (region, amount) VALUES ('X', 1) RETURNING 1 $$"
        )
    pool = ConnectionPool(
        pg_dsn, kwargs={"autocommit": True}, min_size=1, max_size=2, open=True
    )
    try:
        yield schema, pool
    finally:
        pool.close()
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_read_only_transaction_blocks_writes_even_past_the_guard(warehouse) -> None:  # noqa: ANN001
    schema, pool = warehouse
    # a writing function called from a plain SELECT: the guard refuses it, and the transaction would too
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        execute_read_only(pool, f"SELECT {schema}.bump()", timeout_s=5, max_rows=10)
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        execute_read_only(
            pool, f"SELECT nextval('{schema}.sales_id_seq')", timeout_s=5, max_rows=10
        )
    cols, rows, _ = execute_read_only(
        pool, f"SELECT count(*) AS n FROM {schema}.sales", timeout_s=5, max_rows=10
    )
    assert rows[0][0] == 3


def test_total_time_is_capped_across_fetches(warehouse) -> None:  # noqa: ANN001
    from auto_ontology.harness.sql_guard import QueryTimeout

    _, pool = warehouse
    # every row costs a few ms, so each 50-row FETCH stays under the timeout while the whole query would not
    sql = check_read_only(
        "select g, (select count(*) from generate_series(1, 60000 + g * 0)) as c from generate_series(1, 501) as g"
    )
    t0 = time.perf_counter()
    with pytest.raises((QueryTimeout, psycopg.errors.QueryCanceled)):
        execute_read_only(pool, sql, timeout_s=0.5, max_rows=500)
    assert time.perf_counter() - t0 < 3.0


def test_oversized_row_is_refused_inside_postgres(warehouse) -> None:  # noqa: ANN001
    from auto_ontology.harness.sql_guard import ResultTooLarge

    _, pool = warehouse
    with pytest.raises(ResultTooLarge):
        execute_read_only(
            pool,
            check_read_only("select repeat('x', 1000000) as big"),
            timeout_s=5,
            max_rows=10,
        )


def test_result_byte_budget_truncates(
    warehouse, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    from auto_ontology.harness import sql_guard

    _, pool = warehouse
    monkeypatch.setattr(sql_guard, "MAX_RESULT_BYTES", 10_000)
    cols, rows, truncated = execute_read_only(
        pool,
        check_read_only(
            "select g, repeat('y', 1000) as pad from generate_series(1, 400) as g"
        ),
        timeout_s=5,
        max_rows=500,
    )
    assert truncated and 5 <= len(rows) < 20


def test_server_side_statement_timeout(warehouse) -> None:  # noqa: ANN001
    _, pool = warehouse
    with pytest.raises(psycopg.errors.QueryCanceled):
        execute_read_only(pool, "SELECT pg_sleep(3)", timeout_s=0.3, max_rows=1)


def test_session_settings_do_not_leak_to_the_pool(warehouse) -> None:  # noqa: ANN001
    _, pool = warehouse
    execute_read_only(
        pool, "SELECT set_config('search_path', 'evil', false)", timeout_s=5, max_rows=1
    )
    with pool.connection() as conn:
        assert "evil" not in conn.execute("SHOW search_path").fetchone()[0]
        assert (
            conn.execute("SHOW transaction_read_only").fetchone()[0] == "off"
        )  # read-only did not stick either


def test_sql_read_uses_server_tenant_and_reports_evidence(
    warehouse, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    schema, pool = warehouse
    asked: list[str] = []
    monkeypatch.setattr(caps, "pool_for", lambda db: (asked.append(db), pool)[1])
    monkeypatch.setattr(caps, "data_version", lambda db: "2026-11-08 10:00")
    gw = caps.register_all(Gateway())
    r = gw.invoke(
        chat_ctx(gw, BANK, message="what is the total amount per region"),
        "data.sql_read",
        {
            "sql": f"select region, sum(amount) as total from {schema}.sales group by region order by region",
            "purpose": "revenue by region",
        },
    )
    assert r.status == "completed", r.error
    assert set(asked) == {
        "bank_wh"
    }  # only the caller's own warehouse, never a body field
    assert r.output["rows"] == [
        {"region": "Coast", "total": 7.25},
        {"region": "North", "total": 120.5},
    ]
    ref = r.evidence_refs[0]
    assert (ref.kind, ref.source, ref.version) == (
        "query_result",
        "bank_wh",
        "2026-11-08 10:00",
    )
    assert ref.ref.startswith("sql:") and "select" not in ref.model_dump_json().lower()


def test_tenant_schema_error_is_explained(
    warehouse, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    schema, pool = warehouse
    monkeypatch.setattr(caps, "pool_for", lambda db: pool)
    gw = caps.register_all(Gateway())
    r = gw.invoke(
        chat_ctx(gw),
        "data.sql_read",
        {"sql": f"select no_such_column from {schema}.sales"},
    )
    assert r.status == "failed" and "no_such_column" in (r.error or "")


def test_platform_database_is_never_a_warehouse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from auto_ontology.harness.gateway import CapabilityError

    monkeypatch.setenv("POSTGRES_DATABASE", "auto_ontology")
    for db in ("auto_ontology", "platform_store", "ECL_NARRATOR"):
        with pytest.raises(CapabilityError):
            caps._pool_for(db)  # noqa: SLF001


def test_model_sql_needs_the_warehouse_read_only_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review, 19 Nov 2026: without AO_WAREHOUSE_RO_DSN_<DB> the owner login was used; now sql_read is refused."""
    from auto_ontology.harness.gateway import CapabilityError

    monkeypatch.delenv("AO_WAREHOUSE_RO_DSN_SOME_TENANT_WH", raising=False)
    with pytest.raises(CapabilityError, match="no read-only login") as err:
        caps._pool_for("some_tenant_wh")  # noqa: SLF001
    assert err.value.status == "not_configured"


def test_sql_read_row_cap(warehouse, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    _, pool = warehouse
    monkeypatch.setattr(caps, "pool_for", lambda db: pool)
    monkeypatch.setattr(caps, "MAX_ROWS", 5)
    gw = caps.register_all(Gateway())
    r = gw.invoke(
        chat_ctx(gw),
        "data.sql_read",
        {"sql": "select g from generate_series(1, 50) as g"},
    )
    assert (
        r.status == "completed"
        and r.output["row_count"] == 5
        and r.output["truncated"] is True
    )


# --------------------------------------------------------------------------- ontology.search (O-1, O-2a)


def test_ontology_search_always_pins_database(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str | None] = []

    def fake_search(
        retriever,
        entity,
        label_filter=None,
        per_label_k=10,
        database_name=None,
        schema_name=None,
    ):  # noqa: ANN001, ANN202
        calls.append(database_name)
        return [
            {
                "id": f"{database_name}-1",
                "label": "Term",
                "name": "EBITDA",
                "database_name": database_name,
                "score": 0.2,
                "text": "EBITDA",
            },
            {
                "id": "leak",
                "label": "Term",
                "name": "Other",
                "database_name": "bank_wh",
                "score": 0.01,
                "text": "other tenant",
            },
        ]

    monkeypatch.setattr(caps, "semantic_retriever", lambda: object())
    monkeypatch.setattr(caps, "search_semantic_index", fake_search)
    gw = caps.register_all(Gateway())
    r = gw.invoke(ctx(ENERGY), "ontology.search", {"query": "ebitda margin"})
    assert r.status == "completed"
    assert calls == ["energy_wh", "energy_src"] and None not in calls
    assert {h["database_name"] for h in r.output["hits"]} == {"energy_wh", "energy_src"}
    assert all(h["id"] != "leak" for h in r.output["hits"])


def _one_term(retriever, entity, label_filter=None, per_label_k=10, database_name=None, schema_name=None):  # noqa: ANN001, ANN202
    return [{"id": f"{database_name}-t", "label": "Term", "name": "Capital Expenditure Plan",
             "database_name": database_name, "score": 0.3, "text": "Capex by entity and month"}]


def test_a_definition_says_which_warehouse_table_to_read(monkeypatch: pytest.MonkeyPatch) -> None:
    # D29 of the Chief of Staff test, 19 Nov 2026: the term named no table, so the agent had to guess it
    seen: list[str] = []

    def tables(hits, warehouse):  # noqa: ANN001, ANN202
        seen.append(warehouse)
        return {h.id: ["capex.capex_monthly: actual_usd_m, budget_usd_m"] for h in hits if h.label == "Term"}

    monkeypatch.setattr(caps, "semantic_retriever", lambda: object())
    monkeypatch.setattr(caps, "search_semantic_index", _one_term)
    monkeypatch.setattr(caps, "warehouse_tables_of", tables)
    r = caps.register_all(Gateway()).invoke(ctx(ENERGY), "ontology.search", {"query": "capex actual"})
    assert r.status == "completed" and seen == [ENERGY.catalog_database]
    assert all(h["tables"] == ["capex.capex_monthly: actual_usd_m, budget_usd_m"] for h in r.output["hits"])


def test_definitions_come_back_when_their_tables_cannot_be_read(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(hits, warehouse):  # noqa: ANN001, ANN202
        raise RuntimeError("catalogue store down")

    monkeypatch.setattr(caps, "semantic_retriever", lambda: object())
    monkeypatch.setattr(caps, "search_semantic_index", _one_term)
    monkeypatch.setattr(caps, "warehouse_tables_of", broken)
    r = caps.register_all(Gateway()).invoke(ctx(ENERGY), "ontology.search", {"query": "capex actual"})
    assert r.status == "completed" and r.output["hits"] and all(h["tables"] == [] for h in r.output["hits"])


def test_ontology_error_is_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(caps, "semantic_retriever", lambda: object())

    def broken(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise ConnectionError("embedding endpoint down")

    monkeypatch.setattr(caps, "search_semantic_index", broken)
    r = caps.register_all(Gateway()).invoke(
        ctx(), "ontology.search", {"query": "ebitda"}
    )
    assert r.status == "failed" and r.output is None


def test_knowledge_capabilities_not_configured_when_flag_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FRONTIER_HARNESS_RAG_ENABLED", raising=False)
    gw = caps.register_all(Gateway())
    assert (
        gw.invoke(ctx(), "knowledge.search", {"query": "depreciation"}).status
        == "not_configured"
    )
    assert (
        gw.invoke(ctx(), "knowledge.fetch_evidence", {"chunk_id": "0" * 32}).status
        == "not_configured"
    )


def test_report_deck_is_a_propose_capability_only_where_propose_is_enabled():
    """report.deck asks for a deck (Opus 5.5 by default, 10 slides): registered only on a gateway that allows propose,
    with authority propose, so a repeated call needs the same idempotency key and never makes a second deck."""
    assert caps.register_all(Gateway()).get("report.deck") is None
    spec = caps.register_all(Gateway(allow_propose=True)).get("report.deck")
    assert spec is not None
    assert spec.authority == "propose"
    inp = caps.ReportDeckIn(dashboards=["executive"])
    assert (inp.engine, inp.slides) == ("opus", 10)
    with pytest.raises(ValueError):
        caps.ReportDeckIn(dashboards=["executive"], slides=16)
