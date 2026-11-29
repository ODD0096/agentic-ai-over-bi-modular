"""Forecast explanations, per forecast run: what drives a forecast, how each input moved it month by month, and why a
given forecast month came out as it did — calculated once after a run, stored, and served to the Drivers tab.

Pipeline (one explanation per forecast run, never shared between runs):
  forecast run → the run's own fitted model and data → attribution → global importance → monthly contributions →
  validation against the run's stored forecast values → PostgreSQL (pi_explanation_*) → the Drivers tab.

Attribution follows the model:
- Gradient boosting with drivers (gbm_drivers): SHAP values (TreeExplainer, exact for trees) of the step model of each
  forecast month; the inputs are the business drivers the specification chose (their change to the target month,
  projected from what is known at the origin) and the series' own recent changes and month of year.
- Lag-feature gradient boosting (gbm_lags): the same SHAP split, but its inputs are the series' own history only — shown
  as "the series' own history", never as business drivers.
- Statistical models (AutoARIMA, AutoETS, AutoTheta, naive): no inputs; the forecast is split into genuine time-series
  components — the underlying level (STL trend), the seasonal effect of the target month and the model's own trend and
  adjustment. With less than two years of history: the change from the last actual only.
Nothing is filled in: a model without business drivers shows none.

Every forecast month reconciles: baseline + the sum of contributions = the run's stored forecast value (to a relative
1e-6). If the model cannot reproduce the run's stored values, the explanation fails with that reason; it is never
quietly replaced by another run's.

Jobs: queued when a run is made (and for the latest runs made before this existed), taken by a worker in the backend
(one at a time, an advisory lock), written in one transaction. A passing failure is retried after an exponential
backoff (next_attempt_at); a job is tried at most MAX_ATTEMPTS times — also when the process stopped while it ran (the
worker that takes the lock next finds it 'running' and either queues it with a backoff or, out of attempts, fails it),
so one poison job cannot keep the worker busy for ever.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from auto_ontology.server import advisory_locks, tenancy

from . import dataset, engines, store

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
TOL = 1e-6
LOCK_KEY = advisory_locks.FORECAST_EXPLANATIONS
# the wait before attempt n+1: RETRY_BASE_S * 2^(n-1), at most RETRY_MAX_S
RETRY_BASE_S = int(os.environ.get("EXPLAIN_RETRY_BASE_S", "60"))
RETRY_MAX_S = int(os.environ.get("EXPLAIN_RETRY_MAX_S", "3600"))
HISTORY_MONTHS = 24
ENGINE_NAMES = {"gbm_drivers": "Gradient boosting with drivers", "gbm_lags": "Lag-feature gradient boosting", "auto_ets": "AutoETS",
                "auto_arima": "AutoARIMA", "auto_theta": "AutoTheta", "naive": "The naive model", "seasonal_naive": "The seasonal naive model"}

SCHEMA = """
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS model_artifact text;
ALTER TABLE pi_forecast_run ADD COLUMN IF NOT EXISTS dataset_id bigint REFERENCES pi_dataset(id);
CREATE TABLE IF NOT EXISTS pi_explanation_run (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL,
    forecast_run_id bigint NOT NULL REFERENCES pi_forecast_run(id), version int NOT NULL DEFAULT 1,
    spec_id bigint NOT NULL REFERENCES pi_spec(id), model_version_id bigint NOT NULL REFERENCES pi_model_version(id),
    data_version text NOT NULL, status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'ready', 'failed', 'unavailable')),
    attempts int NOT NULL DEFAULT 0, method text, kind text, unit text, horizon int, baseline_label text,
    last_actual_period date, last_actual_value double precision, note text, error text,
    created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, finished_at timestamptz,
    UNIQUE (forecast_run_id, version));
CREATE INDEX IF NOT EXISTS pi_explanation_run_status ON pi_explanation_run (status, created_at);
CREATE TABLE IF NOT EXISTS pi_explanation_driver (
    id bigserial PRIMARY KEY, explanation_run_id bigint NOT NULL REFERENCES pi_explanation_run(id) ON DELETE CASCADE,
    key text NOT NULL, business_name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('business', 'history', 'component')),
    source_table text, source_column text, ontology_reference text, business_description text, measurement_unit text,
    projection text, history jsonb NOT NULL DEFAULT '[]', relationship jsonb NOT NULL DEFAULT '{}',
    UNIQUE (explanation_run_id, key));
