"""Read a tenant's own database, and describe it from the catalog.

Everything goes through the platform's connectors (any supported warehouse), picked by the tenant's catalog database
name, never through a hard-wired connection string. Queries are read-only: one SELECT/WITH statement.
"""

from __future__ import annotations

import math
import os
import re
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

from auto_ontology.connectors.registry import get_connectors, invalidate_connectors_cache

_BAD = re.compile(r"\b(insert|update|delete|merge|drop|alter|create|grant|revoke|truncate|copy|call|vacuum|"
                  r"refresh|lock|reset|listen|notify|prepare|execute|pg_sleep\w*|pg_read\w*|lo_\w+|dblink\w*)\b", re.I)
_lock = threading.Lock()


def _connector(database: str):
    for c in get_connectors():
        if str(c.database_name).casefold() == database.casefold():
            return c
    with _lock:  # a connection added after start-up: reload once
        invalidate_connectors_cache()
        for c in get_connectors():
            if str(c.database_name).casefold() == database.casefold():
                return c
    raise LookupError(f"No connection for database {database!r}")


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if hasattr(v, "item"):  # numpy scalar
        return _plain(v.item())
    return v


def guard(sql: str) -> str:
    """The statement without comments and a trailing semicolon, if it is one read-only SELECT/WITH; else ValueError."""
    q = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql or "", flags=re.S).strip().rstrip(";").strip()
    if not q.lower().startswith(("select", "with")) or ";" in q or _BAD.search(re.sub(r"'[^']*'", "''", q)):
        raise ValueError("Only one read-only SELECT statement is allowed")
    return q


