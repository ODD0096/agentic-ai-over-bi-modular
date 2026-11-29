"""The canonical project facade (Step 04 §6.2): plan and create a project from a published template, and read the
Project Space — over the existing engines, never beside them.

* **Creation** is one call into ``fpa/workspaces.write`` (the same writer the legacy FP&A wizard used) inside ONE
  transaction that also records the creation request (``work_project_request``) and the lead assignment; the Work
  runtime pins the template version and activates the first human step. No second orchestration exists here.
* **Authority** is resolved on the server: the organisation and the person from the signed session, permissions from
  Work roles, data scope from ``fpa_scope`` with the exact-coverage rule (``fpa/eligibility.py``). Nothing in the body
  grants anything; a ``tenant_id`` in the body is refused by the router's schema.
* **Honesty**: readiness comes from rows and the Step 01 quality report (``readiness.py``) — ``NOT_VERIFIED`` is never
  shown as ready; a project is ``completed`` only after the closure policy passed (process terminal, the budget
  published, no open review); the audit view lists only recorded events and labels what is not recorded.

The canonical wizard starts **W01 · Annual budget** first (Step 04 scope); the other FP&A templates are listed as
``NOT_CONFIGURED`` here and stay startable through the legacy facade while ``FF_LEGACY_FPA_UI`` is on.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.fpa import data, eligibility, plans, scope as sc, workspaces
from auto_ontology.server.work import items, permissions, runtime, store as wstore

from . import readiness, store

CANONICAL = ("W01", "W01S", "WS5")  # W01S: budget submissions (Step 07); WS5: forecast / Latest Estimate (FF-FF-09)
#: roles that may lead a W01 project (besides the template's starters): the module's business owner
LEAD_ROLES = ("head_fpa", "fpa_analyst", "cfo")
PRIORITIES = ("low", "normal", "high", "urgent")
#: the organisation's working time zone (Step 04 default until it is an organisation setting; never the browser's)
DEFAULT_TZ = {
    "qarnet_energy_group": "Asia/Dubai",
    "cedarline_group": "Europe/Amsterdam",
}
DUE_HOUR = time(18, 0)


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


NOT_SET_UP = (
    "The Planning & Performance target-setting template is not published for your organisation yet: an "
    "administrator publishes it (Projects setup, auto_ontology/server/projects/setup.py)."
)


def _pp(row: dict[str, Any] | None) -> bool:
    """Only a rebuilt Planning & Performance template (pp_*) or a module workspace (fpa_ws*, owner 20 Nov 2026: "these
    are the Budgeting & FP&A Work Spaces") is started here, never a retired or legacy fpa_w0* one."""
    code = str((row or {}).get("code") or "")
    return bool(row) and (code.startswith(workspaces.PP_PREFIX) or code.startswith("fpa_ws"))


def _scope(tenant_id: str, user_id: str) -> sc.Scope:
    return sc.require(tenant_id, user_id, "fpa:workspace:create")


def calendar(tenant_id: str) -> dict[str, Any]:
    t = tenancy._load(tenant_id)
    tz = ((getattr(t, "profile", None) or {}).get("timezone")) if t else None
    src = "organisation profile"
    if not tz:
        tz, src = (
            DEFAULT_TZ.get(tenant_id, "UTC"),
            "Step 04 default for the organisation",
        )
    return {
        "timezone": tz,
        "source": src,
        "working_days": "Monday to Friday",
        "holidays": False,
        "note": "Working days only (Monday to Friday). Holidays are not yet considered: no holiday calendar is "
        "connected. Deadlines are at 18:00 in the organisation's time zone.",
    }


def _due_at(day: str, tz: str) -> str:
    """A planned due date (a day in the organisation's calendar) as a timezone-aware instant (S04-R4-07)."""
    d = date.fromisoformat(day[:10])
    return datetime.combine(d, DUE_HOUR, tzinfo=ZoneInfo(tz)).isoformat()


# ----------------------------------------------------------------------------------------------- templates


def templates_for(tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    """Wizard screen 1: the published templates and whether this person may start each now. Reads only."""
    t = sc.tenant_of(tenant_id)
    if not t.has_module(workspaces.MODULE):
        return []
    s = sc.of(tenant_id, user_id)
    holders = permissions.role_holders(tenant_id)
    pub = workspaces.published(tenant_id)
    out = []
    for c in workspaces.catalog(tenant_id):
        why, code = None, None
        missing = sorted(
            {
                st["role"]
                for g in c["stages"]
                for st in g["steps"]
                if st["role"] and not any(st["role"] in r for r in holders.values())
            }
        )
        if not s.can("fpa:workspace:create") or (
            c["startable_by"] and not set(c["startable_by"]) & s.roles
        ):
            code = "NOT_AUTHORIZED"
            why = "Your roles may not start this process. " + (
                f"It is started by: {', '.join(permissions.labels(c['startable_by']))}."
                if c["startable_by"]
                else ""
            )
        elif s.empty:
            code, why = (
                "NOT_AUTHORIZED",
                "You have no FP&A data scope yet: ask your administrator.",
            )
        elif c["key"] not in CANONICAL:
            code = "NOT_CONFIGURED"
            why = (
                "Not yet set up in the new project wizard (Annual budget comes first)."
            )
        elif not _pp(pub.get(c["key"])):
            code, why = "NOT_CONFIGURED", NOT_SET_UP
        elif missing:
            code = "MISSING_ELIGIBLE_ROLES"
            why = (
                "Nobody holds: "
                + ", ".join(permissions.labels(missing))
                + ". An administrator assigns the role."
            )
        out.append(
            {
                **{
                    k: c[k]
                    for k in (
                        "key",
                        "template_id",
                        "version",
                        "version_id",
                        "title",
                        "description",
                        "output",
                        "artifact_kind",
                        "stage_count",
                        "gates",
                        "startable_by",
                        "data_needs",
                    )
                },
                "startable_by_labels": permissions.labels(c["startable_by"]),
                "stages": [
                    {
                        "stage": g["stage"],
                        "steps": [
                            {k: st[k] for k in ("key", "type", "title", "role_label")}
                            | {"gate": (st["gate"] or {}).get("id")}
                            for st in g["steps"]
                        ],
                    }
                    for g in c["stages"]
                ],
                "can_start": code is None,
                "code": code,
                "why_not": why,
                "deliverable": (
                    "An approved target set (G1, Head of FP&A) for budget submissions — targets, not an approved "
                    "budget."
                    if c.get("artifact_kind") == "target_package"
                    else "A reconciled budget draft (G3, financial controller) for the challenge round — not an "
                    "approved or published budget."
                    if c.get("artifact_kind") == "budget_cycle"
                    else c.get("output")
                ),
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- plan


def _legacy_body(body: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "template_key",
        "name",
        "goal",
        "priority",
        "fiscal_year",
        "entity_scope",
        "actuals_cutoff",
        "period_start",
        "period_end",
        "target_end_at",
        "reference_ids",
        "due",
    )
    out = {k: body.get(k) for k in keys if body.get(k) not in (None, "", [], {})}
    out["owners"] = {k: v for k, v in (body.get("owners") or {}).items() if v}
    return out


def _lead(
    tenant_id: str,
    s: sc.Scope,
    body: dict[str, Any],
    ents: list[str],
    h: dict[str, Any],
    names: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """The project lead: a separately validated person (S04-R4-14) — member, holding a lead role, covering the whole
    scope. Default: the Head of FP&A when one is eligible, else the creator (said so, never presented as a choice)."""
    need = {"level": "entity", "entities": ents}
    pool = sorted(
        {u for r in LEAD_ROLES for u in permissions.people_with_role(tenant_id, r)}
    )
    cands = []
    for u in pool:
        why = list(eligibility.check(tenant_id, u, None, need, h))
        roles = permissions.roles_of(tenant_id, u)
        if not set(LEAD_ROLES) & roles:
            why.append("holds no lead role")
        if not why:
            cands.append(
                {
                    "user_id": u,
                    "name": (names.get(u) or {}).get("name") or u,
                    "roles": permissions.labels(sorted(set(LEAD_ROLES) & roles)),
                }
            )
    chosen = (body.get("project_lead") or "").strip() or None
    out: dict[str, Any] = {"candidates": cands, "error": None}
    if chosen:
        why = eligibility.check(tenant_id, chosen, None, need, h)
        if permissions.is_member(tenant_id, chosen) and not set(
            LEAD_ROLES
        ) & permissions.roles_of(tenant_id, chosen):
            why.append(
                "holds no lead role (" + ", ".join(permissions.labels(LEAD_ROLES)) + ")"
            )
        out.update(
            user_id=chosen,
            name=(names.get(chosen) or {}).get("name") or chosen,
            source="selected",
        )
        if why:
            out["error"] = {
                "kind": "scope" if any("scope" in w for w in why) else "role",
                "message": f"The project lead {out['name']} " + "; ".join(why) + ".",
            }
        return out
    head = next(
        (
            c
            for c in cands
            if "head_fpa" in permissions.roles_of(tenant_id, c["user_id"])
        ),
        None,
    )
    if head:
        return {
            **out,
            "user_id": head["user_id"],
            "name": head["name"],
            "source": "default_head_of_fpa",
        }
    me = next((c for c in cands if c["user_id"] == s.user_id), None)
    if me:
        return {
            **out,
            "user_id": me["user_id"],
            "name": me["name"],
            "source": "default_creator",
        }
    return {
        **out,
        "user_id": None,
        "name": None,
        "source": None,
        "error": {
            "kind": "role",
            "message": "Nobody may lead this project: no Head of FP&A, FP&A analyst or CFO "
            "covers the whole scope.",
        },
    }


def _agent_plan(step: dict[str, Any]) -> list[dict[str, Any]]:
    """Which registered agent works on a step, as the template and the Work policy define it (deterministic)."""
    out = []
    if step.get("gate"):
        out.append(
            {
                "agent": "workflow_review",
                "label": "Workflow review agent",
                "when": "after the human decision",
                "authority": "read / verify / propose findings",
            }
        )
    if step["type"] in ("HUMAN_APPROVAL", "HUMAN_FORM"):
        out.append(
            {
                "agent": "work_preparer",
                "label": "Decision preparer",
                "when": "on request in the Task Cockpit",
                "authority": "read / propose",
            }
        )
    return out


def plan(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Wizard screens 2–5 without writing: readiness (two policies), stages with eligible owners, lead, deadlines in the
    organisation's time zone, conflicts, and a hash of what was validated."""
    s = _scope(tenant_id, user_id)
    key = body.get("template_key")
    if key not in CANONICAL:
        raise _err(
            422,
            "NOT_CONFIGURED",
            "This process is not yet set up in the new project wizard.",
        )
    pub = workspaces.published(tenant_id).get(key)
    tpl = next((c for c in workspaces.catalog(tenant_id) if c["key"] == key), None)
    if not _pp(pub) or not tpl:
        raise _err(422, "NOT_CONFIGURED", NOT_SET_UP)
    lb = _legacy_body(body)
    lp = workspaces.plan(tenant_id, s, lb)
    h = data.hierarchy(tenant_id)
    names = items.people(tenant_id)
    cal = calendar(tenant_id)
    ents = sorted({e for e in body.get("entity_scope") or [] if e})
    cut = lp["cutoff"]
    rd = readiness.assess(tenant_id, tpl["data_needs"], cut)
    blocking: list[dict[str, Any]] = []
    warnings: list[str] = list(lp["warnings"])
    for b in lp["blockers"]:
        if b.startswith("Data not ready:"):
            continue  # replaced by the two-policy readiness below
        if any(
            b.startswith(f"{st['title']}:") for g in lp["stages"] for st in g["steps"]
        ):
            continue  # step conflicts are recomputed per step below
        blocking.append({"kind": "input", "message": b})
    for m in rd["start"]["blockers"]:
        blocking.append({"kind": "data", "message": m})
    if tpl.get("artifact_kind") == "budget_cycle":  # Step 07: never started without an approved target set (G1)
        from auto_ontology.server.budget import service as budget  # noqa: PLC0415

        tg = budget.target_gate(tenant_id, body.get("fiscal_year"))
        if not tg["ok"]:
            blocking.append({"kind": "input", "message": tg["message"]})
    explicit = {k: v for k, v in (body.get("owners") or {}).items() if v}
    today = datetime.now(ZoneInfo(cal["timezone"])).date()
    due_prev = today
    stages = []
    for g in lp["stages"]:
        steps = []
        for st in g["steps"]:
            need = st["scope_required"]
            cand = [c["user_id"] for c in st["candidates"]]
            owner = explicit.get(st["key"])
            conflict = None
            if not cand:
                lacking = (
                    f" ({len(st['ineligible'])} role holder(s) lack the scope)"
                    if st["ineligible"]
                    else ""
                )
                conflict = {
                    "kind": "hard",
                    "code": "MISSING_ELIGIBLE",
                    "message": f"Nobody eligible: no one holding {st['role_label']} covers the whole scope "
                    f"outside segregation of duties{lacking}. An administrator assigns the role "
                    "or the data scope (Admin → Roles).",
                }
            elif owner and owner not in cand:
                why = eligibility.check(tenant_id, owner, st["role"], need, h)
                if not why:
                    why = ["is excluded by segregation of duties"]
                kind = "scope" if any("scope" in w for w in why) else "role"
                conflict = {
                    "kind": "hard",
                    "code": "SCOPE" if kind == "scope" else "ASSIGNMENT",
                    "message": f"{(names.get(owner) or {}).get('name', owner)} "
                    + "; ".join(why)
                    + ".",
                }
            due = (body.get("due") or {}).get(st["key"]) or st["suggested_due"]
            due_conf = None
            try:
                dd = date.fromisoformat(due[:10])
            except ValueError:
                dd, due_conf = (
                    None,
                    {"kind": "hard", "code": "DATE", "message": "Not a date."},
                )
            if dd and dd < today:
                due_conf = {
                    "kind": "hard",
                    "code": "DATE",
                    "message": "This deadline is in the past.",
                }
            elif dd and dd < due_prev:
                due_conf = {
                    "kind": "hard",
                    "code": "DATE",
                    "message": "This deadline is before the step it depends on.",
                }
            elif dd and dd.weekday() >= 5:
                due_conf = {
                    "kind": "advisory",
                    "code": "DATE",
                    "message": "Falls on a weekend (not a working day).",
                }
            if dd:
                due_prev = max(due_prev, dd)
            advisory = None
            if not conflict and cand and not owner:
                advisory = (
                    f"No owner chosen: the step goes to the shared queue of {len(cand)} eligible people."
                    if len(cand) > 1
                    else "No owner chosen: the only eligible person gets it at activation."
                )
            elif not conflict and owner:
                load = next(
                    (
                        c["open_items"]
                        for c in st["candidates"]
                        if c["user_id"] == owner
                    ),
                    0,
                )
                if load >= 15:
                    advisory = f"{(names.get(owner) or {}).get('name', owner)} already has {load} open items."
            steps.append(
                {
                    "key": st["key"],
                    "type": st["type"],
                    "title": st["title"],
                    "role": st["role"],
                    "role_label": st["role_label"],
                    "gate": st["gate"],
                    "exclude": st["exclude"],
                    "scope_required": need,
                    "candidates": st["candidates"],
                    "ineligible": st["ineligible"],
                    "suggested_owner": st["suggested_owner"],
                    "why_suggested": st["why_suggested"],
                    "suggestion_basis": st["evidence"],
                    "verified_at": st["last_verified"],
                    "owner": owner,
                    "owner_name": (names.get(owner) or {}).get("name")
                    if owner
                    else None,
                    "assignment": "person"
                    if owner or len(cand) == 1
                    else ("queue" if cand else "nobody"),
                    "suggested_due": st["suggested_due"],
                    "due": dd.isoformat() if dd else due,
                    "due_at": _due_at(dd.isoformat(), cal["timezone"]) if dd else None,
                    "conflict": conflict,
                    "due_conflict": due_conf,
                    "advisory": advisory,
                    "agents": _agent_plan(st),
                }
            )
            for c in (conflict, due_conf):
                if c and c["kind"] == "hard":
                    blocking.append(
                        {
                            "kind": {
                                "SCOPE": "scope",
                                "ASSIGNMENT": "assignment",
                                "MISSING_ELIGIBLE": "assignment",
                                "DATE": "deadline",
                            }[c["code"]],
                            "step": st["key"],
                            "message": f"{st['title']}: {c['message']}",
                        }
                    )
            if advisory:
                warnings.append(f"{st['title']}: {advisory}")
            if due_conf and due_conf["kind"] == "advisory":
                warnings.append(f"{st['title']}: {due_conf['message']}")
        stages.append({"stage": g["stage"], "steps": steps})
    lead = _lead(tenant_id, s, body, ents, h, names)
    if lead["error"]:
        blocking.append(
            {
                "kind": "scope" if lead["error"]["kind"] == "scope" else "assignment",
                "step": "project_lead",
                "message": lead["error"]["message"],
            }
        )
    if rd["start"]["data_review_required"]:
        warnings.append(
            "Data review required: the data is present but not certified. Official baseline sign-off and "
            "target approval stay blocked until it is."
        )
    req = workspaces.canonical_request(
        {k: v for k, v in body.items() if k not in ("plan_hash", "accept_plan")}
    )
    validated = {
        "template_version_id": pub["version_id"],
        "template_hash": pub["hash"],
        "request": req,
        "eligible": {
            st["key"]: sorted(c["user_id"] for c in st["candidates"])
            for g in stages
            for st in g["steps"]
        },
        "lead": lead.get("user_id"),
        "lead_ok": not lead["error"],
        "readiness": {i["data_need"]: i["state"] for i in rd["items"]},
        "start": rd["start"]["allowed"],
        "cutoff": cut,
        "timezone": cal["timezone"],
    }
    company = data.company(tenant_id)
    allowed_ents = [
        {
            "entity_id": e,
            "name": v.get("entity_name") or e,
            "covered": s.allows(entity_id=e),
        }
        for e, v in sorted(h["entities"].items())
    ]
    closed = sorted(
        {p["period"] for p in data.periods(tenant_id) if p.get("status") == "closed"},
        reverse=True,
    )
    return {
        "template": {
            "key": key,
            "code": pub["code"],
            "template_id": pub["template_id"],
            "version_id": pub["version_id"],
            "version": pub["version"],
            "hash": pub["hash"],
            "title": tpl["title"],
            "module_id": workspaces.MODULE,
            "stage_count": tpl["stage_count"],
            "gates": tpl["gates"],
            "output": tpl["output"],
            "artifact_kind": tpl["artifact_kind"],
        },
        "organisation": {
            "tenant_id": tenant_id,
            "name": sc.tenant_of(tenant_id).display_name,
            "resolved": "from your signed session",
        },
        "creator": {
            "user_id": s.user_id,
            "name": (names.get(s.user_id) or {}).get("name") or s.user_id,
        },
        "project": {
            "name": (body.get("name") or "").strip(),
            "goal": (body.get("goal") or "").strip() or None,
            "goal_basis": "user-supplied, not verified evidence",
            "fiscal_year": body.get("fiscal_year"),
            "priority": body.get("priority"),
            "scope": ents,
        },
        "entities": allowed_ents,
        "closed_periods": closed[:12],
        "currency": company.get("reporting_currency"),
        "cutoff": cut,
        "actuals_cutoff": lp["actuals_cutoff"],
        "lead": lead,
        "readiness": rd,
        "stages": stages,
        "calendar": cal,
        "blocking_errors": blocking,
        "advisory_warnings": warnings,
        "ai_suggestions": {
            "available": False,
            "items": [],
            "note": "Optional AI task suggestions are not switched on; this plan is deterministic.",
        },
        "on_create": [
            "Creates the project and links an FP&A workspace reference to it.",
            f"Pins {tpl['title']} version {pub['version']} (hash {pub['hash'][:12]}).",
            "Creates or links the draft budget it works on (a reference, no figures are copied).",
            "Stores the owner and deadline plan; activates the first step for its owner.",
            "Does not approve targets and does not publish a budget.",
        ],
        "plan_hash": "sha256:" + wstore.sha256(validated),
        "ready_to_create": not blocking,
    }


# ----------------------------------------------------------------------------------------------- create


def _request_row(tenant_id: str, key: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM work_project_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )


def _replayed(
    tenant_id: str, user_id: str, prior: dict[str, Any], rh: str
) -> dict[str, Any]:
    if prior["request_hash"] != rh or prior["created_by"] != user_id:
        raise _err(
            409,
            "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY",
            "This creation key was already used for a different request. Nothing was created: plan again.",
        )
    return {
        "project_id": prior["project_id"],
        "process_id": prior["process_id"],
        "workspace_id": prior["workspace_id"],
        "template": {
            "version_id": prior["template_version_id"],
            "hash": prior["template_hash"],
        },
        "request_hash": rh,
        "replayed": True,
        "href": f"/projects/{prior['project_id']}",
    }


def create(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Wizard screen 5 → Create: re-check everything now, then write the project, the pinned process, the workspace
    reference, the plan and the request in ONE transaction. Same key + same request → the same ids; same key +
    another request → 409 with nothing written."""
    s = _scope(tenant_id, user_id)
    ikey = (body.get("idempotency_key") or "").strip()
    if not 8 <= len(ikey) <= 120:
        raise _err(422, "MISSING_INPUT", "An idempotency key of 8 to 120 characters.")
    content = {k: v for k, v in body.items() if k != "idempotency_key"}
    rh = workspaces.request_hash(content)
    prior = _request_row(tenant_id, ikey)
    if prior:
        return _replayed(tenant_id, user_id, prior, rh)
    if store.q(
        "SELECT 1 FROM fpa_workspace WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, ikey),
    ):
        raise _err(
            409,
            "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY",
            "This creation key was already used.",
        )
    name = (body.get("name") or "").strip()
    if not 3 <= len(name) <= 120:
        raise _err(422, "MISSING_INPUT", "A project name of 3 to 120 characters.")
    if body.get("priority") and body["priority"] not in PRIORITIES:
        raise _err(
            422, "MISSING_INPUT", "Priority is one of " + ", ".join(PRIORITIES) + "."
        )
    pub = workspaces.published(tenant_id).get(body.get("template_key") or "")
    if not _pp(pub):
        raise _err(422, "NOT_CONFIGURED", NOT_SET_UP)
    if body.get("template_version_id") != pub["version_id"]:
        raise _err(
            409,
            "TEMPLATE_CHANGED",
            f"The process was republished (now version {pub['version']}) since you "
            "planned: plan again; a running project keeps its pinned version.",
            current_version_id=pub["version_id"],
        )
    if body.get("accepted_suggestions"):
        raise _err(
            422,
            "INVALID_SUGGESTION",
            "No AI task suggestion was offered in this plan, so none can be accepted.",
        )
    p = plan(
        tenant_id,
        user_id,
        {
            k: v
            for k, v in content.items()
            if k
            not in (
                "template_version_id",
                "plan_hash",
                "accept_plan",
                "accepted_suggestions",
            )
        },
    )
    hard = p["blocking_errors"]
    scope_errs = [b for b in hard if b["kind"] == "scope"]
    assign_errs = [b for b in hard if b["kind"] == "assignment"]
    if scope_errs:
        raise _err(
            409,
            "SCOPE_CHANGED",
            "An owner or the lead does not cover the project's scope (now): plan again.",
            errors=[b["message"] for b in scope_errs],
        )
    if assign_errs:
        raise _err(
            422,
            "INVALID_ASSIGNMENT",
            "The plan names someone who may not take a step.",
            errors=[b["message"] for b in assign_errs],
        )
    if body.get("plan_hash") and body["plan_hash"] != p["plan_hash"]:
        raise _err(
            409,
            "PLAN_CHANGED",
            "Roles, scope or data readiness changed since you planned: review the plan "
            "again.",
        )
    if any(b["kind"] == "data" for b in hard):
        raise _err(
            422,
            "DATA_NOT_READY",
            "Required data is not available to start this project.",
            errors=[b["message"] for b in hard if b["kind"] == "data"],
        )
    if hard:
        raise _err(
            422,
            "MISSING_INPUT",
            "The project is not ready to create.",
            errors=[b["message"] for b in hard],
        )
    if body.get("accept_plan") is not True:
        raise _err(
            422,
            "MISSING_INPUT",
            "Accept the plan (owners and deadlines) before creating.",
        )
    tpl = {
        "version_id": pub["version_id"],
        "version": pub["version"],
        "hash": pub["hash"],
        "definition": pub["definition"],
    }
    allowed = set(pub["definition"].get("startable_by") or [])
    if allowed and not (allowed & s.roles):
        raise _err(403, "ACCESS_DENIED", "Your roles may not start this process.")
    now = datetime.now(timezone.utc).isoformat()
    steps = {
        st["key"]: {
            "owner": st["owner"],
            "due_at": st["due_at"],
            "scope": st["scope_required"],
            "planned_by": user_id,
            "planned_at": now,
        }
        for g in p["stages"]
        for st in g["steps"]
    }
    lead = p["lead"]["user_id"]
    rd = p["readiness"]
    wbody = {**_legacy_body(content), "name": name, "idempotency_key": ikey}
    cid = items.correlation()
    with wstore.tx() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"project_create:{tenant_id}:{ikey}",),
        )
        if cur.execute(
            "SELECT 1 FROM work_project_request WHERE tenant_id=%s AND idempotency_key=%s",
            (tenant_id, ikey),
        ).fetchone():
            out = None  # a double click that waited for the first one's commit
        else:
            out = workspaces.write(
                cur,
                tenant_id,
                s,
                wbody,
                {**p, "actuals_cutoff": p["actuals_cutoff"]},
                tpl,
                steps,
                [],
                cid,
                owner_id=lead,
                setup_extra={
                    "project_lead": lead,
                    "created_via": "projects.create_from_template",
                    "timezone": p["calendar"]["timezone"],
                    "data_review_required": rd["start"]["data_review_required"],
                    "readiness_report": rd["report"],
                    "certification": rd["certification"]["state"],
                },
            )
            pid, prc = out["project"]["id"], out["process"]["id"]
            cur.execute(
                """INSERT INTO work_project_request (tenant_id, idempotency_key, request_hash, request, plan_hash,
                               template_key, template_version_id, template_hash, project_id, process_id, workspace_id,
                               project_lead, created_by, readiness)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    tenant_id,
                    ikey,
                    rh,
                    wstore.j(workspaces.canonical_request(content)),
                    p["plan_hash"],
                    body["template_key"],
                    pub["version_id"],
                    pub["hash"],
                    pid,
                    prc,
                    out["workspace_id"],
                    lead,
                    user_id,
                    wstore.j(
                        {
                            "items": {i["data_need"]: i["state"] for i in rd["items"]},
                            "start": {
                                k: rd["start"][k]
                                for k in ("allowed", "data_review_required")
                            },
                            "policy": rd["start"]["policy"]["id"],
                            "certification": rd["certification"],
                            "report": rd["report"],
                            "badges": [b["id"] for b in rd["badges"]],
                        }
                    ),
                ),
            )
            wstore.event(
                cur,
                tenant_id,
                "project_lead_assigned",
                actor_type="human",
                actor_id=user_id,
                correlation_id=cid,
                process_id=prc,
                reason="Lead validated: member, lead role, scope covers the whole project.",
                payload={
                    "project": pid,
                    "lead": lead,
                    "created_by": user_id,
                    "source": p["lead"]["source"],
                    "scope": p["project"]["scope"],
                    "policy": eligibility.POLICY,
                },
            )
            wstore.event(
                cur,
                tenant_id,
                "project_created_from_template",
                actor_type="human",
                actor_id=user_id,
                correlation_id=cid,
                process_id=prc,
                idempotency_key=ikey,
                template_version_id=pub["version_id"],
                payload={
                    "project": pid,
                    "workspace": out["workspace_id"],
                    "template": body["template_key"],
                    "version": pub["version"],
                    "hash": pub["hash"],
                    "request_hash": rh,
                    "plan_hash": p["plan_hash"],
                    "artifact": out["artifact"],
                    "readiness": {i["data_need"]: i["state"] for i in rd["items"]},
                    "data_review_required": rd["start"]["data_review_required"],
                    "certification": rd["certification"]["state"],
                },
            )
    if out is None:
        return _replayed(tenant_id, user_id, _request_row(tenant_id, ikey), rh)
    runtime.wake()
    return {
        "project_id": out["project"]["id"],
        "process_id": out["process"]["id"],
        "workspace_id": out["workspace_id"],
        "template": {
            "key": body["template_key"],
            "version_id": pub["version_id"],
            "version": pub["version"],
            "hash": pub["hash"],
        },
        "request_hash": rh,
        "plan_hash": p["plan_hash"],
        "replayed": False,
        "data_review_required": rd["start"]["data_review_required"],
        "href": f"/projects/{out['project']['id']}",
    }


# ----------------------------------------------------------------------------------------------- the Project Space


def _visible(
    tenant_id: str, user_id: str, project_id: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The project and its processes, or 404 — also for another organisation's id (no metadata leaks)."""
    p = store.q(
        "SELECT * FROM work_project WHERE tenant_id=%s AND id=%s",
        (tenant_id, project_id),
        one=True,
    )
    if not p:
        raise _err(404, "NOT_FOUND", "No such project.")
    procs = store.q(
        """SELECT p.*, v.version, v.hash, v.definition FROM process_instance p
                        JOIN process_template_version v ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id
                       WHERE p.tenant_id=%s AND p.project_id=%s ORDER BY p.started_at""",
        (tenant_id, project_id),
    )
    for r in procs:
        r["module_id"] = (r["definition"] or {}).get("module_id")
    perms = permissions.permissions_of(tenant_id, user_id)
    ok = (
        p["owner_id"] == user_id
        or p["created_by"] == user_id
        or bool({"work:admin", "audit:read_all"} & perms)
        or any(runtime.can_see_process(tenant_id, user_id, r) for r in procs)
        or bool(
            store.q(
                "SELECT 1 FROM work_item WHERE tenant_id=%s AND project_id=%s AND (human_owner_id=%s OR "
                "created_by=%s) LIMIT 1",
                (tenant_id, project_id, user_id, user_id),
            )
        )
    )
    if not ok:
        raise _err(404, "NOT_FOUND", "No such project.")
    return p, procs


def _workspace(tenant_id: str, procs: list[dict[str, Any]]) -> dict[str, Any] | None:
    for r in procs:
        ws = workspaces.by_process(tenant_id, r["id"])
        if ws:
            return ws
    return None


def lifecycle(
    tenant_id: str,
    project: dict[str, Any],
    procs: list[dict[str, Any]],
    ws: dict[str, Any] | None,
) -> dict[str, Any]:
    """The project's state from its rows (S04-R4-06): ``completed`` only once closed under the closure policy; else
    the precise state — never "completed" just because a process ended."""
    art_status = workspaces.artifact_status(tenant_id, ws["artifact"]) if ws else None
    reasons: list[str] = []
    if project["status"] == "completed":
        return {
            "state": "completed",
            "label": "Completed",
            "closable": False,
            "reasons": [],
            "artifact_status": art_status,
        }
    if project["status"] in ("cancelled", "canceled"):
        return {
            "state": "cancelled",
            "label": "Cancelled",
            "closable": False,
            "reasons": [],
            "artifact_status": art_status,
        }
    if not procs:
        return {
            "state": "active",
            "label": "Active · no process yet",
            "closable": False,
            "reasons": ["No process has been started in this project."],
            "artifact_status": art_status,
        }
    if any(r["status"] == "suspended" for r in procs):
        return {
            "state": "blocked",
            "label": "Blocked · a process is suspended",
            "closable": False,
            "reasons": [
                "A process is suspended: an administrator resumes it; the project stays open."
            ],
            "artifact_status": art_status,
        }
    running = [
        r for r in procs if r["status"] not in ("completed", "cancelled", "canceled")
    ]
    pending = store.q(
        "SELECT count(*) AS n FROM gate_review_request WHERE tenant_id=%s AND process_id = ANY(%s) "
        "AND status IN ('queued','running')",
        (tenant_id, [r["id"] for r in procs]),
        one=True,
    )["n"]
    if running:
        r = running[0]
        pv = runtime.view(tenant_id, r["started_by"], r["id"]) if ws else None
        st = (
            workspaces.state_of(r, pv["stages"], pv["reviews"], art_status)
            if pv
            else "active"
        )
        cur = next(
            (x for x in (pv or {}).get("stages") or [] if x.get("state") == "current"),
            None,
        )
        where = f" · {cur['stage']}" if cur and cur.get("stage") else ""
        label = {
            "awaiting_human_gate": "Awaiting human",
            "postgate_agent_review": "In review · post-gate agent review",
            "blocked": "Blocked",
            "needs_rework": "Needs rework",
            "approved_pending_publish": "Approved · awaiting publish verification",
        }.get(st, "Active")
        return {
            "state": st,
            "label": label + where,
            "closable": False,
            "reasons": ["The process is still running."],
            "artifact_status": art_status,
        }
    if (
        ws
        and (ws.get("artifact") or {}).get("kind") == "budget_plan"
        and art_status != "published"
    ):
        reasons.append(
            f"The budget is {art_status or 'missing'}, not published: no G6 publication is recorded."
        )
    if (
        ws
        and (ws.get("artifact") or {}).get("kind") == "target_package"
        and art_status != "approved_for_budget_submissions"
    ):
        reasons.append(
            "No target set is approved at G1: the target package is "
            + (art_status or "not created").replace("_", " ")
            + "."
        )
    if (
        ws
        and (ws.get("artifact") or {}).get("kind") == "budget_cycle"
        and art_status != "reconciled_draft"
    ):
        reasons.append(
            "No reconciled budget draft: the budget cycle is "
            + (art_status or "not opened").replace("_", " ")
            + "."
        )
    if pending:
        reasons.append(f"{pending} post-gate review(s) still open.")
    if reasons:
        return {
            "state": "process_complete_pending",
            "label": "Process complete · " + reasons[0].rstrip("."),
            "closable": False,
            "reasons": reasons,
            "artifact_status": art_status,
        }
    return {
        "state": "ready_to_close",
        "label": "Process complete · ready to close",
        "closable": True,
        "reasons": [],
        "artifact_status": art_status,
    }


def space(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """The Project Space's frame: overview of process facts only (no finance KPI), tabs and the default tab."""
    p, procs = _visible(tenant_id, user_id, project_id)
    ws = _workspace(tenant_id, procs)
    names = items.people(tenant_id)
    life = lifecycle(tenant_id, p, procs, ws)
    req = store.q(
        "SELECT * FROM work_project_request WHERE tenant_id=%s AND project_id=%s",
        (tenant_id, project_id),
        one=True,
    )
    lead_proc = next(
        (r for r in procs if r["status"] == "running"), procs[-1] if procs else None
    )
    stg = (
        runtime.stages(tenant_id, lead_proc, lead_proc["definition"])
        if lead_proc
        else []
    )
    blockers = store.q(
        "SELECT id, title, blocked_reason FROM work_item WHERE tenant_id=%s AND project_id=%s AND "
        "state='BLOCKED' ORDER BY updated_at DESC LIMIT 10",
        (tenant_id, project_id),
    )
    nxt = store.q(
        "SELECT id, title, due_at, human_owner_id, assignee_role, state FROM work_item WHERE tenant_id=%s AND "
        "project_id=%s AND state NOT IN ('COMPLETED','CANCELED') ORDER BY due_at NULLS LAST LIMIT 1",
        (tenant_id, project_id),
        one=True,
    )
    perms = permissions.permissions_of(tenant_id, user_id)
    completed = life["state"] == "completed"
    setup = (lead_proc or {}).get("setup") or {}
    ent_names = {}
    if ws:
        try:
            ent_names = {
                e: (v.get("entity_name") or e)
                for e, v in data.hierarchy(tenant_id)["entities"].items()
            }
        except data.NeedsSetup:
            ent_names = {}
    cert = readiness.certification(tenant_id, project_id=project_id) if ws else None
    return {
        "project": {
            **{
                k: p[k]
                for k in (
                    "id",
                    "name",
                    "description",
                    "status",
                    "created_at",
                    "planned_end_at",
                    "module_refs",
                )
            },
            "lead": {
                "id": p["owner_id"],
                "name": (names.get(p["owner_id"]) or {}).get("name") or p["owner_id"],
            },
            "creator": {
                "id": p["created_by"],
                "name": (names.get(p["created_by"]) or {}).get("name")
                or p["created_by"],
            },
            "goal_basis": "user-supplied",
        },
        "lifecycle": life,
        "process": {
            "id": lead_proc["id"],
            "title": lead_proc["title"],
            "status": lead_proc["status"],
            "template": {
                "id": lead_proc["definition"].get("id"),
                "title": lead_proc["definition"].get("title"),
                "version": lead_proc["version"],
                "version_id": lead_proc["template_version_id"],
                "hash": lead_proc["hash"],
            },
            "started_at": lead_proc["started_at"],
            "completed_at": lead_proc["completed_at"],
        }
        if lead_proc
        else None,
        "processes": [
            {"id": r["id"], "title": r["title"], "status": r["status"]} for r in procs
        ],
        "stages": stg,
        "workspace": {
            "id": ws["id"],
            "template_key": ws["template_key"],
            "fiscal_year": ws["fiscal_year"],
            "actuals_cutoff": ws["actuals_cutoff"],
            "currency": ws["currency"],
            "scope": [
                {"entity_id": e, "name": ent_names.get(e, e)}
                for e in ws["entity_scope"] or []
            ],
            "artifact": ws["artifact"],
        }
        if ws
        else None,
        "data_review_required": bool(setup.get("data_review_required")),
        "certification": cert,
        "request": {
            "request_hash": req["request_hash"],
            "plan_hash": req["plan_hash"],
            "readiness": req["readiness"],
        }
        if req
        else None,
        "blockers": blockers,
        "next": {
            **nxt,
            "owner_name": (names.get(nxt["human_owner_id"]) or {}).get("name")
            if nxt.get("human_owner_id")
            else None,
        }
        if nxt
        else None,
        "tabs": ["audit", "work", "artifacts"]
        if completed
        else ["overview", "work", "artifacts", "audit"],
        "default_tab": "audit" if completed else "overview",
        "read_only": completed,
        "can_close": life["closable"]
        and (p["owner_id"] == user_id or "fpa:gate:approve:any" in perms),
    }


def people(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """Work & People: for each human step, the accountable owner planned and now, whether they are still eligible
    (re-checked now), the work items, the assignment history and the agents preparing."""
    p, procs = _visible(tenant_id, user_id, project_id)
    names = items.people(tenant_id)
    h = None
    out = []
    for r in procs:
        defn = r["definition"]
        plan_ = ((r.get("setup") or {}).get("_plan") or {}).get("steps") or {}
        ents = (r.get("setup") or {}).get("entity_scope") or []
        if ents and h is None:
            try:
                h = data.hierarchy(tenant_id)
            except data.NeedsSetup:
                h = {"entities": {}, "bus": {}, "cost_centers": {}}
        its = store.q(
            """SELECT w.*, s.step_key FROM work_item w LEFT JOIN process_step_instance s
                          ON s.tenant_id=w.tenant_id AND s.id=w.step_instance_id
                         WHERE w.tenant_id=%s AND w.process_id=%s ORDER BY w.created_at""",
            (tenant_id, r["id"]),
        )
        ids = [i["id"] for i in its]
        asg = (
            store.q(
                "SELECT * FROM work_assignment WHERE tenant_id=%s AND work_item_id = ANY(%s) ORDER BY id",
                (tenant_id, ids),
            )
            if ids
            else []
        )
        runs = (
            store.q(
                "SELECT id, work_item_id, run_state, model, created_at, ended_at, error FROM agent_work_run "
                "WHERE tenant_id=%s AND work_item_id = ANY(%s) ORDER BY created_at DESC",
                (tenant_id, ids),
            )
            if ids
            else []
        )
        reviews = store.q(
            "SELECT gate_id, status, created_at FROM gate_review WHERE tenant_id=%s AND process_id=%s "
            "ORDER BY created_at",
            (tenant_id, r["id"]),
        )
        for g in (
            workspaces.outline(defn)
            if (defn.get("template_key"))
            else [
                {
                    "stage": None,
                    "steps": [
                        {
                            "key": s["key"],
                            "type": s["type"],
                            "title": s.get("title") or s["key"],
                            "role": (s.get("assignee") or {}).get("role"),
                            "gate": s.get("gate"),
                        }
                        for s in defn["steps"]
                        if s["type"] not in ("START", "END")
                    ],
                }
            ]
        ):
            for st in g["steps"]:
                pl = plan_.get(st["key"]) or {}
                planned = pl.get("owner")
                now_ok = None
                if planned and ents and h is not None:
                    why = eligibility.check(
                        tenant_id,
                        planned,
                        st.get("role"),
                        pl.get("scope") or {"level": "entity", "entities": ents},
                        h,
                    )
                    now_ok = {
                        "eligible": not why,
                        "why": why,
                        "checked_at": datetime.now(timezone.utc).isoformat(),
                    }
                mine = [i for i in its if i.get("step_key") == st["key"]]
                rows = []
                for i in mine:
                    run = next((x for x in runs if x["work_item_id"] == i["id"]), None)
                    rows.append(
                        {
                            "id": i["id"],
                            "title": i["title"],
                            "state": i["state"],
                            "due_at": i["due_at"],
                            "owner": {
                                "id": i["human_owner_id"],
                                "name": (names.get(i["human_owner_id"]) or {}).get(
                                    "name"
                                ),
                            }
                            if i["human_owner_id"]
                            else None,
                            "queue_role": permissions.ROLES.get(
                                i["assignee_role"] or "", {}
                            ).get("label")
                            if not i["human_owner_id"]
                            else None,
                            "blocked_reason": i["blocked_reason"],
                            "readiness": i["readiness"],
                            "agent": {
                                "run_state": run["run_state"],
                                "at": run["created_at"],
                            }
                            if run
                            else None,
                            "assignments": [
                                {
                                    "actor": (names.get(a["actor_id"]) or {}).get(
                                        "name"
                                    )
                                    or a["actor_id"],
                                    "actor_type": a["actor_type"],
                                    "responsibility": a["responsibility"],
                                    "assigned_by": (
                                        names.get(a["assigned_by"]) or {}
                                    ).get("name")
                                    or a["assigned_by"],
                                    "assigned_at": a["assigned_at"],
                                    "revoked_at": a["revoked_at"],
                                    "reason": a["delegation_reason"],
                                }
                                for a in asg
                                if a["work_item_id"] == i["id"]
                            ],
                        }
                    )
                gate = (
                    (st.get("gate") or {}).get("id")
                    if isinstance(st.get("gate"), dict)
                    else None
                )
                out.append(
                    {
                        "process_id": r["id"],
                        "stage": g["stage"],
                        "key": st["key"],
                        "title": st["title"],
                        "type": st["type"],
                        "role": st.get("role"),
                        "role_label": permissions.ROLES.get(
                            st.get("role") or "", {}
                        ).get("label"),
                        "gate": gate,
                        "planned_owner": {
                            "id": planned,
                            "name": (names.get(planned) or {}).get("name"),
                        }
                        if planned
                        else None,
                        "planned_due_at": pl.get("due_at"),
                        "eligible_now": now_ok,
                        "items": rows,
                        "post_gate_review": [
                            x["status"] for x in reviews if x["gate_id"] == gate
                        ]
                        if gate
                        else [],
                        "agents": _agent_plan(
                            {"type": st["type"], "gate": st.get("gate")}
                        ),
                    }
                )
    return {
        "project_id": project_id,
        "lead": {
            "id": p["owner_id"],
            "name": (names.get(p["owner_id"]) or {}).get("name"),
        },
        "creator": {
            "id": p["created_by"],
            "name": (names.get(p["created_by"]) or {}).get("name"),
        },
        "steps": out,
        "note": "Each human task has one accountable person or a role queue; agents prepare, they are never "
        "accountable. Parallel budget-owner submissions are not supported by the current runtime: the "
        "W01 collect step is owned by the FP&A analyst.",
    }


def artifacts(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """Artifacts & Evidence: references with their status, never copied figures; what does not exist yet is an
    explicit empty slot."""
    p, procs = _visible(tenant_id, user_id, project_id)
    ws = _workspace(tenant_id, procs)
    out: list[dict[str, Any]] = []
    names = items.people(tenant_id)
    from auto_ontology.server.baseline import service as baseline  # noqa: PLC0415

    baseline_refs = baseline.project_references(tenant_id, project_id)
    if ws:
        art = ws["artifact"] or {}
        if art.get("kind") in (
            "budget_plan",
            "forecast_plan",
            "workforce_plan",
        ) and art.get("ref"):
            pl = store.q(
                "SELECT id, name, kind, fiscal_year, status, frozen_hash, approved_at, published_at, created_by, "
                "synthetic FROM fpa_plan WHERE tenant_id=%s AND id=%s",
                (tenant_id, art["ref"]),
                one=True,
            )
            out.append(
                {
                    "type": art["kind"],
                    "ref": art["ref"],
                    "title": (pl or {}).get("name") or art["ref"],
                    "status": (pl or {}).get("status") or "missing",
                    "version": art["ref"],
                    "hash": (pl or {}).get("frozen_hash"),
                    "approved_at": (pl or {}).get("approved_at"),
                    "published_at": (pl or {}).get("published_at"),
                    "owner": (names.get((pl or {}).get("created_by")) or {}).get("name")
                    or (pl or {}).get("created_by"),
                    "synthetic": (pl or {}).get("synthetic"),
                    "note": None if pl else "The referenced plan no longer exists.",
                }
            )
        elif art.get("ref"):
            out.append(
                {
                    "type": art.get("kind"),
                    "ref": art["ref"],
                    "title": art["ref"],
                    "status": workspaces.artifact_status(tenant_id, art) or "unknown",
                }
            )
        if not baseline_refs:
            out.append(
                {
                    "type": "financial_baseline",
                    "ref": None,
                    "status": "not_created",
                    "empty": "No financial baseline yet: prepare one from the project's overview (Step 05). "
                    "Certification and acceptance follow as Work tasks.",
                }
            )
        from auto_ontology.server.targets import service as targets  # noqa: PLC0415

        target_refs = targets.project_references(tenant_id, project_id)
        out += target_refs
        if not target_refs:
            out.append(
                {
                    "type": "target_package",
                    "ref": None,
                    "status": "not_created",
                    "empty": "No target package yet: it is opened in the project once the financial baseline is "
                    "accepted for targets; the Head of FP&A approves the exact revision at G1."
                    if art.get("kind") == "target_package"
                    else "No approved target set: this project's process does not set targets.",
                }
            )
        if art.get("kind") == "budget_cycle":
            from auto_ontology.server.budget import service as budget  # noqa: PLC0415

            out += budget.project_references(tenant_id, project_id) or [
                {
                    "type": "budget_cycle",
                    "ref": None,
                    "status": "not_created",
                    "empty": "No budget cycle yet: the analyst opens it on the approved target set; each business "
                    "unit's owner then gets a budget task.",
                }
            ]
        ev = readiness.evidence(tenant_id)
        needs = (
            (ws.get("wizard") or {})
            .get("plan", {})
            .get("template", {})
            .get("data_needs")
            or (procs[0]["definition"].get("data_needs") if procs else [])
            or []
        )
        for prod in (ev or {}).get("data_products") or []:
            if set(prod.get("contract_entities") or []) & set(needs):
                out.append(
                    {
                        "type": "data_product_version",
                        "ref": prod["product_id"],
                        "title": prod["product_id"],
                        "status": prod.get("lifecycle"),
                        "hash": next(
                            iter((prod.get("content_hash") or {}).values()), None
                        ),
                        "provenance": prod.get("provenance_tier"),
                        "certification": (prod.get("certification") or {}).get("state"),
                        "period_range": prod.get("period_range"),
                        "source": f"Step 01 quality report ({(ev or {}).get('checker_version')}, "
                        f"{(ev or {}).get('generated_at')})",
                    }
                )
        if not ev:
            out.append(
                {
                    "type": "data_product_version",
                    "ref": None,
                    "status": "unavailable",
                    "empty": "No data-quality report exists for this organisation.",
                }
            )
    for r in procs:
        for rv in store.q(
            "SELECT id, gate_id, status, candidate_hash, created_at, next_gate_allowed FROM gate_review "
            "WHERE tenant_id=%s AND process_id=%s ORDER BY created_at",
            (tenant_id, r["id"]),
        ):
            out.append(
                {
                    "type": "review_manifest",
                    "ref": rv["id"],
                    "title": f"Post-gate review {rv['gate_id']}",
                    "status": rv["status"],
                    "hash": rv["candidate_hash"],
                    "at": rv["created_at"],
                }
            )
        for m in store.q(
            """SELECT m.id, m.decision_record_id, m.manifest_hash, m.created_at FROM decision_evidence_manifest m
                             JOIN decision_record d ON d.tenant_id=m.tenant_id AND d.id=m.decision_record_id
                            WHERE m.tenant_id=%s AND d.process_id=%s ORDER BY m.created_at""",
            (tenant_id, r["id"]),
        ):
            out.append(
                {
                    "type": "decision_manifest",
                    "ref": m["id"],
                    "title": f"Evidence of decision {m['decision_record_id']}",
                    "status": "recorded",
                    "hash": m["manifest_hash"],
                    "at": m["created_at"],
                }
            )
    from auto_ontology.server.simulation import service as simulation  # noqa: PLC0415

    out += simulation.project_references(tenant_id, project_id)
    from auto_ontology.server.optimization import service as optimization  # noqa: PLC0415

    out += optimization.project_references(tenant_id, project_id)
    out += baseline_refs
    return {
        "project_id": project_id,
        "artifacts": out,
        "note": "References only: figures stay in their governed source and are never copied into the project.",
    }


# ----------------------------------------------------------------------------------------------- audit


BUSINESS = {
    "project_created",
    "project_created_from_template",
    "project_lead_assigned",
    "process_started",
    "step_submitted",
    "decision_confirmed",
    "gate_passed",
    "gate_blocked",
    "gate_reopened",
    "gate_resolution",
    "process_completed",
    "process_suspended",
    "project_closed",
    "fpa_workspace_created",
    "delegated",
    "assignment_revalidation_failed",
    "incident",
    # Scenario Simulation (spec 01 §11.5): draft scenarios and the candidate chosen for a target proposal
    "simulation_scenario_created",
    "simulation_revision_created",
    "simulation_scenario_selected",
    # Decision Optimization (spec 02 §11.4): the problem, the runs, the option handed to a person and their decision
    "optimization_problem_created",
    "optimization_run_completed",
    "optimization_run_failed",
    "optimization_run_timed_out",
    "optimization_candidate_submitted_for_review",
    "optimization_decision_recorded",
    # Financial Baseline (Step 05 §9): prepared, submitted, certified, accepted / sent back / rejected
    "baseline_prepared",
    "baseline_submitted_for_certification",
    "baseline_certified",
    "baseline_certification_sent_back",
    "baseline_accepted_for_targets",
    "baseline_sent_back",
    "baseline_rejected",
}


def _project_events(
    tenant_id: str,
    project_id: str,
    procs: list[dict[str, Any]],
    *,
    after: int | None = None,
    before: int | None = None,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    pids = [r["id"] for r in procs]
    where = [
        "tenant_id=%s",
        "(process_id = ANY(%s) OR payload->>'project' = %s OR work_item_id IN "
        "(SELECT id FROM work_item WHERE tenant_id=%s AND project_id=%s))",
    ]
    args: list[Any] = [tenant_id, pids, project_id, tenant_id, project_id]
    if before:
        where.append("id < %s")
        args.append(before)
    if after:
        where.append("id > %s")
        args.append(after)
    return store.q(
        f"SELECT * FROM work_event WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s",  # noqa: S608
        [*args, limit],
    )


def timeline(
    tenant_id: str,
    user_id: str,
    project_id: str,
    *,
    cursor: int | None = None,
    limit: int = 50,
    kind: str = "business",
) -> dict[str, Any]:
    """Activity & Audit: the project's ledger events, newest first, paged by a stable cursor, each with its actor
    (human / agent / system), and the ledger's chain verdict (verified / failed / unavailable) — no blanket check."""
    _, procs = _visible(tenant_id, user_id, project_id)
    limit = max(1, min(limit, 100))
    keep = {
        "business": lambda e: e["event_type"] in BUSINESS,
        "agent": lambda e: e["actor_type"] == "agent",
    }.get(kind, lambda e: True)
    rows: list[dict[str, Any]] = []
    before = cursor
    while (
        len(rows) <= limit
    ):  # keyset paging over the raw ledger until a page of the chosen kind is full
        raw = _project_events(tenant_id, project_id, procs, before=before, limit=200)
        rows += [e for e in raw if keep(e)]
        if len(raw) < 200:
            break
        before = raw[-1]["id"]
    nxt = rows[limit - 1]["id"] if len(rows) > limit else None
    rows = rows[:limit]
    try:
        chain = wstore.verify_chain(tenant_id)
    except Exception:  # noqa: BLE001 — shown as unavailable, never as verified
        chain = None
    names = items.people(tenant_id)
    items.label_actors(tenant_id, rows, names)
    for e in rows:
        e["category"] = (
            "agent"
            if e["actor_type"] == "agent"
            else ("business" if e["event_type"] in BUSINESS else "technical")
        )
        e["ledger"] = (
            "unavailable"
            if chain is None
            else (
                "verified" if chain["ok"] or e["id"] < chain["broken_at"] else "failed"
            )
        )
        e.pop("prev_hash", None)
    return {"events": rows, "next": nxt, "ledger": chain, "kind": kind}


MILESTONES = (
    ("created", "Project created", ("project_created",)),
    ("readiness", "Data readiness bound", ("project_created_from_template",)),
    ("prepared", "Agent preparation", ("agent_run_started", "agent_run_pinned")),
    ("submitted", "Human task submissions", ("step_submitted",)),
    (
        "decided",
        "Gate decisions",
        ("decision_confirmed", "gate_passed", "gate_blocked"),
    ),
    ("reviewed", "Post-gate reviews", ("gate_reviewed",)),
    ("published", "Financial publication", ()),
    ("handover", "Downstream handover", ()),
    ("completed", "Completion", ("process_completed", "project_closed")),
)


def outcomes(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """Audit & Outcomes (the closed project's first tab; also readable while active): only what is recorded —
    every milestone without a record says so (S04-R4-12)."""
    p, procs = _visible(tenant_id, user_id, project_id)
    ws = _workspace(tenant_id, procs)
    names = items.people(tenant_id)
    evs = list(reversed(_project_events(tenant_id, project_id, procs, limit=5000)))
    items.label_actors(tenant_id, evs, names)
    art = artifacts(tenant_id, user_id, project_id)["artifacts"]
    budget = next(
        (
            a
            for a in art
            if a["type"] in ("budget_plan", "forecast_plan", "workforce_plan")
        ),
        None,
    )
    miles = []
    for key, label, types in MILESTONES:
        hits = [e for e in evs if e["event_type"] in types]
        if key == "published":
            if budget and budget.get("published_at"):
                miles.append(
                    {
                        "key": key,
                        "label": label,
                        "recorded": True,
                        "at": budget["published_at"],
                        "refs": [f"fpa_plan:{budget['ref']}"],
                        "detail": f"Budget hash {budget.get('hash')}",
                    }
                )
            else:
                miles.append(
                    {
                        "key": key,
                        "label": label,
                        "recorded": False,
                        "detail": "No publication recorded.",
                    }
                )
            continue
        if key == "handover":
            miles.append(
                {
                    "key": key,
                    "label": label,
                    "recorded": False,
                    "detail": "No downstream usage recorded.",
                }
            )
            continue
        if hits:
            miles.append(
                {
                    "key": key,
                    "label": label,
                    "recorded": True,
                    "at": hits[0]["occurred_at"],
                    "count": len(hits),
                    "refs": [f"work_event:{e['id']}" for e in hits[:5]],
                }
            )
        else:
            miles.append(
                {
                    "key": key,
                    "label": label,
                    "recorded": False,
                    "detail": "Not recorded.",
                }
            )
    decs = []
    for r in procs:
        for d in store.q(
            """SELECT d.id, d.route_key, d.option_key, d.actor_id, d.actor_roles, d.rationale, d.decided_at,
                                   d.source_hash, s.step_key FROM decision_record d LEFT JOIN process_step_instance s
                              ON s.tenant_id=d.tenant_id AND s.id=d.step_instance_id
                             WHERE d.tenant_id=%s AND d.process_id=%s ORDER BY d.decided_at""",
            (tenant_id, r["id"]),
        ):
            decs.append(
                {
                    **d,
                    "actor": (names.get(d["actor_id"]) or {}).get("name")
                    or d["actor_id"],
                    "sent_back": d["route_key"] == "send_back",
                }
            )
    runs = []
    for r in procs:
        runs += store.q(
            """SELECT r.id, r.run_state, r.model, r.tool_policy_version, r.on_behalf_of, r.created_at,
                                  r.ended_at, r.error, w.title FROM agent_work_run r JOIN work_item w
                             ON w.tenant_id=r.tenant_id AND w.id=r.work_item_id
                            WHERE r.tenant_id=%s AND w.process_id=%s ORDER BY r.created_at""",
            (tenant_id, r["id"]),
        )
    pins = {
        (e.get("payload") or {}).get("run_id"): e.get("payload")
        for e in evs
        if e["event_type"] == "agent_run_pinned"
    }
    for x in runs:
        pin = pins.get(x["id"]) or {}
        x["prompt_sha256"] = pin.get("prompt_sha256")
        x["evidence_hash"] = pin.get("evidence_hash")
        x["on_behalf_of_name"] = (
            (names.get(x["on_behalf_of"]) or {}).get("name")
            if x["on_behalf_of"]
            else None
        )
    failures = [
        {
            "id": e["id"],
            "type": e["event_type"],
            "at": e["occurred_at"],
            "reason": e.get("reason"),
            "actor": e.get("actor_name") or e["actor_id"],
        }
        for e in evs
        if e["event_type"]
        in (
            "incident",
            "assignment_revalidation_failed",
            "agent_run_failed",
            "gate_blocked",
            "gate_resolution",
            "process_suspended",
            "gate_reopened",
        )
    ]
    life = lifecycle(tenant_id, p, procs, ws)
    closed = next(
        (e for e in reversed(evs) if e["event_type"] == "project_closed"), None
    )
    return {
        "project_id": project_id,
        "lifecycle": life,
        "final_outcome": {
            "artifact": budget,
            "closed": {
                "at": closed["occurred_at"],
                "by": closed.get("actor_name"),
                "reason": closed.get("reason"),
                "manifest": (closed.get("payload") or {}).get("outcome"),
            }
            if closed
            else None,
            "approval_chain": [d for d in decs if not d["sent_back"]],
        },
        "milestones": miles,
        "decisions": decs,
        "agent_runs": runs,
        "failures": failures,
        "downstream": [],
        "downstream_note": "No downstream usage recorded.",
        "export": {
            "available": False,
            "note": "Audit export is not part of this build; the ledger stays the "
            "authoritative record.",
        },
        "ledger": timeline(tenant_id, user_id, project_id, limit=1)["ledger"],
    }


def close(tenant_id: str, user_id: str, project_id: str, reason: str) -> dict[str, Any]:
    """Close a project under the closure policy (§7): every process terminal (none suspended), the required artifact
    published, no open post-gate review. Only the lead or the module's super-approver closes; never an administrator
    by being one. Nothing is edited: the closure is a new ledger event with the outcome manifest."""
    p, procs = _visible(tenant_id, user_id, project_id)
    perms = permissions.permissions_of(tenant_id, user_id)
    if not (p["owner_id"] == user_id or "fpa:gate:approve:any" in perms):
        raise _err(
            403,
            "ACCESS_DENIED",
            "Only the project lead or the Head of FP&A closes a project.",
        )
    if len((reason or "").strip()) < 5:
        raise _err(422, "MISSING_INPUT", "Give a reason (at least 5 characters).")
    ws = _workspace(tenant_id, procs)
    life = lifecycle(tenant_id, p, procs, ws)
    if life["state"] == "completed":
        raise _err(409, "ALREADY_CLOSED", "The project is already closed.")
    if not life["closable"]:
        raise _err(
            409,
            "CLOSURE_BLOCKED",
            "The project cannot be closed yet.",
            errors=life["reasons"] or [life["label"]],
        )
    art = ws["artifact"] if ws else None
    plan_row = (
        plans.get_plan(tenant_id, art["ref"])
        if art and art.get("kind") == "budget_plan"
        else None
    )
    target_hash = None
    if art and art.get("kind") == "target_package":
        from auto_ontology.server.targets import service as targets  # noqa: PLC0415

        target_hash = targets.approved_hash(tenant_id, project_id)
    if art and art.get("kind") == "budget_cycle":
        from auto_ontology.server.budget import service as budget  # noqa: PLC0415

        target_hash = budget.reconciled_hash(tenant_id, project_id)
    outcome = {
        "artifact": art,
        "artifact_status": life["artifact_status"],
        "artifact_hash": (plan_row or {}).get("frozen_hash") or target_hash,
        "processes": [
            {
                "id": r["id"],
                "status": r["status"],
                "completed_at": r["completed_at"],
                "template_version_id": r["template_version_id"],
            }
            for r in procs
        ],
    }
    with wstore.tx() as cur:
        n = cur.execute(
            "UPDATE work_project SET status='completed', updated_at=now() WHERE tenant_id=%s AND id=%s "
            "AND status='active'",
            (tenant_id, project_id),
        ).rowcount
        if not n:
            raise _err(
                409, "STALE_VERSION", "The project changed meanwhile: reload it."
            )
        wstore.event(
            cur,
            tenant_id,
            "project_closed",
            actor_type="human",
            actor_id=user_id,
            correlation_id=items.correlation(),
            reason=reason.strip()[:300],
            payload={
                "project": project_id,
                "outcome": outcome,
                "outcome_hash": wstore.sha256(outcome),
            },
        )
    return {"project_id": project_id, "status": "completed", "outcome": outcome}
