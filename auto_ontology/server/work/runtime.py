"""The process runtime: Frontier's typed, deterministic step engine on PostgreSQL (spec §7.3; ADR-WORK-001).

One interface, the seam where a durable engine (Temporal or Flowable, after the POC) would take over:

    start(tenant, person, template, title, setup, project)   a process from the latest published version
    submit(tenant, person, process, step, data, version)     a form or review step done by its owner
    complete_route(cur, …)                                   a confirmed decision moving the process on (decisions.py)
    tick()                                                   the worker: runs system and agent steps from the outbox

Every transition commits the step change, the work item change, the ``work_event`` rows and any ``work_outbox`` rows
in one transaction. System and agent steps never run inside a person's request: they are outbox jobs, picked up after
commit by the worker (an advisory lock makes it one worker per database), retried with backoff and, when exhausted,
turned into an incident item for an administrator. A human step is a row that waits: it survives any restart (AC-14).
A step that is entered more than ``MAX_ITERATIONS`` times stops the process for an administrator (a bounded loop).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import advisory_locks, tenancy

from . import forms, gates, items, permissions, store, templates

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
LOCK_KEY = advisory_locks.WORK_RUNTIME


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ----------------------------------------------------------------------------------------------- reading


def version(tenant_id: str, version_id: str) -> dict[str, Any]:
    v = store.q("SELECT * FROM process_template_version WHERE tenant_id=%s AND id=%s", (tenant_id, version_id), one=True)
    if not v:
        raise HTTPException(404, "No such template version")
    return v


def _step_def(defn: dict[str, Any], key: str) -> dict[str, Any]:
    for s in defn["steps"]:
        if s["key"] == key:
            return s
    raise KeyError(key)


def can_see_process(tenant_id: str, user_id: str, proc: dict[str, Any]) -> bool:
    perms = permissions.permissions_of(tenant_id, user_id)
    if {"work:admin", "audit:read_all"} & perms:
        return True
    if "process:read" not in perms:
        return False
    super_mods = [m for m, perm in items.SUPER_APPROVER.items() if perm in perms]
    if super_mods:  # a module's super-approver (the FP&A Head) sees every process of that module
        mod = proc.get("module_id") or (store.q(
            "SELECT definition->>'module_id' AS m FROM process_template_version WHERE tenant_id=%s AND id=%s",
            (tenant_id, proc["template_version_id"]), one=True) or {}).get("m")
        if mod in super_mods:
            return True
    if proc["started_by"] == user_id:
        return True
    roles = list(permissions.roles_of(tenant_id, user_id))
    return bool(store.q("""SELECT 1 FROM work_item w WHERE w.tenant_id=%s AND w.process_id=%s AND (w.human_owner_id=%s
                            OR w.created_by=%s OR (w.human_owner_id IS NULL AND w.assignee_role = ANY(%s))
                            OR EXISTS (SELECT 1 FROM work_assignment a WHERE a.tenant_id=w.tenant_id AND a.work_item_id=w.id
                                        AND a.actor_id=%s)) LIMIT 1""",
                        (tenant_id, proc["id"], user_id, user_id, roles, user_id)))


def get_process(tenant_id: str, user_id: str, process_id: str) -> dict[str, Any]:
    p = store.q("SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s", (tenant_id, process_id), one=True)
    if not p or not can_see_process(tenant_id, user_id, p):
        raise HTTPException(404, "No such process")
    return p


def view(tenant_id: str, user_id: str, process_id: str) -> dict[str, Any]:
    """The process workspace (§3.4): the pinned definition, each step's state, the items and decisions."""
    p = get_process(tenant_id, user_id, process_id)
    v = version(tenant_id, p["template_version_id"])
    steps = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s ORDER BY started_at, id",
                    (tenant_id, process_id))
    its = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s ORDER BY created_at", (tenant_id, process_id))
    decs = store.q("SELECT id, work_item_id, option_key, route_key, actor_id, rationale, decided_at FROM decision_record "
                   "WHERE tenant_id=%s AND process_id=%s ORDER BY decided_at", (tenant_id, process_id))
    names = items.people(tenant_id)
    perms = permissions.permissions_of(tenant_id, user_id)
    roles = permissions.roles_of(tenant_id, user_id)
    latest: dict[str, dict[str, Any]] = {}
    for s in steps:
        latest[s["step_key"]] = s
    graph = []
    for s in v["definition"]["steps"]:
        cur = latest.get(s["key"])
        graph.append({"key": s["key"], "type": s["type"], "title": s.get("title") or templates.STEP_LABEL[s["type"]],
                      "targets": templates.targets(s), "role": (s.get("assignee") or {}).get("role"),
                      "role_label": permissions.ROLES.get((s.get("assignee") or {}).get("role") or "", {}).get("label"),
                      "status": cur["status"] if cur else "not_started", "iteration": cur["iteration"] if cur else 0})
    project = store.q("SELECT id, name FROM work_project WHERE tenant_id=%s AND id=%s", (tenant_id, p["project_id"]),
                      one=True) if p["project_id"] else None
    from . import gate_review  # noqa: PLC0415

    reviews = gate_review.for_process(tenant_id, process_id)
    for r in reviews:
        r["label"] = gate_review.label(r)
    return {"reviews": reviews, "stages": stages(tenant_id, p, v["definition"]),
            "process": p, "template": {"id": v["template_id"], "version": v["version"], "version_id": v["id"],
                                        "hash": v["hash"], "title": v["definition"].get("title"),
                                        "module_id": v["definition"].get("module_id")},
            "project": project, "graph": graph, "steps": steps,
            "items": [items.present(i, user_id, perms, roles, names) for i in its if items.can_see(i, user_id, perms, roles)
                      or p["started_by"] == user_id],
            "decisions": decs, "started_by": names.get(p["started_by"]) or {"id": p["started_by"]}}


