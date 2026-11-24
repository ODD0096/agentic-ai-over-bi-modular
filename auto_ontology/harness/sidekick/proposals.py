"""What the Sidekick proposes, and what happens when the person keeps it (ADR-21 §1, §3).

The agent only records a proposal (capability ``sidekick.propose``, authority ``propose``, idempotent) and pauses the
run on an approval card. Nothing is created by the agent: when the person presses *Keep*, :func:`decide` runs the
app's own create function **as that person** (their permissions apply), stores the result on the proposal and only
then resumes the run. *Discard* resumes it with the refusal. A proposal can be decided once.

Kinds built: a task (``work.items.create``), a dashboard (``packs.custom.compose``), a personal memory
(``personal._upsert``) and a document of the conversation (a download of ``chat.export``; nothing is stored). A project
and a saved scenario need their own wizards and permission checks first; they are shown in Admin as not yet active.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from auto_ontology.harness.contracts import EvidenceRef, ServerContext, StrictInput
from auto_ontology.harness.gateway import CapabilityError, CapabilitySpec, Gateway

Kind = Literal["task", "dashboard", "memory", "document"]

_DDL = """
CREATE TABLE IF NOT EXISTS {s}.sidekick_proposal (
    id text PRIMARY KEY,
    thread_id text NOT NULL,
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    kind text NOT NULL,
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    result jsonb,
    decided_by text,
    decided_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sidekick_proposal_thread ON {s}.sidekick_proposal (thread_id);
"""


def _store() -> Any:
    from auto_ontology.harness.rag import store  # noqa: PLC0415

    store.ensure_ledger()
    key = (store.schema_name(), "sidekick_proposal")
    if key not in store._ready:  # noqa: SLF001
        store._run_ddl(_DDL)  # noqa: SLF001
        store._ready.add(key)  # noqa: SLF001
    return store


class ProposeIn(StrictInput):
    run: str = Field(pattern=r"^sk_[0-9a-f]{32}$")
    kind: Kind
    payload: dict[str, Any] = Field(default_factory=dict)


class ProposeOut(BaseModel):
    proposal_id: str
    kind: Kind
    summary: str


def _summary(kind: str, p: dict[str, Any]) -> str:
    if kind == "task":
        who = f" for {p['owner']}" if p.get("owner") else ""
        due = f", due {p['due']}" if p.get("due") else ""
        return f"Draft task{who}: {p.get('title', '')}{due}"
    if kind == "dashboard":
        return f"Draft dashboard: {p.get('description', '')[:120]}"
    if kind == "memory":
        return f"Remember: {p.get('text', '')[:120]}"
    return f"Document of this conversation ({p.get('format', '')})"


def _check(ctx: ServerContext, kind: str, p: dict[str, Any]) -> dict[str, Any]:
    """The proposal as it will be shown, checked against Admin before anything is recorded."""
    from auto_ontology.harness.sidekick import settings  # noqa: PLC0415

    cfg = settings.values(ctx.tenant_id)

    def text(key: str, lo: int, hi: int) -> str:
        v = " ".join(str(p.get(key) or "").split())
        if not lo <= len(v) <= hi:
            raise CapabilityError(f"{kind}: {key} of {lo} to {hi} characters", "failed")
        return v

    if kind == "task":
        if not cfg["tasks.enabled"]:
            raise CapabilityError("draft tasks are switched off (Admin → Work)", "denied")
        owner = str(p.get("owner") or "").strip() or None
        if owner and owner != ctx.user_id and not cfg["tasks.assign_others"]:
            raise CapabilityError("draft tasks for others are switched off (Admin → Work)", "denied")
        return {"title": text("title", 3, 200), "description": str(p.get("description") or "")[:2000], "owner": owner,
                "due": str(p.get("due") or "")[:10] or None}
    if kind == "dashboard":
        if not cfg["dashboards.enabled"]:
            raise CapabilityError("draft dashboards are switched off (Admin → Dashboards)", "denied")
        return {"description": text("description", 10, 600), "period": str(p.get("period") or "")[:20]}
    if kind == "memory":
        if cfg["memory.learn"] == "off" or not cfg["memory.use"]:
            raise CapabilityError("learning memories is switched off (Admin → Memory)", "denied")
        return {"text": text("text", 2, 300)}
    if not cfg["docs_out.enabled"]:
        raise CapabilityError("drafting documents is switched off (Admin → Documents)", "denied")
    fmt = str(p.get("format") or "").lower()
    if fmt not in cfg["docs_out.formats"]:
        raise CapabilityError(f"format {fmt or '?'} is not allowed (Admin → Documents)", "denied")
    if not ctx.conversation_id:
        raise CapabilityError("a document is made of a saved conversation", "failed")
    return {"format": fmt, "conversation_id": ctx.conversation_id}


def propose(ctx: ServerContext, inp: ProposeIn) -> tuple[ProposeOut, list[EvidenceRef]]:
    payload = _check(ctx, inp.kind, inp.payload)
    pid = f"pr_{uuid.uuid4().hex}"
    store = _store()
    with store.connect(autocommit=True) as c:
        owned = c.execute(
            store.sql.SQL("SELECT 1 FROM {} WHERE thread_id=%s AND tenant_id=%s AND user_id=%s").format(
                store.q("sidekick_run")),
            (inp.run, ctx.tenant_id, ctx.user_id),
        ).fetchone()
        if owned is None:
            raise CapabilityError("not a run of this person", "denied")
        c.execute(
            store.sql.SQL(
                "INSERT INTO {} (id, thread_id, tenant_id, user_id, kind, payload) VALUES (%s,%s,%s,%s,%s,%s::jsonb)"
            ).format(store.q("sidekick_proposal")),
            (pid, inp.run, ctx.tenant_id, ctx.user_id, inp.kind, json.dumps(payload)),
        )
    return ProposeOut(proposal_id=pid, kind=inp.kind, summary=_summary(inp.kind, payload)), [
        EvidenceRef(kind="insufficient_evidence", ref=f"proposal:{pid}")]


def register(gw: Gateway) -> Gateway:
    gw.register(CapabilitySpec(
        "sidekick.propose", "1.0.0", "propose",
        "Record a draft (task, dashboard, memory, document) for the person to keep or discard; creates nothing.",
        ProposeIn, ProposeOut, propose, timeout_s=10))
    return gw


# --------------------------------------------------------------------------- the person's decision


class DecisionError(Exception):
    pass


def get(proposal_id: str, tenant_id: str, user_id: str) -> dict[str, Any] | None:
    store = _store()
    with store.connect() as c:
        row = c.execute(
            store.sql.SQL("SELECT id, thread_id, kind, payload, status, result FROM {} "
                          "WHERE id=%s AND tenant_id=%s AND user_id=%s").format(store.q("sidekick_proposal")),
            (proposal_id, tenant_id, user_id),
        ).fetchone()
    if row is None:
        return None
    return {"id": row[0], "thread_id": row[1], "kind": row[2], "payload": row[3], "status": row[4], "result": row[5]}


def _create(ctx: ServerContext, kind: str, p: dict[str, Any], lang: str) -> dict[str, Any]:
    """The app's own create function, run as the person who pressed Keep."""
    from fastapi import HTTPException  # noqa: PLC0415

    try:
        if kind == "task":
            from auto_ontology.server.work import items  # noqa: PLC0415

            row = items.create(ctx.tenant_id, ctx.user_id, title=p["title"], description=p.get("description") or "",
                               owner_id=p.get("owner"), due_at=p.get("due"), labels=["sidekick"])
            return {"work_item_id": row.get("id"), "title": p["title"], "link": f"/work?item={row.get('id')}"}
        if kind == "dashboard":
            from auto_ontology.server.packs import custom  # noqa: PLC0415

            out = custom.compose(ctx.tenant, ctx.user_id, p["description"], p.get("period") or "", {})
            did = out.get("id") or (out.get("dashboard") or {}).get("id")
            return {"dashboard_id": did, "link": f"/dashboards/custom/{did}" if did else None}
        if kind == "memory":
            from auto_ontology.server.ecl_dashboard import personal  # noqa: PLC0415

            row = personal._upsert(ctx.user_id, "personal", p["text"], "other", "", "active",  # noqa: SLF001
                                   bool(personal._SENSITIVE.search(p["text"])), "sidekick", ctx.tenant_id)  # noqa: SLF001
            if row is None:
                raise DecisionError("This memory exists already, or the limit of 200 is reached.")
            return {"memory_id": row.get("id")}
        cid = p["conversation_id"]
        return {"link": f"/api/chat/export?conversation_id={cid}&format={p['format']}&lang={lang}",
                "note": "made when you open it; nothing is stored"}
    except HTTPException as exc:
        detail = exc.detail.get("message") if isinstance(exc.detail, dict) else exc.detail
        raise DecisionError(str(detail)[:300]) from exc


def decide(ctx: ServerContext, proposal_id: str, keep: bool, lang: str = "en") -> dict[str, Any]:
    """The person keeps or discards a proposal of their own run, once. Keep runs the create function as them."""
    pr = get(proposal_id, ctx.tenant_id, ctx.user_id)
    if pr is None:
        raise DecisionError("No such proposal of yours.")
    if pr["status"] != "pending":
        raise DecisionError(f"This proposal was already {pr['status']}.")
    store = _store()
    table = store.q("sidekick_proposal")
    with store.connect(autocommit=True) as c:  # claim it first: two clicks never create twice
        cur = c.execute(store.sql.SQL("UPDATE {} SET status='deciding' WHERE id=%s AND status='pending'").format(table),
                        (proposal_id,))
        if cur.rowcount != 1:
            raise DecisionError("This proposal is being decided elsewhere.")
    status, result = "discarded", None
    try:
        if keep:
            result = _create(ctx, pr["kind"], pr["payload"], lang)
            status = "kept"
    except BaseException:
        with store.connect(autocommit=True) as c:
            c.execute(store.sql.SQL("UPDATE {} SET status='pending' WHERE id=%s").format(table), (proposal_id,))
        raise
    with store.connect(autocommit=True) as c:
        c.execute(
            store.sql.SQL("UPDATE {} SET status=%s, result=%s::jsonb, decided_by=%s, decided_at=now() "
                          "WHERE id=%s").format(table),
            (status, json.dumps(result, default=str), ctx.user_id, proposal_id),
        )
    return {**pr, "status": status, "result": result}
