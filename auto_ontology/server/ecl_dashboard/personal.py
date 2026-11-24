"""Personalisation for ECL Narrator: one agent, its settings and skills, who you are, what it remembers.

The agent (one per user): a name, a look (a 3D figure or an uploaded image) and custom instructions.
Its settings (the reader's choices; P0/P1 from the backlog):
  tone (business, friendly, formal, direct) · length (short, normal, extended) · detail (executive,
  professional, expert) · stance (descriptive, advisory) · prefer tables · summary on top (always,
  optional, never) · favourite chart (automatic, bar, line, area, pie, table) · default period (7, 30,
  90 days, YTD — the data is month-end, so 7 and 30 days read the last month and 90 days the last three)
  · display currency (pegged Gulf currencies at their official peg; others at a rate an administrator
  set) · risk thresholds (the organisation's policy or the reader's own) · research depth (quick,
  standard, extended) · web search (allowed or limited).
Its skills: a library of instructions (built-in AI Insights, PowerPoint report, canvas writing, chat
answers; plus the reader's own, uploaded as SKILL.md). Each applies to chat, insights, report or canvas
and can be edited, switched off, reset or deleted.

Memory (MEM-01..05):
  - personal memories belong to one user (`memory_personal`); business memories belong to one
    organisation (`memory_business.tenant_id`), apply to everyone in it and nobody outside it, and only
    an administrator of that organisation writes them. A business memory without a tenant is never
    read (fail closed). The risk policy is one row per organisation (`risk_policy.tenant_id`); an
    organisation without its own row reads the default thresholds;
  - a memory has a kind, an optional value (a chart memory's type), where it applies, and can be
    edited, switched off or deleted;
  - learning: a message with a preference cue is read by the model, which proposes memories; the
    reader's learn mode decides: off, suggest (each waits for a yes), or automatic (sensitive ones
    still wait for a yes when that setting is on).
The engine is plain Postgres plus one model call per learning step: a reader holds tens of
preferences, so every active one is simply applied — no vector search is needed at this size.

Identity comes from the private Next.js hop: `x-auto-ontology-user-id`, and `x-ecl-admin: 1` when
the route handler checked the caller's role. Neither is trusted from a browser (FastAPI is not public).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import store

router = APIRouter()
_lock = threading.Lock()
_ready = False

SCOPES = ("personal", "business")
KINDS = ("chart", "format", "focus", "about", "other")
TARGETS = ("chat", "visuals", "insights", "reports")
SKILL_TARGETS = ("chat", "insights", "report", "canvas")
CHARTS = ("bar", "line", "area", "pie", "donut", "table")
DEFAULT_AGENT = {"name": "Noor", "look": None, "instructions": ""}
CHIEF_OF_STAFF = "Chief of Staff"

# ---------------------------------------------------------------- settings

SETTINGS: dict[str, dict[str, Any]] = {
    "tone": {"default": "business", "options": ["business", "friendly", "formal", "direct"], "priority": "P0"},
    "length": {"default": "normal", "options": ["short", "normal", "extended"], "priority": "P0"},
    "detail": {"default": "professional", "options": ["executive", "professional", "expert"], "priority": "P0"},
    "stance": {"default": "advisory", "options": ["descriptive", "advisory"], "priority": "P1"},
    "prefer_tables": {"default": False, "options": [True, False], "priority": "P1"},
    "summary_top": {"default": "optional", "options": ["always", "optional", "never"], "priority": "P0"},
    "chart": {"default": "auto", "options": ["auto", "bar", "line", "area", "pie", "table"], "priority": "P0"},
    "period": {"default": "90d", "options": ["7d", "30d", "90d", "ytd"], "priority": "P0"},
    "currency": {"default": "USD", "options": ["USD", "EUR", "AED", "SAR", "QAR", "KWD", "BHD", "OMR", "EGP", "MAD", "JOD"], "priority": "P0"},
    "risk_policy": {"default": "organisation", "options": ["organisation", "personal"], "priority": "P1"},
    "research": {"default": "standard", "options": ["quick", "standard", "extended"], "priority": "P1"},
    "web_search": {"default": "limited", "options": ["allowed", "limited"], "priority": "P1"},
    # how the agent sounds in voice mode: its dialect and voice follow its figure unless chosen here
    "dialect": {"default": "auto", "options": ["auto", "msa", "ae", "sa", "qa", "kw", "eg", "levant", "ma"], "priority": "P1"},
    "voice_gender": {"default": "auto", "options": ["auto", "male", "female"], "priority": "P1"},
    # the PowerPoint report: made by an AI agent with SlidePoise (on the host), or the quick built-in template
    "slide_maker": {"default": "slidepoise", "options": ["slidepoise", "template"], "priority": "P1"},
    "slide_agent": {"default": "codex", "options": ["codex", "claude"], "priority": "P1"},
    "slide_images": {"default": "agent", "options": ["agent", "openai", "gemini"], "priority": "P1"},
    # what the agent may do when it carries out a task for the reader (Tasks)
    "tool_sql": {"default": True, "options": [True, False], "priority": "P0"},
    "tool_plugins": {"default": False, "options": [True, False], "priority": "P1"},
    "tool_email": {"default": True, "options": [True, False], "priority": "P1"},
    "tool_reports": {"default": True, "options": [True, False], "priority": "P0"},
    "tool_canvas": {"default": True, "options": [True, False], "priority": "P1"},
}
TOOLS = {
    "sql": "Run read-only SQL queries on your organisation's data",
    "web": "Search the web",
    "plugins": "Read from connected plugins (SharePoint, Outlook, Gmail)",
    "email": "Prepare email drafts (never sent by the agent)",
    "reports": "Generate reports (PowerPoint, Word, Excel)",
    "canvas": "Write pages in your spaces",
}
PERIOD_TO_DASHBOARD = {"7d": "mom", "30d": "mom", "90d": "3m", "ytd": "ytd"}
PERIOD_LABEL = {"7d": "the last month (the data is month-end, so 7 days reads the latest month)", "30d": "the last month",
                "90d": "the last three months", "ytd": "year to date"}

VOICE = {
    "tone": {"business": "Businesslike: clear and to the point.", "friendly": "Friendly and warm, still professional.",
             "formal": "Formal register; no contractions.", "direct": "Direct: no preamble, no hedging."},
    "length": {"short": "Keep it short: at most three sentences or three bullets.", "normal": "A short paragraph.",
               "extended": "Explain fully: the figure, its drivers and what it means."},
    "detail": {"executive": "Executive level: the conclusion and its business meaning, no technical terms.",
               "professional": "Professional level: the key figures and their drivers.",
               "expert": "Expert level: method and IFRS 9 terms (stage, PD, LGD, EAD) where they matter."},
    "stance": {"descriptive": "Describe what the data shows; give no opinions or recommendations.",
               "advisory": "Where the data supports it, end with one concrete recommendation."},
    "summary_top": {"always": "Start with a one-line summary.", "optional": "", "never": "Do not add a summary line."},
    "research": {"quick": "Answer with the most direct query; no cross-checks.", "standard": "",
                 "extended": "Where it matters, cross-check the figure with a second breakdown and name the main drivers."},
}

# official pegs (per USD); the others need a rate an administrator sets, with its date and source
PEGS = {
    "AED": (3.6725, "official peg, Central Bank of the UAE"), "SAR": (3.75, "official peg, Saudi Central Bank"),
    "QAR": (3.64, "official peg, Qatar Central Bank"), "BHD": (0.376, "official peg, Central Bank of Bahrain"),
    "OMR": (0.3845, "official peg, Central Bank of Oman"), "JOD": (0.709, "official peg, Central Bank of Jordan"),
}
SYMBOLS = {"USD": "$", "EUR": "€"}

ORG_THRESHOLDS = {"stage3_critical": 0.08, "stage3_high": 0.05, "stage3_medium": 0.02, "growth_weak": 0.25, "growth_watch": 0.10}

# ---------------------------------------------------------------- built-in skills

BUILTIN_SKILLS: dict[str, dict[str, Any]] = {
    "insights": {
        "name": "AI Insights", "applies_to": ["insights"],
        "description": "How the AI Insights on the dashboard tiles are written.",
        "body": (
            "Audience: the CRO and the credit committee.\n"
            "- Lead with the single most important change and why it matters.\n"
            "- Name the driver (stage migration, PD, exposure growth, a concentration) and where it sits.\n"
            "- At most three findings, most severe first.\n"
            "- At most three recommendations, each with an owner and a concrete action.\n"
            "- Plain business language; explain an IFRS 9 term only when the reader needs it."),
    },
    "report": {
        "name": "PowerPoint report", "applies_to": ["report"],
        "description": "How the PowerPoint report and report syntheses are written.",
        "body": (
            "Audience: the board risk committee; the deck is read without a presenter.\n"
            "- One message per slide, written as the slide title: a full sentence with its figure.\n"
            "- Executive summary first: the headline and three bullets.\n"
            "- Every chart gets one takeaway line; at most three bullets per slide.\n"
            "- Recommendations name the owner, the action and the timing.\n"
            "- Close with the sources and the method."),
    },
    "canvas": {
        "name": "Canvas writing", "applies_to": ["canvas"],
        "description": "How the agent rewrites, answers and writes in canvas pages.",
        "body": (
            "- Keep the author's meaning and structure; change only what is asked.\n"
            "- Quote figures exactly as the page and its saved answers give them.\n"
            "- When asked a question, answer in the thread in two or three sentences and point to the part of the page it comes from."),
    },
}
DEFAULT_SKILLS = {k: v["body"] for k, v in BUILTIN_SKILLS.items()}  # kept for callers of the first version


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
            CREATE TABLE IF NOT EXISTS profile (
                user_id text PRIMARY KEY,
                about text NOT NULL DEFAULT '',
                renderer text NOT NULL DEFAULT 'openui',
                learn_mode text NOT NULL DEFAULT 'suggest',
                sensitive_confirm boolean NOT NULL DEFAULT true,
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            ALTER TABLE profile ADD COLUMN IF NOT EXISTS settings jsonb NOT NULL DEFAULT '{}';
            ALTER TABLE profile ADD COLUMN IF NOT EXISTS thresholds jsonb;
            CREATE TABLE IF NOT EXISTS dot (
                user_id text NOT NULL,
                role text NOT NULL,
                name text NOT NULL,
                look jsonb,
                personality text NOT NULL DEFAULT 'analyst',
                instructions text NOT NULL DEFAULT '',
                skill text,
                memory_allowed boolean NOT NULL DEFAULT true,
                updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (user_id, role)
            );
            CREATE TABLE IF NOT EXISTS agent_skill (
                id bigserial PRIMARY KEY,
                user_id text NOT NULL,
                builtin_key text,
                name text NOT NULL,
                description text NOT NULL DEFAULT '',
                body text NOT NULL,
                applies_to text[] NOT NULL DEFAULT '{chat}',
                enabled boolean NOT NULL DEFAULT true,
                source text NOT NULL DEFAULT 'uploaded',
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE UNIQUE INDEX IF NOT EXISTS agent_skill_builtin ON agent_skill (user_id, builtin_key) WHERE builtin_key IS NOT NULL;
            CREATE TABLE IF NOT EXISTS fx_rate (
                currency text PRIMARY KEY,
                rate numeric NOT NULL,
                source text NOT NULL,
                as_of date,
                set_by text NOT NULL DEFAULT 'peg',
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            -- a rate an administrator set for a currency without an official peg, per organisation (pegs stay in fx_rate)
            CREATE TABLE IF NOT EXISTS fx_rate_org (
                tenant_id text NOT NULL,
                currency text NOT NULL,
                rate numeric NOT NULL,
                source text NOT NULL,
                as_of date,
                set_by text NOT NULL,
                updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (tenant_id, currency)
            );
            CREATE TABLE IF NOT EXISTS risk_policy (
                id int PRIMARY KEY DEFAULT 1,
                thresholds jsonb NOT NULL,
                updated_by text NOT NULL DEFAULT '',
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS memory_personal (
                id bigserial PRIMARY KEY,
                user_id text NOT NULL,
                text text NOT NULL,
                kind text NOT NULL DEFAULT 'other',
                value text NOT NULL DEFAULT '',
                applies_to text[] NOT NULL DEFAULT '{chat,visuals,insights,reports}',
                enabled boolean NOT NULL DEFAULT true,
                status text NOT NULL DEFAULT 'active',
                source text NOT NULL DEFAULT 'manual',
                sensitive boolean NOT NULL DEFAULT false,
                applied_count int NOT NULL DEFAULT 0,
                last_applied_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS memory_personal_user ON memory_personal (user_id, status);
            CREATE TABLE IF NOT EXISTS memory_business (
                id bigserial PRIMARY KEY,
                text text NOT NULL,
                kind text NOT NULL DEFAULT 'other',
                value text NOT NULL DEFAULT '',
                applies_to text[] NOT NULL DEFAULT '{chat,visuals,insights,reports}',
                enabled boolean NOT NULL DEFAULT true,
                status text NOT NULL DEFAULT 'active',
                source text NOT NULL DEFAULT 'manual',
                created_by text NOT NULL DEFAULT '',
                applied_count int NOT NULL DEFAULT 0,
                last_applied_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            ALTER TABLE chat_page ADD COLUMN IF NOT EXISTS applied jsonb;
            -- tenancy (additive): business memories and the risk policy belong to one organisation
            ALTER TABLE memory_business ADD COLUMN IF NOT EXISTS tenant_id text;
            CREATE INDEX IF NOT EXISTS memory_business_tenant ON memory_business (tenant_id, status);
            ALTER TABLE risk_policy ADD COLUMN IF NOT EXISTS tenant_id text;
            CREATE UNIQUE INDEX IF NOT EXISTS risk_policy_tenant ON risk_policy (tenant_id) WHERE tenant_id IS NOT NULL;
            CREATE TABLE IF NOT EXISTS personal_migration (
                name text PRIMARY KEY,
                result jsonb NOT NULL DEFAULT '{}',
                done_at timestamptz NOT NULL DEFAULT now()
            );
        """)
        for ccy, (rate, source) in PEGS.items():
            store._q("INSERT INTO fx_rate (currency, rate, source, set_by) VALUES (%s,%s,%s,'peg') ON CONFLICT (currency) DO NOTHING",
                     (ccy, rate, source))
        # no global risk-policy row any more: an organisation without its own row reads ORG_THRESHOLDS
        _backfill_tenants()
        _backfill_fx()
        _ready = True


