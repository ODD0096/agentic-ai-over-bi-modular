"""Typed, versioned FP&A settings of one organisation (spec v2.0 J2-J3; ADR-FPA-010).

The module's numeric thresholds in Admin → Modules stay as they are; the FP&A governance policy is a typed object
here, validated on the server, stored as append-only versions with the person, the reason and a hash. A change never
rewrites an earlier version: workspaces and reviews keep the version they ran under.

The defaults are the spec's proposed defaults (J2 sample) — policy settings, not facts about a company. Values that
are facts about a company (minimum cash, facility limits, tax rate) come from its own plan fixture or its
administrator; when nobody set them they stay ``None`` and the screens say "Needs setup".
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from . import store

SCHEMA_VERSION = "fpa-admin-v1"
Capability = Literal["planning", "budget_control", "actuals_variance", "peer_benchmarking", "scenarios_advanced",
                     "workforce", "forecast_widget"]


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class General(_S):
    enabled_capabilities: list[Capability] = Field(default_factory=lambda: ["planning", "budget_control",
                                                                            "actuals_variance", "peer_benchmarking",
                                                                            "workforce", "forecast_widget"])
    dashboard_order: list[Literal["planning", "budget_control", "actuals_variance", "peer_benchmarking"]] = Field(
        default_factory=lambda: ["planning", "budget_control", "actuals_variance", "peer_benchmarking"])
    sector_template: str | None = None
    time_zone: str = "UTC"
    base_currency: str | None = None
    display_scale: Literal["units", "thousands", "millions"] | None = None
    fx_translation_policy: Literal["closing_rate", "average_rate", "pegged"] = "average_rate"
    materiality_pct: float = Field(5.0, ge=0, le=100)
    materiality_abs: float | None = Field(None, ge=0)


class Planning(_S):
    default_horizon_months: int = Field(12, ge=1, le=36)
    closed_periods_immutable: Literal[True] = True  # a hard rule: not configurable off (spec D16)
    spreading_default: Literal["even", "weights", "profile"] = "profile"
    rounding_decimals: int = Field(0, ge=0, le=2)
    submission_deadline_days: int = Field(10, ge=1, le=90)
    allow_owner_edit_after_submit: bool = False
    # TS-P0-02: balance-sheet lines an entity does not have (entity id -> lines); every other line must be in the
    # opening balance sheet, a source row of 0 being a real zero. A missing line stops the plan instead of reading 0.
    opening_not_applicable: dict[str, list[str]] = Field(default_factory=dict)


class Forecasting(_S):
    allowed_engines: list[str] = Field(default_factory=lambda: ["statsforecast"])
    require_baseline_comparison: bool = True
    min_backtest_windows: int = Field(3, ge=1, le=24)
    band_levels: list[int] = Field(default_factory=lambda: [80, 95])
    stale_run_days: int = Field(45, ge=1, le=365)
    widget_placements: list[Literal["forecasts", "home", "dashboards", "planning.forecast", "cockpit",
                                    "workspace.forecast_cycle"]] = Field(
        default_factory=lambda: ["forecasts", "planning.forecast", "workspace.forecast_cycle"])


class Scenarios(_S):
    presets: list[str] = Field(default_factory=lambda: ["Base", "Upside", "Downside"])
    max_monte_carlo_iterations: int = Field(5000, ge=100, le=20000)
    default_seed: int = 20261112
    allowed_distributions: list[Literal["normal", "triangular", "uniform"]] = Field(
        default_factory=lambda: ["normal", "triangular", "uniform"])
    sensitivity_pct: float = Field(10.0, gt=0, le=50)
    optimisation_time_limit_s: float = Field(10.0, gt=0, le=120)


class Treasury(_S):
    minimum_cash: float | None = Field(None, ge=0)
    facility_limit: float | None = Field(None, ge=0)
    facility_rate_pct: float | None = Field(None, ge=0, le=100)
    debt_rate_pct: float | None = Field(None, ge=0, le=100)
    tax_rate_pct: float | None = Field(None, ge=0, le=100)
    depreciation_rate_annual_pct: float | None = Field(None, ge=0, le=100)
    max_net_debt_to_ebitda: float | None = Field(None, gt=0)
    dividend_entity_id: str | None = None
    dividend_schedule: dict[str, float] = Field(default_factory=dict)  # month (YYYY-MM) -> amount, a company fact
    # a group cash pool: the treasury entity holds the group's minimum cash and the facility; the others sweep to it
    cash_pool_entity_id: str | None = None
    cash_pool_asset_account: str | None = None  # the account of receivables from / to the pool
    cash_pool_liability_account: str | None = None
    auto_repay_facility: bool = True
    pr_reserves_budget: bool = True
    transfer_approval_threshold: float | None = Field(None, ge=0)
    near_exhausted_pct: float = Field(90.0, gt=0, le=100)


class Workforce(_S):
    hr_detail_role: Literal["hr_partner"] = "hr_partner"
    aggregate_only_for_finance: Literal[True] = True
    bonus_payment_month: int = Field(3, ge=1, le=12)


class Workflow(_S):
    require_postgate_agent_review: Literal[True] = True  # spec D10: mandatory after every gate
    fpa_head_business_override: bool = True
    allow_hard_control_override: Literal[False] = False  # spec H2: never
    require_override_reason: Literal[True] = True
    min_reason_chars: int = Field(15, ge=10, le=500)
    postgate_timeout_policy: Literal["block_and_retry"] = "block_and_retry"
    review_buffer_days: int = Field(1, ge=0, le=10)
    peer_review_template_enabled: bool = True


class PeerBenchmarking(_S):
    enabled: bool = True
    sectors: list[str] = Field(default_factory=list)
    sources: list[Literal["sec_edgar", "esef", "companies_house", "issuer_upload"]] = Field(
        default_factory=lambda: ["sec_edgar"])
    min_valid_peers_for_percentile: int = Field(3, ge=2, le=50)
    allow_unreviewed_data_in_official_benchmark: Literal[False] = False
    allow_metric_comparison_without_definition_match: Literal[False] = False
    filing_freshness_days: int = Field(450, ge=30, le=1000)
    allow_export_of_original_documents: Literal[False] = False


class AiTrust(_S):
    mandatory_citations: Literal[True] = True
    agent_authority: Literal["read_verify_propose"] = "read_verify_propose"
    languages: list[Literal["en", "nl", "ar"]] = Field(default_factory=lambda: ["en"])
    log_minimisation: bool = True


class FPAModuleSettings(_S):
    schema_version: Literal["fpa-admin-v1"] = SCHEMA_VERSION
    general: General = Field(default_factory=General)
    planning: Planning = Field(default_factory=Planning)
    forecasting: Forecasting = Field(default_factory=Forecasting)
    scenarios: Scenarios = Field(default_factory=Scenarios)
    treasury: Treasury = Field(default_factory=Treasury)
    workforce: Workforce = Field(default_factory=Workforce)
    workflow: Workflow = Field(default_factory=Workflow)
    peer_benchmarking: PeerBenchmarking = Field(default_factory=PeerBenchmarking)
    ai_trust: AiTrust = Field(default_factory=AiTrust)

    @model_validator(mode="after")
    def _consistent(self) -> "FPAModuleSettings":
        if "peer_benchmarking" in self.general.dashboard_order and not self.peer_benchmarking.enabled:
            self.general.dashboard_order = [d for d in self.general.dashboard_order if d != "peer_benchmarking"]
        if len(set(self.general.dashboard_order)) != len(self.general.dashboard_order):
            raise ValueError("A dashboard appears twice in the display order.")
        return self


def current(tenant_id: str) -> dict[str, Any]:
    """The organisation's latest settings version (or the defaults, version 0, when none was saved)."""
    r = store.q("SELECT * FROM fpa_settings_version WHERE tenant_id=%s ORDER BY version DESC LIMIT 1",
                (tenant_id,), one=True)
    if not r:
        s = FPAModuleSettings().model_dump()
        return {"version": 0, "settings": s, "hash": store.sha256(s), "changed_by": None, "changed_at": None,
                "reason": "defaults (nothing saved yet)"}
    return {k: r[k] for k in ("version", "settings", "hash", "changed_by", "changed_at", "reason")}


