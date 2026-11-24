"""The AI governance hub (screen audit 20 Nov 2026, priority 6; COSO GenAI controls, EU AI Act Art. 4 and 14).

One place for an organisation's administrators to see and control the AI that works on its data:

- **Inventory**: every agent (platform, module, the Chief of Staff's team), every tool and every prompt, with its
  owner, risk class, mode (read / propose), intended use, the human validation step after it and the permissions it
  inherits. Owner and risk class are the administrator's to set (with a reason); until set, the owner is "not named"
  and the risk class is derived from the agent's authority and where it runs, and says so.
- **Kill switches**: one per agent and one global "stop all AI", stored here and enforced by the AI gate
  (``ai_budget.AIGate``) before every model call — not only a flag in a screen. A switched-off agent's runtimes
  (a module agent that ``serves`` it) stop with it.
- **Run log**: ``ai_agent_run`` searchable by agent, person, outcome and text, with what is recorded about each run:
  the tools it used, whether its figures were found in what it read (the Chief of Staff's figure check), and the
  person's verdict on the answer (thumbs and comment, plus the administrator's triage). What is not recorded is
  shown as not recorded.
- **Data use** and **AI literacy**: only what the code and configuration prove; anything else is "unknown".
- **Feedback triage**: an administrator marks an answer as wrong or a hallucination, dismissed or fixed, with a note.

Every change is in ``ai_governance_audit``. Tables live in the platform store next to ``ai_agent_run``.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from pydantic import BaseModel

from auto_ontology.server import agents_registry, tenancy

router = APIRouter()

GLOBAL = "*"
RISK_CLASSES = ("low", "medium", "high")
TRIAGE = ("new", "wrong", "hallucination", "dismissed", "fixed")

DDL = """
CREATE TABLE IF NOT EXISTS ai_kill_switch (
    tenant_id text NOT NULL,
    agent_id text NOT NULL,
    off boolean NOT NULL,
    reason text NOT NULL,
    set_by text NOT NULL,
    set_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, agent_id)
);
CREATE TABLE IF NOT EXISTS ai_inventory_meta (
    tenant_id text NOT NULL,
    item_id text NOT NULL,
    owner_id text,
    risk_class text,
    set_by text NOT NULL,
    set_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, item_id)
);
CREATE TABLE IF NOT EXISTS ai_feedback_triage (
    tenant_id text NOT NULL,
    message_id text NOT NULL,
    status text NOT NULL,
    note text,
    set_by text NOT NULL,
    set_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, message_id)
);
CREATE TABLE IF NOT EXISTS ai_governance_audit (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    subject text,
    detail jsonb,
    reason text,
    at timestamptz NOT NULL DEFAULT now()
);
"""
_ready: set[str] = set()
_lock = threading.Lock()
_switch_cache: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}
_SWITCH_TTL = 3.0  # seconds: a switch applies to every process within this, and at once in the one that set it


def _conn() -> psycopg.Connection:
    return psycopg.connect(
        tenancy._dsn(tenancy.DB),
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=5,
    )  # noqa: SLF001


def _ensure() -> None:
    if tenancy.DB in _ready:
        return
    with _lock:
        if tenancy.DB not in _ready:
            with _conn() as c:
                c.execute(DDL)
            _ready.add(tenancy.DB)


def _audit(
    tenant_id: str,
    actor: str,
    action: str,
    subject: str | None,
    detail: dict[str, Any],
    reason: str | None,
) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO ai_governance_audit (tenant_id, actor, action, subject, detail, reason) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (tenant_id, actor, action, subject, json.dumps(detail), reason),
        )


# ----------------------------------------------------------------------------------------------- kill switches


def switches(tenant_id: str) -> dict[str, dict[str, Any]]:
    """The organisation's switches by agent id (``*`` = all AI), cached for a few seconds."""
    hit = _switch_cache.get(tenant_id)
    if hit and time.monotonic() - hit[0] < _SWITCH_TTL:
        return hit[1]
    _ensure()
    with _conn() as c:
        rows = {
            r["agent_id"]: r
            for r in c.execute(
                "SELECT agent_id, off, reason, set_by, set_at FROM ai_kill_switch WHERE tenant_id=%s",
                (tenant_id,),
            )
        }
    _switch_cache[tenant_id] = (time.monotonic(), rows)
    return rows


