# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Bounded, read-only catalog tools used by the information metadata agent."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import func, select

from auto_ontology.dal import schema as s
from auto_ontology.dal.datasources import (
    count_columns_for_table,
    fetch_columns_for_table,
    fetch_databases,
    fetch_join_neighbors,
    fetch_parent_table_id_for_column,
    fetch_schemas_for_database,
    fetch_table_by_id,
    fetch_table_context,
    fetch_tables_for_schema,
    find_column_id_by_table_and_name,
    find_table_id_by_name,
)
from auto_ontology.dal.exploration import (
    fetch_column_attribute_exploration_details,
    fetch_column_exploration_details,
    fetch_sql_attribute_exploration_details,
)
from auto_ontology.dal.sql_attributes import (
    fetch_sql_attributes_by_term_id,
    find_attr_by_name,
    get_full_sql_attribute_by_id,
)
from auto_ontology.dal.terms import (
    count_terms,
    fetch_all_terms,
    fetch_column_attributes_by_term_id,
    fetch_terms_and_attributes_for_table,
    get_full_term_by_id,
)
from auto_ontology.dal.session import store
from auto_ontology.retrieval.data_access.semantic_search import search_semantic_index
from auto_ontology.semantic.constants import (
    LABEL_COLUMN_ATTRIBUTE,
    LABEL_SQL_ATTRIBUTE,
    LABEL_TERM,
    REL_SEMANTIC_FK,
)
from auto_ontology.catalog.constants import Labels

MAX_DATASETS = 25
MAX_SCHEMAS = 25
MAX_TABLES = 50
MAX_COLUMNS = 100
MAX_CONNECTIONS = 50
MAX_ATTRIBUTE_COLUMNS = 50
MAX_TERMS = 50
MAX_TERM_ATTRIBUTES = 100
MAX_SEMANTIC_SEARCH_RESULTS = 10
SEMANTIC_SEARCH_LABELS = frozenset(
    {
        LABEL_TERM,
        LABEL_COLUMN_ATTRIBUTE,
        LABEL_SQL_ATTRIBUTE,
        Labels.CUSTOM_ANALYSIS,
    }
)


class InformationToolName(StrEnum):
    """Tools exposed to the information agent."""

    LIST_DATABASES = "list_databases"
    LIST_SCHEMAS = "list_schemas"
    LIST_TABLES = "list_tables"
    LIST_COLUMNS = "list_columns"
    GET_DATASET = "get_dataset"
    GET_TABLE = "get_table"
    GET_COLUMN = "get_column"
    GET_TABLE_SEMANTIC_FKS = "get_table_semantic_fks"
    GET_TERM = "get_term"
    GET_COLUMN_ATTRIBUTE = "get_column_attribute"
    GET_SQL_ATTRIBUTE = "get_sql_attribute"
    LIST_TERMS = "list_terms"
    SEARCH_SEMANTIC_LAYER = "search_semantic_layer"


def _safe(value: Any) -> Any:
    """Convert DAL values to JSON-serializable primitives."""
    if isinstance(value, dict):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_safe(item) for item in value]
    if isinstance(value, (UUID, date, datetime)):
        return str(value)
    return value


def _ok(data: Any, *, truncated: bool = False) -> dict[str, Any]:
    return {"ok": True, "data": _safe(data), "truncated": truncated}


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def _match_record(
    records: list[dict[str, Any]], identifier: str
) -> list[dict[str, Any]]:
    needle = identifier.strip().casefold()
    return [
        record
        for record in records
        if needle
        in {
            str(record.get("id") or "").casefold(),
            str(record.get("name") or "").casefold(),
        }
    ]


def _resolve_table(
    *,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
) -> tuple[str | None, dict[str, Any] | None]:
    if table_id:
        table = fetch_table_by_id(table_id)
        if not table:
            return None, _error("not_found", f"Table id {table_id!r} was not found.")
        return table_id, None
    if not table_name:
        return None, _error("invalid_arguments", "Provide table_id or table_name.")
    resolved = find_table_id_by_name(table_name, database_name=database_name)
    if resolved:
        return resolved, None
    scope = f" in dataset {database_name!r}" if database_name else ""
    return None, _error(
        "not_found_or_ambiguous",
        f"Table {table_name!r}{scope} was not found or is ambiguous.",
    )


def list_databases(**_: Any) -> dict[str, Any]:
    """Return the bounded root of the lazy catalog tree."""
    databases = fetch_databases()
    return _ok(
        {
            "databases": databases[:MAX_DATASETS],
            "total": len(databases),
            "limit": MAX_DATASETS,
        },
        truncated=len(databases) > MAX_DATASETS,
    )


