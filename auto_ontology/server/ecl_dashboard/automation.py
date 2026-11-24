"""Automation Center: schedules, triggers, approvals, delivery and an audit log, for every organisation on its own data.

AUT-01  Schedules prepare a PowerPoint report of the organisation's dashboards on a recurrence (daily, weekly on
        chosen days, monthly on a day) at a time in an IANA time zone. The next run is computed with zoneinfo.
AUT-02  Triggers watch one headline figure of one of the organisation's dashboards (a row of its KPI tile) for a
        period and filters: above or below a threshold, or rising, falling or moving more than a percentage against
        the previous period. A trigger fires once per crossing and re-arms when the condition no longer holds.
AUT-03  A prepared report waits for an approver: Approve, Reject (reason) or Request changes (comment; the next run
        is written with the comment as an instruction for the titles and takeaways, which stay grounded in the rows).
AUT-04  Every run is a task: queued -> running -> awaiting_approval -> delivered, or rejected, changes_requested or
        failed (with the error). Upcoming runs come from the schedules.
AUT-05  The audit log is append-only (a database trigger refuses UPDATE and DELETE): who, when, which task and
        report version, what, and the detail.

Every row carries the organisation (tenant_id) and every read and write is scoped to the caller's organisation:
another organisation's schedule, trigger, task or version answers 404. Reports are made by the one deck engine
(packs/reports.build_deck) from the organisation's own dashboards, period and filters; the figures of an alert are
rows of the dashboard's own KPI query. The deck is stored with its version, so an approved version always downloads
as it was approved. Delivery is in-app: recipients see the version under "Delivered to you". Email is not available:
the mail plugins are connected read-only.

A scheduler thread wakes every 30 s; a Postgres advisory lock lets one process run the jobs. The thread is started
by the app's lifespan (start() / stop()), never at import. A due schedule queues its report and moves to its next run in
one transaction (a stop in between neither skips nor doubles a run); report versions are numbered per schedule (or
trigger) under a unique index. Only the process holding the lock runs tasks, so a task it finds 'running' was cut off
by a stopped process: it is queued again at once (up to MAX_TASK_ATTEMPTS runs), else failed.
Set ECL_AUTOMATION_SCHEDULER=0 to keep it from starting (tests).
"""

from __future__ import annotations

import calendar
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, field_validator

from auto_ontology.server import advisory_locks, tenancy, workspace
from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import deck as DK

from . import store

logger = logging.getLogger(__name__)
router = APIRouter()

USER_HEADER = "x-auto-ontology-user-id"
ADMIN_HEADER = "x-ecl-admin"
LOCK_KEY = advisory_locks.AUTOMATION_SCHEDULER  # pg_advisory_lock key for the scheduler
LOCK_KEYS = (LOCK_KEY, advisory_locks.LEGACY[LOCK_KEY])  # the old key too: a replica on the old code is kept out
TICK_SECONDS = 30
MAX_TASK_ATTEMPTS = 3
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

_lock = threading.Lock()
_ready = False
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None
_started = False

TABLES = ("automation_schedule", "automation_trigger", "automation_task", "automation_report_version",
          "automation_delivery", "automation_audit")


# ---------------------------------------------------------------- storage


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        store._ensure()
        store._q("""
            CREATE TABLE IF NOT EXISTS automation_schedule (
                id bigserial PRIMARY KEY,
                name text NOT NULL,
                owner_id text NOT NULL,
                region text NOT NULL DEFAULT 'all',
                product text NOT NULL DEFAULT 'all',
                period text NOT NULL DEFAULT 'qtd',
                lang text NOT NULL DEFAULT 'en',
                recurrence text NOT NULL DEFAULT 'weekly',
                days int[] NOT NULL DEFAULT '{0}',
                month_day int NOT NULL DEFAULT 1,
                at_time text NOT NULL DEFAULT '08:00',
                tz text NOT NULL DEFAULT 'UTC',
                recipients text[] NOT NULL DEFAULT '{}',
                approvers text[] NOT NULL DEFAULT '{}',
                requires_approval boolean NOT NULL DEFAULT true,
                enabled boolean NOT NULL DEFAULT true,
                pending_instruction text NOT NULL DEFAULT '',
                next_run_at timestamptz,
                last_run_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS automation_trigger (
                id bigserial PRIMARY KEY,
                name text NOT NULL,
                owner_id text NOT NULL,
                region text NOT NULL DEFAULT 'all',
                product text NOT NULL DEFAULT 'all',
                metric text NOT NULL DEFAULT 'kpi',
                period text NOT NULL DEFAULT 'mom',
                threshold numeric NOT NULL,
                frequency text NOT NULL DEFAULT 'daily',
                action text NOT NULL DEFAULT 'alert',
                lang text NOT NULL DEFAULT 'en',
                recipients text[] NOT NULL DEFAULT '{}',
                approvers text[] NOT NULL DEFAULT '{}',
                requires_approval boolean NOT NULL DEFAULT true,
                enabled boolean NOT NULL DEFAULT true,
                armed boolean NOT NULL DEFAULT true,
                pending_instruction text NOT NULL DEFAULT '',
                last_checked_at timestamptz,
                last_value numeric,
                last_asof date,
                next_check_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS automation_task (
                id bigserial PRIMARY KEY,
                kind text NOT NULL,
                schedule_id bigint,
                trigger_id bigint,
                owner_id text NOT NULL,
                title text NOT NULL,
                status text NOT NULL DEFAULT 'queued',
                scope jsonb NOT NULL DEFAULT '{}',
                instruction text NOT NULL DEFAULT '',
                version_id bigint,
                alert jsonb,
                error text,
                recipients text[] NOT NULL DEFAULT '{}',
                approvers text[] NOT NULL DEFAULT '{}',
                requires_approval boolean NOT NULL DEFAULT true,
                due_at timestamptz,
                started_at timestamptz,
                finished_at timestamptz,
                decided_by text,
                decided_at timestamptz,
                decision_note text,
                created_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS automation_task_status ON automation_task (status, created_at DESC);
            CREATE TABLE IF NOT EXISTS automation_report_version (
                id bigserial PRIMARY KEY,
                task_id bigint NOT NULL,
                schedule_id bigint,
                trigger_id bigint,
                version_no int NOT NULL,
                scope jsonb NOT NULL,
                lang text NOT NULL,
                as_of date,
                data_version text,
                instruction text NOT NULL DEFAULT '',
                content jsonb NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS automation_delivery (
                task_id bigint NOT NULL,
                user_id text NOT NULL,
                version_id bigint,
                delivered_at timestamptz NOT NULL DEFAULT now(),
                read_at timestamptz,
                PRIMARY KEY (task_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS automation_audit (
                id bigserial PRIMARY KEY,
                at timestamptz NOT NULL DEFAULT now(),
                user_id text NOT NULL,
                action text NOT NULL,
                task_id bigint,
                version_id bigint,
                schedule_id bigint,
                trigger_id bigint,
                detail text NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS automation_audit_at ON automation_audit (at DESC);
            CREATE OR REPLACE FUNCTION automation_audit_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'automation_audit is append-only';
            END $$ LANGUAGE plpgsql;
            DROP TRIGGER IF EXISTS automation_audit_no_change ON automation_audit;
            CREATE TRIGGER automation_audit_no_change BEFORE UPDATE OR DELETE ON automation_audit
                FOR EACH ROW EXECUTE FUNCTION automation_audit_append_only();
            -- every organisation: the dashboards, period and any filter of its own pack
            ALTER TABLE automation_schedule ADD COLUMN IF NOT EXISTS dashboards jsonb NOT NULL DEFAULT '[]';
            ALTER TABLE automation_schedule ADD COLUMN IF NOT EXISTS filters jsonb NOT NULL DEFAULT '{}';
            ALTER TABLE automation_schedule ADD COLUMN IF NOT EXISTS style text;
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS dashboard_id text;
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS kpi text;
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS condition text NOT NULL DEFAULT 'above';
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS filters jsonb NOT NULL DEFAULT '{}';
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS last_text text;
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS kpi_format text;
            ALTER TABLE automation_trigger ADD COLUMN IF NOT EXISTS kpi_unit text;
            ALTER TABLE automation_report_version ADD COLUMN IF NOT EXISTS body bytea;
            ALTER TABLE automation_report_version ADD COLUMN IF NOT EXISTS slides int;
            -- a schedule written before filters were stored as one object keeps its region and product
            UPDATE automation_schedule SET filters = jsonb_strip_nulls(jsonb_build_object(
                    'region', nullif(region, 'all'), 'product', nullif(product, 'all')))
             WHERE filters = '{}'::jsonb AND (region <> 'all' OR product <> 'all');
        """)
        _add_tenant_columns()
        store._q("""
            CREATE INDEX IF NOT EXISTS automation_task_tenant ON automation_task (tenant_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS automation_audit_tenant ON automation_audit (tenant_id, at DESC);
            CREATE INDEX IF NOT EXISTS automation_schedule_tenant ON automation_schedule (tenant_id);
            CREATE INDEX IF NOT EXISTS automation_trigger_tenant ON automation_trigger (tenant_id);
            -- how often a report task was started (an interrupted run is queued again up to MAX_TASK_ATTEMPTS)
            ALTER TABLE automation_task ADD COLUMN IF NOT EXISTS attempts int NOT NULL DEFAULT 0;
            -- one version number per schedule (or trigger). Numbers written twice before this index existed are
            -- kept and marked, never renumbered (an approved v3 stays v3); new numbers are above them.
            ALTER TABLE automation_report_version ADD COLUMN IF NOT EXISTS legacy_duplicate boolean NOT NULL DEFAULT false;
            UPDATE automation_report_version v SET legacy_duplicate = true
             WHERE NOT v.legacy_duplicate AND v.schedule_id IS NOT NULL AND EXISTS (
                   SELECT 1 FROM automation_report_version o WHERE o.schedule_id = v.schedule_id
                      AND o.version_no = v.version_no AND o.id < v.id AND NOT o.legacy_duplicate);
            UPDATE automation_report_version v SET legacy_duplicate = true
             WHERE NOT v.legacy_duplicate AND v.schedule_id IS NULL AND v.trigger_id IS NOT NULL AND EXISTS (
                   SELECT 1 FROM automation_report_version o WHERE o.schedule_id IS NULL AND o.trigger_id = v.trigger_id
                      AND o.version_no = v.version_no AND o.id < v.id AND NOT o.legacy_duplicate);
            CREATE UNIQUE INDEX IF NOT EXISTS automation_report_version_schedule_no
                ON automation_report_version (schedule_id, version_no) WHERE schedule_id IS NOT NULL AND NOT legacy_duplicate;
            CREATE UNIQUE INDEX IF NOT EXISTS automation_report_version_trigger_no
                ON automation_report_version (trigger_id, version_no)
                WHERE schedule_id IS NULL AND trigger_id IS NOT NULL AND NOT legacy_duplicate;
        """)
        _ready = True


