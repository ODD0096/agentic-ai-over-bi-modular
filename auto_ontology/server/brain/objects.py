"""Company Brain · typed business objects (ROADMAP V3.1 M7 B-01).

Every certified fact is served as one of three typed business objects — a ``VarianceResult`` (an accepted WS4 case),
a ``PredictiveForecastRun`` month (an approved, published model forecast) or an ``OfficialOutlook`` line (the released
WS5 Latest Estimate) — built from the shared parts ``KPI``, ``Entity``, ``Period``, ``Approval`` and
``FinancialForecastVersion``. The schemas are strict (no unknown field, exact version, metric, unit and status), so a
consumer — a screen, the Chief of Staff, an agent — reads the same contract everywhere (``GET /brain/schemas``).

The same schema guards the projection: a row that does not validate is not certified (``brain_fact_rejected`` event)
and never served. The objects are a typed view of the one ``brain_fact`` row and its source record; they are not a
second store.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

# CONFLICT (B-05): the stored value differs from its source at the same version — never served as current
Certification = Literal["CERTIFIED", "STALE", "PROJECTION_PENDING", "CONFLICT"]
PERIOD = r"^\d{4}-(0[1-9]|1[0-2])$"
OBJECT_OF_KIND = {"variance_case": "VarianceResult", "approved_forecast": "PredictiveForecastRun",
                  "released_outlook": "OfficialOutlook"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Period(_Strict):
    """A calendar month (the grain of every certified fact today)."""

    id: str = Field(pattern=PERIOD)
    grain: Literal["month"] = "month"
    start: date
    end: date


class Entity(_Strict):
    """What the figure is for: the group, one legal entity, or a forecast's own scope (``total:all``)."""

    entity_id: str = Field(min_length=1)
    level: Literal["group", "legal_entity", "forecast_scope"]


class KPI(_Strict):
    """The metric: its id, a plain name, its exact unit and the module that owns it."""

    metric_id: str = Field(min_length=3)
    name: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    owner_module: str = Field(min_length=1)


class Approval(_Strict):
    """Who approved the source record, at which control, and the record it points to."""

    approved_by: str = Field(min_length=1)
    control: Literal["WS4 G1 acceptance", "Model production deployment", "WS5 outlook release"]
    source_ref: str = Field(min_length=3)


class FinancialForecastVersion(_Strict):
    """The released FP&A plan version an outlook line belongs to, pinned by the hash of its input."""

    plan_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    input_hash: str = Field(min_length=16)
    cutoff: str | None = None
    released: str | None = None


class _Fact(_Strict):
    business_object_id: str = Field(min_length=3)
    kpi: KPI
    entity: Entity
    period: Period
    value: float | None
    unit: str = Field(min_length=1)
    source_version: str = Field(min_length=3)
    status: Certification
    approval: Approval | None


class VarianceResult(_Fact):
    object_type: Literal["VarianceResult"] = "VarianceResult"
    value: float  # the accepted variance, actual less budget
    actual: float
    budget: float
    comparison: str | None
    revision: int = Field(ge=1)
    approval: Approval
    commentary: str | None
    reasons: list[Any]


class PredictiveForecastRun(_Fact):
    """One month of an approved production model's official run: the value is set once the run is published."""

    object_type: Literal["PredictiveForecastRun"] = "PredictiveForecastRun"
    run_id: int = Field(ge=1)
    prediction: str = Field(min_length=1)
    model_version: str | None
    as_of: str | None
    interval_80: tuple[float, float] | None
    interval_95: tuple[float, float] | None
    publication: str | None
    is_business_outlook: Literal[False] = False


class OfficialOutlook(_Fact):
    """One statement line of the released Latest Estimate, for the group or one entity, in one forward month."""

    object_type: Literal["OfficialOutlook"] = "OfficialOutlook"
    value: float
    section: Literal["pl", "bs", "cf"]
    line: str = Field(min_length=1)
    version: FinancialForecastVersion
    approval: Approval


SCHEMAS: dict[str, type[BaseModel]] = {m.__name__: m for m in (
    KPI, Entity, Period, VarianceResult, PredictiveForecastRun, FinancialForecastVersion, OfficialOutlook, Approval)}


