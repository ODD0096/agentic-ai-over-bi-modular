"""The optimization store (spec 02 §7.7): additive platform-store tables, append-only, tenant-keyed.

Architectural decision (spec §7.7 "choose one model"): governed optimization runs are canonical in
``fpa_opt_run`` / ``fpa_opt_candidate``; the legacy ``fpa_scenario_run`` rows of ``kind='optimize'`` are written only
by the compatibility endpoint and are never read as a governed result. There is one authoritative copy of each
financial result: the candidate's verified figures, keyed by its hash.

- ``fpa_opt_eligibility``: the lever eligibility register — which spend is discretionary (opex) or contractually
  deferrable (capex), per entity and month range, with its evidence; PROPOSE / APPROVE / REVOKE rows (four-eyes).
- ``fpa_opt_problem`` + ``fpa_opt_problem_revision``: a decision problem and its immutable revisions (definition,
  hash, pinned baseline / scenario revision / eligibility version).
- ``fpa_opt_run``: one solve of one revision (statuses, hashes, solver build, resource use, the whole result).
- ``fpa_opt_candidate``: each option of a run with its lever values, verified figures and verification receipt.
- ``fpa_opt_submission``: one candidate handed to a person in Work (a draft proposal), and ``fpa_opt_decision``: the
  person's recorded decision on it.
- ``fpa_opt_request``: idempotency keys with the hash of the request they were used for.

Created with ``CREATE TABLE IF NOT EXISTS`` (no Alembic, as for the rest of the platform store); a trigger refuses
UPDATE and DELETE on every table.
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
    "fpa_opt_eligibility",
    "fpa_opt_problem",
    "fpa_opt_problem_revision",
    "fpa_opt_run",
    "fpa_opt_candidate",
    "fpa_opt_submission",
    "fpa_opt_decision",
    "fpa_opt_request",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS fpa_opt_eligibility (
    tenant_id text NOT NULL, id text NOT NULL,
    action text NOT NULL CHECK (action IN ('PROPOSE', 'APPROVE', 'REVOKE')), ref text,
    lever_kind text NOT NULL CHECK (lever_kind IN ('capex_defer', 'discretionary_opex_reduce')),
    entity_id text NOT NULL, period_from text NOT NULL, period_to text NOT NULL,
    max_amount_per_month double precision, max_share_pct double precision,
    basis text NOT NULL, label text NOT NULL, evidence_ref text NOT NULL, owner_role text NOT NULL,
    reason text NOT NULL, actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));
CREATE INDEX IF NOT EXISTS fpa_opt_eligibility_ref ON fpa_opt_eligibility (tenant_id, ref);

CREATE TABLE IF NOT EXISTS fpa_opt_problem (
    tenant_id text NOT NULL, id text NOT NULL, project_id text, title text NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_opt_problem_revision (
    tenant_id text NOT NULL, problem_id text NOT NULL, revision int NOT NULL,
    definition jsonb NOT NULL, definition_hash text NOT NULL, baseline_id text NOT NULL, base_hash text NOT NULL,
    source_fingerprint text NOT NULL, scenario_ref jsonb, eligibility_version text NOT NULL,
    validation jsonb NOT NULL, rationale text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, problem_id, revision),
    FOREIGN KEY (tenant_id, problem_id) REFERENCES fpa_opt_problem (tenant_id, id),
    FOREIGN KEY (tenant_id, baseline_id) REFERENCES fpa_simulation_baseline (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_opt_run (
    tenant_id text NOT NULL, id text NOT NULL, problem_id text NOT NULL, revision int NOT NULL,
    project_id text, baseline_id text NOT NULL, base_hash text NOT NULL, source_fingerprint text NOT NULL,
    eligibility_version text NOT NULL,
    run_status text NOT NULL CHECK (run_status IN ('COMPLETED', 'FAILED', 'TIMEOUT', 'CANCELED')),
    solver_status text NOT NULL, verification_status text NOT NULL, optimality_claim text NOT NULL,
    business_eligibility text NOT NULL, outcome text NOT NULL, input_hash text NOT NULL, result_hash text NOT NULL,
    immutable_run_hash text NOT NULL, engine_version text NOT NULL, solver_build jsonb NOT NULL,
    resource_usage jsonb NOT NULL, result jsonb NOT NULL, error_code text,
    idempotency_key text NOT NULL, request_hash text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, problem_id, revision) REFERENCES fpa_opt_problem_revision (tenant_id, problem_id, revision));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_opt_run_key ON fpa_opt_run (tenant_id, idempotency_key);
CREATE INDEX IF NOT EXISTS fpa_opt_run_problem ON fpa_opt_run (tenant_id, problem_id, created_at);

CREATE TABLE IF NOT EXISTS fpa_opt_candidate (
    tenant_id text NOT NULL, id text NOT NULL, run_id text NOT NULL, candidate_key text NOT NULL,
    objective text NOT NULL, primary_option boolean NOT NULL,
    status text NOT NULL CHECK (status IN ('VERIFIED', 'BLOCKED', 'NO_ACTION_REQUIRED', 'DUPLICATE')),
    duplicate_of text, dominated_by text, lever_values jsonb NOT NULL, verified jsonb NOT NULL,
    receipt jsonb NOT NULL, receipt_hash text NOT NULL, candidate_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, run_id) REFERENCES fpa_opt_run (tenant_id, id));
CREATE INDEX IF NOT EXISTS fpa_opt_candidate_run ON fpa_opt_candidate (tenant_id, run_id);

CREATE TABLE IF NOT EXISTS fpa_opt_submission (
    tenant_id text NOT NULL, id text NOT NULL, candidate_id text NOT NULL, run_id text NOT NULL,
    project_id text, work_item_id text NOT NULL, decision_owner text NOT NULL, candidate_hash text NOT NULL,
    receipt_hash text NOT NULL, status text NOT NULL CHECK (status IN ('DRAFT_PROPOSAL')),
    rationale text NOT NULL, submitted_by text NOT NULL, submitted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, candidate_id) REFERENCES fpa_opt_candidate (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_opt_submission_candidate ON fpa_opt_submission (tenant_id, candidate_id);

CREATE TABLE IF NOT EXISTS fpa_opt_decision (
    tenant_id text NOT NULL, id text NOT NULL, submission_id text NOT NULL,
    route text NOT NULL CHECK (route IN ('ACCEPT_AS_TARGET_INPUT', 'REQUEST_REVISION', 'REJECT')),
    reason text NOT NULL, business_override boolean NOT NULL, candidate_hash text NOT NULL,
    reverification jsonb NOT NULL, decided_by text NOT NULL, decided_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, submission_id) REFERENCES fpa_opt_submission (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_opt_decision_submission ON fpa_opt_decision (tenant_id, submission_id);

CREATE TABLE IF NOT EXISTS fpa_opt_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, operation text NOT NULL,
    actor text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key));

CREATE OR REPLACE FUNCTION fpa_opt_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION fpa_opt_append_only();"
    for t in APPEND_ONLY
)


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        from auto_ontology.server.simulation import store as sstore  # noqa: PLC0415

        sstore.ensure()  # the baseline table the revisions reference
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('fpa_optimization_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('fpa_optimization_ddl'))")
        _ready = True


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    ensure()
    return fstore.q(sql, args, one)


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    ensure()
    with fstore.tx() as cur:
        yield cur


j, sha256, event, next_id = fstore.j, fstore.sha256, fstore.event, fstore.next_id
