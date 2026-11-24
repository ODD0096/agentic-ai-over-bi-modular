"""One organisation's daily feed: market prices → source systems → warehouse, recorded as pipeline runs.

A run, for one organisation:

1. **market** — the day's public prices are fetched (``market.fetch``), at most once an hour;
2. **source** — each source-system database of the organisation's profile (``profiles``) gets every business day it
   does not have yet, up to today: 90 days back on its first run, one day on an ordinary day. Rows are deterministic
   per (organisation, date), keyed on (business_date, key) and inserted once, so a rerun adds nothing;
3. **load** — per source system, the days after the warehouse's watermark (its latest ``business_date``) are copied
   into the warehouse's ``daily_feed`` schema with the batch, the source database and the load time;
4. **checks** — per table, source ↔ warehouse row count and the sum of every measure, and no negative measure. A
   failed check rolls the load back (status ``BLOCKED``); nothing half-loaded stays;
5. **run record** — one ``platform_store.data_pipeline_run`` row (append-only) per source system and run.

The source databases are registered as the organisation's connections (``register``), so the catalog, the semantic
layer, chat and the Data page see them next to the warehouse.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from auto_ontology.data_ops.db import connect
from auto_ontology.data_ops.etl import RUN_DDL

from . import market
from .profiles import Ctx, FeedSystem, FeedTable, Profile, profile_for

logger = logging.getLogger(__name__)

STORE_DB = "platform_store"
SCHEMA = "daily_feed"
BACKFILL_DAYS = 90
VERSION = "1"
PROVENANCE = "SYNTHETIC_MARKET_LINKED"

STATE_DDL = """
CREATE TABLE IF NOT EXISTS feed_state (
    tenant_id text PRIMARY KEY, checked_at timestamptz, last_run_at timestamptz, running boolean NOT NULL DEFAULT false,
    last_error text, market jsonb);
"""


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _today() -> date:
    return datetime.now(timezone.utc).date()


# ------------------------------------------------------------------------------------------------- source


def ensure_database(name: str) -> bool:
    """Create the database when it does not exist. Returns True when it was created."""
    with connect("postgres") as c:
        c.autocommit = True
        if c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
            return False
        c.execute(f"CREATE DATABASE {_q(name)}")
        return True


def _table_ddl(schema: str, t: FeedTable, extra: str = "") -> str:
    key = ", ".join(("business_date", *t.key))
    return (f"CREATE TABLE IF NOT EXISTS {schema}.{_q(t.name)} (business_date date NOT NULL, {t.columns}{extra}, "
            f"PRIMARY KEY ({key}))")


def ensure_source(system: FeedSystem) -> None:
    ensure_database(system.database)
    with connect(system.database) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS src")
        for t in system.tables:
            c.execute(_table_ddl("src", t, ", generated_at timestamptz NOT NULL DEFAULT now()"))
        note = f"{system.label}: simulated source system of the daily data feed (synthetic, market-linked)"
        c.execute(f"COMMENT ON DATABASE {_q(system.database)} IS '{note.replace(chr(39), chr(39) * 2)}'")


def _cols(t: FeedTable) -> list[str]:
    return ["business_date", *[c.strip().split()[0] for c in t.columns.split(",")]]


def generate(system: FeedSystem, ctx: Ctx, until: date) -> dict[str, int]:
    """Write every missing business day up to *until* into the system's source tables. Returns rows per table."""
    written: dict[str, int] = {}
    with connect(system.database) as c:
        for t in system.tables:
            last = c.execute(f"SELECT max(business_date) AS d FROM src.{_q(t.name)}").fetchone()["d"]
            day = (last + timedelta(days=1)) if last else until - timedelta(days=BACKFILL_DAYS - 1)
            cols = _cols(t)
            n = 0
            while day <= until:
                rows = [{"business_date": day, **r} for r in t.rows(day, ctx)]
                with c.cursor() as cur:
                    cur.executemany(
                        f"INSERT INTO src.{_q(t.name)} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                        "ON CONFLICT DO NOTHING",
                        [tuple(r.get(k) for k in cols) for r in rows],
                    )
                    n += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                day += timedelta(days=1)
            written[t.name] = n
    return written


# --------------------------------------------------------------------------------------------------- load


