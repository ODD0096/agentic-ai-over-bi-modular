"""Reconcile a source-system database with the warehouse, table by table, and record it as a pipeline run.

For an organisation whose source systems are copies of warehouse schemas (Corvane's generated data:
``dev_tools/gen_corvane_fpa.py --split``) no extraction moves rows between them, so none is recorded as one. What is
recorded, per source system, is a reconciliation: per table, the row count and the sum of every numeric column must be
equal in the source and the warehouse (``source_to_warehouse_count``, ``sum_<column>``). The run passes
(``SUCCEEDED``) only when every check does; otherwise it is ``BLOCKED``. One append-only ``data_pipeline_run`` row per
source system and run, pipeline ``reconcile.<system>``.

Run from Dagster (``orchestration/dagster``) or ``dev_tools/corvane_pipeline_runs.py`` (the daily refresh).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from auto_ontology.data_ops.db import connect
from auto_ontology.data_ops.etl import RUN_DDL

NUMERIC = ("numeric", "integer", "bigint", "smallint", "double precision", "real")


def numeric_tables(db: str) -> dict[str, list[str]]:
    """schema.table -> its numeric columns, for every table of the database."""
    with connect(db, read_only=True) as c:
        rows = c.execute(
            "SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1, 2, ordinal_position"
        ).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        cols = out.setdefault(f"{r['table_schema']}.{r['table_name']}", [])
        if r["data_type"] in NUMERIC:
            cols.append(r["column_name"])
    return out


def measure(db: str, table: str, cols: list[str]) -> dict[str, str]:
    """The table's row count and the sum of each column, as text (exact)."""
    schema, name = table.split(".")
    from auto_ontology.data_ops.copy_pipeline import _q  # noqa: PLC0415 — copy_pipeline imports this module

    sums = ", ".join(f"sum({_q(c)})::text AS {_q(c)}" for c in cols)
    with connect(db, read_only=True) as c:
        r = c.execute(
            f"SELECT count(*)::text AS n{', ' + sums if sums else ''} FROM {_q(schema)}.{_q(name)}"
        ).fetchone()
    return {k: (v if v is not None else "0") for k, v in r.items()}


def compare(
    src: dict[str, str], wh: dict[str, str], cols: list[str]
) -> dict[str, dict[str, Any]]:
    """The checks of one table: row count, then the sum of each numeric column."""
    t: dict[str, dict[str, Any]] = {
        "source_to_warehouse_count": {
            "ok": src["n"] == wh.get("n"),
            "source": int(src["n"]),
            "warehouse": int(wh["n"]) if "n" in wh else None,
        }
    }
    for col in cols:
        t[f"sum_{col}"] = {
            "ok": src[col] == wh.get(col),
            "source": src[col],
            "warehouse": wh.get(col),
        }
    return t


def run_system(
    tenant_id: str,
    warehouse: str,
    source_db: str,
    pipeline: str,
    batch: str | None = None,
) -> dict[str, Any]:
    """Reconcile one source database with the warehouse and record the run. Returns status, counts and failed checks."""
    started = datetime.now(timezone.utc)
    counts: dict[str, int] = {}
    checks: dict[str, dict[str, Any]] = {}
    for table, cols in numeric_tables(source_db).items():
        src = measure(source_db, table, cols)
        try:
            wh = measure(warehouse, table, cols)
        except Exception as exc:  # noqa: BLE001 — a table the warehouse lacks fails its checks
            wh = {"error": str(exc).splitlines()[0]}
        counts[table] = int(src["n"])
        checks[table] = compare(src, wh, cols)
    ok = all(x["ok"] for t in checks.values() for x in t.values())
    failed = sum(1 for t in checks.values() for x in t.values() if not x["ok"])
    digest = hashlib.sha256(json.dumps(checks, sort_keys=True).encode()).hexdigest()
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    with connect("platform_store") as store:
        store.execute(RUN_DDL)
        store.execute(
            """INSERT INTO data_pipeline_run (tenant_id, run_id, pipeline, pipeline_version, batch_id, status, counts,
                   checks, source_checksum, provenance_tier, started_at)
               VALUES (%s, %s, %s, 'reconcile-1', %s, %s, %s, %s, %s, 'SYNTHETIC_GENERATED', %s)""",
            (
                tenant_id,
                run_id,
                pipeline,
                batch or f"reconcile-{started:%Y%m%d%H%M}",
                "SUCCEEDED" if ok else "BLOCKED",
                json.dumps(counts),
                json.dumps(checks),
                f"sha256:{digest}",
                started,
            ),
        )
    return {
        "run_id": run_id,
        "status": "SUCCEEDED" if ok else "BLOCKED",
        "tables": len(checks),
        "failed": failed,
        "counts": counts,
        "checks": checks,
    }
