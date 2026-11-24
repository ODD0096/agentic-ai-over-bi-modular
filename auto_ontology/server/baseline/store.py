"""The Financial Baseline store (Step 05 §7.2–7.3): references and reproducible results, never a second ledger.

No P&L or balance row is copied here: the warehouse stays the source and is read through the module's binding. A
package keeps what it *computed* from those rows (the KPI vectors, the bridge, the control receipts) with the hashes of
the exact rows it read, so a later read can prove whether the source changed (``409 STALE_BASELINE``).

Append-only tables (a trigger refuses UPDATE and DELETE; a correction is a new row):

- ``fpa_baseline``: one immutable Financial Baseline Package (scope, periods, source/metric/comparison versions, value
  classes, outlook state, results, the first control run, diagnostics, evidence manifest, hashes, initial status).
- ``fpa_baseline_control_run``: each deterministic control run on a package (the first at prepare, then rechecks).
- ``fpa_baseline_decision``: the human acts on a package — submitted for certification, certified or sent back by a
  Financial Controller, accepted for targets / sent back / rejected by the Head of FP&A. A package's status is derived
  from its decisions; nothing updates the package row.
- ``fpa_baseline_usage``: which consumer (a target package, a widget placement) pinned which exact version.
- ``fpa_baseline_request``: idempotency keys with the hash of the request they were used for.

Tenancy by key (``tenant_id`` leads every primary key). Created with ``CREATE TABLE IF NOT EXISTS`` in
``platform_store`` next to Work and FP&A (no Alembic revision, as for the rest of the platform store).
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.fpa import store as fstore

_lock = threading.Lock()
_ready = False

APPEND_ONLY = (
    "fpa_baseline",
    "fpa_baseline_control_run",
    "fpa_baseline_decision",
    "fpa_baseline_usage",
    "fpa_baseline_request",
)
STATUSES = ("DRAFT", "CHECKING", "BLOCKED_HARD", "NEEDS_REVIEW", "CANDIDATE_VALIDATED")
DECISIONS = (
    "SUBMITTED_FOR_CERTIFICATION",
    "CERTIFIED",
    "CERTIFICATION_SENT_BACK",
    "ACCEPTED_FOR_TARGETS",
    "SENT_BACK",
    "REJECTED",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS fpa_baseline (
    tenant_id text NOT NULL, id text NOT NULL, project_id text NOT NULL, process_id text,
    cutoff text NOT NULL, fiscal_year int NOT NULL, target_fiscal_year int,
    scope jsonb NOT NULL, scope_kind text NOT NULL CHECK (scope_kind IN ('GROUP', 'AUTHORIZED_SUBSET')),
    aggregation_method text NOT NULL, currency text NOT NULL, display_scale text, amount_unit text NOT NULL,
    periods jsonb NOT NULL, value_classes jsonb NOT NULL, source_versions jsonb NOT NULL,
    comparison_versions jsonb NOT NULL, metric_versions jsonb NOT NULL, outlook jsonb NOT NULL,
    allowed_use_class text NOT NULL, provenance jsonb NOT NULL, results jsonb NOT NULL, results_hash text NOT NULL,
    control_run_id text NOT NULL, controls jsonb NOT NULL, diagnostics jsonb NOT NULL DEFAULT '{}',
    manifest jsonb NOT NULL DEFAULT '{}',
    limitations jsonb NOT NULL DEFAULT '[]', source_hash text NOT NULL, content_hash text NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT', 'CHECKING', 'BLOCKED_HARD', 'NEEDS_REVIEW',
                                           'CANDIDATE_VALIDATED')),
    engine_version text NOT NULL, supersedes_id text, request_hash text,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_baseline_content ON fpa_baseline (tenant_id, project_id, content_hash);
CREATE INDEX IF NOT EXISTS fpa_baseline_project ON fpa_baseline (tenant_id, project_id, created_at DESC);

CREATE TABLE IF NOT EXISTS fpa_baseline_control_run (
    tenant_id text NOT NULL, id text NOT NULL, baseline_id text NOT NULL, run_no int NOT NULL,
    trigger text NOT NULL, checks jsonb NOT NULL, verdict text NOT NULL, hard_failures jsonb NOT NULL DEFAULT '[]',
    source_hash text NOT NULL, source_current boolean NOT NULL, receipt_hash text NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, baseline_id, run_no));

CREATE TABLE IF NOT EXISTS fpa_baseline_decision (
    tenant_id text NOT NULL, id text NOT NULL, baseline_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('SUBMITTED_FOR_CERTIFICATION', 'CERTIFIED', 'CERTIFICATION_SENT_BACK',
                                       'ACCEPTED_FOR_TARGETS', 'SENT_BACK', 'REJECTED')),
    actor text NOT NULL, actor_role text, reason text NOT NULL, content_hash text NOT NULL, control_run_id text,
    work_item_id text, decision_owner text, acknowledgements jsonb NOT NULL DEFAULT '{}', event_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, baseline_id) REFERENCES fpa_baseline (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_baseline_decision_once ON fpa_baseline_decision (tenant_id, baseline_id, kind);

CREATE TABLE IF NOT EXISTS fpa_baseline_usage (
    tenant_id text NOT NULL, id text NOT NULL, baseline_id text NOT NULL, content_hash text NOT NULL,
    consumer_kind text NOT NULL, consumer_ref text NOT NULL, actor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, baseline_id) REFERENCES fpa_baseline (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_baseline_usage_once
    ON fpa_baseline_usage (tenant_id, baseline_id, consumer_kind, consumer_ref);

CREATE TABLE IF NOT EXISTS fpa_baseline_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, operation text NOT NULL,
    actor text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key));

CREATE OR REPLACE FUNCTION fpa_baseline_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION fpa_baseline_append_only();"
    for t in APPEND_ONLY
)


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        fstore.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('fpa_baseline_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('fpa_baseline_ddl'))")
        _ready = True


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    ensure()
    return fstore.q(sql, args, one)


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    ensure()
    with fstore.tx() as cur:
        yield cur


row, j, sha256, event, next_id = (
    fstore.row,
    fstore.j,
    fstore.sha256,
    fstore.event,
    fstore.next_id,
)
