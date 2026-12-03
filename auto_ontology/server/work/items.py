"""Work items: the one canonical piece of human work, seen the same in Home, Work, the Cockpit and Projects (spec §5, §6.1).

A work item has exactly one accountable person (``human_owner_id``), or none while it waits in a group queue
(``assignee_role``) for someone holding that role to claim it. Agent work never writes the owner or the state
(ADR-WORK-003). Every change compares ``version`` (409 when someone changed it first) and appends a ``work_event`` in the
same transaction.

States (§6.1): DRAFT → READY → IN_PROGRESS → IN_REVIEW → COMPLETED, with WAITING_INPUT, BLOCKED and AWAITING_APPROVAL
on the way and CANCELED where policy allows. A drag on the board is a *requested* transition, checked here. An item
that belongs to a process step only moves between working states by hand; review, approval and completion come from
the step (a submitted form or a confirmed decision, :mod:`auto_ontology.server.work.runtime`).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import adapters, approvals, permissions, store

logger = logging.getLogger(__name__)

STATES = ("DRAFT", "READY", "IN_PROGRESS", "WAITING_INPUT", "BLOCKED", "IN_REVIEW", "AWAITING_APPROVAL", "COMPLETED",
          "CANCELED")
TERMINAL = frozenset({"COMPLETED", "CANCELED"})
OPEN = tuple(s for s in STATES if s not in TERMINAL)
STATE_LABEL = {"DRAFT": "Draft", "READY": "Ready", "IN_PROGRESS": "In progress", "WAITING_INPUT": "Waiting for input",
               "BLOCKED": "Blocked", "IN_REVIEW": "In review", "AWAITING_APPROVAL": "Awaiting approval",
               "COMPLETED": "Done", "CANCELED": "Canceled"}
#: the canonical state groups behind the counts (§3.2); the board itself draws lanes by who acts now (agent preparing,
#: needs you, waiting, done: owner decision of 12 Nov 2026, frontend/components/work/WorkBoard.tsx)
COLUMNS = (("backlog", "Draft", ("DRAFT",)), ("todo", "Ready", ("READY",)),
           ("in_progress", "In progress", ("IN_PROGRESS",)), ("waiting", "Waiting / blocked", ("WAITING_INPUT", "BLOCKED")),
           ("review", "In review", ("IN_REVIEW", "AWAITING_APPROVAL")), ("done", "Done", ("COMPLETED",)))
COLUMN_OF = {s: c for c, _, ss in COLUMNS for s in ss}
#: transitions a person may request on a standalone item
MANUAL = {
    "DRAFT": {"READY", "CANCELED"},
    "READY": {"DRAFT", "IN_PROGRESS", "WAITING_INPUT", "BLOCKED", "CANCELED"},
    "IN_PROGRESS": {"READY", "WAITING_INPUT", "BLOCKED", "IN_REVIEW", "CANCELED"},
    "WAITING_INPUT": {"IN_PROGRESS", "READY", "CANCELED"},
    "BLOCKED": {"IN_PROGRESS", "READY", "CANCELED"},
    "IN_REVIEW": {"IN_PROGRESS", "COMPLETED"},
}
#: on an item of a process step: only the working states (the step owns review, approval and completion)
PROCESS_MANUAL = {
    "READY": {"IN_PROGRESS", "WAITING_INPUT", "BLOCKED"},
    "IN_PROGRESS": {"READY", "WAITING_INPUT", "BLOCKED"},
    "WAITING_INPUT": {"IN_PROGRESS", "READY"},
    "BLOCKED": {"IN_PROGRESS", "READY"},
}
TYPES = ("task", "investigation", "form", "review", "decision", "approval", "exception", "evidence_request")
STANDALONE_TYPES = ("task", "investigation", "evidence_request")
PRIORITY_LABEL = {0: "No priority", 1: "Urgent", 2: "High", 3: "Medium", 4: "Low"}
MAX_SNOOZE_DAYS = 30


def now() -> datetime:
    return datetime.now(timezone.utc)


def correlation() -> str:
    return uuid.uuid4().hex


# ----------------------------------------------------------------------------------------------- people


def people(tenant_id: str) -> dict[str, dict[str, Any]]:
    """The organisation's people by id (name and email), for labels; nothing outside the organisation."""
    from auto_ontology.server.ecl_dashboard import canvas  # noqa: PLC0415

    members = tenancy.people_of(tenant_id)
    return {p["id"]: {"id": p["id"], "name": tenancy.display_name(p["name"], p["email"]), "email": p["email"]}
            for p in canvas.people() if p["id"] in members}


