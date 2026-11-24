"""Admin API of the agent registry and the prompt revisions (Step 03 §7, §8.3), for the administrators of the
caller's organisation. Under ``/api/packs/admin/ai/`` so the existing Admin relay serves it; tenant and user come from
the signed identity only (``packs.admin._admin``), never from a body. Another organisation's run, revision or agent
setting is answered with a 404 that says nothing about it (AR-34).

Separation of duties is the store's (``revisions``): the author of a decision-critical prompt cannot approve or
activate it. Being an administrator never decides an FP&A business gate.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import agents_registry
from auto_ontology.server.packs.admin import _admin

from . import evals, policy, resolver, revisions

router = APIRouter()

#: the origins Admin shows the effective tool set for
SHOWN_ORIGINS = (
    "user_chat_data_turn",
    "explicit_owner_request",
    "work_auto_prepare",
    "post_gate_review",
    "widget_action",
    "scheduled_refresh",
)


def _iso(v: Any) -> Any:
    return v.isoformat() if hasattr(v, "isoformat") else v


def _row(r: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if r is None else {k: _iso(v) for k, v in r.items()}


# ----------------------------------------------------------------------------------------------- agents


def _stats(tenant_id: str) -> dict[str, dict[str, Any]]:
    """Runs per logical agent over 30 days (a run counts for the agent it was pinned to, else its runtime alias)."""
    try:
        agents_registry.STORE.ensure()
        with revisions.conn() as c:
            rows = c.execute(
                """SELECT coalesce(logical_agent, agent_id) AS k, count(*) AS runs, count(*) FILTER (WHERE failed) AS failed,
                          count(*) FILTER (WHERE prompt_bundle_hash IS NOT NULL) AS pinned, max(started_at) AS last_run
                   FROM ai_agent_run WHERE tenant_id=%s AND started_at > now() - interval '30 days' GROUP BY 1""",
                (tenant_id,),
            ).fetchall()
    except Exception:  # noqa: BLE001 — the registry still loads
        return {}
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        a = agents_registry.logical_for(r["k"])
        if not a:
            continue
        s = out.setdefault(
            a.id, {"runs": 0, "failed": 0, "pinned": 0, "last_run": None}
        )
        s["runs"] += int(r["runs"])
        s["failed"] += int(r["failed"])
        s["pinned"] += int(r["pinned"])
        s["last_run"] = max(
            filter(None, [s["last_run"], _iso(r["last_run"])]), default=None
        )
    return out


def _health(
    tenant: Any,
    a: agents_registry.LogicalAgent,
    enabled: bool,
    tools: dict[str, Any],
    bundle: dict[str, Any],
) -> tuple[str, list[str]]:
    """``ready`` | ``draft`` | ``deprecated`` | ``disabled`` | ``not_configured`` with the reasons (spec §7.2: an agent
    with no runtime handler or no resolvable prompt is never shown as active)."""
    if a.status != "active":
        return a.status, []
    if not enabled:
        return "disabled", ["switched off for the organisation"]
    why = []
    if a.module_owner != "platform" and a.module_owner not in set(
        getattr(tenant, "modules", ()) or ()
    ):
        why.append(f"the module {a.module_owner} is off for the organisation")
    if a.runtime_adapter is None:
        why.append("no runtime adapter yet (profile and evals only)")
    if bundle.get("error"):
        why.append(bundle["error"])
    undeployed = [
        d["tool"]
        for d in tools["denied"]
        if "no deployed server handler" in d["reason"]
    ]
    if undeployed:
        why.append(
            f"declared tools without a deployed handler: {', '.join(undeployed)}"
        )
    return ("not_configured" if why else "ready"), why


def _module_for(tenant: Any, a: agents_registry.LogicalAgent) -> str | None:
    mods = list(getattr(tenant, "modules", ()) or ())
    if a.module_owner != "platform":
        return a.module_owner
    return "budgeting_fpa" if "budgeting_fpa" in mods else (mods[0] if mods else None)


def agents_view(tenant: Any) -> dict[str, Any]:
    stats = _stats(tenant.tenant_id)
    out = []
    for a in agents_registry.CATALOG:
        try:
            enabled = revisions.agent_enabled(tenant.tenant_id, a.id)
        except Exception:  # noqa: BLE001
            enabled = False
        origin = a.allowed_origins[0]
        tools = policy.effective_tools(a.id, origin, policy.Scope(tenant.tenant_id))
        bundle = resolver.effective_view(tenant.tenant_id, a.id, _module_for(tenant, a))
        health, why = _health(tenant, a, enabled, tools, bundle)
        s = stats.get(a.id) or {}
        out.append(
            {
                **a.public(),
                "enabled": enabled,
                "health": health,
                "health_reasons": why,
                "effective_bundle_hash": bundle.get("bundle_hash"),
                "bundle_module": bundle.get("module_id"),
                "effective_tools": tools["allowed"],
                "runs_30d": s.get("runs", 0),
                "failed_30d": s.get("failed", 0),
                "pinned_30d": s.get("pinned", 0),
                "last_run": s.get("last_run"),
            }
        )
    problems = agents_registry.validate_catalog()
    return {
        "organisation": tenant.display_name,
        "agents": out,
        "catalog_problems": problems,
        "policy_version": policy.POLICY_VERSION,
    }


def agent_detail(tenant: Any, agent_id: str) -> dict[str, Any]:
    a = agents_registry.LOGICAL_BY_ID.get(agent_id)
    if a is None:
        raise HTTPException(404, "No such agent.")
    view = next(x for x in agents_view(tenant)["agents"] if x["id"] == agent_id)
    tools = {
        o: policy.effective_tools(a.id, o, policy.Scope(tenant.tenant_id))
        for o in SHOWN_ORIGINS
    }
    bundle = resolver.effective_view(tenant.tenant_id, a.id, _module_for(tenant, a))
    cases = [
        {
            "id": c.get("id"),
            "kind": c.get("kind"),
            "check": c.get("check") or c.get("description"),
        }
        for c, _ in evals.cases_for([a.id])
    ]
    with revisions.conn() as c:
        last_eval = c.execute(
            "SELECT id, suite_digest, passed, total, failures, by_user, at FROM agent_eval_run "
            "WHERE tenant_id=%s AND %s = ANY(agent_ids) AND revision_id IS NULL ORDER BY at DESC "
            "LIMIT 1",
            (tenant.tenant_id, a.id),
        ).fetchone()
    return {
        **view,
        "tools_by_origin": tools,
        "bundle": bundle,
        "eval_cases": cases,
        "last_eval": _row(last_eval),
        "aliases_resolved": [agents_registry.resolve_name(x) for x in a.aliases],
        "runs": runs_view(tenant, agent_id=a.id, limit=25)["runs"],
    }


class SwitchIn(BaseModel):
    enabled: bool
    reason: str


def evaluate_agent(tenant: Any, uid: str, agent_id: str) -> dict[str, Any]:
    import json  # noqa: PLC0415

    if agent_id not in agents_registry.LOGICAL_BY_ID:
        raise HTTPException(404, "No such agent.")
    suite = evals.run_suite([agent_id])
    failures = [
        {"case": r["id"], "detail": r.get("detail", "")}
        for r in suite["results"]
        if not r["pass"]
    ]
    with revisions.conn() as c:
        ev = c.execute(
            """INSERT INTO agent_eval_run (tenant_id, agent_ids, suite_digest, passed, total, failures, cases,
                              by_user) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                tenant.tenant_id,
                [agent_id],
                suite["digest"],
                not failures,
                suite["total"],
                json.dumps(failures),
                json.dumps(
                    [
                        {"id": r["id"], "kind": r["kind"], "pass": r["pass"]}
                        for r in suite["results"]
                    ]
                ),
                uid,
            ),
        ).fetchone()
    return {
        "eval_run": _row(ev),
        "results": suite["results"],
        "skipped": suite["skipped"],
    }


