"""AI refresh: every minute, for every organisation, check whether its data changed; when it did, regenerate the AI
content people open, so it is ready before they open it (Admin → AI refresh).

The data stamp of an organisation is its as-of date, its catalog version, the rows of every dashboard's headline tile
at the default view, and the versions of its own prompts and AI skills (Admin → Prompts, Skills, Tools) — a changed
prompt is a reason to write again too. On a change the worker:

1. forgets the cached dashboard results, so nothing is analysed on stale rows;
2. writes the analysis of every tile of every dashboard at the default view (✦ Analyse opens at once; a tile whose
   rows did not change keeps its analysis);
3. drops the home's proactive cards, so they are recomputed from the new rows;
4. writes the chat's starter questions for the new data;
5. refreshes the dashboard suggestions of everyone who has them.

One check pass runs at a time (a Postgres advisory lock); every check and run is recorded (`ai_refresh_state`,
`ai_refresh_run`) and shown to the organisation's administrators. Same for every organisation.

Several replicas, restarts at any time: a run holds a lease on its organisation's state row (`lease_owner`,
`lease_until`, renewed while it runs) instead of a flag. A run is claimed with one conditional UPDATE, so two replicas
or an administrator's "run now" cannot regenerate the same organisation twice; a lease whose holder stopped expires
and is free again, and at boot a process frees the leases its own predecessor on the same host left behind and closes
their runs as interrupted. A part of the stamp that cannot be read keeps the value it had at the last check, so a
passing error never looks like a change of data.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row

from auto_ontology.server import advisory_locks, tenancy

from . import dashboards as D
from . import tenantdb

logger = logging.getLogger(__name__)
router = APIRouter()

TICK = float(os.environ.get("AI_REFRESH_SECONDS", "60"))
WORKERS = int(os.environ.get("AI_REFRESH_WORKERS", "3"))
LOCK_KEY = advisory_locks.AI_REFRESH
# A run's lease on its organisation: renewed every LEASE_RENEW seconds while the run lives, free once it lapses.
LEASE_SECONDS = int(os.environ.get("AI_REFRESH_LEASE_SECONDS", "300"))
LEASE_RENEW = max(1.0, LEASE_SECONDS / 5)
# Who holds a lease: this host and this process's boot (a restarted container has the same host name, a new boot).
HOST = socket.gethostname()
OWNER = f"{HOST}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

DDL = """
CREATE TABLE IF NOT EXISTS ai_refresh_state (
    tenant_id text PRIMARY KEY, data_stamp text, asof text, checked_at timestamptz, changed_at timestamptz,
    running boolean NOT NULL DEFAULT false, last_error text);
CREATE TABLE IF NOT EXISTS ai_refresh_run (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, trigger text NOT NULL, data_stamp text, asof text,
    started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz, status text NOT NULL DEFAULT 'running',
    items jsonb NOT NULL DEFAULT '{}', errors jsonb NOT NULL DEFAULT '[]', requested_by text);
