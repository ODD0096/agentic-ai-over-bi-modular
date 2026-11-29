"""Predictive Intelligence store: every table carries the tenant, every action leaves an audit event.

Lives in `platform_store` next to the tenants. Forecast values and audit events are append-only (a trigger refuses
UPDATE and DELETE), so a forecast a committee used can never be rewritten by a later model.
"""

from __future__ import annotations

import json
import logging
import threading
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy

logger = logging.getLogger(__name__)

_ready = False
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS pi_role (
    tenant_id text NOT NULL, user_id text NOT NULL, role text NOT NULL,
    assigned_by text NOT NULL, assigned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id, role));
CREATE TABLE IF NOT EXISTS pi_setting (
    tenant_id text PRIMARY KEY, config jsonb NOT NULL, updated_by text, updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_candidate (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, kind text NOT NULL, name text NOT NULL,
    business_definition text, target jsonb NOT NULL, proposal jsonb NOT NULL, feasibility jsonb,
    feasibility_status text NOT NULL DEFAULT 'not_verified', status text NOT NULL DEFAULT 'candidate',
    discovered_by text NOT NULL, discovered_at timestamptz NOT NULL DEFAULT now(), catalog_version text);
CREATE TABLE IF NOT EXISTS pi_spec (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, candidate_id bigint REFERENCES pi_candidate(id),
    name text NOT NULL, config jsonb NOT NULL, status text NOT NULL DEFAULT 'draft',
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    approved_by text, approved_at timestamptz);
CREATE TABLE IF NOT EXISTS pi_dataset (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    data_version text NOT NULL, rows int NOT NULL, first_period date, last_period date, path text NOT NULL,
    quality jsonb NOT NULL, quality_status text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_experiment (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    dataset_id bigint REFERENCES pi_dataset(id), status text NOT NULL, steps jsonb NOT NULL DEFAULT '[]',
    mlflow_experiment text, started_by text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz, error text, reason text);
CREATE TABLE IF NOT EXISTS pi_model_version (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    experiment_id bigint NOT NULL REFERENCES pi_experiment(id), version_label text NOT NULL, engine text NOT NULL,
    is_baseline boolean NOT NULL, params jsonb NOT NULL, metrics jsonb NOT NULL, evidence jsonb NOT NULL,
    artifact_path text, mlflow_run_id text, status text NOT NULL DEFAULT 'candidate',
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_validation (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, model_version_id bigint NOT NULL REFERENCES pi_model_version(id),
    checklist jsonb NOT NULL, conclusion text NOT NULL, reason text NOT NULL, validator text NOT NULL,
    at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_approval (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, model_version_id bigint NOT NULL REFERENCES pi_model_version(id),
    role text NOT NULL, decision text NOT NULL, reason text NOT NULL, by_user text NOT NULL,
    at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_deployment (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    model_version_id bigint NOT NULL REFERENCES pi_model_version(id), environment text NOT NULL DEFAULT 'production',
    status text NOT NULL, authorized_by text NOT NULL, reason text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz, ended_at timestamptz, ended_reason text);
CREATE TABLE IF NOT EXISTS pi_forecast_run (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    model_version_id bigint NOT NULL REFERENCES pi_model_version(id), deployment_id bigint REFERENCES pi_deployment(id),
    prediction_as_of date NOT NULL, data_version text NOT NULL, scenario_id text NOT NULL DEFAULT 'baseline',
    official boolean NOT NULL, created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    published_to text);
-- an official run's publication to the organisation's warehouse (M4 FF-PF-05, PF-P1-04): its own state, never swallowed —
-- pending until written, failed with the reason (retried), published with when; an exploratory run is never published
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS publication_status text;
-- the model file's SHA-256, checked before it is deserialized (M4 FF-PF-16, PF-P2-02)
ALTER TABLE pi_model_version ADD COLUMN IF NOT EXISTS artifact_sha256 text;
-- which process runs an experiment and when it last said it is alive (M4 FF-PF-17, PF-P2-01)
ALTER TABLE pi_experiment ADD COLUMN IF NOT EXISTS runner text;
ALTER TABLE pi_experiment ADD COLUMN IF NOT EXISTS heartbeat_at timestamptz;
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS publication_error text;
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS publication_attempts int NOT NULL DEFAULT 0;
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS published_at timestamptz;
UPDATE pi_forecast_run SET publication_status = CASE WHEN published_to IS NOT NULL THEN 'published' ELSE 'pending' END
 WHERE official AND publication_status IS NULL;
CREATE TABLE IF NOT EXISTS pi_forecast_value (
    forecast_run_id bigint NOT NULL REFERENCES pi_forecast_run(id), tenant_id text NOT NULL,
    target_date date NOT NULL, entity_type text NOT NULL, entity_id text NOT NULL, predicted_value double precision,
    lower_80 double precision, upper_80 double precision, lower_95 double precision, upper_95 double precision,
    unit text, PRIMARY KEY (forecast_run_id, target_date, entity_type, entity_id));
CREATE TABLE IF NOT EXISTS pi_explanation (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, model_version_id bigint NOT NULL REFERENCES pi_model_version(id),
    feature text NOT NULL, importance double precision NOT NULL, method text NOT NULL, note text);
CREATE TABLE IF NOT EXISTS pi_monitoring (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    model_version_id bigint REFERENCES pi_model_version(id), check_name text NOT NULL, status text NOT NULL,
    value double precision, threshold double precision, detail text NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pi_audit (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL,
    action text NOT NULL, object_type text NOT NULL, object_id text, detail jsonb NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS pi_audit_tenant ON pi_audit (tenant_id, at DESC);
CREATE TABLE IF NOT EXISTS pi_override (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, model_version_id bigint NOT NULL REFERENCES pi_model_version(id),
    criterion text NOT NULL, reason text NOT NULL, by_user text NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS pi_override_version ON pi_override (model_version_id);
-- at most one active deployment per prediction (deploy and rollback also lock the specification row)
DO $$ BEGIN
    CREATE UNIQUE INDEX IF NOT EXISTS pi_deployment_one_active ON pi_deployment (spec_id) WHERE status = 'active';
EXCEPTION WHEN unique_violation THEN
    RAISE WARNING 'pi_deployment holds more than one active deployment for a prediction; pi_deployment_one_active not created';
END $$;
CREATE OR REPLACE FUNCTION pi_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
DROP TRIGGER IF EXISTS pi_forecast_value_ro ON pi_forecast_value;
CREATE TRIGGER pi_forecast_value_ro BEFORE UPDATE OR DELETE ON pi_forecast_value FOR EACH ROW EXECUTE FUNCTION pi_append_only();
DROP TRIGGER IF EXISTS pi_audit_ro ON pi_audit;
CREATE TRIGGER pi_audit_ro BEFORE UPDATE OR DELETE ON pi_audit FOR EACH ROW EXECUTE FUNCTION pi_append_only();
DROP TRIGGER IF EXISTS pi_override_ro ON pi_override;
CREATE TRIGGER pi_override_ro BEFORE UPDATE OR DELETE ON pi_override FOR EACH ROW EXECUTE FUNCTION pi_append_only();
CREATE OR REPLACE VIEW approved_forecasts AS
    SELECT r.tenant_id, r.id AS forecast_run_id, r.spec_id, s.name AS prediction, r.model_version_id,
           mv.version_label AS model_version, r.prediction_as_of, r.data_version, r.scenario_id,
           v.target_date, v.entity_type, v.entity_id, v.predicted_value, v.lower_80, v.upper_80, v.lower_95, v.upper_95,
           v.unit, d.authorized_by, d.at AS authorized_at
    FROM pi_forecast_run r
    JOIN pi_forecast_value v ON v.forecast_run_id = r.id
    JOIN pi_spec s ON s.id = r.spec_id
    JOIN pi_model_version mv ON mv.id = r.model_version_id
    JOIN pi_deployment d ON d.id = r.deployment_id
    WHERE r.official;
"""


def _jsonable(v: Any) -> Any:
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        tenancy.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute(SCHEMA)
        _ready = True


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row, autocommit=True) as c:
        yield c


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    """One transaction: commits when the block ends, rolls back when it raises (store.q autocommits per statement)."""
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:
        with c.cursor() as cur:
            yield cur


def row(r: dict[str, Any] | None) -> dict[str, Any] | None:
    """A row read through tx(), in the same JSON-ready shape store.q returns."""
    return None if r is None else {k: _jsonable(v) for k, v in r.items()}


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    with conn() as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        rows = [{k: _jsonable(v) for k, v in r.items()} for r in cur.fetchall()]
    return (rows[0] if rows else None) if one else rows


def j(v: Any) -> str:
    return json.dumps(v, default=_jsonable)


def audit(tenant_id: str, actor: str, action: str, object_type: str, object_id: Any = None, detail: dict | None = None) -> None:
    q("INSERT INTO pi_audit (tenant_id, actor, action, object_type, object_id, detail) VALUES (%s,%s,%s,%s,%s,%s)",
      (tenant_id, actor, action, object_type, None if object_id is None else str(object_id), j(detail or {})))


DEFAULT_SETTINGS: dict[str, Any] = {
    # screening rule for history, a configurable proposal, not a fixed minimum
    "min_history_periods": 24,
    "hard_min_periods": 10,
    "interval_levels": [80, 95],
    "approval_expiry_days": {"2": 365, "3": 180},
    "drift_psi_alert": 0.25,
    "drift_psi_warn": 0.10,
    "freshness_days": 45,
    "review_after_days": 180,
}


def settings(tenant_id: str) -> dict[str, Any]:
    row = q("SELECT config FROM pi_setting WHERE tenant_id=%s", (tenant_id,), one=True)
    from . import policy  # the quality policy wins over the older settings row for the keys it owns (V3 slice 1)

    return {**DEFAULT_SETTINGS, **(row["config"] if row else {}), **policy.values(tenant_id)}


PI_TABLES = ("pi_override", "pi_monitoring", "pi_explanation", "pi_forecast_value", "pi_forecast_run", "pi_deployment", "pi_approval",
             "pi_validation", "pi_model_version", "pi_experiment", "pi_dataset", "pi_spec", "pi_candidate")


def reset_demo(tenant: tenancy.Tenant, actor: str) -> dict[str, int]:
    """Demo reset: removes every prediction object of a SYNTHETIC tenant (never a real one). The audit trail keeps
    everything that happened, plus the reset itself."""
    if not tenant.synthetic:
        raise PermissionError("Only a synthetic demo organisation can be reset.")
    counts: dict[str, int] = {}
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB)) as c:
        c.execute("ALTER TABLE pi_forecast_value DISABLE TRIGGER pi_forecast_value_ro")
        c.execute("ALTER TABLE pi_override DISABLE TRIGGER pi_override_ro")
        if c.execute("SELECT to_regclass('pi_widget') AS t").fetchone()[0]:
            counts["pi_widget"] = c.execute("DELETE FROM pi_widget WHERE tenant_id=%s", (tenant.tenant_id,)).rowcount
        # forecast explanations reference the runs (their own rows go with them: ON DELETE CASCADE)
        if c.execute("SELECT to_regclass('pi_explanation_run') AS t").fetchone()[0]:
            counts["pi_explanation_run"] = c.execute("DELETE FROM pi_explanation_run WHERE tenant_id=%s", (tenant.tenant_id,)).rowcount
        for t in PI_TABLES:
            counts[t] = c.execute(f"DELETE FROM {t} WHERE tenant_id=%s", (tenant.tenant_id,)).rowcount
        c.execute("ALTER TABLE pi_forecast_value ENABLE TRIGGER pi_forecast_value_ro")
        c.execute("ALTER TABLE pi_override ENABLE TRIGGER pi_override_ro")
        c.commit()
    try:
        # the published table belongs to the organisation's writer role (roadmap spec 0.5), not the superuser
        from .forecasts import writer_dsn  # noqa: PLC0415

        with psycopg.connect(writer_dsn(tenant.catalog_database), autocommit=True) as c:
            c.execute("DROP TABLE IF EXISTS predictive.approved_forecast")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Demo reset left predictive.approved_forecast in place: %s", exc)
    audit(tenant.tenant_id, actor, "demo_reset", "tenant", tenant.tenant_id, counts)
    return counts