# ----------------------------------------------------------------------------------------------- runs


def runs_view(
    tenant: Any, *, agent_id: str | None = None, limit: int = 50
) -> dict[str, Any]:
    """Model calls with their pin (``ai_agent_run``) and the Work run manifests that pinned a bundle -- references and
    hashes only, never a prompt body, document text or SQL (§7.1)."""
    a = agents_registry.logical_for(agent_id) if agent_id else None
    keys = [a.id, *a.aliases] if a else None
    agents_registry.STORE.ensure()
    with revisions.conn() as c:
        q = (
            "SELECT id, agent_id, logical_agent, invocation_origin, prompt_bundle_hash, prompt_revisions, subject_type, "
            "subject_id, model, failed, duration_ms, started_at FROM ai_agent_run WHERE tenant_id=%s"
        )
        args: list[Any] = [tenant.tenant_id]
        if keys:
            q += " AND (logical_agent = ANY(%s) OR agent_id = ANY(%s))"
            args += [keys, keys]
        rows = c.execute(
            q + " ORDER BY id DESC LIMIT %s", [*args, max(1, min(limit, 200))]
        ).fetchall()
    out = []
    for r in rows:
        d = _row(r) or {}
        d["table"] = "ai_agent_run"
        d["agent_name"] = agents_registry.name_of(r["agent_id"])
        d["pin_label"] = "PINNED" if r["prompt_bundle_hash"] else "LEGACY_UNPINNED"
        out.append(d)
    work = []
    try:
        from auto_ontology.server.work import store  # noqa: PLC0415

        if not keys or "ff.work.decision_preparer" in keys:
            work += [
                {
                    **x,
                    "table": "agent_work_run",
                    "pin_label": "PINNED"
                    if x.get("prompt_bundle_hash")
                    else "LEGACY_UNPINNED",
                }
                for x in store.q(
                    "SELECT id, work_item_id AS subject_id, run_state AS status, logical_agent, invocation_origin, "
                    "prompt_bundle_hash, model, created_at FROM agent_work_run WHERE tenant_id=%s ORDER BY created_at DESC "
                    "LIMIT %s",
                    (tenant.tenant_id, limit),
                )
            ]
        if not keys or "ff.work.workflow_reviewer" in keys:
            work += [
                {
                    **x,
                    "table": "gate_review_request",
                    "logical_agent": "ff.work.workflow_reviewer",
                    "invocation_origin": "post_gate_review",
                    "pin_label": "PINNED"
                    if x.get("prompt_bundle_hash")
                    else "LEGACY_UNPINNED",
                }
                for x in store.q(
                    "SELECT id, process_id AS subject_id, status, gate_id, prompt_version, prompt_bundle_hash, created_at "
                    "FROM gate_review_request WHERE tenant_id=%s ORDER BY created_at DESC LIMIT %s",
                    (tenant.tenant_id, limit),
                )
            ]
    except Exception:  # noqa: BLE001 — model calls still list
        pass
    return {"runs": out, "work_runs": work}


