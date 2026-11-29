"""FP&A workspaces: the seven templates, the New Workspace Wizard and the workspace view (spec v2.0 F, I).

A workspace is a Work project with one process from an FP&A template (``modules/budgeting_fpa/processes``), plus an
``fpa_workspace`` row that names its financial artifact (a budget version, a forecast version, a transfer, a month,
a peer basket). Projects reference planning rows; they never hold a copy of them (spec D12).

The wizard works in two calls. ``plan`` (no writes) returns, for the chosen template, scope and period: the data
readiness, the stages and gates in the template's order, for each step the people who may own it — real members
holding the step's role and a data scope covering the workspace — with a suggested owner and why (role grant, scope,
business-unit ownership in the ERP, open workload), segregation-of-duties conflicts and suggested deadlines on the
organisation's calendar. ``create`` validates everything again and writes the project, the process, its plan and the
workspace in ONE transaction (idempotent by key). Nobody is assigned by AI: suggestions are accepted by the person.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from auto_ontology.server.work import items, permissions, runtime, store as wstore

from . import data, eligibility, plans, scope as sc, settings, store

MODULE = "budgeting_fpa"
KEYS = ("W01", "W01S", "W02", "W03", "W04", "W05", "W06", "W07", "WS5")  # WS5: the forecast workspace (FF-FF-09)
PP_PREFIX = "pp_"  # the Planning & Performance templates built anew (modules/budgeting_fpa/processes/PP*.yaml)
#: per key, the Planning & Performance template the wizard starts when several are active (owner decision 13 Nov 2026:
#: the annual budget cycle opens with the 3-step "Set financial targets" process, never the retired six-stage copy)
PREFERRED = {"W01": "pp_targets_fy"}
#: W01S — the annual budget cycle's budget submissions (Step 07, its own process ``pp_budget_submissions_fy``), started
#: after the target set is approved; a separate project type next to W01's target setting


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


# ----------------------------------------------------------------------------------------------- templates


def module_files() -> dict[str, str]:
    """Template key → process file in the module folder."""
    from modules._platform import registry  # noqa: PLC0415

    m = registry.get(MODULE)
    return {d["template_key"]: fname for fname, d in (m.processes() if m else {}).items() if d.get("template_key")}


def published(tenant_id: str) -> dict[str, dict[str, Any]]:
    """The organisation's published FP&A templates by key (W01…W07), with their latest version."""
    rows = store.q("""SELECT t.id AS template_id, t.code, t.status, v.id AS version_id, v.version, v.hash, v.definition
                        FROM process_template t JOIN process_template_version v
                          ON v.tenant_id=t.tenant_id AND v.id=t.latest_version_id
                       WHERE t.tenant_id=%s AND t.module_id=%s AND t.status='active'
                       ORDER BY t.code""", (tenant_id, MODULE))
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        k = (r["definition"] or {}).get("template_key")
        if k not in KEYS:
            continue
        # the rebuilt Planning & Performance template (pp_*) wins over a legacy fpa_* one with the same key, so a
        # tenant where both are active starts the new one (owner decision 13 Nov 2026: legacy templates retired)
        if k in out and str(out[k].get("code") or "").startswith(PP_PREFIX) and not str(r["code"]).startswith(PP_PREFIX):
            continue
        if k in out and out[k].get("code") == PREFERRED.get(k):
            continue
        out[k] = r
    return out