# ---------------------------------------------------------------- tenancy

BACKFILL = "tenant_backfill_v1"


def _user_tenants(user_ids: list[str]) -> dict[str, str]:
    """user id -> tenant id, read-only from the platform store's user_tenant (unassigned users are absent)."""
    ids = sorted({u for u in user_ids if u})
    if not ids:
        return {}
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server import tenancy  # noqa: PLC0415

    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:  # noqa: SLF001 — read-only lookup
        c.read_only = True
        rows = c.execute("SELECT user_id, tenant_id FROM user_tenant WHERE user_id = ANY(%s)", (ids,)).fetchall()
    return {r["user_id"]: r["tenant_id"] for r in rows}


def backfill_plan() -> dict[str, Any]:
    """What the one-time backfill assigns (read-only): legacy business memories and the legacy risk policy go to the
    organisation of the person who wrote them, where that resolves; the rest keep no tenant and are never shown."""
    mems = store._q("SELECT id, created_by FROM memory_business WHERE tenant_id IS NULL ORDER BY id") or []
    pols = store._q("SELECT id, updated_by FROM risk_policy WHERE tenant_id IS NULL ORDER BY id") or []
    who = _user_tenants([m["created_by"] for m in mems] + [p["updated_by"] for p in pols])
    plan: dict[str, Any] = {"memories": {}, "memories_unassigned": [], "policies": {}, "policies_unassigned": []}
    for m in mems:
        tid = who.get(m["created_by"])
        if tid:
            plan["memories"].setdefault(tid, []).append(m["id"])
        else:
            plan["memories_unassigned"].append(m["id"])
    taken = {r["tenant_id"] for r in (store._q("SELECT tenant_id FROM risk_policy WHERE tenant_id IS NOT NULL") or [])}
    for p in pols:
        tid = who.get(p["updated_by"])
        if tid and tid not in taken and tid not in plan["policies"]:
            plan["policies"][tid] = p["id"]
        else:
            plan["policies_unassigned"].append(p["id"])
    return plan


