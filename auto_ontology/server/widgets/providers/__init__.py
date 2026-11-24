"""The allowlisted widget providers (Step 02 §8.4): the only code a widget definition can name.

A definition names a provider by ``provider.ref``; the ref must be a key of :data:`ALLOWED`, whose value is fixed code
in this package. There is no way to put an import path, SQL or a prompt in a definition (§8.4: "never accept
arbitrary SQL, raw Python module paths or unrestricted prompts"). Every provider reads; none writes finance data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from auto_ontology.server import tenancy


@dataclass
class Ctx:
    """What a provider gets: the reader and organisation (from the authenticated context), the exact revision content
    and the validated configuration (defaults applied)."""

    tenant: tenancy.Tenant
    user_id: str
    logical_id: str
    revision: int
    definition: dict[str, Any]
    config: dict[str, Any]


@dataclass
class Output:
    data_status: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    render: dict[str, Any] = field(default_factory=dict)
    title: str = ""
    subtitle: str | None = None
    reason: str | None = None
    value_class: str | None = None
    series: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    as_of: str | None = None
    actuals_cutoff: str | None = None
    currency: str | None = None
    metric_versions: dict[str, int] = field(default_factory=dict)
    data_product_versions: dict[str, Any] = field(default_factory=dict)
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)
    forecast_run_ref: str | None = None
    plan_artifact_ref: str | None = None
    engine_version: str | None = None
    findings: list[dict[str, Any]] = field(default_factory=list)
    control_state: str = "NOT_RUN"
    provenance_tier: str | None = None
    resolved_scope: dict[str, Any] = field(default_factory=dict)


def not_ready(reason: str, **kw: Any) -> Output:
    return Output(data_status="NOT_READY", reason=reason, **kw)


def denied(reason: str = "You do not have access to this widget's data.") -> Output:
    return Output(data_status="ACCESS_DENIED", reason=reason)


@dataclass(frozen=True)
class Provider:
    kind: str
    run: Callable[[Ctx], Output]
    versions: Callable[[Ctx], dict[str, Any]]
    description: str


def _lazy(module: str, fn: str) -> Callable[..., Any]:
    def call(*a: Any, **k: Any) -> Any:
        import importlib  # noqa: PLC0415

        return getattr(
            importlib.import_module(f"auto_ontology.server.widgets.providers.{module}"),
            fn,
        )(*a, **k)

    return call


ALLOWED: dict[str, Provider] = {
    "fpa.kpi": Provider(
        "finance_view",
        _lazy("fpa_legacy", "run_kpi"),
        _lazy("fpa_legacy", "versions"),
        "A headline figure of the FP&A finance views (fpa/tiles.py KPI rows), reconciled with the "
        "metric registry where a registered metric exists",
    ),
    "fpa.trend": Provider(
        "finance_view",
        _lazy("fpa_legacy", "run_trend"),
        _lazy("fpa_legacy", "versions"),
        "Monthly trends of the FP&A finance views; view official_forecast reads approved forecast "
        "runs only (providers/forecast.py)",
    ),
    "fpa.variance": Provider(
        "finance_view",
        _lazy("fpa_legacy", "run_variance"),
        _lazy("fpa_legacy", "versions"),
        "The EBITDA bridge and the open variance cases of the FP&A variance view",
    ),
    "fpa.contribution": Provider(
        "finance_view",
        _lazy("fpa_legacy", "run_contribution"),
        _lazy("fpa_legacy", "versions"),
        "Business-unit EBITDA and available budget of the FP&A finance views",
    ),
    "fpa.scenarios": Provider(
        "finance_view",
        _lazy("fpa_legacy", "run_scenarios"),
        _lazy("fpa_legacy", "versions"),
        "Saved scenarios run on the working forecast (simulations)",
    ),
    "forecast.official": Provider(
        "forecast_run",
        _lazy("forecast", "run"),
        _lazy("forecast", "versions"),
        "Approved (official) forecast runs of Predictive Intelligence with a released "
        "outlook; otherwise NOT_READY",
    ),
    "predict.approved": Provider(
        "forecast_run",
        _lazy("approved_forecast", "run"),
        _lazy("approved_forecast", "versions"),
        "Each prediction's approved forecast (the latest official run of the model in production) as its own "
        "read-only widget FCST-<prediction>; none for a prediction without one",
    ),
    "evidence.metrics": Provider(
        "derived_server_result",
        _lazy("evidence", "run"),
        _lazy("evidence", "versions"),
        "The metric registry's definitions in force with version, owner and source tables",
    ),
    "analysis.diagnostics": Provider(
        "derived_server_result",
        _lazy("contract", "run_diagnostics"),
        _lazy("contract", "versions"),
        "Grounded diagnostics (agent in Step 03): NOT_READY until then",
    ),
    "simulation.drivers": Provider(
        "derived_server_result",
        _lazy("simulation", "run_drivers"),
        _lazy("simulation", "versions"),
        "The Scenario Simulation driver catalog on the latest frozen baseline: unit, range and engine binding "
        "(BOUND / UNBOUND)",
    ),
    "simulation.compare": Provider(
        "derived_server_result",
        _lazy("simulation", "run_compare"),
        _lazy("simulation", "versions"),
        "Scenario revisions compared on one frozen baseline, keyed by id (simulations, never ranked)",
    ),
    "simulation.sensitivity": Provider(
        "derived_server_result",
        _lazy("simulation", "run_sensitivity"),
        _lazy("simulation", "versions"),
        "The latest recorded one-way sensitivity run on the frozen baseline (tornado order)",
    ),
    "optimization.tradeoffs": Provider(
        "derived_server_result",
        _lazy("optimization", "run_tradeoffs"),
        _lazy("optimization", "versions"),
        "No action and the independently verified options of the latest optimization run (spec 02 OPT-01)",
    ),
    "optimization.headroom": Provider(
        "derived_server_result",
        _lazy("optimization", "run_headroom"),
        _lazy("optimization", "versions"),
        "Cash-floor headroom per entity of the selected verified option against no action (OPT-02)",
    ),
    "optimization.mix": Provider(
        "derived_server_result",
        _lazy("optimization", "run_mix"),
        _lazy("optimization", "versions"),
        "Capex deferred and discretionary opex reduced per entity of the selected option (OPT-03)",
    ),
    "optimization.impact": Provider(
        "derived_server_result",
        _lazy("optimization", "run_impact"),
        _lazy("optimization", "versions"),
        "Group P&L, cash and balance-sheet effects of the selected option against no action (OPT-04)",
    ),
    "optimization.evidence": Provider(
        "derived_server_result",
        _lazy("optimization", "run_evidence"),
        _lazy("optimization", "versions"),
        "The independent verification receipt of the selected option, control by control (OPT-05)",
    ),
    "optimization.advisor": Provider(
        "derived_server_result",
        _lazy("optimization", "run_advisor"),
        _lazy("optimization", "versions"),
        "At most three evidenced implications from the deterministic advisor pack (AI-OPT-01; no model runs)",
    ),
    "baseline.kpis": Provider(
        "derived_server_result",
        _lazy("baseline", "run_kpis"),
        _lazy("baseline", "versions"),
        "Headline YTD figures of the latest stored Financial Baseline Package against budget or last year (BASE-01)",
    ),
    "baseline.controls": Provider(
        "derived_server_result",
        _lazy("baseline", "run_controls"),
        _lazy("baseline", "versions"),
        "The deterministic DQ-B controls of the latest Financial Baseline Package (BASE-02)",
    ),
    "baseline.diagnostics": Provider(
        "derived_server_result",
        _lazy("baseline", "run_diagnostics"),
        _lazy("baseline", "versions"),
        "Evidence-first findings of the latest Financial Baseline Package; hypotheses labelled (BASE-03)",
    ),
    "targets.comparison": Provider(
        "derived_server_result",
        _lazy("targets", "run_comparison"),
        _lazy("targets", "versions"),
        "The headline targets of the latest target package (approved at G1, else the latest revision) against "
        "the prior approved budget or prior-year actual; closing cash against the latest closed month (PLAN-01)",
    ),
    "targets.allocation": Provider(
        "derived_server_result",
        _lazy("targets", "run_allocation"),
        _lazy("targets", "versions"),
        "One target of the latest target package allocated to the business units, tying to the group (PLAN-04)",
    ),
    "budget.gap": Provider(
        "derived_server_result",
        _lazy("budget", "run_gap"),
        _lazy("budget", "versions"),
        "Each business unit's latest budget against its approved target; missing and waived units kept apart (PLAN-05)",
    ),
    "budget.vs_target": Provider(
        "derived_server_result",
        _lazy("budget", "run_vs_target"),
        _lazy("budget", "versions"),
        "The calculated budget candidate against the approved targets of the submitted units (PLAN-08)",
    ),
    "budget.phasing": Provider(
        "derived_server_result",
        _lazy("budget", "run_phasing"),
        _lazy("budget", "versions"),
        "The calculated budget candidate's monthly revenue or EBITDA, Jan–Dec (PLAN-09)",
    ),
    "budget.validation": Provider(
        "derived_server_result",
        _lazy("budget", "run_validation"),
        _lazy("budget", "versions"),
        "The G3 calculation run's controls; unverifiable statements are never shown as passed (CTRL-04)",
    ),
    "contract.only": Provider(
        "contract_only",
        _lazy("contract", "run"),
        _lazy("contract", "versions"),
        "Definition only: NOT_READY until its processing step is delivered",
    ),
}


def get(ref: str) -> Provider | None:
    return ALLOWED.get(ref)
