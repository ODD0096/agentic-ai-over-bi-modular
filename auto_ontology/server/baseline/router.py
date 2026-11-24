"""``/api/finance/baselines`` — the Financial Baseline façade (Step 05 §8).

Mounted with the organisation scope dependency (401 without a signed identity, 403 without an organisation). The body
never carries authority: models forbid extra fields, so a ``tenant_id``, ``value_class``, ``status``, ``official`` or
SQL in a body is a 422; the organisation and the person come from the signed request. Errors are typed
(``detail.code``); a figure that cannot be computed is never a 200 with a zero.

There is no ``/approve`` that bypasses the human steps: certification and acceptance are their own endpoints, each
re-checked on the exact content hash, each a Work task completed and a ledger event.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import agent, flags, service

router = APIRouter()
P = "/finance/baselines"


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


class PrepareIn(_In):
    project_id: str = Field(min_length=1, max_length=80)
    process_id: str | None = Field(None, max_length=80)
    cutoff: str | None = Field(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    entity_ids: list[str] | None = Field(None, max_length=60)
    target_fiscal_year: int | None = Field(None, ge=2000, le=2100)
    idempotency_key: str = Field(min_length=8, max_length=120)


class SubmitIn(_In):
    note: str = Field("", max_length=1000)
    decision_owner: str | None = Field(None, max_length=120)
    expected_content_hash: str | None = Field(None, max_length=100)
    idempotency_key: str = Field(min_length=8, max_length=120)


class CertifyIn(_In):
    route: str = "CERTIFY"
    reason: str = Field(max_length=1000)
    expected_content_hash: str | None = Field(None, max_length=100)
    acknowledge_findings: bool = False
    decision_owner: str | None = Field(None, max_length=120)
    override_hard_controls: bool = False
    idempotency_key: str = Field(min_length=8, max_length=120)


class DecisionIn(_In):
    route: str
    reason: str = Field(max_length=1000)
    expected_content_hash: str | None = Field(None, max_length=100)
    acknowledge_ytd_only: bool = False
    override_hard_controls: bool = False
    idempotency_key: str = Field(min_length=8, max_length=120)


class DraftIn(_In):
    reason: str = Field("", max_length=500)


@router.get(f"{P}/state")
async def get_state(request: Request) -> dict:
    """Whether the baseline façade is on (the rollback switch) and the YTD-only policy."""
    _who(request)
    return flags.state()


@router.get(f"{P}/options")
async def get_options(request: Request, project_id: str | None = None) -> dict:
    """Closed cutoffs, visible entities, the approved budget and the outlook state — no figures."""
    t, u = _who(request)
    return await _run(service.options, t, u, project_id)


@router.get(f"{P}/readiness")
async def get_readiness(
    request: Request, project_id: str, cutoff: str | None = None
) -> dict:
    """A dry run of the deterministic controls for the project's default scope (nothing stored)."""
    t, u = _who(request)
    return await _run(service.readiness, t, u, project_id, cutoff)


@router.get(P)
async def get_list(request: Request, project_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.list_for_project, t, u, project_id)


@router.post(f"{P}/prepare", status_code=201)
async def post_prepare(request: Request, body: PrepareIn) -> dict:
    """Calculate and store a package (idempotent on the key; the same content returns the existing package)."""
    t, u = _who(request)
    return await _run(service.prepare, t, u, _d(body))


@router.get(f"{P}/jobs/{{job_id}}")
async def get_job(request: Request, job_id: str) -> dict:
    """Preparation runs synchronously (bounded by one organisation's ledger): a job is its package."""
    t, u = _who(request)
    b = await _run(service.get, t, u, job_id)
    return {
        "job_id": job_id,
        "status": "COMPLETED",
        "baseline_id": b["baseline_id"],
        "result_status": b["status"],
    }


@router.get(f"{P}/projects/{{project_id}}/activity")
async def get_activity(request: Request, project_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.project_activity, t, u, project_id)


@router.post(f"{P}/agents/prompt-drafts", status_code=201)
async def post_prompt_drafts(request: Request, body: DraftIn) -> dict:
    """Create the six Step 05 prompts as draft revisions in the prompt library (administrators only)."""
    t, u = _who(request)
    service.require_enabled()
    return await _run(agent.draft_prompts, t, u, body.reason)


@router.get(f"{P}/latest")
async def get_latest(request: Request) -> dict:
    """The organisation's newest accepted package, else the newest candidate, if the reader may see it (widget
    inspector); ``baseline_id`` is null otherwise — calm, no existence disclosure."""
    t, u = _who(request)
    return await _run(service.latest_for_reader, t, u)


@router.get(f"{P}/{{baseline_id}}")
async def get_baseline(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.get, t, u, baseline_id)


@router.get(f"{P}/{{baseline_id}}/metrics")
async def get_metrics(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.part, t, u, baseline_id, "metrics")


@router.get(f"{P}/{{baseline_id}}/diagnostics")
async def get_diagnostics(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.part, t, u, baseline_id, "diagnostics")


@router.get(f"{P}/{{baseline_id}}/controls")
async def get_controls(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.part, t, u, baseline_id, "controls")


@router.get(f"{P}/{{baseline_id}}/lineage")
async def get_lineage(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.part, t, u, baseline_id, "lineage")


@router.get(f"{P}/{{baseline_id}}/usage")
async def get_usage(request: Request, baseline_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.usage, t, u, baseline_id)


@router.get(f"{P}/{{baseline_id}}/reference")
async def get_reference(request: Request, baseline_id: str) -> dict:
    """The typed BaselineReference for Target Processing (accepted packages only)."""
    t, u = _who(request)
    return await _run(service.reference, t, u, baseline_id)


@router.get(f"{P}/{{baseline_id}}/diff/{{other_id}}")
async def get_diff(request: Request, baseline_id: str, other_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.diff, t, u, baseline_id, other_id)


@router.post(f"{P}/{{baseline_id}}/submit-review", status_code=201)
async def post_submit(request: Request, baseline_id: str, body: SubmitIn) -> dict:
    """Hand the exact package to a Financial Controller as a Work task."""
    t, u = _who(request)
    return await _run(service.submit_review, t, u, baseline_id, _d(body))


@router.post(f"{P}/{{baseline_id}}/request-recheck", status_code=201)
async def post_recheck(request: Request, baseline_id: str) -> dict:
    """Re-run the controls against the current source (a new run; earlier evidence kept)."""
    t, u = _who(request)
    return await _run(service.recheck, t, u, baseline_id)


@router.post(f"{P}/{{baseline_id}}/certification", status_code=201)
async def post_certification(
    request: Request, baseline_id: str, body: CertifyIn
) -> dict:
    """The Financial Controller certifies the package's closed actuals, or sends it back."""
    t, u = _who(request)
    return await _run(service.certify, t, u, baseline_id, _d(body))


@router.post(f"{P}/{{baseline_id}}/decision", status_code=201)
async def post_decision(request: Request, baseline_id: str, body: DecisionIn) -> dict:
    """The Head of FP&A accepts a certified package for targets, sends it back or rejects it."""
    t, u = _who(request)
    return await _run(service.decide, t, u, baseline_id, _d(body))