def role_label(tenant_id: str, user_id: str) -> str | None:
    """The person's Work role(s) in this organisation as words (``Head of FP&A``), or None."""
    labels = sorted(permissions.ROLES[r]["label"] for r in permissions.roles_of(tenant_id, user_id))
    return ", ".join(labels) or None


def label_actors(tenant_id: str, rows: list[dict[str, Any]], names: dict[str, dict[str, Any]] | None = None,
                 key: str = "actor_id") -> list[dict[str, Any]]:
    """Put ``actor_name`` (and, for a person, ``actor_role``) next to each row's raw actor id (UI/UX audit PR1/AD6),
    so a decision log or audit trail reads "Daan Kuipers (Head of FP&A)", not a Better Auth id."""
    names = people(tenant_id) if names is None else names
    roles: dict[str, str | None] = {}
    for r in rows:
        aid = r.get(key) or ""
        r["actor_name"] = actor_name(aid, names)
        if aid in names:
            if aid not in roles:
                roles[aid] = role_label(tenant_id, aid)
            r["actor_role"] = roles[aid]
        else:
            r["actor_role"] = None
    return rows


# ----------------------------------------------------------------------------------------------- reading


def _load(tenant_id: str, item_id: str) -> dict[str, Any] | None:
    return store.q("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s", (tenant_id, item_id), one=True)


def _assigned(tenant_id: str, item_id: str, user_id: str) -> bool:
    return bool(store.q("SELECT 1 FROM work_assignment WHERE tenant_id=%s AND work_item_id=%s AND actor_id=%s "
                        "AND revoked_at IS NULL LIMIT 1", (tenant_id, item_id, user_id)))


def _in_process(tenant_id: str, process_id: str | None, user_id: str) -> bool:
    if not process_id:
        return False
    return bool(store.q("""SELECT 1 FROM process_instance p WHERE p.tenant_id=%s AND p.id=%s AND (p.started_by=%s OR EXISTS (
                             SELECT 1 FROM work_item w WHERE w.tenant_id=p.tenant_id AND w.process_id=p.id
                              AND (w.human_owner_id=%s OR w.created_by=%s))) LIMIT 1""",
                        (tenant_id, process_id, user_id, user_id, user_id)))


#: a module's business super-approver sees and may decide every gate item of that module (FP&A spec v2.0 H2)
SUPER_APPROVER = {"budgeting_fpa": "fpa:gate:approve:any"}


def is_super_approver(item: dict[str, Any], perms: set[str]) -> bool:
    perm = SUPER_APPROVER.get(item.get("module_id") or "")
    return bool(perm and perm in perms)


def can_see(item: dict[str, Any], user_id: str, perms: set[str], roles: set[str]) -> bool:
    if {"work:admin", "audit:read_all"} & perms:
        return True
    if is_super_approver(item, perms):
        return True
    if user_id in (item["human_owner_id"], item["created_by"]):
        return True
    if item.get("assignee_role") and item["assignee_role"] in roles:
        return True
    return _assigned(item["tenant_id"], item["id"], user_id) or _in_process(item["tenant_id"], item.get("process_id"), user_id)