def _backfill_tenants() -> None:
    """Run the backfill once (recorded in personal_migration). Rows are only labelled, never deleted."""
    if store._q("SELECT 1 FROM personal_migration WHERE name=%s", (BACKFILL,), one=True):
        return
    try:
        plan = backfill_plan()
    except Exception:  # noqa: BLE001 — the platform store is unreachable: try again on the next start
        return
    for tid, ids in plan["memories"].items():
        store._q("UPDATE memory_business SET tenant_id=%s WHERE tenant_id IS NULL AND id = ANY(%s)", (tid, ids))
    for tid, pid in plan["policies"].items():
        store._q("UPDATE risk_policy SET tenant_id=%s WHERE tenant_id IS NULL AND id=%s", (tid, pid))
    result = {"memories": {k: len(v) for k, v in plan["memories"].items()},
              "memories_unassigned": len(plan["memories_unassigned"]),
              "policies": plan["policies"], "policies_unassigned": len(plan["policies_unassigned"])}
    store._q("INSERT INTO personal_migration (name, result) VALUES (%s,%s) ON CONFLICT (name) DO NOTHING",
             (BACKFILL, json.dumps(result)))


def tenant_of(user_id: str | None, tenant_id: str | None = None) -> str | None:
    """The organisation whose business memories and policy apply: the one given (the caller resolved it from the
    request), else the user's own (server side, from user_tenant), else None — and None reads no business data."""
    if tenant_id:
        return str(tenant_id)
    if not user_id:
        return None
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        t = tenancy.for_user(user_id)
        return t.tenant_id if t else None
    except Exception:  # noqa: BLE001 — unresolved: fail closed
        return None


def _request_tenant(request: Request, required: bool) -> str | None:
    """The caller's organisation for a route (tenancy.require); None when not required and unassigned."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    try:
        return tenancy.require(request).tenant_id
    except HTTPException:
        if required:
            raise
        return None


def org_thresholds(tenant_id: str | None) -> dict[str, Any]:
    """The organisation's risk policy, or the defaults when it has none (or no organisation is known)."""
    _ensure()
    row = store._q("SELECT thresholds FROM risk_policy WHERE tenant_id=%s", (tenant_id,), one=True) if tenant_id else None
    return dict(row["thresholds"]) if row else dict(ORG_THRESHOLDS)


def _profile(user_id: str | None) -> dict[str, Any]:
    _ensure()
    row = store._q("SELECT * FROM profile WHERE user_id=%s", (user_id,), one=True) if user_id else None
    return row or {"user_id": user_id, "about": "", "renderer": "openui", "learn_mode": "suggest", "sensitive_confirm": True,
                   "settings": {}, "thresholds": None}


def settings(user_id: str | None) -> dict[str, Any]:
    """The reader's settings, every key present (defaults filled in)."""
    mine = _profile(user_id).get("settings") or {}
    return {k: (mine[k] if k in mine and mine[k] in spec["options"] else spec["default"]) for k, spec in SETTINGS.items()}


def agent(user_id: str | None) -> dict[str, Any]:
    """The reader's one agent: {name, look, instructions, memory_allowed}."""
    _ensure()
    row = store._q("SELECT name, look, instructions, memory_allowed FROM dot WHERE user_id=%s AND role='chat'", (user_id,), one=True) \
        if user_id else None
    # an agent the reader has not named takes their organisation's persona (Noor for the bank, Rayan for Azirra)
    base = dict(DEFAULT_AGENT)
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        t = tenancy.for_user(user_id) if user_id else None
        if t and t.persona_name:
            base["name"] = t.persona_name
    except Exception:  # noqa: BLE001 — the default name holds
        pass
    # owner, 13 Nov 2026: the chat agent is everyone's Chief of Staff (its look and instructions stay personal)
    return {**base, "memory_allowed": True, **(row or {}), "name": CHIEF_OF_STAFF}


FX_BACKFILL = "fx_rate_per_tenant_v1"


