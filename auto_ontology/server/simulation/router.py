"""``/api/simulation/v1`` — the Scenario Simulation façade (spec 01 §8.2).

Mounted with the organisation scope dependency (401 without a signed identity, 403 without an organisation). The body
never carries authority: models forbid extra fields, so a ``tenant_id``, ``roles``, ``is_approved``, ``official``,
an engine override or SQL in a body is a 422; the organisation and the person come from the signed request. Errors
are typed (``detail.code``); a calculation that cannot be made is never a 200 with a zero.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.fpa import data

from . import agent, baseline, drivers, flags, service

router = APIRouter()
P = "/simulation/v1"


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


class Adjustment(_In):
    driver_ref: str
    entity_id: str | None = None
    period_from: str
    period_to: str | None = None
    method: str
    value: float | None = None
    unit: str | None = None
    profile: dict[str, Any] | None = None
    reason: str = ""


class BaselineIn(_In):
    plan_id: str
    fiscal_year: int = Field(2027, ge=2000, le=2100)
    project_id: str | None = None


class ScenarioIn(_In):
    project_id: str | None = None
    baseline_id: str
    display_name: str
    scenario_kind: str
    assumptions: list[Adjustment] = Field(default_factory=list, max_length=40)
    rationale: str
    expected_baseline_hash: str | None = None
    idempotency_key: str


class RevisionIn(_In):
    assumptions: list[Adjustment] | None = Field(None, max_length=40)
    rationale: str
    expected_revision: int
    baseline_id: str | None = None
    confirm_rebase: bool = False
    expected_baseline_hash: str | None = None
    idempotency_key: str


class PreviewIn(_In):
    baseline_id: str | None = None
    revision: int | None = None
    assumptions: list[Adjustment] = Field(default_factory=list, max_length=40)


class RunIn(_In):
    revision: int | None = None
    mode: str = "WHAT_IF"
    idempotency_key: str


class Item(_In):
    scenario_id: str
    revision: int | None = None


class CompareIn(_In):
    items: list[Item] = Field(max_length=service.MAX_COMPARE)
    baseline_id: str | None = None
    entity_id: str | None = None


class SensitivityIn(_In):
    scenario_id: str | None = None
    revision: int | None = None
    baseline_id: str | None = None
    kind: str = "ONE_WAY"
    driver_refs: list[str] | None = None
    pct: float | None = None
    kpis: list[str] | None = None
    period_from: str | None = None
    window: str | None = None
    driver_1: str | None = None
    driver_2: str | None = None
    steps_1: list[float] | None = None
    steps_2: list[float] | None = None
    mode: str | None = None
    kpi: str | None = None
    idempotency_key: str


class Shock(_In):
    name: str
    adjustments: list[Adjustment] = Field(max_length=20)


class StressIn(_In):
    scenario_id: str | None = None
    revision: int | None = None
    baseline_id: str | None = None
    shocks: list[Shock] = Field(max_length=8)
    window: str | None = None
    idempotency_key: str


class MonteCarloIn(_In):
    scenario_id: str | None = None
    revision: int | None = None
    baseline_id: str | None = None
    distributions: dict[str, dict[str, Any]]
    correlation: Any = None
    iterations: int
    seed: int | None = None
    kpis: list[str] | None = None
    window: str | None = None
    idempotency_key: str


class RebaseIn(_In):
    baseline_id: str
    revision: int | None = None


class SelectIn(_In):
    project_id: str
    revision: int | None = None
    run_id: str
    rationale: str
    target_proposal_ref: str | None = None
    idempotency_key: str


class ChallengeIn(_In):
    items: list[Item] = Field(max_length=service.MAX_COMPARE)
    baseline_id: str | None = None


class DraftIn(_In):
    reason: str = ""


# ----------------------------------------------------------------------------------------------- state, baselines


@router.get(f"{P}/state")
async def get_state(request: Request) -> dict:
    """Whether the simulation façade is on (the rollback switch)."""
    _who(request)
    return flags.state()


@router.get(f"{P}/baselines/candidates")
async def get_candidates(request: Request) -> dict:
    """The forecast/outlook versions a baseline can be built from; none is chosen by default."""
    t, u = _who(request)
    s = await run_in_threadpool(service.scope, t, u)
    return await _run(baseline.candidates, t, s)


@router.get(f"{P}/baselines")
async def get_baselines(request: Request) -> dict:
    """The organisation's frozen baselines, newest first (metadata only)."""
    t, u = _who(request)
    await run_in_threadpool(service.scope, t, u)
    return {"baselines": await _run(baseline.recent, t)}


@router.post(f"{P}/baselines")
async def post_baseline(request: Request, body: BaselineIn) -> dict:
    """Resolve and freeze a baseline from an explicitly chosen version (idempotent on content)."""
    t, u = _who(request)
    s = await run_in_threadpool(service.scope, t, u, "fpa:scenario:preview")
    if body.project_id:
        await run_in_threadpool(service._project_visible, t, u, body.project_id)  # noqa: SLF001
    return await _run(
        baseline.resolve, t, s, body.plan_id, body.fiscal_year, body.project_id
    )


@router.get(f"{P}/baselines/{{baseline_id}}")
async def get_baseline(request: Request, baseline_id: str) -> dict:
    """A frozen baseline with its coverage, status, limitations and whether its sources changed since."""
    t, u = _who(request)
    await run_in_threadpool(service.scope, t, u)

    def go() -> dict:
        row = baseline.get_row(t, baseline_id)
        return {
            **baseline.get(t, baseline_id),
            "staleness": service.baseline_stale(t, row),
        }

    return await _run(go)


