"""Data operations in Dagster (owner, 20 Nov 2026: "I want to see the Dagster visualisation"; "install Dagster for
real").

The assets are the platform's own pipelines, read from their definitions when the code location loads (Admin → Data
operations reloads it after a pipeline is created):

* **copy pipelines** (``auto_ontology.data_ops.copy_pipeline``, built in Admin → Data operations): per pipeline one
  multi-asset whose assets are the warehouse tables it loads, each depending on its source table (an external asset),
  with two asset checks per table — the row count and every numeric column's sum, source against warehouse. One job
  per pipeline; a daily schedule when the pipeline asks for one.
* **reconciliations** (``auto_ontology.data_ops.reconcile``): per organisation whose source systems are copies of its
  warehouse (Corvane), one asset per source system with its check, and one job. Its schedule is stopped: the daily
  refresh on the host runs it (``scripts/corvane_daily_refresh.sh``); start it here to let Dagster run it instead.

Every run, from here or elsewhere, writes the same append-only ``data_pipeline_run`` row, which Admin → Data
operations shows; the Dagster run id is kept as the run's batch.
"""

from typing import Any

import dagster as dg

from auto_ontology.data_ops import copy_pipeline, reconcile
from auto_ontology.server import tenancy

# organisations whose source systems are copies of warehouse schemas: (tenant, warehouse, source databases)
RECONCILED = {
    "corvane_energy_group": (
        "corvane_erp_finance",
        "corvane_procurement",
        "corvane_capex_projects",
        "corvane_ops_historian",
        "corvane_market_hr",
    ),
}


def _warehouse(tenant_id: str) -> str:
    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    if t is None:
        raise dg.Failure(f"No organisation {tenant_id}")
    return t.catalog_database


def _copy(
    p: dict,
) -> tuple[list, dg.AssetsDefinition, Any, list]:
    tenant, pid, schema = p["tenant_id"], p["pipeline_id"], p["target_schema"]
    group = f"{tenant}__{pid}"
    sources, specs, checks = [], [], []
    keys: dict[str, dg.AssetKey] = {}
    for t in p["tables"]:
        s_schema, name = t.split(".")
        src = dg.AssetKey([tenant, p["source_db"], s_schema, name])
        sources.append(
            dg.AssetSpec(
                src,
                group_name=group,
                kinds={"postgres"},
                description=f"{p['source_db']}.{t}: the source table (read, never written)",
            )
        )
        key = dg.AssetKey([tenant, "warehouse", schema, name])
        keys[t] = key
        specs.append(
            dg.AssetSpec(
                key,
                deps=[src],
                group_name=group,
                kinds={"postgres"},
                description=f"{schema}.{name} in the warehouse: a full copy of {p['source_db']}.{t}",
            )
        )
        checks += [
            dg.AssetCheckSpec(
                "row_count_matches",
                asset=key,
                blocking=True,
                description="The same number of rows in the source and the warehouse",
            ),
            dg.AssetCheckSpec(
                "sums_match",
                asset=key,
                blocking=True,
                description="The same sum of every numeric column in the source and the warehouse",
            ),
        ]

    @dg.multi_asset(
        name=f"load__{group}",
        specs=specs,
        check_specs=checks,
        can_subset=False,
        description=f"{p['name']}: {p['source_db']} → warehouse schema {schema}",
    )
    def load(context: dg.AssetExecutionContext):  # noqa: ANN202 — a generator of Dagster events
        r = copy_pipeline.run(tenant, _warehouse(tenant), pid, batch=context.run_id)
        if r["status"] != "SUCCEEDED":
            failed = [
                f"{tbl}: {name}"
                for tbl, tc in r["checks"].items()
                for name, x in tc.items()
                if not x["ok"]
            ]
            raise dg.Failure(
                f"Blocked: the load was rolled back ({len(failed)} checks failed)",
                metadata={
                    "failed checks": dg.MetadataValue.md(
                        "\n".join(f"- {f}" for f in failed)
                    ),
                    "run record": r["run_id"],
                },
            )
        for t, key in keys.items():
            target = f"{schema}.{t.split('.')[1]}"
            tc = r["checks"][target]
            sums = {k: v for k, v in tc.items() if k.startswith("sum_")}
            yield dg.MaterializeResult(
                asset_key=key,
                metadata={"rows": r["counts"][target], "run record": r["run_id"]},
            )
            yield dg.AssetCheckResult(
                asset_key=key,
                check_name="row_count_matches",
                passed=tc["source_to_warehouse_count"]["ok"],
                metadata={
                    "source": tc["source_to_warehouse_count"]["source"],
                    "warehouse": tc["source_to_warehouse_count"]["warehouse"],
                },
            )
            yield dg.AssetCheckResult(
                asset_key=key,
                check_name="sums_match",
                passed=all(x["ok"] for x in sums.values()),
                metadata={"columns": len(sums)},
            )

    job = dg.define_asset_job(
        f"copy__{group}",
        selection=dg.AssetSelection.assets(load),
        description=f"Run the pipeline {p['name']}",
    )
    schedules = (
        [
            dg.ScheduleDefinition(
                job=job,
                cron_schedule="30 6 * * *",
                execution_timezone="Asia/Riyadh",
                default_status=dg.DefaultScheduleStatus.RUNNING,
            )
        ]
        if p["schedule"] == "daily"
        else []
    )
    return sources, load, job, schedules


