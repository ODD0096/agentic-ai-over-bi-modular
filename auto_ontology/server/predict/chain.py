"""The full lineage of one model version, from source to screen (owner, 20 Nov 2026: "keep this in the model governance
part of every model, with the exact values of the sources").

The layers, each read from its own record, nothing filled in:
  sources     the target and every driver: database, table, column, resolved against the catalog now (lineage.py)
  ontology    the Term the catalog gives each input table, and whether a person certified it
  dataset     the frozen dataset the version was trained on, month by month, against the source table read now: the
              exact values, and whether the source still holds them
  model       the experiment that made the version, its engine and back-test
  governance  every approval (role, decision, reason, who, when) and the deployment
  forecast    the latest official run from this version, its months and bands
  use         where an approved forecast of this prediction is read (only once an official run exists)
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy
from auto_ontology.server.packs import tenantdb

from . import dataset, lineage, store

AGG = {"sum": "sum", "avg": "avg", "count": "count", "min": "min", "max": "max"}
USE = [  # where an approved, officially run forecast is read on the platform
    ("Dashboards", "Forecast & Outlook and every tile that reads approved forecasts"),
    ("AI insights", "✦ Analyse, the Home insights and the morning brief read the same rows"),
    ("Chief of Staff", "Chat and call answer from the approved forecast"),
]


def _term(database: str, table: str) -> dict[str, Any] | None:
    """The catalog's Term for this table (via table__term), with its certification."""
    schema, _, name = table.partition(".")
    with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:
        return c.execute(
            """SELECT te.id, te.name, te.name_certified AS certified, te.description
                 FROM catalog_table t JOIN catalog_schema s ON s.id = t.schema_id
                 JOIN catalog_database d ON d.id = s.database_id JOIN table__term tt ON tt.table_id = t.id
                 JOIN term te ON te.id = tt.term_id
                WHERE d.name = %s AND s.name = %s AND t.name = %s LIMIT 1""",
            (database, schema, name),
        ).fetchone()


def _dataset_values(path: str | None) -> list[dict[str, Any]]:
    """The frozen dataset's months (period, value, rows behind it) as the training read them."""
    if not path or not Path(path).exists():
        return []
    with open(path, newline="") as f:
        return [{"period": r["period"], "value": float(r["value"]) if r.get("value") not in (None, "") else None,
                 "rows": int(float(r["rows"])) if r.get("rows") else None,
                 "imputed": str(r.get("imputed", "")).lower() == "true"} for r in csv.DictReader(f)]


def _source_values(database: str, target: dict[str, Any]) -> dict[str, float]:
    """The target's monthly values in its source table now, aggregated as the specification says."""
    table, date_col, measure = target.get("table"), target.get("date_column"), target.get("measure_column")
    agg = AGG.get(str(target.get("aggregation", "sum")), "sum")
    if not (table and date_col and measure):
        return {}
    schema, _, name = str(table).partition(".")
    sql = (f'SELECT to_char(date_trunc(\'month\', "{date_col}"), \'YYYY-MM-DD\') AS period, {agg}("{measure}") AS value '
           f'FROM "{schema}"."{name}" WHERE 1=1{dataset._scope_sql(target)} GROUP BY 1')
    try:
        return {r["period"]: float(r["value"]) for r in tenantdb.query(database, sql) if r["value"] is not None}
    except Exception:  # noqa: BLE001 — a source the reader cannot read now is shown as unread, never guessed
        return {}