def outline(defn: dict[str, Any]) -> list[dict[str, Any]]:
    """The template's stages in order along its default path, each with its steps (role, gate, SLA)."""
    by = {s["key"]: s for s in defn["steps"]}
    order, k, seen = [], next(s["key"] for s in defn["steps"] if s["type"] == "START"), set()
    while k and k not in seen:
        seen.add(k)
        st = by[k]
        if st["type"] in ("HUMAN_FORM", "HUMAN_REVIEW", "HUMAN_DECISION", "HUMAN_APPROVAL"):
            order.append(st)  # system validations run on their own: nobody is planned onto them
        k = st.get("next") or st.get("on_success") or next(
            (r["next"] for r in st.get("routes") or [] if not r.get("rework")), None)
    stages: list[dict[str, Any]] = []
    for st in order:
        role = (st.get("assignee") or {}).get("role")
        step = {"key": st["key"], "type": st["type"], "title": st.get("title") or st["key"], "role": role,
                "role_label": permissions.ROLES.get(role or "", {}).get("label"), "due_in_days": st.get("due_in_days"),
                "exclude": (st.get("assignee") or {}).get("exclude") or [],
                "gate": ({k2: st["gate"].get(k2) for k2 in ("id", "name", "controls", "hard_controls",
                                                            "independent_signoff")} if st.get("gate") else None)}
        if stages and stages[-1]["stage"] == (st.get("stage") or st.get("title")):
            stages[-1]["steps"].append(step)
        else:
            stages.append({"stage": st.get("stage") or st.get("title"), "steps": [step]})
    return stages


def catalog(tenant_id: str) -> list[dict[str, Any]]:
    """The wizard's first step: the templates this organisation may use (W07 only with peer benchmarking on)."""
    cfg = settings.model(tenant_id)
    pub = published(tenant_id)
    out = []
    for key in KEYS:
        if key == "W07" and not (cfg.peer_benchmarking.enabled and cfg.workflow.peer_review_template_enabled):
            continue
        r = pub.get(key)
        if not r:
            continue
        d = r["definition"]
        st = outline(d)
        out.append({"key": key, "template_id": r["template_id"], "version": r["version"], "version_id": r["version_id"],
                    "title": d["title"], "description": d.get("description"), "output": d.get("output"),
                    "artifact_kind": d.get("artifact_kind"), "data_needs": d.get("data_needs") or [],
                    "startable_by": d.get("startable_by") or [], "stages": st, "stage_count": len(st),
                    "gates": [s["gate"]["id"] for g in st for s in g["steps"] if s["gate"]]})
    return out


# ----------------------------------------------------------------------------------------------- the wizard's plan


def _business_days(start: date, n: int) -> date:
    """``n`` working days after ``start`` (Saturday and Sunday off; no holiday calendar is connected)."""
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _open_load(tenant_id: str) -> dict[str, int]:
    return {r["human_owner_id"]: r["n"] for r in store.q(
        "SELECT human_owner_id, count(*) AS n FROM work_item WHERE tenant_id=%s AND human_owner_id IS NOT NULL "
        "AND state NOT IN ('COMPLETED','CANCELED') GROUP BY human_owner_id", (tenant_id,))}


def _covers(tenant_id: str, user_id: str, entities: list[str], h: dict[str, Any]) -> bool:
    """Does the person's FP&A scope cover the workspace EXACTLY: ``all``, or a grant on every one of its entities?
    A business-unit or cost-centre grant never covers an entity-wide step, also not when the unit sits inside one of
    the entities (S04-R4-01: the old partial-overlap rule let a unit owner be planned onto a multi-entity step)."""
    return eligibility.covers(sc.of(tenant_id, user_id), {"level": "entity", "entities": list(entities)}, h)[0]


#: templates a business-unit owner may start on their own unit's entity (a transfer, an investment case)
UNIT_STARTABLE = ("W03", "W05")


def _readiness(tenant_id: str, needs: list[str]) -> list[dict[str, Any]]:
    out = []
    for e in needs:
        try:
            n = len(data.read(tenant_id, e, _allow_restricted=True))
            out.append({"entity": e, "ok": n > 0, "rows": n, "detail": None if n else "No rows yet."})
        except data.NeedsSetup as exc:
            out.append({"entity": e, "ok": False, "rows": 0, "detail": str(exc)})
    return out


