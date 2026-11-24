"""Data → Data Operations: what the organisation's data operations hold now, read from their own records (owner, 20 Nov
2026: "real data plus the catalogue", after the Data Operations Full-screen Studio package).

One read for the screen, for the administrator's own organisation:

* **connections** — each registered database (credential-free: type and database only), whether it is the warehouse or
  a source system, with what the catalog ingested from it (schemas, tables, columns, when it was last pulled) and what
  the ontology made of it (tables with a Term, and how many of those Terms a person certified);
* **documents** — the document repositories (``datasources/documents.py``) with their documents and status;
* **pipelines** — every pipeline that recorded runs (``platform_store.data_pipeline_run``, append-only): its latest run
  (status, batch, watermark, counts, provenance) and how its runs went over the last 30 days;
* **runs** — the latest runs, newest first;
* **quality** — every check of each pipeline's latest run, as the run recorded it (passed or failed, with the source and
  warehouse figures it compared).

Nothing here creates or changes a connection, a run or a check: connections are added through ``/api/connections``.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.data_ops import copy_pipeline, dagster_client
from auto_ontology.server import tenancy

log = logging.getLogger(__name__)

router = APIRouter()


def _catalog(databases: list[str]) -> dict[str, dict[str, Any]]:
    """Per database: schemas, tables, columns, last pull, tables with a Term and certified Terms."""
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    if not databases:
        return {}
    with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:  # noqa: SLF001
        rows = c.execute(
            """SELECT d.name, d.dialect, d.pulled,
                      count(DISTINCT s.id) AS schemas, count(DISTINCT t.id) AS tables,
                      (SELECT count(*) FROM catalog_column cc JOIN catalog_table t2 ON t2.id = cc.table_id
                         JOIN catalog_schema s2 ON s2.id = t2.schema_id WHERE s2.database_id = d.id) AS columns,
                      count(DISTINCT tt.table_id) AS tables_with_term,
                      count(DISTINCT te.id) FILTER (WHERE te.name_certified) AS terms_certified,
                      count(DISTINCT te.id) AS terms
                 FROM catalog_database d LEFT JOIN catalog_schema s ON s.database_id = d.id
                 LEFT JOIN catalog_table t ON t.schema_id = s.id LEFT JOIN table__term tt ON tt.table_id = t.id
                 LEFT JOIN term te ON te.id = tt.term_id
                WHERE d.name = ANY(%s) GROUP BY d.id""",
            (databases,),
        ).fetchall()
    return {r["name"]: r for r in rows}


def _documents(tenant: tenancy.Tenant) -> list[dict[str, Any]]:
    from auto_ontology.server.datasources import documents  # noqa: PLC0415

    try:
        repos = (
            documents.list_documents(tenant.tenant_id, tenant.catalog_database).get(
                "sources"
            )
            or []
        )
    except Exception:  # noqa: BLE001 — no document store: none listed
        return []
    out = []
    for r in repos:
        docs = r.get("documents") or []
        out.append(
            {
                "repository": r.get("name"),
                "connector": r.get("connector"),
                "synthetic": bool(r.get("synthetic")),
                "documents": len(docs),
                "linked": sum(1 for d in docs if d.get("terms")),
                "statuses": {
                    s: sum(1 for d in docs if d.get("status") == s)
                    for s in {d.get("status") for d in docs}
                },
            }
        )
    return out


def _ok(v: Any) -> bool | None:
    """Whether one recorded check passed: ``{"ok": …}``, a boolean, or a list / ``{"unbalanced": […]}`` of exceptions
    that passes when empty. None when the record says nothing either way."""
    if isinstance(v, bool):
        return v
    if isinstance(v, list):
        return not v
    if isinstance(v, dict):
        if "ok" in v:
            return bool(v["ok"])
        lists = [x for x in v.values() if isinstance(x, list)]
        if len(v) == 1 and lists:
            return not lists[0]
    return None


def _checks(checks: Any) -> list[dict[str, Any]]:
    """A run's checks, one row each, as the run recorded them: per table (a feed run) or for the batch (an ETL run),
    with what each compared."""
    out: list[dict[str, Any]] = []
    if not isinstance(checks, dict):
        return out
    for key, v in checks.items():
        if key == "error":
            continue
        ok = _ok(v)
        if ok is not None:
            out.append(
                {
                    "table": None,
                    "check": key,
                    "ok": ok,
                    "source": _side(v, "source", "batch_source"),
                    "warehouse": _side(v, "warehouse", "candidate"),
                }
            )
        elif isinstance(v, dict):  # a table's checks
            for name, c in v.items():
                ok = _ok(c)
                if ok is not None:
                    out.append(
                        {
                            "table": key,
                            "check": name,
                            "ok": ok,
                            "source": _side(c, "source"),
                            "warehouse": _side(c, "warehouse"),
                        }
                    )
    return out


def _side(v: Any, *keys: str) -> Any:
    return next((v[k] for k in keys if isinstance(v, dict) and k in v), None)


# how often a pipeline is expected to run, in hours: the daily feed and the reconciliations run every day; a pipeline
# built here, every day when its schedule says so (otherwise only when someone runs it, so no expectation)
GRACE_HOURS = 2


def expected_every(pipeline: str, definition: dict[str, Any] | None) -> int | None:
    if pipeline.startswith(("feed.", "reconcile.")):
        return 24
    if definition is not None:
        return 24 if definition.get("schedule") == "daily" else None
    return None


def health(
    pipeline: str,
    latest: dict[str, Any],
    q: dict[str, Any],
    definition: dict[str, Any] | None,
    now: datetime,
) -> dict[str, Any]:
    """A pipeline's health from its own record (owner, 20 Nov 2026, after the review against Dagster+, Fivetran and
    Airbyte): Degraded when its latest run failed or was blocked or a check of it failed; Warning when it is later than
    expected (its cadence plus two hours); Healthy when it ran as expected and every check passed; Unknown when nothing
    says what to expect and it recorded no checks. The rule is returned with it."""
    every = expected_every(pipeline, definition)
    age = (now - latest["started_at"]).total_seconds() / 3600
    late = every is not None and age > every + GRACE_HOURS
    if latest["status"] in ("FAILED", "BLOCKED") or q["failed"] or q["error"]:
        state = "Degraded"
    elif late:
        state = "Warning"
    elif every is None and not (q["passed"] + q["failed"]):
        state = "Unknown"
    else:
        state = "Healthy"
    return {
        "health": state,
        "expected_every_hours": every,
        "age_hours": round(age, 1),
        "freshness": "no expectation"
        if every is None
        else ("late" if late else "on time"),
        "due_by": (
            latest["started_at"] + timedelta(hours=every + GRACE_HOURS)
        ).isoformat()
        if every
        else None,
    }


def _people(ids: set[str]) -> dict[str, str]:
    """Person ids → names (or e-mail), for the owners shown."""
    import psycopg  # noqa: PLC0415

    if not ids:
        return {}
    with psycopg.connect(tenancy._dsn("auto_ontology")) as c:  # noqa: SLF001
        return {
            i: n or e
            for i, n, e in c.execute(
                'SELECT id, name, email FROM frontend."user" WHERE id = ANY(%s)',
                (list(ids),),
            ).fetchall()
        }


def view(t: tenancy.Tenant) -> dict[str, Any]:
    from auto_ontology.data_ops.db import connect  # noqa: PLC0415
    from auto_ontology.data_ops.etl import RUN_DDL  # noqa: PLC0415
    from auto_ontology.dal.connections import list_connections  # noqa: PLC0415

    mine = {
        d.casefold() for d in t.databases() if d
    }  # the organisation's databases, as its scope reads them
    conns = [
        {"database": db, "type": c.get("type")}
        for c in list_connections()
        if (db := c.get("database") or c.get("database_name")) and db.casefold() in mine
    ]
    dbs = sorted({c["database"] for c in conns} | {t.catalog_database})
    cat = _catalog(dbs)
    connections = []
    for db in dbs:
        k = cat.get(db) or {}
        connections.append(
            {
                "database": db,
                "type": next(
                    (c["type"] for c in conns if c["database"] == db), k.get("dialect")
                ),
                "role": "warehouse" if db == t.catalog_database else "source system",
                "in_catalog": bool(k),
                "pulled": k.get("pulled"),
                **{
                    x: int(k.get(x) or 0)
                    for x in (
                        "schemas",
                        "tables",
                        "columns",
                        "tables_with_term",
                        "terms",
                        "terms_certified",
                    )
                },
            }
        )
    since = datetime.now(timezone.utc) - timedelta(days=30)
    defs = {
        f"copy.{d['pipeline_id']}": d for d in copy_pipeline.list_pipelines(t.tenant_id)
    }
    with connect("platform_store") as c:
        c.execute(RUN_DDL)
        # the latest run of every pipeline, however many runs there are, and the last 30 days counted per status
        latest = c.execute(
            """SELECT DISTINCT ON (pipeline) run_id, pipeline, pipeline_version, batch_id, status, watermark_from,
                      watermark_to, counts, checks, provenance_tier, started_at, ended_at
                 FROM data_pipeline_run WHERE tenant_id = %s ORDER BY pipeline, started_at DESC""",
            (t.tenant_id,),
        ).fetchall()
        tally = c.execute(
            """SELECT pipeline, status, count(*) AS n FROM data_pipeline_run
                WHERE tenant_id = %s AND started_at >= %s GROUP BY pipeline, status""",
            (t.tenant_id, since),
        ).fetchall()
        runs = c.execute(
            """SELECT run_id, pipeline, pipeline_version, batch_id, status, watermark_from, watermark_to, counts,
                      provenance_tier, started_at, ended_at
                 FROM data_pipeline_run WHERE tenant_id = %s ORDER BY started_at DESC LIMIT 40""",
            (t.tenant_id,),
        ).fetchall()
    pipelines: dict[str, dict[str, Any]] = {}
    for r in sorted(latest, key=lambda r: r["started_at"], reverse=True):
        d = defs.get(r["pipeline"])
        if r["pipeline"].startswith("copy.") and (
            d is None or r["started_at"] < d["created_at"]
        ):
            continue  # a removed pipeline, or one made again under its name: its old runs are not this one's
        pipelines[r["pipeline"]] = {
            "pipeline": r["pipeline"],
            "latest": r,
            "runs_30d": 0,
            "by_status_30d": {},
        }
    for r in tally:
        p = pipelines.get(r["pipeline"])
        if p:
            p["runs_30d"] += r["n"]
            p["by_status_30d"][r["status"]] = r["n"]
    quality = []
    for p in pipelines.values():
        last = p["latest"]
        checks = _checks(last["checks"])
        error = (
            last["checks"].get("error") if isinstance(last["checks"], dict) else None
        )
        quality.append(
            {
                "pipeline": p["pipeline"],
                "run_id": last["run_id"],
                "status": last["status"],
                "at": last["started_at"],
                "checks": checks,
                "error": error,
                "passed": sum(1 for x in checks if x["ok"]),
                "failed": sum(1 for x in checks if not x["ok"]),
            }
        )
    slim = lambda r: {k: v for k, v in r.items() if k != "checks"}  # noqa: E731 — checks are under quality
    names = _people({d["created_by"] for d in defs.values()})
    q_by = {q["pipeline"]: q for q in quality}
    now = datetime.now(timezone.utc)
    for name, p in pipelines.items():
        d = defs.get(name)
        p.update(health(name, p["latest"], q_by[name], d, now))
        p["owner"] = (
            names.get(d["created_by"], "a person") if d else "the platform (automatic)"
        )
    return {
        "organisation": t.display_name,
        "warehouse": t.catalog_database,
        "connections": connections,
        "documents": _documents(t),
        "pipelines": [
            {**p, "latest": slim(p["latest"])}
            for p in sorted(pipelines.values(), key=lambda p: p["pipeline"])
        ],
        "runs": runs,
        "quality": sorted(quality, key=lambda q: q["pipeline"]),
        # the pipelines built here (Admin → Data operations → New connection), and where Dagster runs them
        "built": [_built(p) for p in copy_pipeline.list_pipelines(t.tenant_id)],
        "dagster": {"url": dagster_client.PUBLIC_URL, "up": dagster_client.up()},
        "addable": addable(t),
    }


@router.get("/data-operations")
async def get_view(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's data operations as recorded — connections with what the catalog and the
    ontology hold of them, document repositories, pipelines and their runs, and each latest run's checks."""
    from auto_ontology.server.packs.admin import _admin  # noqa: PLC0415

    tenant, uid = await run_in_threadpool(_admin, request)
    out = await run_in_threadpool(view, tenant)
    return await run_in_threadpool(_strip, out, uid)