_runtimes: dict[str, str] | None = None


def _runtime_of() -> dict[str, str]:
    """A module agent that serves a team agent -> the team agent's run id (``cos.<id>``). Read once: the module
    yamls do not change while the process runs, and the gate asks on every model call."""
    global _runtimes
    if _runtimes is not None:
        return _runtimes
    try:
        _runtimes = {
            a.id: f"cos.{a.serves}" for a in agents_registry.module_agents() if a.serves
        }
        return _runtimes
    except Exception:  # noqa: BLE001
        return {}


def stopped(tenant_id: str | None, agent_id: str | None) -> str | None:
    """Why a model call of this agent for this organisation may not run now, or None. Fails closed only on a stored
    "off": a switch store that cannot be read stops nothing (the budget gate keeps working) and is logged."""
    if agent_id and any(a.id == agent_id for a in agents_registry.coming_soon()):
        return f"{agents_registry.name_of(agent_id)} is coming soon and cannot run yet."
    tid = (tenant_id or "").strip()
    if not tid or tid == "unattributed":
        return None
    try:
        sw = switches(tid)
    except Exception:  # noqa: BLE001
        import logging  # noqa: PLC0415

        logging.getLogger(__name__).warning(
            "AI kill switches could not be read", exc_info=True
        )
        return None
    g = sw.get(GLOBAL)
    if g and g["off"]:
        return "All AI is stopped by your organisation's administrator."
    for aid in filter(None, (agent_id, _runtime_of().get(agent_id or ""))):
        s = sw.get(aid)
        if s and s["off"]:
            return f"{agents_registry.name_of(aid)} is switched off by your organisation's administrator."
    return None


def set_switch(
    tenant_id: str, uid: str, agent_id: str, off: bool, reason: str
) -> dict[str, Any]:
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(422, "Give a reason of at least a few words.")
    if (
        agent_id != GLOBAL
        and agents_registry.get(agent_id) is None
        and not agent_id.startswith("cos.")
    ):
        raise HTTPException(404, "No such agent.")
    _ensure()
    with _conn() as c:
        c.execute(
            "INSERT INTO ai_kill_switch (tenant_id, agent_id, off, reason, set_by) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id, agent_id) DO UPDATE SET off=EXCLUDED.off, reason=EXCLUDED.reason, "
            "set_by=EXCLUDED.set_by, set_at=now()",
            (tenant_id, agent_id, off, reason, uid),
        )
    _switch_cache.pop(tenant_id, None)
    _audit(
        tenant_id,
        uid,
        "ai.stopped" if off else "ai.started",
        agent_id,
        {"off": off},
        reason,
    )
    return {"agent_id": agent_id, "off": off}


# ----------------------------------------------------------------------------------------------- inventory

_HUMAN_STEP = {
    "chat": "The person who asked reads the answer; figures it cannot find in what it read are flagged on the "
    "answer (figure check), and they rate it.",
    "work": "The step's owner accepts or rejects the prepared decision in Work, with a reason; the agent never "
    "decides a step.",
    "tile_analysis": "Shown as AI Insights with its evidence on the dashboard; nothing changes until a person acts.",
    "refresh": "Stored analyses a person reads on the dashboards; nothing changes until a person acts.",
}
_INHERITS = {
    "chat": "The asking person's identity: their organisation's data only, their module access and data scope; "
    "SQL only for their own chat question.",
    "work": "The work item's owner and the step's scope; it reads the governed figures of the module.",
}


def _derived_risk(authority: str, feature: str) -> str:
    if authority == "propose" and feature == "work":
        return "high"
    return "medium" if authority == "propose" else "low"


def _owner_name(people: dict[str, Any], uid: str | None) -> str | None:
    if not uid:
        return None
    p = people.get(uid) or {}
    return p.get("name") or uid


