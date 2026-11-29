"""Forecast runs, the Forecast Explorer, the model passport and monitoring.

A forecast run uses one pinned model version. Official runs come only from the version in production (an active
deployment of a tier 2 or 3 specification); any other run is exploratory and labelled so. Forecast values are
append-only: a newer model never rewrites a forecast someone already used. Official runs are also published into the
tenant's own database (schema `predictive`) so the chat and dashboards can query them like any other table.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
import psycopg
from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import dataset, engines, governance, store, tracking

logger = logging.getLogger(__name__)


def active_deployment(tenant_id: str, spec_id: int) -> dict[str, Any] | None:
    return store.q("SELECT * FROM pi_deployment WHERE tenant_id=%s AND spec_id=%s AND status='active' ORDER BY at DESC LIMIT 1",
                   (tenant_id, spec_id), one=True)


_cols_ready = False
_cols_lock = threading.Lock()
# additive: the record of an official refit (approved and refitted form, their hashes, the sanity bounds, the artifact hash)
RUN_COLUMNS = "ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS refit jsonb;"
DEFAULT_MAX_MULTIPLE = 3.0


def _ensure_columns() -> None:
    global _cols_ready
    if _cols_ready:
        return
    with _cols_lock:
        if not _cols_ready:
            with store.tx() as cur:
                cur.execute(RUN_COLUMNS)
            _cols_ready = True


def max_multiple(spec_cfg: dict[str, Any], settings: dict[str, Any]) -> float:
    """The sanity bound for an official refit: no forecast month above N × the largest value in the history. Set per
    prediction (`refit_max_multiple` in its configuration) or per tenant (the same key in the settings); default 3."""
    v = spec_cfg.get("refit_max_multiple") or settings.get("refit_max_multiple") or DEFAULT_MAX_MULTIPLE
    return float(v)


def _previous_frame(ds: dict[str, Any] | None) -> pd.DataFrame | None:
    try:
        return dataset.load_dataset(ds["path"]) if ds and ds.get("path") else None
    except Exception:  # noqa: BLE001 — an earlier snapshot that cannot be read only removes the restatement check
        return None


def _fresh_dataset(tenant: tenancy.Tenant, spec: dict[str, Any], pinned_ds: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Rebuild the feature frame point-in-time (only periods known now) with the same target and drivers, and record it as
    a dataset version when its data hash (target and drivers) differs from the one the version was trained on. A missing
    month refuses the run: the engines read months on the calendar, so a gap would shift every season silently."""
    cfg = spec["config"]
    lag = int(cfg.get("availability_lag_days", 0))
    try:
        target = dataset.check_target(tenant.catalog_database, cfg["target"])
        df, info = dataset.series(tenant.catalog_database, target, lag)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(409, f"The official run is refused: the series could not be rebuilt from the data ({exc}).") from exc
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    df = df[pd.to_datetime(df["available_at"]) <= now].reset_index(drop=True)
    if len(df) < 6:
        raise HTTPException(409, "The official run is refused: too few periods are known today to refit the model.")
    try:
        df, _ = dataset.calendar(df, "refuse")
    except dataset.GapError as exc:
        raise HTTPException(409, f"The official run is refused: the data known today has gaps ({exc}). Fill or correct the "
                                 "missing months at the source, or run an exploratory forecast.") from exc
    settings = store.settings(tenant.tenant_id)
    qual = dataset.quality(df, settings, info, previous=_previous_frame(pinned_ds))
    if qual["status"] == "fail":
        failed = ", ".join(c["check"] for c in qual["checks"] if c["status"] == "fail")
        raise HTTPException(409, f"The official run is refused: the data quality gate fails on the current data ({failed}).")
    drivers = cfg.get("drivers") or []
    if drivers:
        try:
            df = dataset.with_drivers(tenant.catalog_database, df, drivers, lag)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(409, f"The official run is refused: the drivers could not be rebuilt ({exc}).") from exc
        qual = dataset.add_checks(qual, dataset.driver_checks(df, settings))
        if qual["status"] == "fail":
            raise HTTPException(409, "The official run is refused: a driver fails the data quality gate.")
    version, path = dataset.store_dataset(tenant.tenant_id, spec["id"], df)
    if version == pinned_ds["data_version"]:
        return df, pinned_ds
    ds = store.q("SELECT * FROM pi_dataset WHERE tenant_id=%s AND spec_id=%s AND data_version=%s ORDER BY id DESC LIMIT 1",
                 (tenant.tenant_id, spec["id"], version), one=True)
    if not ds:
        ds = store.q("""INSERT INTO pi_dataset (tenant_id, spec_id, data_version, rows, first_period, last_period, path, quality, quality_status)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                     (tenant.tenant_id, spec["id"], version, len(df), df["period"].min().date(), df["period"].max().date(), path,
                      store.j({**qual, "source": info, "purpose": "official forecast run"}), qual["status"]), one=True)
    return df, ds


def version_model(tenant_id: str, mv: dict[str, Any]) -> Any:
    """A version's model, its file checked against the recorded SHA-256 before it is deserialized (PF-P2-02). A version
    written before hashes were kept gets its hash recorded on first use (audited), and is checked from then on."""
    sha = mv.get("artifact_sha256")
    if not sha:
        sha = _file_sha256(mv["artifact_path"])
        if store.q("UPDATE pi_model_version SET artifact_sha256=%s WHERE id=%s AND artifact_sha256 IS NULL RETURNING id",
                   (sha, mv["id"]), one=True):
            store.audit(tenant_id, "system", "model_artifact_hash_recorded", "model_version", mv["id"], {"sha256": sha})
        else:  # recorded meanwhile by another reader: check against that one
            sha = store.q("SELECT artifact_sha256 FROM pi_model_version WHERE id=%s", (mv["id"],), one=True)["artifact_sha256"]
    try:
        return engines.load(mv["artifact_path"], sha)
    except engines.ArtifactIntegrityError:
        store.audit(tenant_id, "system", "model_artifact_refused", "model_version", mv["id"], {"expected": sha})
        raise


def _file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _value_row(r: pd.Series) -> list[float | None]:
    return [None if (x is None or (isinstance(x, float) and math.isnan(x))) else float(x)
            for x in (r["mean"], r["lo80"], r["hi80"], r["lo95"], r["hi95"])]


def target_hash(cfg: dict[str, Any]) -> str:
    """The fingerprint of a specification's target and horizon: what a model version was trained to predict."""
    import json  # noqa: PLC0415

    keep = {"target": cfg.get("target"), "horizon_months": cfg.get("horizon_months")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _refuse(tenant: tenancy.Tenant, actor: str, spec_id: int, mv_id: int, why: str) -> HTTPException:
    """A refused run is recorded in the audit trail (PF-P0-01), then refused (409)."""
    store.audit(tenant.tenant_id, actor, "forecast_refused", "spec", spec_id, {"model_version_id": mv_id, "why": why})
    return HTTPException(409, why)


def run_forecast(tenant: tenancy.Tenant, actor: str, spec_id: int, mv_id: int | None = None, *, system: bool = False) -> dict[str, Any]:
    """One forecast run. Official (from the version in production) needs the role forecast operator, approver or
    administrator; exploratory needs a model role. `system=True` is the scheduled path, callable from code only (no route
    passes it): it may make the official run only, recorded as governance.SYSTEM_ACTOR.

    The run is written whole or not at all: its fitted model is saved first, then the run row and every forecast value
    are inserted in one transaction, so a crash never leaves a partial run visible."""
    if system:
        actor = governance.SYSTEM_ACTOR
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s AND tenant_id=%s", (spec_id, tenant.tenant_id), one=True)
    if not spec:
        raise ValueError("No such specification")
    governance.expire_deployments(tenant.tenant_id)
    dep = active_deployment(tenant.tenant_id, spec_id)
    if mv_id is None:
        if not dep:
            raise ValueError("No version is in production: choose a version to run an exploratory forecast.")
        mv_id = dep["model_version_id"]
    mv = store.q("SELECT * FROM pi_model_version WHERE id=%s AND tenant_id=%s", (mv_id, tenant.tenant_id), one=True)
    if not mv:
        raise ValueError("No such model version")
    # PF-P0-01 (M3 FF-PF-01): a model version runs only under its own specification — its target, unit, grain and
    # drivers are that specification's. Refused before any artifact is loaded, any model runs or anything is written.
    if int(mv["spec_id"]) != int(spec_id):
        raise _refuse(tenant, actor, spec_id, mv_id,
                      f"Model version {mv_id} belongs to another specification ({mv['spec_id']}), not to specification "
                      f"{spec_id}: a forecast runs only with a version of its own specification.")
    ds0 = store.q("SELECT spec_id FROM pi_dataset WHERE id=%s AND tenant_id=%s",
                  ((mv.get("evidence") or {}).get("dataset_id"), tenant.tenant_id), one=True)
    if not ds0 or int(ds0["spec_id"]) != int(spec_id):
        raise _refuse(tenant, actor, spec_id, mv_id,
                      f"Model version {mv_id} was trained on a dataset of another specification: refused.")
    trained_for = (mv.get("evidence") or {}).get("target_hash")
    if trained_for and trained_for != target_hash(spec["config"]):
        raise _refuse(tenant, actor, spec_id, mv_id,
                      f"Model version {mv_id} was trained for an earlier target or horizon of this specification: "
                      "train a new version.")
    official = bool(dep and dep["model_version_id"] == mv_id and int(spec["config"].get("approval_tier", 2)) >= 2
                    and dep["expires_at"] and str(dep["expires_at"]) > datetime.now(timezone.utc).isoformat())
    if official and not system:
        governance.need(tenant.tenant_id, actor, *governance.FORECAST_ROLES,
                        why="An official forecast run needs the role forecast operator, approver or administrator.")
    elif not official:
        if system:
            raise ValueError("A scheduled run is official only, and this version is not the one in production.")
        governance.need(tenant.tenant_id, actor, "model_developer", "validator", "approver", "admin")
    ds = store.q("SELECT * FROM pi_dataset WHERE id=%s", (mv["evidence"]["dataset_id"],), one=True)
    model = version_model(tenant.tenant_id, mv)
    h = int(spec["config"]["horizon_months"])
    if official:
        # an official forecast starts from today's data: the pinned engine is refitted with the approved form and checked
        df, ds = _fresh_dataset(tenant, spec, ds)
        now = pd.Timestamp.now(tz="UTC").tz_localize(None)
        # a version with a tested decision clock runs on it; an earlier version keeps each month's own availability
        clock, clock_rec = getattr(model, "forecast_clock", None), None
        if clock:
            df, clock_rec, now = engines.decided_frame(df, clock, now)
            if df.empty:
                raise HTTPException(409, "The official run is refused: no month has reached its decision date yet.")
        y, drv, _ = engines.pit_frame(df, now, clock["days"] if clock else None)
        if mv["engine"] == "gbm_drivers" and drv is None:
            raise HTTPException(409, "The official run is refused: the driver model has no drivers in the current data.")
        limit = max_multiple(spec["config"], store.settings(tenant.tenant_id))
        try:
            fitted, fc, refit_rec = engines.refit_checked(mv["engine"], y, h, model, mv["params"],
                                                          drv if mv["engine"] == "gbm_drivers" else None, limit)
        except engines.RefitRefused as exc:
            logger.warning("refit of version %s refused: %s", mv_id, exc)
            store.audit(tenant.tenant_id, actor, "forecast_run_refused", "spec", spec_id,
                        {"version": mv["version_label"], "reason": str(exc)[:500], "data_version": ds["data_version"]})
            raise HTTPException(409, f"The official run is refused: {mv['version_label']} on the current data — {exc}.") from exc
        if clock_rec:
            refit_rec["forecast_clock"] = clock_rec
        as_of = df["period"].max().date()
    else:
        # exploratory: the stored artifact, as trained (its output is checked and recorded, not refused)
        fitted = model
        fc = model.predict(h)
        as_of = ds["last_period"]
        hist = dataset.load_dataset(ds["path"])["value"] if ds and ds.get("path") else pd.Series(dtype=float)
        refit_rec = {"engine": mv["engine"], "refit": False, "form": engines.model_form(mv["engine"], model),
                     "sanity_problems": engines.sanity(fc, hist, max_multiple(spec["config"], store.settings(tenant.tenant_id)))}
        refit_rec["form_hash"] = engines.form_hash(refit_rec["form"])
    unit = spec["config"]["target"].get("unit")
    # the run keeps the exact model and data it was made with, and its explanation is calculated from them (explain.py)
    from . import explain  # noqa: PLC0415

    explain.ensure()
    _ensure_columns()
    run_id = store.q("SELECT nextval(pg_get_serial_sequence('pi_forecast_run', 'id')) AS id", one=True)["id"]
    path = explain.run_artifact_path(tenant.tenant_id, run_id)
    # the artifact first: a run row never points at a model that is not there
    refit_rec["artifact_sha256"] = engines.save(fitted, path)
    with store.tx() as cur:
        cur.execute("""INSERT INTO pi_forecast_run (id, tenant_id, spec_id, model_version_id, deployment_id, prediction_as_of, data_version,
                                                    official, created_by, model_artifact, dataset_id, refit)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                    (run_id, tenant.tenant_id, spec_id, mv_id, dep["id"] if official else None, as_of, ds["data_version"], official,
                     actor, path, ds["id"], store.j(refit_rec)))
        run = store.row(cur.fetchone())
        for ts, r in fc.iterrows():
            target_date = (pd.Timestamp(ts) + pd.offsets.MonthEnd(0)).date()
            cur.execute("""INSERT INTO pi_forecast_value (forecast_run_id, tenant_id, target_date, entity_type, entity_id, predicted_value,
                                                         lower_80, upper_80, lower_95, upper_95, unit) VALUES (%s,%s,%s,'total','all',%s,%s,%s,%s,%s,%s)""",
                        (run_id, tenant.tenant_id, target_date, *_value_row(r), unit))
    explain.enqueue(tenant.tenant_id, run["id"])
    store.audit(tenant.tenant_id, actor, "forecast_run", "spec", spec_id, {"run": run["id"], "version": mv["version_label"], "official": official,
                                                                          "data_version": ds["data_version"], "refit": official,
                                                                          "form_hash": refit_rec.get("form_hash"),
                                                                          "artifact_sha256": refit_rec["artifact_sha256"]})
    if official:
        _publish(tenant, run["id"])
        retry_publication(tenant, limit=5)  # earlier official runs that could not be published, oldest first
    return run


WRITER_ENV_PREFIX = "AO_WAREHOUSE_WRITER_DSN_"


class WriterRoleMissing(RuntimeError):
    """No forecast writer role is configured for this organisation's warehouse."""


def writer_dsn(database: str) -> str:
    """The organisation's forecast writer login (``scripts/provision_app_roles.sql``): may write schema ``predictive``
    of its own warehouse and nothing else (roadmap spec 0.5). ``AO_WAREHOUSE_WRITER_DSN_<DBNAME>`` (database name
    upper-cased, every non-alphanumeric as ``_``), the same naming as the read-only ``AO_WAREHOUSE_RO_DSN_*``."""
    name = WRITER_ENV_PREFIX + re.sub(r"[^A-Za-z0-9]", "_", database).upper()
    dsn = os.environ.get(name)
    if not dsn:
        raise WriterRoleMissing(f"{name} is not set: forecasts are published with the organisation's writer role, "
                                "never as the database superuser")
    return dsn


_FORECAST_DDL = """CREATE TABLE IF NOT EXISTS predictive.approved_forecast (
                    forecast_run_id bigint NOT NULL, prediction text NOT NULL, model_version text NOT NULL,
                    prediction_as_of date NOT NULL, target_date date NOT NULL, scenario text NOT NULL,
                    predicted_value double precision, lower_80 double precision, upper_80 double precision,
                    lower_95 double precision, upper_95 double precision, unit text, authorized_by text NOT NULL,
                    published_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (forecast_run_id, target_date));
                COMMENT ON TABLE predictive.approved_forecast IS 'Approved forecasts published by Predictive Intelligence: one row per forecast run and target month. Never add values of different runs, prediction dates or scenarios together; the latest run per prediction is the current forecast. Intervals are not additive.';"""


def publish_rows(dsn: str, rows: list[dict[str, Any]]) -> None:
    """Write the run's rows into ``predictive.approved_forecast`` as the writer role, in one transaction: all of
    them or none."""
    with psycopg.connect(dsn) as c:  # one transaction, committed on leaving the block, rolled back on an error
        if not c.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'predictive'").fetchone():
            c.execute("CREATE SCHEMA predictive")
        if not c.execute("SELECT to_regclass('predictive.approved_forecast')").fetchone()[0]:
            c.execute(_FORECAST_DDL)
        for r in rows:
            c.execute("""INSERT INTO predictive.approved_forecast (forecast_run_id, prediction, model_version, prediction_as_of, target_date,
                         scenario, predicted_value, lower_80, upper_80, lower_95, upper_95, unit, authorized_by)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                      (r["forecast_run_id"], r["prediction"], r["model_version"], r["prediction_as_of"], r["target_date"], r["scenario_id"],
                       r["predicted_value"], r["lower_80"], r["upper_80"], r["lower_95"], r["upper_95"], r["unit"], r["authorized_by"]))


PUBLISH_MAX_ATTEMPTS = 20


def _publish(tenant: tenancy.Tenant, run_id: int) -> str:
    """Write an official run into the tenant's own database (schema predictive), append-only, for the chat and
    dashboards, as the organisation's writer role (roadmap spec 0.5). The run's publication state says what happened
    (M4 FF-PF-05, PF-P1-04): ``published`` with when, or ``failed`` with the reason and the attempt — never swallowed;
    a failed publication is retried (``retry_publication``). Returns the state."""
    rows = store.q("SELECT * FROM approved_forecasts WHERE forecast_run_id=%s", (run_id,))
    if not rows:
        store.q("UPDATE pi_forecast_run SET publication_status='failed', publication_attempts=publication_attempts+1, "
                "publication_error=%s WHERE id=%s RETURNING id",
                ("The run is not an approved forecast (no version authorised for production when it ran).", run_id))
        return "failed"
    try:
        publish_rows(writer_dsn(tenant.catalog_database), rows)
        store.q("UPDATE pi_forecast_run SET published_to=%s, publication_status='published', publication_error=NULL, "
                "published_at=now(), publication_attempts=publication_attempts+1 WHERE id=%s RETURNING id",
                (f"{tenant.catalog_database}.predictive.approved_forecast", run_id))
        try:  # the governed model facts the dashboards show next to the forecast (engine, candidates, back-test)
            from . import warehouse_models  # noqa: PLC0415

            warehouse_models.publish(tenant)
        except Exception:  # noqa: BLE001 — the forecast is published; the model facts are written on the next one
            logger.warning("model facts for run %s not written now", run_id, exc_info=True)
        try:  # B-02: the Brain event for the published run (the outbox sweep enqueues it if this fails)
            from auto_ontology.server.brain import outbox  # noqa: PLC0415
            from auto_ontology.server.fpa import store as fpa_store  # noqa: PLC0415

            with fpa_store.tx() as cur:
                outbox.enqueue_source(cur, tenant.tenant_id, "approved_forecast", str(run_id))
        except Exception:  # noqa: BLE001
            logger.warning("brain outbox event for run %s not written now", run_id, exc_info=True)
        # the semantic layer picks the table up: re-ingest the tenant's database (best effort, in the ingestion service)
        try:
            from auto_ontology.dal.connections import list_connections
            from auto_ontology.server.ingestion.proxy import trigger_ingest, trigger_semantic_compile

            conn = next((c for c in list_connections() if c.get("database") == tenant.catalog_database), None)
            if conn:
                trigger_ingest(conn)
                trigger_semantic_compile()
        except Exception as exc:  # noqa: BLE001
            logger.info("Re-ingest after publishing skipped: %s", exc)
    except Exception as exc:  # noqa: BLE001 — the official run stays in the store, its publication failed: said, retried
        logger.warning("Publishing forecast run %s failed: %s", run_id, exc)
        store.q("UPDATE pi_forecast_run SET publication_status='failed', publication_attempts=publication_attempts+1, "
                "publication_error=%s WHERE id=%s RETURNING id", (str(exc)[:500], run_id))
        store.audit(tenant.tenant_id, "system", "forecast_publication_failed", "forecast_run", run_id,
                    {"error": str(exc)[:300]})
        return "failed"
    store.audit(tenant.tenant_id, "system", "forecast_published", "forecast_run", run_id, {})
    return "published"


def verify_publication(tenant: tenancy.Tenant) -> int:
    """Check the runs recorded as published against the warehouse (FF-PF-14): a run whose rows are no longer all there
    (the table was replaced, rows deleted) is marked ``failed`` with what is missing, so the retry publishes it again.
    Returns how many runs were found missing. Without the writer role nothing is checked."""
    runs = store.q("SELECT id FROM pi_forecast_run WHERE tenant_id=%s AND official AND publication_status='published'",
                   (tenant.tenant_id,))
    if not runs:
        return 0
    try:
        with psycopg.connect(writer_dsn(tenant.catalog_database)) as c:
            have = dict(c.execute("SELECT forecast_run_id, count(*) FROM predictive.approved_forecast "
                                  "WHERE forecast_run_id = ANY(%s) GROUP BY 1", ([r["id"] for r in runs],)).fetchall()) \
                if c.execute("SELECT to_regclass('predictive.approved_forecast')").fetchone()[0] else {}
    except WriterRoleMissing:
        return 0
    # approved_forecasts holds one row per run, month and entity; the warehouse one per run and month
    expected = {r["forecast_run_id"]: r["n"] for r in store.q(
        "SELECT forecast_run_id, count(DISTINCT target_date) AS n FROM approved_forecasts WHERE forecast_run_id = ANY(%s) "
        "GROUP BY 1", ([r["id"] for r in runs],))}
    missing = 0
    for r in runs:
        want, got = expected.get(r["id"], 0), have.get(r["id"], 0)
        if got < want:
            missing += 1
            store.q("UPDATE pi_forecast_run SET publication_status='failed', publication_attempts=0, publication_error=%s "
                    "WHERE id=%s RETURNING id",
                    (f"{want - got} of {want} published months are no longer in the warehouse: published again", r["id"]))
            store.audit(tenant.tenant_id, "system", "forecast_publication_missing", "forecast_run", r["id"],
                        {"expected": want, "found": got})
    return missing


def retry_publication(tenant: tenancy.Tenant, limit: int = 50) -> dict[str, int]:
    """Publish the official runs whose publication is pending or failed (oldest first, up to ``limit``, each at most
    ``PUBLISH_MAX_ATTEMPTS`` times). Idempotent: the warehouse insert ignores rows already there."""
    try:
        verify_publication(tenant)
    except Exception as exc:  # noqa: BLE001 — a check that cannot run leaves the states as they are
        logger.info("Publication check skipped for %s: %s", tenant.tenant_id, exc)
    runs = store.q("SELECT id FROM pi_forecast_run WHERE tenant_id=%s AND official AND publication_status IN "
                   "('pending', 'failed') AND publication_attempts < %s ORDER BY created_at LIMIT %s",
                   (tenant.tenant_id, PUBLISH_MAX_ATTEMPTS, limit))
    out = {"published": 0, "failed": 0}
    for r in runs:
        out[_publish(tenant, r["id"])] += 1
    return out


def publication(tenant_id: str) -> dict[str, Any]:
    """The organisation's publication state: how many official runs are published, pending or failed, and why."""
    rows = store.q("SELECT publication_status AS status, count(*) AS n, max(publication_error) AS error "
                   "FROM pi_forecast_run WHERE tenant_id=%s AND official GROUP BY 1", (tenant_id,))
    return {"runs": {r["status"]: r["n"] for r in rows}, "errors": [r["error"] for r in rows if r["error"]]}


# ----------------------------------------------------------------------------------------------- explorer


def explorer(tenant: tenancy.Tenant, user_id: str, spec_id: int) -> dict[str, Any]:
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s AND tenant_id=%s", (spec_id, tenant.tenant_id), one=True)
    if not spec:
        raise ValueError("No such prediction")
    governance.expire_deployments(tenant.tenant_id)
    roles = governance.roles_of(tenant.tenant_id, user_id)
    insider = bool(roles & {"model_developer", "validator", "approver", "admin"})
    runs = store.q("""SELECT r.*, mv.version_label, mv.engine FROM pi_forecast_run r JOIN pi_model_version mv ON mv.id = r.model_version_id
                      WHERE r.spec_id=%s AND (r.official OR %s) ORDER BY r.created_at DESC LIMIT 20""", (spec_id, insider))
    latest_official = next((r for r in runs if r["official"]), None)
    latest = latest_official or (runs[0] if runs else None)
    values = store.q("SELECT * FROM pi_forecast_value WHERE forecast_run_id=%s ORDER BY target_date", (latest["id"],)) if latest else []
    history = []
    if latest:
        mv = store.q("SELECT * FROM pi_model_version WHERE id=%s", (latest["model_version_id"],), one=True)
        # the history the run was made from (an official run refits on newer data than the version was trained on)
        ds = store.q("SELECT path FROM pi_dataset WHERE tenant_id=%s AND spec_id=%s AND data_version=%s ORDER BY id DESC LIMIT 1",
                     (tenant.tenant_id, spec_id, latest["data_version"]), one=True) \
            or store.q("SELECT path FROM pi_dataset WHERE id=%s", (mv["evidence"]["dataset_id"],), one=True)
        df = dataset.load_dataset(ds["path"])
        history = [{"period": p.date().isoformat(), "value": float(v)} for p, v in zip(df["period"], df["value"])]
        expl = store.q("SELECT feature, importance, method, note FROM pi_explanation WHERE model_version_id=%s ORDER BY importance DESC", (mv["id"],))
    else:
        mv, expl = None, []
    dep = active_deployment(tenant.tenant_id, spec_id)
    store.audit(tenant.tenant_id, user_id, "read_forecast", "spec", spec_id, {"run": latest["id"] if latest else None})
    return {
        "spec": {"id": spec["id"], "name": spec["name"], "definition": spec["config"].get("business_definition"),
                 "unit": spec["config"]["target"].get("unit"), "horizon_months": spec["config"]["horizon_months"],
                 "tier": spec["config"].get("approval_tier"), "owner": spec["config"].get("business_owner", {}).get("name"),
                 "purpose": spec["config"].get("purpose")},
        "status": "approved" if latest and latest["official"] else "exploratory" if latest else "none",
        "run": latest, "values": values, "history": history,
        "model": {"version": mv["version_label"], "engine": mv["engine"], "form": mv["params"].get("form"),
                  "rolling": mv["metrics"].get("rolling"), "holdout": mv["metrics"].get("holdout"),
                  "acceptance": mv["evidence"].get("acceptance"), "trained_on": mv["evidence"].get("data_version"),
                  "created_at": mv["created_at"]} if mv else None,
        "drivers": expl,
        "deployment": dep,
        # who may start the official run from this screen (FF-PF-13): the version in production, a forecast role
        "can_run_official": bool(dep) and bool(roles & set(governance.FORECAST_ROLES)),
        "runs": [{k: r[k] for k in ("id", "prediction_as_of", "official", "version_label", "created_at")} for r in runs],
    }


def catalog(tenant: tenancy.Tenant, user_id: str) -> list[dict[str, Any]]:
    """The Forecasts page: only predictions that are approved and run in production (an active deployment and an
    official run from it), for everyone, administrators included. Experiments, exploratory runs and predictions that
    never ran stay in the model work areas (Admin → Predictions). A fixed rule: docs/PREDICTIVE_INTELLIGENCE.md."""
    governance.expire_deployments(tenant.tenant_id)
    specs = store.q("SELECT * FROM pi_spec WHERE tenant_id=%s ORDER BY id", (tenant.tenant_id,))
    out = []
    for s in specs:
        dep = active_deployment(tenant.tenant_id, s["id"])
        if not dep:
            continue
        last = store.q("""SELECT r.created_at, r.official, r.prediction_as_of, mv.version_label FROM pi_forecast_run r
                          JOIN pi_model_version mv ON mv.id=r.model_version_id WHERE r.spec_id=%s AND r.official
                          ORDER BY r.created_at DESC LIMIT 1""", (s["id"],), one=True)
        if not last:
            continue
        review = store.q("SELECT max(at) AS at FROM pi_validation v JOIN pi_model_version mv ON mv.id=v.model_version_id WHERE mv.spec_id=%s",
                         (s["id"],), one=True)
        out.append({"id": s["id"], "name": s["name"], "purpose": s["config"].get("purpose"), "horizon_months": s["config"]["horizon_months"],
                    "unit": s["config"]["target"].get("unit"), "status": "approved",
                    "last_update": last["created_at"], "as_of": last["prediction_as_of"],
                    "version": last["version_label"], "last_review": review["at"] if review else None,
                    "in_production": True, "tier": s["config"].get("approval_tier")})
    return out


# ----------------------------------------------------------------------------------------------- passport


def passport(tenant: tenancy.Tenant, mv_id: int) -> dict[str, Any]:
    mv = store.q("SELECT * FROM pi_model_version WHERE id=%s AND tenant_id=%s", (mv_id, tenant.tenant_id), one=True)
    if not mv:
        raise ValueError("No such model version")
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
    ds = store.q("SELECT * FROM pi_dataset WHERE id=%s", (mv["evidence"]["dataset_id"],), one=True)
    exp = store.q("SELECT * FROM pi_experiment WHERE id=%s", (mv["experiment_id"],), one=True)
    siblings = store.q("""SELECT id, version_label, engine, is_baseline, metrics, status FROM pi_model_version
                          WHERE experiment_id=%s ORDER BY (metrics->'rolling'->>'wape')::float""", (mv["experiment_id"],))
    cfg = spec["config"]
    ev = mv["evidence"]
    st = governance.state(tenant.tenant_id, mv_id)
    n = ds["rows"]
    limitations = [
        f"Trained on {n} monthly periods ({ds['first_period']} to {ds['last_period']}); history is "
        + ("below" if n < store.settings(tenant.tenant_id)["min_history_periods"] else "within") + " the screening rule.",
        "Forecast quality for a horizon can only be confirmed after that horizon has passed and the data is processed.",
        "Explanations show what the model uses, not causes; do not read them as proof of a driver.",
        "Not for statutory or regulatory figures (for example IFRS 9 provisions) without the methodology validation those require.",
        "Intervals are not additive across periods, segments or predictions.",
    ]
    return {
        "id": mv["id"], "label": f"{spec['name']} {mv['version_label']}", "status": mv["status"], "engine": mv["engine"],
        "sections": {
            "business_purpose": {"purpose": cfg.get("purpose"), "definition": cfg.get("business_definition"), "owner": cfg.get("business_owner"),
                                 "use": cfg.get("use"), "tier": cfg.get("approval_tier")},
            "data": {"table": cfg["target"]["table"], "measure": cfg["target"].get("measure_column"), "date": cfg["target"]["date_column"],
                     "aggregation": cfg["target"].get("aggregation"), "semantics": cfg["target"].get("semantics"),
                     "covers": dataset.scope_label(cfg["target"]) + ("; its drivers cover the whole company"
                                                                     if cfg["target"].get("scope") and cfg.get("drivers") else ""),
                     "unit_is_label": cfg.get("business_unit", "Company-wide") != "Company-wide" and not cfg["target"].get("scope"),
                     "availability": cfg["target"].get("availability_column") or f"period end + {cfg.get('availability_lag_days', 0)} days",
                     "data_version": ds["data_version"], "periods": n, "first": ds["first_period"], "last": ds["last_period"],
                     "quality_status": ds["quality_status"], "checks": ds["quality"].get("checks"), "residency": cfg.get("data_residency")},
            "methodology": {"engine": mv["engine"], "form": mv["params"].get("form"), "horizon": cfg["horizon_months"],
                            "router": next((s.get("data") for s in exp["steps"] if s["step"] == "router"), None)},
            "backtesting": {"rolling": mv["metrics"]["rolling"], "holdout": mv["metrics"]["holdout"],
                            "per_origin": ev["backtest"].get("per_origin"), "by_step_wape": ev["backtest"].get("by_step_wape"),
                            "stability_wape_sd": mv["metrics"].get("stability_wape_sd"), "gate": ev["backtest"].get("gate"),
                            "cutoff": ev["backtest"].get("cutoff"),
                            "interval_support": engines.interval_support(ev.get("backtest_rows") or [],
                                                                         int(cfg["horizon_months"]))},
            "benchmarking": {"baseline": ev.get("baseline_reference"),
                             "models": [{"id": s["id"], "version": s["version_label"], "engine": s["engine"], "baseline": s["is_baseline"],
                                         "wape": s["metrics"]["rolling"].get("wape"), "bias": s["metrics"]["rolling"].get("bias"),
                                         "coverage80": s["metrics"]["rolling"].get("coverage80"), "holdout_wape": s["metrics"]["holdout"].get("wape"),
                                         "status": s["status"]} for s in siblings],
                             "acceptance": ev.get("acceptance")},
            "explainability": ev.get("explanation"),
            "robustness": ev.get("robustness"),
            "limitations": limitations,
            "monitoring": {"checks": ["data freshness", "drift (PSI)", "performance on matured forecasts", "interval coverage",
                                      "model age", "approval expiry"], "settings": store.settings(tenant.tenant_id)},
            "governance": st,  # includes the acceptance criteria with their overrides
            "lineage": {"experiment": exp["id"], "mlflow_experiment": exp["mlflow_experiment"], "mlflow_run": mv["mlflow_run_id"],
                        "dataset": ds["id"], "artifact": bool(mv["artifact_path"])},
        },
    }


# ----------------------------------------------------------------------------------------------- monitoring


def _psi(a: np.ndarray, b: np.ndarray, bins: int = 5) -> float:
    qs = np.quantile(a, np.linspace(0, 1, bins + 1))
    qs[0], qs[-1] = -np.inf, np.inf
    pa = np.histogram(a, qs)[0] / max(len(a), 1) + 1e-6
    pb = np.histogram(b, qs)[0] / max(len(b), 1) + 1e-6
    return float(np.sum((pb - pa) * np.log(pb / pa)))


MIN_COVERAGE_N = 6  # matured forecasts an 80% coverage needs before it is judged (a proposal, stated on the check)
UNMEASURED_WHEN_EMPTY = ("drift", "performance", "interval_coverage")


def coverage_check(pairs: list[tuple[dict[str, Any], float]]) -> tuple[str, str, float | None]:
    """The 80% interval's coverage on matured forecasts (PF-P1-06, M4 FF-PF-04): only intervals with a finite lower and
    upper bound count. None usable, or fewer than ``MIN_COVERAGE_N``: ``not_measured`` — never ``ok``."""
    def usable(x: Any) -> bool:
        return x is not None and math.isfinite(float(x))

    ok = [(m, a) for m, a in pairs if usable(m.get("lower_80")) and usable(m.get("upper_80")) and usable(a)]
    if len(ok) < MIN_COVERAGE_N:
        return "not_measured", (f"{len(ok)} matured forecast(s) with a usable 80% interval; coverage is judged from "
                                f"{MIN_COVERAGE_N}."), None
    cov = sum(float(m["lower_80"]) <= a <= float(m["upper_80"]) for m, a in ok) / len(ok)
    return ("warn" if abs(cov - 0.8) > 0.2 else "ok"), f"80% interval held {cov:.0%} of {len(ok)} matured outcomes.", cov


def honest_status(row: dict[str, Any]) -> dict[str, Any]:
    """A stored check written before FF-PF-04 as ``ok`` without a value measured nothing: read as ``not_measured``."""
    v = row.get("value")
    empty = v is None or (isinstance(v, float) and math.isnan(v))
    if row.get("status") == "ok" and row.get("check_name") in UNMEASURED_WHEN_EMPTY and empty:
        return {**row, "status": "not_measured"}
    return row


def monitor(tenant: tenancy.Tenant, actor: str) -> list[dict[str, Any]]:
    expired = governance.expire_deployments(tenant.tenant_id, actor)
    cfg = store.settings(tenant.tenant_id)
    out = []
    now = datetime.now(timezone.utc)
    for dep in store.q("SELECT * FROM pi_deployment WHERE tenant_id=%s AND status='active'", (tenant.tenant_id,)):
        spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (dep["spec_id"],), one=True)
        mv = store.q("SELECT * FROM pi_model_version WHERE id=%s", (dep["model_version_id"],), one=True)
        ds = store.q("SELECT * FROM pi_dataset WHERE id=%s", (mv["evidence"]["dataset_id"],), one=True)
        train = dataset.load_dataset(ds["path"])
        cur, _ = dataset.series(tenant.catalog_database, dataset.check_target(tenant.catalog_database, spec["config"]["target"]))
        checks = []

        def add(name: str, status: str, detail: str, value: float | None = None, threshold: float | None = None) -> None:
            checks.append({"check_name": name, "status": status, "detail": detail, "value": value, "threshold": threshold})

        last = cur["period"].max().date() if len(cur) else None
        age = (now.date() - (pd.Timestamp(last) + pd.offsets.MonthEnd(0)).date()).days if last else None
        add("data_freshness", "ok" if age is not None and age <= cfg["freshness_days"] else "alert",
            f"Latest period {last}: " + (f"ends in {-age} days (in progress)." if age is not None and age < 0 else f"ended {age} days ago."),
            age, cfg["freshness_days"])
        new = cur[cur["period"] > pd.Timestamp(ds["last_period"])]
        if len(new) >= 3:
            psi = _psi(train["value"].to_numpy(dtype=float)[-12:], new["value"].to_numpy(dtype=float))
            add("drift", "alert" if psi >= cfg["drift_psi_alert"] else "warn" if psi >= cfg["drift_psi_warn"] else "ok",
                f"PSI of the {len(new)} new periods against the last 12 training periods. Drift alone does not prove the forecast got worse.",
                psi, cfg["drift_psi_alert"])
        else:
            add("drift", "not_measured", f"{len(new)} period(s) since training; drift is measured from 3 new periods.")
        matured = store.q("""SELECT v.target_date, v.predicted_value, v.lower_80, v.upper_80 FROM pi_forecast_value v JOIN pi_forecast_run r ON r.id=v.forecast_run_id
                             WHERE r.spec_id=%s AND r.official""", (spec["id"],))
        actual = {(pd.Timestamp(p) + pd.offsets.MonthEnd(0)).date().isoformat(): float(v) for p, v in zip(cur["period"], cur["value"])}
        pairs = [(m, actual[m["target_date"]]) for m in matured if m["target_date"] in actual]
        if pairs:
            a = np.array([p[1] for p in pairs])
            f = np.array([p[0]["predicted_value"] for p in pairs])
            wape = float(np.sum(np.abs(f - a)) / max(np.sum(np.abs(a)), 1e-9))
            limit = (mv["metrics"]["rolling"].get("wape") or 0) * 1.5
            add("performance", "alert" if wape > limit else "ok", f"WAPE {wape:.1%} on {len(pairs)} matured forecast(s); validated limit {limit:.1%}.", wape, limit)
            st, why, cov = coverage_check(pairs)
            add("interval_coverage", st, why, cov, 0.8)
        else:
            first = min((m["target_date"] for m in matured), default=None)
            add("performance", "not_measured", "No forecast has matured yet" + (f"; the first target month is {first}." if first else "."))
        days = (now - datetime.fromisoformat(str(mv["created_at"]))).days
        add("model_age", "warn" if days > cfg["review_after_days"] else "ok", f"Version trained {days} days ago; review after {cfg['review_after_days']}.",
            days, cfg["review_after_days"])
        left = (datetime.fromisoformat(str(dep["expires_at"])) - now).days if dep["expires_at"] else None
        add("approval_expiry", "alert" if left is not None and left < 0 else "warn" if left is not None and left < 30 else "ok",
            f"Production approval expires in {left} days." if left is not None else "No expiry.", left, 30)
        reads = store.q("SELECT count(*) AS n FROM pi_audit WHERE tenant_id=%s AND action='read_forecast' AND object_id=%s", (tenant.tenant_id, str(spec["id"])), one=True)
        add("usage", "ok", f"Opened {reads['n']} time(s) in the Forecast Explorer.", reads["n"])
        for c in checks:
            store.q("""INSERT INTO pi_monitoring (tenant_id, spec_id, model_version_id, check_name, status, value, threshold, detail)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (tenant.tenant_id, spec["id"], mv["id"], c["check_name"], c["status"],
                                                             c["value"], c["threshold"], c["detail"]))
        tracking.log_monitoring(tenant.tenant_id, [{**c, "model_version_id": mv["id"], "at": now} for c in checks])
        if any(c["status"] == "alert" for c in checks):
            store.audit(tenant.tenant_id, actor, "review_required", "spec", spec["id"], {"alerts": [c["check_name"] for c in checks if c["status"] == "alert"]})
        out.append({"spec_id": spec["id"], "name": spec["name"], "version": mv["version_label"], "checks": checks})
    for d in expired:
        spec = store.q("SELECT name FROM pi_spec WHERE id=%s", (d["spec_id"],), one=True)
        mv = store.q("SELECT version_label FROM pi_model_version WHERE id=%s", (d["model_version_id"],), one=True)
        detail = f"Production approval expired on {str(d['expires_at'])[:10]}; the deployment was set to expired and needs a new approval."
        store.q("""INSERT INTO pi_monitoring (tenant_id, spec_id, model_version_id, check_name, status, detail)
                   VALUES (%s,%s,%s,'approval_expiry','alert',%s)""", (tenant.tenant_id, d["spec_id"], d["model_version_id"], detail))
        out.append({"spec_id": d["spec_id"], "name": spec["name"] if spec else None, "version": mv["version_label"] if mv else None,
                    "checks": [{"check_name": "approval_expiry", "status": "alert", "detail": detail, "value": None, "threshold": None}]})
    return out
