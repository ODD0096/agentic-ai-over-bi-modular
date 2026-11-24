"""``/api/optimization/v1`` — the Decision Optimization façade (spec 02 §7.3).

Mounted with the organisation scope dependency (401 without a signed identity, 403 without an organisation). The body
never carries authority: models forbid extra fields, so a ``tenant_id``, ``roles``, ``is_approved``, ``official``, a
solver or engine override, an objective expression or SQL in a body is a 422; the organisation and the person come
from the signed request. Errors are typed (``detail.code``); a result that cannot be produced is never a 200 with a
zero. The browser reaches it through the Next relay ``frontend/app/api/optimization/[[...path]]/route.ts``.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import agent, eligibility, service

router = APIRouter()
P = "/optimization/v1"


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
                409, {"code": "MISSING_INPUT", "message": str(exc), "needs_setup": True}
            ) from exc

    return await run_in_threadpool(go)


def _d(m: BaseModel) -> dict[str, Any]:
    return m.model_dump(exclude_none=True)


class LeverIn(_In):
    kind: str
    entities: list[str] | None = Field(None, max_length=50)
    periods: list[str] | None = Field(None, max_length=36)
    defer_months: int | None = None


class ConstraintsIn(_In):
    cash_floor: bool = True
    max_facility: float | None = None


class ScenarioRefIn(_In):
    scenario_id: str
    revision: int


class ProblemIn(_In):
    baseline_id: str
    expected_base_hash: str
    scenario_ref: ScenarioRefIn | None = None
    entity_scope: list[str] = Field(max_length=50)
    objective: str
    levers: list[LeverIn] = Field(max_length=4)
    constraints: ConstraintsIn | None = None
    accept_provisional_bridge: bool = False
    project_id: str | None = None
    title: str | None = None
    rationale: str | None = None
    idempotency_key: str | None = None


class RevisionIn(ProblemIn):
    expected_revision: int


class SolveIn(_In):
    alternatives: bool = True
    idempotency_key: str


class EligibilityIn(_In):
    lever_kind: str
    entity_id: str
    period_from: str
    period_to: str
    max_amount_per_month: float | None = None
    max_share_pct: float | None = None
    basis: str | None = None
    label: str
    evidence_ref: str
    owner_role: str | None = None
    reason: str
    idempotency_key: str


class ReasonIn(_In):
    reason: str


class SubmitIn(_In):
    rationale: str
    project_id: str | None = None
    decision_owner: str | None = None
    idempotency_key: str


class DecideIn(_In):
    route: str
    reason: str
    acknowledge_qualifications: bool = False
    override_hard_controls: bool = False
    idempotency_key: str


class DraftIn(_In):
    reason: str = ""


# ----------------------------------------------------------------------------------------------- state, catalog


@router.get(f"{P}/state")
async def get_state(request: Request) -> dict:
    """The switches (read, solve, submit, widgets; P1 families off) and the caller's optimization permissions."""
    t, u = _who(request)
    return await _run(service.state, t, u)


@router.get(f"{P}/catalog")
async def get_catalog(request: Request) -> dict:
    """The registered objectives, levers, constraints and methods with their availability (P0 / not enabled)."""
    t, u = _who(request)
    return await _run(service.catalog, t, u)


# ----------------------------------------------------------------------------------------------- eligibility


@router.get(f"{P}/eligibility")
async def get_eligibility(request: Request) -> dict:
    """The lever eligibility register (discretionary / deferrable amounts with evidence) in the caller's scope."""
    t, u = _who(request)
    return await _run(eligibility.list_records, t, u)


@router.post(f"{P}/eligibility", status_code=201)
async def post_eligibility(request: Request, body: EligibilityIn) -> dict:
    """Propose an eligibility record (business owner); it bounds nothing until a second person approves it."""
    t, u = _who(request)
    return await _run(eligibility.propose, t, u, _d(body))


@router.post(f"{P}/eligibility/{{record_id}}/approve")
async def post_eligibility_approve(
    request: Request, record_id: str, body: ReasonIn
) -> dict:
    """Approve a proposed record (Financial Controller; never the proposer)."""
    t, u = _who(request)
    return await _run(eligibility.approve, t, u, record_id, body.reason)