def _ensure_warehouse(warehouse: str, system: FeedSystem) -> None:
    with connect(warehouse) as c:
        c.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        for t in system.tables:
            c.execute(_table_ddl(SCHEMA, t, ", source_database text NOT NULL, batch_id text NOT NULL, "
                                            "loaded_at timestamptz NOT NULL DEFAULT now()"))
        # the warehouse's read-only login (when provisioned) reads the feed like the rest of the warehouse
        ro = f"ro_{warehouse}"
        if c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (ro,)).fetchone():
            c.execute(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {_q(ro)}")
            c.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {SCHEMA} TO {_q(ro)}")


def _sums(c: Any, relation: str, t: FeedTable, after: date | None, until: date | None = None) -> dict[str, Any]:
    where, args = ["TRUE"], []
    if after:
        where.append("business_date > %s")
        args.append(after)
    if until:
        where.append("business_date <= %s")
        args.append(until)
    agg = ", ".join(f"coalesce(sum({m}), 0) AS {m}, count(*) FILTER (WHERE {m} < 0) AS {m}__neg" for m in t.measures)
    return c.execute(f"SELECT count(*) AS rows, {agg} FROM {relation} WHERE {' AND '.join(where)}", args).fetchone()


def _num(v: Any) -> str:
    return str(Decimal(str(v)).normalize()) if v is not None else "0"


def load(system: FeedSystem, warehouse: str, batch_id: str) -> tuple[str, dict[str, Any], dict[str, Any], Any, Any]:
    """Copy the new days of every table into the warehouse; returns (status, counts, checks, from, to)."""
    _ensure_warehouse(warehouse, system)
    counts: dict[str, Any] = {}
    checks: dict[str, Any] = {}
    wm_from = wm_to = None
    ok = True
    with connect(system.database, read_only=True) as src, connect(warehouse) as wh:
        for t in system.tables:
            cols = _cols(t)
            wm = wh.execute(f"SELECT max(business_date) AS d FROM {SCHEMA}.{_q(t.name)}").fetchone()["d"]
            rows = src.execute(
                f"SELECT {', '.join(cols)} FROM src.{_q(t.name)} WHERE %s::date IS NULL OR business_date > %s "
                "ORDER BY business_date", (wm, wm)).fetchall()
            if not rows:
                counts[t.name] = 0
                continue
            upto = rows[-1]["business_date"]
            wm_from = min(wm_from, wm) if wm_from and wm else (wm_from or wm)
            wm_to = max(wm_to, upto) if wm_to else upto
            with wh.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO {SCHEMA}.{_q(t.name)} ({', '.join(cols)}, source_database, batch_id) "
                    f"VALUES ({', '.join(['%s'] * (len(cols) + 2))})",
                    [(*(r[k] for k in cols), system.database, batch_id) for r in rows],
                )
            s = _sums(src, f"src.{_q(t.name)}", t, wm, upto)
            w = _sums(wh, f"{SCHEMA}.{_q(t.name)}", t, wm, upto)
            table_checks = {
                "source_to_warehouse_count": {"ok": s["rows"] == w["rows"], "source": s["rows"], "warehouse": w["rows"]},
                **{f"sum_{m}": {"ok": _num(s[m]) == _num(w[m]), "source": _num(s[m]), "warehouse": _num(w[m])}
                   for m in t.measures},
                "no_negative_measures": {"ok": all(not w[f"{m}__neg"] for m in t.measures)},
            }
            checks[t.name] = table_checks
            counts[t.name] = len(rows)
            ok = ok and all(v["ok"] for v in table_checks.values())
        if not ok:
            wh.rollback()
            return "BLOCKED", counts, checks, wm_from, wm_to
        wh.commit()
    if not any(counts.values()):
        return "NO_CHANGE", counts, {"note": "no source day after the warehouse watermark"}, wm_from, wm_to
    return "SUCCEEDED", counts, checks, wm_from, wm_to


def _record(tenant_id: str, system: FeedSystem, batch_id: str, status: str, counts: dict[str, Any],
            checks: dict[str, Any], wm_from: Any, wm_to: Any, started: datetime, checksum: str | None) -> str:
    run_id = "run-" + uuid.uuid4().hex[:12]
    with connect(STORE_DB) as c:
        c.execute(RUN_DDL)
        c.execute(
            "INSERT INTO data_pipeline_run (tenant_id, run_id, pipeline, pipeline_version, batch_id, status, "
            "watermark_from, watermark_to, source_checksum, counts, checks, candidate_hash, warehouse_hash, "
            "provenance_tier, started_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,NULL,%s,%s)",
            (tenant_id, run_id, f"feed.{system.database}", VERSION, batch_id if status != "NO_CHANGE" else None,
             status, wm_from, wm_to, checksum, json.dumps(counts), json.dumps(checks, default=str), PROVENANCE,
             started),
        )
    return run_id