def plan(tenant_id: str, s: sc.Scope, body: dict[str, Any]) -> dict[str, Any]:
    """The wizard's steps 2–5 without writing: readiness, stages, people, suggestions, deadlines, conflicts."""
    key = body.get("template_key")
    tpl = next((t for t in catalog(tenant_id) if t["key"] == key), None)
    if not tpl:
        raise _err(404, "NOT_FOUND", "That workspace type is not available for your organisation.")
    h = data.hierarchy(tenant_id)
    cut = data.cutoff(tenant_id)
    blockers: list[str] = []
    warnings: list[str] = []
    ents = [e for e in body.get("entity_scope") or [] if e]
    if not ents:
        blockers.append("Choose at least one legal entity (or the group).")
    for e in ents:
        if e not in h["entities"]:
            blockers.append(f"Unknown entity {e}.")
        elif not (s.allows(entity_id=e) or (key in UNIT_STARTABLE and any(
                (h["bus"].get(b) or {}).get("entity_id") == e for b in s.bus))):
            # a business-unit owner may start a transfer or investment case on their own unit's entity; every other
            # workspace needs the starter's scope on each whole entity (S04-R4-01)
            blockers.append(f"{h['entities'][e].get('entity_name', e)} is outside your FP&A scope.")
    fy = body.get("fiscal_year")
    if key in ("W01", "W01S", "W02", "W06") and not fy:
        blockers.append("Choose the fiscal year.")
    ac = body.get("actuals_cutoff") or cut
    closed = {p["period"] for p in data.periods(tenant_id) if p.get("status") == "closed"}
    if ac not in closed:  # every workspace reads actuals up to a closed month; an open month is no cutoff (WS-03)
        blockers.append(f"The actuals cutoff {ac} is not a closed month (closed through {cut}).")
    if key == "W03" and not body.get("reference_ids"):
        blockers.append("A budget control case starts from a transfer request: create it in Budget Control first.")
    if key == "W07" and not body.get("reference_ids"):
        warnings.append("No peer basket chosen: the workspace starts with the organisation's sector basket.")
    ready = _readiness(tenant_id, tpl["data_needs"])
    for r in ready:
        if not r["ok"]:
            blockers.append(f"Data not ready: {r['entity']} — {r['detail']}")
    members = sorted(permissions.role_holders(tenant_id).items())
    people = items.people(tenant_id)
    load = _open_load(tenant_id)
    bu_owner = {str(b.get("owner_email") or "").lower(): b for b in h["bus"].values() if b.get("owner_email")}
    email_of = {u: str((people.get(u) or {}).get("email") or "").lower() for u, _ in members}
    chosen: dict[str, str] = {k: v for k, v in (body.get("owners") or {}).items() if v}
    start = date.today()
    cfg = settings.model(tenant_id)
    due_prev = start
    out_stages = []
    planned_submitters: set[str] = set()
    for g in tpl["stages"]:
        steps = []
        for st in g["steps"]:
            role = st["role"]
            holders = [u for u, roles in members if role in roles]
            pool = [u for u in holders if _covers(tenant_id, u, ents, h)]
            ineligible = [{"user_id": u, "name": (people.get(u) or {}).get("name") or u,
                           "why": eligibility.covers(sc.of(tenant_id, u), {"level": "entity", "entities": ents}, h)[1]}
                          for u in holders if u not in pool]
            excluded = set()
            if "started_by" in st["exclude"]:
                excluded.add(s.user_id)
            if "submitters" in st["exclude"]:
                excluded |= planned_submitters
            eligible = [u for u in pool if u not in excluded]
            sugg, why, evidence = None, None, []
            if len(eligible) == 1:
                sugg, why = eligible[0], f"The only person holding {st['role_label']} with a scope covering the workspace."
            elif eligible:
                owners = [u for u in eligible if email_of.get(u) in bu_owner]
                if owners and role == "budget_owner":
                    sugg = owners[0]
                    b = bu_owner[email_of[sugg]]
                    why = f"Owner of business unit {b.get('bu_name')} in the ERP master data."
                    evidence.append({"kind": "erp_business_unit", "ref": f"business_unit:{b.get('bu_id')}"})
                else:
                    sugg = sorted(eligible, key=lambda u: (load.get(u, 0), (people.get(u) or {}).get("name") or u))[0]
                    why = (f"Holds {st['role_label']}, scope covers the workspace, lightest open workload "
                           f"({load.get(sugg, 0)} open items).")
            if sugg:
                evidence.append({"kind": "role_grant", "ref": f"work_role:{sugg}:{role}"})
                evidence.append({"kind": "fpa_scope", "ref": f"fpa_scope:{sugg}"})
            owner = chosen.get(st["key"]) or sugg
            conflict = None
            if not eligible:
                conflict = {"kind": "hard", "message": f"No eligible person: nobody holding {st['role_label']} "
                            "with a covering scope" + (" outside segregation of duties." if pool else ".")}
            elif owner and owner not in eligible:
                conflict = {"kind": "hard", "message": "The chosen person does not hold the step's role, lacks the scope "
                                                       "or is excluded by segregation of duties."}
            elif owner and load.get(owner, 0) >= 15:
                conflict = {"kind": "advisory", "message": f"{(people.get(owner) or {}).get('name', owner)} already has "
                                                           f"{load.get(owner, 0)} open items."}
            if st["type"] == "HUMAN_FORM" and owner:
                planned_submitters.add(owner)
            days = int(st.get("due_in_days") or 2) + (cfg.workflow.review_buffer_days if st["gate"] else 0)
            due_sugg = _business_days(due_prev, days)
            due = (body.get("due") or {}).get(st["key"]) or due_sugg.isoformat()
            if due < due_prev.isoformat():
                conflict = conflict or {"kind": "hard", "message": "This deadline is before the step it depends on."}
            due_prev = max(due_prev, date.fromisoformat(due[:10]))
            steps.append({**st, "scope_required": {"level": "entity", "entities": sorted(ents)},
                          "ineligible": ineligible, "candidates": [{"user_id": u, "name": (people.get(u) or {}).get("name") or u,
                                                 "open_items": load.get(u, 0)} for u in eligible],
                          "suggested_owner": sugg, "why_suggested": why, "evidence": evidence,
                          "last_verified": datetime.now(timezone.utc).isoformat(), "owner": owner,
                          "owner_name": (people.get(owner) or {}).get("name") if owner else None,
                          "suggested_due": due_sugg.isoformat(), "due": due, "conflict": conflict})
        out_stages.append({"stage": g["stage"], "steps": steps})
    hard = [f"{st['title']}: {st['conflict']['message']}" for g in out_stages for st in g["steps"]
            if st["conflict"] and st["conflict"]["kind"] == "hard"]
    target = body.get("target_end_at")
    if target and due_prev.isoformat() > target:
        warnings.append(f"With the template's service levels the last step is due {due_prev.isoformat()}, after your "
                        f"target {target}: shorten deadlines (with a reason) or move the target.")
    return {"template": {k: tpl[k] for k in ("key", "template_id", "version", "title", "stage_count", "gates", "output",
                                             "artifact_kind")},
            "cutoff": cut, "actuals_cutoff": ac, "readiness": ready, "stages": out_stages,
            "blockers": blockers + hard, "warnings": warnings, "ready_to_create": not (blockers or hard),
            "calendar_note": "Working days Monday to Friday; no holiday calendar is connected, so holidays are not "
                             "skipped. Nobody's agenda is read."}