CREATE INDEX IF NOT EXISTS ai_refresh_run_tenant ON ai_refresh_run (tenant_id, started_at DESC);
-- the lease that replaces the running flag (running stays, for the Admin view, and follows the lease)
ALTER TABLE ai_refresh_state ADD COLUMN IF NOT EXISTS lease_owner text;
ALTER TABLE ai_refresh_state ADD COLUMN IF NOT EXISTS lease_until timestamptz;
ALTER TABLE ai_refresh_state ADD COLUMN IF NOT EXISTS running_since timestamptz;
-- the parts of the last stamp, so a part that cannot be read keeps its last value
ALTER TABLE ai_refresh_state ADD COLUMN IF NOT EXISTS stamp_parts jsonb;
ALTER TABLE ai_refresh_run ADD COLUMN IF NOT EXISTS lease_owner text;
"""
_ready = False
_started = False
_stop = threading.Event()
_thread: threading.Thread | None = None
_lock = threading.Lock()


def _conn() -> psycopg.Connection:
    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    global _ready
    if not _ready:
        tenancy.ensure()
        with _conn() as c:
            c.execute(DDL)
        _ready = True


# ----------------------------------------------------------------------------------------------- the stamp


def _previous_parts(tenant_id: str) -> dict[str, Any]:
    with _conn() as c:
        r = c.execute("SELECT stamp_parts FROM ai_refresh_state WHERE tenant_id=%s", (tenant_id,)).fetchone()
    return dict((r or {}).get("stamp_parts") or {})


def stamp_parts(tenant: tenancy.Tenant, previous: dict[str, Any] | None = None) -> tuple[str, str, dict[str, Any], list[str]]:
    """(data stamp, as-of date, the parts by name, the parts that could not be read now).

    A part that cannot be read keeps its value of the last check (`previous`), so a passing error does not change the
    stamp; a part never read before is written as its error, as before. The hash is over the parts in their order,
    unchanged from earlier versions, so an upgrade does not look like new data."""
    from . import library  # noqa: PLC0415

    previous = previous or {}
    pack = D.pack_for(tenant)
    period = D.default_period(pack)
    values = D.tile_values(tenant, pack, period, {})
    named: list[tuple[str, Any]] = [("asof", str(values.get("asof"))),
                                    ("catalog", tenantdb.catalog_version(tenant.catalog_database))]
    failed: list[str] = []

    def keep(key: str, read: Any, fallback: Any = None, drop: bool = False) -> None:
        try:
            named.append((key, read()))
        except Exception as exc:  # noqa: BLE001 — a part that cannot be read now keeps its last value
            failed.append(key)
            if key in previous:
                named.append((key, previous[key]))
            elif not drop:
                named.append((key, fallback if fallback is not None else f"error:{type(exc).__name__}"))

    for d in pack.get("dashboards", []):
        for t in d.get("tiles", []):
            if t.get("type") == "kpis" and t.get("sql"):
                keep(f"tile:{d.get('id')}/{t.get('id')}",
                     lambda t=t: tenantdb.query(tenant.catalog_database, D.render(t["sql"], values)))
    keep("skills:tile_analysis", lambda: library.stamp(tenant.tenant_id, "tile_analysis"))
    keep("skills:dashboard_suggestions", lambda: library.stamp(tenant.tenant_id, "dashboard_suggestions"))

    def prompts() -> str:
        with library._conn() as c:  # noqa: SLF001
            library._ensure()  # noqa: SLF001
            return c.execute("SELECT coalesce(string_agg(key || ':' || version, ',' ORDER BY key), '') AS v "
                             "FROM org_prompt_override WHERE tenant_id=%s", (tenant.tenant_id,)).fetchone()["v"]

    keep("prompts", prompts, drop=True)  # left out when unreadable and never read, as before
    parts = json.loads(json.dumps([v for _, v in named], default=str))
    by_name = {k: v for (k, _), v in zip(named, parts, strict=True)}
    h = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:20]
    return h, str(values.get("asof")), by_name, failed


def stamp(tenant: tenancy.Tenant) -> tuple[str, str]:
    """(data stamp, as-of date) of an organisation; the stamp changes when its data or its own prompts change."""
    try:
        previous = _previous_parts(tenant.tenant_id)
    except Exception:  # noqa: BLE001
        previous = {}
    h, asof, _, _ = stamp_parts(tenant, previous)
    return h, asof


def current_stamp(tenant_id: str) -> str | None:
    """The last data stamp the worker saw (other modules key stored AI content on it)."""
    _ensure()
    with _conn() as c:
        r = c.execute("SELECT data_stamp FROM ai_refresh_state WHERE tenant_id=%s", (tenant_id,)).fetchone()
    return r["data_stamp"] if r else None


# ----------------------------------------------------------------------------------------------- regeneration


def _tiles(tenant: tenancy.Tenant) -> list[tuple[str, str, str]]:
    """(person, dashboard, tile) for every tile of the organisation's dashboards; person "" = the shared analysis."""
    pack = D.pack_for(tenant)
    return [("", d["id"], t["id"]) for d in pack.get("dashboards", []) for t in d.get("tiles", [])
            if t.get("type") not in ("forecast",) and not t.get("detail") and (t.get("sql") or d.get("provider"))]


