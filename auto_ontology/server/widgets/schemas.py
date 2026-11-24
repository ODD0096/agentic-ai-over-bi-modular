"""The widget contract (Step 02 §4; docs/widgets/WIDGET_REGISTRY_CONTRACT.md): definitions, revisions, instances,
placements and results as Pydantic models.

Every model forbids unknown keys, so a definition cannot smuggle SQL, HTML, a script, a prompt or a module path in a
field the contract does not name; ``validators.py`` checks the values on top (allowlisted providers, registered
metrics, declared filters only).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

LOGICAL_ID = r"^[A-Z][A-Z0-9]{1,7}-[0-9]{2,3}$"
IDEMPOTENCY = r"^[A-Za-z0-9_.:-]{8,80}$"

Category = Literal[
    "financial_kpi",
    "performance",
    "planning",
    "ai_insight",
    "financial_model",
    "control_evidence",
]
ProviderKind = Literal[
    "registered_metric",
    "finance_view",
    "forecast_run",
    "approved_query",
    "derived_server_result",
    "contract_only",
]
RenderKind = Literal[
    "kpi",
    "line",
    "bar",
    "columns",
    "donut",
    "waterfall",
    "table",
    "stacked",
    "heatmap",
    "forecast",
    "insight",
    "evidence",
    "comparison",
]
Lifecycle = Literal["draft", "validated", "published", "superseded", "retired"]
DataStatus = Literal[
    "READY", "QUALIFIED", "NOT_READY", "STALE", "ERROR", "ACCESS_DENIED", "EMPTY"
]
ValueClass = Literal[
    "ACTUAL",
    "APPROVED_BUDGET",
    "APPROVED_TARGET",  # a target set approved at G1 (Step 06): never an approved budget
    "OFFICIAL_FORECAST",
    "DRAFT",
    "SIMULATION",
    "CALCULATED",
    "AI_EXPLANATION",
]
PlacementKind = Literal["dashboard", "project_reference", "task_evidence", "home"]
Visibility = Literal["private", "shared", "organization"]
SourcePolicy = Literal["latest_authorized", "pin_versions"]
Density = Literal["compact", "expanded", "embedded"]
HostKind = Literal["user_dashboard", "project_artifact", "task_evidence"]

#: the only filter names a definition may declare (a closed vocabulary: §4.2 dimensions/filter_schema)
FILTER_FIELDS = (
    "view",
    "kpi",
    "entity",
    "unit",
    "period",
    "comparison",
    "currency",
    "version",
    "metrics",
    "forecast_spec_id",
)

ConfigValue = str | int | list[str]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProviderRef(_M):
    kind: ProviderKind
    ref: str = Field(min_length=3, max_length=80, pattern=r"^[a-z][a-z0-9_.]*$")


class Visualization(_M):
    kind: RenderKind
    variants: list[Density] = Field(
        default_factory=lambda: ["compact", "expanded", "embedded"]
    )
    options: dict[str, str | int | bool | list[str]] = Field(default_factory=dict)


class MetricRef(_M):
    metric_id: str = Field(min_length=2, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    version: int | None = Field(None, ge=1)


class DataProductRef(_M):
    product_id: str = Field(min_length=3, max_length=80, pattern=r"^[a-z][a-z0-9_.]*$")
    status_policy: Literal["any_validated", "certified_only"] = "any_validated"


class FilterField(_M):
    # "prediction": one of the organisation's approved forecasts, its choices served by the API (scope-options), so the
    # definition does not change when a forecast is approved or withdrawn (owner, 19 Nov 2026: one forecast widget,
    # the prediction as its variable)
    type: Literal["enum", "scope_entity", "scope_unit", "period", "int", "prediction"]
    label: str = Field(min_length=1, max_length=60)
    values: list[str] | None = None
    default: str | int | None = None
    required: bool = False


class CurrencyPolicy(_M):
    basis: Literal["reporting", "functional", "none"] = "reporting"
    scale: Literal["units", "thousands", "millions"] = "units"
    rounding: int = Field(2, ge=0, le=6)


class StatusPolicy(_M):
    value_classes: list[ValueClass] = Field(min_length=1)


class Inspector(_M):
    id: str = Field(min_length=3, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    tabs: list[str] = Field(default_factory=list, max_length=6)


class PermissionPolicy(_M):
    require: list[str] = Field(default_factory=list, max_length=6)
    hr_restricted: bool = False
    enforce_on_server: Literal[True] = True


class CachePolicy(_M):
    ttl_s: int = Field(120, ge=0, le=900)


class WidgetDefinition(_M):
    """The content of one immutable revision (§4.2)."""

    logical_id: str = Field(pattern=LOGICAL_ID)
    display_name: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=3, max_length=400)
    business_question: str = Field(min_length=3, max_length=200)
    category: Category
    module_namespace: Literal["finance", "shared"] = "finance"
    requires_module: str | None = Field(None, max_length=60)
    provider: ProviderRef
    visualization: Visualization
    required_metric_refs: list[MetricRef] = Field(default_factory=list, max_length=20)
    required_data_product_refs: list[DataProductRef] = Field(
        default_factory=list, max_length=10
    )
    dimensions: list[str] = Field(default_factory=list, max_length=10)
    filter_schema: dict[str, FilterField] = Field(default_factory=dict)
    time_basis: Literal["flow", "snapshot", "mixed", "none"] = "flow"
    currency_policy: CurrencyPolicy = Field(default_factory=CurrencyPolicy)
    status_policy: StatusPolicy
    inspector_contract: Inspector
    allowed_placements: list[PlacementKind] = Field(
        default_factory=lambda: ["dashboard"], min_length=1
    )
    permission_policy: PermissionPolicy = Field(default_factory=PermissionPolicy)
    owner: str = Field("FP&A", min_length=2, max_length=80)
    ai_label_policy: Literal["deterministic", "ml_model", "llm_explanation"] = (
        "deterministic"
    )
    refresh_dependencies: list[str] = Field(default_factory=list, max_length=10)
    max_runtime_ms: int = Field(20000, ge=100, le=30000)
    max_rows: int = Field(500, ge=1, le=5000)
    cache_policy: CachePolicy = Field(default_factory=CachePolicy)
    deprecation_aliases: list[str] = Field(default_factory=list, max_length=60)
    tags: list[str] = Field(default_factory=list, max_length=12)
    synonyms: list[str] = Field(default_factory=list, max_length=20)
    release: str = Field("", max_length=80)

    @field_validator("filter_schema")
    @classmethod
    def _known_filters(cls, v: dict[str, FilterField]) -> dict[str, FilterField]:
        bad = [k for k in v if k not in FILTER_FIELDS]
        if bad:
            raise ValueError(
                f"unknown filter(s) {bad}; allowed: {', '.join(FILTER_FIELDS)}"
            )
        return v


class ShippedTemplate(_M):
    """A canonical definition shipped in code (templates/canonical.yaml) with its honest initial lifecycle."""

    lifecycle: Literal["draft", "validated", "published"]
    definition: WidgetDefinition


class ReservedEntry(_M):
    """A reserved catalog entry (§5.2): a manifest line, never resolvable to a result."""

    logical_id: str = Field(pattern=LOGICAL_ID)
    display_name: str
    first_process: str
    reuse: list[str] = Field(default_factory=list)
    note: str = ""


# ----------------------------------------------------------------------------------------------- results


class SeriesClass(_M):
    name: str
    value_class: ValueClass | None


class ControlStatus(_M):
    state: Literal["PASS", "WARN", "FAIL", "NOT_RUN"] = "NOT_RUN"
    findings: list[dict[str, Any]] = Field(default_factory=list)


class WidgetResult(BaseModel):
    """One server-evaluated, scoped result (§4.4). ``rows`` follow the renderer's tile contract; a result that is not
    READY/QUALIFIED has no rows and says why (``reason``), never a zero."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    instance_id: str | None = None
    logical_id: str
    resolved_definition_revision: int
    definition_hash: str
    resolved_scope: dict[str, Any]
    config: dict[str, Any]
    as_of: str | None = None
    actuals_cutoff: str | None = None
    currency: str | None = None
    amount_scale: str = "units"
    time_basis: str = "flow"
    data_product_versions: dict[str, Any] = Field(default_factory=dict)
    metric_versions: dict[str, int] = Field(default_factory=dict)
    forecast_run_ref: str | None = None
    plan_artifact_ref: str | None = None
    engine_version: str | None = None
    result_hash: str = ""
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    control_status: ControlStatus = Field(default_factory=ControlStatus)
    data_status: DataStatus
    value_class: ValueClass | None = None
    series: list[SeriesClass] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    render: dict[str, Any] = Field(default_factory=dict)
    title: str = ""
    subtitle: str | None = None
    reason: str | None = None
    limitations: list[str] = Field(default_factory=list)
    provenance_tier: str | None = None
    refreshed_at: str
    served_from_cache: bool = False
    lifecycle: str | None = None