def _checksum(system: FeedSystem, batch_id: str, counts: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(json.dumps([system.database, batch_id, counts], sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------------------------------------------- run

_running: set[str] = set()
_lock = threading.Lock()
_market_fetched: dict[str, datetime] = {}


def _state(tenant_id: str, **values: Any) -> None:
    with connect(STORE_DB) as c:
        c.execute(STATE_DDL)
        cols = ", ".join(values)
        c.execute(
            f"INSERT INTO feed_state (tenant_id, {cols}) VALUES (%s, {', '.join(['%s'] * len(values))}) "
            f"ON CONFLICT (tenant_id) DO UPDATE SET {', '.join(f'{k}=EXCLUDED.{k}' for k in values)}",
            (tenant_id, *[json.dumps(v) if isinstance(v, dict) else v for v in values.values()]),
        )


def _prices(start: date) -> tuple[market.Prices, dict[str, str] | None]:
    """The stored prices, fetched from the internet first when the last fetch is over an hour old."""
    status = None
    with connect(STORE_DB) as c:
        last = _market_fetched.get("all")
        if last is None or datetime.now(timezone.utc) - last > timedelta(hours=1):
            status = market.fetch(c, start)
            _market_fetched["all"] = datetime.now(timezone.utc)
        c.commit()
        return market.Prices.load(c), status


def due(tenant_id: str, profile: Profile, today: date | None = None) -> bool:
    """True when a source system of the organisation has no rows for today yet."""
    today = today or _today()
    for s in profile.systems:
        try:
            with connect(s.database, read_only=True) as c:
                for t in s.tables:
                    if (c.execute(f"SELECT max(business_date) AS d FROM src.{_q(t.name)}").fetchone()["d"] or
                            date.min) < today:
                        return True
        except Exception:  # noqa: BLE001 — not created yet
            return True
    return False


def run(tenant: Any, trigger: str, until: date | None = None) -> dict[str, Any]:
    """One feed run for a tenant (``tenancy.Tenant``). Returns per source system the status and rows."""
    profile = profile_for(tenant.tenant_id, (tenant.profile or {}).get("sector", ""))
    if profile is None:
        return {"status": "no feed for this kind of organisation"}
    with _lock:
        if tenant.tenant_id in _running:
            return {"status": "already running"}
        _running.add(tenant.tenant_id)
    until = until or _today()
    started = datetime.now(timezone.utc)
    out: dict[str, Any] = {"trigger": trigger, "until": until.isoformat(), "systems": {}}
    try:
        _state(tenant.tenant_id, running=True, checked_at=started)
        prices, fetched = _prices(until - timedelta(days=BACKFILL_DAYS))
        ctx = Ctx(tenant.tenant_id, tenant.reporting_currency, prices, profile.weekend)
        batch_id = "batch-" + uuid.uuid4().hex[:12]
        for system in profile.systems:
            t0 = datetime.now(timezone.utc)
            try:
                ensure_source(system)
                generated = generate(system, ctx, until)
                status, counts, checks, wm_from, wm_to = load(system, tenant.catalog_database, batch_id)
                if fetched:
                    checks = {**checks, "market_prices": fetched} if isinstance(checks, dict) else checks
            except Exception as exc:  # noqa: BLE001 — a failed system is a failed run, never a success
                logger.exception("[%s] daily feed failed for %s", tenant.tenant_id, system.database)
                status, counts, checks, wm_from, wm_to, generated = "FAILED", {}, {"error": str(exc)[:500]}, None, \
                    None, {}
            _record(tenant.tenant_id, system, batch_id, status, counts, checks, wm_from, wm_to, t0,
                    _checksum(system, batch_id, counts) if status == "SUCCEEDED" else None)
            out["systems"][system.database] = {"status": status, "generated": generated, "loaded": counts}
        failed = [d for d, s in out["systems"].items() if s["status"] in ("FAILED", "BLOCKED")]
        _state(tenant.tenant_id, running=False, last_run_at=datetime.now(timezone.utc),
               last_error=(f"{', '.join(failed)}: see the runs" if failed else None), market=fetched or {})
        out["status"] = "failed" if failed else "done"
        return out
    except Exception as exc:
        _state(tenant.tenant_id, running=False, last_error=str(exc)[:300])
        raise
    finally:
        with _lock:
            _running.discard(tenant.tenant_id)


def is_running(tenant_id: str) -> bool:
    return tenant_id in _running