def _custom_tiles(tenant: tenancy.Tenant, dash_id: int | None = None) -> list[tuple[str, str, str]]:
    """(owner, "mine:<id>", tile key) for the tiles of people's own dashboards that have rows to analyse, at the
    default view the dashboard opens with. The owner's id is used so the analysis matches the one they open."""
    from . import custom  # noqa: PLC0415

    sql = "SELECT id, owner_id FROM user_dashboard WHERE tenant_id=%s"
    args: tuple[Any, ...] = (tenant.tenant_id,)
    if dash_id is not None:
        sql += " AND id=%s"
        args += (dash_id,)
    with custom._conn(dict_row) as c:  # noqa: SLF001
        rows = c.execute(sql, args).fetchall()
    out: list[tuple[str, str, str]] = []
    for r in rows:
        try:
            dash = custom.render_dashboard(tenant, r["owner_id"], r["id"], None, {})
        except Exception as exc:  # noqa: BLE001 — a dashboard that cannot render is skipped, not fatal
            logger.info("custom dashboard %s not warmed: %s", r["id"], str(exc).splitlines()[0][:160])
            continue
        out += [(r["owner_id"], f"mine:{r['id']}", t["key"]) for t in dash.get("tiles", [])
                if t.get("key") and t.get("rows") and t.get("type") != "forecast"]
    return out


def _analyse(tenant: tenancy.Tenant, item: tuple[str, str, str]) -> str:
    """Write (or confirm) one tile's analysis at the default view: written, unchanged, skip or error:<why>."""
    from . import insights  # noqa: PLC0415

    uid, dash, tile = item
    try:
        from auto_ontology.server import ai_budget  # noqa: PLC0415

        with ai_budget.for_tenant(tenant.tenant_id, "refresh"):
            r = insights.get(tenant, uid, dash, tile, None, {}, True, "en")
        return "unchanged" if r.get("stored") and r.get("refresh_result") != "regenerated" else "written"
    except HTTPException as exc:
        return "skip" if exc.status_code in (404, 422) else f"error:{dash}/{tile}: {exc.detail}"
    except Exception as exc:  # noqa: BLE001
        return f"error:{dash}/{tile}: {str(exc).splitlines()[0][:160]}"


def _try_warm_lock(tenant_id: str, dash_id: int) -> psycopg.Connection | None:
    """The cross-replica lock of one dashboard's warm-up: a session advisory lock held on its own connection (Postgres
    frees it when the holder dies). None when another process or thread is warming it already."""
    c = _conn()
    try:
        ok = c.execute("SELECT pg_try_advisory_lock(%s::int, hashtext(%s)) AS ok",
                       (advisory_locks.AI_REFRESH_WARM, f"{tenant_id}:{int(dash_id)}")).fetchone()["ok"]
    except Exception:
        c.close()
        raise
    if not ok:
        c.close()
        return None
    return c


