"""``/api/targets/v1`` — Target Processing (Step 06 §8.3).

Mounted with the organisation scope dependency (401 without a signed identity, 403 without an organisation). The body
never carries authority: models forbid extra fields, so a ``tenant_id``, ``status``, ``approved`` or SQL in a body is a
422; the organisation and the person come from the signed request. Errors are typed (``detail.code``); a figure that
cannot be computed is never a 200 with a zero.

There is no approval endpoint here: G1 is the Head of FP&A's Work approval (``POST /api/work/items/{id}/decision`` with
the exact ``expected_candidate_hash``), re-checked by the post-gate review.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import flags, service

router = APIRouter()
P = "/targets/v1"


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _who(request: Request) -> tuple[str, str]:
    s = getattr(request.state, "tenant_scope", None)
    if s is None:
        raise HTTPException(401, "Sign in first.")
    return s.tenant_id, s.user_id


async def _run(fn: Callable[..., Any], *a: Any, **kw: Any) -> Any:
    def go() -> Any:
        try:
            return fn(*a, **kw)
        except data.NeedsSetup as exc:
            raise HTTPException(
                503,
                {
                    "code": "SOURCE_TEMPORARILY_UNAVAILABLE",
                    "message": str(exc),
                    "needs_setup": True,
                },
            ) from exc

    return await run_in_threadpool(go)


def _d(m: BaseModel) -> dict[str, Any]:
    return m.model_dump(exclude_none=True)


Money = str | float | int | None


class CreateIn(_In):
    project_id: str = Field(min_length=1, max_length=80)
    idempotency_key: str = Field(min_length=8, max_length=120)


class TargetIn(_In):
    metric_id: str = Field(max_length=40)
    value: Money = None
    rationale: str | None = Field(None, max_length=1000)
    zero_reason: str | None = Field(None, max_length=500)


class TargetsIn(_In):
    expected_revision: int
    targets: list[TargetIn] = Field(max_length=12)
    reason: str = Field("", max_length=1000)
    idempotency_key: str | None = Field(None, min_length=8, max_length=120)


class Exclusion(_In):
    bu_id: str = Field(max_length=80)
    reason: str = Field(max_length=500)


class Adjustment(_In):
    amount: Money = None
    reason: str = Field("", max_length=500)
    source: str = Field("", max_length=200)


class AllocationIn(_In):
    expected_revision: int
    metric_id: str = Field(max_length=40)
    method: Literal["PRIOR_YTD_SHARE", "EQUAL", "MANUAL_WEIGHTS", "MANUAL_AMOUNTS"]
    weights: dict[str, str | float | int] | None = None
    amounts: dict[str, str | float | int] | None = None
    exclusions: list[Exclusion] | None = Field(None, max_length=60)
    adjustment: Adjustment | None = None
    rationale: str | None = Field(None, max_length=1000)
    reason: str = Field("", max_length=1000)
    idempotency_key: str | None = Field(None, min_length=8, max_length=120)


class AssumptionIn(_In):
    kind: Literal["DRIVER", "POLICY", "NOTE"]
    label: str = Field(max_length=160)
    driver_ref: str | None = Field(None, max_length=80)
    entity_id: str | None = Field(None, max_length=80)
    value: Money = None
    unit: str | None = Field(None, max_length=40)
    owner_role: str | None = Field(None, max_length=60)
    source: str | None = Field(None, max_length=300)
    rationale: str | None = Field(None, max_length=1000)


class AssumptionsIn(_In):
    expected_revision: int
    assumptions: list[AssumptionIn] = Field(max_length=50)
    reason: str = Field("", max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class CalculateIn(_In):
    expected_revision: int | None = None


class ScenarioIn(_In):
    expected_revision: int
    run_id: str = Field(min_length=1, max_length=80)
    reason: str = Field("", max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class OptimizationIn(_In):
    expected_revision: int
    candidate_id: str = Field(min_length=1, max_length=80)
    reason: str = Field("", max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class RebaseIn(_In):
    expected_revision: int
    reason: str = Field("", max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class SubmitIn(_In):
    expected_revision: int
    expected_content_hash: str = Field(max_length=100)
    note: str = Field("", max_length=2000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class DraftIn(_In):
    reason: str = Field("", max_length=500)


def _with_key(body: dict[str, Any]) -> dict[str, Any]:
    if not body.get("idempotency_key"):
        raise HTTPException(
            422,
            {
                "code": "IDEMPOTENCY_KEY_REQUIRED",
                "message": "Give an idempotency_key of 8 to 120 characters.",
            },
        )
    return body


@router.get(f"{P}/state")
async def get_state(request: Request) -> dict:
    _who(request)
    return flags.state()


@router.get(f"{P}/definitions")
async def get_definitions(request: Request, fiscal_year: int | None = None) -> dict:
    t, u = _who(request)
    return await _run(service.definitions_view, t, u, fiscal_year)


@router.get(f"{P}/latest")
async def get_latest(request: Request) -> dict:
    t, u = _who(request)
    return await _run(service.latest_for_reader, t, u)


@router.get(f"{P}/projects/{{project_id}}")
async def get_project(request: Request, project_id: str) -> dict:
    """The Project Space card: the project's package (if any), the baseline gate and whether the reader may open one."""
    t, u = _who(request)
    return await _run(service.project_view, t, u, project_id)


