"""The simulation store: additive to the FP&A store, no dual-write fork (spec 01 §7.3).

Identity stays in ``fpa_scenario`` (the canonical, legacy-compatible scenario row) and runs stay in
``fpa_scenario_run``; both get nullable columns only, so the legacy ``/api/fpa`` services keep reading and writing them
unchanged. New, append-only tables (a trigger refuses UPDATE and DELETE):

- ``fpa_simulation_baseline``: a frozen calculation input (the full resolved engine input, its hash, coverage, basis,
  status, limitations). A run replays from this row, never from the mutable plan.
- ``fpa_scenario_revision``: one immutable revision of a scenario (baseline, ordered engine deltas, the adjustments as
  entered, hashes, author, rationale). An edit is a new revision; a rebase is a new revision on another baseline.
- ``fpa_scenario_selection``: a person's choice of a draft scenario revision as a candidate for a target proposal
  (never an approval).
- ``fpa_simulation_request``: idempotency keys with the hash of the request they were used for.

Tenancy is by key: ``tenant_id`` leads every primary key. The tables live in ``platform_store`` next to Work's
(created with ``CREATE TABLE IF NOT EXISTS``: no Alembic revision, as for the rest of the platform store).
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
    "fpa_simulation_baseline",
    "fpa_scenario_revision",
    "fpa_scenario_selection",
    "fpa_simulation_request",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS fpa_simulation_baseline (
    tenant_id text NOT NULL, id text NOT NULL, fiscal_year int NOT NULL, actuals_cutoff text NOT NULL,
    source_plan_id text NOT NULL, source_plan_status text NOT NULL, source_plan_kind text NOT NULL,
    basis text NOT NULL CHECK (basis IN ('QUALIFIED_PLANNING_BRIDGE', 'APPROVED_OUTLOOK')),
    status text NOT NULL CHECK (status IN ('VALIDATED', 'QUALIFIED', 'BLOCKED')),
    coverage text NOT NULL CHECK (coverage IN ('COMPLETE', 'PARTIAL', 'NONE')),
    periods_calculated jsonb NOT NULL, periods_reported jsonb NOT NULL, periods_reported_covered jsonb NOT NULL,
    missing_reported jsonb NOT NULL DEFAULT '[]', bridge_periods jsonb NOT NULL DEFAULT '[]',
    base_hash text, source_fingerprint text NOT NULL, content_hash text NOT NULL,
    versions jsonb NOT NULL DEFAULT '{}', refs jsonb NOT NULL DEFAULT '{}', limitations jsonb NOT NULL DEFAULT '[]',
    blockers jsonb NOT NULL DEFAULT '[]', checks jsonb NOT NULL DEFAULT '[]', reporting_currency text,
    amount_unit text NOT NULL DEFAULT 'currency_units', engine_input jsonb, project_id text,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_simulation_baseline_content
    ON fpa_simulation_baseline (tenant_id, content_hash);

ALTER TABLE fpa_scenario ADD COLUMN IF NOT EXISTS project_id text;
ALTER TABLE fpa_scenario ADD COLUMN IF NOT EXISTS baseline_id text;
ALTER TABLE fpa_scenario ADD COLUMN IF NOT EXISTS sim_kind text;
ALTER TABLE fpa_scenario ADD COLUMN IF NOT EXISTS current_revision int;
ALTER TABLE fpa_scenario ADD COLUMN IF NOT EXISTS archived_at timestamptz;

CREATE TABLE IF NOT EXISTS fpa_scenario_revision (
    tenant_id text NOT NULL, scenario_id text NOT NULL, revision int NOT NULL, baseline_id text NOT NULL,
    base_hash text NOT NULL, deltas jsonb NOT NULL, assumptions jsonb NOT NULL, branch_hash text NOT NULL,
    revision_hash text NOT NULL, parent_revision int, rebased_from_baseline text, group_wide boolean NOT NULL,
    rationale text NOT NULL, author text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, scenario_id, revision),
    FOREIGN KEY (tenant_id, scenario_id) REFERENCES fpa_scenario (tenant_id, id),
    FOREIGN KEY (tenant_id, baseline_id) REFERENCES fpa_simulation_baseline (tenant_id, id));

ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS revision int;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS baseline_id text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS mode text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS run_status text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS base_hash text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS branch_hash text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS seed bigint;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS idempotency_key text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS request_hash text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS error_code text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS source_fingerprint text;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS versions jsonb;
ALTER TABLE fpa_scenario_run ADD COLUMN IF NOT EXISTS project_id text;
CREATE INDEX IF NOT EXISTS fpa_scenario_run_scenario ON fpa_scenario_run (tenant_id, scenario_id, created_at);

CREATE TABLE IF NOT EXISTS fpa_scenario_selection (
    tenant_id text NOT NULL, id text NOT NULL, project_id text NOT NULL, scenario_id text NOT NULL,
    revision int NOT NULL, run_id text NOT NULL, result_hash text NOT NULL, baseline_id text NOT NULL,
    target_proposal_ref text, status text NOT NULL CHECK (status IN ('CANDIDATE', 'WITHDRAWN')),
    rationale text NOT NULL, selected_by text NOT NULL, selected_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, scenario_id, revision) REFERENCES fpa_scenario_revision (tenant_id, scenario_id, revision));
CREATE INDEX IF NOT EXISTS fpa_scenario_selection_project ON fpa_scenario_selection (tenant_id, project_id);

CREATE TABLE IF NOT EXISTS fpa_simulation_request (
    tenant_id text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL, operation text NOT NULL,
    actor text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, idempotency_key));

CREATE OR REPLACE FUNCTION fpa_sim_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION fpa_sim_append_only();"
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
            c.execute("SELECT pg_advisory_lock(hashtext('fpa_simulation_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('fpa_simulation_ddl'))")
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
