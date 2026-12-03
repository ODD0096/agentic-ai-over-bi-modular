"""The Work API (spec §10): Home, Work, the Cockpit, decisions, context and evidence, processes, projects, Admin.

Mounted under ``/api`` with the organisation scope dependency (``scope.tenant_scope``): 401 without a signed identity,
403 without an organisation. Every handler then reads the caller and organisation from that scope, never from the
body or a header the browser could set; authority comes from :mod:`permissions`. Objects of another organisation, or
that the caller may not see, answer 404 (§10.2).
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from . import (approvals, context, decisions, documents, evidence, gates, home, items, morning_brief, permissions, policies, prework,
               runtime, store, templates, widgets)

router = APIRouter()


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _who(request: Request) -> tuple[str, str]:
    scope = getattr(request.state, "tenant_scope", None)
    if scope is None:  # the router is always mounted with tenant_scope; never trust anything else
        raise HTTPException(401, "Sign in first.")
    return scope.tenant_id, scope.user_id


async def _run(fn: Callable[..., Any], *a: Any, **kw: Any) -> Any:
    return await run_in_threadpool(fn, *a, **kw)


# ----------------------------------------------------------------------------------------------- Home and Work




def _ledger_offered(tenant_id: str, modules: tuple[str, ...]) -> tuple[str, ...]:
    """Budgeting & FP&A's process templates read its ledger part: offered only with it (fpa/ledger.py)."""
    from auto_ontology.server.fpa import ledger  # noqa: PLC0415

    return ledger.offered(tenant_id, modules)

@router.get("/home/overview")
async def home_overview(request: Request) -> dict:
    t, u = _who(request)
    return await _run(home.overview, t, u)


Scope = Literal["mine", "team", "delegated", "agents", "all"]


@router.get("/work/items")
async def list_work(request: Request, scope: Scope = "mine", state: str | None = None, module: str | None = None,
                    priority: int | None = None, process_id: str | None = None, project_id: str | None = None,
                    readiness: str | None = None, q: str | None = None, include_done: bool = True,
                    cursor: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500)) -> dict:
    t, u = _who(request)

    def go() -> dict:
        all_ = items.list_items(t, u, scope=scope, state=state, module=module, priority=priority, process_id=process_id,
                                project_id=project_id, readiness=readiness, q=q, include_done=include_done)
        page = all_[cursor:cursor + limit]
        return {"items": page, "total": len(all_), "next": cursor + limit if cursor + limit < len(all_) else None,
                "counts": items.counts(all_),
                "columns": [{"id": c, "label": label, "states": list(ss)} for c, label, ss in items.COLUMNS],
                "me": {"id": u, "permissions": sorted(permissions.permissions_of(t, u)),
                       "roles": sorted(permissions.roles_of(t, u))},
                "people": list(items.people(t).values())}

    return await _run(go)


@router.get("/work/cockpit-queue")
async def cockpit_queue(request: Request, scope: Scope = "mine", state: str | None = None, module: str | None = None,
                        q: str | None = None) -> dict:
    """The ordered queue the Cockpit walks through: open items only, ranked the same way as everywhere (§3.3)."""
    t, u = _who(request)

    def go() -> dict:
        its = items.list_items(t, u, scope=scope, state=state, module=module, q=q, include_done=False)
        return {"queue": [{k: x.get(k) for k in ("id", "title", "type", "state", "state_label", "column", "readiness",
                                                  "due_at", "priority", "priority_label", "score", "rank_reasons",
                                                  "module_id", "process_id", "source_system", "legacy", "owner")}
                          for x in its], "total": len(its)}

    return await _run(go)


