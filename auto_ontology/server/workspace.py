"""What every workspace tool (tasks, automations, tests, canvas) needs to know about an organisation, the same way for
every organisation: who it is, its own figures, its own schema and read-only access to its own data.

Before 8 Nov 2026 these tools read the bank's credit-risk database directly. They now ask this module, which reads
the organisation's dashboard pack and catalog database, so a new organisation gets the tools without code.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import psycopg
from fastapi import HTTPException, Request

from auto_ontology.server import tenancy

_facts: dict[str, tuple[float, dict[str, Any]]] = {}
_lock = threading.Lock()
TTL = 600.0


# ----------------------------------------------------------------------------------------------- who


def tenant_of(user_id: str | None) -> tenancy.Tenant:
    """The organisation of this person, or 403."""
    t = tenancy.for_user(user_id)
    if t is None:
        raise HTTPException(403, "Your account is not assigned to an organisation yet. Ask an administrator.")
    return t


def tenant_of_request(request: Request | None) -> tenancy.Tenant:
    return tenancy.require(request)


def user_of(request: Request | None) -> str:
    return (request.headers.get(tenancy.USER_HEADER) if request is not None else None) or ""


def tenant_id_of_user(user_id: str | None) -> str | None:
    """For backfilling rows written before they carried a tenant: the organisation of the person who wrote them."""
    t = tenancy.for_user(user_id) if user_id else None
    return t.tenant_id if t else None


def brief(t: tenancy.Tenant) -> str:
    """One line for prompts: whose data this is."""
    return f"{t.display_name}: {t.domain_brief}".strip()


# ----------------------------------------------------------------------------------------------- data


def query(t: tenancy.Tenant, sql: str) -> list[dict[str, Any]]:
    """One read-only statement on the organisation's own database (its warehouse)."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    return tenantdb.query(t.catalog_database, sql)


def schema(t: tenancy.Tenant, max_tables: int = 60) -> str:
    """The organisation's tables and columns with their catalog descriptions, for an agent that writes SQL."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    return tenantdb.schema_text(t.catalog_database, max_tables)


def data_version(t: tenancy.Tenant) -> str:
    """Changes when the organisation's data changes (for saved analyses and test baselines)."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    return tenantdb.catalog_version(t.catalog_database)


def facts(t: tenancy.Tenant, uid: str | None = None, period: str | None = None) -> dict[str, Any]:
    """The organisation's headline figures for the default period, from its own dashboards: per dashboard the
    headline rows (label, value, previous value, format) and the two periods compared. Every value is a row of a
    dashboard query; nothing is computed here but the text."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import deck as DK  # noqa: PLC0415
    from auto_ontology.server.packs import insights  # noqa: PLC0415

    key = f"{t.tenant_id}|{uid or ''}|{period or ''}|{data_version(t)}"
    hit = _facts.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    pack = D.pack_for(t)
    period = period or D.default_period(pack)
    snapshot = pack.get("period_basis") == "snapshot"
    before = "start of period" if snapshot else "previous period"
    out: dict[str, Any] = {"organisation": t.display_name, "period": D.period_label(pack, period), "dashboards": [],
                           "snapshot": snapshot}
    for d in D.visible_dashboards(t, pack, uid):
        try:
            data = D.dashboard(t, d["id"], period, {}, uid)
        except HTTPException:
            continue
        out.setdefault("windows", data.get("windows"))
        rows = []
        # money in the dashboard's own currency ("AED 106.8B", "€2.3M"), never the writer's default "$"
        token = DK.MONEY.set(insights.money_symbol(pack, d["id"]))
        try:
            for tile in data["tiles"]:
                if tile["type"] != "kpis":
                    continue
                for r in tile.get("rows") or []:
                    f = r.get("format")
                    # the row's own unit beside each figure ("7,082 USD m", "424.3 kboe/d"), so a brief or an answer
                    # never shows a bare number (screen audit, 20 Nov 2026); a percentage or money format carries it
                    u = _unit(r.get("unit"), f)
                    line = f"{r.get('label')}: {DK.fmt(r.get('value'), f)}{u}"
                    # compared with what the row says ("budget", "a year ago"), so a budget is never read as the
                    # previous period (review, 19 Nov 2026: "Capex 541, down from 724 in the previous period")
                    if r.get("prev") is not None:
                        line += f" ({r.get('vs') or before} {DK.fmt(r.get('prev'), f)}{u})"
                    rows.append(line)
        finally:
            DK.MONEY.reset(token)
        out["dashboards"].append({"id": d["id"], "title": d["title"], "headline": rows,
                                  "badges": [f"{b['label']}: {b['value']}" for b in data.get("badges") or []]})
    with _lock:
        _facts[key] = (time.time(), out)
    return out


def _unit(unit: Any, fmt: str | None) -> str:
    """The unit written after a formatted figure: none when the format already carries it (a percentage, money)."""
    u = str(unit or "").strip()
    if not u or u == "%" or (fmt or "").startswith(("pct", "money")):
        return ""
    return f" {u}"


def facts_text(t: tenancy.Tenant, uid: str | None = None, period: str | None = None) -> str:
    """facts() as plain lines for a prompt; the figures are written exactly as the dashboards show them."""
    f = facts(t, uid, period)
    w = f.get("windows") or {}
    lines = [f"{f['organisation']} — {f['period']}"
             + ((f", {w.get('cur_end')} compared with {w.get('prev_end')}" if f.get("snapshot") else
                 f", {w.get('cur_start')} – {w.get('cur_end')} compared with {w.get('prev_start')} – {w.get('prev_end')}")
                if w.get("cur_end") else "")]
    for d in f["dashboards"]:
        lines.append(f"{d['title']}: " + "; ".join(d["badges"] + d["headline"]))
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------- storage


def add_tenant_column(conn: psycopg.Connection, table: str, user_column: str | None = None) -> None:
    """Give an existing table a tenant_id; rows written before it get their writer's organisation (else the
    reference organisation, which was the only one using these tools)."""
    conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tenant_id text")
    missing = conn.execute(f"SELECT count(*) FROM {table} WHERE tenant_id IS NULL").fetchone()
    if not missing or not list(missing.values() if isinstance(missing, dict) else missing)[0]:
        return
    if user_column:
        users = [r[0] if not isinstance(r, dict) else r[user_column] for r in conn.execute(
            f"SELECT DISTINCT {user_column} FROM {table} WHERE tenant_id IS NULL AND {user_column} IS NOT NULL").fetchall()]
        for u in users:
            tid = tenant_id_of_user(str(u))
            if tid:
                conn.execute(f"UPDATE {table} SET tenant_id=%s WHERE tenant_id IS NULL AND {user_column}=%s", (tid, u))
    conn.execute(f"UPDATE {table} SET tenant_id=%s WHERE tenant_id IS NULL", (tenancy.REFERENCE_TENANT,))