# ----------------------------------------------------------------------------------------------- API input

ConfigIn = dict[str, ConfigValue]


class DefinitionDraftIn(_M):
    definition: WidgetDefinition
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class AiDraftIn(_M):
    """WL-09: a draft proposed by an agent (Widget Composer, Step 03) — stored as a draft, never published by it."""

    definition: WidgetDefinition
    agent_id: str = Field(min_length=3, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class ValidateIn(_M):
    revision: int = Field(ge=1)


class PublishIn(_M):
    revision: int = Field(ge=1)
    expected_hash: str = Field(min_length=64, max_length=64)
    reason: str = Field(min_length=5, max_length=500)
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class RetireIn(_M):
    reason: str = Field(min_length=5, max_length=500)
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class RollbackIn(_M):
    to_revision: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=500)
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class PreviewIn(_M):
    logical_id: str = Field(pattern=LOGICAL_ID)
    revision: int | None = Field(None, ge=1)
    config: ConfigIn = Field(default_factory=dict, max_length=12)


class InstanceIn(_M):
    logical_id: str = Field(pattern=LOGICAL_ID)
    revision: int | None = Field(None, ge=1)
    config: ConfigIn = Field(default_factory=dict, max_length=12)
    title: str | None = Field(None, max_length=120)
    source_policy: SourcePolicy = "latest_authorized"
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class InstancePatch(_M):
    expected_version: int = Field(ge=1)
    config: ConfigIn | None = Field(None, max_length=12)
    title: str | None = Field(None, max_length=120)
    source_policy: SourcePolicy | None = None


class ShareIn(_M):
    recipient_user_id: str = Field(min_length=1, max_length=120)


class Layout(_M):
    x: int = Field(ge=0, le=11)
    y: int = Field(ge=0, le=500)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=12)


class PlacementIn(_M):
    instance_id: str = Field(min_length=8, max_length=64)
    host_kind: Literal["user_dashboard"] = "user_dashboard"
    host_ref: str = Field(min_length=1, max_length=40, pattern=r"^[0-9]+$")
    density: Density = "compact"
    idempotency_key: str = Field(pattern=IDEMPOTENCY)


class PlacementPatch(_M):
    expected_version: int = Field(ge=1)
    layout: Layout | None = None
    density: Density | None = None


class LegacyImportIn(_M):
    apply: bool = False
    idempotency_key: str | None = Field(None, pattern=IDEMPOTENCY)