CREATE TABLE IF NOT EXISTS pi_explanation_global (
    explanation_run_id bigint NOT NULL REFERENCES pi_explanation_run(id) ON DELETE CASCADE,
    driver_id bigint NOT NULL REFERENCES pi_explanation_driver(id) ON DELETE CASCADE,
    mean_absolute double precision NOT NULL, mean_signed double precision NOT NULL,
    mean_positive double precision NOT NULL, mean_negative double precision NOT NULL, importance_rank int NOT NULL,
    PRIMARY KEY (explanation_run_id, driver_id));
CREATE TABLE IF NOT EXISTS pi_explanation_period (
    explanation_run_id bigint NOT NULL REFERENCES pi_explanation_run(id) ON DELETE CASCADE,
    period date NOT NULL, kind text NOT NULL CHECK (kind IN ('history', 'forecast')), step int,
    baseline double precision NOT NULL, value double precision NOT NULL, actual double precision,
    lower_80 double precision, upper_80 double precision, reconciles boolean NOT NULL, method text NOT NULL,
    PRIMARY KEY (explanation_run_id, period));
CREATE TABLE IF NOT EXISTS pi_explanation_monthly (
    explanation_run_id bigint NOT NULL REFERENCES pi_explanation_run(id) ON DELETE CASCADE,
    period date NOT NULL, driver_id bigint NOT NULL REFERENCES pi_explanation_driver(id) ON DELETE CASCADE,
    contribution double precision NOT NULL, driver_value double precision,
    driver_value_type text CHECK (driver_value_type IN ('actual', 'projected')),
    PRIMARY KEY (explanation_run_id, period, driver_id));
ALTER TABLE pi_explanation_run ADD COLUMN IF NOT EXISTS next_attempt_at timestamptz;
"""
_ready = False
_started = False
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


def backoff_seconds(attempts: int) -> int:
    """The wait after the attempts made so far before the next one."""
    return int(min(RETRY_MAX_S, RETRY_BASE_S * 2 ** max(0, attempts - 1)))


def ensure() -> None:
    global _ready
    if not _ready:
        with store.tx() as cur:
            cur.execute(SCHEMA)
        _ready = True


def run_artifact_path(tenant_id: str, run_id: int) -> str:
    d = dataset.DATA_ROOT / tenant_id / "runs"
    d.mkdir(parents=True, exist_ok=True)
    return str(d / f"run-{run_id}.pkl")


# ----------------------------------------------------------------------------------------------- queue


def enqueue(tenant_id: str, run_id: int) -> int | None:
    """Queue the explanation of a forecast run (idempotent: a run that has one keeps it)."""
    ensure()
    run = store.q("SELECT * FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (run_id, tenant_id), one=True)
    if not run:
        return None
    r = store.q("""INSERT INTO pi_explanation_run (tenant_id, forecast_run_id, spec_id, model_version_id, data_version)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT (forecast_run_id, version) DO NOTHING RETURNING id""",
                (tenant_id, run_id, run["spec_id"], run["model_version_id"], run["data_version"]), one=True)
    _wake.set()
    return r["id"] if r else None


def backfill() -> int:
    """Queue the latest official and the latest exploratory run of every prediction that has no explanation yet."""
    ensure()
    rows = store.q("""SELECT DISTINCT ON (r.spec_id, r.official) r.id, r.tenant_id FROM pi_forecast_run r
                      WHERE NOT EXISTS (SELECT 1 FROM pi_explanation_run e WHERE e.forecast_run_id = r.id)
                      ORDER BY r.spec_id, r.official, r.created_at DESC""")
    for r in rows or []:
        enqueue(r["tenant_id"], r["id"])
    return len(rows or [])


# ----------------------------------------------------------------------------------------------- calculation


def _model_and_series(tenant: tenancy.Tenant, run: dict[str, Any], mv: dict[str, Any], spec: dict[str, Any]) -> tuple[Any, pd.Series, dict]:
    """The run's own fitted model (saved at run time) and the series it was fitted on."""
    ds = None
    if run.get("dataset_id"):
        ds = store.q("SELECT * FROM pi_dataset WHERE id=%s", (run["dataset_id"],), one=True)
    if not ds:
        ds = store.q("SELECT * FROM pi_dataset WHERE spec_id=%s AND data_version=%s ORDER BY id DESC LIMIT 1",
                     (mv["spec_id"], run["data_version"]), one=True)
    if not ds:
        raise LookupError("The data this run was made from is not available.")
    df = dataset.load_dataset(ds["path"])
    y = pd.Series(df["value"].to_numpy(dtype=float), index=pd.to_datetime(df["period"]))
    h = int(spec["config"]["horizon_months"])
    if run.get("model_artifact") and Path(run["model_artifact"]).exists():
        return engines.load(run["model_artifact"], (run.get("refit") or {}).get("artifact_sha256")), y, df
    # a run made before runs kept their model: the version's model, refitted on the run's data like the run was
    from .forecasts import version_model  # noqa: PLC0415

    pinned = version_model(mv["tenant_id"], mv) if mv.get("artifact_path") and Path(mv["artifact_path"]).exists() else None
    train = store.q("SELECT id FROM pi_dataset WHERE id=%s", (mv["evidence"].get("dataset_id"),), one=True)
    if pinned is not None and train and train["id"] == ds["id"]:
        return pinned, y, df
    drv = None
    if mv["engine"] == "gbm_drivers":
        dd = dataset.with_drivers(tenant.catalog_database, df, spec["config"].get("drivers") or [])
        drv = dd[[c for c in dd.columns if c.startswith("drv:")]].reset_index(drop=True)
    if pinned is not None:
        return engines.refit(mv["engine"], y, h, pinned, mv["params"], drv), y, df
    model, _ = engines.fit_predict(mv["engine"], y, h, drv, (mv["params"].get("model_form") or {}).get("driver_features", "realized"))
    return model, y, df


