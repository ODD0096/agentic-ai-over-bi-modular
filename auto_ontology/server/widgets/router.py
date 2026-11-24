"""The widget API under ``/api/widgets`` (Step 02 §8.3).

Mounted with the organisation scope dependency (``scope.tenant_scope``): 401 without a signed identity, 403 without an
organisation. Every handler reads the caller and the organisation from that scope — never from the body, a query
parameter or a header the browser could set. Objects of another organisation, or that the caller may not read,
answer 404. ``WIDGET_REGISTRY`` off: every route answers 404.

Idempotency keys and expected versions travel in the JSON body (the Next.js relay forwards bodies, not custom
headers).
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool

from auto_ontology.server import tenancy

from . import access, instances, migration, placements, registry, validators
from .schemas import (
    AiDraftIn,
    DefinitionDraftIn,
    InstanceIn,
    InstancePatch,
    LegacyImportIn,
    PlacementIn,
    PlacementPatch,
    PreviewIn,
    PublishIn,
    RetireIn,
    RollbackIn,
    ShareIn,
    ValidateIn,
)


def _flag() -> None:
    access.require_enabled()


router = APIRouter(prefix="/widgets", dependencies=[Depends(_flag)])


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    scope = getattr(request.state, "tenant_scope", None)
    if scope is None:  # mounted with tenant_scope only; never trust anything else
        raise HTTPException(401, "Sign in first.")
    tenant = tenancy._load(scope.tenant_id)  # noqa: SLF001
    if tenant is None:
        raise HTTPException(403, "Your account is not assigned to an organisation yet.")
    return tenant, scope.user_id


async def _run(fn: Callable[..., Any], *a: Any, **kw: Any) -> Any:
    return await run_in_threadpool(fn, *a, **kw)


# ----------------------------------------------------------------------------------------------- the library


@router.get("/definitions")
async def list_definitions(
    request: Request,
    q: str = Query("", max_length=120),
    category: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=50),
) -> dict:
    """The published widget definitions you may use, searched by title, question, tags and synonyms."""
    t, u = _who(request)
    return await _run(registry.library, t.tenant_id, u, q, category, page, page_size)


@router.get("/definitions/{logical_id}")
async def get_definition(logical_id: str, request: Request) -> dict:
    """One published definition you may read (404 when it does not exist for you)."""
    t, u = _who(request)
    return await _run(registry.detail, t.tenant_id, u, logical_id)


@router.get("/reserved")
async def list_reserved(request: Request) -> dict:
    """The reserved catalog (manifest entries for later processes; never resolvable to a result)."""
    _who(request)
    return {"reserved": [r.model_dump() for r in registry.reserved()]}


@router.post("/preview")
async def preview(body: PreviewIn, request: Request) -> dict:
    """A scoped, typed preview of a definition with a configuration (the published revision, or an exact one)."""
    t, u = _who(request)

    def go() -> dict:
        _, rev = registry.readable(t.tenant_id, u, body.logical_id, body.revision)
        try:
            from . import execute  # noqa: PLC0415

            return execute.evaluate(
                t, u, body.logical_id, rev, dict(body.config)
            ).model_dump(mode="json")
        except validators.ConfigError as exc:
            raise HTTPException(422, str(exc)) from exc

    return await _run(go)


@router.get("/scope-options")
async def scope_options(request: Request) -> dict:
    """The entities and business units you may filter a widget by (your own FP&A data scope only), and the
    organisation's approved forecasts for a widget's ``prediction`` filter."""
    t, u = _who(request)

    def go() -> dict:
        from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

        from .providers import approved_forecast as af  # noqa: PLC0415

        try:
            preds = [] if fpa_forecast.limited(t.tenant_id, u) else af.choices(t.tenant_id)
        except Exception:  # noqa: BLE001 — no forecasts to offer
            preds = []
        return {**scope(), "predictions": preds}

    def scope() -> dict:
        if not t.has_module("budgeting_fpa"):
            return {"entities": [], "units": []}
        from auto_ontology.server.fpa import data  # noqa: PLC0415
        from auto_ontology.server.fpa import scope as sc  # noqa: PLC0415

        s = sc.of(t.tenant_id, u)
        if "fpa:read" not in s.perms or s.empty:
            return {"entities": [], "units": []}
        try:
            h = data.hierarchy(t.tenant_id)
        except data.NeedsSetup:
            return {"entities": [], "units": []}
        return {
            "entities": [
                {"value": e, "label": v.get("entity_name") or e}
                for e, v in sorted(h["entities"].items())
                if s.allows(entity_id=e, h=h)
            ],
            "units": [
                {"value": b, "label": v.get("bu_name") or b}
                for b, v in sorted(h["bus"].items())
                if s.allows(bu_id=b, h=h)
            ],
        }

    return await _run(go)


# ----------------------------------------------------------------------------------------------- instances


@router.get("/instances")
async def list_instances(request: Request) -> dict:
    """Your saved widgets and those shared with you."""
    t, u = _who(request)
    return await _run(instances.list_for, t.tenant_id, u)


@router.post("/instances", status_code=201)
async def save_instance(body: InstanceIn, request: Request) -> dict:
    """Save a personal configuration (private; idempotent on its key)."""
    t, u = _who(request)
    return await _run(instances.create, t.tenant_id, u, body)


@router.get("/instances/{instance_id}")
async def get_instance(instance_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(instances.get, t.tenant_id, u, instance_id)


@router.patch("/instances/{instance_id}")
async def patch_instance(
    instance_id: str, body: InstancePatch, request: Request
) -> dict:
    """Change your saved widget (expected version required)."""
    t, u = _who(request)
    return await _run(instances.patch, t.tenant_id, u, instance_id, body)


@router.post("/instances/{instance_id}/share")
async def share_instance(instance_id: str, body: ShareIn, request: Request) -> dict:
    """Share your saved widget with a colleague who is authorised for its data."""
    t, u = _who(request)
    return await _run(
        instances.share, t.tenant_id, u, instance_id, body.recipient_user_id
    )


@router.get("/instances/{instance_id}/result")
async def instance_result(instance_id: str, request: Request) -> dict:
    """The server-evaluated result of a saved widget in your own scope, with status, versions and evidence."""
    t, u = _who(request)
    res = await _run(instances.result, t, u, instance_id)
    return res.model_dump(mode="json")


# ----------------------------------------------------------------------------------------------- placements


@router.get("/placements")
async def list_placements(
    request: Request, host_kind: str | None = None, host_ref: str | None = None
) -> dict:
    t, u = _who(request)
    return await _run(placements.list_for, t.tenant_id, u, host_kind, host_ref)


@router.post("/placements", status_code=201)
async def add_placement(body: PlacementIn, request: Request) -> dict:
    """Add a saved widget to one of your own dashboards."""
    t, u = _who(request)
    return await _run(placements.create, t, u, body)


@router.patch("/placements/{placement_id}")
async def move_placement(
    placement_id: str, body: PlacementPatch, request: Request
) -> dict:
    """Move or resize a placement (layout only; expected version required)."""
    t, u = _who(request)
    return await _run(placements.patch, t, u, placement_id, body)


@router.delete("/placements/{placement_id}")
async def delete_placement(placement_id: str, request: Request) -> dict:
    t, u = _who(request)
    return await _run(placements.remove, t, u, placement_id)


# ----------------------------------------------------------------------------------------------- Admin → Widgets


@router.get("/admin/definitions")
async def admin_definitions(request: Request) -> dict:
    """Registry overview: every definition with its lifecycle, validation and usage (editors and publishers)."""
    t, u = _who(request)
    return await _run(registry.admin_list, t.tenant_id, u)


@router.post("/definitions", status_code=201)
async def create_definition(body: DefinitionDraftIn, request: Request) -> dict:
    """A new definition as a draft (editors)."""
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    return await _run(
        registry.create_definition,
        t.tenant_id,
        u,
        body.definition,
        body.idempotency_key,
    )


@router.post("/definitions/drafts/ai", status_code=201)
async def submit_ai_draft(body: AiDraftIn, request: Request) -> dict:
    """WL-09: a widget draft proposed by an agent on your behalf. It stays a draft until a validation passes and a
    publisher — a person other than you — publishes it; the agent never publishes."""
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    lid = body.definition.logical_id

    def go() -> dict:
        kw = {"actor_type": "agent", "origin": "ai_draft", "on_behalf_of": u}
        if registry.state(t.tenant_id, lid) is None:
            return registry.create_definition(
                t.tenant_id,
                f"agent:{body.agent_id}",
                body.definition,
                body.idempotency_key,
                **kw,
            )
        return registry.create_revision(
            t.tenant_id,
            f"agent:{body.agent_id}",
            lid,
            body.definition,
            body.idempotency_key,
            **kw,
        )

    return await _run(go)


@router.post("/definitions/{logical_id}/revisions", status_code=201)
async def create_revision(
    logical_id: str, body: DefinitionDraftIn, request: Request
) -> dict:
    """A new immutable candidate revision (a draft)."""
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    return await _run(
        registry.create_revision,
        t.tenant_id,
        u,
        logical_id,
        body.definition,
        body.idempotency_key,
    )


@router.get("/definitions/{logical_id}/revisions")
async def list_revisions(logical_id: str, request: Request) -> dict:
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    st = await _run(registry.state, t.tenant_id, logical_id)
    if st is None:
        raise HTTPException(404, "No such widget.")
    return st


@router.get("/definitions/{logical_id}/diff")
async def diff_revisions(
    logical_id: str, request: Request, a: int = Query(ge=1), b: int = Query(ge=1)
) -> dict:
    t, u = _who(request)
    return await _run(registry.diff, t.tenant_id, u, logical_id, a, b)


@router.post("/definitions/{logical_id}/validate")
async def validate_revision(
    logical_id: str, body: ValidateIn, request: Request
) -> dict:
    """Run the validators and a live preview on one revision (not a publication)."""
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    return await _run(registry.validate, t, u, logical_id, body.revision)


@router.post("/definitions/{logical_id}/publish")
async def publish(logical_id: str, body: PublishIn, request: Request) -> dict:
    """Publish a validated revision (publisher, reason, expected content hash; idempotent)."""
    t, u = _who(request)
    return await _run(
        registry.publish,
        t.tenant_id,
        u,
        logical_id,
        body.revision,
        body.expected_hash,
        body.reason,
        body.idempotency_key,
    )


@router.post("/definitions/{logical_id}/retire")
async def retire(logical_id: str, body: RetireIn, request: Request) -> dict:
    """Retire a definition (with its usage impact); pinned historic instances still resolve."""
    t, u = _who(request)
    return await _run(
        registry.retire, t.tenant_id, u, logical_id, body.reason, body.idempotency_key
    )


@router.post("/definitions/{logical_id}/rollback")
async def rollback(logical_id: str, body: RollbackIn, request: Request) -> dict:
    """Reactivate an earlier published revision (the pointer moves back; nothing is rewritten)."""
    t, u = _who(request)
    return await _run(
        registry.rollback,
        t.tenant_id,
        u,
        logical_id,
        body.to_revision,
        body.reason,
        body.idempotency_key,
    )


@router.get("/definitions/{logical_id}/usage")
async def usage(logical_id: str, request: Request) -> dict:
    """Where a definition is used (counts only) and what it depends on."""
    t, u = _who(request)
    return await _run(registry.usage, t.tenant_id, u, logical_id)


@router.get("/definitions/{logical_id}/audit")
async def audit(logical_id: str, request: Request) -> dict:
    t, u = _who(request)
    return {"events": await _run(registry.audit_trail, t.tenant_id, u, logical_id)}


# ----------------------------------------------------------------------------------------------- legacy migration


@router.get("/migrations/legacy-map")
async def legacy_map(request: Request) -> dict:
    """The deterministic legacy tile → canonical widget alias map (generated from the code)."""
    t, u = _who(request)
    access.need_edit(t.tenant_id, u)
    return {
        "aliases": migration.alias_map(),
        "collisions": migration.collisions(),
        "dedup_groups": migration.dedup_groups(),
    }


@router.post("/migrations/legacy-import")
async def legacy_import(body: LegacyImportIn, request: Request) -> dict:
    """Shadow import: map the FP&A tiles on your organisation's personal dashboards (report only; ``apply`` records
    the alias rows). Never changes a dashboard. Publisher only."""
    t, u = _who(request)
    access.need_publisher(t.tenant_id, u)
    return await _run(
        migration.shadow_import,
        t.tenant_id,
        u,
        apply=body.apply,
        idempotency_key=body.idempotency_key,
    )


@router.get("/migrations/legacy-parity")
async def legacy_parity(request: Request) -> dict:
    """Admin-only live parity: each mapped legacy tile against its adapter, in the administrator's OWN FP&A scope
    (no implicit data access; without a scope every row says ACCESS_DENIED)."""
    t, u = _who(request)
    access.need_publisher(t.tenant_id, u)
    from . import parity  # noqa: PLC0415

    return await _run(parity.report, t, u)
