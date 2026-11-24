"""The canonical project facade's own rows (Step 04 §7), in ``platform_store`` next to the Work and FP&A tables.

One table only, because only one behaviour was missing: a creation request remembered with its idempotency key and the
hash of its canonical, authority-free content (S04-R4-05), so a retry returns the first result and a changed request
under the same key is refused with nothing written. Everything else reuses the Work and FP&A rows: the project
(``work_project``, whose ``owner_id`` is the validated project lead and ``created_by`` the creator — S04-R4-14), the
process and its pinned template version, the ``fpa_workspace`` compatibility reference, and the hash-chained
``work_event`` ledger for lead assignment, creation and closure. Append-only: a trigger refuses updates and deletes.
"""

from __future__ import annotations

import threading

import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.fpa import store as fpa_store
from auto_ontology.server.work import store as wstore

_lock = threading.Lock()
_ready = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS work_project_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, request jsonb NOT NULL,
    plan_hash text, template_key text NOT NULL, template_version_id text NOT NULL, template_hash text NOT NULL,
    project_id text NOT NULL, process_id text NOT NULL, workspace_id text, project_lead text NOT NULL,
    created_by text NOT NULL, readiness jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, project_id) REFERENCES work_project (tenant_id, id),
    FOREIGN KEY (tenant_id, process_id) REFERENCES process_instance (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS work_project_request_project ON work_project_request (tenant_id, project_id);
CREATE OR REPLACE FUNCTION work_project_request_ro() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'work_project_request is append-only'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS work_project_request_ro ON work_project_request;
CREATE TRIGGER work_project_request_ro BEFORE UPDATE OR DELETE ON work_project_request
    FOR EACH ROW EXECUTE FUNCTION work_project_request_ro();
"""


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        fpa_store.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('project_store_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('project_store_ddl'))")
        _ready = True


def q(sql: str, args: tuple | list = (), one: bool = False):  # noqa: ANN201 — the Work store's own return shape
    ensure()
    return wstore.q(sql, args, one)