def _env_number(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def query(database: str, sql: str, *, timeout_s: float | None = None, max_rows: int | None = None) -> list[dict[str, Any]]:
    """One read-only statement on the tenant's database, as plain records.

    Pack, tile, refresh, insight and prediction SQL all land here, AI-written tiles included, so the statement is held
    to read-only by more than the regex: on PostgreSQL it passes ``harness.sql_guard.check_read_only`` (what runs is
    the query regenerated from its checked syntax tree) and executes in a READ ONLY transaction that is always rolled
    back, with a total deadline (``AO_TENANT_QUERY_TIMEOUT_S``, default 60 s) and a row cap
    (``AO_TENANT_QUERY_MAX_ROWS``, default 200000) and byte budget (``AO_TENANT_QUERY_MAX_BYTES``, default 64 MB); a
    truncation is logged by the connector. Other engines get the regex guard plus the structural sqlglot check (one
    query, no write/DDL/session node) and the statement timeout where they support one.
    """
    q = guard(sql)
    timeout_s = timeout_s if timeout_s is not None else _env_number("AO_TENANT_QUERY_TIMEOUT_S", 60.0)
    max_rows = int(max_rows if max_rows is not None else _env_number("AO_TENANT_QUERY_MAX_ROWS", 200_000))
    connector = _connector(database)
    if callable(getattr(type(connector), "execute_read_only", None)):
        max_bytes = int(_env_number("AO_TENANT_QUERY_MAX_BYTES", 64 * 1024 * 1024))
        df, _truncated = connector.execute_read_only(q, timeout_s=timeout_s, max_rows=max_rows, max_bytes=max_bytes)
    else:
        from auto_ontology.harness.sql_guard import check_read_only_structure  # noqa: PLC0415 — imports this module

        check_read_only_structure(q, getattr(connector, "dialect", "") or "")
        if getattr(connector, "supports_statement_timeout", False):
            df = connector.execute(q, timeout_s=timeout_s)
        else:
            df = connector.execute(q)
    df = df.astype(object).where(df.notna(), None)
    return [{k: _plain(v) for k, v in r.items()} for r in df.to_dict(orient="records")]


def _catalog_dsn() -> str:
    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ.get("POSTGRES_PASSWORD", "")
    host = os.environ.get("POSTGRES_HOST", "postgres")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{pw}@{host}:{port}/{os.environ.get('POSTGRES_DATABASE', 'auto_ontology')}"


_schema_cache: dict[str, tuple[float, str, str]] = {}


def catalog_version(database: str) -> str:
    """When the catalog of this database was last pulled: stored generations are keyed by it."""
    with psycopg.connect(_catalog_dsn()) as c:
        row = c.execute("SELECT coalesce(pulled, created)::text FROM catalog_database WHERE name=%s", (database,)).fetchone()
    return row[0] if row else "none"


_schemas_cache: dict[str, tuple[float, str, frozenset[str]]] = {}


def catalogued_schemas(database: str) -> frozenset[str]:
    """The schemas of *database* its catalog holds (S-4: the only ones chat SQL may read). Cached per catalog version."""
    version = catalog_version(database)
    hit = _schemas_cache.get(database)
    if hit and hit[1] == version and time.time() - hit[0] < 600:
        return hit[2]
    with psycopg.connect(_catalog_dsn()) as c:
        rows = c.execute(
            "SELECT s.name FROM catalog_database d JOIN catalog_schema s ON s.database_id = d.id WHERE d.name = %s",
            (database,),
        ).fetchall()
    out = frozenset(str(r[0]) for r in rows if r[0])
    _schemas_cache[database] = (time.time(), version, out)
    return out


def schema_text(database: str, max_tables: int = 60) -> str:
    """The tenant's tables and columns with their catalog descriptions, for prompts."""
    hit = _schema_cache.get(database)
    version = catalog_version(database)
    if hit and hit[1] == version and time.time() - hit[0] < 600:
        return hit[2]
    with psycopg.connect(_catalog_dsn(), row_factory=dict_row) as c:
        rows = c.execute(
            """SELECT s.name AS schema_name, t.name AS table_name, t.description AS table_desc,
                      col.name AS column_name, col.data_type, coalesce(ca.description, col.description) AS column_desc
               FROM catalog_database d
               JOIN catalog_schema s ON s.database_id = d.id
               JOIN catalog_table t ON t.schema_id = s.id
               JOIN catalog_column col ON col.table_id = t.id
               LEFT JOIN column__has_attribute ha ON ha.column_id = col.id
               LEFT JOIN column_attribute ca ON ca.id = ha.attribute_id
               WHERE d.name = %s
               ORDER BY s.name, t.name, col.ordinal_position""",
            (database,),
        ).fetchall()
    tables: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = f"{r['schema_name']}.{r['table_name']}"
        t = tables.setdefault(key, {"desc": r["table_desc"], "cols": []})
        desc = (r["column_desc"] or "").split(".")[0][:90]
        t["cols"].append(f"{r['column_name']} {r['data_type'] or ''}" + (f" — {desc}" if desc else ""))
    out = []
    for name, t in list(tables.items())[:max_tables]:
        out.append(f"{name}: {(t['desc'] or '')[:220]}\n  " + "\n  ".join(t["cols"][:24]))
    text = "\n".join(out)
    _schema_cache[database] = (time.time(), version, text)
    return text


def tables(database: str) -> set[str]:
    """The tenant's tables as `schema.table` (lower case), from its catalog: the only tables an AI-made tile may read."""
    with psycopg.connect(_catalog_dsn()) as c:
        rows = c.execute(
            """SELECT s.name, t.name FROM catalog_database d
               JOIN catalog_schema s ON s.database_id = d.id
               JOIN catalog_table t ON t.schema_id = s.id
               WHERE d.name = %s""",
            (database,),
        ).fetchall()
    return {f"{s}.{t}".lower() for s, t in rows}


def table_descriptions(database: str) -> dict[str, str]:
    """The catalog's description of each of the tenant's tables (`schema.table`, lower case), where it has one."""
    with psycopg.connect(_catalog_dsn()) as c:
        rows = c.execute(
            """SELECT s.name, t.name, t.description FROM catalog_database d
               JOIN catalog_schema s ON s.database_id = d.id
               JOIN catalog_table t ON t.schema_id = s.id
               WHERE d.name = %s AND coalesce(t.description, '') <> ''""",
            (database,),
        ).fetchall()
    return {f"{s}.{t}".lower(): str(desc) for s, t, desc in rows}