def get(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    """The item, if this person may see it; 404 otherwise (absent and denied look the same, §10.2)."""
    if item_id.startswith(("legacy-agent:", "legacy-automation:")):
        it = adapters.get(tenant_id, user_id, item_id)
        if not it:
            raise HTTPException(404, "No such work item")
        return it
    perms = permissions.permissions_of(tenant_id, user_id)
    if "work:read" not in perms:
        raise HTTPException(404, "No such work item")
    it = _load(tenant_id, item_id)
    if not it or not can_see(it, user_id, perms, permissions.roles_of(tenant_id, user_id)):
        raise HTTPException(404, "No such work item")
    return it


def is_legacy(item: dict[str, Any]) -> bool:
    return item.get("source_system", "").startswith("legacy_")


def _as_dt(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def priority_score(item: dict[str, Any], at: datetime | None = None) -> tuple[int, list[str]]:
    """A deterministic rank with its reasons (§3.1): urgency, stated priority, a decision waiting, a block, materiality
    and AI readiness. The reasons are shown; nothing here is a model's opinion."""
    at = at or now()
    score, why = 0, []
    due = _as_dt(item.get("due_at"))
    if due and item["state"] not in TERMINAL:
        hours = (due - at).total_seconds() / 3600
        if hours < 0:
            score += 40
            why.append(f"Overdue by {max(1, int(-hours // 24))} day{'s' if -hours >= 48 else ''}")
        elif hours <= 24:
            score += 25
            why.append("Due within a day")
        elif hours <= 72:
            score += 10
            why.append("Due within three days")
    done = item["state"] in TERMINAL
    p = 0 if done else item.get("priority") or 0  # a done item is no longer urgent (screen audit 20 Nov 2026)
    if p:
        score += {1: 30, 2: 20, 3: 10, 4: 5}.get(p, 0)
        why.append(PRIORITY_LABEL.get(p, ""))
    if item["state"] in ("AWAITING_APPROVAL", "IN_REVIEW"):
        score += 15
        why.append("Needs a decision" if item["state"] == "AWAITING_APPROVAL" else "Waiting for review")
    if item["state"] == "BLOCKED":
        score += 10
        why.append("Blocked")
    mat = (item.get("impact") or {}).get("materiality")
    if mat in ("high", "critical"):
        score += 15 if mat == "high" else 25
        why.append(f"Materiality: {mat}")
    if item.get("readiness") == "prepared":
        score += 5
        why.append("AI prepared")
    snoozed = _as_dt(item.get("snoozed_until"))
    if snoozed and snoozed > at:
        score -= 50
        why.append("Snoozed")
    return score, [w for w in why if w]


def present(item: dict[str, Any], user_id: str, perms: set[str], roles: set[str],
            names: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """The item as the screens show it: column, rank and why, and what this person may do with it."""
    score, why = priority_score(item)
    out = dict(item)
    out["column"] = COLUMN_OF.get(item["state"], "done" if item["state"] == "CANCELED" else "todo")
    out["state_label"] = STATE_LABEL.get(item["state"], item["state"])
    # urgency belongs to open work: a done or canceled item carries no priority label (screen audit 20 Nov 2026)
    out["priority_label"] = "" if item["state"] in TERMINAL else PRIORITY_LABEL.get(item.get("priority") or 0, "")
    out["score"] = score
    out["rank_reasons"] = why
    out["owner"] = (names or {}).get(item.get("human_owner_id") or "") if item.get("human_owner_id") else None
    out["allowed_actions"] = allowed_actions(item, user_id, perms, roles)
    out["mine"] = item.get("human_owner_id") == user_id or (not item.get("human_owner_id")
                                                            and item.get("assignee_role") in roles)
    return out


def allowed_actions(item: dict[str, Any], user_id: str, perms: set[str], roles: set[str]) -> list[str]:
    if is_legacy(item):
        return ["open_legacy"]
    acts: list[str] = []
    owner = item.get("human_owner_id")
    is_owner = owner == user_id
    manager = "work:assign" in perms
    if item["state"] in TERMINAL:
        return ["comment"] if "work:comment" in perms else []
    table = PROCESS_MANUAL if item.get("step_instance_id") else MANUAL
    if is_owner or manager:
        acts += [f"move:{s}" for s in sorted(table.get(item["state"], set()))
                 if s != "CANCELED" or item.get("created_by") == user_id or manager]
    if not owner and item.get("assignee_role") in roles:
        acts.append("claim")
    if manager or (is_owner and "work:delegate" in perms):
        acts.append("assign")
    if "work:comment" in perms:
        acts.append("comment")
    if "work:prepare_agent" in perms and (is_owner or manager):
        acts.append("prepare")
    if is_owner:
        acts.append("snooze")
    gate = (item.get("impact") or {}).get("gate")
    super_ok = bool(gate) and is_super_approver(item, perms) and not (item.get("impact") or {}).get("independent_signoff")
    if item.get("type") in ("decision", "approval") and item["state"] == "AWAITING_APPROVAL" and "work:decide" in perms \
            and (is_owner or (not owner and item.get("assignee_role") in roles) or super_ok):
        acts.append("decide")
    if item.get("type") in ("form", "review", "exception") and item["state"] not in TERMINAL and is_owner \
            and "process:submit" in perms:
        acts.append("submit")
    if "evidence:link" in perms:
        acts.append("link_document")
    return acts


def list_items(tenant_id: str, user_id: str, *, scope: str = "mine", state: str | None = None,
               module: str | None = None, priority: int | None = None, process_id: str | None = None,
               project_id: str | None = None, readiness: str | None = None, q: str | None = None,
               include_done: bool = True, include_legacy: bool = True) -> list[dict[str, Any]]:
    """Every item this person may see in ``scope``, canonical and legacy, each once, ranked (§3.2, AC-51)."""
    perms = permissions.permissions_of(tenant_id, user_id)
    if "work:read" not in perms:
        raise HTTPException(403, "You are not a member of this organisation.")
    roles = permissions.roles_of(tenant_id, user_id)
    if scope == "all" and not ({"work:admin", "audit:read_all"} & perms):
        raise HTTPException(403, "Only an administrator or auditor sees everyone's work.")
    where, args = ["w.tenant_id=%s"], [tenant_id]
    if scope == "mine":
        where.append("(w.human_owner_id=%s OR (w.human_owner_id IS NULL AND w.assignee_role = ANY(%s)))")
        args += [user_id, list(roles)]
    elif scope == "delegated":
        where.append("""EXISTS (SELECT 1 FROM work_assignment a WHERE a.tenant_id=w.tenant_id AND a.work_item_id=w.id
                         AND ((a.assigned_by=%s AND a.actor_id<>%s) OR (a.actor_id=%s AND a.assigned_by<>%s)))""")
        args += [user_id, user_id, user_id, user_id]
    elif scope == "agents":
        where.append("""EXISTS (SELECT 1 FROM agent_work_run r WHERE r.tenant_id=w.tenant_id AND r.work_item_id=w.id)""")
    elif scope == "team":
        where.append("""(w.human_owner_id=%s OR w.created_by=%s OR w.assignee_role = ANY(%s)
                         OR EXISTS (SELECT 1 FROM work_assignment a WHERE a.tenant_id=w.tenant_id AND a.work_item_id=w.id
                                     AND a.actor_id=%s AND a.revoked_at IS NULL)
                         OR w.process_id IN (SELECT w2.process_id FROM work_item w2 WHERE w2.tenant_id=w.tenant_id
                                              AND w2.process_id IS NOT NULL AND (w2.human_owner_id=%s OR w2.created_by=%s)))""")
        args += [user_id, user_id, list(roles), user_id, user_id, user_id]
    for col, val in (("state", state), ("module_id", module), ("process_id", process_id), ("project_id", project_id),
                     ("readiness", readiness)):
        if val:
            where.append(f"w.{col}=%s")
            args.append(val)
    if priority is not None:
        where.append("w.priority=%s")
        args.append(priority)
    if not include_done:
        where.append("w.state NOT IN ('COMPLETED','CANCELED')")
    if q:
        where.append("w.title ILIKE %s")
        args.append(f"%{q.strip()[:80]}%")
    rows = store.q(f"SELECT w.* FROM work_item w WHERE {' AND '.join(where)} ORDER BY w.updated_at DESC LIMIT 1000",
                   args)
    if scope in ("team", "agents"):
        rows = [r for r in rows if can_see(r, user_id, perms, roles)]
    legacy: list[dict[str, Any]] = []
    if include_legacy and not (module or process_id or project_id) and scope in ("mine", "all", "team", "agents"):
        legacy = adapters.items_for(tenant_id, user_id, include_all=scope == "all")
        if scope == "mine":
            legacy = [x for x in legacy if x["human_owner_id"] == user_id]
        if scope == "agents":
            legacy = [x for x in legacy if x["source_system"] == "legacy_agent_task"]
        if state:
            legacy = [x for x in legacy if x["state"] == state]
        if priority is not None:
            legacy = [x for x in legacy if x["priority"] == priority]
        if readiness:
            legacy = [x for x in legacy if x["readiness"] == readiness]
        if not include_done:
            legacy = [x for x in legacy if x["state"] not in TERMINAL]
        if q:
            legacy = [x for x in legacy if q.strip().lower() in x["title"].lower()]
    names = people(tenant_id)
    out = [present(r, user_id, perms, roles, names) for r in rows + legacy]
    approvals.enrich(tenant_id, out, names)
    out.sort(key=lambda x: (x["state"] in TERMINAL, -x["score"], x.get("due_at") or "9999", x["id"]))
    return out


def counts(items: list[dict[str, Any]]) -> dict[str, int]:
    c = {col: 0 for col, _, _ in COLUMNS}
    for it in items:
        if it["column"] in c:
            c[it["column"]] += 1
    return c


# ----------------------------------------------------------------------------------------------- writing


def notify(cur: Any, tenant_id: str, recipient: str | None, item_id: str | None, kind: str, body: str,
           dedup: str) -> None:
    if not recipient:
        return
    cur.execute("INSERT INTO work_notification (tenant_id, recipient_id, work_item_id, kind, body, dedup_key) "
                "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, dedup_key) DO NOTHING",
                (tenant_id, recipient, item_id, kind, body[:300], dedup))


def _locked(cur: Any, tenant_id: str, item_id: str, expected_version: int | None) -> dict[str, Any]:
    it = store.row(cur.execute("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s FOR UPDATE",
                               (tenant_id, item_id)).fetchone())
    if not it:
        raise HTTPException(404, "No such work item")
    if expected_version is not None and it["version"] != expected_version:
        raise HTTPException(409, f"Someone changed this item (version {it['version']}, you had {expected_version}). "
                                 "Refresh and try again.")
    return it


def _bump(cur: Any, tenant_id: str, item_id: str, sets: dict[str, Any]) -> dict[str, Any]:
    cols = ", ".join(f"{k}=%s" for k in sets)
    return store.row(cur.execute(f"UPDATE work_item SET {cols}{', ' if cols else ''}version=version+1, updated_at=now() "
                                 "WHERE tenant_id=%s AND id=%s RETURNING *",
                                 [*sets.values(), tenant_id, item_id]).fetchone())


def create(tenant_id: str, user_id: str, *, title: str, description: str = "", type_: str = "task",
           module_id: str | None = None, project_id: str | None = None, owner_id: str | None = None,
           due_at: str | None = None, priority: int = 0, labels: list[str] | None = None,
           impact: dict | None = None) -> dict[str, Any]:
    """A manual work item. Process items are made by the runtime, never through here."""
    perms = permissions.need(tenant_id, user_id, "work:create")
    title = (title or "").strip()
    if not 3 <= len(title) <= 200:
        raise HTTPException(422, "A title of 3 to 200 characters.")
    if type_ not in STANDALONE_TYPES:
        raise HTTPException(422, f"A manual item is one of {', '.join(STANDALONE_TYPES)}; decisions and approvals come "
                                 "from a process step.")
    tenant = tenancy._load(tenant_id)
    if module_id and (not tenant or module_id not in tenant.modules):
        raise HTTPException(422, "That module is not enabled for your organisation.")
    owner = owner_id or user_id
    if owner != user_id:
        if "work:assign" not in perms:
            raise HTTPException(403, "Assigning work to a colleague needs the permission work:assign.")
        if not permissions.is_member(tenant_id, owner):
            raise HTTPException(422, "The owner must be a member of your organisation.")
    if project_id and not store.q("SELECT 1 FROM work_project WHERE tenant_id=%s AND id=%s", (tenant_id, project_id)):
        raise HTTPException(404, "No such project")
    if priority not in PRIORITY_LABEL:
        raise HTTPException(422, "Priority is 0 (none) to 4 (low).")
    cid = correlation()
    with store.tx() as cur:
        it = store.row(cur.execute(
            """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, state, priority,
                   human_owner_id, created_by, due_at, labels, impact, source_system, source_id)
               VALUES (%s,%s,%s,%s,%s,%s,'READY',%s,%s,%s,%s,%s,%s,'frontier',%s) RETURNING *""",
            (tenant_id, type_, title, description.strip()[:4000], module_id, project_id, priority, owner, user_id,
             due_at, [str(x)[:40] for x in (labels or [])][:8], store.j(impact or {}), f"manual:{cid}")).fetchone())
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
                    "VALUES (%s,%s,'human',%s,'accountable',%s)", (tenant_id, it["id"], owner, user_id))
        store.event(cur, tenant_id, "task_created", actor_type="human", actor_id=user_id, correlation_id=cid,
                    work_item_id=it["id"], after_state=it["state"], payload={"title": title, "owner": owner, "type": type_})
        if owner != user_id:
            notify(cur, tenant_id, owner, it["id"], "assigned", f"New work for you: {title}", f"assigned:{it['id']}:{owner}")
    return it


def transition(tenant_id: str, user_id: str, item_id: str, to: str, expected_version: int,
               reason: str | None = None) -> dict[str, Any]:
    if to not in STATES:
        raise HTTPException(422, f"Unknown state {to}.")
    perms = permissions.permissions_of(tenant_id, user_id)
    get(tenant_id, user_id, item_id)  # 404 unless visible
    if item_id.startswith("legacy-"):
        raise HTTPException(409, "A legacy item is changed in its own screen (Tasks or Automations).")
    with store.tx() as cur:
        it = _locked(cur, tenant_id, item_id, expected_version)
        manager = "work:assign" in perms
        if not (it["human_owner_id"] == user_id or manager):
            raise HTTPException(403, "Only the item's owner or a manager moves it.")
        table = PROCESS_MANUAL if it["step_instance_id"] else MANUAL
        if to not in table.get(it["state"], set()):
            hint = (" Review, approval and completion of a process step come from the step itself." if it["step_instance_id"]
                    else "")
            raise HTTPException(422, f"{STATE_LABEL[it['state']]} cannot move to {STATE_LABEL[to]} here.{hint}")
        if to == "CANCELED":
            if not (it["created_by"] == user_id or manager):
                raise HTTPException(403, "Only whoever created the item, or a manager, cancels it.")
            if len((reason or "").strip()) < 5:
                raise HTTPException(422, "Give a reason to cancel (at least 5 characters).")
        if to in ("BLOCKED", "WAITING_INPUT") and len((reason or "").strip()) < 3:
            raise HTTPException(422, "Say what it waits for or what blocks it.")
        sets: dict[str, Any] = {"state": to}
        if to in ("BLOCKED", "WAITING_INPUT"):
            sets["blocked_reason"] = reason.strip()[:300]
        elif it["blocked_reason"]:
            sets["blocked_reason"] = None
        if to in TERMINAL:
            sets["completed_at"] = now()
        new = _bump(cur, tenant_id, item_id, sets)
        store.event(cur, tenant_id, "state_changed", actor_type="human", actor_id=user_id, correlation_id=correlation(),
                    work_item_id=item_id, process_id=it["process_id"], before_state=it["state"], after_state=to,
                    reason=(reason or "").strip() or None)
    return new


def assign(tenant_id: str, user_id: str, item_id: str, to_user: str, reason: str, expected_version: int) -> dict[str, Any]:
    """Hand the item to a colleague (§8.1). The history keeps every earlier owner: the old assignment is revoked,
    never overwritten."""
    perms = permissions.permissions_of(tenant_id, user_id)
    get(tenant_id, user_id, item_id)
    if item_id.startswith("legacy-"):
        raise HTTPException(409, "A legacy item is reassigned in its own screen.")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters): delegation is traceable.")
    if not permissions.is_member(tenant_id, to_user):
        raise HTTPException(422, "The new owner must be a member of your organisation.")
    with store.tx() as cur:
        it = _locked(cur, tenant_id, item_id, expected_version)
        if it["state"] in TERMINAL:
            raise HTTPException(409, "A finished item is not reassigned.")
        owner = it["human_owner_id"]
        if not ("work:assign" in perms or (owner == user_id and "work:delegate" in perms)):
            raise HTTPException(403, "Reassigning needs work:assign, or work:delegate as the item's owner.")
        if it["assignee_role"] and it["assignee_role"] not in permissions.roles_of(tenant_id, to_user):
            raise HTTPException(422, f"This step needs the role {permissions.ROLES.get(it['assignee_role'], {}).get('label', it['assignee_role'])}: "
                                     "the new owner does not hold it.")
        if to_user == owner:
            raise HTTPException(409, "That person already owns it.")
        cur.execute("UPDATE work_assignment SET revoked_at=now() WHERE tenant_id=%s AND work_item_id=%s "
                    "AND responsibility='accountable' AND revoked_at IS NULL", (tenant_id, item_id))
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by, "
                    "delegation_reason) VALUES (%s,%s,'human',%s,'accountable',%s,%s)",
                    (tenant_id, item_id, to_user, user_id, reason.strip()[:300]))
        new = _bump(cur, tenant_id, item_id, {"human_owner_id": to_user})
        store.event(cur, tenant_id, "delegated" if owner == user_id else "assigned", actor_type="human", actor_id=user_id,
                    correlation_id=correlation(), work_item_id=item_id, process_id=it["process_id"],
                    reason=reason.strip(), payload={"from": owner, "to": to_user})
        notify(cur, tenant_id, to_user, item_id, "assigned", f"Assigned to you: {it['title']}",
               f"assigned:{item_id}:{to_user}:{new['version']}")
    return new