def _gate_marks(tenant_id: str, process_id: str) -> dict[str, dict[str, Any]]:
    """The latest final agent review per gate step instance: what a stage shows (check, advisory, blocker)."""
    out: dict[str, dict[str, Any]] = {}
    for r in store.q("""SELECT q.step_instance_id, q.gate_id, q.status AS request_status, v.status AS review_status,
                               v.id AS review_id, jsonb_array_length(v.findings) AS findings,
                               (SELECT action FROM gate_resolution g WHERE g.tenant_id=q.tenant_id AND g.request_id=q.id
                                 ORDER BY g.created_at DESC LIMIT 1) AS resolution
                          FROM gate_review_request q LEFT JOIN gate_review v ON v.tenant_id=q.tenant_id AND v.id=q.result_id
                         WHERE q.tenant_id=%s AND q.process_id=%s ORDER BY q.created_at, q.id""", (tenant_id, process_id)):
        out[r["step_instance_id"]] = r
    return out


def _mark(r: dict[str, Any] | None, step_status: str | None) -> str | None:
    """pending (a person decides), running, passed, advisory, blocked, unavailable, stale — or None (no gate yet)."""
    if r is None:
        return "pending" if step_status in ("waiting",) else None
    if r["resolution"] == "accept_advisory":
        return "accepted"
    if r["request_status"] in ("queued", "running"):
        return "running"
    if r["request_status"] == "unavailable":
        return "unavailable"
    if r["request_status"] == "stale":
        return "stale"
    return {"PASS": "passed", "ADVISORY": "advisory", "BLOCKER": "blocked"}.get(r["review_status"] or "", None)


