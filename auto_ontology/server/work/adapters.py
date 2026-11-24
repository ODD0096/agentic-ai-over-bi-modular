"""Legacy work in the Work read model (spec §5 "Legacy task adapters"; ADR-WORK-002).

Agent tasks (``agent_task``) and automation approvals (``automation_task``) stay where they are, in ``ecl_narrator``,
written only by their own modules. This module reads them into the same shape as a canonical work item, with
namespaced ids (``legacy-agent:12``, ``legacy-automation:7``), so Home, Work and the Cockpit show each piece of work
once. It never writes them: a legacy item's actions stay in ``/tasks`` and ``/automations`` (the read model says so
in ``legacy.open``), and an old ``approve`` is never presented as a decision gate.

Visibility is the legacy module's own rule (AC-32): an agent task for its maker or assignee, an automation task for
its owner, recipients and approvers; an administrator of the organisation sees all of them.
"""

from __future__ import annotations

import logging
from typing import Any

from auto_ontology.server import tenancy

logger = logging.getLogger(__name__)

AGENT_STATE = {"backlog": "DRAFT", "todo": "READY", "in_progress": "IN_PROGRESS", "in_review": "IN_REVIEW",
               "done": "COMPLETED", "canceled": "CANCELED"}
AGENT_RUN = {"idle": None, "queued": "QUEUED", "running": "RUNNING", "stopping": "RUNNING", "failed": "FAILED"}
AUTOMATION_STATE = {"queued": "READY", "running": "IN_PROGRESS", "awaiting_approval": "AWAITING_APPROVAL",
                    "approved": "COMPLETED", "delivered": "COMPLETED", "rejected": "COMPLETED",
                    "changes_requested": "WAITING_INPUT", "failed": "BLOCKED"}
PREFIX_AGENT = "legacy-agent:"
PREFIX_AUTOMATION = "legacy-automation:"


def _q(sql: str, args: tuple) -> list[dict[str, Any]]:
    from auto_ontology.server.ecl_dashboard import store as legacy  # noqa: PLC0415

    return legacy._q(sql, args) or []


def _ensure() -> bool:
    """The legacy tables exist once their modules started; until then there is nothing to adapt."""
    try:
        from auto_ontology.server.ecl_dashboard import agent_tasks, automation  # noqa: PLC0415

        agent_tasks._ensure()
        automation._ensure()
        return True
    except Exception as exc:  # noqa: BLE001 — legacy work unreadable: the canonical items still show
        logger.warning("Legacy work could not be read: %s", exc)
        return False


def _iso(v: Any) -> str | None:
    from .store import _jsonable  # noqa: PLC0415

    return None if v is None else _jsonable(v)


def agent_item(r: dict[str, Any]) -> dict[str, Any]:
    owner = r["assignee"] if r["assignee"] not in ("agent", "", None) else r["created_by"]
    run = AGENT_RUN.get(r.get("run_state") or "idle")
    if r.get("status") == "in_review":
        run = "READY_FOR_REVIEW"
    return {
        "id": f"{PREFIX_AGENT}{r['id']}", "tenant_id": r["tenant_id"], "type": "agent_task",
        "title": r["title"], "description": r.get("description") or "", "module_id": None, "project_id": None,
        "process_id": None, "step_instance_id": None, "state": AGENT_STATE.get(r["status"], "READY"),
        "priority": r.get("priority") or 0, "human_owner_id": owner, "assignee_role": None,
        "created_by": r["created_by"], "due_at": None, "labels": list(r.get("labels") or []),
        "readiness": {"QUEUED": "queued", "RUNNING": "preparing", "READY_FOR_REVIEW": "prepared",
                      "FAILED": "failed"}.get(run or "", "none"),
        "blocked_reason": r.get("run_error") or None, "impact": {}, "version": 0,
        "source_system": "legacy_agent_task", "source_id": str(r["id"]),
        "created_at": _iso(r.get("created_at")), "updated_at": _iso(r.get("updated_at")), "completed_at": None,
        "agent": {"run_state": run, "error": r.get("run_error") or None},
        "legacy": {"system": "agent_task", "status": r["status"], "open": f"/tasks?task={r['id']}",
                   "note": "An agent task: its run, review and approval stay in Tasks. Approving it there is not a "
                           "finance decision."},
    }