def warm_custom(tenant: tenancy.Tenant, dash_id: int) -> None:
    """Prepare the analyses of one person's dashboard in the background, right after it was made or a tile was
    added, so ✦ Analyse opens ready instead of writing on the first click. One run per dashboard at a time, across
    every replica (a per-dashboard advisory lock)."""
    from . import library  # noqa: PLC0415

    def run() -> None:
        try:
            lock = _try_warm_lock(tenant.tenant_id, dash_id)
        except Exception:  # noqa: BLE001
            logger.exception("warming dashboard mine:%s: no lock", dash_id)
            return
        if lock is None:
            return
        try:
            time.sleep(2)  # let a compose that adds several tiles finish first
            if not library.tool_setting(tenant.tenant_id, "tile_analysis")["enabled"]:
                return
            items = _custom_tiles(tenant, int(dash_id))
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                results = list(pool.map(lambda it: _analyse(tenant, it), items))
            logger.info("warmed dashboard mine:%s for %s: %s", dash_id, tenant.tenant_id,
                        {r: results.count(r) for r in set(results)})
        except Exception:  # noqa: BLE001
            logger.exception("warming dashboard mine:%s failed", dash_id)
        finally:
            lock.close()  # closing the session frees its advisory lock

    threading.Thread(target=run, name=f"warm-mine-{dash_id}", daemon=True).start()


# ----------------------------------------------------------------------------------------------- the lease


def claim(tenant_id: str, owner: str | None = None) -> str | None:
    """Take the organisation's refresh lease (one conditional UPDATE); the lease token, or None when a live run holds
    it. A lease that lapsed (its holder stopped) is free; so is a row from before leases (running, no lease)."""
    _ensure()
    token = owner or f"{OWNER}:{uuid.uuid4().hex[:8]}"
    with _conn() as c:
        r = c.execute(f"""INSERT INTO ai_refresh_state (tenant_id, running, running_since, lease_owner, lease_until)
                          VALUES (%s, true, now(), %s, now() + interval '{LEASE_SECONDS} seconds')
                          ON CONFLICT (tenant_id) DO UPDATE SET running=true, running_since=now(),
                              lease_owner=EXCLUDED.lease_owner, lease_until=EXCLUDED.lease_until
                          WHERE ai_refresh_state.lease_until IS NULL OR ai_refresh_state.lease_until < now()
                          RETURNING tenant_id""", (tenant_id, token)).fetchone()
    return token if r else None


def _renew(tenant_id: str, token: str) -> bool:
    with _conn() as c:
        r = c.execute(f"UPDATE ai_refresh_state SET lease_until=now() + interval '{LEASE_SECONDS} seconds' "
                      "WHERE tenant_id=%s AND lease_owner=%s RETURNING tenant_id", (tenant_id, token)).fetchone()
    return bool(r)


def _heartbeat(tenant_id: str, token: str, done: threading.Event) -> None:
    while not done.wait(LEASE_RENEW):
        try:
            if not _renew(tenant_id, token):
                logger.warning("AI refresh of %s lost its lease", tenant_id)
                return
        except Exception:  # noqa: BLE001 — try again at the next beat; the lease outlives a few misses
            logger.warning("AI refresh lease of %s not renewed", tenant_id, exc_info=True)


def reclaim(at_boot: bool = False) -> int:
    """Free what a stopped process left: any lapsed lease, a running flag from before leases, and at boot the leases
    of this host's earlier boots at once (a restarted container keeps its host name; one API process per host); then
    close every run still 'running' whose lease is gone, as interrupted. Returns the runs closed."""
    _ensure()
    with _conn() as c:
        c.execute("""UPDATE ai_refresh_state SET running=false, lease_owner=NULL, lease_until=NULL
                     WHERE lease_until < now() OR (running AND lease_until IS NULL)
                        OR (%s AND lease_owner LIKE %s AND lease_owner NOT LIKE %s)""", (at_boot, f"{HOST}:%", f"{OWNER}%"))
        rows = c.execute("""UPDATE ai_refresh_run r SET status='interrupted', finished_at=now(),
                                errors = r.errors || '["Interrupted: the service stopped while it ran; it runs again."]'::jsonb
                            WHERE r.status='running' AND NOT EXISTS (
                                SELECT 1 FROM ai_refresh_state s WHERE s.tenant_id=r.tenant_id AND s.lease_until >= now()
                                   AND (r.lease_owner IS NULL OR s.lease_owner = r.lease_owner))
                            RETURNING id""").fetchall()
    return len(rows)


