"""S-4: chat SQL and ``data.sql_read`` read only the warehouse's catalogued schemas."""

from __future__ import annotations

import pandas as pd
import pytest

from auto_ontology.harness.sql_guard import UnsafeSql, check_schemas, referenced_tables
from auto_ontology.retrieval.text_to_sql import chat_sql

ALLOWED = frozenset({"erp_finance", "public"})


@pytest.fixture(autouse=True)
def _allowlist_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AO_SQL_SCHEMA_ALLOWLIST", "1")


@pytest.mark.parametrize(
    "sql",
    [
        "select sum(amount) from erp_finance.gl_journal",
        "select * from gl_journal",  # unqualified: public
        "with j as (select * from erp_finance.gl_journal) select count(*) from j",  # a CTE name is not a table
        "select * from generate_series(1, 3)",  # a table function reads no table
        'select * from "ERP_FINANCE".gl_journal',
    ],
)
def test_catalogued_schemas_are_readable(sql: str) -> None:
    check_schemas(sql, database="corvane_erp_finance", allowed=ALLOWED)


@pytest.mark.parametrize(
    "sql, why",
    [
        ("select * from hr_private.salaries", "hr_private"),
        ("select * from erp_finance.gl_journal j join hr_private.salaries s on true", "hr_private"),
        ("select * from (select * from hr_private.salaries) x", "hr_private"),
        ("select (select max(x) from audit.log) from erp_finance.gl_journal", "audit"),
        ("select * from other_db.erp_finance.gl_journal", "another database"),
    ],
)
def test_other_schemas_are_refused(sql: str, why: str) -> None:
    with pytest.raises(UnsafeSql, match=why):
        check_schemas(sql, database="corvane_erp_finance", allowed=ALLOWED)


def test_no_catalog_means_nothing_runs() -> None:
    with pytest.raises(UnsafeSql, match="no catalogued schemas"):
        check_schemas("select 1 from erp_finance.t", database="x", allowed=frozenset())


def test_unqualified_tables_follow_the_default_schema() -> None:
    with pytest.raises(UnsafeSql, match="schema public"):
        check_schemas("select * from t", database="x", allowed={"erp_finance"})
    check_schemas("select * from t", database="x", allowed={"main"}, dialect="duckdb", default_schema="main")


def test_referenced_tables_lists_only_stored_tables() -> None:
    refs = referenced_tables("with a as (select * from s.t) select * from a join u on true")
    assert sorted(refs) == [("", "", "u"), ("", "s", "t")]


class _Connector:
    dialect = "duckdb"
    supports_statement_timeout = False

    def __init__(self, database: str) -> None:
        self.database_name = database
        self.ran: list[str] = []

    def execute(self, sql: str) -> pd.DataFrame:
        self.ran.append(sql)
        return pd.DataFrame({"n": [1]})


def test_chat_sql_refuses_a_schema_outside_the_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.packs import tenantdb

    monkeypatch.setattr(tenantdb, "catalogued_schemas", lambda db: frozenset({"main", "sales"}))
    con = _Connector("wh")
    assert list(chat_sql.execute_chat_sql(con, "select count(*) as n from sales.orders")["n"]) == [1]
    with pytest.raises(UnsafeSql, match="secret"):
        chat_sql.execute_chat_sql(con, "select * from secret.payroll")
    assert con.ran == ["select count(*) as n from sales.orders"]


def test_an_unreadable_catalog_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.packs import tenantdb

    def down(db: str) -> frozenset[str]:
        raise ConnectionError("catalog down")

    monkeypatch.setattr(tenantdb, "catalogued_schemas", down)
    with pytest.raises(UnsafeSql, match="could not be read"):
        chat_sql.execute_chat_sql(_Connector("wh"), "select 1 from sales.orders")


def test_the_live_catalog_of_a_demo_warehouse(pg_dsn: str) -> None:  # noqa: ARG001 — needs the catalog database
    """Against the real catalog: Corvane's finance warehouse is catalogued, and its own schemas pass."""
    from auto_ontology.server.packs import tenantdb

    try:
        allowed = tenantdb.catalogued_schemas("corvane_erp_finance")
    except Exception:  # noqa: BLE001
        pytest.skip("catalog not reachable here")
    if not allowed:
        pytest.skip("corvane_erp_finance is not catalogued here")
    schema = sorted(allowed)[0]
    check_schemas(f"select 1 from {schema}.anything", database="corvane_erp_finance", allowed=allowed)
    with pytest.raises(UnsafeSql):
        check_schemas("select 1 from not_a_catalogued_schema.t", database="corvane_erp_finance", allowed=allowed)


def test_data_sql_read_refuses_before_touching_the_warehouse(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.harness import capabilities
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.tests.helpers import chat_ctx
    from auto_ontology.server.packs import tenantdb

    monkeypatch.setattr(tenantdb, "catalogued_schemas", lambda db: frozenset({"sales"}))
    monkeypatch.setattr(capabilities, "pool_for", lambda db: pytest.fail("the warehouse was reached"))
    gw = capabilities.register_all(Gateway())
    r = gw.invoke(chat_ctx(gw), "data.sql_read", {"sql": "select * from payroll.salaries"})
    assert r.status == "denied" and "payroll" in (r.error or "")


# The catalogue names tables after their source database; the warehouse holds the schema itself (browser check,
# 19 Nov 2026: "corvane_erp_finance.erp_fin.budget_code is in another database" for a table the warehouse has).
WAREHOUSE = frozenset({"erp_fin", "proc", "fpa_series"})


@pytest.mark.parametrize(
    "sql, expected",
    [
        ("select * from corvane_erp_finance.erp_fin.budget_code", "erp_fin.budget_code"),
        (
            "select count(*) from corvane_procurement.proc.commitment_document d "
            "join corvane_erp_finance.erp_fin.budget_code b on true",
            "proc.commitment_document",
        ),
        ("select * from corvane_energy_group.fpa_series.ebitda_up_monthly", "fpa_series.ebitda_up_monthly"),
    ],
)
def test_source_database_names_read_the_warehouse_copy(sql: str, expected: str) -> None:
    from auto_ontology.harness.sql_guard import drop_source_databases

    out = drop_source_databases(sql, allowed=WAREHOUSE)
    assert expected in out and "corvane_" not in out
    check_schemas(out, database="corvane_energy_group", allowed=WAREHOUSE)


def test_a_schema_the_warehouse_does_not_hold_stays_refused() -> None:
    from auto_ontology.harness.sql_guard import drop_source_databases

    sql = "select * from other_db.hr_private.salaries"
    assert drop_source_databases(sql, allowed=WAREHOUSE) == sql
    with pytest.raises(UnsafeSql, match="another database"):
        check_schemas(sql, database="corvane_energy_group", allowed=WAREHOUSE)


def test_plain_names_are_left_as_written() -> None:
    from auto_ontology.harness.sql_guard import drop_source_databases

    sql = "select sum(x) from erp_fin.budget_code"
    assert drop_source_databases(sql, allowed=WAREHOUSE) is sql