def _me(ts: Any) -> pd.Timestamp:
    return pd.Timestamp(ts) + pd.offsets.MonthEnd(0)


def _catalog(database: str) -> dict[str, dict[str, Any]]:
    try:
        return dataset.catalog_columns(database)
    except Exception:  # noqa: BLE001 — descriptions are a courtesy; the attribution stands without them
        return {}


def _ontology_ref(database: str, table: str, column: str | None) -> str | None:
    """The catalog's id of the driver's column (the ontology node the driver comes from)."""
    if not column:
        return None
    try:
        import psycopg
        from psycopg.rows import dict_row

        from auto_ontology.server.packs import tenantdb

        schema, tbl = (table.split(".", 1) + [""])[:2] if "." in table else ("public", table)
        with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:  # noqa: SLF001
            r = c.execute("""SELECT col.id FROM catalog_database d JOIN catalog_schema s ON s.database_id=d.id
                             JOIN catalog_table t ON t.schema_id=s.id JOIN catalog_column col ON col.table_id=t.id
                             WHERE d.name=%s AND s.name=%s AND t.name=%s AND col.name=%s LIMIT 1""",
                          (database, schema, tbl, column)).fetchone()
        return f"catalog_column:{r['id']}" if r else None
    except Exception:  # noqa: BLE001
        return None