# ----------------------------------------------------------------------------------------------- creating


def _artifact(cur: Any, tenant_id: str, s: sc.Scope, key: str, body: dict[str, Any], ws_id: str,
              kind: str | None = None) -> dict[str, Any]:
    """The financial object the workspace works on — referenced, never copied."""
    fy = body.get("fiscal_year")
    refs = body.get("reference_ids") or []
    if kind == "target_package":  # Step 06: the target package is opened in the project once the baseline is accepted
        return {"kind": "target_package", "ref": None, "workspace": ws_id, "fiscal_year": fy}
    if kind == "budget_cycle":  # Step 07: the cycle is opened in the project on the approved target set (budget/)
        return {"kind": "budget_cycle", "ref": None, "workspace": ws_id, "fiscal_year": fy}
    if key == "W01":
        p = plans.budget_for_year(tenant_id, fy, ("draft", "submitted"))
        if not p:
            pid = store.next_id(cur, tenant_id, "fpa_plan", "plan")
            cur.execute("INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, cutoff, created_by) "
                        "VALUES (%s,%s,'budget',%s,%s,'draft',%s,%s)",
                        (tenant_id, pid, fy, f"FY{fy} budget (draft)", body.get("actuals_cutoff"), s.user_id))
            return {"kind": "budget_plan", "ref": pid}
        return {"kind": "budget_plan", "ref": p["id"]}
    if key in ("W02", "W06", "WS5"):  # WS5 (FF-FF-09): its own forecast version, like the W02 cycle
        base = store.q("SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status IN ('draft','approved',"
                       "'published') ORDER BY created_at DESC LIMIT 1", (tenant_id,), one=True)
        if key == "W06" and base:
            return {"kind": "workforce_plan", "ref": base["id"]}
        pid = store.next_id(cur, tenant_id, "fpa_plan", "plan")
        cur.execute("INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, cutoff, base_plan_id, created_by) "
                    "VALUES (%s,%s,'forecast',%s,%s,'draft',%s,%s,%s)",
                    (tenant_id, pid, fy, body.get("name") or f"Forecast {body.get('actuals_cutoff')}",
                     body.get("actuals_cutoff"), (base or {}).get("id"), s.user_id))
        if base:  # the new version starts from the current working drivers, workforce and capex (copied rows)
            for t, cols in (("fpa_driver_value", "driver_id, entity_id, period, value"),
                            ("fpa_workforce_plan", "entity_id, bu_id, department, period, hires, exits, transfers_in, "
                                                   "transfers_out, cost_per_fte_month, benefits_pct, bonus_pct"),
                            ("fpa_capex_plan", "entity_id, period, project, amount")):
                cur.execute(f"INSERT INTO {t} (tenant_id, plan_id, {cols}) SELECT tenant_id, %s, {cols} FROM {t} "  # noqa: S608
                            "WHERE tenant_id=%s AND plan_id=%s", (pid, tenant_id, base["id"]))
        return {"kind": "workforce_plan" if key == "W06" else "forecast_plan", "ref": pid}
    if key == "W03":
        t = store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s AND id=%s", (tenant_id, refs[0]), one=True)
        if not t or t["state"] != "requested":
            raise _err(409, "STALE_VERSION", "The transfer request is not open.")
        cur.execute("UPDATE fpa_transfer SET process_id=%s WHERE tenant_id=%s AND id=%s", (ws_id, tenant_id, t["id"]))
        return {"kind": "transfer", "ref": t["id"]}
    if key == "W04":
        return {"kind": "monthly_pack", "ref": body.get("actuals_cutoff")}
    if key == "W07":
        b = store.q("SELECT id FROM fpa_peer_basket WHERE tenant_id=%s AND (id = ANY(%s) OR %s) ORDER BY created_at "
                    "LIMIT 1", (tenant_id, refs or [""], not refs), one=True)
        return {"kind": "peer_basket", "ref": (b or {}).get("id")}
    return {"kind": "investment_case", "ref": ws_id}