# ------------------------------------------------------------------------------------- the end-to-end flow (20 Nov)
# Owner, 20 Nov 2026: "a separate button on the main screen to make the connector; I want to go through it end to end".
# New connection → Connect → Discover → Pipeline → Mapping → Quality → Publish → Monitor, every step real: the
# connection is registered and catalogued, the pipeline is defined here and run by Dagster, its checks block a bad
# load, publishing asks the catalog and the semantic layer to read the new tables.


def _built(p: dict[str, Any]) -> dict[str, Any]:
    return {
        **p,
        "job": f"copy__{p['tenant_id']}__{p['pipeline_id']}",
        "pipeline": f"copy.{p['pipeline_id']}",
        "graph": dagster_client.group_url(f"{p['tenant_id']}__{p['pipeline_id']}"),
    }


def addable(t: tenancy.Tenant) -> list[str]:
    """The databases a platform administrator provisioned for this organisation on the shared server
    (``tenancy.offer_source_database``) that it does not read yet: what "Connect" can add without credentials. Never
    one another organisation reads, and never found by name."""
    from auto_ontology.data_ops.db import connect  # noqa: PLC0415

    offered = tenancy.offered_sources(t.tenant_id)
    if not offered:
        return []
    others = {
        d.casefold()
        for o in tenancy.all_tenants()
        if o.tenant_id != t.tenant_id
        for d in o.databases()
    }
    with connect("postgres", read_only=True) as c:
        exist = {
            r["datname"]
            for r in c.execute(
                "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname = ANY(%s)",
                (offered,),
            ).fetchall()
        }
    mine = {d.casefold() for d in t.databases()}
    return sorted(
        n for n in exist if n.casefold() not in mine and n.casefold() not in others
    )