def model(tenant_id: str) -> FPAModuleSettings:
    return FPAModuleSettings.model_validate(current(tenant_id)["settings"])


def history(tenant_id: str) -> list[dict[str, Any]]:
    return store.q("SELECT version, hash, reason, changed_by, changed_at FROM fpa_settings_version WHERE tenant_id=%s "
                   "ORDER BY version DESC", (tenant_id,))


def save(tenant_id: str, actor: str, settings: dict[str, Any], reason: str, expected_version: int) -> dict[str, Any]:
    """A new version, validated against the schema; refused when someone saved in between (expected_version)."""
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "Give a reason of at least 10 characters."})
    try:
        m = FPAModuleSettings.model_validate(settings)
    except ValidationError as e:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "The settings are not valid.",
                                  "errors": [{"loc": ".".join(str(x) for x in er["loc"]), "msg": er["msg"]}
                                             for er in e.errors()]}) from e
    data = m.model_dump()
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"fpa_settings:{tenant_id}",))
        last = cur.execute("SELECT coalesce(max(version), 0) AS v FROM fpa_settings_version WHERE tenant_id=%s",
                           (tenant_id,)).fetchone()["v"]
        if last != expected_version:
            raise HTTPException(409, {"code": "STALE_VERSION",
                                      "message": f"Someone saved version {last} since you opened version "
                                                 f"{expected_version}: reload first."})
        h = store.sha256(data)
        cur.execute("INSERT INTO fpa_settings_version (tenant_id, version, schema_version, settings, hash, reason, "
                    "changed_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (tenant_id, last + 1, SCHEMA_VERSION, store.j(data), h, reason, actor))
        store.event(cur, tenant_id, "fpa_settings_saved", actor_type="human", actor_id=actor,
                    correlation_id=f"fpa-settings:{last + 1}", reason=reason, origin_service="fpa",
                    payload={"version": last + 1, "hash": h, "previous": last})
    return current(tenant_id)


def schema() -> dict[str, Any]:
    """The JSON schema the Admin page renders its form from."""
    return FPAModuleSettings.model_json_schema()