def _db(autocommit: bool = True) -> psycopg.Connection:
    return psycopg.connect(store._dsn("ecl_narrator"), row_factory=dict_row, autocommit=autocommit)


def _exec(conn: psycopg.Connection | None, sql: str, args: tuple = (), one: bool = False) -> Any:
    """store._q, or the same statement on the caller's connection (inside its transaction)."""
    if conn is None:
        return store._q(sql, args, one=one)
    cur = conn.execute(sql, args)
    if cur.description is None:
        return None
    return cur.fetchone() if one else cur.fetchall()


def _add_tenant_columns() -> None:
    """Give every automation table its organisation. A row written before inherits it from its schedule, trigger or
    task, else from the person who wrote it (workspace.add_tenant_column)."""
    with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
        workspace.add_tenant_column(conn, "automation_schedule", "owner_id")
        workspace.add_tenant_column(conn, "automation_trigger", "owner_id")
        conn.execute("ALTER TABLE automation_task ADD COLUMN IF NOT EXISTS tenant_id text")
        conn.execute("UPDATE automation_task t SET tenant_id = s.tenant_id FROM automation_schedule s "
                     "WHERE t.tenant_id IS NULL AND t.schedule_id = s.id")
        conn.execute("UPDATE automation_task t SET tenant_id = g.tenant_id FROM automation_trigger g "
                     "WHERE t.tenant_id IS NULL AND t.trigger_id = g.id")
        workspace.add_tenant_column(conn, "automation_task", "owner_id")
        for table in ("automation_report_version", "automation_delivery"):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tenant_id text")
            conn.execute(f"UPDATE {table} x SET tenant_id = t.tenant_id FROM automation_task t "
                         "WHERE x.tenant_id IS NULL AND x.task_id = t.id")
            workspace.add_tenant_column(conn, table)
        conn.execute("ALTER TABLE automation_audit ADD COLUMN IF NOT EXISTS tenant_id text")
        if conn.execute("SELECT count(*) FROM automation_audit WHERE tenant_id IS NULL").fetchone()[0]:
            # the one-time backfill of the organisation; the log stays append-only for everything else
            conn.execute("ALTER TABLE automation_audit DISABLE TRIGGER automation_audit_no_change")
            try:
                for col, table in (("task_id", "automation_task"), ("schedule_id", "automation_schedule"),
                                   ("trigger_id", "automation_trigger")):
                    conn.execute(f"UPDATE automation_audit a SET tenant_id = x.tenant_id FROM {table} x "
                                 f"WHERE a.tenant_id IS NULL AND a.{col} = x.id")
                workspace.add_tenant_column(conn, "automation_audit", "user_id")
            finally:
                conn.execute("ALTER TABLE automation_audit ENABLE TRIGGER automation_audit_no_change")


def _audit(tenant_id: str, user_id: str, action: str, detail: str = "", task_id: int | None = None,
           version_id: int | None = None, schedule_id: int | None = None, trigger_id: int | None = None,
           conn: psycopg.Connection | None = None) -> None:
    _exec(conn, "INSERT INTO automation_audit (tenant_id, user_id, action, task_id, version_id, schedule_id, trigger_id, detail) "
          "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
          (tenant_id, user_id, action, task_id, version_id, schedule_id, trigger_id, detail[:2000]))


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=lambda v: v.isoformat() if isinstance(v, (date, datetime)) else
                                 (None if isinstance(v, (bytes, memoryview)) else str(v))))


SYSTEM_USER = "automation"  # the actor in the audit log when the scheduler acts


def _day(iso: Any) -> str:
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%-d %b %Y")
    except ValueError:
        return str(iso or "")


def _tenant_by_id(tenant_id: str | None) -> tenancy.Tenant | None:
    return next((t for t in tenancy.all_tenants() if t.tenant_id == tenant_id), None) if tenant_id else None


# ---------------------------------------------------------------- time


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown time zone: {tz}") from exc


def next_run(recurrence: str, days: list[int], month_day: int, at_time: str, tz: str, after: datetime) -> datetime:
    """The first run strictly after `after` (UTC), for a recurrence at a local time in an IANA zone."""
    zone = _zone(tz)
    hh, mm = (int(x) for x in at_time.split(":"))
    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)
    local = after.astimezone(zone)
    d = local.date()
    for _ in range(0, 800):
        ok = (recurrence == "daily"
              or (recurrence == "weekly" and d.weekday() in days)
              or (recurrence == "monthly" and d.day == min(month_day, calendar.monthrange(d.year, d.month)[1])))
        if ok:
            cand = datetime(d.year, d.month, d.day, hh, mm, tzinfo=zone)
            # a local time that does not exist (a DST gap) is moved past the gap by the round trip
            cand = cand.astimezone(timezone.utc)
            if cand > after:
                return cand
        d += timedelta(days=1)
    raise ValueError("No run found within two years for this recurrence")


FREQ = {"hourly": timedelta(hours=1), "daily": timedelta(days=1), "weekly": timedelta(days=7)}


# ---------------------------------------------------------------- people