def regenerate(tenant: tenancy.Tenant, trigger: str, requested_by: str | None = None,
               token: str | None = None) -> dict[str, Any]:
    """Write every piece of AI content again for this organisation (see the module doc). Takes the organisation's
    lease first unless the caller holds it (`token`); always gives it back, whatever fails."""
    from . import home, library, suggest  # noqa: PLC0415

    token = token or claim(tenant.tenant_id)
    if token is None:
        return {"status": "already running"}
    beat = threading.Event()
    run_id: int | None = None
    items: dict[str, int] = {"analyses_written": 0, "analyses_unchanged": 0, "starter_questions": 0, "dashboard_suggestions": 0,
                             "home_cards": 0}
    errors: list[str] = []
    status = "failed"
    data_stamp: str | None = None
    asof: str | None = None
    parts: dict[str, Any] | None = None
    try:
        threading.Thread(target=_heartbeat, args=(tenant.tenant_id, token, beat), name=f"ai-refresh-lease-{tenant.tenant_id}",
                         daemon=True).start()
        try:
            data_stamp, asof, parts, failed = stamp_parts(tenant, _previous_parts(tenant.tenant_id))
            if failed:
                errors.append(f"not read now, last value kept: {', '.join(failed)[:200]}")
        except Exception as exc:  # noqa: BLE001 — the content is still written; the stamp stays as it was
            errors.append(f"data stamp: {str(exc).splitlines()[0][:160]}")
        with _conn() as c:
            run_id = c.execute("INSERT INTO ai_refresh_run (tenant_id, trigger, data_stamp, asof, requested_by, lease_owner) "
                               "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                               (tenant.tenant_id, trigger, data_stamp, asof, requested_by, token)).fetchone()["id"]
        # 1. nothing is analysed on stale rows
        D._results.clear()  # noqa: SLF001
        # 2. every tile at the default view — the organisation's dashboards and people's own — a few at a time
        if library.tool_setting(tenant.tenant_id, "tile_analysis")["enabled"]:
            try:
                work = _tiles(tenant) + _custom_tiles(tenant)
            except Exception as exc:  # noqa: BLE001 — own dashboards failing must not stop the organisation's
                errors.append(f"own dashboards: {str(exc).splitlines()[0][:160]}")
                work = _tiles(tenant)
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                for res in pool.map(lambda it: _analyse(tenant, it), work):
                    if res == "written":
                        items["analyses_written"] += 1
                    elif res == "unchanged":
                        items["analyses_unchanged"] += 1
                    elif res.startswith("error:"):
                        errors.append(res[6:])
        # 3. the home's cards come from the new rows
        home._cards.clear()  # noqa: SLF001
        try:
            items["home_cards"] = len(home.cards(tenant))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"home cards: {exc}")
        # 4. the chat's starter questions for this data (keyed on the stamp, see home.suggest)
        try:
            from auto_ontology.server import ai_budget  # noqa: PLC0415

            with ai_budget.for_tenant(tenant.tenant_id, "refresh"):
                items["starter_questions"] = len(home.suggest(tenant, [], 4).get("questions", []))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"starter questions: {str(exc).splitlines()[0][:160]}")
        # 5. everyone's dashboard suggestions, in the background
        if library.tool_setting(tenant.tenant_id, "dashboard_suggestions")["enabled"]:
            for uid in suggest.people_with_suggestions(tenant.tenant_id):
                suggest.start(tenant, uid)
                items["dashboard_suggestions"] += 1
        status = "done" if not errors else "done with errors"
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc).splitlines()[0][:300])
        status = "failed"
    finally:
        beat.set()
        try:
            with _conn() as c:
                if run_id is not None:
                    c.execute("UPDATE ai_refresh_run SET finished_at=now(), status=%s, items=%s, errors=%s WHERE id=%s",
                              (status, json.dumps(items), json.dumps(errors[:50]), run_id))
                # the stamp moves when it was read (as before, also after a failed run: no retry every minute); a
                # process that died mid-run never gets here, so its organisation is refreshed again
                ok = data_stamp is not None
                c.execute("""UPDATE ai_refresh_state SET running=false, lease_owner=NULL, lease_until=NULL,
                                 data_stamp=CASE WHEN %(ok)s THEN %(stamp)s ELSE data_stamp END,
                                 stamp_parts=CASE WHEN %(ok)s THEN %(parts)s::jsonb ELSE stamp_parts END,
                                 asof=coalesce(%(asof)s, asof), changed_at=now(), last_error=%(err)s
                             WHERE tenant_id=%(t)s AND lease_owner=%(tok)s""",
                          {"ok": ok, "stamp": data_stamp, "parts": json.dumps(parts) if parts is not None else None,
                           "asof": asof, "err": errors[0] if errors else None, "t": tenant.tenant_id, "tok": token})
        except Exception:  # noqa: BLE001 — the lease lapses by itself; reclaim() closes the run
            logger.exception("AI refresh of %s could not be recorded", tenant.tenant_id)
    return {"status": status, "items": items, "errors": errors}