#: request fields that are never part of what a creation request IS (identity and transport, not content)
_NOT_CONTENT = ("idempotency_key", "tenant_id", "user_id", "created_by", "actor", "_csrf")


def canonical_request(body: dict[str, Any]) -> dict[str, Any]:
    """The creation request as its content, for hashing (S04-R4-05): authority fields dropped (the server resolves the
    organisation and the person), strings trimmed, empty values dropped, entity lists sorted, keys ordered."""
    def norm(v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        if isinstance(v, dict):
            out = {k: norm(x) for k, x in sorted(v.items()) if k not in _NOT_CONTENT}
            return {k: x for k, x in out.items() if x not in (None, "", [], {})}
        if isinstance(v, (list, tuple)):
            items_ = [norm(x) for x in v]
            return sorted(items_, key=store.j) if all(isinstance(x, (str, int, float)) for x in items_) else items_
        return v
    return norm(body)


def request_hash(body: dict[str, Any]) -> str:
    return "sha256:" + store.sha256(canonical_request(body))


def _replay(tenant_id: str, user_id: str, prior: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """A retry with a known idempotency key: the same request gets the first result; a different one is refused
    with nothing written (never the old project presented as if the new request had been created)."""
    stored = ((prior.get("wizard") or {}).get("request")) or {}
    if prior.get("created_by") != user_id or request_hash(stored) != request_hash(body):
        raise _err(409, "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY",
                   "This creation key was already used for a different request. Nothing was created: start again "
                   "from the plan.", workspace_id=None)
    return {"workspace": prior, "project_id": prior.get("project_id"), "process_id": prior.get("process_id"),
            "replayed": True}


def write(cur: Any, tenant_id: str, s: sc.Scope, body: dict[str, Any], p: dict[str, Any], tpl: dict[str, Any],
          steps: dict[str, dict[str, Any]], accepted: list[dict[str, Any]], cid: str, *, owner_id: str | None = None,
          setup_extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Write the project, the FP&A workspace and the process (with its plan) inside the caller's transaction. Shared
    by the legacy ``create`` and the canonical project facade (``auto_ontology/server/projects``): one creation
    path, never two orchestrations. ``owner_id`` is the project lead (default: the creator)."""
    d = tpl["definition"]
    name = (body.get("name") or "").strip()
    owner = owner_id or s.user_id
    ws_id = store.next_id(cur, tenant_id, "fpa_workspace", "ws")
    art = _artifact(cur, tenant_id, s, body["template_key"], body, ws_id, d.get("artifact_kind"))
    proj = wstore.row(cur.execute(
        """INSERT INTO work_project (tenant_id, name, description, owner_id, module_refs, planned_end_at, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (tenant_id, name, (body.get("goal") or d.get("description") or "")[:2000], owner, [MODULE],
         body.get("target_end_at"), s.user_id)).fetchone())
    wstore.event(cur, tenant_id, "project_created", actor_type="human", actor_id=s.user_id, correlation_id=cid,
                 payload={"project": proj["id"], "name": name, "owner": owner, "created_by": s.user_id,
                          "fpa_workspace": ws_id})
    setup = {"workspace_id": ws_id, "template_key": body["template_key"], "fiscal_year": body.get("fiscal_year"),
             "period_start": body.get("period_start"), "period_end": body.get("period_end"),
             "actuals_cutoff": p["actuals_cutoff"], "entity_scope": body.get("entity_scope") or [],
             "artifact": art, "goal": body.get("goal"), "priority": body.get("priority"),
             **(setup_extra or {}),
             "_plan": {"steps": steps, "accepted_suggestions": accepted, "policy": eligibility.POLICY}}
    v = {"id": tpl["version_id"], "version": tpl["version"], "hash": tpl["hash"], "definition": d}
    cur.execute("INSERT INTO fpa_workspace (tenant_id, id, template_key, project_id, process_id, title, fiscal_year, "
                "period_start, period_end, actuals_cutoff, entity_scope, currency, reference_ids, artifact, wizard, "
                "created_by, idempotency_key) VALUES (%s,%s,%s,%s,NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (tenant_id, ws_id, body["template_key"], proj["id"], name, body.get("fiscal_year"),
                 body.get("period_start"), body.get("period_end"), p["actuals_cutoff"],
                 store.j(body.get("entity_scope") or []), data.company(tenant_id).get("reporting_currency"),
                 store.j(body.get("reference_ids") or []), store.j(art),
                 store.j({"plan": p, "request": {k: v2 for k, v2 in body.items() if k != "idempotency_key"},
                          "request_hash": request_hash(body)}),
                 s.user_id, (body.get("idempotency_key") or "").strip() or None))
    proc = runtime.begin(cur, tenant_id, s.user_id, v, name, setup, proj["id"], cid)
    cur.execute("UPDATE fpa_workspace SET process_id=%s WHERE tenant_id=%s AND id=%s", (proc["id"], tenant_id, ws_id))
    for x in accepted:
        cur.execute("""INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, process_id,
                           state, priority, created_by, source_system, source_id, impact)
                       VALUES (%s,'task',%s,%s,%s,%s,%s,'READY',1,%s,'fpa_wizard',%s,%s)""",
                    (tenant_id, str(x.get("title"))[:160], str(x.get("why") or "")[:1000], MODULE, proj["id"],
                     proc["id"], s.user_id, str(x.get("suggestion_id") or ""),
                     store.j({"suggested_by": x.get("suggested_by") or "agent", "accepted_by": s.user_id,
                              "basis": x.get("basis_refs") or [], "proposal_hash": x.get("proposal_hash"),
                              "role": x.get("role")})))
    wstore.event(cur, tenant_id, "fpa_workspace_created", actor_type="human", actor_id=s.user_id, correlation_id=cid,
                 process_id=proc["id"], origin_service="fpa",
                 payload={"workspace": ws_id, "template": body["template_key"], "artifact": art,
                          "owners": {k: v2.get("owner") for k, v2 in steps.items()},
                          "accepted_suggestions": len(accepted)})
    return {"workspace_id": ws_id, "project": proj, "process": proc, "artifact": art}


def create(tenant_id: str, s: sc.Scope, body: dict[str, Any]) -> dict[str, Any]:
    """Wizard step 5: write the project, the process (with its plan of owners and deadlines) and the workspace in one
    transaction — or nothing. Retried with the same idempotency key and the same request, it returns the first result;
    the same key with a different request is refused (409) with nothing written."""
    if not s.can("fpa:workspace:create"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:workspace:create", "creating a workspace"), permission="fpa:workspace:create")
    ikey = (body.get("idempotency_key") or "").strip()
    if not 8 <= len(ikey) <= 120:
        raise _err(422, "MISSING_INPUT", "An idempotency key of 8 to 120 characters.")
    prior = store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND idempotency_key=%s", (tenant_id, ikey), one=True)
    if prior:
        return _replay(tenant_id, s.user_id, prior, body)
    name = (body.get("name") or "").strip()
    if not 3 <= len(name) <= 120:
        raise _err(422, "MISSING_INPUT", "A workspace name of 3 to 120 characters.")
    p = plan(tenant_id, s, body)
    if not p["ready_to_create"]:
        raise _err(422, "MISSING_INPUT", "The workspace is not ready to create.", blockers=p["blockers"])
    tpl = published(tenant_id)[body["template_key"]]
    allowed = set(tpl["definition"].get("startable_by") or [])
    if allowed and not (allowed & s.roles):
        raise _err(403, "ACCESS_DENIED", "Your roles may not start this type of workspace.")
    steps = {st["key"]: {"owner": st["owner"], "due_at": st["due"]} for g in p["stages"] for st in g["steps"]}
    accepted = [x for x in body.get("accepted_suggestions") or [] if x.get("accepted")]
    cid = items.correlation()
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"fpa_ws_create:{tenant_id}:{ikey}",))
        again = cur.execute("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND idempotency_key=%s",
                            (tenant_id, ikey)).fetchone()
        if again:  # a double click that raced the first: it waited for the first commit, and replays it
            out = None
        else:
            out = write(cur, tenant_id, s, body, p, tpl, steps, accepted, cid)
    if out is None:
        return _replay(tenant_id, s.user_id, store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND "
                                                     "idempotency_key=%s", (tenant_id, ikey), one=True), body)
    runtime.wake()
    return {"workspace": store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND id=%s",
                                 (tenant_id, out["workspace_id"]), one=True),
            "project_id": out["project"]["id"], "process_id": out["process"]["id"], "replayed": False}