def _backfill_fx() -> None:
    """Once: rates an administrator set in the old shared table move to that administrator's organisation (an
    unassigned author's rate stays where it is and is no longer read); official pegs stay shared."""
    if store._q("SELECT 1 FROM personal_migration WHERE name=%s", (FX_BACKFILL,), one=True):
        return
    from auto_ontology.server import tenancy  # noqa: PLC0415

    moved = 0
    for r in store._q("SELECT currency, rate, source, as_of, set_by FROM fx_rate WHERE set_by <> 'peg'") or []:
        t = tenancy.for_user(r["set_by"])
        if t is None:
            continue
        store._q("INSERT INTO fx_rate_org (tenant_id, currency, rate, source, as_of, set_by) VALUES (%s,%s,%s,%s,%s,%s) "
                 "ON CONFLICT (tenant_id, currency) DO NOTHING",
                 (t.tenant_id, r["currency"], r["rate"], r["source"], r["as_of"], r["set_by"]))
        moved += 1
    store._q("INSERT INTO personal_migration (name, result) VALUES (%s,%s) ON CONFLICT (name) DO NOTHING",
             (FX_BACKFILL, json.dumps({"moved": moved})))


def _user_tenant_id(user_id: str | None) -> str | None:
    if not user_id:
        return None
    from auto_ontology.server import tenancy  # noqa: PLC0415

    t = tenancy.for_user(user_id)
    return t.tenant_id if t else None


def fx_row(ccy: str, tenant_id: str | None) -> dict[str, Any] | None:
    """The rate that applies to an organisation: its own administrator's rate, else the official peg."""
    if tenant_id:
        row = store._q("SELECT currency, rate, source, as_of, set_by FROM fx_rate_org WHERE tenant_id=%s AND currency=%s",
                       (tenant_id, ccy), one=True)
        if row:
            return row
    return store._q("SELECT currency, rate, source, as_of, set_by FROM fx_rate WHERE currency=%s AND set_by='peg'",
                    (ccy,), one=True)


def fx_rates(tenant_id: str | None) -> list[dict[str, Any]]:
    """Every rate an organisation sees: the official pegs plus its own."""
    pegs = store._q("SELECT currency, rate, source, as_of, set_by FROM fx_rate WHERE set_by='peg'") or []
    own = store._q("SELECT currency, rate, source, as_of, set_by FROM fx_rate_org WHERE tenant_id=%s",
                   (tenant_id,)) if tenant_id else []
    by = {r["currency"]: r for r in pegs}
    by.update({r["currency"]: r for r in own or []})
    return [by[k] for k in sorted(by)]


def currency(user_id: str | None) -> dict[str, Any]:
    """The display currency: {currency, rate (per USD), symbol, source}; USD when no rate is known."""
    ccy = settings(user_id)["currency"]
    if ccy != "USD":
        row = fx_row(ccy, _user_tenant_id(user_id))
        if row:
            src = row["source"] + (f", {row['as_of'].isoformat()}" if row.get("as_of") else "")
            return {"currency": ccy, "rate": float(row["rate"]), "symbol": SYMBOLS.get(ccy, f"{ccy} "), "source": src}
    return {"currency": "USD", "rate": 1.0, "symbol": "$", "source": "Data currency"}


def thresholds(user_id: str | None, tenant_id: str | None = None) -> dict[str, Any]:
    """The risk thresholds that apply to this reader: their own (when they chose personal) or their organisation's
    policy."""
    _ensure()
    org = org_thresholds(tenant_of(user_id, tenant_id))
    if settings(user_id)["risk_policy"] == "personal":
        mine = _profile(user_id).get("thresholds") or {}
        return {**org, **{k: v for k, v in mine.items() if k in ORG_THRESHOLDS}, "source": "your own thresholds"}
    return {**org, "source": "organisation policy"}


def dashboard_period(user_id: str | None) -> str:
    return PERIOD_TO_DASHBOARD[settings(user_id)["period"]]


def web_search_allowed(user_id: str | None) -> bool:
    return settings(user_id)["web_search"] == "allowed"


def tool_permissions(user_id: str | None) -> dict[str, bool]:
    """Which tools the agent may use for this reader's tasks (Personalization → the agent's tools)."""
    s = settings(user_id)
    return {"sql": s["tool_sql"], "web": s["web_search"] == "allowed", "plugins": s["tool_plugins"],
            "email": s["tool_email"], "reports": s["tool_reports"], "canvas": s["tool_canvas"]}


def _active(user_id: str | None, target: str | None = None, tenant_id: str | None = None) -> list[dict[str, Any]]:
    """Active, switched-on memories: the reader's own first, then their organisation's (none when the organisation
    is not known)."""
    _ensure()
    mine = store._q("SELECT *, 'personal' AS scope FROM memory_personal WHERE user_id=%s AND status='active' AND enabled "
                    "ORDER BY updated_at DESC", (user_id,)) if user_id else []
    tid = tenant_of(user_id, tenant_id)
    org = store._q("SELECT *, 'business' AS scope FROM memory_business WHERE tenant_id=%s AND status='active' AND enabled "
                   "ORDER BY updated_at DESC", (tid,)) if tid else []
    rows = list(mine or []) + list(org or [])
    return [r for r in rows if target is None or target in (r.get("applies_to") or [])]


def mark_applied(scope: str, ids: list[int], tenant_id: str | None = None) -> None:
    if not ids or scope not in SCOPES:
        return
    if scope == "business" and tenant_id:
        store._q("UPDATE memory_business SET applied_count = applied_count + 1, last_applied_at = now() "
                 "WHERE id = ANY(%s) AND tenant_id=%s", (ids, tenant_id))
        return
    store._q(f"UPDATE memory_{scope} SET applied_count = applied_count + 1, last_applied_at = now() WHERE id = ANY(%s)", (ids,))


def skills(user_id: str | None) -> list[dict[str, Any]]:
    """The reader's skill library: the built-ins (or their edited version) and their own skills."""
    _ensure()
    rows = store._q("SELECT * FROM agent_skill WHERE user_id=%s ORDER BY id", (user_id,)) if user_id else []
    by_key = {r["builtin_key"]: r for r in rows if r["builtin_key"]}
    out = []
    for key, b in BUILTIN_SKILLS.items():
        r = by_key.get(key)
        out.append({"id": f"builtin:{key}", "builtin_key": key, "name": b["name"], "description": b["description"],
                    "body": r["body"] if r else b["body"], "applies_to": list(r["applies_to"]) if r else b["applies_to"],
                    "enabled": r["enabled"] if r else True, "source": "edited" if r else "built-in", "default_body": b["body"]})
    out += [{"id": str(r["id"]), "builtin_key": None, "name": r["name"], "description": r["description"], "body": r["body"],
             "applies_to": list(r["applies_to"]), "enabled": r["enabled"], "source": r["source"], "default_body": None}
            for r in rows if not r["builtin_key"]]
    return out