def _meta(tenant_id: str) -> dict[str, dict[str, Any]]:
    _ensure()
    with _conn() as c:
        return {
            r["item_id"]: r
            for r in c.execute(
                "SELECT item_id, owner_id, risk_class, set_by, set_at FROM ai_inventory_meta WHERE tenant_id=%s",
                (tenant_id,),
            )
        }


def inventory(tenant: Any) -> dict[str, Any]:
    from auto_ontology.harness.sidekick import team  # noqa: PLC0415

    tid = tenant.tenant_id
    meta = _meta(tid)
    sw = switches(tid)
    people = agents_registry._people(tid)  # noqa: SLF001 — the registry's own reader of the organisation's people
    stats = agents_registry.STORE.stats(tid)
    on = set(getattr(tenant, "modules", ()) or ())

    def entry(
        item_id: str,
        run_ids: list[str],
        name: str,
        person: str | None,
        kind: str,
        authority: str,
        feature: str,
        purpose: str,
        runs_in: str | None,
        status: str,
        tools: list[dict[str, Any]],
        module_owner: str | None = None,
    ) -> dict[str, Any]:
        m = meta.get(item_id) or {}
        risk = m.get("risk_class")
        s = sw.get(item_id) or {}
        cap = [str(t.get("description") or t.get("name")) for t in tools]
        return {
            "id": item_id,
            "run_ids": run_ids,
            "name": name,
            "person": person,
            "kind": kind,
            "status": status,
            "mode": authority,
            "intended_use": purpose + (f" Runs in: {runs_in}." if runs_in else ""),
            "owner": _owner_name(people, m.get("owner_id")),
            "owner_id": m.get("owner_id"),
            "owner_note": None
            if m.get("owner_id")
            else (
                f"Not named (module owner role: {module_owner})"
                if module_owner
                else "Not named"
            ),
            "risk_class": risk or _derived_risk(authority, feature),
            "risk_basis": "Set by an administrator"
            if risk
            else "Derived: proposes in Work = high, proposes = medium, reads only = low",
            "human_validation": _HUMAN_STEP.get(
                feature,
                "It reads or proposes only; a person decides what happens "
                "with its output.",
            ),
            "inherits": _INHERITS.get(
                feature,
                "The organisation's data only; no personal scope and no write tool.",
            ),
            "off": bool(s.get("off")),
            "off_reason": s.get("reason"),
            "off_by": _owner_name(people, s.get("set_by")),
            "tools": [
                {
                    "name": t.get("name"),
                    "authority": t.get("authority", authority),
                    "description": t.get("description"),
                }
                for t in tools
            ],
            # AI literacy (EU AI Act Art. 4): what it can do (its tools) and its limits, from what the code enforces
            "capabilities": cap,
            "limits": [
                "Cannot approve, publish, override or change a figure: the registry refuses such tools "
                "(agents_registry.FORBIDDEN_TOOL_WORDS).",
                "Can be wrong: a figure it gives is only as good as the rows it read; check the cited source.",
                *(
                    ["Its proposals do nothing until a person accepts them."]
                    if authority == "propose"
                    else []
                ),
            ],
            **agents_registry.usage([stats[i] for i in run_ids if i in stats]),
        }

    agents: list[dict[str, Any]] = []
    runtimes = _runtime_of()
    for m in team.TEAM:
        rid = f"cos.{m.id}"
        ids = [rid, *[k for k, v in runtimes.items() if v == rid]]
        agents.append(
            entry(
                rid,
                ids,
                m.name,
                m.figure.capitalize(),
                "Chief of Staff team",
                "propose",
                "chat",
                m.role,
                "the Chief of Staff's chat (harness/sidekick)",
                "active",
                [{"name": t, "authority": "read"} for t in m.tools],
            )
        )
    lead = "cos.chief_of_staff"
    agents.insert(
        0,
        entry(
            lead,
            [lead],
            "Chief of Staff",
            "Khalid",
            "Chief of Staff",
            "propose",
            "chat",
            "Answers the person's questions and calls the team.",
            "the chat",
            "active",
            [],
        ),
    )
    for a in [*agents_registry.PLATFORM, *agents_registry.module_agents()]:
        if a.serves:
            continue  # counted with the team agent it serves
        if a.kind == "module" and a.scope not in on and a.status != "deprecated":
            status = "module off"
        else:
            status = a.status
        agents.append(
            entry(
                a.id,
                [a.id],
                a.name,
                a.figure.capitalize() if a.figure else None,
                "Platform agent" if a.kind == "default" else "Module agent",
                a.authority,
                a.feature,
                a.purpose,
                a.runs_in,
                status,
                list(a.tools),
            )
        )
    try:
        from auto_ontology.server.packs import library  # noqa: PLC0415

        lib = library.library_view(tenant)
    except Exception:  # noqa: BLE001
        lib = {"tools": [], "prompts": []}
    tools = [
        {
            "id": t["id"],
            "name": t.get("title") or t["id"],
            "enabled": t.get("enabled", True),
            "description": t.get("description"),
            "mode": t.get("authority") or "propose",
            "owner": _owner_name(
                people, (meta.get(f"tool:{t['id']}") or {}).get("owner_id")
            ),
            "risk_class": (meta.get(f"tool:{t['id']}") or {}).get("risk_class"),
        }
        for t in lib.get("tools", [])
    ]
    prompts = [
        {
            "key": p["key"],
            "name": p["name"],
            "source": p["source"],
            "in_use": p["in_use"],
            "used_by": p["used_by"],
            "critical": p.get("critical"),
            "active_revision": p.get("active"),
            "owner": _owner_name(
                people, (meta.get(f"prompt:{p['key']}") or {}).get("owner_id")
            ),
            "risk_class": (meta.get(f"prompt:{p['key']}") or {}).get("risk_class")
            or ("high" if p.get("critical") else None),
        }
        for p in lib.get("prompts", [])
    ]
    g = sw.get(GLOBAL) or {}
    return {
        "organisation": tenant.display_name,
        "table": "ai_agent_run",
        "stop_all": {
            "off": bool(g.get("off")),
            "reason": g.get("reason"),
            "by": _owner_name(people, g.get("set_by")),
            "at": g["set_at"].isoformat() if g.get("set_at") else None,
        },
        "agents": agents,
        "tools": tools,
        "prompts": prompts,
        "people": [
            {"user_id": k, "name": (v or {}).get("name") or k}
            for k, v in people.items()
        ],
        "data_use": data_use(),
        "risk_classes": list(RISK_CLASSES),
    }