# ----------------------------------------------------------------------------------------------- views


def by_process(tenant_id: str, process_id: str) -> dict[str, Any] | None:
    return store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s", (tenant_id, process_id), one=True)


def state_of(proc: dict[str, Any], stages: list[dict[str, Any]], reviews: list[dict[str, Any]],
             artifact_status: str | None) -> str:
    """The workspace state (spec F2) from the process, its stages and the latest gate review — server-owned."""
    if proc["status"] == "completed":
        return "published" if artifact_status == "published" else "completed"
    if proc["status"] in ("cancelled", "canceled"):
        return "cancelled"
    last = reviews[0] if reviews else None
    if last and last["status"] in ("queued", "running"):
        return "postgate_agent_review"
    if last and last.get("review") and last["review"]["status"] == "BLOCKER" and last["status"] == "done" \
            and not last["resolutions"]:
        return "blocked"
    if any(x["state"] == "blocked" for x in stages):
        return "blocked"
    cur = next((x for x in stages if x["state"] == "current"), None)
    if cur and cur.get("gate") and cur["gate"].get("review") == "pending":
        return "awaiting_human_gate"
    if cur and any(st.get("state") == "current" and st.get("gate") and st["gate"].get("review") == "pending"
                   for st in cur["steps"]):
        return "awaiting_human_gate"
    if artifact_status == "approved":
        return "approved_pending_publish"
    if last and last["resolutions"] and last["resolutions"][-1]["action"] == "send_back":
        return "needs_rework"
    return "active"