# ----------------------------------------------------------------------------------------------- the check


def check(tenant: tenancy.Tenant) -> bool:
    """Record a check; start a run when the stamp differs from the last one and nobody holds the organisation's
    lease. True when a run was started."""
    _ensure()
    prev = None
    with _conn() as c:
        prev = c.execute("SELECT data_stamp, stamp_parts FROM ai_refresh_state WHERE tenant_id=%s", (tenant.tenant_id,)).fetchone()
    data_stamp, asof, parts, failed = stamp_parts(tenant, dict((prev or {}).get("stamp_parts") or {}))
    with _conn() as c:
        c.execute("""INSERT INTO ai_refresh_state (tenant_id, checked_at, asof, last_error) VALUES (%s, now(), %s, %s)
                     ON CONFLICT (tenant_id) DO UPDATE SET checked_at=now(),
                         last_error=coalesce(EXCLUDED.last_error, ai_refresh_state.last_error)""",
                  (tenant.tenant_id, asof, f"not read now, last value kept: {', '.join(failed)[:200]}" if failed else None))
        if prev and prev["data_stamp"] == data_stamp and prev["stamp_parts"] is None:
            # a stamp written before the parts were kept: keep them now, so a later failed read has a value to keep
            c.execute("UPDATE ai_refresh_state SET stamp_parts=%s WHERE tenant_id=%s AND stamp_parts IS NULL",
                      (json.dumps(parts), tenant.tenant_id))
    if prev and prev["data_stamp"] == data_stamp:
        return False
    token = claim(tenant.tenant_id)
    if token is None:
        return False  # a live run holds the lease; the next check sees whether it caught up
    trigger = "data changed" if prev and prev["data_stamp"] else "first check"
    try:
        threading.Thread(target=regenerate, args=(tenant, trigger, None, token), name=f"ai-refresh-{tenant.tenant_id}",
                         daemon=True).start()
    except Exception:
        _release(tenant.tenant_id, token)
        raise
    return True


def _release(tenant_id: str, token: str) -> None:
    with _conn() as c:
        c.execute("UPDATE ai_refresh_state SET running=false, lease_owner=NULL, lease_until=NULL WHERE tenant_id=%s AND lease_owner=%s",
                  (tenant_id, token))


def _only_stateful(t: tenancy.Tenant) -> bool:
    """An organisation whose modules all render their own screens (``screens: stateful``) and serve no dashboards
    through the dashboard engine (no ``provider:``) has no pack to refresh."""
    from .admin import _stateful  # noqa: PLC0415

    return bool(t.modules) and all(_stateful(m) and not _provides(m) for m in t.modules)


def _provides(module_id: str) -> bool:
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.modules().get(module_id)
        return bool(m and m.manifest.get("provider"))
    except Exception:  # noqa: BLE001
        return False