def stages(tenant_id: str, proc: dict[str, Any], definition: dict[str, Any]) -> list[dict[str, Any]]:
    """The process as a line of stages for a card (START and END left out). Steps that share a ``stage`` label are one
    business stage (its work and its gate); otherwise each step is a stage. Each stage: title, who does it, its state
    now — done, current, blocked (with the reason) or still to come — and, for a gate, the final agent review mark."""
    latest: dict[str, dict[str, Any]] = {}
    for s in store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s ORDER BY started_at, id",
                     (tenant_id, proc["id"])):
        latest[s["step_key"]] = s
    blocked = {r["step_instance_id"]: r["blocked_reason"] for r in store.q(
        "SELECT step_instance_id, blocked_reason FROM work_item WHERE tenant_id=%s AND process_id=%s AND state='BLOCKED'",
        (tenant_id, proc["id"]))}
    marks = _gate_marks(tenant_id, proc["id"])
    # the path: the steps this process went through, in order, then from where it is now the default way ahead
    # (next, on_success or the first route); branches it never took are left out
    by = {s["key"]: s for s in definition["steps"]}
    order: list[str] = []
    for s in sorted(latest.values(), key=lambda x: (x["started_at"], x["id"])):
        if s["step_key"] not in order:
            order.append(s["step_key"])
    open_steps = [k for k in order if latest[k]["status"] not in ("completed", "superseded")]
    walk = open_steps[-1] if open_steps else (order[-1] if order else
                                              next((k for k, s in by.items() if s["type"] == "START"), None))
    seen = set(order)
    while walk and not (open_steps == [] and order and by[walk]["type"] == "END"):
        st = by[walk]
        nxt = st.get("next") or st.get("on_success") or ((st.get("routes") or [{}])[0].get("next"))
        if not nxt or nxt in seen:
            break
        order.append(nxt)
        seen.add(nxt)
        walk = nxt
    # a step done before an earlier step was entered again (sent back, reopened) is to be done again
    defn_index = {s["key"]: i for i, s in enumerate(definition["steps"])}
    redo: set[str] = set()
    for k in order:
        if k in latest:
            for k2 in order:
                if k2 in latest and defn_index.get(k2, 0) < defn_index.get(k, 0) \
                        and latest[k2]["started_at"] > latest[k]["started_at"]:
                    redo.add(k)
    steps_out = []
    for s in (by[k] for k in order):
        if s["type"] in ("START", "END"):
            continue
        cur = latest.get(s["key"])
        role = (s.get("assignee") or {}).get("role")
        who = permissions.ROLES.get(role or "", {}).get("label") or {
            "SYSTEM_VALIDATE": "Automatic check", "GATE": "Automatic check", "AGENT_PREPARE": "Agent"}.get(s["type"], "")
        # an automatic check says where it sends the work (screen audit 20 Nov 2026: a DOA check after the manager's
        # review read as out of order; it routes what the reviewer passed on, by the amount)
        note = None
        if s["type"] == "GATE" and s.get("on_failure") in by:
            ok_to = by.get(s.get("next") or s.get("on_success") or "") or {}
            fail_to = by[s["on_failure"]]
            note = (f"Routes the work on: if it passes, "
                    f"{'it ends here' if ok_to.get('type') == 'END' else 'on to ' + str(ok_to.get('title') or ok_to.get('key'))}"
                    f"; if not, on to {fail_to.get('title') or fail_to.get('key')}.")
        state = "todo"
        reason = None
        if cur and s["key"] not in redo:
            if cur["status"] == "completed":
                state = "done"
            elif cur["status"] == "superseded":
                state = "todo"
            elif cur["status"] == "failed":
                state, reason = "blocked", cur.get("error")
            elif cur["id"] in blocked:
                state, reason = "blocked", blocked[cur["id"]]
            else:
                state = "current"
        if proc["status"] == "suspended" and state == "current":
            state, reason = "blocked", "Stopped for an administrator"
        gate = s.get("gate") if isinstance(s.get("gate"), dict) else None
        mark = _mark(marks.get(cur["id"]) if cur else None, cur["status"] if cur else None) if gate and cur \
            and s["key"] not in redo else None
        if mark == "blocked" and state == "current":
            state, reason = "blocked", "The final agent review found a blocking issue"
        steps_out.append({"key": s["key"], "title": s.get("title") or templates.STEP_LABEL[s["type"]], "who": who,
                          "state": state, "reason": reason, "stage": s.get("stage"), "note": note,
                          "gate": ({"id": gate["id"], "name": gate.get("name"), "review": mark} if gate else None),
                          "due_at": cur.get("due_at") if cur else None})
    out: list[dict[str, Any]] = []
    for st in steps_out:
        if st["stage"] and out and out[-1].get("stage") == st["stage"]:
            g = out[-1]
            g["steps"].append(st)
            continue
        out.append({**st, "title": st["stage"] or st["title"], "steps": [st]})
    for g in out:
        states = [x["state"] for x in g["steps"]]
        g["state"] = ("blocked" if "blocked" in states else "current" if "current" in states else
                      "done" if all(x == "done" for x in states) else
                      "current" if "done" in states else "todo")
        g["reason"] = next((x["reason"] for x in g["steps"] if x["reason"]), None)
        gates_ = [x["gate"] for x in g["steps"] if x["gate"]]
        g["gate"] = gates_[-1] if gates_ else None
        g["who"] = next((x["who"] for x in g["steps"] if x["state"] in ("current", "blocked")), g["steps"][0]["who"])
        g["due_at"] = max((x["due_at"] for x in g["steps"] if x["due_at"]), default=None)
    return out


def list_processes(tenant_id: str, user_id: str, project_id: str | None = None) -> list[dict[str, Any]]:
    args: list[Any] = [tenant_id]
    extra = ""
    if project_id:
        extra = " AND p.project_id=%s"
        args.append(project_id)
    rows = store.q(f"""SELECT p.*, v.version, v.definition->>'title' AS template_title, v.definition->>'module_id' AS module_id,
                              v.definition
                         FROM process_instance p JOIN process_template_version v ON v.tenant_id=p.tenant_id
                          AND v.id=p.template_version_id WHERE p.tenant_id=%s{extra} ORDER BY p.started_at DESC LIMIT 200""",
                   args)
    out = []
    for r in rows:
        if not can_see_process(tenant_id, user_id, r):
            continue
        cur = store.q("""SELECT step_key, step_type, status FROM process_step_instance WHERE tenant_id=%s AND process_id=%s
                          AND status IN ('active','waiting','failed') ORDER BY started_at DESC LIMIT 1""",
                      (tenant_id, r["id"]), one=True)
        blocked = store.q("""SELECT count(*) AS n FROM work_item WHERE tenant_id=%s AND process_id=%s AND state='BLOCKED'""",
                          (tenant_id, r["id"]), one=True)["n"]
        st = stages(tenant_id, r, r["definition"])
        people = store.q("""SELECT count(DISTINCT x) AS n FROM (SELECT human_owner_id AS x FROM work_item WHERE tenant_id=%s
                             AND process_id=%s AND human_owner_id IS NOT NULL UNION SELECT %s) q""",
                         (tenant_id, r["id"], r["started_by"]), one=True)["n"]
        open_ = store.q("SELECT count(*) AS n FROM work_item WHERE tenant_id=%s AND process_id=%s "
                        "AND state NOT IN ('COMPLETED','CANCELED')", (tenant_id, r["id"]), one=True)["n"]
        r.pop("definition", None)
        out.append({**r, "current_step": cur, "blocked_items": blocked, "stages": st, "people": people,
                    "open_items": open_,
                    "health": "blocked" if any(x["state"] == "blocked" for x in st) else
                    ("completed" if r["status"] == "completed" else "active")})
    return out