def for_version(tenant: tenancy.Tenant, user_id: str, mv_id: int) -> dict[str, Any]:
    base = lineage.for_version(tenant, user_id, mv_id)  # raises LookupError for another organisation's version
    mv = store.q(
        """SELECT id, spec_id, experiment_id, engine, version_label, status, metrics, evidence->'dataset_id' AS dataset_id
             FROM pi_model_version WHERE id = %s AND tenant_id = %s""", (mv_id, tenant.tenant_id), one=True)
    spec = store.q("SELECT id, name, config FROM pi_spec WHERE id = %s", (mv["spec_id"],), one=True)
    db = tenant.catalog_database
    inputs = []
    for i in base["inputs"]:
        table = f"{i.get('schema')}.{i.get('table')}" if i.get("schema") else None
        inputs.append({**i, "term": _term(i.get("database") or db, table) if table else None})
    ds = None
    if mv["dataset_id"]:
        ds = store.q("""SELECT id, data_version, rows, first_period, last_period, path, quality_status, created_at
                          FROM pi_dataset WHERE id = %s AND tenant_id = %s""",
                     (int(mv["dataset_id"]), tenant.tenant_id), one=True)
    now = {} if base["redacted"] else _source_values(db, spec["config"].get("target") or {})

    def compared(d: dict[str, Any] | None) -> list[dict[str, Any]]:
        """A frozen dataset's months next to the source now: the exact values, and whether the source still holds them."""
        out = []
        for v in _dataset_values(d["path"]) if d and not base["redacted"] else []:
            src = now.get(v["period"])
            v["source_now"] = src
            v["matches"] = None if src is None or v["value"] is None else abs(src - v["value"]) < 0.0005
            out.append(v)
        return out

    values = compared(ds)
    exp = store.q("""SELECT e.id, e.status, e.started_by, e.started_at, e.finished_at,
                            (SELECT count(*) FROM pi_model_version m WHERE m.experiment_id = e.id) AS versions
                       FROM pi_experiment e WHERE e.id = %s""", (mv["experiment_id"],), one=True)
    rolling = (mv["metrics"] or {}).get("rolling") or {}
    approvals = store.q("""SELECT role, decision, reason, by_user, at FROM pi_approval
                            WHERE model_version_id = %s AND tenant_id = %s ORDER BY at""", (mv_id, tenant.tenant_id))
    deployments = store.q("""SELECT id, environment, status, authorized_by, reason, at, ended_at FROM pi_deployment
                              WHERE model_version_id = %s AND tenant_id = %s ORDER BY at DESC""", (mv_id, tenant.tenant_id))
    run = store.q("""SELECT id, prediction_as_of, data_version, dataset_id, created_by, created_at, publication_status,
                            publication_error, publication_attempts, published_at FROM pi_forecast_run
                      WHERE model_version_id = %s AND tenant_id = %s AND official ORDER BY created_at DESC LIMIT 1""",
                  (mv_id, tenant.tenant_id), one=True)
    run_ds = None
    if run and run.get("dataset_id") and (not ds or int(run["dataset_id"]) != int(ds["id"])):
        run_ds = store.q("""SELECT id, data_version, rows, first_period, last_period, path, quality_status, created_at
                              FROM pi_dataset WHERE id = %s AND tenant_id = %s""", (int(run["dataset_id"]), tenant.tenant_id),
                         one=True)
    run_values = compared(run_ds)
    forecast = []
    if run:
        forecast = store.q("""SELECT target_date, predicted_value, lower_80, upper_80, lower_95, upper_95, unit
                                FROM pi_forecast_value WHERE forecast_run_id = %s ORDER BY target_date""", (run["id"],))
    # the people named in the chain, by name (the screens that show it have no people list of their own)
    ids = {x for x in [exp and exp["started_by"], *(a["by_user"] for a in approvals),
                       *(d["authorized_by"] for d in deployments), run and run["created_by"]] if x}
    people: dict[str, str] = {}
    if ids:
        with psycopg.connect(tenancy._dsn("auto_ontology"), row_factory=dict_row) as c:
            people = {r["id"]: r["name"] or r["email"] for r in c.execute(
                'SELECT id, name, email FROM frontend."user" WHERE id = ANY(%s)', (list(ids),)).fetchall()}
    return {
        "people": people,
        "prediction": spec["name"],
        "model": {**base["model"], "status": mv["status"], "accuracy": None if rolling.get("wape") is None
                  else 100 * (1 - float(rolling["wape"])), "back_tests": rolling.get("n")},
        "inputs": inputs,
        "dataset": ds and {k: ds[k] for k in ("id", "data_version", "rows", "first_period", "last_period",
                                              "quality_status", "created_at")},
        "values": values,
        "values_match": all(v["matches"] for v in values if v["matches"] is not None) if values else None,
        # the official run refits the version on newer data: its own frozen dataset, compared the same way
        "run_dataset": run_ds and {k: run_ds[k] for k in ("id", "data_version", "rows", "first_period", "last_period",
                                                          "quality_status", "created_at")},
        "run_values": run_values,
        "experiment": exp,
        "approvals": approvals,
        "deployments": deployments,
        "official_run": run,
        "forecast": forecast,
        # only a published run is read by the dashboards and the chat (FF-PF-05): an unpublished one is not claimed to be
        "use": [{"where": w, "how": h} for w, h in USE] if run and run.get("publication_status") == "published" else [],
        "redacted": base["redacted"],
    }