@router.get(f"{P}/catalog/drivers")
async def get_drivers(request: Request, baseline_id: str) -> dict:
    """Every register driver and engine field with its binding (BOUND / UNBOUND), unit, range and effect path."""
    t, u = _who(request)

    def go() -> dict:
        s = service.scope(t, u)
        allowed = service.allowed_entities(t, s)
        row = baseline.get_row(t, baseline_id)
        inp = baseline.frozen_input(row) if row["status"] != "BLOCKED" else None
        cat = drivers.catalog(t, s, inp, allowed, service._ccy(t))  # noqa: SLF001
        return {
            "baseline_id": baseline_id,
            "drivers": cat,
            "bound": sum(d["binding_status"] == "BOUND" for d in cat),
            "unbound": sum(d["binding_status"] == "UNBOUND" for d in cat),
        }

    return await _run(go)


# ----------------------------------------------------------------------------------------------- scenarios


@router.get(f"{P}/scenarios")
async def get_scenarios(
    request: Request, project_id: str | None = None, baseline_id: str | None = None
) -> dict:
    t, u = _who(request)
    return await _run(service.list_scenarios, t, u, project_id, baseline_id)


@router.post(f"{P}/scenarios", status_code=201)
async def post_scenario(request: Request, body: ScenarioIn) -> dict:
    t, u = _who(request)
    return await _run(service.create_scenario, t, u, _d(body))


@router.post(f"{P}/scenarios/compare")
async def post_compare(request: Request, body: CompareIn) -> dict:
    t, u = _who(request)
    return await _run(service.compare, t, u, _d(body))


@router.post(f"{P}/scenarios/{{scenario_id}}/revisions", status_code=201)
async def post_revision(request: Request, scenario_id: str, body: RevisionIn) -> dict:
    t, u = _who(request)
    d = _d(body)
    if body.assumptions is None:
        d.pop("assumptions", None)
    return await _run(service.create_revision, t, u, scenario_id, d)


@router.post(f"{P}/scenarios/{{scenario_id}}/preview")
async def post_scenario_preview(
    request: Request, scenario_id: str, body: PreviewIn
) -> dict:
    t, u = _who(request)
    return await _run(service.preview, t, u, {**_d(body), "scenario_id": scenario_id})


@router.post(f"{P}/preview")
async def post_preview(request: Request, body: PreviewIn) -> dict:
    """A what-if on a baseline without a scenario (nothing stored)."""
    t, u = _who(request)
    return await _run(service.preview, t, u, _d(body))


@router.post(f"{P}/scenarios/{{scenario_id}}/runs", status_code=201)
async def post_run(request: Request, scenario_id: str, body: RunIn) -> dict:
    t, u = _who(request)
    return await _run(service.record_run, t, u, scenario_id, _d(body))


@router.post(f"{P}/scenarios/{{scenario_id}}/rebase-preview")
async def post_rebase_preview(
    request: Request, scenario_id: str, body: RebaseIn
) -> dict:
    t, u = _who(request)
    return await _run(service.rebase_preview, t, u, scenario_id, _d(body))


@router.post(f"{P}/scenarios/{{scenario_id}}/select-for-target", status_code=201)
async def post_select(request: Request, scenario_id: str, body: SelectIn) -> dict:
    """Mark a draft scenario revision as the candidate behind a target proposal (no approval)."""
    t, u = _who(request)
    return await _run(service.select_for_target, t, u, scenario_id, _d(body))


# ----------------------------------------------------------------------------------------------- runs and analyses


@router.get(f"{P}/runs/{{run_id}}")
async def get_run(request: Request, run_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.get_run, t, u, run_id)


@router.get(f"{P}/runs/{{run_id}}/evidence")
async def get_run_evidence(request: Request, run_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.run_evidence, t, u, run_id)


@router.post(f"{P}/sensitivity", status_code=201)
async def post_sensitivity(request: Request, body: SensitivityIn) -> dict:
    t, u = _who(request)
    return await _run(service.sensitivity, t, u, _d(body))


@router.post(f"{P}/stress", status_code=201)
async def post_stress(request: Request, body: StressIn) -> dict:
    t, u = _who(request)
    return await _run(service.stress, t, u, _d(body))


@router.post(f"{P}/monte-carlo", status_code=201)
async def post_monte_carlo(request: Request, body: MonteCarloIn) -> dict:
    """A seeded, bounded, synchronous Monte Carlo run (quotas: Admin cap, runtime budget, one per organisation)."""
    t, u = _who(request)
    return await _run(service.monte_carlo, t, u, _d(body))


@router.get(f"{P}/projects/{{project_id}}/activity")
async def get_activity(request: Request, project_id: str) -> dict:
    t, u = _who(request)
    return await _run(service.project_activity, t, u, project_id)


# ----------------------------------------------------------------------------------------------- agent


@router.post(f"{P}/challenge")
async def post_challenge(request: Request, body: ChallengeIn) -> dict:
    """The deterministic challenge pack: engine figures as evidence, rule findings, guard-checked claims, no LLM."""
    t, u = _who(request)
    return await _run(agent.challenge, t, u, _d(body))


@router.post(f"{P}/agents/scenario-challenger/prompt-draft", status_code=201)
async def post_prompt_draft(request: Request, body: DraftIn) -> dict:
    """Create the spec's Scenario Challenger prompt as a draft revision in the prompt library (administrators)."""
    t, u = _who(request)
    service.require_enabled()
    return await _run(agent.draft_prompt, t, u, body.reason)