def artifact_status(tenant_id: str, art: dict[str, Any]) -> str | None:
    if art.get("kind") == "target_package" and art.get("workspace"):
        w = store.q("SELECT project_id FROM fpa_workspace WHERE tenant_id=%s AND id=%s", (tenant_id, art["workspace"]),
                    one=True)
        if not w:
            return None
        from auto_ontology.server.targets import service as targets  # noqa: PLC0415

        return targets.project_status(tenant_id, w["project_id"])
    if art.get("kind") == "budget_cycle" and art.get("workspace"):
        w = store.q("SELECT project_id FROM fpa_workspace WHERE tenant_id=%s AND id=%s", (tenant_id, art["workspace"]),
                    one=True)
        if not w:
            return None
        from auto_ontology.server.budget import service as budget  # noqa: PLC0415

        return budget.project_status(tenant_id, w["project_id"])
    if art.get("kind") in ("budget_plan", "forecast_plan", "workforce_plan") and art.get("ref"):
        p = store.q("SELECT status FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, art["ref"]), one=True)
        return (p or {}).get("status")
    if art.get("kind") == "transfer" and art.get("ref"):
        t = store.q("SELECT state FROM fpa_transfer WHERE tenant_id=%s AND id=%s", (tenant_id, art["ref"]), one=True)
        return {"applied": "published"}.get((t or {}).get("state"), (t or {}).get("state"))
    if art.get("kind") == "peer_basket" and art.get("ref"):
        b = store.q("SELECT status FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (tenant_id, art["ref"]), one=True)
        return (b or {}).get("status")
    return None


def view(tenant_id: str, user_id: str, workspace_id: str) -> dict[str, Any]:
    """Workspace Detail: the process view (stages, gates, items, decisions, reviews) with the FP&A artifact."""
    ws = store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND id=%s", (tenant_id, workspace_id), one=True)
    if not ws or not ws["process_id"]:
        raise _err(404, "NOT_FOUND", "No such workspace.")
    pv = runtime.view(tenant_id, user_id, ws["process_id"])
    st = artifact_status(tenant_id, ws["artifact"])
    return {"workspace": ws, **pv, "artifact_status": st,
            "state": state_of(pv["process"], pv["stages"], pv["reviews"], st)}
