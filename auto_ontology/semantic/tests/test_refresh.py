# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""A compiled table follows its columns: added ones get an attribute, dropped ones lose it."""

from __future__ import annotations

import os
import uuid
from unittest.mock import patch

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import select  # noqa: E402

from auto_ontology.dal import schema as s  # noqa: E402
from auto_ontology.dal.session import store  # noqa: E402
from auto_ontology.semantic import refresh as r  # noqa: E402
from auto_ontology.semantic.constants import SEMANTIC_SOURCE  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def require_schema():
    if not os.environ.get("POSTGRES_USER"):
        pytest.skip("POSTGRES_* not set")
    try:
        store().query_read("SELECT compiled_columns FROM catalog_table LIMIT 1")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"auto_ontology schema unavailable (alembic upgrade head): {exc}")


def _add(table, **values) -> str:
    return store().query_write(table.insert().values(**values).returning(table.c.id))[0]["id"]


class FakeEmbedder:
    def __init__(self) -> None:
        self.embedded: list[str] = []
        self.deleted: list[str] = []
        self.vdb = self

    def delete_by_id(self, node_id: str) -> int:
        self.deleted.append(node_id)
        return 1

    def embed_term(self, term, attrs) -> int:
        self.embedded.append(term["name"])
        return 1


@pytest.fixture
def world():
    prefix = f"t-{uuid.uuid4().hex[:8]}"
    db = _add(s.catalog_database, name=prefix)
    schema = _add(s.catalog_schema, database_id=db, name="shop")
    customers = _add(s.catalog_table, schema_id=schema, name="customers")
    orders = _add(s.catalog_table, schema_id=schema, name="orders")
    cols = {
        "customers.customer_id": _add(s.catalog_column, table_id=customers, name="customer_id", ordinal_position=1),
        "orders.order_id": _add(s.catalog_column, table_id=orders, name="order_id", ordinal_position=1),
        "orders.total": _add(s.catalog_column, table_id=orders, name="total", ordinal_position=2),
    }
    term = _add(s.term, name=f"{prefix}-Order", source=SEMANTIC_SOURCE)
    store().query_write(s.table__term.insert().values(table_id=orders, term_id=term))
    for col in ("order_id", "total"):
        attr = _add(
            s.column_attribute, name=col, source_column=col, term_name=f"{prefix}-Order",
            table_id=orders, source=SEMANTIC_SOURCE,
        )
        store().query_write(s.column__has_attribute.insert().values(column_id=cols[f"orders.{col}"], attribute_id=attr))
        store().query_write(s.column_attribute__term.insert().values(attribute_id=attr, term_id=term))

    yield {"db": prefix, "orders": orders, "customers": customers, "term": term, "cols": cols}

    store().query_write(s.column_attribute.delete().where(s.column_attribute.c.table_id == orders))
    store().query_write(s.term.delete().where(s.term.c.id == term))
    store().query_write(s.catalog_database.delete().where(s.catalog_database.c.id == db))


def _baseline(table_id: str):
    return store().query_read(
        select(s.catalog_table.c.compiled_columns).where(s.catalog_table.c.id == table_id)
    )[0]["compiled_columns"]


def _attributes(table_id: str) -> dict[str, bool]:
    return {
        row["source_column"]: row["certified"]
        for row in store().query_read(
            select(s.column_attribute.c.source_column, s.column_attribute.c.certified).where(
                s.column_attribute.c.table_id == table_id
            )
        )
    }


def _refresh(db: str, embedder: FakeEmbedder) -> int:
    # The description is the only model call; the test has no model.
    with patch("auto_ontology.semantic.deterministic._generate_column_descriptions", return_value={}):
        return r.refresh_changed_tables(db, embedder=embedder)


def test_first_pass_records_a_baseline_and_changes_nothing(world) -> None:
    embedder = FakeEmbedder()
    assert _refresh(world["db"], embedder) == 0
    assert _baseline(world["orders"]) == ["order_id", "total"]
    # A table without a Term is compilation's work, not this pass's.
    assert _baseline(world["customers"]) is None
    assert embedder.embedded == [] and set(_attributes(world["orders"])) == {"order_id", "total"}


def test_an_added_column_gets_an_attribute_on_the_tables_term(world) -> None:
    embedder = FakeEmbedder()
    _refresh(world["db"], embedder)
    _add(s.catalog_column, table_id=world["orders"], name="net_amount", ordinal_position=3)

    assert _refresh(world["db"], embedder) == 1
    assert set(_attributes(world["orders"])) == {"order_id", "total", "net_amount"}
    names = store().query_read(
        select(s.column_attribute.c.name).where(s.column_attribute.c.source_column == "net_amount",
                                                s.column_attribute.c.table_id == world["orders"])
    )
    assert names[0]["name"] == "Net Amount"
    assert embedder.embedded == [f"{world['db']}-Order"]
    assert _baseline(world["orders"]) == ["net_amount", "order_id", "total"]
    # Settled: the next pass finds nothing to do.
    assert _refresh(world["db"], embedder) == 0


def test_an_added_foreign_key_column_is_not_described(world) -> None:
    _refresh(world["db"], FakeEmbedder())
    fk = _add(s.catalog_column, table_id=world["orders"], name="customer_id", ordinal_position=3)
    store().query_write(s.column__foreign_key.insert().values(
        source_column_id=fk, target_column_id=world["cols"]["customers.customer_id"]))

    assert _refresh(world["db"], FakeEmbedder()) == 0
    assert "customer_id" not in _attributes(world["orders"])
    assert "customer_id" in _baseline(world["orders"])


def test_a_dropped_column_loses_its_attribute_unless_certified(world) -> None:
    embedder = FakeEmbedder()
    _add(s.catalog_column, table_id=world["orders"], name="status", ordinal_position=3)
    attr = _add(s.column_attribute, name="status", source_column="status", term_name=f"{world['db']}-Order",
                table_id=world["orders"], source=SEMANTIC_SOURCE, certified=True)
    store().query_write(s.column_attribute__term.insert().values(attribute_id=attr, term_id=world["term"]))
    _refresh(world["db"], embedder)

    for col in ("total", "status"):
        store().query_write(s.catalog_column.delete().where(
            s.catalog_column.c.table_id == world["orders"], s.catalog_column.c.name == col))

    assert _refresh(world["db"], embedder) == 1
    # total went with its column; the certified status attribute is a person's to remove.
    assert _attributes(world["orders"]) == {"order_id": False, "status": True}
    assert len(embedder.deleted) == 1
    assert _baseline(world["orders"]) == ["order_id"]