# ----------------------------------------------------------------------------------------------- assignment


def _excluded(cur: Any, tenant_id: str, proc: dict[str, Any], kinds: list[str]) -> set[str]:
    out: set[str] = set()
    if "started_by" in kinds:
        out.add(proc["started_by"])
    if "submitters" in kinds:
        out |= {r["actor_id"] for r in cur.execute(
            "SELECT DISTINCT actor_id FROM work_event WHERE tenant_id=%s AND process_id=%s AND event_type='step_submitted'",
            (tenant_id, proc["id"])).fetchall()}
    if "deciders" in kinds:
        out |= {r["actor_id"] for r in cur.execute(
            "SELECT DISTINCT actor_id FROM decision_record WHERE tenant_id=%s AND process_id=%s", (tenant_id, proc["id"])).fetchall()}
    return out


def plan_of(proc: dict[str, Any], step_key: str) -> dict[str, Any]:
    """The step's plan from the workspace wizard (``setup._plan.steps[key]``: owner, due_at), if any."""
    return (((proc.get("setup") or {}).get("_plan") or {}).get("steps") or {}).get(step_key) or {}


def resolve_assignee(cur: Any, tenant_id: str, proc: dict[str, Any], step: dict[str, Any]) -> dict[str, Any]:
    """Who gets a human step: one person, a group queue for a role, or nobody (then the item is blocked and an
    administrator is told)."""
    a = step.get("assignee") or {}
    excluded = _excluded(cur, tenant_id, proc, list(a.get("exclude") or []))
    planned = plan_of(proc, step["key"]).get("owner")
    from . import scope_guard  # noqa: PLC0415

    if planned:
        # the owner chosen when the workspace was created, re-checked NOW (S04-R4-01/R4-09): still a member, holding
        # the step's role, not excluded, and the module's data scope still covers the step. A planned owner who no
        # longer qualifies is never silently swapped for someone else: the step is blocked for an authorised person.
        why: list[str] = []
        if not permissions.is_member(tenant_id, planned):
            why.append("is no longer a member of the organisation")
        else:
            if a.get("role") and a["role"] not in permissions.roles_of(tenant_id, planned):
                why.append(f"no longer holds the role {permissions.ROLES.get(a['role'], {}).get('label', a['role'])}")
            if planned in excluded:
                why.append("is excluded by segregation of duties")
            g = scope_guard.check(tenant_id, proc, step, planned)
            if g:
                why.append(g)
        if not why:
            return {"owner": planned, "role": a.get("role"), "excluded": sorted(excluded), "planned": True}
        return {"owner": None, "role": a.get("role"), "excluded": sorted(excluded), "planned_owner": planned,
                "revalidation": why,
                "blocked": f"The owner planned for this step {'; '.join(why)}. An authorised person reassigns it."}
    if a.get("starter"):
        pool = [proc["started_by"]]
    elif a.get("from_setup"):
        v = (proc.get("setup") or {}).get(a["from_setup"])
        pool = [v] if isinstance(v, str) and permissions.is_member(tenant_id, v) else []
    else:
        pool = permissions.people_with_role(tenant_id, a["role"])
    # the module's data scope (FP&A: exact entity coverage) narrows a role queue too, recomputed at activation
    pool = [p for p in pool if scope_guard.check(tenant_id, proc, step, p) is None]
    eligible = [p for p in pool if p not in excluded]
    if len(eligible) == 1:
        return {"owner": eligible[0], "role": a.get("role"), "excluded": sorted(excluded)}
    if len(eligible) > 1 and a.get("role"):
        return {"owner": None, "role": a["role"], "queue": eligible, "excluded": sorted(excluded)}
    if len(eligible) > 1:
        return {"owner": eligible[0], "role": None, "excluded": sorted(excluded)}
    why = ("everyone holding the role is excluded by segregation of duties" if pool
           else f"nobody holds the role {permissions.ROLES.get(a.get('role') or '', {}).get('label', a.get('role'))}"
           if a.get("role") else "the setup names no member of the organisation")
    return {"owner": None, "role": a.get("role"), "blocked": f"No one may take this step: {why}.",
            "excluded": sorted(excluded)}


# ----------------------------------------------------------------------------------------------- moving on


def _admins(tenant_id: str) -> list[str]:
    return [u for u in tenancy.people_of(tenant_id) if tenancy.is_org_admin(u, tenant_id)]