def run_manifest(tenant: Any, table: str, rid: str) -> dict[str, Any]:
    """One run's manifest: the agent, origin, bundle hash, every pinned revision (key, layer, body hash), tools and
    sources -- never the bodies. Another organisation's run: 404, nothing more."""
    from auto_ontology.server.work import store  # noqa: PLC0415

    if table == "agent_work_run":
        r = store.q(
            "SELECT * FROM agent_work_run WHERE tenant_id=%s AND id=%s",
            (tenant.tenant_id, rid),
            one=True,
        )
        pin = (r or {}).get("prompt_pin")
    elif table == "gate_review_request":
        r = store.q(
            "SELECT id, process_id, step_instance_id, decision_id, gate_id, route_key, mode, candidate_hash, "
            "policy_version, prompt_version, prompt_bundle_hash, prompt_pin, status, attempts, created_at "
            "FROM gate_review_request WHERE tenant_id=%s AND id=%s",
            (tenant.tenant_id, rid),
            one=True,
        )
        pin = (r or {}).get("prompt_pin")
    elif table == "ai_agent_run" and rid.isdigit():
        agents_registry.STORE.ensure()
        with revisions.conn() as c:
            r = _row(
                c.execute(
                    "SELECT id, agent_id, logical_agent, invocation_origin, prompt_bundle_hash, "
                    "prompt_revisions, subject_type, subject_id, model, input_tokens, output_tokens, failed, "
                    "duration_ms, started_at FROM ai_agent_run WHERE tenant_id=%s AND id=%s",
                    (tenant.tenant_id, int(rid)),
                ).fetchone()
            )
        pin = {
            "revisions": (r or {}).get("prompt_revisions"),
            "bundle_hash": (r or {}).get("prompt_bundle_hash"),
        }
    else:
        r = None
        pin = None
    if not r:
        raise HTTPException(404, "No such run.")
    label = "PINNED" if (pin or {}).get("bundle_hash") else "LEGACY_UNPINNED"
    return {
        "table": table,
        "run": r,
        "pin": pin,
        "pin_label": label,
        "note": None
        if label == "PINNED"
        else "Legacy run: the prompt version is not reproducible (it was not "
        "pinned when the run was made).",
    }


