"""``/api/budget/v1`` — Budget Development & Submission (Step 07 §7.1).

Mounted with the organisation scope dependency (401 without a signed identity, 403 without an organisation). The body
never carries authority: models forbid extra fields, so a ``tenant_id``, ``owner_id``, ``status``, ``approved`` or a
``canReview`` flag in a body is a 422; the organisation and the person come from the signed request. Errors are typed
(``detail.code``); a figure that cannot be computed is never a 200 with a zero.

There is no G2/G3 approval endpoint here: both are Work approvals (``POST /api/work/items/{id}/decision`` with the
exact ``expected_candidate_hash`` and the acknowledgements), re-checked by the post-gate review.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import flags, service

router = APIRouter()
P = "/budget/v1"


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
                    "code": "SOURCE_UNAVAILABLE",
                    "message": str(exc),
                    "needs_setup": True,
                },
            ) from exc

    return await run_in_threadpool(go)


def _d(m: BaseModel) -> dict[str, Any]:
    return m.model_dump(exclude_none=True)


Money = str | float | int | None
Key = Field(min_length=8, max_length=120)


class OpenIn(_In):
    project_id: str = Field(min_length=1, max_length=80)
    idempotency_key: str = Key


class Change(_In):
    cost_center_id: str = Field(max_length=80)
    account_id: str = Field(max_length=80)
    period: str = Field(max_length=7)
    amount: Money = None


class LinesIn(_In):
    expected_revision: int | None = None
    changes: list[Change] = Field(max_length=600)
    reason: str = Field("", max_length=1000)
    idempotency_key: str = Key


class SpreadIn(_In):
    cost_center_id: str = Field(max_length=80)
    account_id: str = Field(max_length=80)
    annual_amount: Money = None
    method: Literal["even", "weights"] = "even"
    weights: list[str | float | int] | None = Field(None, max_length=12)
    expected_revision: int | None = None
    reason: str = Field("", max_length=1000)
    idempotency_key: str | None = Field(None, min_length=8, max_length=120)


class SubmitIn(_In):
    expected_revision: int | None = None
    expected_content_hash: str = Field(max_length=100)
    rationale: str = Field(max_length=2000)
    idempotency_key: str = Key


class ReviewIn(_In):
    decision: Literal["accept", "return", "request_evidence"]
    expected_content_hash: str = Field(max_length=100)
    reason: str = Field(max_length=2000)
    idempotency_key: str = Key


class ExceptionIn(_In):
    bu_id: str = Field(max_length=80)
    reason_code: str = Field(max_length=40)
    detail: str = Field(max_length=2000)
    evidence_refs: list[str] | None = Field(None, max_length=20)
    idempotency_key: str = Key


class DecideIn(_In):
    decision: Literal["approve", "reject"]
    reason: str = Field(max_length=2000)
    idempotency_key: str = Key


class StepIn(_In):
    note: str = Field("", max_length=2000)
    idempotency_key: str = Key


class DraftIn(_In):
    reason: str = Field("", max_length=500)


@router.get(f"{P}/state")
async def get_state(request: Request) -> dict:
    _who(request)
    return flags.state()


@router.get(f"{P}/latest")
async def get_latest(request: Request) -> dict:
    t, u = _who(request)
    return await _run(service.latest_for_reader, t, u)


@router.get(f"{P}/projects/{{project_id}}")
async def get_project(request: Request, project_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.project_view, t, u, project_id)


@router.get(f"{P}/tasks/{{item_id}}")
async def get_task(request: Request, item_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.task_view, t, u, item_id)


@router.get(f"{P}/approvals/{{item_id}}")
async def get_approval(request: Request, item_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.approval_view, t, u, item_id)


@router.post(f"{P}/cycles", status_code=201)
async def post_cycle(request: Request, body: OpenIn) -> dict:
    """Open the project's budget cycle on the approved target set and create one owner task per business unit."""
    t, u = _who(request)
    return await _run(service.open_cycle, t, u, _d(body))