def _enter(cur: Any, tenant_id: str, proc: dict[str, Any], defn: dict[str, Any], key: str, cid: str,
           actor: tuple[str, str]) -> None:
    """Enter a step (and, for steps that finish at once, the next ones), inside the caller's transaction."""
    for _ in range(50):
        step = _step_def(defn, key)
        it_n = cur.execute("SELECT count(*) AS n FROM process_step_instance WHERE tenant_id=%s AND process_id=%s "
                           "AND step_key=%s", (tenant_id, proc["id"], key)).fetchone()["n"] + 1
        t = step["type"]
        if it_n > templates.MAX_ITERATIONS:
            cur.execute("UPDATE process_instance SET status='suspended', version=version+1 WHERE tenant_id=%s AND id=%s",
                        (tenant_id, proc["id"]))
            store.event(cur, tenant_id, "process_suspended", actor_type="system", actor_id="system:runtime",
                        correlation_id=cid, process_id=proc["id"], reason=f"Step '{key}' entered {templates.MAX_ITERATIONS} times",
                        template_version_id=proc["template_version_id"])
            _incident(cur, tenant_id, proc, f"The process '{proc['title']}' stopped: step '{key}' looped "
                                            f"{templates.MAX_ITERATIONS} times.", cid)
            return
        due = _now() + timedelta(days=float(step["due_in_days"])) if step.get("due_in_days") else None
        if plan_of(proc, key).get("due_at"):
            due = datetime.fromisoformat(str(plan_of(proc, key)["due_at"]).replace("Z", "+00:00"))
            if due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
        st = store.row(cur.execute(
            """INSERT INTO process_step_instance (tenant_id, process_id, step_key, step_type, iteration, status, due_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, proc["id"], key, t, it_n, "active" if t not in templates.HUMAN else "waiting", due)).fetchone())
        store.event(cur, tenant_id, "step_entered", actor_type=actor[0], actor_id=actor[1], correlation_id=cid,
                    process_id=proc["id"], payload={"step": key, "type": t, "iteration": it_n, "step_id": st["id"]},
                    template_version_id=proc["template_version_id"])
        if t == "END":
            cur.execute("UPDATE process_step_instance SET status='completed', completed_at=now() WHERE tenant_id=%s AND id=%s",
                        (tenant_id, st["id"]))
            cur.execute("UPDATE process_instance SET status='completed', completed_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s", (tenant_id, proc["id"]))
            store.event(cur, tenant_id, "process_completed", actor_type="system", actor_id="system:runtime",
                        correlation_id=cid, process_id=proc["id"], template_version_id=proc["template_version_id"])
            return
        if t == "START":
            _done(cur, tenant_id, st, {}, None)
            key = step["next"]
            continue
        if t in templates.HUMAN:
            _human_item(cur, tenant_id, proc, step, st, cid)
            return
        # SYSTEM_VALIDATE, GATE, AGENT_PREPARE: after commit, by the worker
        cur.execute("INSERT INTO work_outbox (tenant_id, event_type, payload, idempotency_key) VALUES (%s,'run_step',%s,%s) "
                    "ON CONFLICT (idempotency_key) DO NOTHING",
                    (tenant_id, store.j({"process_id": proc["id"], "step_id": st["id"]}), f"run_step:{st['id']}"))
        return
    raise RuntimeError("too many immediate steps")


def _done(cur: Any, tenant_id: str, st: dict[str, Any], outputs: dict[str, Any], route: str | None) -> None:
    cur.execute("UPDATE process_step_instance SET status='completed', completed_at=now(), outputs=%s, route_taken=%s, "
                "version=version+1 WHERE tenant_id=%s AND id=%s", (store.j(outputs), route, tenant_id, st["id"]))


def _human_item(cur: Any, tenant_id: str, proc: dict[str, Any], step: dict[str, Any], st: dict[str, Any], cid: str) -> None:
    who = resolve_assignee(cur, tenant_id, proc, step)
    typ = templates.ITEM_TYPE[step["type"]]
    state = "AWAITING_APPROVAL" if typ in ("decision", "approval") else "READY"
    blocked = who.get("blocked")
    if blocked:
        state = "BLOCKED"
    impact: dict[str, Any] = {}
    for k in ("materiality", "amount", "currency"):
        if (proc.get("setup") or {}).get(k) is not None:
            impact[k] = proc["setup"][k]
    gate = step.get("gate") if isinstance(step.get("gate"), dict) else None
    if gate:  # the item knows it is a gate (who may decide it, and that a final agent review follows)
        impact.update({"gate": gate.get("id"), "gate_name": gate.get("name"),
                       "independent_signoff": bool(gate.get("independent_signoff"))})
    title = step.get("title") or templates.STEP_LABEL[step["type"]]
    from . import policies  # noqa: PLC0415

    prepare = bool(step.get("preparation")) and not blocked and \
        policies.agent_mode(tenant_id, proc.get("module_id")) == "AUTO_PREPARE"
    it = store.row(cur.execute(
        """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, process_id, step_instance_id,
               state, priority, human_owner_id, assignee_role, created_by, due_at, impact, blocked_reason, source_system,
               source_id, readiness)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'process',%s,%s) RETURNING *""",
        (tenant_id, typ, f"{title} · {proc['title']}", step.get("description", ""), proc.get("module_id"),
         proc["project_id"], proc["id"], st["id"], state, int(step.get("priority", 2)), who.get("owner"), who.get("role"),
         proc["started_by"], st["due_at"], store.j(impact), blocked, f"step:{st['id']}",
         "queued" if prepare else "none")).fetchone())
    if who.get("owner"):
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
                    "VALUES (%s,%s,'human',%s,'accountable','system:runtime')", (tenant_id, it["id"], who["owner"]))
        items.notify(cur, tenant_id, who["owner"], it["id"], "assigned", f"New in your work: {it['title']}",
                     f"assigned:{it['id']}:{who['owner']}")
    for p in who.get("queue") or []:
        items.notify(cur, tenant_id, p, it["id"], "queue", f"Waiting in your team's queue: {it['title']}", f"queue:{it['id']}:{p}")
    store.event(cur, tenant_id, "task_created", actor_type="system", actor_id="system:runtime", correlation_id=cid,
                work_item_id=it["id"], process_id=proc["id"], after_state=state,
                payload={"step": step["key"], "owner": who.get("owner"), "role": who.get("role"),
                         "queue": who.get("queue") or [], "excluded": who.get("excluded") or []},
                template_version_id=proc["template_version_id"])
    if who.get("revalidation"):
        store.event(cur, tenant_id, "assignment_revalidation_failed", actor_type="system", actor_id="system:runtime",
                    correlation_id=cid, work_item_id=it["id"], process_id=proc["id"], reason=blocked[:300],
                    payload={"step": step["key"], "planned_owner": who.get("planned_owner"),
                             "reasons": who["revalidation"]},
                    template_version_id=proc["template_version_id"])
    if blocked:
        _incident(cur, tenant_id, proc, f"{it['title']}: {blocked}", cid, related=it["id"])
    if prepare:
        from . import prework  # noqa: PLC0415

        prework.queue(cur, tenant_id, it, requested_by="system:runtime", trigger="process_step_entered", cid=cid)


def _incident(cur: Any, tenant_id: str, proc: dict[str, Any] | None, text: str, cid: str, related: str | None = None) -> None:
    """An exception for an administrator: a work item, never a silent failure (§7.3 dead letter)."""
    for a in _admins(tenant_id)[:3]:
        items.notify(cur, tenant_id, a, related, "incident", text, f"incident:{cid}:{a}")
    store.event(cur, tenant_id, "incident", actor_type="system", actor_id="system:runtime", correlation_id=cid,
                process_id=(proc or {}).get("id"), work_item_id=related, reason=text[:300])


def start(tenant_id: str, user_id: str, template_id: str, title: str, setup: dict[str, Any] | None,
          project_id: str | None = None) -> dict[str, Any]:
    perms = permissions.need(tenant_id, user_id, "process:start", "Starting a process needs a business role that may start it.")
    t = store.q("SELECT * FROM process_template WHERE tenant_id=%s AND id=%s", (tenant_id, template_id), one=True)
    if not t or t["status"] != "active" or not t["latest_version_id"]:
        raise HTTPException(404, "No such active process template")
    v = version(tenant_id, t["latest_version_id"])
    d = v["definition"]
    if d.get("module_id") == "budgeting_fpa" and d.get("template_key"):
        # an FP&A workspace names its scope, period, artifact and owners: it is made with the wizard (spec v2.0 I)
        raise HTTPException(409, "A Budgeting & FP&A workspace is created with the New workspace wizard (Projects → "
                                 "+ New project), which sets its scope, period and owners.")
    allowed = set(d.get("startable_by") or [])
    if allowed and not (allowed & permissions.roles_of(tenant_id, user_id)) and "work:admin" not in perms:
        raise HTTPException(403, "Your roles may not start this process.")
    if allowed and not (allowed & permissions.roles_of(tenant_id, user_id)):
        raise HTTPException(403, "Administrators configure processes; starting one needs a role named in the template.")
    title = (title or "").strip()
    if not 3 <= len(title) <= 160:
        raise HTTPException(422, "A title of 3 to 160 characters.")
    setup = setup or {}
    sform = (d.get("instance_setup") or {}).get("form")
    if isinstance(sform, dict):
        errs = forms.validate(sform, setup)
        if errs:
            raise HTTPException(422, {"message": "The setup is not complete.", "errors": errs})
    if project_id and not store.q("SELECT 1 FROM work_project WHERE tenant_id=%s AND id=%s", (tenant_id, project_id)):
        raise HTTPException(404, "No such project")
    cid = items.correlation()
    with store.tx() as cur:
        p = begin(cur, tenant_id, user_id, v, title, setup, project_id, cid)
    wake()
    return p


def begin(cur: Any, tenant_id: str, user_id: str, v: dict[str, Any], title: str, setup: dict[str, Any],
          project_id: str | None, cid: str) -> dict[str, Any]:
    """Create a process and enter its first steps inside the caller's transaction (``start`` and a module's own
    atomic creation, e.g. the FP&A workspace wizard, share it)."""
    d = v["definition"]
    p = store.row(cur.execute(
        """INSERT INTO process_instance (tenant_id, template_version_id, project_id, title, setup, started_by)
           VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
        (tenant_id, v["id"], project_id, title, store.j(setup), user_id)).fetchone())
    p["module_id"] = d.get("module_id")
    store.event(cur, tenant_id, "process_started", actor_type="human", actor_id=user_id, correlation_id=cid,
                process_id=p["id"], template_version_id=v["id"],
                payload={"template": d.get("id"), "version": v["version"], "hash": v["hash"], "title": title})
    start_key = next(s["key"] for s in d["steps"] if s["type"] == "START")
    _enter(cur, tenant_id, p, d, start_key, cid, ("human", user_id))
    return p


