"""Pure rules of your own dashboards: the read-only guard for AI-written tiles, tile validation, mapping and order.
No database and no model are needed."""

from __future__ import annotations

import pytest

from auto_ontology.server.packs import custom, tenantdb

KNOWN = {
    "well_ops.production_daily",
    "erp_finance.revenue_allocation_monthly",
    "well_ops.field",
}


def test_guard_accepts_one_select_on_known_tables() -> None:
    sql, used = custom.ai_guard(
        "SELECT f.field_name AS label, sum(p.oil_bbl) AS value FROM well_ops.production_daily p "
        "JOIN well_ops.field f USING (field_id) WHERE p.prod_date BETWEEN :cur_start AND :cur_end "
        "AND (:division = 'all' OR f.division_id = :division) GROUP BY 1;",
        KNOWN,
    )
    assert used == ["well_ops.field", "well_ops.production_daily"]
    assert not sql.endswith(";")


def test_guard_accepts_with_and_casts() -> None:
    sql, used = custom.ai_guard(
        "WITH m AS (SELECT date_trunc('month', prod_date)::date AS x, sum(oil_bbl) AS value "
        "FROM well_ops.production_daily WHERE prod_date >= :trend_start GROUP BY 1) SELECT x, value FROM m ORDER BY x",
        KNOWN,
    )
    assert used == ["well_ops.production_daily"]


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM well_ops.field",
        "UPDATE well_ops.field SET field_name = 'x'",
        "SELECT 1 FROM well_ops.field; DROP TABLE well_ops.field",
        "SELECT * INTO well_ops.copy FROM well_ops.field",
        "SELECT * FROM well_ops.field FOR UPDATE",
        "SELECT pg_sleep(10) FROM well_ops.field",
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT * FROM information_schema.tables",
        "SELECT set_config('x', 'y', false) FROM well_ops.field",
        "SELECT current_setting('server_version') FROM well_ops.field",
        "SELECT * FROM dblink('host=x', 'select 1') AS t(a int)",
        "CREATE TABLE x AS SELECT * FROM well_ops.field",
        "EXPLAIN ANALYZE SELECT * FROM well_ops.field",
        "SELECT 1",
        "",
    ],
)
def test_guard_refuses_writes_system_catalogs_and_tableless(sql: str) -> None:
    with pytest.raises(ValueError):
        custom.ai_guard(sql, KNOWN)


def test_guard_refuses_tables_outside_the_catalog() -> None:
    with pytest.raises(ValueError, match="Not a table of your organisation"):
        custom.ai_guard("SELECT * FROM public.loan_accounts", KNOWN)
    with pytest.raises(ValueError, match="Not a table of your organisation"):
        custom.ai_guard(
            "SELECT * FROM well_ops.field f JOIN other_tenant.secrets s ON true", KNOWN
        )


def test_guard_refuses_unknown_tokens_but_not_casts_or_strings() -> None:
    with pytest.raises(ValueError, match="Unknown token"):
        custom.ai_guard(
            "SELECT * FROM well_ops.field WHERE division_id = :region", KNOWN
        )
    custom.ai_guard(
        "SELECT field_name || ':region' AS label, 1::int AS value FROM well_ops.field",
        KNOWN,
    )
    custom.ai_guard(
        "SELECT * FROM well_ops.field WHERE division_id = :region", KNOWN, ("region",)
    )


def test_guard_keyword_inside_a_string_is_harmless() -> None:
    custom.ai_guard(
        "SELECT 'delete into update' AS label, count(*) AS value FROM well_ops.field",
        KNOWN,
    )


def test_tenantdb_guard_strips_comments_and_one_semicolon() -> None:
    assert tenantdb.guard("-- note\nSELECT 1 /* x */ ;") == "SELECT 1"
    with pytest.raises(ValueError):
        tenantdb.guard("SELECT 1; SELECT 2")


def test_validate_spec_requires_the_columns_of_its_type() -> None:
    ok = custom.validate_spec(
        {
            "type": "bars",
            "format": "money",
            "title": " Margin  by field ",
            "mapping": {"label": "field", "value": "m", "prev": None},
        }
    )
    assert (
        ok["mapping"] == {"label": "field", "value": "m"}
        and ok["title"] == "Margin by field"
    )
    with pytest.raises(ValueError, match="needs"):
        custom.validate_spec({"type": "line", "mapping": {"value": "v"}})
    with pytest.raises(ValueError, match="does not use"):
        custom.validate_spec(
            {"type": "pareto", "mapping": {"label": "a", "value": "b", "x": "c"}}
        )
    with pytest.raises(ValueError, match="Unknown tile type"):
        custom.validate_spec({"type": "waterfall", "mapping": {}})
    with pytest.raises(ValueError, match="format"):
        custom.validate_spec({"type": "table", "format": "euros", "mapping": {}})
    with pytest.raises(ValueError, match="one result column"):
        custom.validate_spec(
            {"type": "kpis", "mapping": {"label": "a; drop", "value": "b"}}
        )


def test_apply_mapping_renames_only() -> None:
    spec = custom.validate_spec(
        {"type": "line", "title": "Oil", "mapping": {"x": "month", "value": "bbl"}}
    )
    rows = custom.apply_mapping(
        spec,
        [{"month": "2026-01-01", "bbl": 10.5}, {"month": "2026-02-01", "bbl": 11.0}],
    )
    assert rows == [
        {"x": "2026-01-01", "value": 10.5, "series": "Oil"},
        {"x": "2026-02-01", "value": 11.0, "series": "Oil"},
    ]
    kp = custom.validate_spec(
        {
            "type": "kpis",
            "format": "money",
            "better": "down",
            "mapping": {"label": "l", "value": "v", "prev": "p"},
        }
    )
    out = custom.apply_mapping(kp, [{"l": "Cost", "v": 3, "p": 2}])
    assert (
        out[0]["value"] == 3
        and out[0]["prev"] == 2
        and out[0]["format"] == "money"
        and out[0]["better"] == "down"
    )
    with pytest.raises(ValueError, match="no column"):
        custom.apply_mapping(spec, [{"m": 1}])
    table = custom.validate_spec({"type": "table", "mapping": {}})
    assert (
        len(custom.apply_mapping(table, [{"a": i} for i in range(custom.ROW_CAP + 50)]))
        == custom.ROW_CAP
    )


def test_limited_wraps_a_cap() -> None:
    assert custom.limited("SELECT 1").endswith(f"LIMIT {custom.ROW_CAP}")
    assert tenantdb.guard(custom.limited("SELECT 1 AS a FROM well_ops.field"))


def test_titles() -> None:
    assert custom.clean_title("  My   board ") == "My board"
    with pytest.raises(ValueError):
        custom.clean_title("   ")
    with pytest.raises(ValueError):
        custom.clean_title("x" * (custom.TITLE_MAX + 1))


def test_reorder_must_name_every_tile_once() -> None:
    tiles = [{"key": "a"}, {"key": "b"}, {"key": "c"}]
    assert [t["key"] for t in custom.reorder(tiles, ["c", "a", "b"])] == ["c", "a", "b"]
    for bad in (["a", "b"], ["a", "b", "b"], ["a", "b", "c", "d"]):
        with pytest.raises(ValueError):
            custom.reorder(tiles, bad)


def test_guard_reads_extract_from_a_column_not_a_table() -> None:
    _, used = custom.ai_guard(
        "SELECT extract(year FROM p.prod_date) AS label, sum(p.oil_bbl) AS value "
        "FROM well_ops.production_daily p GROUP BY 1",
        KNOWN,
    )
    assert used == ["well_ops.production_daily"]