def data_use() -> list[dict[str, str]]:
    """What the configuration proves about where the AI's data goes; anything it does not prove is "unknown"."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415

    endpoints = {k: v for k, v in os.environ.items() if k.endswith("_ENDPOINT") and v}
    hosts = sorted({v.split("//", 1)[-1].split("/", 1)[0] for v in endpoints.values()})
    return [
        {
            "topic": "Model provider and endpoint",
            "statement": ("The model calls go to: " + ", ".join(hosts))
            if hosts
            else "Unknown: no model endpoint is "
            "configured in this environment's settings that the platform can read.",
        },
        {
            "topic": "What is sent",
            "statement": "The question, the instructions of the agent and the rows its tools read for this "
            "organisation (tenant-scoped database); never another organisation's data (tenancy.py).",
        },
        {
            "topic": "What is kept here",
            "statement": "Each run's agent, person, subject, model, token counts and outcome (ai_agent_run); chat answers "
            "with their steps and figure check (sidekick_message); ratings (answer_rating). Not the "
            "provider's copy.",
        },
        {
            "topic": "Retention and training at the provider",
            "statement": "Unknown: the platform does not hold the provider's contract terms; check the agreement with "
            "the provider.",
        },
        {
            "topic": "Certifications",
            "statement": "Unknown: none is recorded in the platform.",
        },
        {
            "topic": "Personal data",
            "statement": "Columns are classified as personal only while PII detection is on (Admin → Sensitive data).",
        },
        {
            "topic": "Budget",
            "statement": "Daily limits per organisation are "
            + (
                "enforced"
                if ai_budget.enabled()
                else "not enforced (AI_BUDGET_ENABLED is off)"
            )
            + "; the kill switches here are always enforced.",
        },
    ]


def set_meta(
    tenant: Any,
    uid: str,
    item_id: str,
    owner_id: str | None,
    risk_class: str | None,
    reason: str,
) -> dict[str, Any]:
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(422, "Give a reason of at least a few words.")
    if risk_class is not None and risk_class not in RISK_CLASSES:
        raise HTTPException(422, "Risk class must be low, medium or high.")
    if owner_id and owner_id not in tenancy.people_of(tenant.tenant_id):
        raise HTTPException(422, "The owner must be a person of your organisation.")
    _ensure()
    with _conn() as c:
        c.execute(
            "INSERT INTO ai_inventory_meta (tenant_id, item_id, owner_id, risk_class, set_by) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id, item_id) DO UPDATE SET owner_id=EXCLUDED.owner_id, "
            "risk_class=EXCLUDED.risk_class, set_by=EXCLUDED.set_by, set_at=now()",
            (tenant.tenant_id, item_id, owner_id or None, risk_class, uid),
        )
    _audit(
        tenant.tenant_id,
        uid,
        "ai.inventory_set",
        item_id,
        {"owner_id": owner_id, "risk_class": risk_class},
        reason,
    )
    return {"id": item_id, "owner_id": owner_id, "risk_class": risk_class}


# ----------------------------------------------------------------------------------------------- run log


def _chat_info(thread_ids: list[str]) -> dict[str, dict[str, Any]]:
    """The saved chat answer of each Chief of Staff run (by thread id): message id, tools used, figure check."""
    if not thread_ids:
        return {}
    try:
        from auto_ontology.harness.rag import store  # noqa: PLC0415
        from auto_ontology.server.chat.sidekick_chat import _info_store  # noqa: PLC0415

        _info_store()
        with store.connect() as c:
            rows = c.execute(
                store.sql.SQL(
                    "SELECT message_id, info FROM {} WHERE info->>'thread_id' = ANY(%s)"
                ).format(store.q("sidekick_message")),
                (thread_ids,),
            ).fetchall()
        return {
            str((info or {}).get("thread_id")): {"message_id": mid, **(info or {})}
            for mid, info in rows
        }
    except Exception:  # noqa: BLE001 — the log lists runs without their chat details
        return {}


def _ratings(tenant_id: str, message_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not message_ids:
        return {}
    try:
        from auto_ontology.server.ecl_dashboard import store as ecl_store  # noqa: PLC0415

        with psycopg.connect(
            ecl_store._dsn("ecl_narrator"), connect_timeout=3, row_factory=dict_row
        ) as c:  # noqa: SLF001
            rows = c.execute(
                "SELECT message_id, thumb, comment FROM answer_rating WHERE tenant_id=%s "
                "AND message_id = ANY(%s)",
                (tenant_id, message_ids),
            ).fetchall()
        return {r["message_id"]: r for r in rows}
    except Exception:  # noqa: BLE001
        return {}


def _grounding(fc: Any) -> dict[str, Any]:
    if fc is None:
        return {"state": "no_figures", "label": "No figures to check (or not recorded)"}
    missing = list(fc.get("not_found") or [])
    if missing:
        return {
            "state": "ungrounded",
            "label": f"{len(missing)} figure(s) not found in what it read",
            "figures": missing,
        }
    return {
        "state": "grounded",
        "label": f"All {fc.get('figures', 0)} figure(s) found or derived",
    }


def run_log(
    tenant: Any,
    *,
    q: str | None = None,
    agent: str | None = None,
    actor: str | None = None,
    outcome: str | None = None,
    grounding: str | None = None,
    days: int = 30,
    limit: int = 100,
) -> dict[str, Any]:
    tid = tenant.tenant_id
    agents_registry.STORE.ensure()
    where, args = (
        ["tenant_id=%s", "started_at > now() - make_interval(days => %s)"],
        [tid, max(1, min(days, 365))],
    )
    if agent:
        where.append("agent_id=%s")
        args.append(agent)
    if actor:
        where.append("actor_id=%s")
        args.append(actor)
    if outcome == "failed":
        where.append("failed")
    elif outcome == "ok":
        where.append("NOT failed")
    if q:
        where.append(
            "(agent_id ILIKE %s OR coalesce(subject_id,'') ILIKE %s OR coalesce(subject_type,'') ILIKE %s "
            "OR coalesce(model,'') ILIKE %s)"
        )
        args += [f"%{q}%"] * 4
    with agents_registry.STORE._conn() as c:  # noqa: SLF001
        rows = c.execute(
            f"SELECT id, agent_id, feature, subject_type, subject_id, actor_id, model, input_tokens, "
            f"output_tokens, estimated, failed, duration_ms, started_at FROM ai_agent_run WHERE "
            f"{' AND '.join(where)} ORDER BY id DESC LIMIT %s",
            [*args, max(1, min(limit, 500))],
        ).fetchall()
    threads = [
        r["subject_id"]
        for r in rows
        if r.get("subject_type") == "chief_of_staff_run" and r.get("subject_id")
    ]
    info = _chat_info(threads)
    ratings = _ratings(tid, [i["message_id"] for i in info.values()])
    triage = _triage(tid, [i["message_id"] for i in info.values()])
    people = agents_registry._people(tid)  # noqa: SLF001
    out = []
    for r in rows:
        i = (
            info.get(str(r.get("subject_id")))
            if r.get("subject_type") == "chief_of_staff_run"
            else None
        )
        mid = i["message_id"] if i else None
        rating = ratings.get(mid or "") or {}
        t = triage.get(mid or "") or {}
        g = (
            _grounding(i.get("figure_check"))
            if i
            else {"state": "not_recorded", "label": "Not recorded for this kind of run"}
        )
        if grounding and g["state"] != grounding:
            continue
        out.append(
            {
                "id": r["id"],
                "table": "ai_agent_run",
                "agent_id": r["agent_id"],
                "agent": agents_registry.name_of(r["agent_id"]),
                "who": _owner_name(people, r.get("actor_id"))
                or "No person (background run)",
                "subject": f"{r.get('subject_type') or '—'} {r.get('subject_id') or ''}".strip(),
                "model": r.get("model"),
                "tokens": int(r["input_tokens"]) + int(r["output_tokens"]),
                "tokens_estimated": bool(r["estimated"]),
                "outcome": "failed" if r["failed"] else "completed",
                "duration_ms": r.get("duration_ms"),
                "at": r["started_at"].isoformat(),
                "tools": list(i.get("tools_used") or []) if i else None,
                "grounding": g,
                "message_id": mid,
                "verdict": (
                    {"thumb": rating.get("thumb"), "comment": rating.get("comment")}
                    if rating
                    else None
                ),
                "triage": (
                    {"status": t.get("status"), "note": t.get("note")} if t else None
                ),
            }
        )
    return {
        "runs": out,
        "table": "ai_agent_run",
        "agents": sorted({r["agent_id"] for r in rows}),
        "people": [
            {"user_id": k, "name": (v or {}).get("name") or k}
            for k, v in people.items()
        ],
    }


# ----------------------------------------------------------------------------------------------- feedback triage


def _triage(tenant_id: str, message_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not message_ids:
        return {}
    _ensure()
    with _conn() as c:
        return {
            r["message_id"]: r
            for r in c.execute(
                "SELECT message_id, status, note, set_by, set_at FROM ai_feedback_triage WHERE tenant_id=%s "
                "AND message_id = ANY(%s)",
                (tenant_id, message_ids),
            )
        }


def triage_all(tenant_id: str) -> dict[str, dict[str, Any]]:
    _ensure()
    with _conn() as c:
        return {
            r["message_id"]: r
            for r in c.execute(
                "SELECT message_id, status, note, set_by, set_at FROM ai_feedback_triage WHERE tenant_id=%s",
                (tenant_id,),
            )
        }


def set_triage(
    tenant_id: str, uid: str, message_id: str, status: str, note: str | None
) -> dict[str, Any]:
    if status not in TRIAGE:
        raise HTTPException(422, f"Status must be one of: {', '.join(TRIAGE)}.")
    if (
        status in ("wrong", "hallucination", "dismissed")
        and len((note or "").strip()) < 5
    ):
        raise HTTPException(
            422, "Say in a few words what was wrong, or why it is dismissed."
        )
    _ensure()
    with _conn() as c:
        c.execute(
            "INSERT INTO ai_feedback_triage (tenant_id, message_id, status, note, set_by) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id, message_id) DO UPDATE SET status=EXCLUDED.status, note=EXCLUDED.note, "
            "set_by=EXCLUDED.set_by, set_at=now()",
            (tenant_id, message_id, status, note, uid),
        )
    _audit(tenant_id, uid, "ai.feedback_triaged", message_id, {"status": status}, note)
    return {"message_id": message_id, "status": status, "note": note}


# ----------------------------------------------------------------------------------------------- routes


def _who(request: Request) -> tuple[Any, str]:
    from auto_ontology.server.packs.admin import _admin  # noqa: PLC0415

    return _admin(request)


class SwitchIn(BaseModel):
    off: bool
    reason: str


class MetaIn(BaseModel):
    owner_id: str | None = None
    risk_class: str | None = None
    reason: str


class TriageIn(BaseModel):
    status: str
    note: str | None = None


@router.get("/packs/admin/ai-hub")
async def get_hub(request: Request) -> dict[str, Any]:
    """Administrators: the AI inventory (agents, tools, prompts) with owner, risk, mode, intended use, human step,
    inherited permissions and kill switches; the data-use statement."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(inventory, tenant)