def calculate(tenant: tenancy.Tenant, run_id: int) -> dict[str, Any]:
    """The explanation of one forecast run, in memory (written by `process`)."""
    run = store.q("SELECT * FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (run_id, tenant.tenant_id), one=True)
    mv = store.q("SELECT * FROM pi_model_version WHERE id=%s", (run["model_version_id"],), one=True)
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (run["spec_id"],), one=True)
    h = int(spec["config"]["horizon_months"])
    unit = spec["config"]["target"].get("unit")
    model, y, df = _model_and_series(tenant, run, mv, spec)
    stored = store.q("SELECT target_date, predicted_value, lower_80, upper_80 FROM pi_forecast_value WHERE forecast_run_id=%s "
                     "AND entity_type='total' ORDER BY target_date", (run_id,))
    if not stored:
        raise LookupError("This run has no forecast values.")
    fc = model.predict(h)
    # the model must reproduce what the run stored, or the explanation would explain another forecast
    for k, sv in enumerate(stored[:h], start=1):
        f = float(fc["mean"].iloc[k - 1])
        if abs(f - sv["predicted_value"]) > 1e-6 * max(1.0, abs(sv["predicted_value"])):
            raise ValueError(f"The model does not reproduce this run's stored forecast for {sv['target_date']} "
                             f"({f:,.4f} against {sv['predicted_value']:,.4f}); the explanation would not be this run's.")
    stored_by = {str(s["target_date"])[:10]: s for s in stored}
    last = float(y.iloc[-1])
    drivers: list[dict[str, Any]] = []
    periods: list[dict[str, Any]] = []
    eng = mv["engine"]
    cat = _catalog(tenant.catalog_database)

    if eng in ("gbm_lags", "gbm_drivers") and getattr(model, "models", None):
        import shap

        raw = model.feature_names()
        biz_cfg = {dataset.driver_label(d): d for d in (spec["config"].get("drivers") or [])} if eng == "gbm_drivers" else {}
        keys = [n.replace(" (change to the target month)", "") for n in raw]
        for key in keys:
            d = biz_cfg.get(key)
            if d is not None:
                meta = (cat.get(d["table"]) or {})
                col = (meta.get("columns") or {}).get(d.get("measure_column") or "") or {}
                desc = col.get("description") or meta.get("description") or (
                    f"Monthly {d.get('aggregation', 'sum')} of {d.get('measure_column') or 'rows'} in {d['table']}.")
                j = model.names.index(key)
                hist = [{"period": _me(p).date().isoformat(), "value": float(model.D[i, j])} for i, p in enumerate(y.index)]
                xs, ys = model.D[:, j], model.v
                corr = float(np.corrcoef(xs, ys)[0, 1]) if np.std(xs) and np.std(ys) else 0.0
                slope = float(np.polyfit(xs, ys, 1)[0]) if np.std(xs) else 0.0
                drivers.append({"key": key, "name": key, "kind": "business", "source_table": d["table"], "source_column": d.get("measure_column"),
                                "ontology_reference": _ontology_ref(tenant.catalog_database, d["table"], d.get("measure_column")),
                                "description": desc, "unit": None, "projection": model.proj[j], "history": hist,
                                "relationship": {"correlation": corr, "slope": slope, "n": int(len(xs)),
                                                 "text": f"Per one unit more of {key}, {spec['name']} was on average {abs(slope):,.2f} "
                                                         f"{unit or ''} {'higher' if slope >= 0 else 'lower'} in the same month "
                                                         f"(correlation {corr:+.2f}); association, not proof of cause."}})
            else:
                drivers.append({"key": key, "name": key, "kind": "history", "source_table": None, "source_column": None,
                                "ontology_reference": None,
                                "description": ("The calendar month the forecast is made from." if key == "month of year" else
                                                f"The {spec['name']} series' own {key}: an input from its history, not a business driver."),
                                "unit": None, "projection": None, "history": [], "relationship": {}})
        # history: the one-month-ahead model on every month it explains
        X, _ = model._xyd(model.v, model.D, 1) if eng == "gbm_drivers" else model._xy(model.v, 1)
        ex1 = shap.TreeExplainer(model.models[0])
        sv = np.asarray(ex1.shap_values(X))
        e1 = float(np.ravel(ex1.expected_value)[0])
        first_t = model.L - 1
        for i in range(len(X)):
            t = first_t + i
            base = float(model.v[t]) if model.v[t] != 0 else 1e-9
            contrib = {keys[jj]: float(sv[i][jj]) * base for jj in range(len(keys))}
            vals = {}
            for dd in drivers:
                if dd["kind"] == "business":
                    # a version trained on projected drivers is explained with the value it used for that month
                    used = model._target_driver(model.D, t, 1)[1][model.names.index(dd["key"])]
                    vals[dd["key"]] = (float(used), "projected" if getattr(model, "feature_mode", "realized") == "projected" else "actual")
                else:
                    vals[dd["key"]] = (float(X[i][keys.index(dd["key"])]), "actual")
            start = base * (1 + e1)
            value = start + sum(contrib.values())
            periods.append({"period": _me(y.index[t + 1]).date(), "kind": "history", "step": None, "baseline": start, "value": value,
                            "actual": float(model.v[t + 1]), "lower_80": None, "upper_80": None, "contributions": contrib,
                            "values": vals, "method": "SHAP of the one-month-ahead model (how the model explains a month it has seen)"})
        proj = model.projected(h) if eng == "gbm_drivers" else {}
        for k in range(1, h + 1):
            x = model.features_for(k) if eng == "gbm_drivers" else model.features()
            mk = model.models[min(k, len(model.models)) - 1]
            exk = shap.TreeExplainer(mk)
            svk = np.asarray(exk.shap_values(x))[0]
            ek = float(np.ravel(exk.expected_value)[0])
            contrib = {keys[jj]: float(svk[jj]) * last for jj in range(len(keys))}
            vals = {}
            for dd in drivers:
                if dd["kind"] == "business":
                    vals[dd["key"]] = (float(proj[dd["key"]][k - 1]), "projected")
                else:
                    vals[dd["key"]] = (float(x[0][keys.index(dd["key"])]), "actual")
            target = _me(fc.index[k - 1]).date()
            s = stored_by.get(target.isoformat()) or {}
            periods.append({"period": target, "kind": "forecast", "step": k, "baseline": last * (1 + ek), "value": float(s.get("predicted_value", fc["mean"].iloc[k - 1])),
                            "actual": None, "lower_80": s.get("lower_80"), "upper_80": s.get("upper_80"), "contributions": contrib,
                            "values": vals, "method": f"SHAP of the step model for month {k} (out of sample)"})
        kind = "shap"
        method = "SHAP values (TreeExplainer) of the model's own inputs, per month"
        baseline_label = "Last actual moved by the model's average change"
        note = ("Business drivers are the inputs chosen for this prediction; the series' own history (recent changes, month of "
                "year) is shown apart. The bars show what the model uses, not what causes the outcome.")
    else:
        names = {"level": "Underlying level", "season": "Seasonal effect", "adjust": "Trend and model adjustment",
                 "remainder": "Irregular (remainder)", "change": "Model's change from the last actual"}
        desc = {"season": "How much the calendar month of the period typically lifts or lowers the series (STL decomposition, period 12).",
                "adjust": "The model's own trend and adjustment beyond the level and the season.",
                "remainder": "What the trend and the season do not explain in a month that has happened.",
                "change": "How far the model moves the forecast from the last actual."}
        if len(y) >= 24:
            from statsmodels.tsa.seasonal import STL

            res = STL(y.to_numpy(dtype=float), period=12, robust=True).fit()
            for key in ("season", "adjust", "remainder"):
                drivers.append({"key": key, "name": names[key], "kind": "component", "source_table": None, "source_column": None,
                                "ontology_reference": None, "description": desc[key], "unit": unit, "projection": None, "history": [],
                                "relationship": {}})
            for i, p in enumerate(y.index[-HISTORY_MONTHS:], start=len(y) - min(HISTORY_MONTHS, len(y))):
                periods.append({"period": _me(p).date(), "kind": "history", "step": None, "baseline": float(res.trend[i]),
                                "value": float(y.iloc[i]), "actual": float(y.iloc[i]), "lower_80": None, "upper_80": None,
                                "contributions": {"season": float(res.seasonal[i]), "remainder": float(res.resid[i])}, "values": {},
                                "method": "STL split of the history: trend, season, remainder"})
            level = float(res.trend[-1])
            months_idx = pd.DatetimeIndex(y.index).month
            for k in range(1, h + 1):
                dte = fc.index[k - 1]
                same = [i for i in range(len(y)) if months_idx[i] == pd.Timestamp(dte).month]
                season = float(res.seasonal[same[-1]]) if same else 0.0
                target = _me(dte).date()
                s = stored_by.get(target.isoformat()) or {}
                f = float(s.get("predicted_value", fc["mean"].iloc[k - 1]))
                periods.append({"period": target, "kind": "forecast", "step": k, "baseline": level, "value": f, "actual": None,
                                "lower_80": s.get("lower_80"), "upper_80": s.get("upper_80"),
                                "contributions": {"season": season, "adjust": f - level - season}, "values": {},
                                "method": "The forecast against the history's level and the target month's season"})
            kind, method, baseline_label = "components", "Time-series components (STL, period 12) of the history and the forecast", "Underlying level (trend)"
        else:
            drivers.append({"key": "change", "name": names["change"], "kind": "component", "source_table": None, "source_column": None,
                            "ontology_reference": None, "description": desc["change"], "unit": unit, "projection": None, "history": [],
                            "relationship": {}})
            for k in range(1, h + 1):
                target = _me(fc.index[k - 1]).date()
                s = stored_by.get(target.isoformat()) or {}
                f = float(s.get("predicted_value", fc["mean"].iloc[k - 1]))
                periods.append({"period": target, "kind": "forecast", "step": k, "baseline": last, "value": f, "actual": None,
                                "lower_80": s.get("lower_80"), "upper_80": s.get("upper_80"), "contributions": {"change": f - last},
                                "values": {}, "method": "Change from the last actual (too little history for a seasonal split)"})
            kind, method, baseline_label = "change", "Change from the last actual (less than two years of history)", "Last actual"
        note = (f"{ENGINE_NAMES.get(eng, eng)} forecasts from the series itself and uses no business drivers; the split is the "
                "series' own level, season and the model's adjustment.")
    # validation: every month's baseline + contributions = its value
    for p in periods:
        p["reconciles"] = abs(p["baseline"] + sum(p["contributions"].values()) - p["value"]) <= TOL * max(1.0, abs(p["value"]))
    bad = [p["period"].isoformat() for p in periods if p["kind"] == "forecast" and not p["reconciles"]]
    if bad:
        raise ValueError(f"The attribution does not add up to the forecast for {', '.join(bad)}.")
    # global importance over the forecast months
    fcs = [p for p in periods if p["kind"] == "forecast"]
    glob = []
    for d in drivers:
        cs = [p["contributions"].get(d["key"], 0.0) for p in fcs]
        if not cs:
            continue
        glob.append({"key": d["key"], "mean_absolute": float(np.mean(np.abs(cs))), "mean_signed": float(np.mean(cs)),
                     "mean_positive": float(np.mean([max(c, 0.0) for c in cs])), "mean_negative": float(np.mean([min(c, 0.0) for c in cs]))})
    glob.sort(key=lambda g: -g["mean_absolute"])
    for i, g in enumerate(glob, start=1):
        g["rank"] = i
    hist = [p for p in periods if p["kind"] == "history"][-HISTORY_MONTHS:]
    return {"run": run, "mv": mv, "spec": spec, "unit": unit, "horizon": h, "kind": kind, "method": method,
            "baseline_label": baseline_label, "note": note, "last_actual": (_me(y.index[-1]).date(), last),
            "drivers": drivers, "global": glob, "periods": hist + fcs}