@router.get("/work/items/{item_id}")
async def get_item(item_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        it = items.get(t, u, item_id)
        perms, roles = permissions.permissions_of(t, u), permissions.roles_of(t, u)
        step = None if items.is_legacy(it) else decisions.step_view(t, u, it)
        names = items.people(t)
        out = items.present(it, u, perms, roles, names)
        approvals.enrich(t, [out], names)
        return {"item": out, "step": step}

    return await _run(go)


class NewItem(_In):
    title: str
    description: str = ""
    type: Literal["task", "investigation", "evidence_request"] = "task"
    module_id: str | None = None
    project_id: str | None = None
    owner_id: str | None = None
    due_at: str | None = None
    priority: int = 0
    labels: list[str] = Field(default_factory=list)


@router.post("/work/items")
async def create_item(body: NewItem, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.create, t, u, title=body.title, description=body.description, type_=body.type,
                      module_id=body.module_id, project_id=body.project_id, owner_id=body.owner_id, due_at=body.due_at,
                      priority=body.priority, labels=body.labels)


class AssignIn(_In):
    to: str
    reason: str
    expected_version: int


@router.post("/work/items/{item_id}/assign")
async def assign(item_id: str, body: AssignIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.assign, t, u, item_id, body.to, body.reason, body.expected_version)


class VersionIn(_In):
    expected_version: int


@router.post("/work/items/{item_id}/claim")
async def claim(item_id: str, body: VersionIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.claim, t, u, item_id, body.expected_version)


class TransitionIn(_In):
    to: str
    expected_version: int
    reason: str | None = None


@router.post("/work/items/{item_id}/transition")
async def transition(item_id: str, body: TransitionIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.transition, t, u, item_id, body.to, body.expected_version, body.reason)


@router.post("/work/items/{item_id}/prepare")
async def prepare(item_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(prework.request, t, u, item_id)


class CommentIn(_In):
    body: str
    mentions: list[str] = Field(default_factory=list)


@router.post("/work/items/{item_id}/comments")
async def add_comment(item_id: str, body: CommentIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.comment, t, u, item_id, body.body, body.mentions)


@router.get("/work/items/{item_id}/comments")
async def list_comments(item_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        items.get(t, u, item_id)
        rows = store.q("SELECT * FROM work_comment WHERE tenant_id=%s AND work_item_id=%s ORDER BY id", (t, item_id))
        # the author by name, never the raw account id (UI/UX audit AD6)
        return {"comments": items.label_actors(t, rows, key="author_id")}

    return await _run(go)


class SnoozeIn(_In):
    until: str
    reason: str | None = None
    expected_version: int


@router.post("/work/items/{item_id}/snooze")
async def snooze(item_id: str, body: SnoozeIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(items.snooze, t, u, item_id, body.until, body.reason, body.expected_version)


@router.get("/work/items/{item_id}/events")
@router.get("/work/items/{item_id}/audit")
async def item_audit(item_id: str, request: Request, actor_type: str | None = None, type: str | None = None,
                     cursor: int | None = None) -> dict:
    t, u = _who(request)
    return await _run(items.history, t, u, item_id, actor_type=actor_type, event_type=type, cursor=cursor)


@router.get("/work/notifications")
async def notifications(request: Request) -> dict:
    """The person's own notifications, newest first, each with where it opens, and how many are unread."""
    t, u = _who(request)
    return {"notifications": await _run(items.notifications, t, u), "unread": await _run(items.unread, t, u)}


@router.post("/work/notifications/read")
async def notifications_read(request: Request, id: int | None = None, href: str | None = None) -> dict:
    """Mark the person's own notifications read: one (``id``), those that open ``href`` (the chat, once the person saw
    the answer arrive), or all."""
    t, u = _who(request)
    if href is not None:
        await _run(store.q, "UPDATE work_notification SET read_at=now() WHERE tenant_id=%s AND recipient_id=%s "
                   "AND href=%s AND read_at IS NULL", (t, u, href[:500]))
    elif id is None:
        await _run(store.q, "UPDATE work_notification SET read_at=now() WHERE tenant_id=%s AND recipient_id=%s "
                   "AND read_at IS NULL", (t, u))
    else:
        await _run(store.q, "UPDATE work_notification SET read_at=now() WHERE tenant_id=%s AND recipient_id=%s "
                   "AND id=%s AND read_at IS NULL", (t, u, id))
    return {"ok": True}


# ----------------------------------------------------------------------------------------------- decisions and chat


@router.get("/work/items/{item_id}/preparation")
@router.get("/work/items/{item_id}/decision-package")
async def decision_package(item_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        pv = prework.package_view(t, u, item_id)
        it = items.get(t, u, item_id)
        pv["step"] = None if items.is_legacy(it) else decisions.step_view(t, u, it)
        return pv

    return await _run(go)


class DecisionIn(_In):
    option_id: str | None = None
    option_key: str | None = None
    decision_package_id: str | None = None
    rationale: str
    expected_work_item_version: int
    idempotency_key: str
    expected_candidate_hash: str | None = None
    acknowledgements: list[str] | None = None


@router.post("/work/items/{item_id}/decision")
async def decide(item_id: str, body: DecisionIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(decisions.decide, t, u, item_id, option_id=body.option_id, option_key=body.option_key,
                      rationale=body.rationale, expected_version=body.expected_work_item_version,
                      idempotency_key=body.idempotency_key, package_id=body.decision_package_id,
                      expected_candidate_hash=body.expected_candidate_hash, acknowledgements=body.acknowledgements)


class EvidenceRequestIn(_In):
    what: str
    ask: str | None = None


@router.post("/work/items/{item_id}/request-evidence")
@router.post("/work/items/{item_id}/documents/request")
async def request_evidence(item_id: str, body: EvidenceRequestIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(documents.request, t, u, item_id, body.what, body.ask)


class EscalateIn(_In):
    to: str
    reason: str


@router.post("/work/items/{item_id}/escalate")
async def escalate(item_id: str, body: EscalateIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(decisions.escalate, t, u, item_id, body.to, body.reason)


class AlternativeIn(_In):
    ask: str


@router.post("/work/items/{item_id}/alternatives")
async def alternative(item_id: str, body: AlternativeIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(prework.alternative, t, u, item_id, body.ask)


@router.get("/work/items/{item_id}/conversations")
async def conversations(item_id: str, request: Request) -> dict:
    t, u = _who(request)
    return {"messages": await _run(context.chat_history, t, u, item_id)}


class ChatIn(_In):
    message: str


@router.post("/work/items/{item_id}/chat")
async def task_chat(item_id: str, body: ChatIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(context.chat, t, u, item_id, body.message)


# ----------------------------------------------------------------------------------------------- context and evidence


@router.get("/work/items/{item_id}/context")
async def item_context(item_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(context.assemble, t, u, item_id)


@router.get("/work/items/{item_id}/evidence")
async def item_evidence(item_id: str, request: Request, claim_id: str | None = None, status: str | None = None) -> dict:
    t, u = _who(request)

    def go() -> dict:
        it = items.get(t, u, item_id)
        if items.is_legacy(it):
            return {"package": None, "claims": [], "references": [], "receipts": [], "legacy": True}
        return evidence.for_item(t, u, it, claim_id=claim_id, status=status)

    return await _run(go)


@router.get("/work/items/{item_id}/documents")
async def item_documents(item_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        it = items.get(t, u, item_id)
        if items.is_legacy(it):
            return {"documents": [], "legacy": True}
        return {"documents": documents.related(t, u, it), "relations": [
            {"id": r, "label": documents.RELATION_LABEL[r]} for r in documents.RELATIONS]}

    return await _run(go)


@router.get("/work/items/{item_id}/documents/search")
async def search_documents(item_id: str, request: Request, q: str = Query(..., min_length=2, max_length=200)) -> dict:
    t, u = _who(request)

    def go() -> dict:
        items.get(t, u, item_id)
        permissions.need(t, u, "documents:preview")
        return {"hits": documents.search(t, u, q, k=8)}

    return await _run(go)


class LinkIn(_In):
    document_id: str
    relation: str
    note: str = ""
    content_hash: str | None = None


@router.post("/work/items/{item_id}/documents/link")
async def link_document(item_id: str, body: LinkIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(documents.link, t, u, "work_item", item_id, body.document_id, body.relation, body.note, body.content_hash)


class RelevanceIn(_In):
    relevance: Literal["relevant", "not_relevant"]
    reason: str


@router.post("/work/documents/links/{link_id}/relevance")
async def link_relevance(link_id: int, body: RelevanceIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(documents.set_relevance, t, u, link_id, body.relevance, body.reason)


@router.get("/evidence/{evidence_id}")
async def get_evidence(evidence_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(evidence.get_ref, t, u, evidence_id)


@router.get("/evidence/{evidence_id}/preview")
async def preview_evidence(evidence_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        out = evidence.preview(t, u, evidence_id)
        with store.tx() as cur:  # sensitive source views are logged (§9.10), never with the content
            store.event(cur, t, "evidence_viewed", actor_type="human", actor_id=u, correlation_id=items.correlation(),
                        payload={"evidence": evidence_id, "state": out["state"]})
        return out

    return await _run(go)


@router.get("/decisions/{decision_id}/evidence-manifest")
async def decision_manifest(decision_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(decisions.manifest_view, t, u, decision_id)


@router.post("/decisions/{decision_id}/dossier-export")
async def dossier_export(decision_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(decisions.dossier, t, u, decision_id)


# ----------------------------------------------------------------------------------------------- processes and projects


@router.get("/processes")
async def list_processes(request: Request, project_id: str | None = None) -> dict:
    t, u = _who(request)

    def go() -> dict:
        return {"processes": runtime.list_processes(t, u, project_id), "startable": templates.startable(t, u)}

    return await _run(go)


@router.get("/processes/startable")
async def startable_processes(request: Request) -> dict:
    """The templates the caller may start, each with its stages, steps and role holders (the New workflow wizard)."""
    t, u = _who(request)
    return {"startable": await _run(templates.startable, t, u)}


class StartIn(_In):
    template_id: str
    title: str
    setup: dict[str, Any] = Field(default_factory=dict)
    project_id: str | None = None


@router.post("/processes")
async def start_process(body: StartIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(runtime.start, t, u, body.template_id, body.title, body.setup, body.project_id)


@router.get("/processes/{process_id}")
async def get_process(process_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(runtime.view, t, u, process_id)


@router.get("/processes/{process_id}/context")
async def process_context(process_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        v = runtime.view(t, u, process_id)
        refs = store.q("SELECT * FROM evidence_reference WHERE tenant_id=%s AND subject_type='process' AND subject_id=%s "
                       "ORDER BY id", (t, process_id))
        for r in refs:
            now = evidence.recheck(t, u, r)
            r["current_state"] = now["state"]
            if now["state"] in ("RESTRICTED", "UNAVAILABLE"):
                r["statement"] = None
        docs = store.q("SELECT * FROM context_link WHERE tenant_id=%s AND subject_type='process' AND subject_id=%s",
                       (t, process_id))
        evs = store.q("SELECT * FROM work_event WHERE tenant_id=%s AND process_id=%s ORDER BY id LIMIT 300", (t, process_id))
        names = items.people(t)
        for e in evs:
            e["actor_name"] = items.actor_name(e["actor_id"], names)
            if e.get("on_behalf_of"):
                e["on_behalf_of"] = items.actor_name(e["on_behalf_of"], names)
        items.label_actors(t, v["decisions"], names)
        return {**v, "evidence": refs, "document_links": docs, "history": evs}

    return await _run(go)


@router.get("/processes/{process_id}/steps/{step_id}")
async def get_step(process_id: str, step_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        runtime.get_process(t, u, process_id)
        st = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND id=%s",
                     (t, process_id, step_id), one=True)
        if not st:
            raise HTTPException(404, "No such step")
        it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (t, step_id), one=True)
        return {"step": st, "item_id": it["id"] if it else None,
                "view": decisions.step_view(t, u, it) if it else None}

    return await _run(go)


class SubmitIn(_In):
    data: dict[str, Any] = Field(default_factory=dict)
    expected_version: int


class ResolveIn(_In):
    action: Literal["accept_advisory", "override_business", "send_back", "retry"]
    reason: str
    idempotency_key: str


@router.post("/work/reviews/{request_id}/resolve")
async def resolve_review(request_id: str, body: ResolveIn, request: Request) -> dict:
    """Act on a gate's final agent review: accept an advisory or override a business finding (the module's
    super-approver, with a reason), send the gate back, or retry an unavailable review (spec FP&A G2, H2)."""
    t, u = _who(request)
    from . import gate_review  # noqa: PLC0415

    return await _run(gate_review.resolve, t, u, request_id, body.action, body.reason, body.idempotency_key)


class ReopenIn(_In):
    step_key: str
    reason: str
    idempotency_key: str


@router.post("/processes/{process_id}/reopen")
async def reopen_gate(process_id: str, body: ReopenIn, request: Request) -> dict:
    """The super-approver reopens a passed gate: a new draft, earlier records unchanged."""
    t, u = _who(request)
    from . import gate_review  # noqa: PLC0415

    return await _run(gate_review.reopen, t, u, process_id, body.step_key, body.reason, body.idempotency_key)


@router.post("/processes/{process_id}/steps/{step_id}/submit")
async def submit_step(process_id: str, step_id: str, body: SubmitIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(runtime.submit, t, u, process_id, step_id, body.data, body.expected_version)


@router.get("/projects")
async def list_projects(request: Request) -> dict:
    t, u = _who(request)
    return {"projects": await _run(home.list_projects, t, u)}


class ProjectIn(_In):
    name: str
    description: str = ""
    owner_id: str | None = None
    module_refs: list[str] = Field(default_factory=list)
    planned_end_at: str | None = None


@router.post("/projects")
async def create_project(body: ProjectIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(home.create_project, t, u, body.name, body.description, body.owner_id, body.module_refs,
                      body.planned_end_at)


@router.get("/projects/{project_id}")
async def get_project(project_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(home.get_project, t, u, project_id)


# ----------------------------------------------------------------------------------------------- Admin


def _admin_ref(t: str, u: str) -> dict:
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy._load(t)
    return {"roles": [{"id": k, "label": v["label"], "permissions": sorted(v["perms"])} for k, v in permissions.ROLES.items()],
            "step_types": [{"id": s, "label": templates.STEP_LABEL[s]} for s in templates.SUPPORTED],
            "not_yet": list(templates.LATER), "checks": gates.catalog(), "excludes": list(templates.EXCLUDES),
            "modules": list(tenant.modules) if tenant else []}


@router.get("/admin/processes/templates")
async def admin_templates(request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "process:configure", "Only an administrator configures processes.")
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy._load(t)
        return {"templates": templates.list_templates(t),
                "catalog": [{k: e.get(k) for k in ("module_id", "file", "error")} | (
                    {"title": e["definition"].get("title"), "id": e["definition"].get("id"),
                     "description": e["definition"].get("description", ""), "ok": e["report"]["ok"]}
                    if "definition" in e else {}) for e in templates.module_catalog(
                        _ledger_offered(t, tenant.modules) if tenant else ())],
                **_admin_ref(t, u)}

    return await _run(go)


@router.get("/admin/modules/{module_id}/workflows")
async def admin_module_workflows(module_id: str, request: Request) -> dict:
    """A module's own workflows (its ``processes/*.yaml``), for Admin → Modules: each definition with its steps and its
    validation report, read-only. An organisation runs one after adopting and publishing it in Processes."""
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "process:configure", "Only an administrator configures processes.")
        return {"module_id": module_id,
                "workflows": [{"file": e["file"], "definition": e["definition"], "ok": e["report"]["ok"]}
                              for e in templates.module_catalog([module_id]) if "definition" in e]}

    return await _run(go)


class NewTemplateIn(_In):
    module_id: str | None = None
    file: str | None = None
    definition: dict[str, Any] | None = None


@router.post("/admin/processes/templates")
async def admin_new_template(body: NewTemplateIn, request: Request) -> dict:
    t, u = _who(request)
    if body.file and body.module_id:
        return await _run(templates.adopt, t, u, body.module_id, body.file)
    if body.definition:
        return await _run(templates.create_draft, t, u, body.definition)
    raise HTTPException(422, "Adopt a module template (module_id and file) or give a definition.")


@router.get("/admin/processes/templates/{template_id}")
async def admin_template(template_id: str, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "process:configure", "Only an administrator configures processes.")
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tpl = templates.get_template(t, template_id)
        return {"template": tpl, "report": templates.validate(tpl["draft"], tenancy._load(t)), **_admin_ref(t, u)}

    return await _run(go)


class DraftIn(_In):
    definition: dict[str, Any]
    draft_rev: int


@router.put("/admin/processes/templates/{template_id}/draft")
async def admin_save_draft(template_id: str, body: DraftIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(templates.save_draft, t, u, template_id, body.definition, body.draft_rev)


class ValidateIn(_In):
    definition: dict[str, Any] | None = None


@router.post("/admin/processes/templates/{template_id}/validate")
async def admin_validate(template_id: str, body: ValidateIn, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "process:configure", "Only an administrator configures processes.")
        from auto_ontology.server import tenancy  # noqa: PLC0415

        d = body.definition or templates.get_template(t, template_id)["draft"]
        return templates.validate(d, tenancy._load(t))

    return await _run(go)


class SimulateIn(_In):
    scenario: dict[str, Any] = Field(default_factory=dict)
    definition: dict[str, Any] | None = None


@router.post("/admin/processes/templates/{template_id}/simulate")
async def admin_simulate(template_id: str, body: SimulateIn, request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "process:configure", "Only an administrator configures processes.")
        d = body.definition or templates.get_template(t, template_id)["draft"]
        return templates.simulate(d, body.scenario, t)

    return await _run(go)


class PublishIn(_In):
    reason: str
    draft_rev: int


@router.post("/admin/processes/templates/{template_id}/publish")
async def admin_publish(template_id: str, body: PublishIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(templates.publish, t, u, template_id, body.reason, body.draft_rev)


class ReasonIn(_In):
    reason: str


@router.post("/admin/processes/templates/{template_id}/retire")
async def admin_retire(template_id: str, body: ReasonIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(templates.retire, t, u, template_id, body.reason)


@router.get("/admin/work-roles")
@router.get("/admin/assignment-policies")
async def admin_roles(request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "work:admin", "Only an administrator assigns Work roles.")
        holders = permissions.role_holders(t)
        ppl = items.people(t)
        return {"people": [{**p, "roles": holders.get(p["id"], [])} for p in ppl.values()],
                "roles": _admin_ref(t, u)["roles"], "me": u}

    return await _run(go)


class RoleIn(_In):
    user_id: str
    role: str
    on: bool
    reason: str


@router.put("/admin/work-roles")
@router.put("/admin/assignment-policies")
async def admin_set_role(body: RoleIn, request: Request) -> dict:
    t, u = _who(request)
    await _run(permissions.grant, t, u, body.user_id, body.role, body.on, body.reason)
    return {"ok": True}


@router.get("/admin/work-policies")
@router.get("/admin/evidence-policies")
@router.get("/admin/agent-policies")
async def admin_policies(request: Request) -> dict:
    t, u = _who(request)

    def go() -> dict:
        permissions.need(t, u, "work:admin", "Only an administrator reads Work policies.")
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy._load(t)
        return {**policies.listing(t), "modules": list(tenant.modules) if tenant else [],
                "relations": list(documents.RELATIONS)}

    return await _run(go)


class PolicyIn(_In):
    kind: Literal["agent", "evidence"]
    scope_key: str = "*"
    config: dict[str, Any]
    reason: str


@router.put("/admin/work-policies")
async def admin_put_policy(body: PolicyIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(policies.put, t, u, body.kind, body.scope_key, body.config, body.reason)


@router.get("/admin/work-monitor")
async def admin_monitor(request: Request) -> dict:
    t, u = _who(request)
    return await _run(home.monitor, t, u)


class HomeWidgetsIn(_In):
    widgets: list[str] = Field(max_length=40)
    reason: str = ""


@router.get("/admin/home-widgets")
async def admin_home_widgets(request: Request) -> dict:
    """Admin → AI Cockpit: the widget catalogue this organisation may use and the Prioritization column's list."""
    t, u = _who(request)
    return await _run(widgets.view, t, u)


class MyWidgetsIn(_In):
    widgets: list[str] = Field(max_length=40)


@router.get("/me/home-widgets")
async def my_home_widgets(request: Request) -> dict:
    """The person's own Prioritization column (or the organisation's, which they follow until they change it)."""
    t, u = _who(request)
    return await _run(widgets.my_view, t, u)


@router.put("/me/home-widgets")
async def my_set_home_widgets(body: MyWidgetsIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(widgets.my_save, t, u, body.widgets)


@router.post("/me/home-widgets/reset")
async def my_reset_home_widgets(request: Request) -> dict:
    t, u = _who(request)
    return await _run(widgets.my_reset, t, u)


class WidgetLibraryIn(_In):
    off: list[str] = Field(max_length=40)
    reason: str = ""


@router.put("/admin/home-widgets/library")
async def admin_widget_library(body: WidgetLibraryIn, request: Request) -> dict:
    """An organisation administrator switches widgets of the library on and off, with a reason."""
    t, u = _who(request)
    return await _run(widgets.library_save, t, u, body.off, body.reason)


@router.put("/admin/home-widgets")
async def admin_set_home_widgets(body: HomeWidgetsIn, request: Request) -> dict:
    """An organisation administrator sets the Prioritization column's widgets, in order, with a reason."""
    t, u = _who(request)
    return await _run(widgets.save, t, u, body.widgets, body.reason)


# ----------------------------------------------------------------------------------------------- Morning brief


class BriefPromptIn(_In):
    body: str = Field(max_length=morning_brief.MAX_BODY + 100)
    note: str = Field("", max_length=morning_brief.MAX_NOTE)


class BriefRestoreIn(_In):
    version: int = Field(ge=1)


@router.get("/me/morning-brief")
async def my_morning_brief(request: Request) -> dict:
    """Today's Morning brief for the caller, from stored rows only (Home never asks a model)."""
    t, u = _who(request)
    return await _run(morning_brief.view, t, u)


@router.post("/me/morning-brief/refresh")
async def refresh_morning_brief(request: Request) -> dict:
    """Queue a new Morning brief for today; the Work runtime's worker writes it."""
    t, u = _who(request)
    return await _run(morning_brief.refresh, t, u)


class BriefBlockIn(_In):
    hidden: bool = True


@router.post("/me/morning-brief/{brief_id}/blocks/{index}")
async def hide_morning_brief_block(brief_id: str, index: int, body: BriefBlockIn, request: Request) -> dict:
    """Take a block of the caller's own brief off their Home (hidden: true) or put it back (false); the brief itself
    is never changed."""
    t, u = _who(request)
    return await _run(morning_brief.hide, t, u, brief_id, index, body.hidden)


@router.get("/me/morning-brief/prompt")
async def my_brief_prompt(request: Request) -> dict:
    """The caller's effective Morning brief prompt, their versions and the organisation default's versions."""
    t, u = _who(request)
    return await _run(morning_brief.my_view, t, u)


@router.post("/me/morning-brief/prompt")
async def save_my_brief_prompt(body: BriefPromptIn, request: Request) -> dict:
    """A new personal version of the Morning brief prompt (versions are append-only)."""
    t, u = _who(request)
    return await _run(morning_brief.save_mine, t, u, body.body, body.note)


@router.post("/me/morning-brief/prompt/restore")
async def restore_my_brief_prompt(body: BriefRestoreIn, request: Request) -> dict:
    """Restore an earlier personal version: written as a new version with the old text."""
    t, u = _who(request)
    return await _run(morning_brief.restore_mine, t, u, body.version)


@router.post("/me/morning-brief/prompt/reset")
async def reset_my_brief_prompt(request: Request) -> dict:
    """Use the organisation's default again: a new personal version that follows it."""
    t, u = _who(request)
    return await _run(morning_brief.reset_mine, t, u)


@router.get("/admin/morning-brief/prompt")
async def org_brief_prompt(request: Request) -> dict:
    """Admin → Morning brief: the organisation's default prompt and its versions (administrators of it only)."""
    t, u = _who(request)
    return await _run(morning_brief.org_view, t, u)


@router.post("/admin/morning-brief/prompt")
async def save_org_brief_prompt(body: BriefPromptIn, request: Request) -> dict:
    """A new version of the organisation's default prompt; the note is the reason and is audited."""
    t, u = _who(request)
    return await _run(morning_brief.save_org, t, u, body.body, body.note)


@router.post("/admin/morning-brief/prompt/restore")
async def restore_org_brief_prompt(body: BriefRestoreIn, request: Request) -> dict:
    """Restore an earlier default version: written as a new version, audited."""
    t, u = _who(request)
    return await _run(morning_brief.restore_org, t, u, body.version)


@router.post("/admin/morning-brief/prompt/reset")
async def reset_org_brief_prompt(request: Request) -> dict:
    """The organisation's default follows the platform's prompt again: a new version, audited."""
    t, u = _who(request)
    return await _run(morning_brief.reset_org, t, u)


@router.get("/admin/work-audit")
async def admin_audit(request: Request, type: str | None = None, actor: str | None = None,
                      cursor: int | None = None) -> dict:
    t, u = _who(request)
    return await _run(home.audit_log, t, u, event_type=type, actor=actor, cursor=cursor)
