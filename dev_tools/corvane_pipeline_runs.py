"""Corvane Energy Group (fictional): record one reconciliation run per source system in ``data_pipeline_run``.

Corvane's data is generated (``gen_corvane_fpa.py --reset --split``): the warehouse ``corvane_energy_group`` and, copied
from it, the five source-system databases. Each source system is reconciled with the warehouse table by table
(``auto_ontology.data_ops.reconcile``: row counts and every numeric column's sum); the same assets run in Dagster
(``orchestration/dagster``). Runs inside the backend container, after the generator (the daily refresh does it):

    docker exec -i auto-ontology python - < dev_tools/corvane_pipeline_runs.py
"""

from datetime import datetime, timezone

from auto_ontology.data_ops.reconcile import run_system

TENANT, WAREHOUSE = "corvane_energy_group", "corvane_energy_group"
SYSTEMS = ["corvane_erp_finance", "corvane_procurement", "corvane_capex_projects", "corvane_ops_historian",
           "corvane_market_hr"]

batch = f"corvane-{datetime.now(timezone.utc):%Y%m%d%H%M}"
for db in SYSTEMS:
    r = run_system(TENANT, WAREHOUSE, db, f"reconcile.{db.removeprefix('corvane_')}", batch)
    verdict = "all checks pass" if r["status"] == "SUCCEEDED" else f"{r['failed']} checks failed"
    print(f"{db}: {r['tables']} tables, {verdict}")