@router.post(f"{P}/eligibility/{{record_id}}/revoke")
async def post_eligibility_revoke(
    request: Request, record_id: str, body: ReasonIn
) -> dict:
    """Revoke an approved record; candidates built on the old register read as stale."""
    t, u = _who(request)
    return await _run(eligibility.revoke, t, u, record_id, body.reason)


# ----------------------------------------------------------------------------------------------- problems


@router.post(f"{P}/problems/validate")
async def post_validate(request: Request, body: ProblemIn) -> dict:
    """Pure validation: readiness, hard blockers, warnings, horizon. Writes nothing."""
    t, u = _who(request)
    return await _run(service.validate, t, u, _d(body))


@router.post(f"{P}/problems", status_code=201)
async def post_problem(request: Request, body: ProblemIn) -> dict:
    """Create a problem with its immutable revision 1 (only when it can be solved)."""
    t, u = _who(request)
    return await _run(service.create_problem, t, u, _d(body))


@router.get(f"{P}/problems")
async def get_problems(request: Request, project_id: str | None = None) -> dict:
    t, u = _who(request)
    return await _run(service.list_problems, t, u, project_id)


@router.post(f"{P}/problems/{{problem_id}}/revisions", status_code=201)
async def post_revision(request: Request, problem_id: str, body: RevisionIn) -> dict:
    """A new immutable revision (``expected_revision``; 409 on a conflict)."""
    t, u = _who(request)
    return await _run(service.create_revision, t, u, problem_id, _d(body))


@router.get(f"{P}/problems/{{problem_id}}/revisions/{{revision}}")
async def get_revision(request: Request, problem_id: str, revision: int) -> dict:
    """The exact revision (never a mutable latest)."""
    t, u = _who(request)
    return await _run(service.get_revision, t, u, problem_id, revision)


@router.post(
    f"{P}/problems/{{problem_id}}/revisions/{{revision}}/runs", status_code=201
)
async def post_run(
    request: Request, problem_id: str, revision: int, body: SolveIn
) -> dict:
    """Solve a revision: bounded, idempotent, alternatives on the same frozen input, every option verified."""
    t, u = _who(request)
    return await _run(service.solve, t, u, problem_id, revision, _d(body))


# ----------------------------------------------------------------------------------------------- runs, candidates


@router.get(f"{P}/runs/{{run_id}}")
async def get_run(request: Request, run_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.get_run, t, u, run_id)


@router.get(f"{P}/runs/{{run_id}}/verification")
async def get_verification(request: Request, run_id: str) -> dict:
    """The independent verification receipts of every option of the run."""
    t, u = _who(request)
    return await _run(service.run_verification, t, u, run_id)


@router.get(f"{P}/candidates/{{candidate_id}}/evidence")
async def get_evidence(request: Request, candidate_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.candidate_evidence, t, u, candidate_id)


@router.post(f"{P}/candidates/{{candidate_id}}/compare")
async def post_compare(request: Request, candidate_id: str) -> dict:
    """The option against its siblings of the same run (same frozen source by construction)."""
    t, u = _who(request)
    return await _run(service.compare_candidate, t, u, candidate_id)


@router.post(f"{P}/candidates/{{candidate_id}}/submit", status_code=201)
async def post_submit(request: Request, candidate_id: str, body: SubmitIn) -> dict:
    """Hand one verified option to the decision owner in Work as a draft proposal (nothing is approved)."""
    t, u = _who(request)
    return await _run(service.submit, t, u, candidate_id, _d(body))


@router.post(f"{P}/submissions/{{submission_id}}/decision", status_code=201)
async def post_decision(request: Request, submission_id: str, body: DecideIn) -> dict:
    """The decision owner's decision (accept as target input / request revision / reject); hard controls re-checked."""
    t, u = _who(request)
    return await _run(service.decide, t, u, submission_id, _d(body))


@router.get(f"{P}/candidates/{{candidate_id}}/brief")
async def get_brief(request: Request, candidate_id: str) -> dict:
    """The deterministic decision brief and advisor pack (no language model; every figure cites the verified run)."""
    t, u = _who(request)
    return await _run(agent.brief, t, u, candidate_id)


@router.post(f"{P}/agents/prompt-drafts", status_code=201)
async def post_prompt_drafts(request: Request, body: DraftIn) -> dict:
    """Create the spec's Advisor, Challenger and Decision Brief prompts as draft revisions (administrators)."""
    t, u = _who(request)
    return await _run(agent.draft_prompts, t, u, body.reason)