def _morning_briefs(tenant_id: str) -> None:
    """Queue each active person's Morning brief once a morning (work/morning_brief.py; the Work worker writes it)."""
    try:
        from auto_ontology.server.work import morning_brief  # noqa: PLC0415

        morning_brief.queue_mornings(tenant_id)
    except Exception as exc:  # noqa: BLE001 — the refresh pass never fails because of the brief
        logger.info("Morning briefs not queued for %s: %s", tenant_id, exc)


def tick() -> int:
    """One pass over every organisation with dashboards (one replica at a time: a session advisory lock)."""
    _ensure()
    started = 0
    with _conn() as c:
        if not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,)).fetchone()["ok"]:
            return 0
        try:
            try:
                reclaim()
            except Exception:  # noqa: BLE001
                logger.exception("AI refresh: reclaiming stopped runs failed")
            for t in tenancy.all_tenants():
                if _stop.is_set():
                    break
                _morning_briefs(t.tenant_id)
                if t.dashboard_kind != "pack" or _only_stateful(t):
                    continue
                try:
                    started += int(check(t))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("AI refresh check failed for %s: %s", t.tenant_id, exc)
                    with _conn() as c2:
                        c2.execute("""INSERT INTO ai_refresh_state (tenant_id, checked_at, last_error) VALUES (%s, now(), %s)
                                      ON CONFLICT (tenant_id) DO UPDATE SET checked_at=now(), last_error=EXCLUDED.last_error""",
                                   (t.tenant_id, str(exc)[:300]))
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return started


def _loop() -> None:
    try:
        reclaim(at_boot=True)  # what this host's previous process left running is freed at once
    except Exception:  # noqa: BLE001
        logger.exception("AI refresh: reclaim at boot failed")
    if _stop.wait(20):  # let the app finish starting
        return
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop outlives a bad pass
            logger.exception("AI refresh pass failed")
        _stop.wait(TICK)


def start() -> None:
    """Start the worker (from the app's lifespan only)."""
    global _started, _thread
    if _started or os.environ.get("AI_REFRESH", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="ai-refresh", daemon=True)
    _thread.start()


def stop(timeout: float = 2.0) -> None:
    """Stop the worker at shutdown; a run in flight keeps its lease until it lapses or the next boot frees it."""
    global _started, _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False


# ----------------------------------------------------------------------------------------------- admin


def view(tenant: tenancy.Tenant) -> dict[str, Any]:
    _ensure()
    with _conn() as c:
        st = c.execute("SELECT * FROM ai_refresh_state WHERE tenant_id=%s", (tenant.tenant_id,)).fetchone()
        runs = c.execute("SELECT id, trigger, asof, started_at, finished_at, status, items, errors, requested_by "
                         "FROM ai_refresh_run WHERE tenant_id=%s ORDER BY started_at DESC LIMIT 15", (tenant.tenant_id,)).fetchall()
    return {"organisation": tenant.display_name, "every_seconds": TICK, "state": st, "runs": runs,
            "tiles": len(_tiles(tenant)), "now": datetime.now(timezone.utc).isoformat()}


@router.get("/packs/admin/ai-refresh")
async def get_view(request: Request) -> dict[str, Any]:
    """Administrators: when the data was last checked, what changed and what the AI wrote again."""
    from .admin import _admin  # noqa: PLC0415

    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(view, tenant)


@router.post("/packs/admin/ai-refresh", status_code=202)
async def run_now(request: Request) -> dict[str, Any]:
    """Administrators: write every piece of AI content again now (in the background)."""
    from .admin import _admin  # noqa: PLC0415

    tenant, uid = await run_in_threadpool(_admin, request)
    token = await run_in_threadpool(claim, tenant.tenant_id)
    if token is None:
        return {"status": "already running"}
    threading.Thread(target=regenerate, args=(tenant, "by an administrator", uid, token), name=f"ai-refresh-{tenant.tenant_id}",
                     daemon=True).start()
    return {"status": "started"}
