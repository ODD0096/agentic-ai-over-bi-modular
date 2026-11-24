"""Every catalogue route knows its caller and its organisation (review of 11 Nov 2026, S4 and S5; roadmap spec 0.4).

:func:`tenant_scope` is the one FastAPI dependency the inherited catalogue routers carry (terms, search, exploration,
tags, rules, SQL attributes, metadata, connections, semantic compilation, model import and export, datasources). It

- refuses a request without a person (401) or whose person has no organisation (403);
- resolves the organisation's databases (``Tenant.databases()``: its warehouse and its source systems) to the
  catalogue ids of those databases, their schemas and their tables;
- binds those ids to the request (``dal.users.set_tenant_catalog``), so every DAL read that goes through the zone
  resolver (nearly all of them) sees only the organisation's catalogue, and
- returns a :class:`TenantScope` that routes use for what the resolver does not cover: an id or a name named in the
  path or body (``require_*``), writes, and listings that do not take a scope.

:func:`platform_admin_only` guards what acts on every organisation at once (connection management, a semantic
reset, a model import).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Iterable

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from auto_ontology.dal import users as users_dal
from auto_ontology.server import tenancy

_CATALOG_SQL = text(
    """
    SELECT d.id::text AS db_id, s.id::text AS schema_id, t.id::text AS table_id
      FROM catalog_database d
      LEFT JOIN catalog_schema s ON s.database_id = d.id
      LEFT JOIN catalog_table t ON t.schema_id = s.id
     WHERE lower(d.name) = ANY(:names)
    """
)
_TTL = 10.0
_cache: dict[tuple[str, ...], tuple[float, dict[str, frozenset[str]]]] = {}
_lock = threading.Lock()


@dataclass(frozen=True)
class TenantScope:
    user_id: str
    tenant_id: str
    database_names: frozenset[str]  # lower case
    db_ids: frozenset[str]
    schema_ids: frozenset[str]
    table_ids: frozenset[str]

    def has_database_name(self, name: str | None) -> bool:
        return bool(name) and str(name).casefold() in self.database_names

    def require_database_name(self, name: str | None) -> None:
        if not self.has_database_name(name):
            _deny(self, f"database:{name}")

    def require_db_id(self, db_id: Any) -> None:
        if str(db_id) not in self.db_ids:
            _deny(self, f"database_id:{db_id}")

    def require_schema_id(self, schema_id: Any) -> None:
        if str(schema_id) not in self.schema_ids:
            _deny(self, f"schema_id:{schema_id}")

    def require_table_ids(self, table_ids: Iterable[Any]) -> None:
        outside = [str(t) for t in table_ids if str(t) not in self.table_ids]
        if outside:
            _deny(self, f"table_id:{outside[0]}")

    def owns(self, kind: str, object_id: Any) -> bool:
        """Whether a catalogue object (``table``, ``column``, ``term``, ``column_attribute``, ``sql_attribute``,
        ``custom_analysis``, ``sql``, or ``database`` / ``schema`` by id) is entirely this organisation's."""
        if kind == "database":
            return str(object_id) in self.db_ids
        if kind == "schema":
            return str(object_id) in self.schema_ids
        tables = object_tables(kind, object_id)
        return bool(tables) and tables <= self.table_ids

    def owned_ids(self, kind: str, object_ids: Iterable[Any]) -> set[str]:
        """Which of these objects are entirely this organisation's (one query)."""
        return {oid for oid, tables in objects_tables(kind, object_ids).items() if tables <= self.table_ids}

    def require(self, kind: str, object_id: Any) -> None:
        """404 (and a recorded denial) unless the object is entirely this organisation's."""
        if not self.owns(kind, object_id):
            _deny(self, f"{kind}:{object_id}")

    def people(self) -> frozenset[str]:
        """The user ids of this organisation."""
        return tenancy.people_of(self.tenant_id)

    def require_node(self, node_id: Any) -> None:
        """A catalogue node of any tier: database, schema, table or column."""
        if not any(self.owns(k, node_id) for k in ("database", "schema", "table", "column")):
            _deny(self, f"node:{node_id}")


#: The catalogue tables each kind of object touches. An object is in an organisation's scope when it touches at
#: least one table and every table it touches is the organisation's (the all-or-nothing rule the DAL's listings
#: already apply to terms, SQL attributes and custom analyses).
_OBJECT_TABLES: dict[str, str] = {
    "table": "SELECT id::text FROM catalog_table WHERE id::text = :id",
    "column": "SELECT table_id::text FROM catalog_column WHERE id::text = :id",
    "term": "SELECT table_id::text FROM table__term WHERE term_id::text = :id",
    "column_attribute": (
        "SELECT table_id::text FROM column_attribute WHERE id::text = :id AND table_id <> '' "
        "UNION SELECT c.table_id::text FROM column__has_attribute h JOIN catalog_column c ON c.id = h.column_id "
        "WHERE h.attribute_id::text = :id"
    ),
    "sql_attribute": (
        "SELECT t.table_id::text FROM sql_attribute__sql a JOIN sql_query__table t ON t.sql_query_id = a.sql_query_id "
        "WHERE a.attribute_id::text = :id"
    ),
    "custom_analysis": (
        "SELECT t.table_id::text FROM custom_analysis__sql a JOIN sql_query__table t ON t.sql_query_id = a.sql_query_id "
        "WHERE a.analysis_id::text = :id"
    ),
    "sql": "SELECT table_id::text FROM sql_query__table WHERE sql_query_id::text = :id",
}