def _proc(cur: Any, tenant_id: str, process_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    p = store.row(cur.execute("SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s FOR UPDATE",
                              (tenant_id, process_id)).fetchone())
    if not p:
        raise HTTPException(404, "No such process")
    v = store.row(cur.execute("SELECT * FROM process_template_version WHERE tenant_id=%s AND id=%s",
                              (tenant_id, p["template_version_id"])).fetchone())
    p["module_id"] = v["definition"].get("module_id")
    return p, v["definition"]


def submit(tenant_id: str, user_id: str, process_id: str, step_id: str, data: dict[str, Any],
           expected_version: int) -> dict[str, Any]:
    """A form or review step done by its owner: the form is checked on the server, then the process moves on."""
    permissions.need(tenant_id, user_id, "process:submit", "Submitting a step needs a business role.")
    get_process(tenant_id, user_id, process_id)
    cid = items.correlation()
    with store.tx() as cur:
        p, d = _proc(cur, tenant_id, process_id)
        if p["status"] != "running":
            raise HTTPException(409, f"The process is {p['status']}.")
        st = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND id=%s FOR UPDATE",
                                   (tenant_id, process_id, step_id)).fetchone())
        if not st or st["status"] != "waiting":
            raise HTTPException(409, "This step is not waiting for input.")
        step = _step_def(d, st["step_key"])
        if step["type"] not in ("HUMAN_FORM", "HUMAN_REVIEW"):
            raise HTTPException(409, "A decision or approval is confirmed in the Cockpit, not submitted as a form.")
        it = store.row(cur.execute("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s FOR UPDATE",
                                   (tenant_id, st["id"])).fetchone())
        if it["version"] != expected_version:
            raise HTTPException(409, "Someone changed this item: refresh first.")
        if it["human_owner_id"] != user_id:
            raise HTTPException(403, "Only the step's owner submits it.")
        if it["state"] == "BLOCKED":
            raise HTTPException(409, f"This item is blocked: {it['blocked_reason']}")
        schema = step.get("form")
        if isinstance(schema, dict):
            errs = forms.validate(schema, data or {})
            if errs:
                raise HTTPException(422, {"message": "The form is not complete.", "errors": errs})
        results = []
        for g in step.get("gates") or []:
            r = gates.run(cur, gates.Ctx(tenant_id, p, it), g, "work_item", it["id"])
            results.append(r)
        if any(not r["ok"] for r in results):
            raise HTTPException(422, {"message": "A gate does not pass.", "gates": results})
        _done(cur, tenant_id, st, {"form": data or {}, "by": user_id}, None)
        items._bump(cur, tenant_id, it["id"], {"state": "COMPLETED", "completed_at": _now()})
        store.event(cur, tenant_id, "step_submitted", actor_type="human", actor_id=user_id, correlation_id=cid,
                    work_item_id=it["id"], process_id=process_id, before_state=it["state"], after_state="COMPLETED",
                    payload={"step": st["step_key"], "fields": sorted((data or {}).keys())},
                    template_version_id=p["template_version_id"])
        _enter(cur, tenant_id, p, d, step["next"], cid, ("human", user_id))
    wake()
    return {"ok": True}