# ---------------------------------------------------------------- what the other modules use


STANCE_STRUCTURED = {
    "descriptive": "Keep the actions to what to check or decide; give no opinions.",
    "advisory": "Make every action a concrete recommendation where the data supports it; the format sets how many.",
}


def _voice_lines(s: dict[str, Any], target: str) -> list[str]:
    lines = [VOICE["tone"][s["tone"]], VOICE["detail"][s["detail"]], VOICE["stance"][s["stance"]]]
    if target in ("insights", "report"):
        # the analysis and the deck have their own place for actions (a set number, each with an owner): the
        # chat's "end with one recommendation" would contradict it
        lines[2] = STANCE_STRUCTURED[s["stance"]]
    if target in ("chat", "canvas"):
        lines.append(VOICE["length"][s["length"]])
    lines += [VOICE["summary_top"][s["summary_top"]], VOICE["research"][s["research"]]]
    if s["prefer_tables"]:
        lines.append("Prefer a table over a chart when both fit.")
    if target == "canvas":
        lines.append(f"When the question names no period, use {PERIOD_LABEL[s['period']]}.")
    return [x for x in lines if x]


PERIOD_SQL = {
    "7d": "the previous month-end (the data is month-end, so 7 days reads the latest month)",
    "30d": "the previous month-end",
    "90d": "the month-end three months before the latest snapshot",
    "ytd": "31 December of the previous year",
}


def skill_text(user_id: str | None, name: Literal["report", "insights", "chat", "canvas"],
               tenant_id: str | None = None) -> str:
    """Everything the agent follows for one kind of work: its enabled skills for that work, the
    reader's settings, its instructions, who the reader is, and the memories it may use.

    Business memories come from *tenant_id* (the caller's organisation, from tenancy.require), else from the
    reader's own organisation; with neither, none are included."""
    s = settings(user_id)
    a = agent(user_id)
    target = name
    parts = []
    for sk in skills(user_id):
        if sk["enabled"] and target in sk["applies_to"]:
            parts.append(f"### Skill: {sk['name']}\n{sk['body'].strip()}")
    parts.append("Settings:\n" + "\n".join(f"- {x}" for x in _voice_lines(s, target)))
    if a["instructions"].strip():
        parts.append("The reader's instructions: " + a["instructions"].strip())
    about = _profile(user_id)["about"].strip()
    if about:
        parts.append("The reader: " + about)
    if name in ("insights", "report") and s["risk_policy"] == "personal":
        t = thresholds(user_id, tenant_id)
        parts.append("Risk thresholds (the reader's own): " + ", ".join(f"{k} {v}" for k, v in t.items() if k != "source"))
    if a["memory_allowed"]:
        tgt = {"report": "reports", "insights": "insights", "chat": "chat", "canvas": "chat"}[name]
        mems = [m["text"] for m in _active(user_id, tgt, tenant_id) if m["kind"] != "chart"]
        if mems:
            parts.append("Remembered preferences:\n" + "\n".join(f"- {t}" for t in mems[:20]))
    return "\n\n".join(parts)


def skill_hash(user_id: str | None, name: Literal["report", "insights", "chat", "canvas"],
               tenant_id: str | None = None) -> str:
    """'' while the agent writes with the defaults only (shared cache); else a short hash."""
    text = skill_text(user_id, name, tenant_id)
    if text == skill_text(None, name):
        return ""
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def chart_memory(user_id: str | None, role: str | None = None, tenant_id: str | None = None) -> dict[str, Any] | None:
    """The chart type that applies: a remembered one (the reader's own wins over the organisation's),
    else the favourite chart in the settings."""
    a = agent(user_id)
    if a["memory_allowed"]:
        for m in _active(user_id, "visuals", tenant_id):
            if m["kind"] == "chart" and m["value"] in CHARTS:
                return m
    fav = settings(user_id)["chart"]
    if fav != "auto":
        return {"scope": "setting", "id": 0, "value": fav, "text": f"Favourite chart: {fav}"}
    return None


def chart_preference(user_id: str | None, role: str | None = None, tenant_id: str | None = None) -> str | None:
    pref = chart_memory(user_id, role, tenant_id)
    if not pref:
        return None
    return {"pie": "donut", "area": "line"}.get(pref["value"], pref["value"])


def persona_prompt(user_id: str | None, tenant_id: str | None = None) -> str:
    """The agent's block for the chat prompt: shapes only the wording of the answer text."""
    if not user_id:
        return ""
    a = agent(user_id)
    s = settings(user_id)
    lines = [
        "## How to write the `response` text for this reader",
        "This shapes the wording of the response only. It never changes the SQL, the filters, the date or any figure.",
        f"- You are {a['name']}, the reader's ECL analyst.",
        skill_text(user_id, "chat", tenant_id),
        "",
        "## This reader's default period",
        "- When a question asks about a change, movement or trend but names no period, compare the latest snapshot "
        f"with {PERIOD_SQL[s['period']]}. A period the question names always wins.",
    ]
    return "\n".join(lines) + "\n"


def renderer(user_id: str | None) -> str:
    r = _profile(user_id)["renderer"]
    return r if r in ("openui", "oiu") else "openui"


# ---------------------------------------------------------------- learning

# a message only goes to the model when it sounds like a lasting preference or a fact about the reader
_CUE = re.compile(
    r"\b(i\s+prefer|prefer|always|never|from now on|remember|don'?t|do not|please use|i like|i want|i'?m|i am|my role|"
    r"my team|we use|our|in future|going forward|by default)\b|"
    r"(أفضل|دائما|دائمًا|أبدا|تذكر|من الآن|لا تستخدم|أنا|دوري|فريقي|نحن|لدينا)",
    re.I,
)
_SENSITIVE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d\s-]{8,}\d|\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")


class Candidate(BaseModel):
    text: str = Field(description="The memory as one short sentence about the user, e.g. 'Prefers bar charts for comparisons.'")
    kind: Literal["chart", "format", "focus", "about", "other"]
    value: str = Field(default="", description="For kind 'chart' only: bar, line, area, pie or table")
    sensitive: bool = Field(description="True for health, religion, ethnicity, politics, family, a person's own finances, contact details or identity numbers")
    scope: Literal["personal", "business"] = Field(description="business when it states how the organisation works ('our committee wants...'), else personal")


class Learned(BaseModel):
    memories: list[Candidate] = Field(default_factory=list)


