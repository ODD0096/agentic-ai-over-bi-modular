# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Reads and writes behind the semantic refresh of tables whose columns changed.

Compilation only visits tables without a Term (``fetch_all_tables_without_term``),
so a table compiled once is never looked at again. ``catalog_table.compiled_columns``
records the column names a table had when its Term was last written, and
``auto_ontology.semantic.refresh`` compares it with the catalog on every pass.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select, update

from auto_ontology.dal import schema as s
from auto_ontology.dal.session import store, write_transaction
from auto_ontology.semantic.constants import SEMANTIC_SOURCE


def fetch_compiled_tables(database_name: str) -> list[dict[str, Any]]:
    """Every table of *database_name* that has a Term.

    Each row is ``{id, name, compiled_columns, columns, term_ids}``: the stored
    baseline (``None`` when none was recorded yet), the column names the catalog
    holds now, and the ids of the Terms the table represents, in name order.
    """
    tables = store().query_read(
        select(
            s.catalog_table.c.id,
            s.catalog_table.c.name,
            s.catalog_table.c.compiled_columns,
        )
        .select_from(
            s.catalog_table.join(
                s.catalog_schema, s.catalog_table.c.schema_id == s.catalog_schema.c.id
            ).join(
                s.catalog_database,
                s.catalog_schema.c.database_id == s.catalog_database.c.id,
            )
        )
        .where(
            s.catalog_database.c.name == database_name,
            select(s.table__term.c.term_id)
            .where(s.table__term.c.table_id == s.catalog_table.c.id)
            .exists(),
        )
        .order_by(s.catalog_table.c.name)
    )
    if not tables:
        return []
    ids = [t["id"] for t in tables]

    columns: dict[str, list[str]] = {i: [] for i in ids}
    for r in store().query_read(
        select(s.catalog_column.c.table_id, s.catalog_column.c.name)
        .where(s.catalog_column.c.table_id.in_(ids))
        .order_by(s.catalog_column.c.ordinal_position, s.catalog_column.c.name)
    ):
        columns[r["table_id"]].append(r["name"])

    terms: dict[str, list[str]] = {i: [] for i in ids}
    for r in store().query_read(
        select(s.table__term.c.table_id, s.term.c.id)
        .select_from(s.table__term.join(s.term, s.term.c.id == s.table__term.c.term_id))
        .where(s.table__term.c.table_id.in_(ids))
        .order_by(s.term.c.name)
    ):
        terms[r["table_id"]].append(r["id"])

    return [
        {
            "id": t["id"],
            "name": t["name"],
            "compiled_columns": t["compiled_columns"],
            "columns": columns[t["id"]],
            "term_ids": terms[t["id"]],
        }
        for t in tables
    ]


def set_compiled_columns(table_id: str, column_names: list[str]) -> None:
    """Record *column_names* as the table's compiled baseline."""
    store().query_write(
        update(s.catalog_table)
        .where(s.catalog_table.c.id == table_id)
        .values(compiled_columns=sorted(column_names))
    )


def fetch_term_name(term_id: str) -> str | None:
    """The persisted name of a Term, which ``merge_column_attribute`` matches on."""
    rows = store().query_read(select(s.term.c.name).where(s.term.c.id == term_id))
    return rows[0]["name"] if rows else None


def fetch_linked_columns(table_id: str) -> set[str]:
    """Columns of the table already carrying a ColumnAttribute or a semantic FK.

    Compilation gives every non-FK column an attribute and links FK columns to
    the attribute they reference, so a column with neither was not there when
    the table was compiled.
    """
    has_attribute = (
        select(s.column__has_attribute.c.column_id)
        .where(s.column__has_attribute.c.column_id == s.catalog_column.c.id)
        .exists()
    )
    semantic_fk = (
        select(s.column__semantic_fk.c.column_id)
        .where(s.column__semantic_fk.c.column_id == s.catalog_column.c.id)
        .exists()
    )
    return {
        r["name"]
        for r in store().query_read(
            select(s.catalog_column.c.name).where(
                s.catalog_column.c.table_id == table_id, has_attribute | semantic_fk
            )
        )
    }


def delete_orphaned_column_attributes(
    table_id: str, removed_columns: list[str]
) -> tuple[list[str], int]:
    """Delete the compiled attributes of columns that left the table.

    Only attributes compilation wrote (``source = 'semantic'``), that no column
    holds any more, and that no person certified. A certified attribute is a
    human decision and is left for that person to remove. Returns the deleted
    ids, for the caller to drop their embeddings, and the number kept because
    they are certified.
    """
    if not removed_columns:
        return [], 0
    orphaned = (
        s.column_attribute.c.table_id == table_id,
        s.column_attribute.c.source == SEMANTIC_SOURCE,
        s.column_attribute.c.source_column.in_(removed_columns),
        ~select(s.column__has_attribute.c.attribute_id)
        .where(s.column__has_attribute.c.attribute_id == s.column_attribute.c.id)
        .exists(),
    )
    with write_transaction():
        kept = store().query_read(
            select(func.count().label("n"))
            .select_from(s.column_attribute)
            .where(*orphaned, s.column_attribute.c.certified.is_(True))
        )[0]["n"]
        deleted = store().query_write(
            delete(s.column_attribute)
            .where(*orphaned, s.column_attribute.c.certified.is_(False))
            .returning(s.column_attribute.c.id)
        )
    return [r["id"] for r in deleted], int(kept)