def _reconcile_asset(tenant: str, db: str, group: str) -> dg.AssetsDefinition:
    system = db.split("_", 1)[1]
    key = dg.AssetKey([tenant, "reconcile", system])

    @dg.asset(
        key=key,
        deps=[dg.AssetKey([tenant, db]), dg.AssetKey([tenant, "warehouse"])],
        group_name=group,
        kinds={"postgres"},
        check_specs=[
            dg.AssetCheckSpec(
                "reconciles",
                asset=key,
                description=(
                    "Every table: the same row count and numeric sums as the warehouse"
                ),
            )
        ],
        description=f"{db} reconciled with the warehouse: row counts and numeric sums per table",
    )
    def rec(context: dg.AssetExecutionContext):  # noqa: ANN202 — a generator of Dagster events
        r = reconcile.run_system(
            tenant, _warehouse(tenant), db, f"reconcile.{system}", context.run_id
        )
        yield dg.MaterializeResult(
            metadata={
                "tables": r["tables"],
                "status": r["status"],
                "run record": r["run_id"],
            }
        )
        yield dg.AssetCheckResult(
            passed=r["status"] == "SUCCEEDED", metadata={"failed checks": r["failed"]}
        )

    return rec


def _reconcile(tenant: str, systems: tuple[str, ...]) -> tuple[list, list, Any]:
    group = f"{tenant}__reconciliation"
    sources = [
        dg.AssetSpec(
            dg.AssetKey([tenant, db]),
            group_name=group,
            kinds={"postgres"},
            description=f"The source system {db}",
        )
        for db in systems
    ]
    sources.append(
        dg.AssetSpec(
            dg.AssetKey([tenant, "warehouse"]),
            group_name=group,
            kinds={"postgres"},
            description="The organisation's warehouse",
        )
    )
    assets = [_reconcile_asset(tenant, db, group) for db in systems]
    job = dg.define_asset_job(
        f"reconcile__{tenant}", selection=dg.AssetSelection.groups(group)
    )
    return sources, assets, job


def build() -> dg.Definitions:
    external: dict[
        dg.AssetKey, dg.AssetSpec
    ] = {}  # a source table two pipelines read is one asset
    assets: list = []
    jobs: list = []
    schedules: list = []
    for p in copy_pipeline.list_pipelines():
        sources, load, job, sch = _copy(p)
        external.update({x.key: x for x in sources if x.key not in external})
        assets.append(load)
        jobs.append(job)
        schedules += sch
    for tenant, systems in RECONCILED.items():
        sources, recs, job = _reconcile(tenant, systems)
        external.update({x.key: x for x in sources if x.key not in external})
        assets += recs
        jobs.append(job)
        schedules.append(
            dg.ScheduleDefinition(
                job=job,
                cron_schedule="45 6 * * *",
                execution_timezone="Asia/Riyadh",
                default_status=dg.DefaultScheduleStatus.STOPPED,
            )
        )
    return dg.Definitions(
        assets=[*external.values(), *assets], jobs=jobs, schedules=schedules
    )


defs = build()