def claim(tenant_id: str, user_id: str, item_id: str, expected_version: int) -> dict[str, Any]:
    """Take an item from a group queue: only someone holding the step's role."""
    get(tenant_id, user_id, item_id)
    with store.tx() as cur:
        it = _locked(cur, tenant_id, item_id, expected_version)
        if it["human_owner_id"]:
            raise HTTPException(409, "Someone already owns this item.")
        if not it["assignee_role"] or it["assignee_role"] not in permissions.roles_of(tenant_id, user_id):
            raise HTTPException(403, "Only someone holding this step's role claims it.")
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
                    "VALUES (%s,%s,'human',%s,'accountable',%s)", (tenant_id, item_id, user_id, user_id))
        new = _bump(cur, tenant_id, item_id, {"human_owner_id": user_id})
        store.event(cur, tenant_id, "claimed", actor_type="human", actor_id=user_id, correlation_id=correlation(),
                    work_item_id=item_id, process_id=it["process_id"], payload={"role": it["assignee_role"]})
    return new


def comment(tenant_id: str, user_id: str, item_id: str, body: str, mentions: list[str] | None = None) -> dict[str, Any]:
    permissions.need(tenant_id, user_id, "work:comment")
    it = get(tenant_id, user_id, item_id)
    if is_legacy(it):
        raise HTTPException(409, "Comment on a legacy item in its own screen.")
    body = (body or "").strip()
    if not 1 <= len(body) <= 4000:
        raise HTTPException(422, "A comment of 1 to 4,000 characters.")
    members = tenancy.people_of(tenant_id)
    ms = [m for m in dict.fromkeys(mentions or []) if m in members and m != user_id][:10]
    with store.tx() as cur:
        c = store.row(cur.execute("INSERT INTO work_comment (tenant_id, work_item_id, author_id, body, mentions) "
                                  "VALUES (%s,%s,%s,%s,%s) RETURNING *", (tenant_id, item_id, user_id, body, ms)).fetchone())
        store.event(cur, tenant_id, "commented", actor_type="human", actor_id=user_id, correlation_id=correlation(),
                    work_item_id=item_id, process_id=it["process_id"], payload={"comment_id": c["id"], "mentions": ms})
        for m in ms:
            notify(cur, tenant_id, m, item_id, "mention", f"You were mentioned on: {it['title']}", f"mention:{c['id']}:{m}")
    return c


