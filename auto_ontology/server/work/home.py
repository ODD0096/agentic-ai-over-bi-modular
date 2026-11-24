"""Home, projects and the admin monitor: read models over the same canonical rows (spec §3.1, §3.4, §10.1, §10.3).

Home shows this person's priorities (ranked by :func:`items.priority_score`, with the reasons), their decisions,
their work by readiness, their projects and processes, their agents' runs, the AI insight cards of their dashboards
(stored analyses only: Home never asks a model), and a watchlist of the organisation's headline figures, each with its
source and data version. Nothing here is a copy: every count is read from the work rows, every figure from a governed
dashboard row.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import approvals, evidence, items, permissions, runtime, store, templates, widgets

logger = logging.getLogger(__name__)


def overview(tenant_id: str, user_id: str) -> dict[str, Any]:
    perms = permissions.permissions_of(tenant_id, user_id)
    if "work:read" not in perms:
        raise HTTPException(403, "You are not a member of this organisation.")
    tenant = tenancy._load(tenant_id)
    mine = items.list_items(tenant_id, user_id, scope="mine", include_done=False)
    open_ = [x for x in mine if x["state"] not in items.TERMINAL]
    decisions = [x for x in open_ if x["state"] in ("AWAITING_APPROVAL", "IN_REVIEW")]
    runs = store.q("""SELECT r.id, r.run_state, r.trigger, r.created_at, r.ended_at, r.error, w.id AS item_id, w.title,
                              w.state AS item_state
                        FROM agent_work_run r JOIN work_item w ON w.tenant_id=r.tenant_id AND w.id=r.work_item_id
                       WHERE r.tenant_id=%s AND (w.human_owner_id=%s OR r.requested_by=%s)
                       ORDER BY r.created_at DESC LIMIT 12""", (tenant_id, user_id, user_id))
    for r in runs:
        # one status everywhere (screen audit 20 Nov 2026): a run still marked queued or running on an item that is
        # done or canceled prepares nothing any more — Home must not say "an agent is preparing" what Work shows done
        r["active"] = r["run_state"] in ("QUEUED", "RUNNING") and r["item_state"] not in items.TERMINAL
        # the run row stays as it is (the audit trail); the state shown says the item was closed meanwhile
        r["state_shown"] = ("ITEM_CLOSED" if r["run_state"] in ("QUEUED", "RUNNING") and not r["active"]
                            else r["run_state"])
    legacy_runs = [x for x in mine if x["source_system"] == "legacy_agent_task" and (x.get("agent") or {}).get("run_state")]
    procs = runtime.list_processes(tenant_id, user_id)[:8]
    projects = list_projects(tenant_id, user_id)[:6]
    watch = evidence.dashboard_facts(tenant_id, user_id, None)[:8]
    notes = items.notifications(tenant_id, user_id, 8)
    roles = sorted(permissions.roles_of(tenant_id, user_id))
    by_module: dict[str, int] = {}
    for x in open_:
        k = x.get("module_id") or ("legacy" if x["source_system"].startswith("legacy_") else "other")
        by_module[k] = by_module.get(k, 0) + 1
    return {
        "insights": insights(tenant_id, user_id, open_),
        "by_module": by_module,
        "organisation": tenant.display_name if tenant else tenant_id,
        "me": {"id": user_id, "roles": roles, "role_labels": permissions.labels(roles),
               "can_decide": "work:decide" in perms, "is_admin": "work:admin" in perms},
        "priorities": open_[:7],
        "decisions": decisions[:7],
        "counts": {"open": len(open_), "decisions": len(decisions),
                   "prepared": sum(1 for x in open_ if x.get("readiness") == "prepared"),
                   "overdue": sum(1 for x in open_ if any(r.startswith("Overdue") for r in x["rank_reasons"])),
                   "blocked": sum(1 for x in open_ if x["state"] == "BLOCKED"),
                   "columns": items.counts(mine)},
        "agent_runs": runs,
        "legacy_agent_tasks": [{"id": x["id"], "title": x["title"], "run_state": x["agent"]["run_state"],
                                "open": x["legacy"]["open"]} for x in legacy_runs[:5]],
        "processes": procs,
        "projects": projects,
        "watchlist": [{"statement": w["statement"], "dashboard": w["business_scope"].get("dashboard"),
                       "period": w["business_scope"].get("period"), "as_of": w["as_of"], "version": w["source_version"],
                       "link": w.get("link")} for w in watch],
        "notifications": notes,
        "startable": [t for t in templates.startable(tenant_id, user_id) if t["can_start"]],
        "fpa": _fpa(tenant_id, user_id),
        # the Prioritization column's widgets, in order (the person's list, the organisation's, or the default), and
        # the figures of its approved-forecast widgets (``forecast:<prediction>``), read from the approved rows
        **_column(tenant_id, user_id, tenant),
        **_cards(tenant_id, user_id, tenant),
    }


def _column(tenant_id: str, user_id: str, tenant: Any = None) -> dict[str, Any]:
    ids = widgets.for_person(tenant_id, user_id, tuple(tenant.modules) if tenant else ())
    return {"prioritization_widgets": ids, "prioritization_forecasts": widgets.forecast_cards(tenant_id, ids)}


def _cards(tenant_id: str, user_id: str, tenant: Any = None) -> dict[str, list[dict[str, Any]]]:
    """The insight cards of Home: the stored, grounded AI analyses of this person's dashboard tiles; when none is
    stored yet, the code-written largest movements of the headline figures. Neither calls a model, and neither can
    break Home."""
    out: dict[str, list[dict[str, Any]]] = {"ai_cards": [], "movement_cards": []}
    try:
        tenant = tenant or tenancy._load(tenant_id)
        if tenant is None:
            return out
        from auto_ontology.server.packs import cards  # noqa: PLC0415

        out["ai_cards"] = cards.ai_cards(tenant, user_id)
    except Exception as exc:  # noqa: BLE001 — Home never fails because the cards could not be read
        logger.warning("AI insight cards unavailable for %s: %s", tenant_id, exc)
    if out["ai_cards"] or tenant is None:
        return out
    try:
        from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
        from auto_ontology.server.packs import home as pack_home  # noqa: PLC0415

        seen = {d["id"] for d in D.visible_dashboards(tenant, D.pack_for(tenant), user_id)}
        out["movement_cards"] = [c for c in pack_home.cards(tenant) if c.get("tile") in seen]
    except Exception as exc:  # noqa: BLE001
        logger.info("Headline movements unavailable for %s: %s", tenant_id, exc)
    return out


def _fpa(tenant_id: str, user_id: str) -> dict[str, Any] | None:
    """The Budgeting & FP&A blocks of Home when the organisation uses the module (spec FP&A v2.0 C4) — only while the
    deprecated legacy experience is switched on (fpa/legacy.py)."""
    from auto_ontology.server.fpa import legacy  # noqa: PLC0415

    if not legacy.ui_enabled():
        return None
    try:
        from auto_ontology.server.fpa import home as fpa_home  # noqa: PLC0415

        return fpa_home.cockpit(tenant_id, user_id)
    except Exception as exc:  # noqa: BLE001 — Home never fails because one module could not answer
        import logging  # noqa: PLC0415

        logging.getLogger(__name__).warning("FP&A cockpit unavailable: %s", exc)
        return {"needs": "The FP&A figures could not be read just now."}


def insights(tenant_id: str, user_id: str, open_items: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """The prepared decision packages of this person's open items, most important first: the facts (with their
    verification and evidence ids) and the options, as the agent proposed them and the person decides. Nothing here is
    written for the page: every line is a row of a package, its claims or its options."""
    from . import prework  # noqa: PLC0415

    out = []
    for it in open_items:
        if it["source_system"].startswith("legacy_"):
            continue
        pkg = prework.current_package(tenant_id, it["id"])
        if not pkg:
            continue
        claims = store.q("SELECT id, statement, verification_state FROM evidence_claim WHERE tenant_id=%s AND package_id=%s "
                         "ORDER BY ordinal", (tenant_id, pkg["id"]))
        for c in claims:
            c["evidence"] = [r["evidence_ref_id"] for r in store.q(
                "SELECT evidence_ref_id FROM evidence_claim_link WHERE tenant_id=%s AND claim_id=%s ORDER BY id",
                (tenant_id, c["id"]))]
        opts = store.q("SELECT id, title, route_key, origin, status, next_step FROM decision_option WHERE tenant_id=%s "
                       "AND package_id=%s ORDER BY rank", (tenant_id, pkg["id"]))
        role = permissions.ROLES.get(it.get("assignee_role") or "", {}).get("label")
        out.append({"item_id": it["id"], "title": it["title"], "module_id": it.get("module_id"), "state": it["state"],
                    "rank_reasons": it["rank_reasons"], "package": {"id": pkg["id"], "status": pkg["status"],
                                                                    "summary": pkg["summary"],
                                                                    "recommendation": pkg["recommendation"],
                                                                    "unknowns": pkg["unknowns"],
                                                                    "created_at": pkg["created_at"]},
                    "claims": claims, "options": opts, "decided_by": role, "version": it.get("version"),
                    # the same approval facts Work and the workspaces show (requester, amount against the limit, routes)
                    "approval": it.get("approval"), "due_at": it.get("due_at")})
        if len(out) >= limit:
            break
    return out


# ----------------------------------------------------------------------------------------------- projects


def list_projects(tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    perms = permissions.permissions_of(tenant_id, user_id)
    # a retired project (e.g. the legacy FP&A workspaces, fpa/retire_legacy.py) is no longer listed; its audit stays
    rows = store.q("SELECT * FROM work_project WHERE tenant_id=%s AND status <> 'retired' ORDER BY updated_at DESC",
                   (tenant_id,))
    out = []
    names = items.people(tenant_id)
    for p in rows:
        mine = p["owner_id"] == user_id or p["created_by"] == user_id or {"work:admin", "audit:read_all"} & perms or \
            store.q("SELECT 1 FROM work_item WHERE tenant_id=%s AND project_id=%s AND (human_owner_id=%s OR created_by=%s) "
                    "LIMIT 1", (tenant_id, p["id"], user_id, user_id))
        if not mine:
            continue
        stats = store.q("""SELECT count(*) FILTER (WHERE state NOT IN ('COMPLETED','CANCELED')) AS open,
                                  count(*) FILTER (WHERE state='BLOCKED') AS blocked,
                                  count(*) FILTER (WHERE state='COMPLETED') AS done FROM work_item
                            WHERE tenant_id=%s AND project_id=%s""", (tenant_id, p["id"]), one=True)
        procs = store.q("SELECT count(*) AS n FROM process_instance WHERE tenant_id=%s AND project_id=%s", (tenant_id, p["id"]),
                        one=True)["n"]
        lead = store.q("""SELECT p.*, v.definition, v.definition->>'title' AS template_title FROM process_instance p
                           JOIN process_template_version v ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id
                          WHERE p.tenant_id=%s AND p.project_id=%s ORDER BY (p.status='running') DESC, p.started_at DESC
                          LIMIT 1""", (tenant_id, p["id"]), one=True)
        st = runtime.stages(tenant_id, lead, lead["definition"]) if lead else []
        member_ids = [r["x"] for r in store.q("""SELECT DISTINCT human_owner_id AS x FROM work_item WHERE tenant_id=%s
                                                    AND project_id=%s AND human_owner_id IS NOT NULL""",
                                                 (tenant_id, p["id"]))]
        member_ids = [p["owner_id"]] + sorted(x for x in member_ids if x != p["owner_id"])
        people = len(member_ids)
        # the people by name, owner first (ProjectSpaces shows their initials; never an id or an e-mail)
        members = [{"id": m, "name": (names.get(m) or {}).get("name") or "Someone"} for m in member_ids]
        out.append({**p, "owner": names.get(p["owner_id"]) or {"id": p["owner_id"]}, "stats": stats, "processes": procs,
                    "stages": st, "lead_process": {"id": lead["id"], "title": lead["title"],
                                                   "template": lead["template_title"]} if lead else None,
                    "people": people, "members": members,
                    "health": "blocked" if stats["blocked"] or any(x["state"] == "blocked" for x in st) else
                    ("completed" if p["status"] == "completed" else "active")})
    return out


def create_project(tenant_id: str, user_id: str, name: str, description: str, owner_id: str | None,
                   module_refs: list[str], planned_end_at: str | None) -> dict[str, Any]:
    perms = permissions.need(tenant_id, user_id, "work:create")
    name = (name or "").strip()
    if not 3 <= len(name) <= 120:
        raise HTTPException(422, "A project name of 3 to 120 characters.")
    owner = owner_id or user_id
    if owner != user_id and "work:assign" not in perms:
        raise HTTPException(403, "Naming another owner needs work:assign.")
    if not permissions.is_member(tenant_id, owner):
        raise HTTPException(422, "The owner must be a member of your organisation.")
    t = tenancy._load(tenant_id)
    mods = [m for m in module_refs or [] if t and m in t.modules]
    with store.tx() as cur:
        p = store.row(cur.execute("""INSERT INTO work_project (tenant_id, name, description, owner_id, module_refs,
                                         planned_end_at, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                                  (tenant_id, name, (description or "")[:2000], owner, mods, planned_end_at, user_id)).fetchone())
        store.event(cur, tenant_id, "project_created", actor_type="human", actor_id=user_id, correlation_id=items.correlation(),
                    payload={"project": p["id"], "name": name, "owner": owner})
    return p


