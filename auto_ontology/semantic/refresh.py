# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Keep compiled tables current when their columns change.

``compile_semantic_layer`` only works from the tables with no Term yet, so a
table that gained or lost columns after it was compiled kept the attributes it
had on day one. This pass runs after it on every compilation:

* a table with no baseline (``compiled_columns`` is null) records its current
  columns and changes nothing else -- so the first pass after this was added,
  and every freshly compiled table, costs no model call;
* a column that appeared gets a ColumnAttribute on the table's first Term,
  built the way compilation builds one (``column_attribute_specs``, which asks
  the model for a description) with its name made readable as the label, unless it
  is a declared foreign key, which compilation links instead of describing;
* an attribute whose column disappeared is deleted with its embedding, unless
  someone certified it.

The Term itself is never renamed or re-described here: that would collide with
names other tables own and overwrite descriptions people curated. A Term that
needs a fresh look is rebuilt with the semantic reset.
"""

from __future__ import annotations

from collections import defaultdict
import logging
from typing import Any

from auto_ontology.dal.attributes import merge_column_attribute
from auto_ontology.dal.compiled_columns import (
    delete_orphaned_column_attributes,
    fetch_compiled_tables,
    fetch_linked_columns,
    fetch_term_name,
    set_compiled_columns,
)
from auto_ontology.dal.datasources import fetch_table_context
from auto_ontology.dal.terms import fetch_terms_and_attributes_for_table
from auto_ontology.semantic.cancellation import is_cancelled
from auto_ontology.semantic.deterministic import (
    column_attribute_specs,
    fk_source_columns,
    to_term_name,
)

logger = logging.getLogger(__name__)


def refresh_changed_tables(database_name: str, *, embedder: Any = None) -> int:
    """Bring every compiled table of *database_name* in line with its columns.

    Returns the number of tables whose attributes changed.
    """
    changed = 0
    for table in fetch_compiled_tables(database_name):
        if is_cancelled():
            break
        current = table["columns"]
        baseline = table["compiled_columns"]
        if baseline is None:
            set_compiled_columns(table["id"], current)
            continue
        added = [c for c in current if c not in set(baseline)]
        removed = [c for c in baseline if c not in set(current)]
        if not added and not removed:
            continue
        try:
            if _refresh_table(table, added, removed, embedder):
                changed += 1
            set_compiled_columns(table["id"], current)
        except Exception:
            # Left without a new baseline, so the next pass tries again.
            logger.exception("[%s] semantic refresh failed", table["name"])
    return changed


def _refresh_table(
    table: dict[str, Any], added: list[str], removed: list[str], embedder: Any
) -> bool:
    name = table["name"]
    deleted_ids, kept = delete_orphaned_column_attributes(table["id"], removed)
    if embedder is not None:
        for attribute_id in deleted_ids:
            embedder.vdb.delete_by_id(attribute_id)
    if kept:
        logger.info(
            "[%s] %d certified attribute(s) kept although their column is gone",
            name,
            kept,
        )

    written = 0
    term_name = fetch_term_name(table["term_ids"][0]) if table["term_ids"] else None
    if added and term_name:
        ctx = fetch_table_context(table["id"])
        skip = fk_source_columns(ctx.get("fks") or []) | fetch_linked_columns(table["id"])
        new_columns = [
            c for c in ctx.get("columns") or [] if c["name"] in added and c["name"] not in skip
        ]
        specs = column_attribute_specs(new_columns, ctx.get("fks") or []) if new_columns else []
        for spec in specs:
            if merge_column_attribute(
                term_name=term_name,
                table_id=table["id"],
                source_column=spec.source_column,
                # Compilation has the model choose the label; one new column does
                # not warrant that call, so it gets the readable form of its name.
                attr_name=spec.display_name or to_term_name(spec.source_column),
                datatype=spec.datatype,
                description=spec.description,
            ):
                written += 1

    if written and embedder is not None:
        terms, attrs = fetch_terms_and_attributes_for_table(table["id"])
        attrs_by_term: dict[str, list[dict]] = defaultdict(list)
        for attr in attrs:
            if attr.get("term_name"):
                attrs_by_term[attr["term_name"]].append(attr)
        for term in terms:
            embedder.embed_term(term, attrs_by_term.get(term["name"], []))

    logger.info(
        "[%s] columns changed (+%d / -%d): %d attribute(s) added, %d removed",
        name,
        len(added),
        len(removed),
        written,
        len(deleted_ids),
    )
    return bool(written or deleted_ids)
