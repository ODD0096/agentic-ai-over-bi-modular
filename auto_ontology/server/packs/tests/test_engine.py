"""The shared dashboard engine's rules: periods (also against month-end snapshots), profile conditions, shared SQL
and tokens. No database needed."""

from datetime import date

from auto_ontology.server.packs import dashboards as D


def test_snapshot_periods_compare_with_month_quarter_and_year_ends() -> None:
    asof = date(2026, 11, 30)
    assert D.windows(asof, "mom", "snapshot")["prev_end"] == date(2026, 10, 31)
    assert D.windows(asof, "3m", "snapshot")["prev_end"] == date(2026, 8, 31)
    assert D.windows(asof, "qtd", "snapshot")["prev_end"] == date(2026, 9, 30)
    assert D.windows(asof, "ytd", "snapshot")["prev_end"] == date(2025, 12, 31)
    # a flow pack's year to date is the same span last year
    assert D.windows(asof, "ytd")["prev_end"] == date(2025, 11, 30)


def test_profile_conditions() -> None:
    commercial, government = {"entity_type": "commercial"}, {"entity_type": "government"}
    ebitda = {"when": {"entity_type": ["commercial"]}}
    assert D.applies(ebitda, commercial) and not D.applies(ebitda, government)
    assert D.applies({}, government)


def test_pack_periods_and_default() -> None:
    pack = {"periods": [{"value": "mom", "label": "MoM"}, "qtd", "nonsense"], "default_period": "qtd"}
    assert [p["value"] for p in D.pack_periods(pack)] == ["mom", "qtd"]
    assert D.default_period(pack) == "qtd" and D.default_period({}) == "quarter"


def test_shared_sql_goes_in_front_of_each_tile() -> None:
    pack = {"with": "d AS (SELECT 1 AS x)"}
    assert D.with_shared(pack, "SELECT x FROM d") == "WITH d AS (SELECT 1 AS x)\nSELECT x FROM d"
    assert D.with_shared(pack, "WITH e AS (SELECT x FROM d) SELECT * FROM e").startswith("WITH d AS (SELECT 1 AS x),\ne AS")
    assert D.with_shared(pack, "WITH e AS (SELECT 2) SELECT * FROM e") == "WITH e AS (SELECT 2) SELECT * FROM e"  # unread
    assert D.with_shared({}, "SELECT 1") == "SELECT 1"


def test_tokens_are_filled_with_validated_values_only() -> None:
    sql = D.render("WHERE r = :region AND d <= :cur_end AND s >= :stage3_high AND x = ':region'",
                   {"region": "O'Neil", "cur_end": date(2026, 1, 31), "stage3_high": 0.05})
    assert "r = 'O''Neil'" in sql and "DATE '2026-01-31'" in sql and "s >= 0.05" in sql
