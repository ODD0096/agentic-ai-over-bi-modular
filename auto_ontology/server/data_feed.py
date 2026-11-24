"""Admin → Daily data feed: every organisation's source systems receive a new business day, every day.

The worker checks every hour; an organisation whose source systems do not have today yet gets a feed run
(``auto_ontology.data_ops.daily_feed.pipeline``): market prices, source rows, the load into the warehouse's
``daily_feed`` schema, the checks and one run record per source system. A source database the run created is
registered as one of the organisation's connections, so the catalog ingests it and it shows on the Data page.

The admin page shows, for the administrator's own organisation: its source systems and their tables, the market
prices the feed is linked to (with where each came from), the runs, and the headline series read back from the
warehouse. "Run now" starts a run.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from auto_ontology.data_ops.daily_feed import market, pipeline
from auto_ontology.data_ops.daily_feed.profiles import profile_for
from auto_ontology.data_ops.db import connect
from auto_ontology.server import tenancy

logger = logging.getLogger(__name__)
router = APIRouter()

TICK = 3600.0
LOCK_KEY = 74_210_513  # one replica runs the hourly pass
_stop = threading.Event()
_thread: threading.Thread | None = None


def _profile(t: tenancy.Tenant):
    return profile_for(t.tenant_id, (t.profile or {}).get("sector", ""))


def register(t: tenancy.Tenant) -> list[str]:
    """Register each feed database as a connection of the organisation, copying the warehouse's connection (same
    server and login, another database). Returns the databases registered now."""
    from auto_ontology.server.connections import service  # noqa: PLC0415

    p = _profile(t)
    if p is None:
        return []
    base = service._stored_connection(t.catalog_database)
    if base is None:
        logger.info("[%s] the warehouse is not a UI connection; feed databases not registered", t.tenant_id)
        return []
    done = []
    for s in p.systems:
        if service._database_already_connected(s.database):
            continue
        try:
            service.create_connection(connection={**base, "database": s.database})
            done.append(s.database)
        except Exception:  # noqa: BLE001 — the data is in the warehouse either way; the next pass retries
            logger.exception("[%s] could not register %s as a connection", t.tenant_id, s.database)
    return done


def run_for(t: tenancy.Tenant, trigger: str) -> dict[str, Any]:
    out = pipeline.run(t, trigger)
    if out.get("status") in ("done", "failed"):
        out["registered"] = register(t)
    return out


def tick() -> int:
    started = 0
    with connect("platform_store") as c:
        c.autocommit = True
        if not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,)).fetchone()["ok"]:
            return 0
        try:
            for t in tenancy.all_tenants():
                if _stop.is_set():
                    break
                p = _profile(t)
                if p is None:
                    continue
                try:
                    if pipeline.due(t.tenant_id, p):
                        run_for(t, "daily schedule")
                        started += 1
                    else:
                        register(t)  # a source database made by an earlier run that is not a connection yet
                except Exception:  # noqa: BLE001
                    logger.exception("[%s] daily feed pass failed", t.tenant_id)
            # every hour, after the feeds: each organisation's data incidents (Admin → Data operations → Incidents)
            from auto_ontology.server.data_operations import sweep_incidents  # noqa: PLC0415

            for t in tenancy.all_tenants():
                if _stop.is_set():
                    break
                try:
                    sweep_incidents(t)
                except Exception:  # noqa: BLE001 — one organisation's sweep never stops another's
                    logger.exception("[%s] incident sweep failed", t.tenant_id)
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return started


def _loop() -> None:
    if _stop.wait(45):  # let the app and the ingestion service finish starting
        return
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop outlives a bad pass
            logger.exception("daily feed pass failed")
        _stop.wait(TICK)


def start() -> None:
    """Start the worker (from the app's lifespan only); DAILY_FEED=0 turns it off."""
    global _thread
    if _thread is not None or os.environ.get("DAILY_FEED", "1") == "0":
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="daily-feed", daemon=True)
    _thread.start()


def stop(timeout: float = 2.0) -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None


# ----------------------------------------------------------------------------------------------- admin


