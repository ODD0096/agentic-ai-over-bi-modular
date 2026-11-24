"""The data an agent may read (owner, 20 Nov 2026: "I want to select data objects in the ontology or SQL sources here").

An administrator picks, per agent, the objects it may read: SQL sources (``table:<schema>.<table>`` of the
organisation's catalogued warehouse) and ontology objects (``term:<id>``, a business term of the semantic layer, which
stands for the tables it is defined on). Nothing picked: the agent reads every catalogued table, as before. Something
picked: ``query_data`` refuses a statement that reads a table outside the pick (harness/sidekick/tools.py). The pick is
the setting ``agent.<id>.data_objects`` (harness/sidekick/settings.py).
"""

from __future__ import annotations

import logging
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from starlette.concurrency import run_in_threadpool

from auto_ontology.server import tenancy

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_OBJECTS = 200


def _catalog() -> psycopg.Connection:
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    return psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row)  # noqa: SLF001


def options(database: str) -> dict[str, Any]:
    """What may be picked for one organisation's warehouse: its catalogued tables and its business terms."""
    with _catalog() as c:
        tables = c.execute(
            """SELECT s.name AS schema, t.name AS table, t.description FROM catalog_database d
               JOIN catalog_schema s ON s.database_id = d.id JOIN catalog_table t ON t.schema_id = s.id
               WHERE d.name = %s ORDER BY s.name, t.name""",
            (database,),
        ).fetchall()
        terms = c.execute(
            """SELECT tm.id, tm.name, tm.description, array_agg(DISTINCT s.name || '.' || t.name) AS tables
               FROM term tm JOIN table__term tt ON tt.term_id = tm.id JOIN catalog_table t ON t.id = tt.table_id
               JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id
               WHERE d.name = %s GROUP BY tm.id, tm.name, tm.description ORDER BY tm.name""",
            (database,),
        ).fetchall()
    return {
        "tables": [{"id": f"table:{r['schema']}.{r['table']}", "schema": r["schema"], "name": r["table"],
                    "description": r["description"] or ""} for r in tables],
        "ontology": [{"id": f"term:{r['id']}", "name": r["name"], "description": r["description"] or "",
                      "tables": sorted(r["tables"] or [])} for r in terms],
    }


def allowed_tables(database: str, objects: list[str]) -> set[str]:
    """The ``schema.table`` names (lower case) the picked objects cover: the tables themselves, and the tables each
    ontology object is defined on."""
    out = {o.split(":", 1)[1].lower() for o in objects if o.startswith("table:")}
    terms = [o.split(":", 1)[1] for o in objects if o.startswith("term:")]
    if terms:
        with _catalog() as c:
            rows = c.execute(
                """SELECT lower(s.name || '.' || t.name) AS t FROM table__term tt JOIN catalog_table t ON t.id = tt.table_id
                   JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id
                   WHERE d.name = %s AND tt.term_id = ANY(%s)""",
                (database, terms),
            ).fetchall()
        out |= {r["t"] for r in rows}
    return out


def outside_pick(database: str, objects: list[str], sql: str) -> list[str]:
    """The tables *sql* reads that the pick does not cover (empty: allowed). No pick: nothing is outside."""
    if not objects:
        return []
    from auto_ontology.harness import sql_guard  # noqa: PLC0415

    allowed = allowed_tables(database, objects)
    read = {f"{schema}.{name}" for _cat, schema, name in sql_guard.referenced_tables(sql) if schema}
    return sorted(t for t in read if t not in allowed)


@router.get("/admin/agents/data-objects")
async def data_objects(request: Request) -> dict[str, Any]:
    """The SQL sources and ontology objects of your organisation an agent's data rights can be narrowed to."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not await run_in_threadpool(tenancy.is_org_admin, uid, tenant.tenant_id):
        raise HTTPException(403, "Administrators of this organisation only.")
    if not tenant.catalog_database:
        return {"tables": [], "ontology": []}
    return await run_in_threadpool(options, tenant.catalog_database)