def people(t: tenancy.Tenant) -> list[dict[str, Any]]:
    """The organisation's own people (the Prisma auth schema in the auto_ontology database, narrowed to the people
    assigned to this organisation): nobody can send a report to, or ask an approval of, another organisation."""
    try:
        with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:
            ids = [r["user_id"] for r in c.execute("SELECT user_id FROM user_tenant WHERE tenant_id=%s", (t.tenant_id,))]
        if not ids:
            return []
        with psycopg.connect(store._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology")), row_factory=dict_row) as c:
            return c.execute('SELECT id, name, email, role FROM frontend."user" '
                             "WHERE coalesce(banned, false) = false AND id = ANY(%s) ORDER BY name", (ids,)).fetchall()
    except Exception:  # noqa: BLE001 — without the auth schema there is no one to pick
        logger.exception("Could not read the people of %s", t.tenant_id)
        return []


def _check_people(t: tenancy.Tenant, ids: list[str]) -> None:
    if not ids:
        return
    known = {p["id"] for p in people(t)}
    if any(i not in known for i in ids):
        raise HTTPException(400, "Choose recipients and approvers from your own organisation.")


# ---------------------------------------------------------------- the organisation's pack: scope and labels


_opts: dict[str, tuple[float, dict[str, dict[str, str]]]] = {}


def _option_labels(t: tenancy.Tenant, pack: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Per filter of the pack: option value -> its label (from the pack's options queries)."""
    hit = _opts.get(t.tenant_id)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    out: dict[str, dict[str, str]] = {}
    for f in pack.get("filters", []):
        try:
            out[f["id"]] = {o["value"]: o["label"] for o in D._options(t, f)}
        except Exception:  # noqa: BLE001 — a label is a courtesy; the value is shown instead
            out[f["id"]] = {}
    _opts[t.tenant_id] = (time.time(), out)
    return out


def _clean_scope(t: tenancy.Tenant, uid: str, period: str | None, filters: dict[str, str],
                 dashboards: list[str] | None = None) -> tuple[str, dict[str, str], list[str]]:
    """The period, filters and dashboards checked against the organisation's own pack (422 for an unknown one)."""
    pack = D.pack_for(t)
    period = period or D.default_period(pack)
    known_filters = {f["id"] for f in pack.get("filters", [])}
    unknown = [k for k in filters if k not in known_filters]
    if unknown:
        raise HTTPException(422, "Your organisation's dashboards have no such filter.")
    filters = {k: str(v) for k, v in filters.items() if v and v != "all"}
    D.filter_values(t, pack, period, filters, uid)  # 422 for an unknown period or filter value
    ids: list[str] = []
    if dashboards:
        visible = {d["id"] for d in D.visible_dashboards(t, pack, uid)}
        for i in dashboards:
            if i in visible or (i.startswith("mine:") and i[5:].isdigit()):
                ids.append(i)
            else:
                raise HTTPException(422, "Choose dashboards of your organisation.")
    return period, filters, list(dict.fromkeys(ids))


class _Labels:
    """Readable text for a scope, from the organisation's pack (built once per request)."""

    def __init__(self, t: tenancy.Tenant) -> None:
        self.t = t
        try:
            self.pack = D.pack_for(t)
        except HTTPException:
            self.pack = {"dashboards": [], "filters": []}
        self.titles = {d["id"]: d["title"] for d in self.pack.get("dashboards", [])}
        self._opt: dict[str, dict[str, str]] | None = None

    def period(self, p: str | None) -> str:
        return D.period_label(self.pack, p) if p else ""

    def filters(self, filters: dict[str, Any] | None) -> str:
        filters = {k: v for k, v in (filters or {}).items() if v and v != "all"}
        fs = self.pack.get("filters", [])
        if not filters:
            return ", ".join(f.get("all_label") or f"All {f['label'].lower()}" for f in fs) if fs else ""
        if self._opt is None:
            self._opt = _option_labels(self.t, self.pack)
        return ", ".join(self._opt.get(f["id"], {}).get(str(filters[f["id"]]), str(filters[f["id"]]))
                         for f in fs if f["id"] in filters)

    def dashboards(self, ids: list[str] | None) -> str:
        if not ids:
            return "All dashboards"
        return ", ".join(self.titles.get(i, "Your own dashboard" if i.startswith("mine:") else i) for i in ids)

    def scope(self, scope: dict[str, Any]) -> str:
        if "filters" not in scope and "dashboards" not in scope:  # a task written before every organisation had them
            scope = {**scope, "filters": {k: scope.get(k) for k in ("region", "product")}}
        parts = [self.dashboards(scope.get("dashboards")), self.period(scope.get("period")), self.filters(scope.get("filters"))]
        return " · ".join(p for p in parts if p)


def _kpi_tile(t: tenancy.Tenant, dashboard_id: str, period: str, filters: dict[str, str], uid: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """The dashboard as the reader sees it and its headline (KPI) tile."""
    out = D.dashboard(t, dashboard_id, period, filters, uid)
    tile = next((x for x in out["tiles"] if x["type"] == "kpis"), None)
    if tile is None:
        raise HTTPException(422, "This dashboard has no headline figures to watch.")
    return out, tile


# ---------------------------------------------------------------- trigger conditions

CONDITIONS = {"above": "above", "below": "below", "rise": "rises more than", "fall": "falls more than",
              "move": "moves more than"}


def _unit(row: dict[str, Any]) -> str:
    f = row.get("format")
    return f" {row['unit']}" if row.get("unit") and f not in ("money", "money2", "pct", "pct2") else ""


def _fmt(v: Any, row: dict[str, Any]) -> str:
    return f"{DK.fmt(v, row.get('format'))}{_unit(row)}"


def _change(row: dict[str, Any]) -> float | None:
    """The move against the previous period: percentage points for a rate, else a percentage of the previous value
    (None when there is no previous value, or it is zero)."""
    v, p = row.get("value"), row.get("prev")
    if not isinstance(v, (int, float)) or not isinstance(p, (int, float)):
        return None
    if row.get("format") in ("pct", "pct2"):
        return (v - p) * 100
    return None if p == 0 else (v - p) / abs(p) * 100


def _is_rate(row: dict[str, Any]) -> bool:
    return row.get("format") in ("pct", "pct2")


def threshold_text(condition: str, threshold: float, row: dict[str, Any]) -> str:
    if condition in ("above", "below"):
        return _fmt(threshold, row)
    return f"{threshold:,.2f}".rstrip("0").rstrip(".") + (" pp" if _is_rate(row) else "%")


def rule_text(trig: dict[str, Any], row: dict[str, Any] | None, labels: _Labels) -> str:
    """'Revenue (Executive) above $300.0M · Quarter · all divisions'."""
    row = row or {"format": trig.get("kpi_format"), "unit": trig.get("kpi_unit")}
    what = f"{trig.get('kpi') or 'A headline figure'} ({labels.titles.get(trig.get('dashboard_id') or '', 'dashboard')})"
    cond = trig.get("condition") or "above"
    return (f"{what} {CONDITIONS.get(cond, cond)} {threshold_text(cond, float(trig['threshold']), row)}"
            f" · {labels.period(trig.get('period'))} · {labels.filters(trig.get('filters'))}")


def _measure(t: tenancy.Tenant, trig: dict[str, Any]) -> dict[str, Any]:
    """The watched figure, as the dashboard's own KPI query returns it for the trigger's period and filters."""
    if not trig.get("dashboard_id") or not trig.get("kpi"):
        raise ValueError("This trigger does not name a headline figure. Edit it and choose the figure to watch.")
    pack = D.pack_for(t)
    period = trig["period"] if trig["period"] in {p["value"] for p in D.pack_periods(pack)} else D.default_period(pack)
    out, tile = _kpi_tile(t, trig["dashboard_id"], period, dict(trig.get("filters") or {}), trig["owner_id"])
    row = next((r for r in tile.get("rows") or [] if str(r.get("label")) == trig["kpi"]), None)
    if row is None or not isinstance(row.get("value"), (int, float)):
        raise ValueError(f"“{trig['kpi']}” is not on the dashboard “{out['title']}” for this period and filters.")
    cond = trig.get("condition") or "above"
    value = float(row["value"])
    change = _change(row)
    measured = value if cond in ("above", "below") else change
    threshold = float(trig["threshold"])
    if measured is None:
        hit = False
    elif cond == "above":
        hit = measured > threshold
    elif cond == "below":
        hit = measured < threshold
    elif cond == "rise":
        hit = measured > threshold
    elif cond == "fall":
        hit = measured < -threshold
    else:
        hit = abs(measured) > threshold
    before = "start of period" if out.get("basis") == "snapshot" else "previous period"
    text = f"{row['label']} {_fmt(value, row)}"
    if row.get("prev") is not None:
        text += f" ({before} {_fmt(row['prev'], row)}"
        if change is not None:
            text += f", {change:+.1f}{' pp' if _is_rate(row) else '%'}"
        text += ")"
    w = out.get("windows") or {}
    return {"value": value, "prev": row.get("prev"), "change": change, "measured": measured, "hit": hit,
            "row": row, "text": text, "as_of": w.get("cur_end"), "period": period,
            "period_label": out.get("period_label"), "dashboard": out["title"], "sources": tile.get("sources") or []}


# ---------------------------------------------------------------- jobs


def _queue_report(t: tenancy.Tenant, owner: str, title: str, scope: dict[str, Any], recipients: list[str],
                  approvers: list[str], requires_approval: bool, instruction: str = "", schedule_id: int | None = None,
                  trigger_id: int | None = None, due_at: datetime | None = None, actor: str | None = None,
                  conn: psycopg.Connection | None = None) -> dict[str, Any]:
    labels = _Labels(t).scope(scope)
    row = _exec(conn, "INSERT INTO automation_task (tenant_id, kind, schedule_id, trigger_id, owner_id, title, status, scope, instruction, "
                "recipients, approvers, requires_approval, due_at) VALUES (%s,'report',%s,%s,%s,%s,'queued',%s,%s,%s,%s,%s,%s) RETURNING *",
                (t.tenant_id, schedule_id, trigger_id, owner, title, json.dumps(scope), instruction, recipients,
                 approvers or [owner], requires_approval, due_at or datetime.now(timezone.utc)), one=True)
    _audit(t.tenant_id, actor or owner, "queued", f"{title} ({labels})", task_id=row["id"],
           schedule_id=schedule_id, trigger_id=trigger_id, conn=conn)
    _wake.set()
    return row


def _deliver(task: dict[str, Any], actor: str) -> None:
    users = list(dict.fromkeys([*(task["recipients"] or []), task["owner_id"]]))
    for u in users:
        store._q("INSERT INTO automation_delivery (tenant_id, task_id, user_id, version_id) VALUES (%s,%s,%s,%s) "
                 "ON CONFLICT (task_id, user_id) DO NOTHING", (task["tenant_id"], task["id"], u, task.get("version_id")))
    store._q("UPDATE automation_task SET status='delivered', finished_at=coalesce(finished_at, now()) WHERE id=%s", (task["id"],))
    _audit(task["tenant_id"], actor, "delivered", f"In the app to {len(users)} people (email delivery is off for this organisation)",
           task_id=task["id"], version_id=task.get("version_id"), schedule_id=task.get("schedule_id"), trigger_id=task.get("trigger_id"))


def _instruction(t: tenancy.Tenant, owner: str, style: str | None, changes: str) -> str | None:
    """The report's writing style (a skill or a prompt of the organisation) and the approver's requested changes. Both
    only rewrite titles and takeaways; a rewrite with a figure that is not in the slide's rows is not kept."""
    from auto_ontology.server.packs import reports as R  # noqa: PLC0415

    parts = []
    try:
        s = R.instruction_for(t.tenant_id, owner, style) if style else None
    except Exception:  # noqa: BLE001 — without the style the report is written plainly
        s = None
    if s:
        parts.append(s)
    if changes.strip():
        parts.append("The approver asked for these changes: " + changes.strip())
    return "\n".join(parts) or None


def run_task(task_id: int) -> dict[str, Any]:
    """Write the report version of one queued task with the shared deck engine and move it on."""
    from auto_ontology.server.packs import reports as R  # noqa: PLC0415 — the deck engine imports python-pptx

    _ensure()
    task = store._q("UPDATE automation_task SET status='running', started_at=now(), error=NULL, attempts=attempts+1 "
                    "WHERE id=%s AND status='queued' RETURNING *", (task_id,), one=True)
    if not task:
        return store._q("SELECT * FROM automation_task WHERE id=%s", (task_id,), one=True) or {}
    tid = task["tenant_id"]
    _audit(tid, SYSTEM_USER, "ran", "Writing the report", task_id=task_id, schedule_id=task["schedule_id"], trigger_id=task["trigger_id"])
    scope = dict(task["scope"] or {})
    try:
        t = _tenant_by_id(tid)
        if t is None:
            raise RuntimeError("The organisation of this task no longer exists.")
        pack = D.pack_for(t)
        if "filters" not in scope:  # a task queued before every organisation had its own filters
            scope["filters"] = {k: scope[k] for k in ("region", "product") if scope.get(k) and scope[k] != "all"}
        period = scope.get("period") if scope.get("period") in {p["value"] for p in D.pack_periods(pack)} else D.default_period(pack)
        filters = dict(scope.get("filters") or {})
        ids = list(scope.get("dashboards") or [])
        instruction = _instruction(t, task["owner_id"], scope.get("style"), task["instruction"] or "")
        body, slides = R.build_deck(t, ids, period, filters, task["title"], task["owner_id"], instruction)
        asof = D.period_values(t, pack, period)["cur_end"]
        labels = _Labels(t)
        content = {"title": task["title"], "organisation": t.display_name, "dashboards": labels.dashboards(ids),
                   "period": period, "period_label": labels.period(period), "filters": filters,
                   "filters_label": labels.filters(filters), "slides": slides, "as_of": asof.isoformat(),
                   "instruction": task["instruction"] or ""}
        series = ("schedule_id", task["schedule_id"]) if task["schedule_id"] else ("trigger_id", task["trigger_id"])
        data_version = workspace.data_version(t)
        status = "awaiting_approval" if task["requires_approval"] else "approved"
        # the version and the task's new state in one transaction; the number is the series' next one under the
        # unique index (a number taken meanwhile is taken again)
        for attempt in range(3):
            try:
                with _db(autocommit=False) as tx:
                    if series[1]:
                        n = tx.execute(f"SELECT coalesce(max(version_no), 0) + 1 AS n FROM automation_report_version WHERE {series[0]}=%s",
                                       (series[1],)).fetchone()["n"]
                    else:
                        n = 1
                    ver = tx.execute("INSERT INTO automation_report_version (tenant_id, task_id, schedule_id, trigger_id, version_no, scope, lang, "
                                     "as_of, data_version, instruction, content, body, slides) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                                     "RETURNING id, version_no",
                                     (tid, task_id, task["schedule_id"], task["trigger_id"], n, json.dumps({**scope, "period": period}), "en",
                                      asof, data_version, task["instruction"] or "", json.dumps(content), body, slides)).fetchone()
                    task = tx.execute("UPDATE automation_task SET status=%s, version_id=%s, finished_at=now() WHERE id=%s RETURNING *",
                                      (status, ver["id"], task_id)).fetchone()
                break
            except psycopg.errors.UniqueViolation:
                if attempt == 2:
                    raise
        _audit(tid, SYSTEM_USER, "version written", f"Report v{ver['version_no']} ({slides} slides) as of {_day(asof)}"
               + (" with the requested changes" if task["instruction"] else ""),
               task_id=task_id, version_id=ver["id"], schedule_id=task["schedule_id"], trigger_id=task["trigger_id"])
        if not task["requires_approval"]:
            _deliver(task, SYSTEM_USER)
        return store._q("SELECT * FROM automation_task WHERE id=%s", (task_id,), one=True)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Automation task %s failed", task_id)
        msg = (exc.detail if isinstance(exc, HTTPException) else str(exc)) or type(exc).__name__
        msg = str(msg)[:1000]
        store._q("UPDATE automation_task SET status='failed', error=%s, finished_at=now() WHERE id=%s", (msg, task_id))
        _audit(tid, SYSTEM_USER, "failed", msg, task_id=task_id, schedule_id=task["schedule_id"], trigger_id=task["trigger_id"])
        return store._q("SELECT * FROM automation_task WHERE id=%s", (task_id,), one=True)


def check_trigger(trigger_id: int, actor: str = SYSTEM_USER) -> dict[str, Any]:
    """Measure, compare, fire once per crossing (re-arm when the condition no longer holds), schedule the next check."""
    _ensure()
    trig = store._q("SELECT * FROM automation_trigger WHERE id=%s", (trigger_id,), one=True)
    if not trig:
        raise KeyError(trigger_id)
    t = _tenant_by_id(trig["tenant_id"])
    if t is None:
        raise ValueError("The organisation of this trigger no longer exists.")
    now = datetime.now(timezone.utc)
    nxt = now + FREQ.get(trig["frequency"], FREQ["daily"])
    try:
        m = _measure(t, trig)
    except Exception as exc:
        store._q("UPDATE automation_trigger SET last_checked_at=now(), next_check_at=%s, updated_at=now() WHERE id=%s", (nxt, trigger_id))
        raise exc
    labels = _Labels(t)
    threshold = float(trig["threshold"])
    hit = m["hit"]
    fired = None
    cond = trig.get("condition") or "above"
    if hit and trig["armed"]:
        rule = f"{CONDITIONS.get(cond, cond)} {threshold_text(cond, threshold, m['row'])}"
        scope_text = f"{m['dashboard']} · {m['period_label']} · {labels.filters(trig.get('filters'))}"
        alert = {"text": f"{m['text']}: {rule}. {scope_text}, as of {_day(m['as_of'])}.",
                 "dashboard_id": trig["dashboard_id"], "dashboard": m["dashboard"], "kpi": trig["kpi"],
                 "format": m["row"].get("format"), "unit": m["row"].get("unit"), "value": m["value"], "prev": m["prev"],
                 "change": m["change"], "condition": cond, "threshold": threshold, "period": m["period"],
                 "filters": trig.get("filters") or {}, "as_of": m["as_of"], "sources": m["sources"],
                 "data_version": workspace.data_version(t)}
        title = f"{trig['name']}: {trig['kpi']} {rule}"
        scope = {"dashboards": [trig["dashboard_id"]], "period": m["period"], "filters": trig.get("filters") or {}}
        task = store._q("INSERT INTO automation_task (tenant_id, kind, trigger_id, owner_id, title, status, scope, alert, recipients, approvers, "
                        "requires_approval, due_at, started_at, finished_at) VALUES (%s,'alert',%s,%s,%s,'queued',%s,%s,%s,%s,false,now(),now(),now()) "
                        "RETURNING *", (t.tenant_id, trigger_id, trig["owner_id"], title, json.dumps(scope), json.dumps(_jsonable(alert)),
                                        trig["recipients"], trig["approvers"] or [trig["owner_id"]]), one=True)
        _audit(t.tenant_id, actor, "trigger fired", alert["text"], task_id=task["id"], trigger_id=trigger_id)
        _deliver(task, SYSTEM_USER)
        fired = {"task_id": task["id"]}
        if trig["action"] == "alert_report":
            rep = _queue_report(t, trig["owner_id"], f"{trig['name']}: report", scope, trig["recipients"], trig["approvers"],
                                trig["requires_approval"], trig["pending_instruction"], trigger_id=trigger_id, actor=SYSTEM_USER)
            fired["report_task_id"] = rep["id"]
            if trig["pending_instruction"]:
                store._q("UPDATE automation_trigger SET pending_instruction='' WHERE id=%s", (trigger_id,))
        store._q("UPDATE automation_trigger SET armed=false WHERE id=%s", (trigger_id,))
    elif not hit and not trig["armed"]:
        store._q("UPDATE automation_trigger SET armed=true WHERE id=%s", (trigger_id,))
        _audit(t.tenant_id, actor, "trigger re-armed", f"The condition no longer holds: {m['text']} as of {_day(m['as_of'])}", trigger_id=trigger_id)
    store._q("UPDATE automation_trigger SET last_checked_at=now(), last_value=%s, last_asof=%s, last_text=%s, next_check_at=%s, "
             "kpi_format=coalesce(kpi_format, %s), kpi_unit=coalesce(kpi_unit, %s), updated_at=now() WHERE id=%s",
             (m["measured"], m["as_of"], m["text"], nxt, m["row"].get("format"), m["row"].get("unit"), trigger_id))
    armed_now = False if fired else (True if not hit else bool(trig["armed"]))
    return {"trigger_id": trigger_id, "value": m["value"], "measured": m["measured"], "threshold": threshold, "above": hit,
            "hit": hit, "text": m["text"], "as_of": m["as_of"], "fired": fired, "armed": armed_now}


def _schedule_scope(sch: dict[str, Any]) -> dict[str, Any]:
    return {"dashboards": list(sch.get("dashboards") or []), "period": sch["period"], "filters": dict(sch.get("filters") or {}),
            "style": sch.get("style")}


def reclaim() -> dict[str, int]:
    """Report tasks left 'running' by a stopped process (called only by the lock holder, the one process that runs
    tasks, so every such task is orphaned): queued again at once while it has runs left, else failed."""
    out = {"requeued": 0, "failed": 0}
    for s in store._q("UPDATE automation_task SET status='queued', started_at=NULL WHERE status='running' AND kind='report' "
                      "AND attempts < %s RETURNING id, tenant_id, schedule_id, trigger_id", (MAX_TASK_ATTEMPTS,)) or []:
        _audit(s["tenant_id"], SYSTEM_USER, "requeued", "Interrupted while running: the service stopped; it runs again",
               task_id=s["id"], schedule_id=s["schedule_id"], trigger_id=s["trigger_id"])
        out["requeued"] += 1
    for s in store._q("UPDATE automation_task SET status='failed', error='Interrupted: the service stopped while it ran, "
                      "' || attempts || ' times. Run it again.', finished_at=now() WHERE status='running' AND kind='report' "
                      "RETURNING id, tenant_id, schedule_id, trigger_id") or []:
        _audit(s["tenant_id"], SYSTEM_USER, "failed", "Interrupted while running", task_id=s["id"],
               schedule_id=s["schedule_id"], trigger_id=s["trigger_id"])
        out["failed"] += 1
    return out


def queue_due(now: datetime, tenants: dict[str, tenancy.Tenant]) -> int:
    """Every due schedule queues its report and moves to its next run, each in one transaction."""
    queued = 0
    with _db() as conn:
        due = conn.execute("SELECT id FROM automation_schedule WHERE enabled AND next_run_at <= %s ORDER BY next_run_at", (now,)).fetchall()
        for d in due:
            with conn.transaction():
                sch = conn.execute("SELECT * FROM automation_schedule WHERE id=%s AND enabled AND next_run_at <= %s FOR UPDATE SKIP LOCKED",
                                   (d["id"], now)).fetchone()
                if not sch:
                    continue
                t = tenants.get(sch["tenant_id"])
                nxt = next_run(sch["recurrence"], sch["days"], sch["month_day"], sch["at_time"], sch["tz"], now)
                if t is not None:
                    _queue_report(t, sch["owner_id"], sch["name"], _schedule_scope(sch), sch["recipients"], sch["approvers"],
                                  sch["requires_approval"], sch["pending_instruction"], schedule_id=sch["id"],
                                  due_at=sch["next_run_at"], actor=SYSTEM_USER, conn=conn)
                    queued += 1
                conn.execute("UPDATE automation_schedule SET next_run_at=%s, last_run_at=%s, pending_instruction='' WHERE id=%s",
                             (nxt, now, sch["id"]))
    return queued


def _try_locks(conn: psycopg.Connection) -> bool:
    got: list[int] = []
    for key in LOCK_KEYS:
        if not conn.execute("SELECT pg_try_advisory_lock(%s)", (key,)).fetchone()[0]:
            for k in got:
                conn.execute("SELECT pg_advisory_unlock(%s)", (k,))
            return False
        got.append(key)
    return True


def tick() -> dict[str, int]:
    """One scheduler pass: interrupted tasks are reclaimed, due schedules queue a report, due triggers are checked,
    queued tasks run."""
    _ensure()
    done = {"scheduled": 0, "checked": 0, "ran": 0, "stale": 0}
    with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
        if not _try_locks(conn):
            return done
        try:
            now = datetime.now(timezone.utc)
            r = reclaim()
            done["stale"] = r["requeued"] + r["failed"]
            tenants = {t.tenant_id: t for t in tenancy.all_tenants()}
            done["scheduled"] = queue_due(now, tenants)
            for trig in store._q("SELECT id FROM automation_trigger WHERE enabled AND (next_check_at IS NULL OR next_check_at <= %s)", (now,)) or []:
                try:
                    check_trigger(trig["id"])
                    done["checked"] += 1
                except Exception:  # noqa: BLE001
                    logger.exception("Trigger %s could not be checked", trig["id"])
            for t in store._q("SELECT id FROM automation_task WHERE status='queued' AND kind='report' ORDER BY created_at LIMIT 3") or []:
                if _stop.is_set():
                    break
                run_task(t["id"])
                done["ran"] += 1
        finally:
            for key in LOCK_KEYS:
                conn.execute("SELECT pg_advisory_unlock(%s)", (key,))
    return done


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop must outlive a bad pass
            logger.exception("Automation scheduler pass failed")
        _wake.wait(TICK_SECONDS)
        _wake.clear()


def start() -> None:
    """Start the scheduler thread (from the app's lifespan only, never at import)."""
    global _started, _thread
    if _started or os.environ.get("ECL_AUTOMATION_SCHEDULER", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="automation-scheduler", daemon=True)
    _thread.start()


def stop(timeout: float = 2.0) -> None:
    global _started, _thread
    _stop.set()
    _wake.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False


# ---------------------------------------------------------------- HTTP


def _who(request: Request) -> tuple[tenancy.Tenant, str, bool]:
    """The caller, their organisation (403 without one) and whether they administer it."""
    uid = request.headers.get(USER_HEADER)
    if not uid:
        raise HTTPException(401, "No user")
    return workspace.tenant_of(uid), uid, request.headers.get(ADMIN_HEADER) == "1"


_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ScheduleIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dashboards: list[str] = Field(default_factory=list, max_length=12, description="Dashboard ids; none = all of them")
    period: str | None = None
    filters: dict[str, str] = Field(default_factory=dict)
    style: str | None = Field(None, max_length=40, description="A report skill key or prompt:<id>")
    recurrence: Literal["daily", "weekly", "monthly"] = "weekly"
    days: list[int] = Field(default_factory=lambda: [0])
    month_day: int = Field(default=1, ge=1, le=31)
    at_time: str = "08:00"
    tz: str = "UTC"
    recipients: list[str] = Field(default_factory=list, max_length=50)
    approvers: list[str] = Field(default_factory=list, max_length=20)
    requires_approval: bool = True
    enabled: bool = True

    @field_validator("days")
    @classmethod
    def _days(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("Days are 0 (Monday) to 6 (Sunday)")
        return sorted(set(v))

    @field_validator("at_time")
    @classmethod
    def _time(cls, v: str) -> str:
        if not _TIME.match(v):
            raise ValueError("Time is HH:MM (24 h)")
        return v

    @field_validator("tz")
    @classmethod
    def _tz(cls, v: str) -> str:
        _zone(v)
        return v


class TriggerIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dashboard_id: str = Field(min_length=1, max_length=120)
    kpi: str = Field(min_length=1, max_length=200, description="The headline figure's label on that dashboard")
    condition: Literal["above", "below", "rise", "fall", "move"] = "above"
    period: str | None = None
    filters: dict[str, str] = Field(default_factory=dict)
    threshold: float
    frequency: Literal["hourly", "daily", "weekly"] = "daily"
    action: Literal["alert", "alert_report"] = "alert"
    recipients: list[str] = Field(default_factory=list, max_length=50)
    approvers: list[str] = Field(default_factory=list, max_length=20)
    requires_approval: bool = True
    enabled: bool = True


class EnabledIn(BaseModel):
    enabled: bool


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject", "changes"]
    note: str = Field(default="", max_length=2000)


def _check_style(t: tenancy.Tenant, uid: str, style: str | None) -> str | None:
    if not style:
        return None
    from auto_ontology.server.packs import reports as R  # noqa: PLC0415

    if style in R.SKILLS:
        return style
    if style.startswith("prompt:") and style[7:].isdigit() and R.instruction_for(t.tenant_id, uid, style):
        return style
    raise HTTPException(422, "Choose a report style of your organisation.")


def _check_trigger_body(t: tenancy.Tenant, uid: str, body: TriggerIn) -> tuple[str, dict[str, str], dict[str, Any]]:
    """The period and filters checked against the pack, and the watched row as the dashboard returns it now."""
    period, filters, _ = _clean_scope(t, uid, body.period, body.filters, [body.dashboard_id])
    if body.condition in ("rise", "fall", "move") and body.threshold < 0:
        raise HTTPException(422, "Give the change as a positive percentage.")
    _, tile = _kpi_tile(t, body.dashboard_id, period, filters, uid)
    row = next((r for r in tile.get("rows") or [] if str(r.get("label")) == body.kpi), None)
    if row is None:
        raise HTTPException(422, "That figure is not on this dashboard.")
    return period, filters, row


def _visible_tasks(t: tenancy.Tenant, uid: str, admin: bool, limit: int = 300) -> list[dict[str, Any]]:
    if admin:
        return store._q("SELECT * FROM automation_task WHERE tenant_id=%s ORDER BY created_at DESC LIMIT %s", (t.tenant_id, limit)) or []
    return store._q("SELECT * FROM automation_task WHERE tenant_id=%s AND (owner_id=%s OR %s = ANY(recipients) OR %s = ANY(approvers)) "
                    "ORDER BY created_at DESC LIMIT %s", (t.tenant_id, uid, uid, uid, limit)) or []


def _can_decide(task: dict[str, Any], uid: str, admin: bool) -> bool:
    return admin or uid in (task["approvers"] or [task["owner_id"]])


@router.get("/automations/catalog")
async def automation_catalog(request: Request) -> dict:
    """What an automation of your organisation can use: its dashboards, periods, filters (with their options), the
    headline figures a trigger can watch (each a row of a dashboard's KPI query, with its current value) and the
    report styles."""
    t, uid, _ = _who(request)

    def build():
        from auto_ontology.server.packs import reports as R  # noqa: PLC0415

        cat = D.catalog(t, uid)
        pack = D.pack_for(t)
        period = D.default_period(pack)
        kpis = []
        for d in cat["dashboards"]:
            try:
                out, tile = _kpi_tile(t, d["id"], period, {}, uid)
            except HTTPException:
                continue
            before = "start of period" if out.get("basis") == "snapshot" else "previous period"
            for r in tile.get("rows") or []:
                if not isinstance(r.get("value"), (int, float)):
                    continue
                chg = _change(r)
                kpis.append({"dashboard_id": d["id"], "dashboard": d["title"], "label": str(r["label"]),
                             "format": r.get("format"), "unit": r.get("unit"), "value": r["value"], "prev": r.get("prev"),
                             "rate": _is_rate(r), "value_text": _fmt(r["value"], r),
                             "prev_text": f"{before} {_fmt(r['prev'], r)}" if r.get("prev") is not None else None,
                             "change_text": f"{chg:+.1f}{' pp' if _is_rate(r) else '%'}" if chg is not None else None,
                             "sources": tile.get("sources") or []})
        mine = []
        try:
            from auto_ontology.server.packs import custom  # noqa: PLC0415

            mine = [{"id": f"mine:{m['id']}", "title": m["title"]} for m in custom.list_mine(t, uid).get("dashboards", [])]
        except Exception:  # noqa: BLE001 — a person's own dashboards are optional
            mine = []
        styles = [{"value": k, "label": v["name"]} for k, v in R.SKILLS.items()]
        try:
            R._ensure()
            with R._conn() as c:
                styles += [{"value": f"prompt:{r['id']}", "label": r["name"]} for r in c.execute(
                    "SELECT id, name FROM pack_report_prompt WHERE tenant_id=%s AND (owner_id=%s OR shared) ORDER BY name",
                    (t.tenant_id, uid)).fetchall()]
        except Exception:  # noqa: BLE001
            pass
        return {"organisation": t.display_name, "as_of": cat["asof"], "periods": cat["periods"], "default_period": period,
                "period_basis": pack.get("period_basis", "flow"),
                "filters": cat["filters"], "dashboards": [{"id": d["id"], "title": d["title"]} for d in cat["dashboards"]] + mine,
                "kpis": kpis, "styles": styles}

    return _jsonable(await run_in_threadpool(build))


def next_morning_brief(now: datetime, hour: int) -> datetime:
    """When the background loop next queues the Morning brief: today at ``hour`` UTC, or tomorrow once that passed."""
    at = now.astimezone(timezone.utc).replace(hour=hour, minute=0, second=0, microsecond=0)
    return at if now < at else at + timedelta(days=1)


def _iso(v: Any) -> str | None:
    return v.isoformat() if isinstance(v, (datetime, date)) else (str(v) if v else None)


def system_jobs(t: tenancy.Tenant, uid: str, now: datetime | None = None) -> list[dict[str, Any]]:
    """The scheduled jobs the platform itself runs for this organisation (not made on this page): the Morning brief,
    the AI refresh, the daily data refresh and the person's weekly dashboard decks. Each comes from its own worker's
    rows; a job whose rows cannot be read is left out rather than guessed."""
    from auto_ontology.server import data_feed  # noqa: PLC0415
    from auto_ontology.server.packs import refresh, reports  # noqa: PLC0415
    from auto_ontology.server.work import morning_brief  # noqa: PLC0415
    from auto_ontology.server.work import store as work_store  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    jobs: list[dict[str, Any]] = []
    try:
        last = work_store.q("SELECT status, generated_at, created_at FROM work_brief WHERE tenant_id=%s AND user_id=%s "
                            "ORDER BY created_at DESC LIMIT 1", (t.tenant_id, uid), one=True)
        jobs.append({"id": "morning_brief", "name": "Morning brief",
                     "what": "Your brief on Home, written from the governed figures",
                     "cadence": f"Every morning from {morning_brief.MORNING_HOUR:02d}:00 UTC",
                     "last_run_at": _iso(last and (last["generated_at"] or last["created_at"])),
                     "last_status": last["status"].lower() if last else None,
                     "next_run_at": _iso(next_morning_brief(now, morning_brief.MORNING_HOUR)), "source": "work_brief"})
    except Exception as exc:  # noqa: BLE001 — a job that cannot be read is left out
        logger.info("Morning brief job not read: %s", exc)
    if t.dashboard_kind == "pack":
        try:
            with refresh._conn() as c:
                st = c.execute("SELECT checked_at, last_error FROM ai_refresh_state WHERE tenant_id=%s",
                               (t.tenant_id,)).fetchone()
            jobs.append({"id": "ai_refresh", "name": "AI refresh",
                         "what": "Writes the dashboard analyses and Home cards again when the data changed",
                         "cadence": f"Checks every {refresh.TICK // 60} min",
                         "last_run_at": _iso(st and st["checked_at"]),
                         "last_status": ("failed" if st["last_error"] else "ok") if st else None,
                         "next_run_at": None, "source": "ai_refresh_state"})
        except Exception as exc:  # noqa: BLE001
            logger.info("AI refresh job not read: %s", exc)
    try:
        with data_feed.connect("platform_store") as c:
            st = c.execute("SELECT last_run_at, last_error FROM feed_state WHERE tenant_id=%s", (t.tenant_id,)).fetchone()
        if st:
            jobs.append({"id": "daily_feed", "name": "Daily data refresh",
                         "what": "Loads the new business day from the source systems into the warehouse",
                         "cadence": f"Checks every {int(data_feed.TICK // 60)} min, loads once a day",
                         "last_run_at": _iso(st["last_run_at"]),
                         "last_status": "failed" if st["last_error"] else "ok",
                         "next_run_at": None, "source": "feed_state"})
    except Exception as exc:  # noqa: BLE001
        logger.info("Daily data refresh job not read: %s", exc)
    try:
        reports._ensure()
        with reports._conn() as c:
            rows = c.execute("SELECT id, title, weekday, hour, tz, enabled, next_run_at, last_run_at "
                             "FROM pack_report_schedule WHERE tenant_id=%s AND owner_id=%s ORDER BY id",
                             (t.tenant_id, uid)).fetchall()
        for r in rows:
            jobs.append({"id": f"pack_report:{r['id']}", "name": r["title"], "what": "Weekly dashboard deck",
                         "cadence": f"Weekly, {calendar.day_name[r['weekday'] % 7]} {r['hour']:02d}:00 {r['tz']}",
                         "last_run_at": _iso(r["last_run_at"]), "last_status": None,
                         "next_run_at": _iso(r["next_run_at"]) if r["enabled"] else None,
                         "source": "pack_report_schedule"})
    except Exception as exc:  # noqa: BLE001
        logger.info("Report schedules not read: %s", exc)
    return jobs


@router.get("/automations/overview")
async def overview(request: Request) -> dict:
    t, uid, admin = _who(request)

    def build():
        _ensure()
        mine = "" if admin else " AND (owner_id=%s OR %s = ANY(recipients) OR %s = ANY(approvers))"
        args = (t.tenant_id,) if admin else (t.tenant_id, uid, uid, uid)
        schedules = store._q("SELECT * FROM automation_schedule WHERE tenant_id=%s" + mine + " ORDER BY id", args) or []
        triggers = store._q("SELECT * FROM automation_trigger WHERE tenant_id=%s" + mine + " ORDER BY id", args) or []
        tasks = _visible_tasks(t, uid, admin)
        labels = _Labels(t)
        for s in schedules:
            s["scope_text"] = labels.scope(_schedule_scope(s))
        for g in triggers:
            g["rule_text"] = rule_text(g, None, labels)
        vids = [x["version_id"] for x in tasks if x["version_id"]]
        versions = {v["id"]: v for v in (store._q("SELECT id, version_no, as_of, slides FROM automation_report_version "
                                                    "WHERE id = ANY(%s) AND tenant_id=%s", (vids, t.tenant_id)) or [])} if vids else {}
        for x in tasks:
            v = versions.get(x["version_id"])
            x["version"] = {"id": v["id"], "no": v["version_no"], "as_of": v["as_of"], "slides": v["slides"]} if v else None
            x["can_decide"] = x["status"] == "awaiting_approval" and _can_decide(x, uid, admin)
            x["scope_text"] = labels.scope(x["scope"] or {})
        deliveries = store._q("""SELECT d.task_id, d.version_id, d.delivered_at, d.read_at, t.title, t.kind, t.alert, t.scope,
                                        v.version_no, v.as_of
                                   FROM automation_delivery d JOIN automation_task t ON t.id = d.task_id AND t.tenant_id = d.tenant_id
                                   LEFT JOIN automation_report_version v ON v.id = d.version_id AND v.tenant_id = d.tenant_id
                                  WHERE d.user_id=%s AND d.tenant_id=%s ORDER BY d.delivered_at DESC LIMIT 100""",
                              (uid, t.tenant_id)) or []
        for d in deliveries:
            d["scope_text"] = labels.scope(d["scope"] or {})
        return {
            "me": {"id": uid, "is_admin": admin},
            "organisation": t.display_name,
            "people": people(t),
            "schedules": schedules,
            "triggers": triggers,
            "tasks": tasks,
            "deliveries": deliveries,
            "system_jobs": system_jobs(t, uid),
            "now": datetime.now(timezone.utc),
            "email_available": False,
        }

    return _jsonable(await run_in_threadpool(build))


def _owned(t: tenancy.Tenant, table: str, oid: int, uid: str, admin: bool) -> dict[str, Any]:
    row = store._q(f"SELECT * FROM automation_{table} WHERE id=%s AND tenant_id=%s", (oid, t.tenant_id), one=True)
    if not row:
        raise HTTPException(404, f"No such {table}")
    if not admin and row["owner_id"] != uid:
        raise HTTPException(403, f"Only the owner or an administrator changes this {table}")
    return row


@router.post("/automations/schedules")
async def create_schedule(body: ScheduleIn, request: Request) -> dict:
    t, uid, _ = _who(request)
    if body.recurrence == "weekly" and not body.days:
        raise HTTPException(400, "Pick at least one day")

    def go():
        _ensure()
        period, filters, ids = _clean_scope(t, uid, body.period, body.filters, body.dashboards)
        style = _check_style(t, uid, body.style)
        _check_people(t, [*body.recipients, *body.approvers])
        nxt = next_run(body.recurrence, body.days, body.month_day, body.at_time, body.tz, datetime.now(timezone.utc))
        row = store._q("INSERT INTO automation_schedule (tenant_id, name, owner_id, dashboards, filters, style, period, recurrence, days, "
                       "month_day, at_time, tz, recipients, approvers, requires_approval, enabled, next_run_at) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                       (t.tenant_id, body.name, uid, json.dumps(ids), json.dumps(filters), style, period, body.recurrence, body.days,
                        body.month_day, body.at_time, body.tz, body.recipients, body.approvers or [uid], body.requires_approval,
                        body.enabled, nxt), one=True)
        _audit(t.tenant_id, uid, "created", f"Schedule “{body.name}”: {body.recurrence} at {body.at_time} {body.tz}", schedule_id=row["id"])
        return row

    return _jsonable(await run_in_threadpool(go))


@router.put("/automations/schedules/{sid}")
async def update_schedule(sid: int, body: ScheduleIn, request: Request) -> dict:
    t, uid, admin = _who(request)
    if body.recurrence == "weekly" and not body.days:
        raise HTTPException(400, "Pick at least one day")

    def go():
        _ensure()
        sch = _owned(t, "schedule", sid, uid, admin)
        period, filters, ids = _clean_scope(t, sch["owner_id"], body.period, body.filters, body.dashboards)
        style = _check_style(t, sch["owner_id"], body.style)
        _check_people(t, [*body.recipients, *body.approvers])
        nxt = next_run(body.recurrence, body.days, body.month_day, body.at_time, body.tz, datetime.now(timezone.utc))
        row = store._q("UPDATE automation_schedule SET name=%s, dashboards=%s, filters=%s, style=%s, period=%s, recurrence=%s, days=%s, "
                       "month_day=%s, at_time=%s, tz=%s, recipients=%s, approvers=%s, requires_approval=%s, enabled=%s, next_run_at=%s, "
                       "updated_at=now() WHERE id=%s AND tenant_id=%s RETURNING *",
                       (body.name, json.dumps(ids), json.dumps(filters), style, period, body.recurrence, body.days, body.month_day,
                        body.at_time, body.tz, body.recipients, body.approvers or [uid], body.requires_approval, body.enabled, nxt,
                        sid, t.tenant_id), one=True)
        _audit(t.tenant_id, uid, "edited", f"Schedule “{body.name}”", schedule_id=sid)
        return row

    return _jsonable(await run_in_threadpool(go))


@router.patch("/automations/schedules/{sid}")
async def toggle_schedule(sid: int, body: EnabledIn, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        sch = _owned(t, "schedule", sid, uid, admin)
        nxt = next_run(sch["recurrence"], sch["days"], sch["month_day"], sch["at_time"], sch["tz"], datetime.now(timezone.utc))
        row = store._q("UPDATE automation_schedule SET enabled=%s, next_run_at=%s, updated_at=now() WHERE id=%s AND tenant_id=%s RETURNING *",
                       (body.enabled, nxt, sid, t.tenant_id), one=True)
        _audit(t.tenant_id, uid, "enabled" if body.enabled else "disabled", f"Schedule “{sch['name']}”", schedule_id=sid)
        return row

    return _jsonable(await run_in_threadpool(go))


@router.delete("/automations/schedules/{sid}")
async def delete_schedule(sid: int, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        sch = _owned(t, "schedule", sid, uid, admin)
        store._q("DELETE FROM automation_schedule WHERE id=%s AND tenant_id=%s", (sid, t.tenant_id))
        _audit(t.tenant_id, uid, "deleted", f"Schedule “{sch['name']}”", schedule_id=sid)
        return {"deleted": sid}

    return await run_in_threadpool(go)


@router.post("/automations/schedules/{sid}/run")
async def run_schedule_now(sid: int, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        sch = _owned(t, "schedule", sid, uid, admin)
        with _db() as conn, conn.transaction():  # the task and the schedule's change together
            task = _queue_report(t, sch["owner_id"], sch["name"], _schedule_scope(sch), sch["recipients"], sch["approvers"],
                                 sch["requires_approval"], sch["pending_instruction"], schedule_id=sid, actor=uid, conn=conn)
            conn.execute("UPDATE automation_schedule SET pending_instruction='', last_run_at=now() WHERE id=%s AND tenant_id=%s",
                         (sid, t.tenant_id))
            _audit(t.tenant_id, uid, "run now", f"Schedule “{sch['name']}”", task_id=task["id"], schedule_id=sid, conn=conn)
        return task

    return _jsonable(await run_in_threadpool(go))


@router.post("/automations/triggers")
async def create_trigger(body: TriggerIn, request: Request) -> dict:
    t, uid, _ = _who(request)

    def go():
        _ensure()
        period, filters, kpi = _check_trigger_body(t, uid, body)
        _check_people(t, [*body.recipients, *body.approvers])
        row = store._q("INSERT INTO automation_trigger (tenant_id, name, owner_id, metric, dashboard_id, kpi, kpi_format, kpi_unit, condition, "
                       "filters, period, threshold, frequency, action, recipients, approvers, requires_approval, enabled, next_check_at) "
                       "VALUES (%s,%s,%s,'kpi',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()) RETURNING *",
                       (t.tenant_id, body.name, uid, body.dashboard_id, body.kpi, kpi.get("format"), kpi.get("unit"), body.condition,
                        json.dumps(filters), period,
                        body.threshold, body.frequency, body.action, body.recipients, body.approvers or [uid], body.requires_approval,
                        body.enabled), one=True)
        _audit(t.tenant_id, uid, "created", f"Trigger “{body.name}”: {body.kpi} {CONDITIONS[body.condition]} {body.threshold:,.4g}, "
               f"checked {body.frequency}", trigger_id=row["id"])
        _wake.set()
        return row

    return _jsonable(await run_in_threadpool(go))


@router.put("/automations/triggers/{tid}")
async def update_trigger(tid: int, body: TriggerIn, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        trig = _owned(t, "trigger", tid, uid, admin)
        period, filters, kpi = _check_trigger_body(t, trig["owner_id"], body)
        _check_people(t, [*body.recipients, *body.approvers])
        row = store._q("UPDATE automation_trigger SET name=%s, metric='kpi', dashboard_id=%s, kpi=%s, kpi_format=%s, kpi_unit=%s, condition=%s, "
                       "filters=%s, period=%s, threshold=%s, frequency=%s, action=%s, recipients=%s, approvers=%s, requires_approval=%s, "
                       "enabled=%s, armed=true, next_check_at=now(), updated_at=now() WHERE id=%s AND tenant_id=%s RETURNING *",
                       (body.name, body.dashboard_id, body.kpi, kpi.get("format"), kpi.get("unit"), body.condition, json.dumps(filters),
                        period, body.threshold,
                        body.frequency, body.action, body.recipients, body.approvers or [uid], body.requires_approval, body.enabled,
                        tid, t.tenant_id), one=True)
        _audit(t.tenant_id, uid, "edited", f"Trigger “{body.name}”: {body.kpi} {CONDITIONS[body.condition]} {body.threshold:,.4g}",
               trigger_id=tid)
        _wake.set()
        return row

    return _jsonable(await run_in_threadpool(go))


@router.patch("/automations/triggers/{tid}")
async def toggle_trigger(tid: int, body: EnabledIn, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        trig = _owned(t, "trigger", tid, uid, admin)
        row = store._q("UPDATE automation_trigger SET enabled=%s, next_check_at=now(), updated_at=now() WHERE id=%s AND tenant_id=%s RETURNING *",
                       (body.enabled, tid, t.tenant_id), one=True)
        _audit(t.tenant_id, uid, "enabled" if body.enabled else "disabled", f"Trigger “{trig['name']}”", trigger_id=tid)
        return row

    return _jsonable(await run_in_threadpool(go))


@router.delete("/automations/triggers/{tid}")
async def delete_trigger(tid: int, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        trig = _owned(t, "trigger", tid, uid, admin)
        store._q("DELETE FROM automation_trigger WHERE id=%s AND tenant_id=%s", (tid, t.tenant_id))
        _audit(t.tenant_id, uid, "deleted", f"Trigger “{trig['name']}”", trigger_id=tid)
        return {"deleted": tid}

    return await run_in_threadpool(go)


@router.post("/automations/triggers/{tid}/check")
async def check_now(tid: int, request: Request) -> dict:
    t, uid, admin = _who(request)

    def go():
        _ensure()
        _owned(t, "trigger", tid, uid, admin)
        _audit(t.tenant_id, uid, "check now", "", trigger_id=tid)
        return check_trigger(tid, actor=uid)

    try:
        return _jsonable(await run_in_threadpool(go))
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"The check failed: {exc}") from exc


@router.post("/automations/tasks/{task_id}/decision")
async def decide(task_id: int, body: DecisionIn, request: Request) -> dict:
    t, uid, admin = _who(request)
    note = body.note.strip()
    if body.decision in ("reject", "changes") and len(note) < 3:
        raise HTTPException(400, "Give a reason" if body.decision == "reject" else "Say what should change")

    def go():
        _ensure()
        task = store._q("SELECT * FROM automation_task WHERE id=%s AND tenant_id=%s", (task_id, t.tenant_id), one=True)
        if not task:
            raise HTTPException(404, "No such task")
        if task["status"] != "awaiting_approval":
            raise HTTPException(409, f"This task is {task['status'].replace('_', ' ')}, not awaiting approval")
        if not _can_decide(task, uid, admin):
            raise HTTPException(403, "Only an approver of this report or an administrator decides")
        status = {"approve": "approved", "reject": "rejected", "changes": "changes_requested"}[body.decision]
        row = store._q("UPDATE automation_task SET status=%s, decided_by=%s, decided_at=now(), decision_note=%s "
                       "WHERE id=%s AND tenant_id=%s AND status='awaiting_approval' RETURNING *",
                       (status, uid, note, task_id, t.tenant_id), one=True)
        if not row:
            raise HTTPException(409, "Someone decided on this task a moment ago")
        action = {"approve": "approved", "reject": "rejected", "changes": "changes requested"}[body.decision]
        _audit(t.tenant_id, uid, action, note, task_id=task_id, version_id=task["version_id"], schedule_id=task["schedule_id"],
               trigger_id=task["trigger_id"])
        if body.decision == "approve":
            _deliver(row, uid)
        elif body.decision == "changes":
            if task["schedule_id"]:
                store._q("UPDATE automation_schedule SET pending_instruction=%s WHERE id=%s AND tenant_id=%s",
                         (note, task["schedule_id"], t.tenant_id))
            elif task["trigger_id"]:
                store._q("UPDATE automation_trigger SET pending_instruction=%s WHERE id=%s AND tenant_id=%s",
                         (note, task["trigger_id"], t.tenant_id))
        return store._q("SELECT * FROM automation_task WHERE id=%s", (task_id,), one=True)

    return _jsonable(await run_in_threadpool(go))


@router.post("/automations/tasks/{task_id}/regenerate")
async def regenerate(task_id: int, request: Request) -> dict:
    """Write a new version now with the requested changes (instead of waiting for the next run)."""
    t, uid, admin = _who(request)

    def go():
        _ensure()
        task = store._q("SELECT * FROM automation_task WHERE id=%s AND tenant_id=%s", (task_id, t.tenant_id), one=True)
        if not task or task["kind"] != "report":
            raise HTTPException(404, "No such report task")
        if not admin and uid not in (task["owner_id"], *(task["approvers"] or [])):
            raise HTTPException(403, "Only the owner, an approver or an administrator writes a new version")
        if task["status"] not in ("changes_requested", "failed", "rejected"):
            raise HTTPException(409, "Only a failed, rejected or changes-requested task is written again")
        instruction = task["decision_note"] if task["status"] == "changes_requested" else task["instruction"]
        new = _queue_report(t, task["owner_id"], task["title"], task["scope"], task["recipients"], task["approvers"],
                            task["requires_approval"], instruction or "", schedule_id=task["schedule_id"],
                            trigger_id=task["trigger_id"], actor=uid)
        if task["schedule_id"]:
            store._q("UPDATE automation_schedule SET pending_instruction='' WHERE id=%s AND tenant_id=%s", (task["schedule_id"], t.tenant_id))
        if task["trigger_id"]:
            store._q("UPDATE automation_trigger SET pending_instruction='' WHERE id=%s AND tenant_id=%s", (task["trigger_id"], t.tenant_id))
        return new

    return _jsonable(await run_in_threadpool(go))


@router.post("/automations/deliveries/{task_id}/read")
async def mark_read(task_id: int, request: Request) -> dict:
    t, uid, _ = _who(request)
    await run_in_threadpool(store._q, "UPDATE automation_delivery SET read_at=coalesce(read_at, now()) "
                            "WHERE task_id=%s AND user_id=%s AND tenant_id=%s", (task_id, uid, t.tenant_id))
    return {"read": task_id}


def _version(t: tenancy.Tenant, vid: int, uid: str, admin: bool) -> dict[str, Any]:
    """A stored report version of your organisation, if it is yours to see (owner, approvers, recipients it was
    delivered to, administrators)."""
    _ensure()
    v = store._q("SELECT * FROM automation_report_version WHERE id=%s AND tenant_id=%s", (vid, t.tenant_id), one=True)
    if not v:
        raise HTTPException(404, "No such report version")
    task = store._q("SELECT * FROM automation_task WHERE id=%s AND tenant_id=%s", (v["task_id"], t.tenant_id), one=True) or {}
    delivered = store._q("SELECT 1 FROM automation_delivery WHERE task_id=%s AND user_id=%s AND tenant_id=%s",
                         (v["task_id"], uid, t.tenant_id), one=True)
    allowed = admin or uid == task.get("owner_id") or uid in (task.get("approvers") or []) or bool(delivered)
    if not allowed:
        raise HTTPException(403, "This report version was not shared with you")
    return v


@router.get("/automations/versions/{vid}")
async def version(vid: int, request: Request) -> dict:
    """What a stored report version holds (title, dashboards, period, filters, slides, as of)."""
    t, uid, admin = _who(request)
    v = await run_in_threadpool(_version, t, vid, uid, admin)
    return _jsonable({"id": v["id"], "no": v["version_no"], "as_of": v["as_of"], "slides": v["slides"], "content": v["content"],
                      "has_deck": v["body"] is not None})


@router.get("/automations/versions/{vid}/pptx")
async def version_pptx(vid: int, request: Request) -> Response:
    """The PowerPoint of a stored report version, exactly as it was written (and approved)."""
    t, uid, admin = _who(request)
    v = await run_in_threadpool(_version, t, vid, uid, admin)
    if v["body"] is None:
        raise HTTPException(410, "This version was written before reports were stored as decks. Run the schedule again.")
    title = str((v["content"] or {}).get("title") or "report")
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "" for ch in title).strip().replace(" ", "-") or "report"
    name = f"{safe}-{v['as_of'].isoformat() if v['as_of'] else 'report'}-v{v['version_no']}.pptx"
    return Response(bytes(v["body"]), media_type=PPTX, headers={"Content-Disposition": f'attachment; filename="{name}"',
                                                                "Cache-Control": "private, no-store"})


@router.get("/automations/audit")
async def audit(request: Request, limit: int = 300) -> list:
    t, uid, admin = _who(request)
    limit = max(1, min(limit, 1000))

    def go():
        _ensure()
        if admin:
            rows = store._q("SELECT * FROM automation_audit WHERE tenant_id=%s ORDER BY at DESC, id DESC LIMIT %s", (t.tenant_id, limit))
        else:
            rows = store._q("""SELECT a.* FROM automation_audit a
                                 LEFT JOIN automation_task t ON t.id = a.task_id AND t.tenant_id = a.tenant_id
                                 LEFT JOIN automation_schedule s ON s.id = a.schedule_id AND s.tenant_id = a.tenant_id
                                 LEFT JOIN automation_trigger g ON g.id = a.trigger_id AND g.tenant_id = a.tenant_id
                                WHERE a.tenant_id=%s AND (a.user_id=%s OR t.owner_id=%s OR s.owner_id=%s OR g.owner_id=%s)
                                ORDER BY a.at DESC, a.id DESC LIMIT %s""", (t.tenant_id, uid, uid, uid, uid, limit))
        return rows or []

    return _jsonable(await run_in_threadpool(go))
