"""The Budget Submission store (Step 07 §6.1, §6.6): the canonical BU budget submissions of a budget cycle.

The legacy FP&A plan store (``fpa_plan``, ``fpa_budget_line``, ``fpa_submission``, ``fpa_target``) stays untouched: it
is read as reference only and nothing here writes it (BD-P04/P05/P06 are not patched in place; the new flow replaces
them). Work owns tasks, assignments and the G2/G3 human decisions (``decision_record``); this store holds the financial
content, its revisions and hashes, and projections that point at Work.

Append-only tables (a trigger refuses UPDATE and DELETE; a correction is a new row):

- ``finance_budget_cycle``: one per Work process — the approved target set it is bound to (package, revision, content
  hash, G1 decision), the FY calendar, the eligible business units, the pinned policy and the cycle's content hash.
- ``finance_budget_submission``: one per cycle and business unit — the accountable owner (from the ERP master data)
  and the Work task (``work_item``) that is the assignment's source of truth.
- ``finance_budget_revision``: an immutable revision of a unit's budget (content, ``content_hash``, ``line_set_hash``).
  Every save is a new revision; a submitted revision is never edited; a return opens a new one.
- ``finance_budget_line``: the revision's leaf lines, grain (tenant, revision, cost centre, account, period); entity,
  unit and planning line are derived on the server from the master data, never from the client. ``numeric(18,2)``,
  signed by profit effect (income positive, expense negative).
- ``finance_budget_review``: the lifecycle acts on a revision — SUBMITTED by its owner; ACCEPTED / RETURNED /
  EVIDENCE_REQUESTED by an independent FP&A reviewer.
- ``finance_budget_exception`` / ``finance_budget_exception_decision``: a typed per-unit exception and the Head of
  FP&A's decision on it (never a free-text note for several units; never a replacement amount).
- ``finance_budget_g2_manifest``: the frozen SubmissionCompletionManifest (expected = accepted ∪ waived, exact hashes).
- ``finance_budget_run``: a G3 calculation run on the exact G2-accepted candidate (input/result hashes, checks).
- ``finance_budget_gate``: what a passed gate recorded (G2_ACCEPTED, RECONCILED_DRAFT) bound to the Work decision,
  the post-gate review and the candidate hash.
- ``finance_budget_request``: idempotency keys with the hash of the request they were used for.

Tenancy by key (``tenant_id`` leads every primary key). ``CREATE TABLE IF NOT EXISTS`` in ``platform_store`` next to
Work and FP&A (no Alembic revision, as for the rest of the platform store).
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
    "finance_budget_cycle",
    "finance_budget_submission",
    "finance_budget_revision",
    "finance_budget_line",
    "finance_budget_review",
    "finance_budget_exception",
    "finance_budget_exception_decision",
    "finance_budget_g2_manifest",
    "finance_budget_run",
    "finance_budget_gate",
    "finance_budget_request",
)
REVIEW_KINDS = ("SUBMITTED", "ACCEPTED", "RETURNED", "EVIDENCE_REQUESTED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS finance_budget_cycle (
    tenant_id text NOT NULL, id text NOT NULL, project_id text NOT NULL, process_id text NOT NULL,
    fiscal_year int NOT NULL, currency text NOT NULL, target_package_id text NOT NULL,
    target_revision_id text NOT NULL, target_hash text NOT NULL, target_decision_id text,
    baseline_id text NOT NULL, baseline_hash text NOT NULL, policy_hash text NOT NULL,
    content jsonb NOT NULL, content_hash text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, process_id));

CREATE TABLE IF NOT EXISTS finance_budget_submission (
    tenant_id text NOT NULL, id text NOT NULL, cycle_id text NOT NULL, bu_id text NOT NULL, entity_id text NOT NULL,
    owner_id text NOT NULL, work_item_id text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, cycle_id, bu_id), UNIQUE (tenant_id, work_item_id),
    FOREIGN KEY (tenant_id, cycle_id) REFERENCES finance_budget_cycle (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_revision (
    tenant_id text NOT NULL, id text NOT NULL, submission_id text NOT NULL, revision_no int NOT NULL,
    parent_revision int, change_kind text NOT NULL, reason text NOT NULL, content jsonb NOT NULL,
    content_hash text NOT NULL, line_set_hash text NOT NULL, target_hash text NOT NULL, request_hash text,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, submission_id, revision_no),
    FOREIGN KEY (tenant_id, submission_id) REFERENCES finance_budget_submission (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_line (
    tenant_id text NOT NULL, revision_id text NOT NULL, entity_id text NOT NULL, bu_id text NOT NULL,
    cost_center_id text NOT NULL, account_id text NOT NULL, line text NOT NULL, period text NOT NULL,
    amount numeric(18,2) NOT NULL,
    PRIMARY KEY (tenant_id, revision_id, cost_center_id, account_id, period),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES finance_budget_revision (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_review (
    tenant_id text NOT NULL, id text NOT NULL, revision_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('SUBMITTED', 'ACCEPTED', 'RETURNED', 'EVIDENCE_REQUESTED')),
    actor text NOT NULL, actor_role text, reason text NOT NULL, content_hash text NOT NULL, event_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, revision_id) REFERENCES finance_budget_revision (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS finance_budget_review_once ON finance_budget_review (tenant_id, revision_id, kind);

CREATE TABLE IF NOT EXISTS finance_budget_exception (
    tenant_id text NOT NULL, id text NOT NULL, cycle_id text NOT NULL, bu_id text NOT NULL, reason_code text NOT NULL,
    detail text NOT NULL, evidence_refs jsonb NOT NULL DEFAULT '[]', proposed_treatment text NOT NULL,
    exposure jsonb NOT NULL, target_hash text NOT NULL, review_by date NOT NULL, proposed_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, cycle_id) REFERENCES finance_budget_cycle (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_exception_decision (
    tenant_id text NOT NULL, id text NOT NULL, exception_id text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('APPROVED', 'REJECTED')), decided_by text NOT NULL,
    reason text NOT NULL, event_id bigint, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, exception_id),
    FOREIGN KEY (tenant_id, exception_id) REFERENCES finance_budget_exception (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_g2_manifest (
    tenant_id text NOT NULL, id text NOT NULL, cycle_id text NOT NULL, manifest_no int NOT NULL,
    content jsonb NOT NULL, content_hash text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, cycle_id, manifest_no),
    FOREIGN KEY (tenant_id, cycle_id) REFERENCES finance_budget_cycle (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_run (
    tenant_id text NOT NULL, id text NOT NULL, cycle_id text NOT NULL, run_no int NOT NULL,
    manifest_id text NOT NULL, manifest_hash text NOT NULL, candidate_hash text NOT NULL, input_hash text NOT NULL,
    result_hash text NOT NULL, status text NOT NULL, engine_version text NOT NULL, output jsonb NOT NULL,
    checks jsonb NOT NULL, hard_failures jsonb NOT NULL DEFAULT '[]', submitted boolean NOT NULL DEFAULT false,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, cycle_id, run_no),
    FOREIGN KEY (tenant_id, cycle_id) REFERENCES finance_budget_cycle (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_gate (
    tenant_id text NOT NULL, id text NOT NULL, cycle_id text NOT NULL, gate_id text NOT NULL CHECK (gate_id IN ('G2', 'G3')),
    kind text NOT NULL CHECK (kind IN ('G2_ACCEPTED', 'RECONCILED_DRAFT')), candidate_hash text NOT NULL,
    ref_id text NOT NULL, work_decision_id text NOT NULL, gate_review_id text, decision_manifest_hash text,
    decider text NOT NULL, event_id bigint, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id), UNIQUE (tenant_id, cycle_id, gate_id, candidate_hash),
    FOREIGN KEY (tenant_id, cycle_id) REFERENCES finance_budget_cycle (tenant_id, id));

CREATE TABLE IF NOT EXISTS finance_budget_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, operation text NOT NULL,
    actor text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key));

CREATE OR REPLACE FUNCTION finance_budget_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION finance_budget_append_only();"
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
        from auto_ontology.server.targets import store as tstore  # noqa: PLC0415 — the cycle reads approved targets

        tstore.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('finance_budget_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('finance_budget_ddl'))")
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