def complete_route(cur: Any, tenant_id: str, proc: dict[str, Any], defn: dict[str, Any], st: dict[str, Any],
                   route_key: str, outputs: dict[str, Any], actor: str, cid: str) -> str:
    """Move a decision or approval step on by the confirmed route (called inside the decision's transaction)."""
    step = _step_def(defn, st["step_key"])
    r = next((r for r in step.get("routes") or [] if r["key"] == route_key), None)
    if not r:
        raise HTTPException(422, f"'{route_key}' is not a route of this step.")
    _done(cur, tenant_id, st, outputs, route_key)
    store.event(cur, tenant_id, "process_transitioned", actor_type="human", actor_id=actor, correlation_id=cid,
                process_id=proc["id"], payload={"from": st["step_key"], "route": route_key, "to": r["next"]},
                template_version_id=proc["template_version_id"])
    _enter(cur, tenant_id, proc, defn, r["next"], cid, ("human", actor))
    return r["next"]


# ----------------------------------------------------------------------------------------------- the worker


def _run_step(job: dict[str, Any]) -> None:
    tenant_id = job["tenant_id"]
    pl = job["payload"]
    cid = items.correlation()
    with store.tx() as cur:
        p, d = _proc(cur, tenant_id, pl["process_id"])
        st = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s FOR UPDATE",
                                   (tenant_id, pl["step_id"])).fetchone())
        if not st or st["status"] != "active" or p["status"] != "running":
            return
        step = _step_def(d, st["step_key"])
        t = step["type"]
        if t in ("SYSTEM_VALIDATE", "GATE"):
            results = [gates.run(cur, gates.Ctx(tenant_id, p), c, "process_step", st["id"]) for c in step["checks"]]
            ok = all(r["ok"] for r in results)
            nxt = (step.get("on_success") or step.get("next")) if ok else step["on_failure"]
            _done(cur, tenant_id, st, {"checks": results, "passed": ok}, "pass" if ok else "fail")
            store.event(cur, tenant_id, "gate_passed" if ok else "gate_blocked", actor_type="system",
                        actor_id="system:runtime", correlation_id=cid, process_id=p["id"],
                        payload={"step": st["step_key"], "checks": [{k: r[k] for k in ("name", "ok", "code", "receipt_id")}
                                                                     for r in results]},
                        template_version_id=p["template_version_id"])
            _enter(cur, tenant_id, p, d, nxt, cid, ("system", "system:runtime"))
        elif t == "AGENT_PREPARE":
            from . import evidence  # noqa: PLC0415

            refs = evidence.collect_process_evidence(cur, tenant_id, p, step)
            _done(cur, tenant_id, st, {"evidence": refs}, None)
            store.event(cur, tenant_id, "agent_tool_executed", actor_type="agent", actor_id=f"agent:{step.get('agent', 'work_preparer')}",
                        on_behalf_of=p["started_by"], correlation_id=cid, process_id=p["id"],
                        payload={"step": st["step_key"], "evidence_refs": len(refs)},
                        template_version_id=p["template_version_id"])
            _enter(cur, tenant_id, p, d, step["next"], cid, ("agent", f"agent:{step.get('agent', 'work_preparer')}"))