def schemas() -> dict[str, Any]:
    """The JSON schema of each of the eight object types, the contract every consumer reads."""
    return {name: m.model_json_schema() for name, m in SCHEMAS.items()}


def _period(p: str) -> Period:
    y, m = int(p[:4]), int(p[5:7])
    return Period(id=p, start=date(y, m, 1), end=date(y, m, calendar.monthrange(y, m)[1]))


def _num(v: Any) -> float | None:
    return None if v is None else float(v)


def build(kind: str, row: dict[str, Any], status: str) -> BaseModel:
    """The typed object of one fact row (a ``brain_fact`` row, or a pending fact's fields). Raises ValidationError
    when the row does not meet its schema."""
    c = row.get("content") or {}
    ref = row.get("source_ref") or next(iter(row.get("evidence_refs") or []), "")
    common = {"business_object_id": row["business_object_id"], "unit": row["unit"], "source_version": row["source_version"],
              "status": status, "value": _num(row.get("certified_value")), "period": _period(str(row["period"]))}
    approved = row.get("approved_by")
    if kind == "variance_case":
        line = c.get("line") or str(row["metric_id"]).split(":", 1)[-1]
        return VarianceResult(
            **common, kpi=KPI(metric_id=row["metric_id"], name=f"Variance against budget: {line}", unit=row["unit"],
                              owner_module=row["owner_module"]),
            entity=Entity(entity_id=row["entity_id"], level="group" if row["entity_id"] == "group" else "legal_entity"),
            actual=c.get("actual"), budget=c.get("budget"), comparison=c.get("comparison_name") or c.get("comparison"),
            revision=c.get("revision"), commentary=c.get("commentary"), reasons=c.get("reasons") or [],
            approval=Approval(approved_by=approved or "", control="WS4 G1 acceptance", source_ref=ref))
    if kind == "approved_forecast":
        band = lambda lo, hi: (float(c[lo]), float(c[hi])) if c.get(lo) is not None and c.get(hi) is not None else None  # noqa: E731
        return PredictiveForecastRun(
            **common, kpi=KPI(metric_id=row["metric_id"], name=c.get("prediction") or str(row["metric_id"]).split(":", 1)[-1],
                              unit=row["unit"], owner_module=row["owner_module"]),
            entity=Entity(entity_id=row["entity_id"], level="forecast_scope"),
            run_id=int(str(row["source_version"]).split(":", 1)[-1]),
            prediction=c.get("prediction") or str(row["metric_id"]).split(":", 1)[-1],
            model_version=c.get("model_version"), as_of=c.get("as_of"), interval_80=band("lower_80", "upper_80"),
            interval_95=band("lower_95", "upper_95"), publication=c.get("published_to") or c.get("publication"),
            approval=Approval(approved_by=approved, control="Model production deployment", source_ref=ref) if approved else None)
    if kind == "released_outlook":
        line = c.get("line") or str(row["metric_id"]).split(":", 1)[-1]
        return OfficialOutlook(
            **common, kpi=KPI(metric_id=row["metric_id"], name=line.replace("_", " "), unit=row["unit"],
                              owner_module=row["owner_module"]),
            entity=Entity(entity_id=row["entity_id"], level="group" if row["entity_id"] == "group" else "legal_entity"),
            section=c.get("section") or str(row["metric_id"]).split(":", 1)[0], line=line,
            version=FinancialForecastVersion(plan_id=str(c.get("plan") or ""), name=c.get("plan_name") or "",
                                             input_hash=row["source_version"], cutoff=c.get("cutoff"),
                                             released=c.get("published_at") or None),
            approval=Approval(approved_by=approved or "", control="WS5 outlook release", source_ref=ref))
    raise ValueError(f"No object type for the fact kind {kind!r}.")


def check(kind: str, row: dict[str, Any]) -> list[str]:
    """The schema errors of a row about to be certified (empty when it validates)."""
    try:
        build(kind, row, "CERTIFIED")
        return []
    except (ValidationError, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, ValidationError):
            return [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
        return [str(exc)]