#: The same, for many objects at once: (object id, table id) pairs.
_OBJECTS_TABLES: dict[str, str] = {
    "term": "SELECT term_id::text AS oid, table_id::text AS tid FROM table__term WHERE term_id::text = ANY(:ids)",
    "sql_attribute": (
        "SELECT a.attribute_id::text AS oid, t.table_id::text AS tid FROM sql_attribute__sql a "
        "JOIN sql_query__table t ON t.sql_query_id = a.sql_query_id WHERE a.attribute_id::text = ANY(:ids)"
    ),
    "custom_analysis": (
        "SELECT a.analysis_id::text AS oid, t.table_id::text AS tid FROM custom_analysis__sql a "
        "JOIN sql_query__table t ON t.sql_query_id = a.sql_query_id WHERE a.analysis_id::text = ANY(:ids)"
    ),
}


def objects_tables(kind: str, object_ids: Iterable[Any]) -> dict[str, set[str]]:
    from auto_ontology.dal.session import store  # noqa: PLC0415

    ids = [str(i) for i in object_ids]
    out: dict[str, set[str]] = {}
    if not ids:
        return out
    for r in store().query_read(text(_OBJECTS_TABLES[kind]), {"ids": ids}):
        if r["tid"]:
            out.setdefault(r["oid"], set()).add(r["tid"])
    return out


def object_tables(kind: str, object_id: Any) -> set[str]:
    """The catalogue tables an object of ``kind`` touches (empty when it does not exist or touches none)."""
    from auto_ontology.dal.session import store  # noqa: PLC0415

    rows = store().query_read(text(_OBJECT_TABLES[kind]), {"id": str(object_id)})
    return {str(next(iter(r.values()))) for r in rows if next(iter(r.values()))}


def _deny(scope: TenantScope, requested: str) -> None:
    tenancy.record_denial(scope.user_id, scope.tenant_id, requested, "catalog")
    # 404, as for another organisation's database on the Data page: the object is not there for this person
    raise HTTPException(404, "Not found.")


def catalog_ids(database_names: Iterable[str]) -> dict[str, frozenset[str]]:
    """The catalogue ids of these databases (case-insensitive names), their schemas and their tables."""
    from auto_ontology.dal.session import store  # noqa: PLC0415

    key = tuple(sorted({n.casefold() for n in database_names}))
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < _TTL:
            return hit[1]
    rows = store().query_read(_CATALOG_SQL, {"names": list(key)}) if key else []
    ids = {
        "db_ids": frozenset(r["db_id"] for r in rows if r["db_id"]),
        "schema_ids": frozenset(r["schema_id"] for r in rows if r["schema_id"]),
        "table_ids": frozenset(r["table_id"] for r in rows if r["table_id"]),
    }
    with _lock:
        _cache[key] = (time.monotonic(), ids)
    return ids


def invalidate() -> None:
    """Forget cached catalogue ids (a database was added, removed or re-ingested)."""
    with _lock:
        _cache.clear()


async def tenant_scope(request: Request) -> TenantScope:
    """The caller's organisation and its catalogue, bound to this request. 401 without a person, 403 without an
    organisation. Async on purpose: the binding is made in the request's own context, which the route (and the
    thread a sync route runs in) inherits."""
    existing = getattr(request.state, "tenant_scope", None)
    if existing is not None:
        return existing
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not uid:
        raise HTTPException(401, "Sign in first.")
    tenant = await run_in_threadpool(tenancy.for_user, uid)
    if tenant is None:
        raise HTTPException(403, "Your account is not assigned to an organisation yet. Ask an administrator.")
    names = [d for d in tenant.databases() if d]
    ids = await run_in_threadpool(catalog_ids, names)
    scope = TenantScope(
        user_id=uid,
        tenant_id=tenant.tenant_id,
        database_names=frozenset(n.casefold() for n in names),
        db_ids=ids["db_ids"],
        schema_ids=ids["schema_ids"],
        table_ids=ids["table_ids"],
    )
    people = await run_in_threadpool(tenancy.people_of, tenant.tenant_id)
    users_dal.set_tenant_catalog({**ids, "people": people})
    request.state.tenant_scope = scope
    return scope


async def platform_admin_only(request: Request) -> str:
    """For what acts on every organisation at once: platform administrators only (``tenancy.is_platform_admin``)."""
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not uid:
        raise HTTPException(401, "Sign in first.")
    if not await run_in_threadpool(tenancy.is_platform_admin, uid):
        await run_in_threadpool(tenancy.record_denial, uid, None, request.url.path, "platform-admin")
        raise HTTPException(403, "Platform administrators only.")
    return uid


__all__ = ["TenantScope", "catalog_ids", "invalidate", "platform_admin_only", "tenant_scope"]