# ----------------------------------------------------------------------------------------------- prompts


class DraftIn(BaseModel):
    body: str = Field(max_length=policy.MAX_PROMPT_CHARS)
    reason: str
    parent_revision_id: str | None = None


class ReasonIn(BaseModel):
    reason: str
    expected_current: str | None = Field(
        default="__any__", description="The active revision id you saw (CAS)"
    )
    revoke: bool = False


class MigrateIn(BaseModel):
    dry_run: bool = True
    reason: str


def revision_detail(tenant: Any, rid: str) -> dict[str, Any]:
    r = revisions.get(tenant.tenant_id, rid)
    return {
        **(_row(r) or {}),
        "agents": revisions.agents_using(r["prompt_key"]),
        "locked": r["prompt_key"] in revisions.LOCKED_KEYS,
    }


# ----------------------------------------------------------------------------------------------- routes


async def _who(request: Request) -> tuple[Any, str]:
    return await run_in_threadpool(_admin, request)


@router.get("/packs/admin/ai/agents")
async def get_agents(request: Request) -> dict[str, Any]:
    """Administrators: the logical agent registry with health, effective tools and prompt bundle hashes."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(agents_view, tenant)


@router.get("/packs/admin/ai/agents/{agent_id}")
async def get_agent(agent_id: str, request: Request) -> dict[str, Any]:
    """Administrators: one logical agent -- layers, tools per origin, eval cases, pinned runs."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(agent_detail, tenant, agent_id)


@router.post("/packs/admin/ai/agents/{agent_id}/switch")
async def post_switch(
    agent_id: str, body: SwitchIn, request: Request
) -> dict[str, Any]:
    """Administrators: switch a logical agent off (or on) for the organisation, with a reason."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        revisions.set_agent_enabled,
        tenant.tenant_id,
        agent_id,
        body.enabled,
        uid,
        body.reason,
    )


@router.post("/packs/admin/ai/agents/{agent_id}/evaluate")
async def post_agent_eval(agent_id: str, request: Request) -> dict[str, Any]:
    """Administrators: run the agent's deterministic eval suite (no model)."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(evaluate_agent, tenant, uid, agent_id)


@router.get("/packs/admin/ai/runs")
async def get_runs(
    request: Request, agent_id: str | None = None, limit: int = 50
) -> dict[str, Any]:
    """Administrators: agent runs with their pinned bundle hashes (LEGACY_UNPINNED when there is none)."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(
        lambda: runs_view(tenant, agent_id=agent_id, limit=limit)
    )


@router.get("/packs/admin/ai/runs/{table}/{rid}")
async def get_run(table: str, rid: str, request: Request) -> dict[str, Any]:
    """Administrators: one run's manifest (references and hashes only)."""
    tenant, _ = await _who(request)
    return await run_in_threadpool(run_manifest, tenant, table, rid)