@router.put("/packs/admin/ai-hub/stop")
async def put_stop(body: SwitchIn, request: Request) -> dict[str, Any]:
    """Administrators: stop (or restart) all AI for the organisation, with a reason. Enforced by the AI gate."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(
        set_switch, tenant.tenant_id, uid, GLOBAL, body.off, body.reason
    )


@router.put("/packs/admin/ai-hub/agents/{agent_id}/switch")
async def put_agent_switch(
    agent_id: str, body: SwitchIn, request: Request
) -> dict[str, Any]:
    """Administrators: switch one agent off (or on), with a reason. Enforced by the AI gate."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(
        set_switch, tenant.tenant_id, uid, agent_id, body.off, body.reason
    )


@router.put("/packs/admin/ai-hub/items/{item_id:path}")
async def put_meta(item_id: str, body: MetaIn, request: Request) -> dict[str, Any]:
    """Administrators: name the owner and set the risk class of an agent, tool or prompt, with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(
        set_meta, tenant, uid, item_id, body.owner_id, body.risk_class, body.reason
    )


@router.get("/packs/admin/ai-hub/runs")
async def get_run_log(
    request: Request,
    q: str | None = None,
    agent: str | None = None,
    actor: str | None = None,
    outcome: str | None = None,
    grounding: str | None = None,
    days: int = 30,
    limit: int = 100,
) -> dict[str, Any]:
    """Administrators: the agent runs (ai_agent_run), searchable, with tools, grounding and the person's verdict."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(
        lambda: run_log(
            tenant,
            q=q,
            agent=agent,
            actor=actor,
            outcome=outcome,
            grounding=grounding,
            days=days,
            limit=limit,
        )
    )


@router.put("/packs/admin/ai-hub/feedback/{message_id}")
async def put_triage(
    message_id: str, body: TriageIn, request: Request
) -> dict[str, Any]:
    """Administrators: triage a rated answer (new, wrong, hallucination, dismissed, fixed) with a note."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(
        set_triage, tenant.tenant_id, uid, message_id, body.status, body.note
    )
