"""The Target Processing store (Step 06 §7, §8.1–8.2): the canonical target package, never a second ledger.

The legacy ``fpa_target`` (plan, BU, line, amount) stays untouched: it cannot hold a versioned multi-metric target with
periods, units and allocations (TP-R10), and nothing here writes it. The figures a revision holds are the targets the
analyst proposed and what the engines computed from them, with the hashes of what they read.

Append-only tables (a trigger refuses UPDATE and DELETE; a correction is a new row):

- ``fpa_target_package``: one per project and fiscal year (the identity: project, process, FY, currency, pinned
  baseline at creation).
- ``fpa_target_revision``: an immutable revision — the canonical content (calendar, baseline reference, scope, policy,
  targets, allocations, assumptions, scenario/optimization references, conditions) and its ``content_hash``. Every
  save is a new revision; nothing edits an earlier one.
- ``fpa_target_line``: the revision's target rows, normalised with an explicit unique key (§7.3) so a query or a
  widget never reads an opaque blob for authorisation or aggregation.
- ``fpa_target_calc_run``: each calculation of a revision (comparisons, allocation tie-outs, controls, financial
  evaluation) with input and result hashes and the engine versions.
- ``fpa_target_decision``: the lifecycle acts on a revision (submitted to G1, approved for budget submissions by the
  G1 post-gate pass); returned/superseded are derived from Work and later revisions, never by updating a row.
- ``fpa_target_approval_link``: the G1 Work decision and review bound to the exact revision and its hash.
- ``fpa_target_request``: idempotency keys with the hash of the request they were used for.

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
    "fpa_target_package",
    "fpa_target_revision",
    "fpa_target_line",
    "fpa_target_calc_run",
    "fpa_target_decision",
    "fpa_target_approval_link",
    "fpa_target_request",
)
DECISIONS = ("SUBMITTED_TO_G1", "APPROVED_FOR_BUDGET_SUBMISSIONS")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fpa_target_package (
    tenant_id text NOT NULL, id text NOT NULL, project_id text NOT NULL, process_id text NOT NULL,
    fiscal_year int NOT NULL, currency text NOT NULL, baseline_id text NOT NULL, baseline_hash text NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_target_package_once
    ON fpa_target_package (tenant_id, project_id, fiscal_year);

CREATE TABLE IF NOT EXISTS fpa_target_revision (
    tenant_id text NOT NULL, id text NOT NULL, package_id text NOT NULL, revision_no int NOT NULL,
    parent_revision int, change_kind text NOT NULL, reason text NOT NULL,
    baseline_id text NOT NULL, baseline_hash text NOT NULL, calendar_hash text NOT NULL, scope_hash text NOT NULL,
    metric_set_hash text NOT NULL, policy_hash text NOT NULL, content jsonb NOT NULL, content_hash text NOT NULL,
    request_hash text, created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, package_id, revision_no),
    FOREIGN KEY (tenant_id, package_id) REFERENCES fpa_target_package (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_target_line (
    tenant_id text NOT NULL, revision_id text NOT NULL, fiscal_year int NOT NULL, metric_id text NOT NULL,
    scope_kind text NOT NULL CHECK (scope_kind IN ('GROUP', 'BUSINESS_UNIT')), entity_id text NOT NULL DEFAULT '',
    bu_id text NOT NULL DEFAULT '', period_key text NOT NULL, value numeric(18,2), value_status text NOT NULL
        CHECK (value_status IN ('PROPOSED', 'MISSING', 'ALLOCATED')),
    unit text NOT NULL, currency text, basis text NOT NULL, source_class text NOT NULL,
    PRIMARY KEY (tenant_id, revision_id, metric_id, scope_kind, entity_id, bu_id, period_key),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES fpa_target_revision (tenant_id, id));
CREATE INDEX IF NOT EXISTS fpa_target_line_metric ON fpa_target_line (tenant_id, metric_id, fiscal_year);

CREATE TABLE IF NOT EXISTS fpa_target_calc_run (
    tenant_id text NOT NULL, id text NOT NULL, revision_id text NOT NULL, run_no int NOT NULL,
    input_hash text NOT NULL, result_hash text NOT NULL, engine_versions jsonb NOT NULL, checks jsonb NOT NULL,
    hard_failures jsonb NOT NULL DEFAULT '[]', output jsonb NOT NULL, source_current boolean NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, revision_id, run_no),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES fpa_target_revision (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_target_decision (
    tenant_id text NOT NULL, id text NOT NULL, revision_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('SUBMITTED_TO_G1', 'APPROVED_FOR_BUDGET_SUBMISSIONS')),
    actor text NOT NULL, actor_role text, reason text NOT NULL, content_hash text NOT NULL, calc_run_id text,
    process_id text, work_decision_id text, event_id bigint, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES fpa_target_revision (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_target_decision_once ON fpa_target_decision (tenant_id, revision_id, kind);

CREATE TABLE IF NOT EXISTS fpa_target_approval_link (
    tenant_id text NOT NULL, revision_id text NOT NULL, work_decision_id text NOT NULL, gate_id text NOT NULL,
    gate_review_id text, decision_manifest_hash text, content_hash text NOT NULL, decider text NOT NULL,
    accepted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, revision_id, work_decision_id),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES fpa_target_revision (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_target_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, operation text NOT NULL,
    actor text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key));

CREATE OR REPLACE FUNCTION fpa_target_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION fpa_target_append_only();"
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
            c.execute("SELECT pg_advisory_lock(hashtext('fpa_target_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('fpa_target_ddl'))")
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