def _tables(database: str, schema: str, names: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    try:
        with connect(database, read_only=True) as c:
            for n in names:
                r = c.execute(f'SELECT count(*) AS rows, min(business_date) AS first, max(business_date) AS last '
                              f'FROM {schema}."{n}"').fetchone()
                out[n] = {"rows": r["rows"], "first": r["first"] and r["first"].isoformat(),
                          "last": r["last"] and r["last"].isoformat()}
    except Exception:  # noqa: BLE001 — not created yet
        pass
    return out


def view(t: tenancy.Tenant) -> dict[str, Any]:
    p = _profile(t)
    now = datetime.now(timezone.utc)
    base: dict[str, Any] = {"organisation": t.display_name, "now": now.isoformat(), "every_seconds": TICK,
                            "warehouse": t.catalog_database, "schema": pipeline.SCHEMA, "currency": t.reporting_currency}
    if p is None:
        return {**base, "kind": None, "systems": [], "market": [], "runs": [], "headline": None, "state": None}
    from auto_ontology.server.connections import service  # noqa: PLC0415

    systems = []
    for s in p.systems:
        names = [x.name for x in s.tables]
        src, wh = _tables(s.database, "src", names), _tables(t.catalog_database, pipeline.SCHEMA, names)
        systems.append({
            "database": s.database, "label": s.label, "connected": service._database_already_connected(s.database),
            "tables": [{"name": n, "source": src.get(n), "warehouse": wh.get(n),
                        "columns": pipeline._cols(x)} for n, x in zip(names, s.tables, strict=True)],
        })
    with connect("platform_store") as c:
        c.execute(pipeline.STATE_DDL)
        state = c.execute("SELECT checked_at, last_run_at, running, last_error FROM feed_state WHERE tenant_id=%s",
                          (t.tenant_id,)).fetchone()
        runs = c.execute(
            "SELECT run_id, pipeline, batch_id, status, watermark_from, watermark_to, counts, checks, started_at, "
            "ended_at FROM data_pipeline_run WHERE tenant_id=%s AND pipeline LIKE 'feed.%%' "
            "ORDER BY started_at DESC LIMIT 30", (t.tenant_id,)).fetchall()
        prices = market.Prices.load(c)
        urls = {r["series"]: r["source_url"] for r in c.execute(
            "SELECT DISTINCT ON (series) series, source_url FROM feed_market_observation "
            "ORDER BY series, fetched_at DESC").fetchall()}
    used = {"oil and gas": ("brent", "henry_hub"), "distribution and logistics": ("diesel", "eurusd"),
            "banking": ("sofr",)}[p.kind]
    mkt = [{**m, "source_url": urls.get(m["series"])} for m in prices.latest() if m["series"] in used]

    db, table, measure = p.headline
    headline = None
    try:
        with connect(t.catalog_database, read_only=True) as c:
            pts = c.execute(
                f'SELECT business_date, sum({measure}) AS v FROM {pipeline.SCHEMA}."{table}" '
                "WHERE business_date > %s GROUP BY 1 ORDER BY 1", (date.today() - timedelta(days=60),)).fetchall()
            latest = c.execute(f'SELECT * FROM {pipeline.SCHEMA}."{table}" WHERE business_date = '
                               f'(SELECT max(business_date) FROM {pipeline.SCHEMA}."{table}") LIMIT 12').fetchall()
        headline = {
            "table": f"{pipeline.SCHEMA}.{table}", "measure": measure, "source_database": db,
            "points": [{"date": r["business_date"].isoformat(), "value": float(r["v"])} for r in pts],
            "latest_rows": [{k: (v.isoformat() if hasattr(v, "isoformat") else float(v) if hasattr(v, "as_integer_ratio")
                                 and not isinstance(v, (int, bool)) else v) for k, v in r.items()} for r in latest],
        }
    except Exception:  # noqa: BLE001 — nothing loaded yet
        pass
    if state:
        state = {**state, "running": state["running"] or pipeline.is_running(t.tenant_id)}
    return {**base, "kind": p.kind, "systems": systems, "market": mkt, "runs": runs, "headline": headline,
            "state": state}


@router.get("/packs/admin/data-feed")
async def get_view(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's daily data feed — source systems, market prices, runs, loaded data."""
    from auto_ontology.server.packs.admin import _admin  # noqa: PLC0415

    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(view, tenant)


@router.post("/packs/admin/data-feed", status_code=202)
async def run_now(request: Request) -> dict[str, Any]:
    """Administrators: run the organisation's feed now (in the background)."""
    from auto_ontology.server.packs.admin import _admin  # noqa: PLC0415

    tenant, uid = await run_in_threadpool(_admin, request)
    if pipeline.is_running(tenant.tenant_id):
        return {"status": "already running"}
    threading.Thread(target=run_for, args=(tenant, f"by an administrator ({uid})"), daemon=True,
                     name=f"daily-feed-{tenant.tenant_id}").start()
    return {"status": "started"}