def snooze(tenant_id: str, user_id: str, item_id: str, until: str, reason: str | None,
           expected_version: int) -> dict[str, Any]:
    """Put an item out of the way until a date (its owner only). An item with a deadline needs a reason (§3.3)."""
    get(tenant_id, user_id, item_id)
    when = _as_dt(until)
    if not when or when <= now() or when > now() + timedelta(days=MAX_SNOOZE_DAYS):
        raise HTTPException(422, f"Snooze until a moment within the next {MAX_SNOOZE_DAYS} days.")
    with store.tx() as cur:
        it = _locked(cur, tenant_id, item_id, expected_version)
        if it["human_owner_id"] != user_id:
            raise HTTPException(403, "Only the owner snoozes an item.")
        if it["due_at"] and len((reason or "").strip()) < 5:
            raise HTTPException(422, "This item has a deadline: give a reason to snooze it.")
        new = _bump(cur, tenant_id, item_id, {"snoozed_until": when})
        store.event(cur, tenant_id, "snoozed", actor_type="human", actor_id=user_id, correlation_id=correlation(),
                    work_item_id=item_id, reason=(reason or "").strip() or None, payload={"until": when})
    return new


def history(tenant_id: str, user_id: str, item_id: str, *, actor_type: str | None = None,
            event_type: str | None = None, cursor: int | None = None, limit: int = 100) -> dict[str, Any]:
    """The audit trail of one item (§9.10): canonical events, then the legacy module's own history read-only."""
    it = get(tenant_id, user_id, item_id)
    permissions.need(tenant_id, user_id, "audit:read")
    if is_legacy(it):
        evs = adapters.events(tenant_id, item_id)
        return {"events": evs, "next": None, "legacy": True}
    where, args = ["tenant_id=%s", "(work_item_id=%s OR (process_id IS NOT NULL AND process_id=%s AND work_item_id IS NULL))"], \
        [tenant_id, item_id, it.get("process_id")]
    if actor_type:
        where.append("actor_type=%s")
        args.append(actor_type)
    if event_type:
        where.append("event_type=%s")
        args.append(event_type)
    if cursor:
        where.append("id>%s")
        args.append(cursor)
    evs = store.q(f"SELECT * FROM work_event WHERE {' AND '.join(where)} ORDER BY id LIMIT %s", [*args, limit + 1])
    nxt = evs[limit]["id"] if len(evs) > limit else None
    evs = evs[:limit]
    names = people(tenant_id)
    for e in evs:
        e["formal"] = e["event_type"] not in ("commented",)
        e["legacy"] = False
        e["actor_name"] = actor_name(e["actor_id"], names)
        if e.get("on_behalf_of"):
            e["on_behalf_of"] = actor_name(e["on_behalf_of"], names)
    if not cursor and actor_type in (None, "agent") and not event_type:
        evs = sorted([*evs, *agent_runs(tenant_id, item_id, it.get("process_id"), names)],
                     key=lambda e: str(e["occurred_at"]))
    return {"events": evs, "next": nxt, "legacy": False}


