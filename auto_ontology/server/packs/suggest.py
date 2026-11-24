"""Dashboard suggestions for one person (the "What should it show?" dialog): an AI step that reads the person's
business function, their tasks, their recent questions, the organisation's modules and profile and the dashboards
they already have, and proposes three dashboards to compose (prompts/dashboard_suggestions.md).

Suggestions are stored per person; Refresh runs the step again in the background and the dialog picks up the new
ones when they are ready. No figures are written: a suggestion is a description the composer turns into tiles."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from . import dashboards as D
from . import library

router = APIRouter()
PROMPT = Path(__file__).parent / "prompts" / "dashboard_suggestions.md"
DDL = """
CREATE TABLE IF NOT EXISTS pack_dashboard_suggestion (
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    payload jsonb,
    status text NOT NULL DEFAULT 'ready',
    error text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);
"""
_ready = False
_running: set[str] = set()
_lock = threading.Lock()


def _conn() -> psycopg.Connection:
    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    global _ready
    if not _ready:
        with _conn() as c:
            c.execute(DDL)
        _ready = True


def _rows(db: str, sql: str, params: tuple) -> list[dict[str, Any]]:
    try:
        with psycopg.connect(tenancy._dsn(db), row_factory=dict_row) as c:
            return c.execute(sql, params).fetchall()
    except Exception:  # noqa: BLE001 — a source that is not there counts as empty
        return []


def context(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    """What the suggestion step reads about the person and the organisation."""
    from . import admin, custom  # noqa: PLC0415

    cat = D.modules_catalog()
    fns = {f["id"]: f["label"] for f in cat["functions"]}
    mods = [m for m in cat["modules"] if m["id"] in (tenant.modules or ())]
    questions = [r["question"] for r in _rows(os.environ.get("POSTGRES_DATABASE", "auto_ontology"),
                 "SELECT question FROM frontend.conversation_analytics WHERE user_id=%s AND question IS NOT NULL "
                 "ORDER BY question_timestamp DESC LIMIT 15", (uid,))]
    tasks = [f"{r['title']} ({r['status']})" for r in _rows("ecl_narrator",
             "SELECT title, status FROM agent_task WHERE tenant_id=%s AND (assignee=%s OR created_by=%s) ORDER BY updated_at DESC LIMIT 10",
             (tenant.tenant_id, uid, uid))]
    pack = D.pack_for(tenant)
    have = [d["title"] for d in D.visible_dashboards(tenant, pack, uid)]
    try:
        have += [d["title"] for d in custom.list_mine(tenant, uid)["dashboards"]]
    except Exception:  # noqa: BLE001
        pass
    return {
        "organisation": f"{tenant.display_name}: {tenant.domain_brief}",
        "profile": tenant.profile or {},
        "modules": [f"{m['title']}: {m['description']}" for m in mods],
        "functions": [fns.get(f, f) for f in admin.person_functions(tenant.tenant_id, uid)] or ["not set"],
        "tasks": tasks, "questions": questions, "existing_dashboards": have,
    }


class Suggestion(BaseModel):
    title: str = Field(description="At most 7 words")
    prompt: str = Field(description="The description to compose it, one sentence, at most 25 words")
    why: str = Field(description="One short line: what in the person's function, tasks or questions it follows from")


class Suggestions(BaseModel):
    items: list[Suggestion] = Field(description="Exactly 3 suggestions")


def generate(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    from langchain_core.messages import HumanMessage, SystemMessage  # noqa: PLC0415

    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    ctx = context(tenant, uid)
    out = invoke_with_structured_output(get_llm_client(max_tokens=1200), [
        SystemMessage(content=library.prompt_text(tenant.tenant_id, "platform/dashboard_suggestions", PROMPT.read_text())),
        HumanMessage(content=json.dumps(ctx, ensure_ascii=False, indent=1)),
    ], Suggestions)
    if out is None or not out.items:
        raise RuntimeError("The model gave no suggestions")
    return {"items": [i.model_dump() for i in out.items[:3]],
            "based_on": {k: len(v) if isinstance(v, list) else v for k, v in ctx.items() if k in ("tasks", "questions")} |
                        {"functions": ctx["functions"]}}


def _run(tenant: tenancy.Tenant, uid: str) -> None:
    key = f"{tenant.tenant_id}|{uid}"
    try:
        from auto_ontology.server import ai_budget  # noqa: PLC0415

        with ai_budget.for_tenant(tenant.tenant_id, "suggestions"):
            payload = generate(tenant, uid)
        with _conn() as c:
            c.execute("UPDATE pack_dashboard_suggestion SET payload=%s, status='ready', error=NULL, updated_at=now() "
                      "WHERE tenant_id=%s AND user_id=%s", (json.dumps(payload), tenant.tenant_id, uid))
    except Exception as exc:  # noqa: BLE001 — the earlier suggestions stay
        with _conn() as c:
            c.execute("UPDATE pack_dashboard_suggestion SET status='ready', error=%s, updated_at=now() WHERE tenant_id=%s AND user_id=%s",
                      (str(exc)[:200], tenant.tenant_id, uid))
    finally:
        with _lock:
            _running.discard(key)


def people_with_suggestions(tenant_id: str) -> list[str]:
    """Everyone in the organisation who has dashboard suggestions (the AI refresh writes theirs again)."""
    _ensure()
    with _conn() as c:
        return [r["user_id"] for r in c.execute("SELECT user_id FROM pack_dashboard_suggestion WHERE tenant_id=%s", (tenant_id,)).fetchall()]


def start(tenant: tenancy.Tenant, uid: str) -> None:
    """Run the suggestion step in the background (once at a time per person)."""
    _ensure()
    key = f"{tenant.tenant_id}|{uid}"
    with _lock:
        if key in _running:
            return
        _running.add(key)
    with _conn() as c:
        c.execute("INSERT INTO pack_dashboard_suggestion (tenant_id, user_id, status) VALUES (%s,%s,'running') "
                  "ON CONFLICT (tenant_id, user_id) DO UPDATE SET status='running', error=NULL", (tenant.tenant_id, uid))
    threading.Thread(target=_run, args=(tenant, uid), daemon=True).start()


def read(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    if not library.tool_setting(tenant.tenant_id, "dashboard_suggestions")["enabled"]:
        return {"items": [], "status": "off", "updated_at": None}
    _ensure()
    with _conn() as c:
        r = c.execute("SELECT payload, status, error, updated_at FROM pack_dashboard_suggestion WHERE tenant_id=%s AND user_id=%s",
                      (tenant.tenant_id, uid)).fetchone()
    if r is None:
        start(tenant, uid)
        return {"items": [], "status": "running", "updated_at": None}
    return {**(r["payload"] or {"items": []}), "status": r["status"], "error": r["error"],
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None}


@router.get("/packs/dashboard-suggestions")
async def get_suggestions(request: Request) -> dict[str, Any]:
    """Three dashboards to compose, suggested for this person (made in the background the first time)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(read, tenant, uid)


@router.post("/packs/dashboard-suggestions/refresh", status_code=202)
async def refresh_suggestions(request: Request) -> dict[str, Any]:
    """Run the suggestion step again in the background; read the result with GET when status is ready."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    await run_in_threadpool(library.require_tool, tenant.tenant_id, "dashboard_suggestions")
    await run_in_threadpool(start, tenant, uid)
    return {"status": "running"}
