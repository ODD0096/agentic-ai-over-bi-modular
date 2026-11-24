"""FF-PF-10 (PF-P1-08): a forecast says what it covers, and a chosen entity or segment really filters its source."""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from auto_ontology.server.predict import dataset

COLS = {"s.t": {"columns": {"d": {"type": "date"}, "v": {"type": "numeric"}, "field": {"type": "text"}}}}
BASE: dict[str, Any] = {"kind": "forecast", "table": "s.t", "date_column": "d", "measure_column": "v", "aggregation": "sum"}


@pytest.fixture(autouse=True)
def catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dataset, "catalog_columns", lambda _db: COLS)


def test_an_entity_column_without_a_choice_is_refused() -> None:
    with pytest.raises(ValueError, match="what this forecast covers"):
        dataset.check_target("db", {**BASE, "entity_column": "field"})


def test_a_scope_needs_a_real_column_and_a_value() -> None:
    with pytest.raises(ValueError, match="Unknown scope column"):
        dataset.check_target("db", {**BASE, "scope": {"column": "nope", "value": "A"}})
    with pytest.raises(ValueError, match="needs the value"):
        dataset.check_target("db", {**BASE, "scope": {"column": "field", "value": " "}})


def test_a_target_without_scope_is_unchanged_and_says_it_is_the_whole_table() -> None:
    out = dataset.check_target("db", BASE)
    assert "scope" not in out and dataset.scope_label(out) == "the whole source table"


def test_two_fields_give_two_different_series(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [("A", 10.0), ("B", 90.0)]

    def query(_db: str, sql: str, **_: Any) -> list[dict[str, Any]]:
        keep = [v for f, v in rows if f"= '{f}'" in sql] or [v for _, v in rows]
        return [{"d": pd.Timestamp("2026-01-01"), "v": sum(keep), "n": len(keep)}]

    monkeypatch.setattr(dataset.tenantdb, "query", query)
    def one(t: dict[str, Any]) -> float:
        return dataset.series("db", t)[0]["value"].iloc[0]

    assert one({**BASE, "scope": {"column": "field", "value": "A"}}) == 10.0
    assert one({**BASE, "scope": {"column": "field", "value": "B"}}) == 90.0
    assert one(BASE) == 100.0


def test_a_quote_in_a_value_stays_one_literal() -> None:
    sql = dataset._scope_sql({"scope": {"column": "field", "value": "x' OR '1'='1"}})
    assert sql == """ AND "field" = 'x'' OR ''1''=''1'"""


@pytest.mark.parametrize("value", ["x -- y", "a;b", "A/*x*/B", "a\nb"])
def test_a_value_the_query_guard_would_change_is_refused(value: str) -> None:
    with pytest.raises(ValueError, match="cannot be used"):
        dataset.check_target("db", {**BASE, "scope": {"column": "field", "value": value}})


def test_the_data_chain_compares_a_scoped_forecast_with_the_same_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.predict import chain

    seen: list[str] = []

    def query(_db: str, sql: str, **_: Any) -> list[dict[str, Any]]:
        seen.append(sql)
        return [{"period": "2026-01-01", "value": 10.0}]

    monkeypatch.setattr(chain.tenantdb, "query", query)
    chain._source_values("db", {**BASE, "scope": {"column": "field", "value": "A"}})
    assert """AND "field" = 'A'""" in seen[0]
