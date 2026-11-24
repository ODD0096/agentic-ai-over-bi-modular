"""Driver lineage (Predictive Admin V3, slice 3): where the target and every driver of a model version come from.

For each input of the version's specification: the connector (the catalog database's connection type, never its
credentials), the database, schema, table and column, each resolved against the catalog now — an input whose table or
column the catalog no longer knows is shown as not found, never filled in — plus how it is aggregated and transformed,
when a value counts as known (its availability column or the period end plus the lag), its unit, the table's data owner
when the catalog records one, and the input's share of the model's attribution in this version's run.

Source details are shown to people with a predictions role (or an organisation administrator); anyone else sees the
inputs by name with the source redacted.
"""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy
from auto_ontology.server.packs import tenantdb

from . import dataset, governance, risk, store

CONNECTOR = {
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mssql": "SQL Server",
    "snowflake": "Snowflake",
    "bigquery": "BigQuery",
    "databricks": "Databricks",
}


def _catalog(database: str, table: str, columns: list[str]) -> dict[str, Any]:
    """The catalog's nodes for one table and some of its columns; missing ones are absent from the result."""
    schema, _, name = table.partition(".")
    with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:
        db = c.execute(
            "SELECT id, dialect, connection->>'type' AS type, pulled FROM catalog_database WHERE name=%s",
            (database,),
        ).fetchone()
        if not db:
            return {}
        t = c.execute(
            """SELECT t.id, t.description, t.owner_id FROM catalog_table t JOIN catalog_schema s ON s.id=t.schema_id
                         WHERE s.database_id=%s AND s.name=%s AND t.name=%s""",
            (db["id"], schema, name),
        ).fetchone()
        cols = {}
        if t:
            for r in c.execute(
                """SELECT col.name, col.data_type, coalesce(ca.description, col.description) AS description,
                                         ca.name AS attribute
                                  FROM catalog_column col
                                  LEFT JOIN column__has_attribute ha ON ha.column_id = col.id
                                  LEFT JOIN column_attribute ca ON ca.id = ha.attribute_id
                                  WHERE col.table_id=%s AND col.name = ANY(%s)""",
                (t["id"], columns),
            ).fetchall():
                cols[r["name"]] = r
    return {"database": db, "table": t, "columns": cols}


def _input(
    database: str,
    cfg: dict[str, Any],
    role: str,
    label: str,
    lag_days: int,
    share: float | None,
) -> dict[str, Any]:
    table = cfg.get("table", "")
    schema, _, tname = table.partition(".")
    wanted = [
        c
        for c in (
            cfg.get("measure_column"),
            cfg.get("date_column"),
            cfg.get("availability_column"),
        )
        if c
    ]
    cat = _catalog(database, table, wanted)
    db, t, cols = cat.get("database"), cat.get("table"), cat.get("columns") or {}
    measure = cfg.get("measure_column")
    agg = cfg.get("aggregation", "sum")
    how = (
        "count of rows"
        if agg == "count" or not measure
        else f"monthly {'sum' if agg == 'sum' else 'average'}"
    )
    if cfg.get("semantics") == "stock":
        how = "last value in the month"
    elif cfg.get("per_day"):
        how += ", divided by the days observed"
    if cfg.get("scope"):
        how += f", only rows where {cfg['scope']['column']} = {cfg['scope']['value']}"
    if role == "driver":
        how += "; the model uses its change from the origin to the target month, in standard deviations"
    av = cfg.get("availability_column")
    mc = cols.get(measure) if measure else None
    return {
        "role": role,
        "label": label,
        "connector": {
            "id": db["id"],
            "type": CONNECTOR.get(
                str(db.get("type") or db.get("dialect") or "").lower(),
                db.get("type") or db.get("dialect") or "Database",
            ),
            "catalogued": db["pulled"].isoformat() if db.get("pulled") else None,
        }
        if db
        else None,
        "database": database,
        "schema": schema,
        "table": tname,
        "column": measure,
        "date_column": cfg.get("date_column"),
        "found": {
            "database": bool(db),
            "table": bool(t),
            "column": (measure in cols) if measure else bool(t),
            "date_column": cfg.get("date_column") in cols,
        },
        "column_type": (mc or {}).get("data_type"),
        "column_description": (mc or {}).get("description"),
        "attribute": (mc or {}).get("attribute"),
        "table_description": (t or {}).get("description"),
        "owner_id": (t or {}).get("owner_id"),
        "unit": cfg.get("unit"),
        "transformation": how,
        "availability": f"when column {av} says the row was known"
        if av
        else (
            "at the end of its month"
            if not lag_days
            else f"{lag_days} day(s) after the end of its month"
        )
        + "; the source has no availability column",
        "share": share,
    }


def _redact(row: dict[str, Any]) -> dict[str, Any]:
    keep = ("role", "label", "transformation", "share", "unit")
    return {**{k: row.get(k) for k in keep}, "redacted": True}


def for_version(tenant: tenancy.Tenant, user_id: str, mv_id: int) -> dict[str, Any]:
    """The lineage of one model version: its run, data version and every input with its source."""
    mv = store.q(
        """SELECT id, spec_id, version_label, engine, mlflow_run_id, evidence->'data_version' AS data_version,
                           evidence->'dataset_id' AS dataset_id, evidence->'explanation'->'features' AS features
                    FROM pi_model_version WHERE id=%s AND tenant_id=%s""",
        (mv_id, tenant.tenant_id),
        one=True,
    )
    if not mv:
        raise LookupError("No such model version.")
    spec = store.q(
        "SELECT name, config FROM pi_spec WHERE id=%s AND tenant_id=%s",
        (mv["spec_id"], tenant.tenant_id),
        one=True,
    )
    cfg = spec["config"]
    lag = int(cfg.get("availability_lag_days", 0))
    shares = {
        f["family"]: f["share"]
        for f in risk.families(mv["features"] or [])
        if f["driver"]
    }
    db = tenant.catalog_database
    rows = [_input(db, cfg["target"], "target", spec["name"], lag, None)]
    for d in cfg.get("drivers") or []:
        label = dataset.driver_label(d)
        rows.append(_input(db, d, "driver", label, lag, shares.get(label)))
    rows[1:] = sorted(rows[1:], key=lambda r: -(r["share"] or 0))
    full = bool(governance.roles_of(tenant.tenant_id, user_id))
    return {
        "model": {
            "id": mv["id"],
            "version_label": mv["version_label"],
            "engine": mv["engine"],
            "mlflow_run_id": mv["mlflow_run_id"],
            "data_version": mv["data_version"],
            "dataset_id": mv["dataset_id"],
        },
        "inputs": rows if full else [_redact(r) for r in rows],
        "redacted": not full,
        "note": "Every source is resolved against the catalog now. The share is this version's attribution (SHAP), "
        "what the model leans on, not what causes the outcome.",
    }