@router.get(f"{P}/cycles/{{cycle_id}}")
async def get_cycle(request: Request, cycle_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.cycle_view, t, u, cycle_id)


@router.get(f"{P}/cycles/{{cycle_id}}/reconciliation")
async def get_reconciliation(request: Request, cycle_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.reconciliation, t, u, cycle_id)


@router.get(f"{P}/cycles/{{cycle_id}}/audit")
async def get_audit(request: Request, cycle_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.audit, t, u, cycle_id)


@router.post(f"{P}/cycles/{{cycle_id}}/exceptions", status_code=201)
async def post_exception(request: Request, cycle_id: str, body: ExceptionIn) -> dict:
    t, u = _who(request)
    return await _run(service.propose_exception, t, u, cycle_id, _d(body))


@router.post(
    f"{P}/cycles/{{cycle_id}}/exceptions/{{exception_id}}/decision", status_code=201
)
async def post_exception_decision(
    request: Request, cycle_id: str, exception_id: str, body: DecideIn
) -> dict:
    t, u = _who(request)
    return await _run(service.decide_exception, t, u, cycle_id, exception_id, _d(body))


@router.post(f"{P}/cycles/{{cycle_id}}/g2:prepare", status_code=201)
async def post_g2(request: Request, cycle_id: str, body: StepIn) -> dict:
    """Freeze the completion manifest (the G2 candidate) and submit 'Collect and review' in Work."""
    t, u = _who(request)
    return await _run(service.prepare_g2, t, u, cycle_id, _d(body))


@router.post(f"{P}/cycles/{{cycle_id}}/calculations", status_code=201)
async def post_calculation(request: Request, cycle_id: str, body: StepIn) -> dict:
    """Run the G3 calculation on exactly the G2-accepted candidate; submit 'Calculate and reconcile' when it passes."""
    t, u = _who(request)
    return await _run(service.calculate, t, u, cycle_id, _d(body))


@router.get(f"{P}/submissions/{{submission_id}}")
async def get_submission(
    request: Request, submission_id: str, revision: int | None = None
) -> dict:
    t, u = _who(request)
    return await _run(service.submission_view, t, u, submission_id, revision)


@router.post(f"{P}/submissions/{{submission_id}}/lines:batch", status_code=201)
async def post_lines(request: Request, submission_id: str, body: LinesIn) -> dict:
    t, u = _who(request)
    return await _run(service.save_lines, t, u, submission_id, _d(body))


@router.post(f"{P}/submissions/{{submission_id}}/spread:preview")
async def post_spread_preview(
    request: Request, submission_id: str, body: SpreadIn
) -> dict:
    t, u = _who(request)
    return await _run(service.spread_preview, t, u, submission_id, _d(body))


@router.post(f"{P}/submissions/{{submission_id}}/spread:apply", status_code=201)
async def post_spread_apply(
    request: Request, submission_id: str, body: SpreadIn
) -> dict:
    t, u = _who(request)
    b = _d(body)
    if not b.get("idempotency_key"):
        raise HTTPException(
            422,
            {
                "code": "IDEMPOTENCY_KEY_REQUIRED",
                "message": "Give an idempotency_key of 8 to 120 characters.",
            },
        )
    return await _run(service.spread_apply, t, u, submission_id, b)


@router.post(f"{P}/submissions/{{submission_id}}:submit", status_code=201)
async def post_submit(request: Request, submission_id: str, body: SubmitIn) -> dict:
    t, u = _who(request)
    return await _run(service.submit, t, u, submission_id, _d(body))


@router.post(f"{P}/submissions/{{submission_id}}:review", status_code=201)
async def post_review(request: Request, submission_id: str, body: ReviewIn) -> dict:
    t, u = _who(request)
    return await _run(service.review, t, u, submission_id, _d(body))


@router.post(f"{P}/agents/prompt-drafts", status_code=201)
async def post_prompt_drafts(request: Request, body: DraftIn) -> dict:
    t, u = _who(request)
    service.require_enabled()
    from . import agent  # noqa: PLC0415

    return await _run(agent.draft_prompts, t, u, body.reason)