@router.get("/packs/admin/ai/prompts/{key:path}/revisions")
async def get_revisions(key: str, request: Request) -> dict[str, Any]:
    """Administrators: a prompt's revisions, transitions and test reports."""
    tenant, _ = await _who(request)
    if key not in revisions.prompt_files():
        raise HTTPException(404, "No such prompt.")
    return await run_in_threadpool(revisions.history, tenant.tenant_id, key)


@router.post("/packs/admin/ai/prompts/{key:path}/revisions")
async def post_revision(key: str, body: DraftIn, request: Request) -> dict[str, Any]:
    """Administrators: a new immutable draft revision of a prompt for the organisation."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        lambda: revisions.create_draft(
            tenant.tenant_id,
            key,
            body.body,
            uid,
            body.reason,
            parent_revision_id=body.parent_revision_id,
        )
    )


@router.post("/packs/admin/ai/prompts/{key:path}/rollback")
async def post_rollback(key: str, body: ReasonIn, request: Request) -> dict[str, Any]:
    """Administrators: back to the previously active approved revision (or the shipped prompt)."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        lambda: revisions.rollback(
            tenant.tenant_id,
            key,
            uid,
            body.reason,
            expected_current=body.expected_current,
        )
    )


@router.post("/packs/admin/ai/prompts-migrate")
async def post_migrate(body: MigrateIn, request: Request) -> dict[str, Any]:
    """Administrators: snapshot the organisation's legacy prompt overrides into draft revisions (dry run first)."""
    tenant, uid = await _who(request)
    revisions._reason(body.reason)  # noqa: SLF001
    return await run_in_threadpool(
        lambda: revisions.migrate_overrides(
            tenant.tenant_id, by=uid, dry_run=body.dry_run
        )
    )


@router.get("/packs/admin/ai/revisions/{rid}")
async def get_revision(rid: str, request: Request) -> dict[str, Any]:
    tenant, _ = await _who(request)
    return await run_in_threadpool(revision_detail, tenant, rid)


@router.get("/packs/admin/ai/revisions/{rid}/diff")
async def get_diff(
    rid: str, request: Request, against: str | None = None
) -> dict[str, Any]:
    tenant, _ = await _who(request)
    return await run_in_threadpool(revisions.diff, tenant.tenant_id, rid, against)


@router.post("/packs/admin/ai/revisions/{rid}/evaluate")
async def post_evaluate(rid: str, request: Request) -> dict[str, Any]:
    """Run the policy check and the eval suite on exactly this revision; a passing draft becomes tested."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(revisions.evaluate, tenant.tenant_id, rid, uid)


@router.post("/packs/admin/ai/revisions/{rid}/submit")
async def post_submit(rid: str, body: ReasonIn, request: Request) -> dict[str, Any]:
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        revisions.submit, tenant.tenant_id, rid, uid, body.reason
    )


@router.post("/packs/admin/ai/revisions/{rid}/approve")
async def post_approve(rid: str, body: ReasonIn, request: Request) -> dict[str, Any]:
    """An independent reviewer approves a tested revision (never its author, for a decision-critical prompt)."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        revisions.approve, tenant.tenant_id, rid, uid, body.reason
    )


@router.post("/packs/admin/ai/revisions/{rid}/activate")
async def post_activate(rid: str, body: ReasonIn, request: Request) -> dict[str, Any]:
    """Activate an approved revision for new runs (compare-and-swap on the active one)."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        lambda: revisions.activate(
            tenant.tenant_id,
            rid,
            uid,
            body.reason,
            expected_current=body.expected_current,
        )
    )


@router.post("/packs/admin/ai/revisions/{rid}/retire")
async def post_retire(rid: str, body: ReasonIn, request: Request) -> dict[str, Any]:
    """Retire (``revoke``: for safety, re-pinning runs that use it) a revision."""
    tenant, uid = await _who(request)
    return await run_in_threadpool(
        lambda: revisions.retire(
            tenant.tenant_id, rid, uid, body.reason, revoke=body.revoke
        )
    )