def agent_runs(tenant_id: str, item_id: str, process_id: Any, names: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The registered agents' model runs on this item (``ai_agent_run``), as audit events every member sees."""
    from auto_ontology.server import agents_registry  # noqa: PLC0415

    try:
        rows = [*agents_registry.STORE.runs(tenant_id, subject_id=str(item_id), limit=50),
                *(agents_registry.STORE.runs(tenant_id, subject_id=str(process_id), limit=50) if process_id else [])]
    except Exception as exc:  # noqa: BLE001 — the trail still shows its events
        logger.info("agent runs unavailable for %s: %s", item_id, exc)
        return []
    return [{"id": f"run-{r['id']}", "table": "ai_agent_run", "row_id": r["id"], "event_type": "agent_run",
             "actor_type": "agent", "actor_id": f"agent:{r['agent_id']}",
             "actor_name": agents_registry.name_of(r["agent_id"]),
             "on_behalf_of": actor_name(r["actor_id"], names) if r.get("actor_id") else None,
             "occurred_at": r["started_at"], "formal": True, "legacy": False,
             "before_state": None, "after_state": "failed" if r["failed"] else "answered",
             "reason": None, "agent_id": r["agent_id"], "model": r.get("model"), "payload": {},
             "tokens": int(r["input_tokens"]) + int(r["output_tokens"]), "duration_ms": r.get("duration_ms")}
            for r in rows]


def actor_name(actor_id: str, names: dict[str, dict[str, Any]]) -> str:
    """A person's name, or what a system or agent actor is (agent:work_preparer → Agent work preparer)."""
    if actor_id in names:
        return names[actor_id]["name"]
    if ":" in actor_id:
        kind, what = actor_id.split(":", 1)
        return f"{kind.title()} {what.replace('_', ' ')}"
    return actor_id


def notifications(tenant_id: str, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
    """The person's own in-app notifications, newest first, each with where it opens (H5 FF-H5-01): its own link (a
    Chief of Staff answer's conversation) or its work item."""
    out = store.q("SELECT * FROM work_notification WHERE tenant_id=%s AND recipient_id=%s ORDER BY id DESC LIMIT %s",
                  (tenant_id, user_id, limit))
    for n in out:
        n["href"] = n.get("href") or (f"/work/items/{n['work_item_id']}" if n.get("work_item_id") else None)
    return out


def unread(tenant_id: str, user_id: str) -> int:
    r = store.q("SELECT count(*) AS n FROM work_notification WHERE tenant_id=%s AND recipient_id=%s AND read_at IS NULL",
                (tenant_id, user_id), one=True)
    return int((r or {}).get("n") or 0)


def notify_user(tenant_id: str, recipient: str, kind: str, body: str, href: str | None, dedup: str) -> None:
    """One in-app notification for one person, outside a work transaction (a Chief of Staff answer ready while they
    were away). Written once per *dedup*."""
    with store.tx() as cur:
        cur.execute("INSERT INTO work_notification (tenant_id, recipient_id, work_item_id, kind, body, dedup_key, href) "
                    "VALUES (%s,%s,NULL,%s,%s,%s,%s) ON CONFLICT (tenant_id, dedup_key) DO NOTHING",
                    (tenant_id, recipient, kind, body[:300], dedup, href))