LEARN_SYSTEM = """You keep the memory of an IFRS 9 ECL analytics assistant (ECL Narrator).
From the user's message, extract only LASTING preferences or facts worth remembering for future answers:
how they like answers and visuals (chart type, units, length, language of figures), what they focus on
(regions, products, stages), who they are (role, team), and how their organisation works.
Only what the user STATES as standing ("I prefer…", "always…", "from now on…", "I am the…", "I look after…",
"our board wants…"). NEVER turn the question itself into a memory: what this message asks about (a region,
a period, a measure) is not a focus; "Show ECL by region since June" gives nothing to remember.
Do NOT extract one-off requests, data values or anything about this answer only.
Return an empty list when there is nothing lasting. Write each memory in English, third person, one short
sentence. kind 'chart' only for a preferred chart type, with value bar, line, area, pie or table.

Examples:
- "From now on I prefer bar charts. What is ECL by region?" -> one memory: chart/bar "Prefers bar charts."
- "I'm the CRO and I look after the GCC wholesale book. Top 10 accounts?" -> about "Is the CRO." and
  focus "Looks after the GCC wholesale book."
- "What is the total ECL by stage since March?" -> []"""


def _admin(request: Request) -> bool:
    return request.headers.get("x-ecl-admin") == "1"


def _uid(request: Request, required: bool = True) -> str | None:
    uid = request.headers.get("x-auto-ontology-user-id")
    if required and not uid:
        raise HTTPException(401, "No user")
    return uid


def learn(user_id: str, text: str, admin: bool = False, tenant_id: str | None = None) -> dict[str, Any]:
    prof = _profile(user_id)
    mode = prof["learn_mode"]
    if mode == "off" or not text.strip() or not _CUE.search(text):
        return {"saved": [], "pending": [], "mode": mode}
    llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=1024)
    out = invoke_with_structured_output(llm, [SystemMessage(content=LEARN_SYSTEM), HumanMessage(content=text[:2000])], Learned)
    saved, pending = [], []
    for c in (out.memories if out else [])[:4]:
        if c.kind == "chart" and c.value not in CHARTS:
            c.kind, c.value = "other", ""
        if c.kind != "chart":
            c.value = ""
        sensitive = c.sensitive or bool(_SENSITIVE.search(c.text))
        tid = tenant_of(user_id, tenant_id)
        scope = "business" if (c.scope == "business" and admin and tid) else "personal"
        wait = mode == "suggest" or scope == "business" or (sensitive and prof["sensitive_confirm"])
        status = "pending" if wait else "active"
        row = _upsert(user_id, scope, c.text.strip()[:300], c.kind, c.value, status, sensitive, "learned", tid)
        if row:
            (pending if status == "pending" else saved).append(row)
    return {"saved": saved, "pending": pending, "mode": mode}


def _upsert(user_id: str, scope: str, text: str, kind: str, value: str, status: str, sensitive: bool, source: str,
            tenant_id: str | None = None) -> dict[str, Any] | None:
    _ensure()
    if scope == "personal":
        same = store._q("SELECT id FROM memory_personal WHERE user_id=%s AND ((kind='chart' AND %s='chart') OR lower(text)=lower(%s)) "
                        "ORDER BY id LIMIT 1", (user_id, kind, text), one=True)
        if same:
            return store._q("UPDATE memory_personal SET text=%s, value=%s, enabled=true, status=CASE WHEN status='active' THEN 'active' ELSE %s END, "
                            "updated_at=now() WHERE id=%s RETURNING *, 'personal' AS scope", (text, value, status, same["id"]), one=True)
        count = store._q("SELECT count(*) AS n FROM memory_personal WHERE user_id=%s", (user_id,), one=True)["n"]
        if count >= 200:
            return None
        return store._q("INSERT INTO memory_personal (user_id, text, kind, value, status, sensitive, source) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                        "RETURNING *, 'personal' AS scope", (user_id, text, kind, value, status, sensitive, source), one=True)
    if not tenant_id:
        return None  # a business memory always belongs to one organisation
    same = store._q("SELECT id FROM memory_business WHERE tenant_id=%s AND lower(text)=lower(%s) LIMIT 1", (tenant_id, text), one=True)
    if same:
        return None
    return store._q("INSERT INTO memory_business (tenant_id, text, kind, value, status, source, created_by) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *, 'business' AS scope",
                    (tenant_id, text, kind, value, status, source, user_id), one=True)


# ---------------------------------------------------------------- SKILL.md


def parse_skill_md(text: str) -> dict[str, Any]:
    """A SKILL.md: optional YAML-like front matter (name, description, applies_to) and the body."""
    meta: dict[str, Any] = {}
    body = text
    m = re.match(r"^﻿?---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if k.strip() and v.strip():
                meta[k.strip().lower()] = v.strip().strip("'\"")
    targets = [t.strip() for t in re.split(r"[,\s\[\]]+", str(meta.get("applies_to") or meta.get("targets") or "")) if t.strip()]
    targets = [t for t in targets if t in SKILL_TARGETS] or ["chat"]
    name = meta.get("name") or (re.search(r"^#\s+(.+)$", body, re.M).group(1).strip() if re.search(r"^#\s+(.+)$", body, re.M) else "My skill")
    return {"name": name[:80], "description": (meta.get("description") or "")[:300], "body": body.strip()[:12000], "applies_to": targets}


# ---------------------------------------------------------------- HTTP


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=str))


def _profile_payload(uid: str | None, request: Request) -> dict[str, Any]:
    tid = _request_tenant(request, required=False)
    prof = _profile(uid)
    _ensure()
    rates = fx_rates(tid)
    return {
        "about": prof["about"], "renderer": prof["renderer"], "learn_mode": prof["learn_mode"],
        "sensitive_confirm": prof["sensitive_confirm"], "is_admin": _admin(request),
        "agent": agent(uid), "settings": settings(uid),
        "settings_spec": {k: {"options": v["options"], "priority": v["priority"], "default": v["default"]} for k, v in SETTINGS.items()},
        "skills": skills(uid), "money": currency(uid),
        "rates": {r["currency"]: {"rate": float(r["rate"]), "source": r["source"], "as_of": r["as_of"], "set_by": r["set_by"]} for r in rates},
        "thresholds": thresholds(uid, tid), "org_thresholds": org_thresholds(tid),
        "dashboard_period": dashboard_period(uid),
        "tools": tool_permissions(uid), "tool_labels": TOOLS,
    }


@router.get("/me/profile")
async def get_profile(request: Request) -> dict:
    uid = _uid(request)
    return _jsonable(await run_in_threadpool(_profile_payload, uid, request))


class ProfileIn(BaseModel):
    about: str | None = Field(default=None, max_length=1500)
    renderer: Literal["openui", "oiu"] | None = None
    learn_mode: Literal["off", "suggest", "auto"] | None = None
    sensitive_confirm: bool | None = None
    settings: dict[str, Any] | None = None
    thresholds: dict[str, float] | None = None