def get_project(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    p = next((x for x in list_projects(tenant_id, user_id) if x["id"] == project_id), None)
    if not p:
        raise HTTPException(404, "No such project")
    perms = permissions.permissions_of(tenant_id, user_id)
    roles = permissions.roles_of(tenant_id, user_id)
    names = items.people(tenant_id)
    its = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND project_id=%s ORDER BY updated_at DESC", (tenant_id, project_id))
    links = store.q("SELECT * FROM context_link WHERE tenant_id=%s AND subject_type='project' AND subject_id=%s",
                    (tenant_id, project_id))
    decs = store.q("""SELECT d.id, d.work_item_id, d.route_key, d.actor_id, d.rationale, d.decided_at FROM decision_record d
                       JOIN work_item w ON w.tenant_id=d.tenant_id AND w.id=d.work_item_id
                      WHERE d.tenant_id=%s AND w.project_id=%s ORDER BY d.decided_at DESC""", (tenant_id, project_id))
    items.label_actors(tenant_id, decs, names)
    shown = [items.present(i, user_id, perms, roles, names) for i in its if items.can_see(i, user_id, perms, roles)]
    approvals.enrich(tenant_id, shown, names)  # the same approval facts as Home and Work
    return {"project": p, "processes": runtime.list_processes(tenant_id, user_id, project_id),
            "items": shown,
            "links": links, "decisions": decs}


# ----------------------------------------------------------------------------------------------- admin monitor


def monitor(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Process health for an administrator (§10.3 work-monitor): running and suspended processes, overdue and
    blocked items, failed agent runs, outbox backlog, incidents and the ledger's chain check."""
    permissions.need(tenant_id, user_id, "work:admin", "Only an administrator sees the Work monitor.")
    stats = store.q("""SELECT count(*) FILTER (WHERE status='running') AS running,
                              count(*) FILTER (WHERE status='suspended') AS suspended,
                              count(*) FILTER (WHERE status='completed') AS completed FROM process_instance WHERE tenant_id=%s""",
                    (tenant_id,), one=True)
    its = store.q("""SELECT count(*) FILTER (WHERE state='BLOCKED') AS blocked,
                            count(*) FILTER (WHERE due_at < now() AND state NOT IN ('COMPLETED','CANCELED')) AS overdue,
                            count(*) FILTER (WHERE human_owner_id IS NULL AND state NOT IN ('COMPLETED','CANCELED')) AS unclaimed,
                            count(*) FILTER (WHERE state NOT IN ('COMPLETED','CANCELED')) AS open FROM work_item WHERE tenant_id=%s""",
                  (tenant_id,), one=True)
    runs = store.q("""SELECT run_state, count(*) AS n FROM agent_work_run WHERE tenant_id=%s GROUP BY 1""", (tenant_id,))
    failed = store.q("""SELECT r.id, r.error, r.ended_at, w.id AS item_id, w.title FROM agent_work_run r JOIN work_item w
                         ON w.tenant_id=r.tenant_id AND w.id=r.work_item_id WHERE r.tenant_id=%s AND r.run_state='FAILED'
                         ORDER BY r.ended_at DESC NULLS LAST LIMIT 10""", (tenant_id,))
    outbox = store.q("""SELECT count(*) FILTER (WHERE processed_at IS NULL) AS pending,
                               count(*) FILTER (WHERE processed_at IS NOT NULL AND last_error IS NOT NULL) AS dead,
                               max(attempts) FILTER (WHERE processed_at IS NULL) AS max_attempts FROM work_outbox WHERE tenant_id=%s""",
                     (tenant_id,), one=True)
    incidents = store.q("SELECT id, reason, process_id, work_item_id, occurred_at FROM work_event WHERE tenant_id=%s "
                        "AND event_type='incident' ORDER BY id DESC LIMIT 10", (tenant_id,))
    blocked = store.q("SELECT id, title, blocked_reason, process_id, updated_at FROM work_item WHERE tenant_id=%s AND state='BLOCKED' "
                      "ORDER BY updated_at DESC LIMIT 10", (tenant_id,))
    return {"processes": stats, "items": its, "agent_runs": {r["run_state"]: r["n"] for r in runs}, "failed_runs": failed,
            "outbox": outbox, "incidents": incidents, "blocked": blocked, "ledger": store.verify_chain(tenant_id)}


def audit_log(tenant_id: str, user_id: str, *, event_type: str | None, actor: str | None, cursor: int | None,
              limit: int = 100) -> dict[str, Any]:
    """The organisation's whole ledger for administrators and auditors, paged by a stable cursor."""
    perms = permissions.permissions_of(tenant_id, user_id)
    if not ({"work:admin", "audit:read_all"} & perms):
        raise HTTPException(403, "Only an administrator or auditor reads the whole ledger.")
    where, args = ["tenant_id=%s"], [tenant_id]
    if event_type:
        where.append("event_type=%s")
        args.append(event_type)
    if actor:
        where.append("actor_id=%s")
        args.append(actor)
    if cursor:
        where.append("id<%s")
        args.append(cursor)
    rows = store.q(f"SELECT * FROM work_event WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s", [*args, limit + 1])
    nxt = rows[limit]["id"] if len(rows) > limit else None
    rows = rows[:limit]
    # names, roles and item titles next to the raw ids (UI/UX audit AD6): a readable audit trail
    names = items.people(tenant_id)
    items.label_actors(tenant_id, rows, names)
    for e in rows:
        if e.get("on_behalf_of"):
            e["on_behalf_of_name"] = items.actor_name(e["on_behalf_of"], names)
    ids = sorted({e["work_item_id"] for e in rows if e.get("work_item_id")})
    titles = {r["id"]: r["title"] for r in store.q("SELECT id, title FROM work_item WHERE tenant_id=%s AND id = ANY(%s)",
                                                   (tenant_id, ids))} if ids else {}
    for e in rows:
        e["item_title"] = titles.get(e.get("work_item_id"))
    return {"events": rows, "next": nxt}
