"""The canonical project API (Step 04 §6.2), under ``/api`` with the organisation scope dependency.

Mounted BEFORE the Work router so ``/projects/templates`` is not read as a project id. The organisation and the person
come from the signed session (``request.state.tenant_scope``); the request schemas forbid unknown fields, so a body
carrying ``tenant_id``, ``created_by`` or any other authority field is refused (422), never trusted.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import service, setup, store

router = APIRouter()


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _who(request: Request) -> tuple[str, str]:
    s = getattr(request.state, "tenant_scope", None)
    if s is None:
        raise HTTPException(401, "Sign in first.")
    return s.tenant_id, s.user_id


async def _run(fn: Callable[..., Any], *a: Any, **kw: Any) -> Any:
    def go() -> Any:
        store.ensure()
        try:
            return fn(*a, **kw)
        except data.NeedsSetup as exc:
            raise HTTPException(
                409, {"code": "MISSING_INPUT", "message": str(exc), "needs_setup": True}
            ) from exc

    return await run_in_threadpool(go)


class PlanIn(_In):
    template_key: str = Field(max_length=8)
    name: str | None = Field(default=None, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    entity_scope: list[str] = Field(default_factory=list, max_length=200)
    actuals_cutoff: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    period_start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    period_end: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    target_end_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    owners: dict[str, str] = Field(default_factory=dict, max_length=50)
    due: dict[str, str] = Field(default_factory=dict, max_length=50)
    project_lead: str | None = Field(default=None, max_length=200)


class CreateIn(PlanIn):
    template_version_id: str = Field(max_length=64)
    plan_hash: str | None = Field(default=None, max_length=100)
    accept_plan: bool = False
    idempotency_key: str = Field(min_length=8, max_length=120)
    accepted_suggestions: list[dict[str, Any]] = Field(
        default_factory=list, max_length=20
    )


class CloseIn(_In):
    reason: str = Field(min_length=5, max_length=300)


@router.get("/projects/templates")
async def get_templates(request: Request) -> dict:
    """The published templates the caller may start from the project wizard, with why not (no writes)."""
    t, u = _who(request)
    return {"templates": await _run(service.templates_for, t, u)}


@router.post("/projects/plan")
async def post_plan(body: PlanIn, request: Request) -> dict:
    """A read-only plan: readiness (start vs certification), eligible owners per step, lead, deadlines, hash."""
    t, u = _who(request)
    return await _run(service.plan, t, u, body.model_dump(exclude_none=True))


@router.post("/projects/create-from-template")
async def post_create(body: CreateIn, request: Request) -> dict:
    """Create the project, pinned process and FP&A workspace reference in one transaction (idempotent by key)."""
    t, u = _who(request)
    return await _run(service.create, t, u, body.model_dump(exclude_none=True))


@router.get("/projects/{project_id}/space")
async def get_space(project_id: str, request: Request) -> dict:
    """The Project Space frame: process facts, lifecycle state, tabs and the default tab (audit first when closed)."""
    t, u = _who(request)
    return await _run(service.space, t, u, project_id)


@router.get("/projects/{project_id}/people")
async def get_people(project_id: str, request: Request) -> dict:
    """Work & People: planned and current owners, eligibility re-checked now, assignments, agents preparing."""
    t, u = _who(request)
    return await _run(service.people, t, u, project_id)


@router.get("/projects/{project_id}/artifacts")
async def get_artifacts(project_id: str, request: Request) -> dict:
    """Artifacts & Evidence: references with status; labelled empty slots for what does not exist."""
    t, u = _who(request)
    return await _run(service.artifacts, t, u, project_id)


@router.get("/projects/{project_id}/timeline")
async def get_timeline(
    project_id: str,
    request: Request,
    cursor: int | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    kind: Literal["business", "agent", "all"] = "business",
) -> dict:
    """Activity & Audit: ledger events, newest first, keyset-paged, with the chain verdict."""
    t, u = _who(request)
    return await _run(
        service.timeline, t, u, project_id, cursor=cursor, limit=limit, kind=kind
    )


@router.get("/projects/{project_id}/outcomes")
async def get_outcomes(project_id: str, request: Request) -> dict:
    """Audit & Outcomes: final outcome, milestones (unrecorded ones labelled), decisions, agent runs, failures."""
    t, u = _who(request)
    return await _run(service.outcomes, t, u, project_id)


@router.post("/projects/{project_id}/close")
async def post_close(project_id: str, body: CloseIn, request: Request) -> dict:
    """Close under the closure policy; refused (409) while a process runs, is suspended or the budget is unpublished."""
    t, u = _who(request)
    return await _run(service.close, t, u, project_id, body.reason)


@router.post("/projects/setup/templates")
async def post_setup(request: Request) -> dict:
    """An administrator adopts and publishes the Planning & Performance templates through Work's templates flow
    (idempotent; Work checks process:configure and process:publish)."""
    t, u = _who(request)
    return {"templates": await _run(setup.ensure_published, t, u)}