@router.put("/me/profile")
async def put_profile(body: ProfileIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        cur = _profile(uid)
        merged = dict(cur.get("settings") or {})
        for k, v in (body.settings or {}).items():
            if k not in SETTINGS or v not in SETTINGS[k]["options"]:
                raise HTTPException(400, f"Unknown setting or value: {k}={v}")
            merged[k] = v
        if merged.get("currency", "USD") not in ("USD", *PEGS) and \
                not fx_row(merged["currency"], _request_tenant(request, required=False)):
            raise HTTPException(400, f"No rate for {merged['currency']} yet: an administrator sets it first")
        th = cur.get("thresholds")
        if body.thresholds is not None:
            th = {k: float(v) for k, v in body.thresholds.items() if k in ORG_THRESHOLDS and 0 <= float(v) <= 5}
        new = {k: (v if v is not None else cur[k]) for k, v in body.model_dump(exclude={"settings", "thresholds"}).items()}
        store._q("INSERT INTO profile (user_id, about, renderer, learn_mode, sensitive_confirm, settings, thresholds) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                 "ON CONFLICT (user_id) DO UPDATE SET about=EXCLUDED.about, renderer=EXCLUDED.renderer, learn_mode=EXCLUDED.learn_mode, "
                 "sensitive_confirm=EXCLUDED.sensitive_confirm, settings=EXCLUDED.settings, thresholds=EXCLUDED.thresholds, updated_at=now()",
                 (uid, new["about"], new["renderer"], new["learn_mode"], new["sensitive_confirm"], json.dumps(merged),
                  json.dumps(th) if th else None))
        return _profile_payload(uid, request)

    return _jsonable(await run_in_threadpool(go))


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    look: dict[str, Any] | None = None
    instructions: str = Field(default="", max_length=2000)
    memory_allowed: bool = True


@router.put("/me/agent")
async def put_agent(body: AgentIn, request: Request) -> dict:
    uid = _uid(request)
    look = body.look
    if look and isinstance(look.get("src"), str) and len(look["src"]) > 400_000:
        raise HTTPException(413, "The image is too large (max ~300 KB after resizing)")

    def go():
        store._q("INSERT INTO dot (user_id, role, name, look, instructions, memory_allowed) VALUES (%s,'chat',%s,%s,%s,%s) "
                 "ON CONFLICT (user_id, role) DO UPDATE SET name=EXCLUDED.name, look=EXCLUDED.look, instructions=EXCLUDED.instructions, "
                 "memory_allowed=EXCLUDED.memory_allowed, updated_at=now()",
                 (uid, body.name.strip(), json.dumps(look) if look else None, body.instructions, body.memory_allowed))
        return agent(uid)

    return _jsonable(await run_in_threadpool(go))


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    body: str = Field(min_length=1, max_length=12000)
    applies_to: list[Literal["chat", "insights", "report", "canvas"]] = Field(default_factory=lambda: ["chat"])
    enabled: bool = True


@router.post("/me/skills")
async def add_skill(body: SkillIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        n = store._q("SELECT count(*) AS n FROM agent_skill WHERE user_id=%s AND builtin_key IS NULL", (uid,), one=True)["n"]
        if n >= 40:
            raise HTTPException(409, "You have 40 skills already")
        return store._q("INSERT INTO agent_skill (user_id, name, description, body, applies_to, enabled, source) VALUES (%s,%s,%s,%s,%s,%s,'own') "
                        "RETURNING id", (uid, body.name, body.description, body.body, body.applies_to, body.enabled), one=True)

    return _jsonable(await run_in_threadpool(go))


class SkillUpload(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    filename: str = ""


@router.post("/me/skills/upload")
async def upload_skill(body: SkillUpload, request: Request) -> dict:
    uid = _uid(request)
    sk = parse_skill_md(body.text)

    def go():
        _ensure()
        row = store._q("INSERT INTO agent_skill (user_id, name, description, body, applies_to, source) VALUES (%s,%s,%s,%s,%s,'uploaded') "
                       "RETURNING id", (uid, sk["name"], sk["description"], sk["body"], sk["applies_to"]), one=True)
        return {**sk, "id": row["id"]}

    return _jsonable(await run_in_threadpool(go))


class SkillPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=12000)
    applies_to: list[Literal["chat", "insights", "report", "canvas"]] | None = None
    enabled: bool | None = None
    reset: bool = False


@router.patch("/me/skills/{skill_id}")
async def patch_skill(skill_id: str, body: SkillPatch, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        if skill_id.startswith("builtin:"):
            key = skill_id.split(":", 1)[1]
            if key not in BUILTIN_SKILLS:
                raise HTTPException(404, "No such skill")
            if body.reset:
                store._q("DELETE FROM agent_skill WHERE user_id=%s AND builtin_key=%s", (uid, key))
                return {"reset": key}
            cur = next(s for s in skills(uid) if s["builtin_key"] == key)
            b = BUILTIN_SKILLS[key]
            store._q("INSERT INTO agent_skill (user_id, builtin_key, name, description, body, applies_to, enabled, source) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s,'edited') ON CONFLICT (user_id, builtin_key) WHERE builtin_key IS NOT NULL DO UPDATE SET "
                     "body=EXCLUDED.body, applies_to=EXCLUDED.applies_to, enabled=EXCLUDED.enabled, updated_at=now()",
                     (uid, key, b["name"], b["description"], body.body or cur["body"], body.applies_to or cur["applies_to"],
                      cur["enabled"] if body.enabled is None else body.enabled))
            return {"updated": skill_id}
        if not store._q("SELECT 1 FROM agent_skill WHERE id=%s AND user_id=%s AND builtin_key IS NULL", (int(skill_id), uid), one=True):
            raise HTTPException(404, "No such skill")
        sets, args = [], []
        for col in ("name", "description", "body", "applies_to", "enabled"):
            v = getattr(body, col)
            if v is not None:
                sets.append(f"{col}=%s")
                args.append(v)
        if sets:
            store._q(f"UPDATE agent_skill SET {', '.join(sets)}, updated_at=now() WHERE id=%s", (*args, int(skill_id)))
        return {"updated": skill_id}

    return _jsonable(await run_in_threadpool(go))


@router.delete("/me/skills/{skill_id}")
async def delete_skill(skill_id: str, request: Request) -> dict:
    uid = _uid(request)
    if skill_id.startswith("builtin:") or not skill_id.isdigit():
        raise HTTPException(400, "A built-in skill can be switched off or reset, not deleted")
    await run_in_threadpool(store._q, "DELETE FROM agent_skill WHERE id=%s AND user_id=%s AND builtin_key IS NULL", (int(skill_id), uid))
    return {"deleted": skill_id}


class RateIn(BaseModel):
    rate: float = Field(gt=0, lt=100000)
    source: str = Field(min_length=3, max_length=200)
    as_of: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.put("/me/fx/{ccy}")
async def put_rate(ccy: str, body: RateIn, request: Request) -> dict:
    """An administrator sets their organisation's rate for a currency without an official peg (date and source)."""
    uid = _uid(request)
    tid = _request_tenant(request, required=True)
    if not _admin(request):
        raise HTTPException(403, "Only an administrator sets exchange rates")
    ccy = ccy.upper()
    if ccy not in SETTINGS["currency"]["options"] or ccy == "USD":
        raise HTTPException(400, "Unknown currency")
    if ccy in PEGS:
        raise HTTPException(400, f"{ccy} uses its official peg")
    await run_in_threadpool(store._q, "INSERT INTO fx_rate_org (tenant_id, currency, rate, source, as_of, set_by) "
                            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, currency) DO UPDATE SET rate=EXCLUDED.rate, "
                            "source=EXCLUDED.source, as_of=EXCLUDED.as_of, set_by=EXCLUDED.set_by, updated_at=now()",
                            (tid, ccy, body.rate, body.source, body.as_of, uid))
    return {"currency": ccy, "rate": body.rate}


@router.put("/me/policy")
async def put_policy(body: dict[str, float], request: Request) -> dict:
    """An administrator sets the organisation's risk thresholds."""
    uid = _uid(request)
    if not _admin(request):
        raise HTTPException(403, "Only an administrator sets the risk policy")
    th = {k: float(v) for k, v in body.items() if k in ORG_THRESHOLDS and 0 <= float(v) <= 5}
    if set(th) != set(ORG_THRESHOLDS):
        raise HTTPException(400, "All thresholds are needed: " + ", ".join(ORG_THRESHOLDS))
    tid = await run_in_threadpool(_request_tenant, request, True)
    await run_in_threadpool(set_policy, tid, th, uid)
    return th


def set_policy(tenant_id: str, th: dict[str, float], uid: str) -> None:
    """The organisation's own policy row: updated in place, or added (the id is the next free one)."""
    _ensure()
    if store._q("UPDATE risk_policy SET thresholds=%s, updated_by=%s, updated_at=now() WHERE tenant_id=%s RETURNING id",
                (json.dumps(th), uid, tenant_id), one=True):
        return
    store._q("INSERT INTO risk_policy (id, tenant_id, thresholds, updated_by) "
             "SELECT coalesce(max(id), 0) + 1, %s, %s, %s FROM risk_policy "
             "ON CONFLICT (tenant_id) WHERE tenant_id IS NOT NULL DO UPDATE SET thresholds=EXCLUDED.thresholds, "
             "updated_by=EXCLUDED.updated_by, updated_at=now()", (tenant_id, json.dumps(th), uid))


@router.get("/me/memories")
async def list_memories(request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        tid = _request_tenant(request, required=False)
        return {
            "personal": store._q("SELECT *, 'personal' AS scope FROM memory_personal WHERE user_id=%s ORDER BY status DESC, updated_at DESC", (uid,)),
            "business": store._q("SELECT *, 'business' AS scope FROM memory_business WHERE tenant_id=%s "
                                 "ORDER BY status DESC, updated_at DESC", (tid,)) if tid else [],
            "can_manage_business": _admin(request),
        }

    return _jsonable(await run_in_threadpool(go))


class MemoryIn(BaseModel):
    scope: Literal["personal", "business"] = "personal"
    text: str = Field(min_length=2, max_length=300)
    kind: Literal["chart", "format", "focus", "about", "other"] = "other"
    value: str = ""
    applies_to: list[Literal["chat", "visuals", "insights", "reports"]] = Field(default_factory=lambda: list(TARGETS))


@router.post("/me/memories")
async def add_memory(body: MemoryIn, request: Request) -> dict:
    uid = _uid(request)
    if body.scope == "business" and not _admin(request):
        raise HTTPException(403, "Only an administrator manages business memories")
    if body.kind == "chart" and body.value not in CHARTS:
        raise HTTPException(400, "A chart memory needs a value: bar, line, area, pie or table")

    def go():
        tid = _request_tenant(request, required=body.scope == "business")
        row = _upsert(uid, body.scope, body.text.strip(), body.kind, body.value if body.kind == "chart" else "", "active",
                      bool(_SENSITIVE.search(body.text)), "manual", tid)
        if row is None:
            raise HTTPException(409, "This memory exists already, or the limit of 200 is reached")
        store._q(f"UPDATE memory_{body.scope} SET applies_to=%s WHERE id=%s", (body.applies_to, row["id"]))
        return {**row, "applies_to": body.applies_to}

    return _jsonable(await run_in_threadpool(go))


class MemoryPatch(BaseModel):
    text: str | None = Field(default=None, min_length=2, max_length=300)
    enabled: bool | None = None
    status: Literal["active"] | None = None  # confirming a pending suggestion
    value: str | None = None
    applies_to: list[Literal["chat", "visuals", "insights", "reports"]] | None = None


def _owned(scope: str, mid: int, uid: str, request: Request) -> tuple[str, tuple]:
    """Checks the caller may change this memory; returns the WHERE clause (and its args) that pins the row to its
    owner: the user for a personal memory, the caller's organisation for a business one."""
    if scope not in SCOPES:
        raise HTTPException(404, "No such scope")
    if scope == "business":
        if not _admin(request):
            raise HTTPException(403, "Only an administrator manages business memories")
        tid = _request_tenant(request, required=True)
        if not store._q("SELECT 1 FROM memory_business WHERE id=%s AND tenant_id=%s", (mid, tid), one=True):
            raise HTTPException(404, "No such memory")
        return "id=%s AND tenant_id=%s", (mid, tid)
    if not store._q("SELECT 1 FROM memory_personal WHERE id=%s AND user_id=%s", (mid, uid), one=True):
        raise HTTPException(404, "No such memory")
    return "id=%s AND user_id=%s", (mid, uid)


@router.patch("/me/memories/{scope}/{mid}")
async def patch_memory(scope: str, mid: int, body: MemoryPatch, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        where, wargs = _owned(scope, mid, uid, request)
        sets, args = [], []
        for col in ("text", "enabled", "status", "value", "applies_to"):
            v = getattr(body, col)
            if v is not None:
                sets.append(f"{col}=%s")
                args.append(v)
        if sets:
            store._q(f"UPDATE memory_{scope} SET {', '.join(sets)}, updated_at=now() WHERE {where}", (*args, *wargs))
        return store._q(f"SELECT *, %s AS scope FROM memory_{scope} WHERE {where}", (scope, *wargs), one=True)

    return _jsonable(await run_in_threadpool(go))


@router.delete("/me/memories/{scope}/{mid}")
async def delete_memory(scope: str, mid: int, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        where, wargs = _owned(scope, mid, uid, request)
        store._q(f"DELETE FROM memory_{scope} WHERE {where}", wargs)
        return {"deleted": mid, "scope": scope}

    return await run_in_threadpool(go)


class LearnIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/me/learn")
async def learn_route(body: LearnIn, request: Request) -> dict:
    uid = _uid(request)
    tid = await run_in_threadpool(_request_tenant, request, False)
    return _jsonable(await run_in_threadpool(learn, uid, body.text, _admin(request), tid))
