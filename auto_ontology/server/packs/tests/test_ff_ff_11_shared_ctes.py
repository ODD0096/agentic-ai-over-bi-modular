"""FF-FF-11: a tile gets only the shared CTEs it reads (directly or through another kept CTE), so a large binding does
not push its SQL over the guard's 20,000-character limit; an unread CTE changes nothing."""

from __future__ import annotations

from auto_ontology.server.packs.dashboards import _ctes, _used, with_shared

SHARED = ("a AS (SELECT 1 AS x), b AS NOT MATERIALIZED (SELECT x FROM a WHERE y = 'it''s, (here)'), "
          "-- a note\n c AS (SELECT 2), big AS (SELECT 3)")


def test_split_respects_quotes_parentheses_and_comments() -> None:
    assert [n for n, _ in _ctes(SHARED)] == ["a", "b", "c", "big"]


def test_only_what_the_statement_reads_transitively() -> None:
    kept = _used(SHARED, "SELECT * FROM b")
    assert "a AS" in kept and "b AS" in kept and "big AS" not in kept and "c AS" not in kept


def test_a_statement_that_reads_no_cte_gets_none() -> None:
    assert with_shared({"with": SHARED}, "SELECT 5") == "SELECT 5"


def test_an_unsplittable_shared_sql_is_kept_whole() -> None:
    odd = "a AS (SELECT 1"
    assert _used(odd, "SELECT * FROM a") == odd