def automation_item(r: dict[str, Any]) -> dict[str, Any]:
    state = AUTOMATION_STATE.get(r["status"], "READY")
    return {
        "id": f"{PREFIX_AUTOMATION}{r['id']}", "tenant_id": r["tenant_id"], "type": "automation_report",
        "title": r["title"], "description": r.get("instruction") or "", "module_id": None, "project_id": None,
        "process_id": None, "step_instance_id": None, "state": state, "priority": 2 if state == "AWAITING_APPROVAL" else 3,
        "human_owner_id": (r.get("approvers") or [r["owner_id"]])[0] if state == "AWAITING_APPROVAL" else r["owner_id"],
        "assignee_role": None, "created_by": r["owner_id"], "due_at": _iso(r.get("due_at")),
        "labels": [r.get("kind") or "report"], "readiness": "prepared" if r.get("version_id") else "none",
        "blocked_reason": r.get("error") or None, "impact": {}, "version": 0,
        "source_system": "legacy_automation_task", "source_id": str(r["id"]),
        "created_at": _iso(r.get("created_at")), "updated_at": _iso(r.get("decided_at") or r.get("finished_at")
                                                                     or r.get("started_at") or r.get("created_at")),
        "completed_at": _iso(r.get("decided_at")),
        "agent": {"run_state": {"queued": "QUEUED", "running": "RUNNING", "failed": "FAILED"}.get(r["status"]),
                  "error": r.get("error") or None},
        "legacy": {"system": "automation_task", "status": r["status"], "open": "/automations",
                   "approvers": list(r.get("approvers") or []),
                   "note": "An automated report: its approval stays in Automations, with that module's own rules."},
    }


def items_for(tenant_id: str, user_id: str, *, include_all: bool = False, limit: int = 300) -> list[dict[str, Any]]:
    """The legacy work this person may see, in the read-model shape."""
    if not _ensure():
        return []
    admin = include_all and tenancy.is_org_admin(user_id, tenant_id)
    out: list[dict[str, Any]] = []
    if admin:
        agents = _q("SELECT * FROM agent_task WHERE tenant_id=%s ORDER BY updated_at DESC LIMIT %s", (tenant_id, limit))
        autos = _q("SELECT * FROM automation_task WHERE tenant_id=%s ORDER BY created_at DESC LIMIT %s", (tenant_id, limit))
    else:
        agents = _q("SELECT * FROM agent_task WHERE tenant_id=%s AND (created_by=%s OR assignee=%s) "
                    "ORDER BY updated_at DESC LIMIT %s", (tenant_id, user_id, user_id, limit))
        autos = _q("SELECT * FROM automation_task WHERE tenant_id=%s AND (owner_id=%s OR %s = ANY(recipients) "
                   "OR %s = ANY(approvers)) ORDER BY created_at DESC LIMIT %s",
                   (tenant_id, user_id, user_id, user_id, limit))
    out += [agent_item(r) for r in agents]
    out += [automation_item(r) for r in autos]
    return out


def get(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any] | None:
    """One legacy item, if this person may see it (else None: absent and denied look the same)."""
    if not _ensure():
        return None
    admin = tenancy.is_org_admin(user_id, tenant_id)
    try:
        if item_id.startswith(PREFIX_AGENT):
            rid = int(item_id[len(PREFIX_AGENT):])
            rs = _q("SELECT * FROM agent_task WHERE id=%s AND tenant_id=%s", (rid, tenant_id))
            if rs and (admin or user_id in (rs[0]["created_by"], rs[0]["assignee"])):
                return agent_item(rs[0])
        elif item_id.startswith(PREFIX_AUTOMATION):
            rid = int(item_id[len(PREFIX_AUTOMATION):])
            rs = _q("SELECT * FROM automation_task WHERE id=%s AND tenant_id=%s", (rid, tenant_id))
            if rs and (admin or user_id == rs[0]["owner_id"] or user_id in (rs[0]["recipients"] or [])
                       or user_id in (rs[0]["approvers"] or [])):
                return automation_item(rs[0])
    except ValueError:
        return None
    return None


def events(tenant_id: str, item_id: str) -> list[dict[str, Any]]:
    """The legacy item's own history, read-only, in the audit-trail shape (marked ``legacy``)."""
    out: list[dict[str, Any]] = []
    if item_id.startswith(PREFIX_AGENT):
        rid = int(item_id[len(PREFIX_AGENT):])
        for e in _q("SELECT id, kind, actor, tool, thought, ok, created_at FROM agent_task_event "
                    "WHERE task_id=%s AND tenant_id=%s ORDER BY id", (rid, tenant_id)):
            out.append({"id": f"agent_task_event:{e['id']}", "event_type": f"legacy_{e['kind']}",
                        "actor_type": "agent" if e["actor"] == "agent" else "human", "actor_id": e["actor"],
                        "reason": (e["thought"] or "")[:300], "payload": {"tool": e["tool"], "ok": e["ok"]},
                        "occurred_at": _iso(e["created_at"]), "legacy": True, "formal": False})
    elif item_id.startswith(PREFIX_AUTOMATION):
        rid = int(item_id[len(PREFIX_AUTOMATION):])
        for e in _q("SELECT id, at, user_id, action, detail FROM automation_audit WHERE task_id=%s AND tenant_id=%s "
                    "ORDER BY id", (rid, tenant_id)):
            out.append({"id": f"automation_audit:{e['id']}", "event_type": f"legacy_{e['action'].replace(' ', '_')}",
                        "actor_type": "system" if e["user_id"].startswith("system") else "human",
                        "actor_id": e["user_id"], "reason": (e["detail"] or "")[:300], "payload": {},
                        "occurred_at": _iso(e["at"]), "legacy": True, "formal": False})
    return out