def _handle(job: dict[str, Any]) -> None:
    if job["event_type"] == "run_step":
        _run_step(job)
    elif job["event_type"] == "postgate_review":
        from . import gate_review  # noqa: PLC0415

        gate_review.run(job["tenant_id"], job["payload"]["request_id"])
    elif job["event_type"] == "prepare":
        from . import prework  # noqa: PLC0415

        prework.run(job["tenant_id"], job["payload"]["run_id"])
    elif job["event_type"] == "morning_brief":
        from . import morning_brief  # noqa: PLC0415

        morning_brief.run(job["tenant_id"], job["payload"]["brief_id"])


def tick(limit: int = 10) -> int:
    """Run due outbox jobs: each in its own transaction, at least once, idempotent by its key. A job that keeps
    failing is retried with backoff and, after ``MAX_ATTEMPTS``, turned into an incident (§7.3)."""
    done = 0
    for _ in range(limit):
        with store.tx() as cur:
            job = store.row(cur.execute(
                """UPDATE work_outbox SET attempts=attempts+1, available_at=now() + interval '10 minutes'
                    WHERE id = (SELECT id FROM work_outbox WHERE processed_at IS NULL AND available_at <= now()
                                 ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *""").fetchone())
        if not job:
            break
        try:
            _handle(job)
            store.q("UPDATE work_outbox SET processed_at=now(), last_error=NULL WHERE id=%s", (job["id"],))
        except Exception as exc:  # noqa: BLE001 — retried, then an incident
            logger.warning("Work job %s failed (attempt %s): %s", job["id"], job["attempts"], exc)
            if job["attempts"] >= MAX_ATTEMPTS:
                store.q("UPDATE work_outbox SET processed_at=now(), last_error=%s WHERE id=%s", (str(exc)[:500], job["id"]))
                with store.tx() as cur:
                    _incident(cur, job["tenant_id"], None, f"A background step failed {MAX_ATTEMPTS} times: {str(exc)[:200]}",
                              items.correlation())
            else:
                store.q("UPDATE work_outbox SET last_error=%s, available_at=now() + make_interval(secs => %s) WHERE id=%s",
                        (str(exc)[:500], 5 * 2 ** job["attempts"], job["id"]))
        done += 1
    return done


_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


def wake() -> None:
    _wake.set()


def _loop() -> None:
    """One worker per database holds the session lock; jobs are claimed with SKIP LOCKED either way, so a second
    replica can never run the same job, only wait for the lock."""
    import psycopg  # noqa: PLC0415

    while not _stop.is_set():
        try:
            store.ensure()
            with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as lock_conn:
                if not lock_conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
                    _stop.wait(15)
                    continue
                while not _stop.is_set():
                    if not tick():
                        _wake.wait(5)
                        _wake.clear()
        except Exception as exc:  # noqa: BLE001 — the worker keeps going
            logger.warning("Work runtime worker: %s", exc)
            _stop.wait(5)


def start_worker() -> None:
    import os  # noqa: PLC0415

    global _thread
    if os.environ.get("WORK_RUNTIME_WORKER", "1") == "0" or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="work-runtime", daemon=True)
    _thread.start()


def stop_worker(timeout: float = 2.0) -> None:
    _stop.set()
    _wake.set()
    if _thread:
        _thread.join(timeout)