def _write(eid: int, out: dict[str, Any]) -> None:
    with store.tx() as cur:
        cur.execute("DELETE FROM pi_explanation_driver WHERE explanation_run_id=%s", (eid,))
        cur.execute("DELETE FROM pi_explanation_period WHERE explanation_run_id=%s", (eid,))
        ids: dict[str, int] = {}
        for d in out["drivers"]:
            cur.execute("""INSERT INTO pi_explanation_driver (explanation_run_id, key, business_name, kind, source_table, source_column,
                           ontology_reference, business_description, measurement_unit, projection, history, relationship)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (eid, d["key"], d["name"], d["kind"], d["source_table"], d["source_column"], d["ontology_reference"],
                         d["description"], d["unit"], d["projection"], store.j(d["history"]), store.j(d["relationship"])))
            ids[d["key"]] = cur.fetchone()["id"]
        for g in out["global"]:
            cur.execute("""INSERT INTO pi_explanation_global (explanation_run_id, driver_id, mean_absolute, mean_signed, mean_positive,
                           mean_negative, importance_rank) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (eid, ids[g["key"]], g["mean_absolute"], g["mean_signed"], g["mean_positive"], g["mean_negative"], g["rank"]))
        for p in out["periods"]:
            cur.execute("""INSERT INTO pi_explanation_period (explanation_run_id, period, kind, step, baseline, value, actual, lower_80,
                           upper_80, reconciles, method) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (eid, p["period"], p["kind"], p["step"], p["baseline"], p["value"], p["actual"], p["lower_80"], p["upper_80"],
                         p["reconciles"], p["method"]))
            for key, c in p["contributions"].items():
                v = p["values"].get(key)
                cur.execute("""INSERT INTO pi_explanation_monthly (explanation_run_id, period, driver_id, contribution, driver_value,
                               driver_value_type) VALUES (%s,%s,%s,%s,%s,%s)""",
                            (eid, p["period"], ids[key], c, v[0] if v else None, v[1] if v else None))
        la_p, la_v = out["last_actual"]
        cur.execute("""UPDATE pi_explanation_run SET status='ready', method=%s, kind=%s, unit=%s, horizon=%s, baseline_label=%s,
                       last_actual_period=%s, last_actual_value=%s, note=%s, error=NULL, finished_at=now() WHERE id=%s""",
                    (out["method"], out["kind"], out["unit"], out["horizon"], out["baseline_label"], la_p, la_v, out["note"], eid))


def process(eid: int) -> str:
    """Calculate and store one queued explanation; a failure is retried up to MAX_ATTEMPTS times."""
    job = store.q("SELECT * FROM pi_explanation_run WHERE id=%s", (eid,), one=True)
    tenant = next((t for t in tenancy.all_tenants() if t.tenant_id == job["tenant_id"]), None)
    if tenant is None:
        store.q("UPDATE pi_explanation_run SET status='unavailable', error='The organisation is gone', finished_at=now() WHERE id=%s", (eid,))
        return "unavailable"
    try:
        out = calculate(tenant, job["forecast_run_id"])
        _write(eid, out)
        return "ready"
    except (LookupError, ValueError) as exc:  # a fact about the run, not a passing failure: no retry
        store.q("UPDATE pi_explanation_run SET status='failed', error=%s, finished_at=now() WHERE id=%s", (str(exc)[:500], eid))
        return "failed"
    except Exception as exc:  # noqa: BLE001
        logger.exception("Explanation %s failed", eid)
        st = "failed" if job["attempts"] >= MAX_ATTEMPTS else "queued"
        wait = backoff_seconds(job["attempts"])
        store.q("""UPDATE pi_explanation_run SET status=%s, error=%s, finished_at=CASE WHEN %s='failed' THEN now() END,
                   next_attempt_at=CASE WHEN %s='queued' THEN now() + make_interval(secs => %s) END WHERE id=%s""",
                (st, f"{type(exc).__name__}: {exc}"[:500], st, st, wait, eid))
        return st


def reap() -> dict[str, int]:
    """Jobs left 'running' by a process that stopped. Called only by the worker holding the lock (only that worker runs
    jobs), so every 'running' row is orphaned: out of attempts it fails, else it is queued again after a backoff."""
    failed = store.q("""UPDATE pi_explanation_run SET status='failed', finished_at=now(),
                            error=coalesce(error || ' · ', '') || 'Stopped while it was being calculated, ' || attempts || ' times'
                        WHERE status='running' AND attempts >= %s RETURNING id""", (MAX_ATTEMPTS,)) or []
    queued = store.q("""UPDATE pi_explanation_run SET status='queued',
                            next_attempt_at = now() + make_interval(secs => least(%s, %s * power(2, greatest(attempts, 1) - 1)))
                        WHERE status='running' AND attempts < %s RETURNING id""", (RETRY_MAX_S, RETRY_BASE_S, MAX_ATTEMPTS)) or []
    return {"failed": len(failed), "queued": len(queued)}


def tick() -> int:
    """Take queued explanations one by one (one worker at a time across processes: a session advisory lock)."""
    ensure()
    done = 0
    with store.conn() as c:
        if not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,)).fetchone()["ok"]:
            return 0
        try:
            reap()
            while not _stop.is_set():
                r = c.execute("""UPDATE pi_explanation_run SET status='running', attempts=attempts+1, started_at=now()
                                 WHERE id = (SELECT id FROM pi_explanation_run WHERE status='queued'
                                               AND (next_attempt_at IS NULL OR next_attempt_at <= now()) ORDER BY created_at
                                             FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id""").fetchone()
                if not r:
                    break
                process(r["id"])
                done += 1
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return done


def _loop() -> None:
    if _stop.wait(15):
        return
    try:
        backfill()
    except Exception:  # noqa: BLE001
        logger.exception("Explanation backfill failed")
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001
            logger.exception("Explanation pass failed")
        _wake.wait(20)
        _wake.clear()


def start() -> None:
    """Start the worker (from the app's lifespan only)."""
    global _started, _thread
    if _started or os.environ.get("PREDICT_EXPLAIN", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="forecast-explanations", daemon=True)
    _thread.start()


def stop(timeout: float = 2.0) -> None:
    global _started, _thread
    _stop.set()
    _wake.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False


# ----------------------------------------------------------------------------------------------- reading


def latest_for_run(tenant_id: str, run_id: int) -> dict[str, Any]:
    """The stored explanation of a forecast run (its latest version), as the Drivers tab reads it."""
    ensure()
    e = store.q("""SELECT e.*, mv.version_label, mv.engine FROM pi_explanation_run e JOIN pi_model_version mv ON mv.id=e.model_version_id
                   WHERE e.forecast_run_id=%s AND e.tenant_id=%s ORDER BY e.version DESC LIMIT 1""", (run_id, tenant_id), one=True)
    if not e:
        run = store.q("SELECT id FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (run_id, tenant_id), one=True)
        if not run:
            raise LookupError("No such forecast run in your organisation.")
        enqueue(tenant_id, run_id)
        return {"status": "queued", "forecast_run_id": run_id}
    head = {"status": e["status"], "explanation_id": e["id"], "forecast_run_id": run_id, "model_version_id": e["model_version_id"],
            "model_version": e["version_label"], "engine": e["engine"], "data_version": e["data_version"], "error": e["error"],
            "calculated_at": e["finished_at"]}
    if e["status"] != "ready":
        return head
    drivers = store.q("SELECT * FROM pi_explanation_driver WHERE explanation_run_id=%s ORDER BY id", (e["id"],))
    glob = {g["driver_id"]: g for g in store.q("SELECT * FROM pi_explanation_global WHERE explanation_run_id=%s", (e["id"],))}
    periods = store.q("SELECT * FROM pi_explanation_period WHERE explanation_run_id=%s ORDER BY period", (e["id"],))
    monthly = store.q("SELECT * FROM pi_explanation_monthly WHERE explanation_run_id=%s", (e["id"],))
    by: dict[str, dict[int, dict[str, Any]]] = {}
    for m in monthly:
        by.setdefault(str(m["period"])[:10], {})[m["driver_id"]] = m
    return {**head, "method": e["method"], "kind": e["kind"], "unit": e["unit"], "horizon": e["horizon"],
            "baseline_label": e["baseline_label"], "note": e["note"],
            "last_actual": {"period": e["last_actual_period"], "value": e["last_actual_value"]},
            "drivers": [{"id": d["id"], "key": d["key"], "name": d["business_name"], "kind": d["kind"], "source_table": d["source_table"],
                         "source_column": d["source_column"], "ontology_reference": d["ontology_reference"],
                         "description": d["business_description"], "unit": d["measurement_unit"], "projection": d["projection"],
                         "history": d["history"], "relationship": d["relationship"],
                         **({k: glob[d["id"]][k] for k in ("mean_absolute", "mean_signed", "mean_positive", "mean_negative", "importance_rank")}
                            if d["id"] in glob else {})} for d in drivers],
            "periods": [{"period": str(p["period"])[:10], "kind": p["kind"], "step": p["step"], "baseline": p["baseline"], "value": p["value"],
                         "actual": p["actual"], "lower_80": p["lower_80"], "upper_80": p["upper_80"], "reconciles": p["reconciles"],
                         "method": p["method"],
                         "contributions": {str(k): v["contribution"] for k, v in by.get(str(p["period"])[:10], {}).items()},
                         "values": {str(k): {"value": v["driver_value"], "type": v["driver_value_type"]}
                                    for k, v in by.get(str(p["period"])[:10], {}).items() if v["driver_value"] is not None}}
                        for p in periods]}


def recalculate(tenant_id: str, run_id: int) -> dict[str, Any]:
    """A new version of a run's explanation (the earlier versions stay)."""
    ensure()
    run = store.q("SELECT * FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (run_id, tenant_id), one=True)
    if not run:
        raise LookupError("No such forecast run in your organisation.")
    v = store.q("SELECT coalesce(max(version), 0) + 1 AS v FROM pi_explanation_run WHERE forecast_run_id=%s", (run_id,), one=True)["v"]
    store.q("""INSERT INTO pi_explanation_run (tenant_id, forecast_run_id, version, spec_id, model_version_id, data_version)
               VALUES (%s,%s,%s,%s,%s,%s)""", (tenant_id, run_id, v, run["spec_id"], run["model_version_id"], run["data_version"]))
    _wake.set()
    return {"status": "queued", "version": v}