def _blank(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _blank(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_blank(v) for v in x]
    if isinstance(x, str) and x.startswith(dagster_client.PUBLIC_URL):
        return ""
    return x


def _strip(out: dict[str, Any], uid: str) -> dict[str, Any]:
    """Dagster's own UI has no login of its own and shows every organisation's assets and runs: its links go to
    platform administrators only (``full_ui``); for everyone else every Dagster address in the answer is blanked."""
    full = tenancy.is_platform_admin(uid)
    out = out if full else _blank(out)
    out["full_ui"] = full
    if isinstance(out.get("dagster"), dict):
        out["dagster"]["full_ui"] = full
    return out


def _audited(
    t: tenancy.Tenant,
    uid: str,
    action: str,
    subject: str,
    text: str,
    reason: str | None = None,
) -> None:
    """One line in the organisation's admin audit trail (Admin → Audit trail): who did what in Data operations."""
    from auto_ontology.server.packs import admin  # noqa: PLC0415

    admin._ensure()  # noqa: SLF001
    with admin._conn() as c:  # noqa: SLF001
        admin._audit(
            c, t.tenant_id, uid, f"data_{action}", subject, {"text": text}, reason
        )  # noqa: SLF001


def jobs_of(t: tenancy.Tenant) -> set[str]:
    """The Dagster jobs that are this organisation's, by exact name (``orchestration/dagster/definitions.py``)."""
    return {f"reconcile__{t.tenant_id}"} | {
        f"copy__{t.tenant_id}__{p['pipeline_id']}"
        for p in copy_pipeline.list_pipelines(t.tenant_id)
    }


def _mine(t: tenancy.Tenant, db: str) -> str:
    if db.casefold() not in {d.casefold() for d in t.databases()}:
        raise HTTPException(
            404, "That database is not one of your organisation's sources."
        )
    return db


async def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    from auto_ontology.server.packs.admin import _admin  # noqa: PLC0415

    return await run_in_threadpool(_admin, request)


class ConnectBody(BaseModel):
    database: str = Field(min_length=2, max_length=63)


@router.post("/data-operations/connections", status_code=201)
async def connect_source(body: ConnectBody, request: Request) -> dict[str, Any]:
    """Administrators: add a database of the organisation's own server as a source — registered as a connection (the
    warehouse's server and login, no credentials in the browser), made one of the organisation's databases, and read by
    the catalog."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        from auto_ontology.server import scope  # noqa: PLC0415
        from auto_ontology.server.connections import service  # noqa: PLC0415

        if body.database not in addable(tenant):
            # a connection a platform administrator just registered with its own credentials (Sources → a catalogue
            # entry) joins this organisation, unless another organisation already reads it
            taken = any(
                body.database.casefold() in {d.casefold() for d in t.databases()}
                for t in tenancy.all_tenants()
            )
            if not (
                tenancy.is_platform_admin(uid)
                and service._stored_connection(body.database)
                and not taken
            ):  # noqa: SLF001
                raise HTTPException(
                    422,
                    f"{body.database} is not a database of your organisation's server that can be added.",
                )
        else:
            base = service._stored_connection(tenant.catalog_database)  # noqa: SLF001
            if base is None:
                raise HTTPException(
                    409,
                    "The warehouse is not a registered connection: add sources in Admin → Connections.",
                )
            if not service._database_already_connected(body.database):  # noqa: SLF001
                service.create_connection(
                    connection={**base, "database": body.database}
                )  # also starts the catalog read
        tenancy.add_source_database(tenant.tenant_id, body.database, uid)
        scope.invalidate()
        _audited(
            tenant,
            uid,
            "source_connected",
            body.database,
            f"connected {body.database} as a source",
        )
        return {"database": body.database, "connected": True}

    return await run_in_threadpool(do)


@router.get("/data-operations/connections/{database}/tables")
async def source_tables(database: str, request: Request) -> dict[str, Any]:
    """Administrators: what one of the organisation's sources holds — each table with its columns and row count — and
    whether the catalog has read it yet."""
    tenant, _ = await _who(request)

    def do() -> dict[str, Any]:

        db = _mine(tenant, database)
        try:
            tables = copy_pipeline.source_tables(db)
        except copy_pipeline.UnsupportedSource as exc:
            raise HTTPException(409, str(exc)) from exc
        rows = {}
        with copy_pipeline.source_connect(db) as c:
            for t in tables:
                schema, name = t.split(".")
                rows[t] = c.execute(
                    f"SELECT count(*) AS n FROM {copy_pipeline._q(schema)}.{copy_pipeline._q(name)}"  # noqa: SLF001
                ).fetchone()["n"]
        cat = _catalog([db]).get(db) or {}
        return {
            "database": db,
            "in_catalog": bool(cat),
            "catalog_tables": int(cat.get("tables") or 0),
            "pulled": cat.get("pulled"),
            "tables": [
                {"table": t, "rows": rows[t], "columns": cols}
                for t, cols in tables.items()
            ],
        }

    return await run_in_threadpool(do)


class PipelineBody(BaseModel):
    name: str = Field(min_length=3, max_length=60)
    source_db: str
    tables: list[str] = Field(min_length=1)
    target_schema: str = Field(min_length=2, max_length=63)
    schedule: str = "manual"
    # per table: {"mode": "full"} or {"mode": "incremental", "cursor": column, "lookback": days or units}
    modes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    schema_policy: str = "block"


@router.post("/data-operations/pipelines", status_code=201)
async def create_pipeline(body: PipelineBody, request: Request) -> dict[str, Any]:
    """Administrators: define a pipeline from one of the organisation's sources into a schema of its warehouse; Dagster
    loads it as assets and a job."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        _mine(tenant, body.source_db)
        try:
            p = copy_pipeline.create(
                tenant.tenant_id,
                body.name,
                body.source_db,
                body.tables,
                body.target_schema,
                uid,
                body.schedule,
                body.modes,
                body.schema_policy,
                tenant.catalog_database,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        _audited(
            tenant,
            uid,
            "pipeline_created",
            p["pipeline_id"],
            f"created pipeline {p['name']}: {len(p['tables'])} tables of {p['source_db']} into "
            f"{p['target_schema']} ({p['schedule']})",
        )
        try:
            dagster_client.reload()
            dagster = None
        except dagster_client.DagsterUnavailable as exc:
            dagster = str(exc)
        return {
            **_built(p),
            "mapping": copy_pipeline.mapping(p),
            "dagster_error": dagster,
        }

    out = await run_in_threadpool(do)
    return await run_in_threadpool(_strip, out, uid)


@router.get("/data-operations/pipelines/{pipeline_id}")
async def get_pipeline(pipeline_id: str, request: Request) -> dict[str, Any]:
    """Administrators: a pipeline with its mapping and its runs (newest first, with their checks)."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        from auto_ontology.data_ops.db import connect  # noqa: PLC0415

        try:
            p = copy_pipeline.get(tenant.tenant_id, pipeline_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        with connect("platform_store") as c:
            runs = c.execute(
                "SELECT run_id, batch_id, status, counts, checks, started_at, ended_at FROM data_pipeline_run "
                # only this definition's runs: a pipeline removed and made again under the same name starts afresh
                "WHERE tenant_id = %s AND pipeline = %s AND started_at >= %s ORDER BY started_at DESC LIMIT 20",
                (tenant.tenant_id, f"copy.{pipeline_id}", p["created_at"]),
            ).fetchall()
        out_runs = []
        for r in runs:
            checks = _checks(r["checks"])
            error = r["checks"].get("error") if isinstance(r["checks"], dict) else None
            out_runs.append(
                {
                    **{k: v for k, v in r.items() if k != "checks"},
                    "checks": checks,
                    "error": error,
                    # how each table loaded in this run (full / incremental since …, rows loaded)
                    "load": r["checks"].get("load")
                    if isinstance(r["checks"], dict)
                    else None,
                    "dagster_url": f"{dagster_client.PUBLIC_URL}/runs/{r['batch_id']}",
                }
            )
        cat = _catalog([tenant.catalog_database]).get(tenant.catalog_database) or {}
        return {
            **_built(p),
            "mapping": copy_pipeline.mapping(p),
            "runs": out_runs,
            "warehouse_terms": _schema_terms(
                tenant.catalog_database, p["target_schema"]
            ),
            "warehouse_pulled": cat.get("pulled"),
            "compile": _compile_status(),
            **_pipeline_state(tenant, p),
        }

    out = await run_in_threadpool(do)
    return await run_in_threadpool(_strip, out, uid)


def _pipeline_state(tenant: tenancy.Tenant, p: dict[str, Any]) -> dict[str, Any]:
    """How each table loads and where its cursor stands; the source's schema against the expected one (and whether that
    stops the next run); the people's actions on the pipeline."""
    try:
        have = copy_pipeline.source_tables(p["source_db"])
    except copy_pipeline.UnsupportedSource:
        have = {}
    diff = copy_pipeline.schema_diff(p, have)
    marks = copy_pipeline.watermarks(tenant.tenant_id, p["pipeline_id"])
    evs = copy_pipeline.events(tenant.tenant_id, p["pipeline_id"])
    names = _people({e["by_user"] for e in evs if e["by_user"]})
    return {
        "tables_state": [
            {
                "table": t,
                **((p.get("modes") or {}).get(t) or {"mode": "full"}),
                "watermark": (marks.get(t) or {}).get("watermark"),
                "loaded_at": (marks.get(t) or {}).get("loaded_at"),
                # cursor candidates for the table (shown when someone changes how it loads)
                "cursors": [c["name"] for c in have.get(t, []) if c["cursor"]],
                "has_key": any(c["pk"] for c in have.get(t, [])),
            }
            for t in p["tables"]
        ],
        "schema_diff": diff,
        "schema_blocks": copy_pipeline.breaking(
            diff, p.get("schema_policy") or "block"
        ),
        "schema_policy": p.get("schema_policy") or "block",
        "events": [
            {
                **e,
                "by": names.get(e["by_user"], "a person")
                if e["by_user"]
                else "the pipeline",
            }
            for e in evs
        ],
    }


def _compile_status() -> dict[str, Any]:
    """The semantic compilation's state (the ingestion service): it compiles every database in turn, so new tables get
    their Terms when it reaches the warehouse."""
    import os  # noqa: PLC0415

    url = os.environ.get(
        "INGESTION_SERVICE_URL", "http://ingestion-service:3002"
    ).rstrip("/")
    try:
        return httpx.get(f"{url}/semantic/status", timeout=3).json()
    except Exception:  # noqa: BLE001 — unknown, said as such
        return {"running": None}


def _schema_terms(database: str, schema: str) -> list[dict[str, Any]]:
    """The tables of one warehouse schema as the catalog holds them, each with its Term (if compiled yet)."""
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:  # noqa: SLF001
        return c.execute(
            """SELECT t.name AS table, te.name AS term, coalesce(te.name_certified, false) AS certified
                 FROM catalog_table t JOIN catalog_schema s ON s.id = t.schema_id
                 JOIN catalog_database d ON d.id = s.database_id LEFT JOIN table__term tt ON tt.table_id = t.id
                 LEFT JOIN term te ON te.id = tt.term_id
                WHERE d.name = %s AND s.name = %s ORDER BY t.name""",
            (database, schema),
        ).fetchall()


@router.post("/data-operations/pipelines/{pipeline_id}/run", status_code=202)
async def run_pipeline(pipeline_id: str, request: Request) -> dict[str, Any]:
    """Administrators: Dagster runs the pipeline's job now. Without Dagster nothing runs (503), never another way."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        try:
            p = copy_pipeline.get(tenant.tenant_id, pipeline_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        job = _built(p)["job"]
        try:
            try:
                rid = dagster_client.launch(job)
            except dagster_client.DagsterUnavailable:
                dagster_client.reload()  # a pipeline created while Dagster was away: load it, then try once more
                rid = dagster_client.launch(job)
        except dagster_client.DagsterUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        _audited(
            tenant,
            uid,
            "pipeline_run",
            pipeline_id,
            f"ran pipeline {p['name']} (Dagster run {rid})",
        )
        return _strip(
            {"dagster_run_id": rid, "url": f"{dagster_client.PUBLIC_URL}/runs/{rid}"},
            uid,
        )

    return await run_in_threadpool(do)


@router.get("/data-operations/dagster/runs/{run_id}")
async def dagster_run(run_id: str, request: Request) -> dict[str, Any]:
    """Administrators: the state of a Dagster run of one of the organisation's own jobs."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        r = dagster_client.run(run_id)
        if r.get("jobName") not in jobs_of(tenant):
            raise LookupError("No such run for your organisation.")
        return _strip(r, uid)

    try:
        return await run_in_threadpool(do)
    except dagster_client.DagsterUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/data-operations/pipelines/{pipeline_id}/publish", status_code=202)
async def publish_pipeline(pipeline_id: str, request: Request) -> dict[str, Any]:
    """Administrators: publish a pipeline whose latest run succeeded — the catalog reads the warehouse again and the
    semantic layer compiles it, so the new tables get their Terms (the Terms are names a person still certifies)."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        import os  # noqa: PLC0415

        from auto_ontology.data_ops.db import connect  # noqa: PLC0415

        try:
            p = copy_pipeline.get(tenant.tenant_id, pipeline_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        with connect("platform_store") as c:
            last = c.execute(
                "SELECT status FROM data_pipeline_run WHERE tenant_id = %s AND pipeline = %s AND started_at >= %s "
                "ORDER BY started_at DESC LIMIT 1",
                (tenant.tenant_id, f"copy.{pipeline_id}", p["created_at"]),
            ).fetchone()
        if not last or last["status"] != "SUCCEEDED":
            raise HTTPException(409, "Publish after a run whose checks all passed.")
        ingest = os.environ.get(
            "INGESTION_SERVICE_URL", "http://ingestion-service:3002"
        ).rstrip("/")
        try:
            r = httpx.post(
                f"{ingest}/ingest",
                json={"database": tenant.catalog_database},
                timeout=30,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                502, "The catalog could not be reached: try Publish again in a minute."
            ) from exc
        if r.status_code >= 400:
            raise HTTPException(
                502, f"The catalog did not take the request: {r.status_code}"
            )
        copy_pipeline.mark_published(tenant.tenant_id, pipeline_id)
        _audited(
            tenant,
            uid,
            "pipeline_published",
            pipeline_id,
            f"published pipeline {p['name']}",
        )
        # the catalog reads the warehouse and the semantic layer compiles it after this: the pipeline's page shows
        # how many tables have their term so far
        return {"published": True, "catalog": "requested"}

    return await run_in_threadpool(do)


# ------------------------------------------------------------------------------------- Dagster inside the app (20 Nov)
# Owner, 20 Nov 2026: "where can I see Dagster? I want it integrated in the UI". Admin → Data operations → Orchestration
# draws the organisation's assets, runs and schedules from Dagster's API, and embeds Dagster's own UI for the rest.


@router.get("/data-operations/dagster/access")
async def dagster_access(request: Request) -> dict[str, bool]:
    """Administrators: whether the caller may open Dagster's own UI (it shows every organisation): platform
    administrators only. The app asks before it relays /dagster to the Dagster web server."""
    _, uid = await _who(request)
    return {"full_ui": await run_in_threadpool(tenancy.is_platform_admin, uid)}


@router.get("/data-operations/dagster")
async def dagster_overview(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's assets in Dagster (dependencies, latest materialisation, its checks), its
    jobs' latest runs and its schedules."""
    tenant, uid = await _who(request)
    try:
        jobs = await run_in_threadpool(jobs_of, tenant)
        out = await run_in_threadpool(dagster_client.overview, tenant.tenant_id, jobs)
        return await run_in_threadpool(_strip, out, uid)
    except dagster_client.DagsterUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


class ScheduleBody(BaseModel):
    on: bool


@router.post("/data-operations/dagster/schedules/{name}")
async def dagster_schedule(
    name: str, body: ScheduleBody, request: Request
) -> dict[str, Any]:
    """Administrators: start or stop one of the organisation's schedules in Dagster."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        sched = next(
            (
                s
                for s in dagster_client.overview(tenant.tenant_id, jobs_of(tenant))[
                    "schedules"
                ]
                if s["name"] == name
            ),
            None,
        )
        if sched is None:
            raise HTTPException(404, "No such schedule for your organisation.")
        dagster_client.set_schedule(name, body.on, sched["state_id"])
        _audited(
            tenant,
            uid,
            "schedule",
            name,
            f"{'started' if body.on else 'stopped'} the schedule {name}",
        )
        return {"name": name, "on": body.on}

    try:
        return await run_in_threadpool(do)
    except dagster_client.DagsterUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/data-operations/dagster/jobs/{job}/run", status_code=202)
async def dagster_job_run(job: str, request: Request) -> dict[str, Any]:
    """Administrators: Dagster runs one of the organisation's jobs now."""
    tenant, uid = await _who(request)
    if job not in await run_in_threadpool(jobs_of, tenant):
        raise HTTPException(404, "No such job for your organisation.")
    try:
        rid = await run_in_threadpool(dagster_client.launch, job)
    except dagster_client.DagsterUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    await run_in_threadpool(
        _audited, tenant, uid, "job_run", job, f"ran Dagster job {job} (run {rid})"
    )
    return await run_in_threadpool(
        _strip,
        {"dagster_run_id": rid, "url": f"{dagster_client.PUBLIC_URL}/runs/{rid}"},
        uid,
    )


# ------------------------------------------------------------------------------- period-close readiness (20 Nov 2026)


def _month(period: str | None) -> date:
    """The month asked for (YYYY-MM or YYYY-MM-DD), else the month before this one: the month being closed."""
    if period:
        try:
            y, m = (int(x) for x in period.split("-")[:2])
            return date(y, m, 1)
        except ValueError as exc:
            raise HTTPException(422, "The period is a month: YYYY-MM.") from exc
    today = date.today()
    return date(
        today.year - (today.month == 1), 12 if today.month == 1 else today.month - 1, 1
    )


def _close_view(tenant: tenancy.Tenant, period: date) -> dict[str, Any]:
    from auto_ontology.data_ops import close  # noqa: PLC0415

    r = close.readiness(tenant.tenant_id, tenant.catalog_database, period)
    ids = {x["by_user"] for e in r["entities"] for x in e["history"]}
    names = _people(ids)
    for e in r["entities"]:
        for x in e["history"]:
            x["by"] = names.get(x["by_user"], "a person")
        if e["certification"]:
            e["certification"]["by"] = names.get(
                e["certification"]["by_user"], "a person"
            )
    # the month after (the one being loaded) and the six before, newest first
    n = period.year * 12 + period.month - 1
    r["periods"] = [
        date((n - k) // 12, (n - k) % 12 + 1, 1).isoformat() for k in range(-1, 6)
    ]
    return r


@router.get("/data-operations/close")
async def close_readiness(
    request: Request, period: str | None = None
) -> dict[str, Any]:
    """Administrators: period-close readiness for a month (default: the month being closed) — per legal entity and close
    feed, whether its rows are loaded and reconciled with the source system, and whether a person certified it."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(_close_view, tenant, _month(period))


class CloseBody(BaseModel):
    reason: str = Field(min_length=8, max_length=500)


@router.post("/data-operations/close/{entity_id}/{period}/{action}")
async def close_certify(
    entity_id: str, period: str, action: str, body: CloseBody, request: Request
) -> dict[str, Any]:
    """Administrators: certify an entity's month (only when every feed is loaded and reconciled) or revoke the
    certification, with a reason; both are appended to the record, never changed."""
    from auto_ontology.data_ops import close  # noqa: PLC0415

    tenant, uid = await _who(request)
    if action not in ("certify", "revoke"):
        raise HTTPException(404, "Certify or revoke.")
    month = _month(period)

    def do() -> dict[str, Any]:
        try:
            close.record(
                tenant.tenant_id,
                tenant.catalog_database,
                entity_id,
                month,
                action,
                body.reason,
                uid,
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        _audited(
            tenant,
            uid,
            f"close_{action}",
            f"{entity_id}:{month}",
            f"{'certified' if action == 'certify' else 'revoked the certification of'} {entity_id}, {month:%B %Y}",
            body.reason,
        )
        return _close_view(tenant, month)

    return await run_in_threadpool(do)


# ------------------------------------------------------------------------------------------- incidents (20 Nov 2026)


def _streak_start(tenant_id: str, pipeline: str) -> str:
    """The first run of the pipeline's current failure streak: the first not-succeeded run after its last success."""
    from auto_ontology.data_ops.db import connect  # noqa: PLC0415

    with connect("platform_store") as c:
        r = c.execute(
            """SELECT run_id FROM data_pipeline_run WHERE tenant_id = %s AND pipeline = %s AND status <> 'SUCCEEDED'
                 AND started_at > coalesce((SELECT max(started_at) FROM data_pipeline_run WHERE tenant_id = %s
                                              AND pipeline = %s AND status = 'SUCCEEDED'), '-infinity')
               ORDER BY started_at LIMIT 1""",
            (tenant_id, pipeline, tenant_id, pipeline),
        ).fetchone()
    return str(r["run_id"]) if r else "unknown"


def _pipeline_signals(t: tenancy.Tenant) -> list[dict[str, Any]]:
    v = view(t)
    builders = {
        f"copy.{d['pipeline_id']}": d["created_by"]
        for d in copy_pipeline.list_pipelines(t.tenant_id)
    }
    out = []
    for p in v["pipelines"]:
        name, last = p["pipeline"], p["latest"]
        if last["status"] in ("FAILED", "BLOCKED"):
            q = next((x for x in v["quality"] if x["pipeline"] == name), {})
            failed = q.get("failed") or 0
            out.append(
                {
                    "kind": "pipeline failed",
                    "subject": name,
                    "severity": "High",
                    "owner": builders.get(name),
                    # one incident for a run of failures: it stays open, and does not "clear", while the pipeline
                    # keeps failing; it clears at the first run that succeeds
                    "signal_key": f"failing:{name}:{_streak_start(t.tenant_id, name)}",
                    "title": f"{name}: run {last['status'].lower()}",
                    "detail": (
                        q.get("error")
                        or f"{failed} checks failed; the load was rolled back"
                    )[:500],
                }
            )
        elif p.get("freshness") == "late":
            out.append(
                {
                    "kind": "pipeline late",
                    "subject": name,
                    "severity": "Medium",
                    "owner": builders.get(name),
                    "signal_key": f"late:{name}:{p['due_by']}",
                    "title": f"{name}: later than expected",
                    "detail": f"expected every {p['expected_every_hours']} hours; the last run started "
                    f"{p['age_hours']} hours ago (due by {p['due_by']})",
                }
            )
    return out


def _close_signals(t: tenancy.Tenant) -> list[dict[str, Any]]:
    from auto_ontology.data_ops import close  # noqa: PLC0415

    month = _month(None)
    # the month being closed for failed checks; every certified month of the last year for figures that moved
    year_ago = date(month.year - 1, month.month, 1)
    months = sorted({month, *close.certified_months(t.tenant_id, year_ago)})
    out = []
    for m in months:
        r = close.readiness(t.tenant_id, t.catalog_database, m)
        for e in r["entities"]:
            failed = [c for c in e["checks"] if c["status"] == "failed"]
            if failed and m == month:
                out.append(
                    {
                        "kind": "finance check failed",
                        "subject": f"{e['entity_name']} · {m:%B %Y}",
                        "severity": "High",
                        "owner": None,
                        # the same checks failing stay one incident, however the figures move meanwhile
                        "signal_key": f"check:{e['entity_id']}:{m}:{','.join(sorted(c['id'] for c in failed))}",
                        "title": f"{e['entity_name']}, {m:%B %Y}: {', '.join(c['label'] for c in failed)} failed",
                        "detail": "; ".join(
                            f"{c['label']}: {c['exception_count']} exceptions"
                            for c in failed
                        ),
                    }
                )
            if e["state"] == "changed since certified":
                cert = e["certification"]
                out.append(
                    {
                        "kind": "changed after certification",
                        "subject": f"{e['entity_name']} · {m:%B %Y}",
                        "severity": "High",
                        "owner": cert["by_user"],
                        "signal_key": f"changed:{e['entity_id']}:{m}:{cert['fingerprint']}",
                        "title": f"{e['entity_name']}, {m:%B %Y}: figures changed after certification",
                        "detail": f"certified with figures {cert['fingerprint']}; now {e['fingerprint']}",
                    }
                )
    return out


# each family of signals and the incident kinds it speaks for: one family that cannot be read does not stop the others,
# and its open incidents are not taken for cleared
SIGNALS = (
    (_pipeline_signals, ("pipeline failed", "pipeline late")),
    (_close_signals, ("finance check failed", "changed after certification")),
)


def sweep_incidents(t: tenancy.Tenant) -> dict[str, Any]:
    from auto_ontology.data_ops import incidents  # noqa: PLC0415

    signals: list[dict[str, Any]] = []
    checked: list[str] = []
    errors: list[str] = []
    for family, kinds in SIGNALS:
        try:
            signals += family(t)
            checked += kinds
        except Exception as exc:  # noqa: BLE001 — reported with the sweep, the rest still runs
            log.warning(
                "incident sweep %s/%s failed: %s", t.tenant_id, family.__name__, exc
            )
            errors.append(
                f"{' and '.join(kinds)} could not be checked: {str(exc).splitlines()[0][:200]}"
            )
    return {**incidents.sync(t.tenant_id, signals, checked), "errors": errors}


def _incidents_view(t: tenancy.Tenant) -> dict[str, Any]:
    from auto_ontology.data_ops import incidents  # noqa: PLC0415

    rows = incidents.listing(t.tenant_id)
    people = sorted(tenancy.people_of(t.tenant_id))
    names = _people(
        set(people)
        | {r["owner"] for r in rows if r["owner"]}
        | {e["by_user"] for r in rows for e in r["events"] if e["by_user"]}
    )
    for r in rows:
        r["owner_name"] = names.get(r["owner"]) if r["owner"] else None
        for e in r["events"]:
            e["by"] = (
                names.get(e["by_user"], "a person") if e["by_user"] else "the sweep"
            )
    return {
        "incidents": rows,
        "people": [{"id": p, "name": names.get(p, p)} for p in people],
        # closed (resolved or expected) in the last 30 days
        "closed_30d": sum(
            1
            for r in rows
            if r["closed_at"]
            and r["closed_at"] >= datetime.now(timezone.utc) - timedelta(days=30)
        ),
        "rule": incidents.__doc__.split("\n\n")[1].replace("\n", " ")
        if incidents.__doc__
        else "",
    }


@router.get("/data-operations/incidents")
async def list_incidents(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's data incidents, open first, each with its events."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(_incidents_view, tenant)


@router.post("/data-operations/incidents/sweep")
async def run_sweep(request: Request) -> dict[str, Any]:
    """Administrators: look for new signals now (the worker also does it every hour)."""
    tenant, _ = await _who(request)

    def do() -> dict[str, Any]:
        return {**sweep_incidents(tenant), **_incidents_view(tenant)}

    return await run_in_threadpool(do)


class IncidentBody(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    owner: str | None = None


@router.post("/data-operations/incidents/{incident_id}/{action}")
async def incident_action(
    incident_id: int, action: str, body: IncidentBody, request: Request
) -> dict[str, Any]:
    """Administrators: assign an owner (a person of the organisation), acknowledge, resolve (what was done) or close as
    expected (why); every action is an event."""
    from auto_ontology.data_ops import incidents  # noqa: PLC0415

    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        if action == "assign" and body.owner not in tenancy.people_of(tenant.tenant_id):
            raise HTTPException(422, "The owner must be a person of your organisation.")
        try:
            incidents.act(
                tenant.tenant_id, incident_id, action, uid, body.note, body.owner
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return _incidents_view(tenant)

    return await run_in_threadpool(do)


class ReasonBody(BaseModel):
    reason: str = Field(min_length=8, max_length=500)


@router.post("/data-operations/pipelines/{pipeline_id}/tables/{table}/resync")
async def resync_table(
    pipeline_id: str, table: str, body: ReasonBody, request: Request
) -> dict[str, Any]:
    """Administrators: load one table in full on the pipeline's next run (its cursor is forgotten), with a reason."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        try:
            copy_pipeline.get(tenant.tenant_id, pipeline_id)
            copy_pipeline.resync(tenant.tenant_id, pipeline_id, table, uid, body.reason)
            _audited(
                tenant,
                uid,
                "table_resync",
                pipeline_id,
                f"asked a full reload of {table}",
                body.reason,
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"pipeline_id": pipeline_id, "table": table, "resync": True}

    return await run_in_threadpool(do)


@router.post("/data-operations/pipelines/{pipeline_id}/schema/approve")
async def approve_schema(
    pipeline_id: str, body: ReasonBody, request: Request
) -> dict[str, Any]:
    """Administrators: accept the source's current schema as the expected one, with a reason; the tables that changed
    load in full on the next run."""
    tenant, uid = await _who(request)

    def do() -> dict[str, Any]:
        try:
            diff = copy_pipeline.approve_schema(
                tenant.tenant_id, pipeline_id, uid, body.reason
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        _audited(
            tenant,
            uid,
            "schema_approved",
            pipeline_id,
            f"approved the source schema of {', '.join(diff) or 'no table'}",
            body.reason,
        )
        return {"pipeline_id": pipeline_id, "approved": list(diff)}

    return await run_in_threadpool(do)