def list_schemas(
    *,
    database_id: str | None = None,
    dataset_id: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return schemas directly beneath one database."""
    resolved_id = database_id or dataset_id
    if not resolved_id:
        return _error("invalid_arguments", "Provide database_id.")
    result = fetch_schemas_for_database(resolved_id)
    if result is None:
        return _error(
            "not_found",
            f"Database id {resolved_id!r} was not found or has no schemas.",
        )
    schemas = list(result.get("schemas") or [])
    return _ok(
        {
            "database_id": resolved_id,
            "schemas": schemas[:MAX_SCHEMAS],
            "total": int(result.get("schemas_count") or len(schemas)),
            "limit": MAX_SCHEMAS,
        },
        truncated=len(schemas) > MAX_SCHEMAS,
    )


def list_tables(
    *,
    schema_id: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return tables directly beneath one schema."""
    if not schema_id:
        return _error("invalid_arguments", "Provide schema_id.")
    tables = fetch_tables_for_schema(schema_id, database_name=database_name)
    return _ok(
        {
            "schema_id": schema_id,
            "tables": tables[:MAX_TABLES],
            "total": len(tables),
            "limit": MAX_TABLES,
        },
        truncated=len(tables) > MAX_TABLES,
    )


def list_columns(
    *,
    table_id: str | None = None,
    skip: int = 0,
    limit: int = MAX_COLUMNS,
    **_: Any,
) -> dict[str, Any]:
    """Return one bounded page of columns directly beneath a table."""
    if not table_id:
        return _error("invalid_arguments", "Provide table_id.")
    bounded_skip = max(int(skip), 0)
    bounded_limit = min(max(int(limit), 1), MAX_COLUMNS)
    result = fetch_columns_for_table(
        table_id,
        skip=bounded_skip,
        limit=bounded_limit,
    )
    if result is None:
        return _error("not_found", f"Table id {table_id!r} was not found.")
    total = count_columns_for_table(table_id)
    columns = list(result.get("columns") or [])
    return _ok(
        {
            **result,
            "total": total,
            "skip": bounded_skip,
            "limit": bounded_limit,
        },
        truncated=bounded_skip + len(columns) < total,
    )


def get_dataset(
    *,
    dataset_id: str | None = None,
    dataset_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return one dataset and a bounded hierarchy of its schemas and tables."""
    identifier = dataset_id or dataset_name
    if not identifier:
        return _error("invalid_arguments", "Provide dataset_id or dataset_name.")

    databases = fetch_databases()
    matches = _match_record(databases, identifier)
    if not matches:
        return _error("not_found", f"Dataset {identifier!r} was not found.")
    if len(matches) > 1:
        return _error("ambiguous", f"Dataset {identifier!r} is ambiguous.")

    database = matches[0]
    schemas_result = fetch_schemas_for_database(str(database["id"])) or {}
    schemas = (
        list(schemas_result.get("schemas") or [])
        if isinstance(schemas_result, dict)
        else list(schemas_result)
    )
    schema_payload: list[dict[str, Any]] = []
    table_count = 0
    truncated = len(schemas) > MAX_SCHEMAS
    for schema in schemas[:MAX_SCHEMAS]:
        tables = fetch_tables_for_schema(
            str(schema["id"]), database_name=str(database.get("name") or "")
        )
        remaining = max(0, MAX_TABLES - table_count)
        shown_tables = tables[:remaining]
        table_count += len(shown_tables)
        schema_payload.append({**schema, "tables": shown_tables})
        if len(tables) > remaining:
            truncated = True
        if table_count >= MAX_TABLES:
            if len(schema_payload) < len(schemas):
                truncated = True
            break

    return _ok(
        {
            "dataset": database,
            "schemas": schema_payload,
            "limits": {"schemas": MAX_SCHEMAS, "tables": MAX_TABLES},
        },
        truncated=truncated,
    )


def get_table(
    *,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return catalog, semantic, column, and connection metadata for one table."""
    resolved, error = _resolve_table(
        table_id=table_id, table_name=table_name, database_name=database_name
    )
    if error:
        return error
    assert resolved is not None

    table = fetch_table_by_id(resolved)
    table_columns = fetch_columns_for_table(
        resolved, skip=0, limit=MAX_COLUMNS + 1
    ) or {"columns": []}
    columns = list(table_columns.get("columns") or [])
    neighbors = fetch_join_neighbors(resolved)
    terms, attributes = fetch_terms_and_attributes_for_table(resolved)
    truncated = (
        len(columns) > MAX_COLUMNS
        or len(neighbors) > MAX_CONNECTIONS
        or len(attributes) > MAX_COLUMNS
    )
    return _ok(
        {
            "table": table,
            "columns": columns[:MAX_COLUMNS],
            "connected_tables": neighbors[:MAX_CONNECTIONS],
            "terms": terms,
            "column_attributes": attributes[:MAX_COLUMNS],
            "limits": {
                "columns": MAX_COLUMNS,
                "connections": MAX_CONNECTIONS,
                "column_attributes": MAX_COLUMNS,
            },
        },
        truncated=truncated,
    )


def get_column(
    *,
    column_id: str | None = None,
    column_name: str | None = None,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return one column's catalog identity and semantic calculation metadata."""
    resolved_column_id = column_id
    resolved_table_id = table_id
    if resolved_column_id:
        resolved_table_id = fetch_parent_table_id_for_column(resolved_column_id)
        if not resolved_table_id:
            return _error(
                "not_found", f"Column id {resolved_column_id!r} was not found."
            )
    else:
        if not column_name:
            return _error("invalid_arguments", "Provide column_id or column_name.")
        if not table_name and table_id:
            table = fetch_table_by_id(table_id)
            table_name = str((table or {}).get("name") or "") or None
        if not table_name:
            return _error(
                "invalid_arguments",
                "column_name requires table_name or table_id.",
            )
        resolved_column_id = find_column_id_by_table_and_name(
            table_name,
            column_name,
            database_name=database_name,
        )
        if not resolved_column_id:
            return _error(
                "not_found_or_ambiguous",
                f"Column {table_name}.{column_name} was not found or is ambiguous.",
            )
        resolved_table_id = fetch_parent_table_id_for_column(resolved_column_id)

    assert resolved_column_id is not None
    assert resolved_table_id is not None
    column = None
    skip = 0
    while column is None:
        table_columns = fetch_columns_for_table(
            resolved_table_id,
            skip=skip,
            limit=MAX_COLUMNS,
        )
        columns = list((table_columns or {}).get("columns") or [])
        column = next(
            (item for item in columns if str(item.get("id")) == resolved_column_id),
            None,
        )
        if column is not None or len(columns) < MAX_COLUMNS:
            break
        skip += len(columns)
    if column is None:
        return _error("not_found", f"Column id {resolved_column_id!r} was not found.")

    details = fetch_column_exploration_details(resolved_column_id) or {}
    table = fetch_table_by_id(resolved_table_id)
    neighbors = fetch_join_neighbors(resolved_table_id)
    return _ok(
        {
            "column": column,
            "table": table,
            "semantic_details": details,
            "connected_tables": neighbors[:MAX_CONNECTIONS],
            "limits": {"connections": MAX_CONNECTIONS},
        },
        truncated=len(neighbors) > MAX_CONNECTIONS,
    )


def get_table_semantic_fks(
    *,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return semantic-FK attributes and the columns/tables they connect."""
    resolved, error = _resolve_table(
        table_id=table_id, table_name=table_name, database_name=database_name
    )
    if error:
        return error
    assert resolved is not None

    context = fetch_table_context(resolved)
    columns = list(context.get("columns") or [])
    connections: list[dict[str, Any]] = []
    truncated = len(columns) > MAX_COLUMNS
    for column in columns[:MAX_COLUMNS]:
        column_id = str(column.get("id") or "")
        if not column_id:
            continue
        details = fetch_column_exploration_details(column_id) or {}
        attribute = details.get("column_attribute")
        if not isinstance(attribute, dict):
            continue
        if attribute.get("relationship_type") != REL_SEMANTIC_FK:
            continue
        attribute_id = str(attribute.get("id") or "")
        linked = (
            fetch_column_attribute_exploration_details(attribute_id)
            if attribute_id
            else {}
        ) or {}
        linked_columns = list(linked.get("columns") or [])
        if len(linked_columns) > MAX_ATTRIBUTE_COLUMNS:
            truncated = True
        connections.append(
            {
                "source_column": column,
                "attribute": attribute,
                "connected_columns": linked_columns[:MAX_ATTRIBUTE_COLUMNS],
            }
        )
        if len(connections) >= MAX_CONNECTIONS:
            truncated = True
            break

    return _ok(
        {
            "table": fetch_table_by_id(resolved),
            "semantic_foreign_keys": connections,
            "limits": {
                "connections": MAX_CONNECTIONS,
                "columns_per_attribute": MAX_ATTRIBUTE_COLUMNS,
            },
        },
        truncated=truncated,
    )


def _resolve_term(
    *,
    term_id: str | None = None,
    term_name: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve one Term by id or exact case-insensitive name."""
    if term_id:
        term = get_full_term_by_id(term_id)
        if term:
            return term, None
        return None, _error("not_found", f"Term id {term_id!r} was not found.")
    if not term_name:
        return None, _error("invalid_arguments", "Provide term_id or term_name.")
    matches = _match_record(
        fetch_all_terms(search=term_name, limit=MAX_TERMS + 1), term_name
    )
    if not matches:
        return None, _error("not_found", f"Term {term_name!r} was not found.")
    if len(matches) > 1:
        return None, _error("ambiguous", f"Term {term_name!r} is ambiguous.")
    term = get_full_term_by_id(str(matches[0]["id"]))
    if not term:
        return None, _error("not_found", f"Term {term_name!r} was not found.")
    return term, None


def list_terms(
    *,
    search: str | None = None,
    limit: int = 25,
    **_: Any,
) -> dict[str, Any]:
    """Return a bounded glossary list with descriptions and synonyms."""
    bounded_limit = min(max(int(limit), 1), MAX_TERMS)
    terms = fetch_all_terms(search=search, limit=bounded_limit + 1)
    total = count_terms(search=search)
    return _ok(
        {
            "terms": terms[:bounded_limit],
            "total": total,
            "limit": bounded_limit,
        },
        truncated=(len(terms) > bounded_limit or total > bounded_limit),
    )


def get_term(
    *,
    term_id: str | None = None,
    term_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return one Term plus bounded ColumnAttributes and SqlAttributes."""
    term, error = _resolve_term(term_id=term_id, term_name=term_name)
    if error:
        return error
    assert term is not None
    term = dict(term)
    term_tables = list(term.get("tables") or [])
    term["tables"] = term_tables[:MAX_TABLES]
    resolved_id = str(term["id"])
    column_attributes = fetch_column_attributes_by_term_id(
        resolved_id, limit=MAX_TERM_ATTRIBUTES + 1
    )
    sql_attributes = fetch_sql_attributes_by_term_id(
        resolved_id, limit=MAX_TERM_ATTRIBUTES + 1
    )
    truncated = (
        len(term_tables) > MAX_TABLES
        or len(column_attributes) > MAX_TERM_ATTRIBUTES
        or len(sql_attributes) > MAX_TERM_ATTRIBUTES
    )
    return _ok(
        {
            "term": term,
            "column_attributes": column_attributes[:MAX_TERM_ATTRIBUTES],
            "sql_attributes": sql_attributes[:MAX_TERM_ATTRIBUTES],
            "limits": {"attributes_per_kind": MAX_TERM_ATTRIBUTES},
        },
        truncated=truncated,
    )


def get_column_attribute(
    *,
    column_attribute_id: str | None = None,
    column_attribute_name: str | None = None,
    term_id: str | None = None,
    term_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return one ColumnAttribute, its owning Term, and linked columns."""
    resolved_term: dict[str, Any] | None = None
    if term_id or term_name:
        resolved_term, error = _resolve_term(term_id=term_id, term_name=term_name)
        if error:
            return error

    if column_attribute_id and resolved_term is None:
        exploration = (
            fetch_column_attribute_exploration_details(
                column_attribute_id, limit=MAX_ATTRIBUTE_COLUMNS + 1
            )
            or {}
        )
        term = exploration.get("term")
        if isinstance(term, dict) and term.get("id"):
            resolved_term = get_full_term_by_id(str(term["id"]))
    else:
        exploration = {}

    if resolved_term is None:
        if column_attribute_id:
            return _error(
                "not_found",
                f"ColumnAttribute id {column_attribute_id!r} was not found.",
            )
        return _error(
            "invalid_arguments",
            "Provide term_id or term_name when resolving a ColumnAttribute by name.",
        )

    attributes = fetch_column_attributes_by_term_id(
        str(resolved_term["id"]), limit=MAX_TERM_ATTRIBUTES + 1
    )
    identifier = column_attribute_id or column_attribute_name
    if not identifier:
        return _error(
            "invalid_arguments",
            "Provide column_attribute_id or column_attribute_name.",
        )
    matches = _match_record(attributes, identifier)
    if not matches:
        return _error(
            "not_found",
            f"ColumnAttribute {identifier!r} was not found for this Term.",
        )
    if len(matches) > 1:
        return _error("ambiguous", f"ColumnAttribute {identifier!r} is ambiguous.")

    attribute = matches[0]
    attribute_id = str(attribute["id"])
    if not exploration:
        exploration = (
            fetch_column_attribute_exploration_details(
                attribute_id, limit=MAX_ATTRIBUTE_COLUMNS + 1
            )
            or {}
        )
    return _ok(
        {
            "column_attribute": attribute,
            "term": resolved_term,
            "linked_columns": (exploration.get("columns") or [])[
                :MAX_ATTRIBUTE_COLUMNS
            ],
            "linked_columns_total": exploration.get("columns_total") or 0,
        },
        truncated=(
            len(attributes) > MAX_TERM_ATTRIBUTES
            or (exploration.get("columns_total") or 0) > MAX_ATTRIBUTE_COLUMNS
        ),
    )


def get_sql_attribute(
    *,
    sql_attribute_id: str | None = None,
    sql_attribute_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Return one SqlAttribute with its Term, SQL, and linked statement."""
    resolved_id = sql_attribute_id
    if not resolved_id and sql_attribute_name:
        match = find_attr_by_name(sql_attribute_name, None)
        resolved_id = str(match.get("id")) if match and match.get("id") else None
    if not resolved_id:
        return _error(
            "invalid_arguments",
            "Provide a valid sql_attribute_id or sql_attribute_name.",
        )
    attribute = get_full_sql_attribute_by_id(resolved_id)
    if not attribute:
        return _error(
            "not_found",
            f"SqlAttribute {sql_attribute_id or sql_attribute_name!r} not found.",
        )
    exploration = fetch_sql_attribute_exploration_details(resolved_id) or {}
    return _ok(
        {
            "sql_attribute": attribute,
            "term": exploration.get("term"),
            "sql": exploration.get("sql"),
        }
    )


def search_semantic_layer(
    *,
    query: str | None = None,
    labels: list[str] | None = None,
    database_name: str | None = None,
    limit: int = 5,
    semantic_retriever: Any = None,
    **_: Any,
) -> dict[str, Any]:
    """Search bounded semantic/vector candidates for a metadata concept."""
    if not query or not query.strip():
        return _error("invalid_arguments", "Provide a non-empty query.")
    if semantic_retriever is None:
        return _error("unavailable", "The semantic retriever is not configured.")
    requested_labels = labels or [
        LABEL_TERM,
        LABEL_COLUMN_ATTRIBUTE,
        LABEL_SQL_ATTRIBUTE,
        Labels.CUSTOM_ANALYSIS,
    ]
    invalid = sorted(set(requested_labels) - SEMANTIC_SEARCH_LABELS)
    if invalid:
        return _error(
            "invalid_arguments",
            f"Unsupported semantic labels: {', '.join(invalid)}.",
        )
    bounded_limit = min(max(int(limit), 1), MAX_SEMANTIC_SEARCH_RESULTS)
    rows = search_semantic_index(
        semantic_retriever,
        query.strip(),
        label_filter=requested_labels,
        per_label_k=bounded_limit,
        database_name=database_name,
    )
    return _ok(
        {
            "matches": rows[:MAX_SEMANTIC_SEARCH_RESULTS],
            "allowed_labels": sorted(SEMANTIC_SEARCH_LABELS),
        },
        truncated=len(rows) > MAX_SEMANTIC_SEARCH_RESULTS,
    )


INFORMATION_TOOLS: dict[InformationToolName, Callable[..., dict[str, Any]]] = {
    InformationToolName.LIST_DATABASES: list_databases,
    InformationToolName.LIST_SCHEMAS: list_schemas,
    InformationToolName.LIST_TABLES: list_tables,
    InformationToolName.LIST_COLUMNS: list_columns,
    InformationToolName.GET_DATASET: get_dataset,
    InformationToolName.GET_TABLE: get_table,
    InformationToolName.GET_COLUMN: get_column,
    InformationToolName.GET_TABLE_SEMANTIC_FKS: get_table_semantic_fks,
    InformationToolName.GET_TERM: get_term,
    InformationToolName.GET_COLUMN_ATTRIBUTE: get_column_attribute,
    InformationToolName.GET_SQL_ATTRIBUTE: get_sql_attribute,
    InformationToolName.LIST_TERMS: list_terms,
    InformationToolName.SEARCH_SEMANTIC_LAYER: search_semantic_layer,
}


# ---------------------------------------------------------------------------
# Tenant scope
#
# The tools above read the shared catalog, which holds every organisation's
# databases. The model chooses the arguments, so it can name any dataset, table,
# term or attribute. The scope below is built from the turn's connectors (the
# chat worker narrows them to the caller's organisation), never from the model,
# and every dispatched call is checked against it: out-of-scope identifiers are
# answered as "not found" and out-of-scope rows are dropped from results.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogScope:
    """The catalog objects one turn may see: its databases and what they contain."""

    database_names: frozenset[str]  # casefolded
    database_ids: frozenset[str]
    schema_ids: frozenset[str]
    table_ids: frozenset[str]
    catalog_names: frozenset[str] = frozenset()  # as the catalog spells them

    @property
    def is_empty(self) -> bool:
        return not self.database_ids

    def allows_database_name(self, name: Any) -> bool:
        return bool(name) and str(name).strip().casefold() in self.database_names

    def catalog_name(self, name: Any) -> str | None:
        """The catalog's own spelling of an allowed database name (lookups compare exactly)."""
        wanted = str(name or "").strip().casefold()
        return next((n for n in sorted(self.catalog_names) if n.casefold() == wanted), None)

    def only_database_name(self) -> str | None:
        """The turn's one database, when it has exactly one."""
        return next(iter(self.catalog_names)) if len(self.catalog_names) == 1 else None


EMPTY_SCOPE = CatalogScope(frozenset(), frozenset(), frozenset(), frozenset())


def fetch_catalog_scope_rows(database_names: list[str]) -> list[dict[str, Any]]:
    """(database, schema, table) id rows for the named catalog databases."""
    db, sc, tb = s.catalog_database, s.catalog_schema, s.catalog_table
    statement = (
        select(
            db.c.id.label("database_id"),
            db.c.name.label("database_name"),
            sc.c.id.label("schema_id"),
            tb.c.id.label("table_id"),
        )
        .select_from(
            db.outerjoin(sc, sc.c.database_id == db.c.id).outerjoin(
                tb, tb.c.schema_id == sc.c.id
            )
        )
        .where(func.lower(db.c.name).in_([name.lower() for name in database_names]))
    )
    return [dict(row) for row in store().query_read(statement)]


def build_catalog_scope(database_names: Iterable[Any] | None) -> CatalogScope:
    """The scope of the given database names; empty (nothing visible) when none."""
    names = sorted(
        {str(name).strip() for name in (database_names or []) if name and str(name).strip()}
    )
    if not names:
        return EMPTY_SCOPE
    wanted = {name.casefold() for name in names}
    rows = [
        row
        for row in fetch_catalog_scope_rows(names)
        if str(row.get("database_name") or "").casefold() in wanted
    ]
    return CatalogScope(
        database_names=frozenset(str(r["database_name"]).casefold() for r in rows),
        database_ids=frozenset(str(r["database_id"]) for r in rows if r.get("database_id")),
        schema_ids=frozenset(str(r["schema_id"]) for r in rows if r.get("schema_id")),
        table_ids=frozenset(str(r["table_id"]) for r in rows if r.get("table_id")),
        catalog_names=frozenset(str(r["database_name"]) for r in rows),
    )


def fetch_term_table_ids(term_ids: list[str]) -> dict[str, set[str]]:
    """Term id -> the tables representing it."""
    if not term_ids:
        return {}
    rows = store().query_read(
        select(s.table__term.c.term_id, s.table__term.c.table_id).where(
            s.table__term.c.term_id.in_(list(term_ids))
        )
    )
    out: dict[str, set[str]] = {}
    for row in rows:
        out.setdefault(str(row["term_id"]), set()).add(str(row["table_id"]))
    return out


def fetch_sql_attribute_table_ids(attribute_ids: list[str]) -> dict[str, set[str]]:
    """SqlAttribute id -> the tables its own SQL references."""
    if not attribute_ids:
        return {}
    rows = store().query_read(
        select(s.sql_attribute__sql.c.attribute_id, s.sql_query__table.c.table_id)
        .select_from(
            s.sql_attribute__sql.join(
                s.sql_query__table,
                s.sql_query__table.c.sql_query_id == s.sql_attribute__sql.c.sql_query_id,
            )
        )
        .where(s.sql_attribute__sql.c.attribute_id.in_(list(attribute_ids)))
    )
    out: dict[str, set[str]] = {}
    for row in rows:
        out.setdefault(str(row["attribute_id"]), set()).add(str(row["table_id"]))
    return out


def fetch_column_attribute_table_ids(attribute_ids: list[str]) -> dict[str, str]:
    """ColumnAttribute id -> its owning table."""
    if not attribute_ids:
        return {}
    rows = store().query_read(
        select(s.column_attribute.c.id, s.column_attribute.c.table_id).where(
            s.column_attribute.c.id.in_(list(attribute_ids))
        )
    )
    return {str(row["id"]): str(row["table_id"] or "") for row in rows}


def _tables_in_scope(table_ids: Iterable[Any] | None, scope: CatalogScope) -> bool:
    """All-or-nothing, like the DAL's zone rule: at least one table, every one in scope."""
    ids = {str(t) for t in (table_ids or []) if t}
    return bool(ids) and ids <= scope.table_ids


def _allowed_term_ids(term_ids: list[str], scope: CatalogScope) -> set[str]:
    by_term = fetch_term_table_ids(term_ids)
    return {tid for tid in term_ids if _tables_in_scope(by_term.get(tid), scope)}


def _allowed_sql_attribute_ids(attribute_ids: list[str], scope: CatalogScope) -> set[str]:
    by_attr = fetch_sql_attribute_table_ids(attribute_ids)
    return {aid for aid in attribute_ids if _tables_in_scope(by_attr.get(aid), scope)}


def _not_found(what: str) -> dict[str, Any]:
    # the same answer as for an identifier that does not exist: another
    # organisation's catalog is not confirmed or denied
    return _error("not_found", f"{what} was not found.")


def _data(result: dict[str, Any]) -> dict[str, Any]:
    data = result.get("data")
    return data if isinstance(data, dict) else {}


def _filter_table_list(items: Any, scope: CatalogScope) -> list[Any]:
    return [
        item
        for item in (items or [])
        if isinstance(item, dict) and str(item.get("id") or "") in scope.table_ids
    ]


def _filter_column_list(items: Any, scope: CatalogScope) -> list[Any]:
    return [
        item
        for item in (items or [])
        if isinstance(item, dict) and str(item.get("table_id") or "") in scope.table_ids
    ]


def _scoped_database_name(
    database_name: str | None, scope: CatalogScope
) -> tuple[str | None, dict[str, Any] | None]:
    """The database a name lookup runs in: the requested one when allowed, else the turn's only one."""
    if database_name:
        if not scope.allows_database_name(database_name):
            return None, _not_found(f"Dataset {database_name!r}")
        return scope.catalog_name(database_name) or database_name, None
    return scope.only_database_name(), None


def _scoped_list_databases(scope: CatalogScope, **_: Any) -> dict[str, Any]:
    databases = [d for d in fetch_databases() if str(d.get("id") or "") in scope.database_ids]
    return _ok(
        {
            "databases": databases[:MAX_DATASETS],
            "total": len(databases),
            "limit": MAX_DATASETS,
        },
        truncated=len(databases) > MAX_DATASETS,
    )


def _scoped_list_schemas(
    scope: CatalogScope,
    *,
    database_id: str | None = None,
    dataset_id: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    resolved_id = database_id or dataset_id
    if resolved_id and str(resolved_id) not in scope.database_ids:
        return _not_found(f"Database id {resolved_id!r}")
    return list_schemas(database_id=resolved_id, **kwargs)


def _scoped_list_tables(
    scope: CatalogScope,
    *,
    schema_id: str | None = None,
    database_name: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    if schema_id and str(schema_id) not in scope.schema_ids:
        return _not_found(f"Schema id {schema_id!r}")
    name, error = _scoped_database_name(database_name, scope)
    if error:
        return error
    result = list_tables(schema_id=schema_id, database_name=name, **kwargs)
    if result.get("ok"):
        data = _data(result)
        data["tables"] = _filter_table_list(data.get("tables"), scope)
    return result


def _scoped_list_columns(
    scope: CatalogScope, *, table_id: str | None = None, **kwargs: Any
) -> dict[str, Any]:
    if table_id and str(table_id) not in scope.table_ids:
        return _not_found(f"Table id {table_id!r}")
    return list_columns(table_id=table_id, **kwargs)


def _scoped_get_dataset(
    scope: CatalogScope,
    *,
    dataset_id: str | None = None,
    dataset_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    identifier = dataset_id or dataset_name
    if not identifier:
        return _error("invalid_arguments", "Provide dataset_id or dataset_name.")
    allowed = [d for d in fetch_databases() if str(d.get("id") or "") in scope.database_ids]
    matches = _match_record(allowed, identifier)
    if len(matches) != 1:
        return (
            _error("ambiguous", f"Dataset {identifier!r} is ambiguous.")
            if matches
            else _not_found(f"Dataset {identifier!r}")
        )
    result = get_dataset(dataset_id=str(matches[0]["id"]))
    if result.get("ok"):
        for schema in _data(result).get("schemas") or []:
            if isinstance(schema, dict):
                schema["tables"] = _filter_table_list(schema.get("tables"), scope)
    return result


def _scoped_table_result(result: dict[str, Any], scope: CatalogScope, what: str) -> dict[str, Any]:
    """A table-anchored result, or not-found when the table is outside the scope."""
    if not result.get("ok"):
        return result
    data = _data(result)
    table = data.get("table") if isinstance(data.get("table"), dict) else {}
    if str(table.get("id") or "") not in scope.table_ids:
        return _not_found(what)
    if "connected_tables" in data:
        data["connected_tables"] = _filter_table_list(data.get("connected_tables"), scope)
    for connection in data.get("semantic_foreign_keys") or []:
        if isinstance(connection, dict):
            connection["connected_columns"] = _filter_column_list(
                connection.get("connected_columns"), scope
            )
    return result


def _scoped_get_table(
    scope: CatalogScope,
    *,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    if table_id and str(table_id) not in scope.table_ids:
        return _not_found(f"Table id {table_id!r}")
    name, error = _scoped_database_name(database_name, scope)
    if error:
        return error
    result = get_table(table_id=table_id, table_name=table_name, database_name=name)
    return _scoped_table_result(result, scope, f"Table {table_id or table_name!r}")


def _scoped_get_column(
    scope: CatalogScope,
    *,
    column_id: str | None = None,
    column_name: str | None = None,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    if table_id and str(table_id) not in scope.table_ids:
        return _not_found(f"Table id {table_id!r}")
    if column_id:
        parent = fetch_parent_table_id_for_column(column_id)
        if not parent or str(parent) not in scope.table_ids:
            return _not_found(f"Column id {column_id!r}")
    name, error = _scoped_database_name(database_name, scope)
    if error:
        return error
    result = get_column(
        column_id=column_id,
        column_name=column_name,
        table_id=table_id,
        table_name=table_name,
        database_name=name,
    )
    return _scoped_table_result(result, scope, f"Column {column_id or column_name!r}")


def _scoped_get_table_semantic_fks(
    scope: CatalogScope,
    *,
    table_id: str | None = None,
    table_name: str | None = None,
    database_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    if table_id and str(table_id) not in scope.table_ids:
        return _not_found(f"Table id {table_id!r}")
    name, error = _scoped_database_name(database_name, scope)
    if error:
        return error
    result = get_table_semantic_fks(
        table_id=table_id, table_name=table_name, database_name=name
    )
    return _scoped_table_result(result, scope, f"Table {table_id or table_name!r}")


def _scoped_list_terms(
    scope: CatalogScope, *, search: str | None = None, limit: int = 25, **_: Any
) -> dict[str, Any]:
    bounded_limit = min(max(int(limit), 1), MAX_TERMS)
    terms = fetch_all_terms(search=search)
    allowed = _allowed_term_ids([str(t["id"]) for t in terms if t.get("id")], scope)
    terms = [t for t in terms if str(t.get("id") or "") in allowed]
    return _ok(
        {"terms": terms[:bounded_limit], "total": len(terms), "limit": bounded_limit},
        truncated=len(terms) > bounded_limit,
    )


def _scoped_term(
    scope: CatalogScope, term_id: str | None, term_name: str | None
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve a Term among the ones this scope may see."""
    if term_id:
        if str(term_id) not in _allowed_term_ids([str(term_id)], scope):
            return None, _not_found(f"Term id {term_id!r}")
        return _resolve_term(term_id=term_id)
    if not term_name:
        return None, _error("invalid_arguments", "Provide term_id or term_name.")
    candidates = _match_record(fetch_all_terms(search=term_name, limit=MAX_TERMS + 1), term_name)
    allowed = _allowed_term_ids([str(c["id"]) for c in candidates if c.get("id")], scope)
    matches = [c for c in candidates if str(c.get("id") or "") in allowed]
    if not matches:
        return None, _not_found(f"Term {term_name!r}")
    if len(matches) > 1:
        return None, _error("ambiguous", f"Term {term_name!r} is ambiguous.")
    return _resolve_term(term_id=str(matches[0]["id"]))


def _scoped_get_term(
    scope: CatalogScope,
    *,
    term_id: str | None = None,
    term_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    term, error = _scoped_term(scope, term_id, term_name)
    if error:
        return error
    assert term is not None
    result = get_term(term_id=str(term["id"]))
    if result.get("ok"):
        data = _data(result)
        term_data = data.get("term") if isinstance(data.get("term"), dict) else {}
        term_data["tables"] = _filter_table_list(term_data.get("tables"), scope)
        data["column_attributes"] = [
            a
            for a in data.get("column_attributes") or []
            if isinstance(a, dict) and str(a.get("table_id") or "") in scope.table_ids
        ]
        sql_attributes = [a for a in data.get("sql_attributes") or [] if isinstance(a, dict)]
        allowed_sql = _allowed_sql_attribute_ids(
            [str(a.get("id")) for a in sql_attributes if a.get("id")], scope
        )
        data["sql_attributes"] = [
            a for a in sql_attributes if str(a.get("id") or "") in allowed_sql
        ]
    return result


def _scoped_get_column_attribute(
    scope: CatalogScope,
    *,
    column_attribute_id: str | None = None,
    column_attribute_name: str | None = None,
    term_id: str | None = None,
    term_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    if column_attribute_id:
        owner = fetch_column_attribute_table_ids([str(column_attribute_id)]).get(
            str(column_attribute_id)
        )
        if not owner or owner not in scope.table_ids:
            return _not_found(f"ColumnAttribute id {column_attribute_id!r}")
    if term_id or term_name:
        term, error = _scoped_term(scope, term_id, term_name)
        if error:
            return error
        assert term is not None
        term_id, term_name = str(term["id"]), None
    result = get_column_attribute(
        column_attribute_id=column_attribute_id,
        column_attribute_name=column_attribute_name,
        term_id=term_id,
        term_name=term_name,
    )
    if not result.get("ok"):
        return result
    data = _data(result)
    attribute = data.get("column_attribute") if isinstance(data.get("column_attribute"), dict) else {}
    term = data.get("term") if isinstance(data.get("term"), dict) else {}
    if str(attribute.get("table_id") or "") not in scope.table_ids or (
        term.get("id") and str(term["id"]) not in _allowed_term_ids([str(term["id"])], scope)
    ):
        return _not_found(f"ColumnAttribute {column_attribute_id or column_attribute_name!r}")
    data["linked_columns"] = _filter_column_list(data.get("linked_columns"), scope)
    data["linked_columns_total"] = len(data["linked_columns"])
    if isinstance(term.get("tables"), list):
        term["tables"] = _filter_table_list(term.get("tables"), scope)
    return result


def _scoped_get_sql_attribute(
    scope: CatalogScope,
    *,
    sql_attribute_id: str | None = None,
    sql_attribute_name: str | None = None,
    **_: Any,
) -> dict[str, Any]:
    resolved_id = sql_attribute_id
    if not resolved_id and sql_attribute_name:
        match = find_attr_by_name(sql_attribute_name, None)
        resolved_id = str(match.get("id")) if match and match.get("id") else None
    if not resolved_id:
        return _error(
            "invalid_arguments",
            "Provide a valid sql_attribute_id or sql_attribute_name.",
        )
    if str(resolved_id) not in _allowed_sql_attribute_ids([str(resolved_id)], scope):
        return _not_found(f"SqlAttribute {sql_attribute_id or sql_attribute_name!r}")
    result = get_sql_attribute(sql_attribute_id=str(resolved_id))
    if result.get("ok"):
        data = _data(result)
        term = data.get("term") if isinstance(data.get("term"), dict) else None
        if term and isinstance(term.get("tables"), list):
            term["tables"] = _filter_table_list(term.get("tables"), scope)
    return result


def _semantic_row_in_scope(
    row: dict[str, Any],
    scope: CatalogScope,
    allowed_terms: set[str],
    allowed_sql: set[str],
    column_attribute_tables: dict[str, str],
) -> bool:
    if "database_name" in row and not scope.allows_database_name(row.get("database_name")):
        return False
    row_id = str(row.get("id") or "")
    label = str(row.get("label") or "")
    if label == LABEL_TERM:
        return row_id in allowed_terms
    if label == LABEL_SQL_ATTRIBUTE:
        return row_id in allowed_sql
    if label == LABEL_COLUMN_ATTRIBUTE:
        return column_attribute_tables.get(row_id, "") in scope.table_ids
    # a CustomAnalysis (or anything else) is kept only on its own database name
    return scope.allows_database_name(row.get("database_name"))


def _scoped_search_semantic_layer(
    scope: CatalogScope,
    *,
    database_name: str | None = None,
    semantic_retriever: Any = None,
    **kwargs: Any,
) -> dict[str, Any]:
    if database_name and not scope.allows_database_name(database_name):
        return _not_found(f"Dataset {database_name!r}")
    names = [scope.catalog_name(database_name) or database_name] if database_name else sorted(scope.catalog_names)
    matches: list[dict[str, Any]] = []
    truncated = False
    result: dict[str, Any] = {}
    for name in names:
        result = search_semantic_layer(
            database_name=name, semantic_retriever=semantic_retriever, **kwargs
        )
        if not result.get("ok"):
            return result
        matches.extend(m for m in _data(result).get("matches") or [] if isinstance(m, dict))
        truncated = truncated or bool(result.get("truncated"))
    by_label: dict[str, list[str]] = {}
    for row in matches:
        by_label.setdefault(str(row.get("label") or ""), []).append(str(row.get("id") or ""))
    allowed_terms = _allowed_term_ids(by_label.get(LABEL_TERM, []), scope)
    allowed_sql = _allowed_sql_attribute_ids(by_label.get(LABEL_SQL_ATTRIBUTE, []), scope)
    ca_tables = fetch_column_attribute_table_ids(by_label.get(LABEL_COLUMN_ATTRIBUTE, []))
    kept = [
        row
        for row in matches
        if _semantic_row_in_scope(row, scope, allowed_terms, allowed_sql, ca_tables)
    ]
    return _ok(
        {
            "matches": kept[:MAX_SEMANTIC_SEARCH_RESULTS],
            "allowed_labels": sorted(SEMANTIC_SEARCH_LABELS),
        },
        truncated=truncated or len(kept) > MAX_SEMANTIC_SEARCH_RESULTS,
    )


SCOPED_INFORMATION_TOOLS: dict[InformationToolName, Callable[..., dict[str, Any]]] = {
    InformationToolName.LIST_DATABASES: _scoped_list_databases,
    InformationToolName.LIST_SCHEMAS: _scoped_list_schemas,
    InformationToolName.LIST_TABLES: _scoped_list_tables,
    InformationToolName.LIST_COLUMNS: _scoped_list_columns,
    InformationToolName.GET_DATASET: _scoped_get_dataset,
    InformationToolName.GET_TABLE: _scoped_get_table,
    InformationToolName.GET_COLUMN: _scoped_get_column,
    InformationToolName.GET_TABLE_SEMANTIC_FKS: _scoped_get_table_semantic_fks,
    InformationToolName.GET_TERM: _scoped_get_term,
    InformationToolName.GET_COLUMN_ATTRIBUTE: _scoped_get_column_attribute,
    InformationToolName.GET_SQL_ATTRIBUTE: _scoped_get_sql_attribute,
    InformationToolName.LIST_TERMS: _scoped_list_terms,
    InformationToolName.SEARCH_SEMANTIC_LAYER: _scoped_search_semantic_layer,
}


def run_information_tool(
    tool_name: InformationToolName | str,
    arguments: dict[str, Any],
    *,
    semantic_retriever: Any = None,
    allowed_databases: Iterable[Any] | None = None,
    scope: CatalogScope | None = None,
) -> dict[str, Any]:
    """Dispatch a named read-only metadata tool inside the turn's catalog scope.

    *allowed_databases* (or a prebuilt *scope*) comes from the server side — the
    turn's connectors — never from the model's arguments. Without it, or when
    none of its databases is in the catalog, nothing is returned (fail closed).
    """
    try:
        name = InformationToolName(tool_name)
    except ValueError:
        return _error("unknown_tool", f"Unknown information tool {tool_name!r}.")
    if scope is None:
        scope = build_catalog_scope(allowed_databases)
    if scope.is_empty:
        return _error(
            "out_of_scope",
            "No dataset is available for this conversation, so no metadata can be shown.",
        )
    arguments = {k: v for k, v in (arguments or {}).items() if k not in {"scope", "semantic_retriever"}}
    if name == InformationToolName.SEARCH_SEMANTIC_LAYER:
        return SCOPED_INFORMATION_TOOLS[name](
            scope, **arguments, semantic_retriever=semantic_retriever
        )
    return SCOPED_INFORMATION_TOOLS[name](scope, **arguments)


__all__ = [
    "EMPTY_SCOPE",
    "INFORMATION_TOOLS",
    "SCOPED_INFORMATION_TOOLS",
    "CatalogScope",
    "build_catalog_scope",
    "InformationToolName",
    "get_column",
    "get_column_attribute",
    "get_dataset",
    "get_sql_attribute",
    "get_table",
    "get_table_semantic_fks",
    "get_term",
    "list_columns",
    "list_databases",
    "list_schemas",
    "list_tables",
    "list_terms",
    "run_information_tool",
    "search_semantic_layer",
]
