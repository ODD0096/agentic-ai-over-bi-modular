"""Corvane Energy Group (fictional): undo the Treasury tutorial of Admin → Data operations, so it can be followed again.

Removes what the tutorial made — the pipeline definition(s) reading ``corvane_treasury``, the warehouse schema they
loaded, the connection and its catalog graph, and the database from Corvane's added sources — then creates the
treasury database again (``gen_corvane_treasury.py``). The recorded runs stay: ``data_pipeline_run`` is append-only.

    docker exec -i auto-ontology python - < dev_tools/reset_treasury_tutorial.py
then, from the worktree, ``gen_corvane_treasury.py`` as its docstring says. Dagster reloads and the catalog reads the
warehouse again.
"""

import os

import httpx
import psycopg

from auto_ontology.data_ops import dagster_client
from auto_ontology.data_ops.db import connect
from auto_ontology.server import tenancy
from auto_ontology.server.connections import service

TENANT, DB = "corvane_energy_group", "corvane_treasury"

with connect("platform_store") as c:
    c.execute("CREATE TABLE IF NOT EXISTS data_pipeline (tenant_id text, pipeline_id text, source_db text, "
              "target_schema text)")
    gone = c.execute("DELETE FROM data_pipeline WHERE tenant_id = %s AND source_db = %s RETURNING target_schema",
                     (TENANT, DB)).fetchall()
warehouse = next(t for t in tenancy.all_tenants() if t.tenant_id == TENANT).catalog_database
with connect(warehouse) as c:
    for r in gone:
        c.execute(f'DROP SCHEMA IF EXISTS "{r["target_schema"]}" CASCADE')
print("pipelines removed:", len(gone), "schemas dropped:", ", ".join(r["target_schema"] for r in gone) or "none")
print("connection:", "removed" if service.delete_connection(DB) else "none")
with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
    c.execute("UPDATE tenant_setup SET added_sources = (SELECT coalesce(jsonb_agg(x), '[]'::jsonb) FROM "
              "jsonb_array_elements(added_sources) x WHERE x <> to_jsonb(%s::text)) WHERE tenant_id = %s", (DB, TENANT))
tenancy.invalidate()
print("source removed from", TENANT, "- now run dev_tools/gen_corvane_treasury.py to create the database again")

# Dagster forgets the pipeline's assets and job; the catalog reads the warehouse again without the dropped schema
try:
    dagster_client.reload()
    print("Dagster: definitions reloaded")
except dagster_client.DagsterUnavailable as exc:
    print("Dagster:", exc)
ingest = os.environ.get("INGESTION_SERVICE_URL", "http://ingestion-service:3002").rstrip("/")
print("catalog:", httpx.post(f"{ingest}/ingest", json={"database": warehouse}, timeout=30).status_code)
