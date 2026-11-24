"""Versions of the configuration a person changes (owner, 20 Nov 2026: "in edits I want a git version — versioning for
agents, tools and skills").

Every save of an agent's settings, a skill or a tool is kept as a version of its subject (``agent:<id>``,
``skill:<id>``, ``tool:<id>``): a number per subject, a short hash over the change (like a commit id), who made it,
when, the reason they gave and, field by field, the value before and after. Nothing is overwritten: the history is
append-only and per organisation.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from starlette.concurrency import run_in_threadpool

from auto_ontology.server import tenancy

logger = logging.getLogger(__name__)
router = APIRouter()

DDL = """
CREATE TABLE IF NOT EXISTS config_version (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, subject text NOT NULL, version int NOT NULL,
    sha text NOT NULL, parent_sha text, changes jsonb NOT NULL, by_user text NOT NULL, reason text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(), UNIQUE (tenant_id, subject, version));
CREATE INDEX IF NOT EXISTS config_version_subject ON config_version (tenant_id, subject, version DESC);
"""
_ready = False


def _conn() -> psycopg.Connection:
    global _ready
    c = psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row, autocommit=True)  # noqa: SLF001
    if not _ready:
        c.execute(DDL)
        _ready = True
    return c


def record(tenant_id: str, subject: str, changes: dict[str, dict[str, Any]], actor: str, reason: str) -> dict[str, Any] | None:
    """Keep one version of *subject*: ``changes`` is ``{field: {"before": …, "after": …}}``. Fields that did not
    change are left out; nothing changed, no version. Never fails the save it records."""
    changes = {k: v for k, v in changes.items() if v.get("before") != v.get("after")}
    if not changes:
        return None
    try:
        with _conn() as c, c.transaction():
            c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{tenant_id}:{subject}",))
            last = c.execute("SELECT version, sha FROM config_version WHERE tenant_id=%s AND subject=%s "
                             "ORDER BY version DESC LIMIT 1", (tenant_id, subject)).fetchone()
            version = (last["version"] if last else 0) + 1
            parent = last["sha"] if last else None
            body = json.dumps({"subject": subject, "parent": parent, "changes": changes, "by": actor, "reason": reason},
                              sort_keys=True, default=str)
            sha = hashlib.sha1(body.encode()).hexdigest()[:7]  # noqa: S324 — an id like a commit's, not security
            return c.execute(
                "INSERT INTO config_version (tenant_id, subject, version, sha, parent_sha, changes, by_user, reason) "
                "VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s) RETURNING version, sha, at",
                (tenant_id, subject, version, sha, parent, json.dumps(changes, default=str), actor, reason or ""),
            ).fetchone()
    except Exception:  # noqa: BLE001 — the history is kept beside the save, never instead of it
        logger.warning("version of %s not kept", subject, exc_info=True)
        return None


def history(tenant_id: str, subject: str, limit: int = 50) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT version, sha, parent_sha, changes, by_user, reason, at FROM config_version "
            "WHERE tenant_id=%s AND subject=%s ORDER BY version DESC LIMIT %s",
            (tenant_id, subject, max(1, min(limit, 200))),
        ).fetchall()
    names = _names(tenant_id, {r["by_user"] for r in rows})
    return [{**r, "at": r["at"].isoformat(), "by_name": names.get(r["by_user"], r["by_user"])} for r in rows]


def _names(tenant_id: str, ids: set[str]) -> dict[str, str]:
    """The people's names as Work knows them (work/items.people); the id stands in when a name is unknown."""
    try:
        from auto_ontology.server.work import items  # noqa: PLC0415

        people = items.people(tenant_id)
        return {i: str((people.get(i) or {}).get("name") or i) for i in ids}
    except Exception:  # noqa: BLE001 — the id stands in for the name
        return {}


@router.get("/admin/versions")
async def versions(subject: str, request: Request, limit: int = 50) -> dict[str, Any]:
    """The versions of one agent, skill or tool of your organisation, newest first (administrators)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not await run_in_threadpool(tenancy.is_org_admin, uid, tenant.tenant_id):
        raise HTTPException(403, "Administrators of this organisation only.")
    if subject.split(":", 1)[0] not in ("agent", "skill", "tool"):
        raise HTTPException(422, "A subject is agent:<id>, skill:<id> or tool:<id>.")
    return {"subject": subject, "versions": await run_in_threadpool(history, tenant.tenant_id, subject, limit)}