@router.get(f"{P}/projects/{{project_id}}/activity")
async def get_activity(request: Request, project_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.project_activity, t, u, project_id)


@router.get(f"{P}/approvals/{{item_id}}")
async def get_approval(request: Request, item_id: str) -> dict:
    """The Task Cockpit G1 card for a Work approval item (``applies: false`` for any other item)."""
    t, u = _who(request)
    return await _run(service.approval_view, t, u, item_id)


@router.get(f"{P}/approved/{{process_id}}")
async def get_approved(request: Request, process_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.approved_for_process, t, u, process_id)


@router.post(f"{P}/agents/prompt-drafts", status_code=201)
async def post_prompt_drafts(request: Request, body: DraftIn) -> dict:
    t, u = _who(request)
    service.require_enabled()
    from . import agent  # noqa: PLC0415

    return await _run(agent.draft_prompts, t, u, body.reason)


@router.post(f"{P}/packages", status_code=201)
async def post_package(request: Request, body: CreateIn) -> dict:
    t, u = _who(request)
    return await _run(service.create, t, u, _d(body))


@router.get(f"{P}/packages/{{package_id}}")
async def get_package(request: Request, package_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.get, t, u, package_id)


@router.get(f"{P}/packages/{{package_id}}/revisions")
async def get_revisions(request: Request, package_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.revisions, t, u, package_id)


@router.get(f"{P}/packages/{{package_id}}/revisions/{{revision}}")
async def get_revision(request: Request, package_id: str, revision: int) -> dict:
    t, u = _who(request)
    return await _run(service.get_revision, t, u, package_id, revision)


@router.post(f"{P}/packages/{{package_id}}/targets:preview")
async def post_targets_preview(
    request: Request, package_id: str, body: TargetsIn
) -> dict:
    t, u = _who(request)
    return await _run(service.preview_targets, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/targets:save", status_code=201)
async def post_targets_save(request: Request, package_id: str, body: TargetsIn) -> dict:
    t, u = _who(request)
    return await _run(service.save_targets, t, u, package_id, _with_key(_d(body)))


@router.post(f"{P}/packages/{{package_id}}/allocations:preview")
async def post_allocation_preview(
    request: Request, package_id: str, body: AllocationIn
) -> dict:
    t, u = _who(request)
    return await _run(service.preview_allocation, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/allocations:save", status_code=201)
async def post_allocation_save(
    request: Request, package_id: str, body: AllocationIn
) -> dict:
    t, u = _who(request)
    return await _run(service.save_allocation, t, u, package_id, _with_key(_d(body)))


@router.post(f"{P}/packages/{{package_id}}/assumptions:save", status_code=201)
async def post_assumptions(
    request: Request, package_id: str, body: AssumptionsIn
) -> dict:
    t, u = _who(request)
    return await _run(service.save_assumptions, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/calculate", status_code=201)
async def post_calculate(request: Request, package_id: str, body: CalculateIn) -> dict:
    t, u = _who(request)
    return await _run(service.calculate, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/scenario:attach", status_code=201)
async def post_scenario(request: Request, package_id: str, body: ScenarioIn) -> dict:
    t, u = _who(request)
    return await _run(service.attach_scenario, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/optimization:attach", status_code=201)
async def post_optimization(
    request: Request, package_id: str, body: OptimizationIn
) -> dict:
    t, u = _who(request)
    return await _run(service.attach_optimization, t, u, package_id, _d(body))


@router.post(f"{P}/packages/{{package_id}}/rebase", status_code=201)
async def post_rebase(request: Request, package_id: str, body: RebaseIn) -> dict:
    t, u = _who(request)
    return await _run(service.rebase, t, u, package_id, _d(body))


@router.get(f"{P}/packages/{{package_id}}/validation")
async def get_validation(request: Request, package_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.validation, t, u, package_id)


@router.post(f"{P}/packages/{{package_id}}/submit-to-g1", status_code=201)
async def post_submit(request: Request, package_id: str, body: SubmitIn) -> dict:
    """Freeze the exact revision as the G1 candidate and submit "Define financial targets" in Work."""
    t, u = _who(request)
    return await _run(service.submit, t, u, package_id, _d(body))


@router.get(f"{P}/packages/{{package_id}}/decision-brief")
async def get_brief(request: Request, package_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.decision_brief, t, u, package_id)


@router.get(f"{P}/packages/{{package_id}}/audit")
async def get_audit(request: Request, package_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.audit, t, u, package_id)
