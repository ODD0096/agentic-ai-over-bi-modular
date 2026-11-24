"""Typed agent results (Step 03 §5.3-§5.4) and the one status mapping (S03-A3-14: no second state machine).

``AgentResult`` is the common wrapper; each logical agent has a typed output schema (the decision preparer and the
workflow reviewer keep the Work schemas they already have: ``PackageOut`` and ``ReviewOut``). ``STATUS_MAP`` says
how an agent status reads in the Harness Gateway's ``CapabilityResult.status`` and in Work's run and package states;
nothing stores ``AgentResult.status`` as a state of its own.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AgentStatus = Literal[
    "SUCCEEDED", "NEEDS_DATA", "NEEDS_HUMAN", "BLOCKED", "FAILED", "STALE"
]

#: agent status -> (harness CapabilityResult.status, Work agent_work_run.run_state, Work decision_package.status)
STATUS_MAP: dict[str, dict[str, str]] = {
    "SUCCEEDED": {
        "harness": "completed",
        "work_run": "READY_FOR_REVIEW",
        "work_package": "VERIFIED",
    },
    "NEEDS_DATA": {
        "harness": "completed",
        "work_run": "READY_FOR_REVIEW",
        "work_package": "INSUFFICIENT_EVIDENCE",
    },
    "NEEDS_HUMAN": {
        "harness": "needs_approval",
        "work_run": "READY_FOR_REVIEW",
        "work_package": "PARTIALLY_VERIFIED",
    },
    "BLOCKED": {
        "harness": "blocked",
        "work_run": "FAILED",
        "work_package": "INSUFFICIENT_EVIDENCE",
    },
    "FAILED": {
        "harness": "failed",
        "work_run": "FAILED",
        "work_package": "INSUFFICIENT_EVIDENCE",
    },
    "STALE": {
        "harness": "failed",
        "work_run": "READY_FOR_REVIEW",
        "work_package": "STALE",
    },
}
#: the reverse reading of a harness status (denied / not_available / not_configured / timeout are never a success)
FROM_HARNESS: dict[str, str] = {
    "completed": "SUCCEEDED",
    "failed": "FAILED",
    "denied": "BLOCKED",
    "needs_approval": "NEEDS_HUMAN",
    "blocked": "BLOCKED",
    "not_available": "BLOCKED",
    "not_configured": "BLOCKED",
    "timeout": "FAILED",
}

ClaimLabel = Literal[
    "VERIFIED",
    "VERIFIED_CALCULATION",
    "SUPPORTED_OBSERVATION",
    "HYPOTHESIS",
    "MISSING_EVIDENCE",
    "UNSUPPORTED",
    "REJECTED",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgentResult(_Strict):
    status: AgentStatus
    agent_revision_id: str | None = None
    prompt_bundle_hash: str | None = None
    output_schema: str
    result_ref: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    artifact_refs: list[str] = Field(default_factory=list)
    source_snapshot_refs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    recommended_next_action: str | None = None


class Claim(_Strict):
    id: str
    statement: str
    evidence: list[str] = Field(default_factory=list)
    period: str | None = None  # YYYY-MM the figure is for
    value_class: Literal[
        "actual", "budget", "forecast", "scenario", "calculation", "hypothesis", "other"
    ] = "other"
    unit: str | None = None
    currency: str | None = None
    label: ClaimLabel | None = (
        None  # what the agent called it; the guards decide what it is
    )


class BaselineFinding(_Strict):
    summary: str
    period: str | None = None
    cutoff: str | None = None
    metric_refs: list[str] = Field(default_factory=list)
    comparison_refs: list[str] = Field(default_factory=list)
    verified_movements: list[Claim] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class DiagnosticsResult(_Strict):
    case_ref: str | None = None
    materiality: str | None = None
    computed_contributions: list[Claim] = Field(default_factory=list)
    hypotheses: list[Claim] = Field(default_factory=list)
    confidence_qualifier: str | None = None
    missing_evidence: list[str] = Field(default_factory=list)
    owner_proposals: list[str] = Field(default_factory=list)


class TargetOption(_Strict):
    name: str
    amounts: list[Claim] = Field(default_factory=list)
    driver_assumption_refs: list[str] = Field(default_factory=list)


class TargetAdvice(_Strict):
    baseline_ref: str | None = None
    target_options: list[TargetOption] = Field(default_factory=list)
    driver_assumption_refs: list[str] = Field(default_factory=list)
    requested_engine_runs: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)


class ScenarioChallenge(_Strict):
    scenario_run_refs: list[str] = Field(default_factory=list)
    tradeoffs: list[Claim] = Field(default_factory=list)
    feasibility_check_refs: list[str] = Field(default_factory=list)
    counterarguments: list[str] = Field(default_factory=list)
    recommendation_or_abstain: str | None = None


class OptimizationAdvice(_Strict):
    """Decision Optimization Advisor (spec 02 §10.3): every figure is a claim citing a verified engine result."""

    problem_ref: str
    baseline_ref: str
    verified_facts: list[Claim] = Field(default_factory=list)
    candidate_refs: list[str] = Field(default_factory=list)
    comparative_impacts: list[Claim] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommendation_or_null: str | None = None
    required_human_actions: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)


class WidgetDraft(_Strict):
    existing_widget_ref: str | None = None
    draft_widget_definition_ref: str | None = None
    metric_refs: list[str] = Field(default_factory=list)
    visualization: str | None = None
    scope: dict[str, Any] = Field(default_factory=dict)
    validation_gaps: list[str] = Field(default_factory=list)


class QualityFinding(_Strict):
    exception_ref: str
    source_refs: list[str] = Field(default_factory=list)
    likely_causes: list[Claim] = Field(default_factory=list)
    proposed_remediation: str = ""
    reviewer_role: str = ""
    risk: str = ""


class ProjectNarrative(_Strict):
    project_ref: str
    ordered_event_refs: list[str] = Field(default_factory=list)
    decision_refs: list[str] = Field(default_factory=list)
    published_artifact_refs: list[str] = Field(default_factory=list)
    open_gaps: list[str] = Field(default_factory=list)


class CoordinatorResult(_Strict):
    intent: str
    capability_choices: list[str] = Field(default_factory=list)
    fact_refs: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    proposed_actions: list[str] = Field(default_factory=list)
    status: AgentStatus = "SUCCEEDED"


def output_schemas() -> dict[str, type[BaseModel]]:
    """Schema id (the catalog's ``output_schema``, before any note) -> the model that validates it."""
    from auto_ontology.server.work.gate_review import ReviewOut  # noqa: PLC0415
    from auto_ontology.server.work.prework import PackageOut  # noqa: PLC0415

    return {
        "ff.sidekick.CoordinatorResult.v1": CoordinatorResult,
        "ff.fpa.BaselineFinding.v1": BaselineFinding,
        "ff.fpa.DiagnosticsResult.v1": DiagnosticsResult,
        "ff.fpa.TargetAdvice.v1": TargetAdvice,
        "ff.fpa.ScenarioChallenge.v1": ScenarioChallenge,
        "ff.fpa.OptimizationAdvice.v1": OptimizationAdvice,
        "ff.work.DecisionPackage.v1": PackageOut,
        "ff.work.ReviewOut.v1": ReviewOut,
        "ff.widget.WidgetDraft.v1": WidgetDraft,
        "ff.data.QualityFinding.v1": QualityFinding,
        "ff.audit.ProjectNarrative.v1": ProjectNarrative,
    }


def schema_for(schema_id: str) -> type[BaseModel] | None:
    return output_schemas().get(schema_id.split(" ")[0])
