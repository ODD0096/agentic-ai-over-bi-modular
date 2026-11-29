"""The Budgeting & FP&A store (spec v2.0 M1; ADR-FPA-003): what people create in the planning module.

Source data — the general ledger, balances, commitments, HR aggregates, treasury — stays in the organisation's
warehouse and is read through the module's binding (``fpa/data.py``). This store holds the plan side: settings
versions, data scopes, plan versions and their lines, targets and submissions, drivers and recorded driver changes,
workforce and capex plans, scenario branches and runs, budget transfers, variance cases, the workspaces that link a
Work process to its financial artifact, frozen artifact snapshots for gates, and peer benchmarking.

Tenancy is by key: ``tenant_id`` is the first column of every primary key and every foreign key. Records that are
evidence (settings versions, driver changes, scenario runs, artifact snapshots, peer reviews and published peer
snapshots) are append-only: a trigger refuses UPDATE and DELETE. The tables live in ``platform_store`` next to Work's.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.work import store as wstore

_lock = threading.Lock()
_ready = False

APPEND_ONLY = ("fpa_settings_version", "fpa_module_state", "fpa_driver_change", "fpa_scenario_run",
               "fpa_artifact_snapshot", "fpa_peer_review", "fpa_peer_snapshot",
               "fpa_peer_proposal", "fpa_variance_case_rev")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fpa_settings_version (
    tenant_id text NOT NULL, version int NOT NULL, schema_version text NOT NULL, settings jsonb NOT NULL,
    hash text NOT NULL, reason text NOT NULL, changed_by text NOT NULL, changed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, version));

CREATE TABLE IF NOT EXISTS fpa_module_state (
    tenant_id text NOT NULL, version int NOT NULL, enabled boolean NOT NULL, checks jsonb NOT NULL DEFAULT '[]',
    settings_version int, reason text NOT NULL, actor text NOT NULL, rollback_to int,
    at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, version));

CREATE TABLE IF NOT EXISTS fpa_scope (
    tenant_id text NOT NULL, user_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('all', 'entity', 'bu', 'cost_center')), ref text NOT NULL DEFAULT '*',
    granted_by text NOT NULL, granted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id, kind, ref));

CREATE TABLE IF NOT EXISTS fpa_plan_snapshot (
    tenant_id text NOT NULL, plan_id text NOT NULL, input jsonb NOT NULL, input_hash text NOT NULL,
    cutoff text NOT NULL, how text NOT NULL, pinned_by text NOT NULL, pinned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, plan_id));
CREATE TABLE IF NOT EXISTS fpa_plan (
    tenant_id text NOT NULL, id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('budget', 'forecast', 'outlook')),
    fiscal_year int, name text NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'submitted', 'approved', 'published', 'superseded')),
    cutoff text, base_plan_id text, frozen_hash text, totals jsonb NOT NULL DEFAULT '{}',
    synthetic boolean NOT NULL DEFAULT false, created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    approved_by text, approved_at timestamptz, published_by text, published_at timestamptz,
    version int NOT NULL DEFAULT 1, PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_budget_line (
    tenant_id text NOT NULL, plan_id text NOT NULL, entity_id text NOT NULL, bu_id text NOT NULL,
    cost_center_id text NOT NULL, account_id text NOT NULL, line text NOT NULL, period text NOT NULL,
    amount numeric(18,2) NOT NULL, owner_email text, updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(), version int NOT NULL DEFAULT 1,
    PRIMARY KEY (tenant_id, plan_id, entity_id, bu_id, cost_center_id, account_id, period),
    FOREIGN KEY (tenant_id, plan_id) REFERENCES fpa_plan (tenant_id, id));
CREATE INDEX IF NOT EXISTS fpa_budget_line_bu ON fpa_budget_line (tenant_id, plan_id, bu_id);

CREATE TABLE IF NOT EXISTS fpa_target (
    tenant_id text NOT NULL, plan_id text NOT NULL, bu_id text NOT NULL, line text NOT NULL,
    amount numeric(18,2) NOT NULL, set_by text NOT NULL, set_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, plan_id, bu_id, line), FOREIGN KEY (tenant_id, plan_id) REFERENCES fpa_plan (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_submission (
    tenant_id text NOT NULL, plan_id text NOT NULL, bu_id text NOT NULL, owner_email text,
    state text NOT NULL CHECK (state IN ('not_started', 'in_progress', 'submitted', 'returned', 'accepted')),
    due date, submitted_at timestamptz, submitted_by text, note text, version int NOT NULL DEFAULT 1,
    PRIMARY KEY (tenant_id, plan_id, bu_id), FOREIGN KEY (tenant_id, plan_id) REFERENCES fpa_plan (tenant_id, id));
-- a submission may state its bottom-up total for the target's line when it has no budget lines (e.g. EBITDA level)
ALTER TABLE fpa_submission ADD COLUMN IF NOT EXISTS line text;
ALTER TABLE fpa_submission ADD COLUMN IF NOT EXISTS submitted_amount numeric(18,2);

CREATE TABLE IF NOT EXISTS fpa_driver (
    tenant_id text NOT NULL, driver_id text NOT NULL, entity_id text NOT NULL DEFAULT '*', name text NOT NULL,
    section text NOT NULL, unit text NOT NULL, owner_role text, min_value double precision,
    max_value double precision, exposure text, source text, status text NOT NULL DEFAULT 'active',
    PRIMARY KEY (tenant_id, driver_id, entity_id));

CREATE TABLE IF NOT EXISTS fpa_driver_value (
    tenant_id text NOT NULL, plan_id text NOT NULL, driver_id text NOT NULL, entity_id text NOT NULL,
    period text NOT NULL, value double precision NOT NULL,
    PRIMARY KEY (tenant_id, plan_id, driver_id, entity_id, period),
    FOREIGN KEY (tenant_id, plan_id) REFERENCES fpa_plan (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_driver_change (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, plan_id text NOT NULL, driver_id text NOT NULL,
    entity_id text NOT NULL, period_from text NOT NULL, old_value double precision, new_value double precision NOT NULL,
    reason text NOT NULL, actor text NOT NULL, impact jsonb NOT NULL DEFAULT '{}', input_hash text,
    recorded_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS fpa_workforce_plan (
    tenant_id text NOT NULL, plan_id text NOT NULL, entity_id text NOT NULL, bu_id text NOT NULL,
    department text NOT NULL, period text NOT NULL, hires double precision NOT NULL DEFAULT 0,
    exits double precision NOT NULL DEFAULT 0, transfers_in double precision NOT NULL DEFAULT 0,
    transfers_out double precision NOT NULL DEFAULT 0, cost_per_fte_month double precision NOT NULL,
    benefits_pct double precision NOT NULL DEFAULT 0, bonus_pct double precision NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, plan_id, entity_id, bu_id, department, period));

CREATE TABLE IF NOT EXISTS fpa_capex_plan (
    tenant_id text NOT NULL, plan_id text NOT NULL, entity_id text NOT NULL, period text NOT NULL,
    project text NOT NULL, amount numeric(18,2) NOT NULL,
    PRIMARY KEY (tenant_id, plan_id, entity_id, period, project));

CREATE TABLE IF NOT EXISTS fpa_scenario (
    tenant_id text NOT NULL, id text NOT NULL, name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('base', 'upside', 'downside', 'custom')),
    base_plan_id text NOT NULL, base_hash text NOT NULL, deltas jsonb NOT NULL DEFAULT '[]', branch_hash text NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'saved', 'submitted', 'decided', 'withdrawn')),
    owner text NOT NULL, note text, created_at timestamptz NOT NULL DEFAULT now(), version int NOT NULL DEFAULT 1,
    PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_scenario_run (
    tenant_id text NOT NULL, id text NOT NULL, scenario_id text,
    kind text NOT NULL CHECK (kind IN ('preview', 'sensitivity', 'two_way', 'montecarlo', 'optimize', 'stress')),
    input_hash text NOT NULL, result_hash text NOT NULL, engine_version text NOT NULL, config jsonb NOT NULL,
    summary jsonb NOT NULL, result jsonb NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_transfer (
    tenant_id text NOT NULL, id text NOT NULL, source_code text NOT NULL, dest_code text NOT NULL,
    amount numeric(18,2) NOT NULL CHECK (amount > 0), reason text NOT NULL,
    state text NOT NULL CHECK (state IN ('requested', 'approved', 'rejected', 'applied', 'cancelled')),
    requested_by text NOT NULL, requested_at timestamptz NOT NULL DEFAULT now(), decided_by text,
    decided_at timestamptz, process_id text, before jsonb, after jsonb, version int NOT NULL DEFAULT 1,
    idempotency_key text, PRIMARY KEY (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_transfer_idem ON fpa_transfer (tenant_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS fpa_variance_case (
    tenant_id text NOT NULL, id text NOT NULL, period text NOT NULL, entity_id text NOT NULL, bu_id text,
    account_id text, line text NOT NULL, actual numeric(18,2), budget numeric(18,2), variance numeric(18,2),
    material boolean NOT NULL DEFAULT false,
    state text NOT NULL CHECK (state IN ('open', 'explained', 'reviewed', 'closed')),
    owner_email text, explanation text, evidence jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    version int NOT NULL DEFAULT 1, PRIMARY KEY (tenant_id, id));

-- the cockpit's variance cases (FF-V-08a, VE-P1-05): the case keeps the figures of its newest revision; every
-- revision is kept in fpa_variance_case_rev (append-only) with the hash of the source figures it was made from, and an
-- explanation written against an earlier revision is kept and marked stale, never overwritten
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS revision int NOT NULL DEFAULT 1;
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS source_hash text;
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS comparison text;
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS materiality jsonb NOT NULL DEFAULT '{}';
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS stale boolean NOT NULL DEFAULT false;
-- the WS4 review of a case (FF-V-08b): reasons marked supported or unexplained, the commentary and its sources, the
-- budget owner's question and answer, the Head of FP&A's acceptance (G1) or return, and the history of every step
ALTER TABLE fpa_variance_case ADD COLUMN IF NOT EXISTS review jsonb NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS fpa_variance_case_rev (
    tenant_id text NOT NULL, case_id text NOT NULL, revision int NOT NULL, actual numeric(18,4),
    budget numeric(18,4), variance numeric(18,4), material boolean NOT NULL, source_hash text NOT NULL,
    comparison text, materiality jsonb NOT NULL DEFAULT '{}', reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, case_id, revision));

CREATE TABLE IF NOT EXISTS fpa_workspace (
    tenant_id text NOT NULL, id text NOT NULL, template_key text NOT NULL, project_id text, process_id text,
    title text NOT NULL, fiscal_year int, period_start text, period_end text, actuals_cutoff text,
    entity_scope jsonb NOT NULL DEFAULT '[]', currency text, reference_ids jsonb NOT NULL DEFAULT '[]',
    artifact jsonb NOT NULL DEFAULT '{}', wizard jsonb NOT NULL DEFAULT '{}', status text NOT NULL DEFAULT 'active',
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), idempotency_key text,
    PRIMARY KEY (tenant_id, id));
CREATE UNIQUE INDEX IF NOT EXISTS fpa_workspace_idem ON fpa_workspace (tenant_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS fpa_workspace_process ON fpa_workspace (tenant_id, process_id);

CREATE TABLE IF NOT EXISTS fpa_artifact_snapshot (
    tenant_id text NOT NULL, id text NOT NULL, kind text NOT NULL, ref text NOT NULL, content_hash text NOT NULL,
    totals jsonb NOT NULL DEFAULT '{}', content jsonb NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, id));
CREATE INDEX IF NOT EXISTS fpa_artifact_ref ON fpa_artifact_snapshot (tenant_id, kind, ref, created_at);

CREATE TABLE IF NOT EXISTS fpa_peer_company (
    tenant_id text NOT NULL, id text NOT NULL, name text NOT NULL, ticker text, cik text, sector text NOT NULL,
    subsector text, country text, fiscal_year_end text, synthetic boolean NOT NULL, source jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_peer_fact (
    tenant_id text NOT NULL, id text NOT NULL, company_id text NOT NULL, fiscal_year int NOT NULL,
    concept text NOT NULL, tag text, value double precision, unit text, period_start date, period_end date,
    accn text, form text, filed date, vintage int NOT NULL DEFAULT 1, source_url text, response_sha256 text,
    extraction_status text NOT NULL, review_status text NOT NULL, synthetic boolean NOT NULL,
    PRIMARY KEY (tenant_id, id), FOREIGN KEY (tenant_id, company_id) REFERENCES fpa_peer_company (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_peer_basket (
    tenant_id text NOT NULL, id text NOT NULL, name text NOT NULL, sector text NOT NULL, synthetic boolean NOT NULL,
    members jsonb NOT NULL DEFAULT '[]', status text NOT NULL CHECK (status IN ('draft', 'reviewed', 'published')),
    version int NOT NULL DEFAULT 1, created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id));

CREATE TABLE IF NOT EXISTS fpa_peer_review (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, subject_kind text NOT NULL, subject_id text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('confirmed', 'excluded', 'needs_correction', 'reopened')),
    reason text NOT NULL, actor text NOT NULL, at timestamptz NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS fpa_peer_snapshot (
    tenant_id text NOT NULL, id text NOT NULL, basket_id text NOT NULL, fiscal_year int NOT NULL,
    content jsonb NOT NULL, content_hash text NOT NULL, published_by text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, id));

-- the peer analyst's notes for a reviewer: a proposal only, never a review (agents read and propose)
CREATE TABLE IF NOT EXISTS fpa_peer_proposal (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, basket_id text NOT NULL, basket_version int NOT NULL,
    agent_id text NOT NULL, notes jsonb NOT NULL, summary text NOT NULL DEFAULT '', status text NOT NULL,
    model_error text, requested_by text NOT NULL, at timestamptz NOT NULL DEFAULT now());

CREATE OR REPLACE FUNCTION fpa_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION fpa_append_only();"
    for t in APPEND_ONLY
)


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        wstore.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('fpa_store_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('fpa_store_ddl'))")
        _ready = True


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    ensure()
    return wstore.q(sql, args, one)


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    ensure()
    with wstore.tx() as cur:
        yield cur


row, rows, j, sha256, event = wstore.row, wstore.rows, wstore.j, wstore.sha256, wstore.event


def next_id(cur: psycopg.Cursor, tenant_id: str, table: str, prefix: str) -> str:
    """The next readable id of a table for one tenant (e.g. ``sc-00003``), serialised per tenant and table."""
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"fpa_id:{tenant_id}:{table}",))
    n = cur.execute(f"SELECT count(*) AS n FROM {table} WHERE tenant_id=%s", (tenant_id,)).fetchone()["n"]  # noqa: S608
    return f"{prefix}-{n + 1:05d}"
