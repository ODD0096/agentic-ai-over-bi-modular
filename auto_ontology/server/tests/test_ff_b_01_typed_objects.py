"""M7 B-01: the Company Brain's typed business objects. Every certified fact is served as a VarianceResult, a
PredictiveForecastRun month or an OfficialOutlook line with exact version, metric, unit and status; a row that does not
meet its schema is not certified (recorded as ``brain_fact_rejected``) and never served. No database: rows are built
in the shape ``brain_fact`` stores them."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from auto_ontology.server.brain import facts, objects

VARIANCE = {"business_object_id": "variance:vc-2026-10-up-operating-cost", "owner_module": "budgeting_fpa",
            "metric_id": "variance_vs_budget:Operating cost", "entity_id": "up", "period": "2026-10", "unit": "USD m",
            "certified_value": -53.21, "source_version": "76733ab1680734c9",
            "source_ref": "fpa_variance_case:vc-2026-10-up-operating-cost@r1", "approved_by": "u-head-fpa",
            "content": {"line": "Operating cost", "actual": -480.0, "budget": -426.79, "comparison_name": "Budget 2026",
                        "commentary": "Turnaround brought forward.", "reasons": [], "revision": 1}}
FORECAST = {"business_object_id": "forecast:12:2026-11", "owner_module": "predictive_intelligence",
            "metric_id": "forecast:Upstream production", "entity_id": "total:all", "period": "2026-11",
            "unit": "kboe/d", "certified_value": 432.1, "source_version": "run:39",
            "source_ref": "pi_forecast_run:39#2026-11", "approved_by": "u-admin",
            "content": {"prediction": "Upstream production", "model_version": "v1.5", "as_of": "2026-10-31",
                        "lower_80": 428.0, "upper_80": 436.2, "lower_95": 425.9, "upper_95": 438.3,
                        "published_to": "predictive.approved_forecast"}}
OUTLOOK = {"business_object_id": "outlook:plan-00003:group:revenue:2026-11", "owner_module": "budgeting_fpa",
           "metric_id": "pl:revenue", "entity_id": "group", "period": "2026-11", "unit": "USD",
           "certified_value": 2790053954.6, "source_version": "1107a38a4bc78f5834d5aa",
           "source_ref": "fpa_snapshot:plan-00003", "approved_by": "u-cfo",
           "content": {"plan": "plan-00003", "plan_name": "LE Nov 2026", "section": "pl", "line": "revenue",
                       "cutoff": "2026-10", "released": "WS5 G1", "published_at": "2026-11-26 10:00:00+00"}}


def test_the_eight_object_types_are_published_as_schemas() -> None:
    assert sorted(objects.schemas()) == sorted(["KPI", "Entity", "Period", "VarianceResult", "PredictiveForecastRun",
                                                "FinancialForecastVersion", "OfficialOutlook", "Approval"])


def test_each_fact_kind_becomes_its_typed_object() -> None:
    v = objects.build("variance_case", VARIANCE, "CERTIFIED")
    assert isinstance(v, objects.VarianceResult) and v.kpi.unit == "USD m" and v.period.end.day == 31
    assert v.entity.level == "legal_entity" and v.approval.control == "WS4 G1 acceptance" and v.revision == 1
    f = objects.build("approved_forecast", FORECAST, "CERTIFIED")
    assert isinstance(f, objects.PredictiveForecastRun) and f.run_id == 39 and f.interval_80 == (428.0, 436.2)
    assert f.is_business_outlook is False and f.entity.level == "forecast_scope" and f.period.end.day == 30
    o = objects.build("released_outlook", OUTLOOK, "CERTIFIED")
    assert isinstance(o, objects.OfficialOutlook) and o.version.input_hash == OUTLOOK["source_version"]
    assert o.section == "pl" and o.entity.level == "group" and o.approval.control == "WS5 outlook release"


@pytest.mark.parametrize("kind,row,change", [
    ("variance_case", VARIANCE, {"unit": ""}),                     # no unit
    ("variance_case", VARIANCE, {"period": "2026-13"}),            # no such month
    ("variance_case", VARIANCE, {"approved_by": None}),            # an accepted case names who accepted it
    ("variance_case", VARIANCE, {"content": {**VARIANCE["content"], "revision": 0}}),
    ("approved_forecast", FORECAST, {"source_version": "run:x"}),  # the run is an id
    ("released_outlook", OUTLOOK, {"source_version": "short"}),    # the pinned input hash
    ("released_outlook", OUTLOOK, {"metric_id": "xx:revenue", "content": {**OUTLOOK["content"], "section": "xx"}}),
])
def test_a_row_that_does_not_meet_its_schema_is_not_certified(kind: str, row: dict, change: dict) -> None:
    assert objects.check(kind, row) == []
    assert objects.check(kind, {**row, **change})


def test_the_schemas_are_strict() -> None:
    v = objects.build("variance_case", VARIANCE, "CERTIFIED").model_dump()
    with pytest.raises(ValidationError):
        objects.VarianceResult(**{**v, "unexpected": 1})
    with pytest.raises(ValidationError):
        objects.VarianceResult(**{**v, "status": "APPROVED"})  # only CERTIFIED, STALE, PROJECTION_PENDING


def test_a_rejected_row_is_recorded_and_not_written(monkeypatch: pytest.MonkeyPatch) -> None:
    events = []
    monkeypatch.setattr(facts.store, "event", lambda cur, t, name, **k: events.append((name, k["payload"])))
    assert facts._valid(None, "t", "variance_case", VARIANCE)
    assert not facts._valid(None, "t", "variance_case", {**VARIANCE, "unit": ""})
    assert events and events[0][0] == "brain_fact_rejected" and events[0][1]["fact"] == VARIANCE["business_object_id"]


def test_a_read_fact_carries_its_object_and_a_pending_one_none() -> None:
    base = dict(business_object_id=VARIANCE["business_object_id"], kind="variance_case", metric_id=VARIANCE["metric_id"],
                entity_id="up", period="2026-10", unit="USD m", certified_value=-53.21,
                source_version=VARIANCE["source_version"], as_of="2026-11-26", evidence_refs=[VARIANCE["source_ref"]],
                owner_module="budgeting_fpa", data_scope={"entity_id": "up"}, content=VARIANCE["content"],
                approved_by="u-head-fpa")
    f = facts._typed(facts.Fact(certification="STALE", **base))
    assert f.object_type == "VarianceResult" and f.object["status"] == "STALE" and f.object["value"] == -53.21
    p = facts._typed(facts.Fact(certification="PROJECTION_PENDING", **{**base, "certified_value": None, "content": {}}))
    assert p.object_type == "VarianceResult" and p.object is None


def test_a_stored_fact_that_does_not_validate_is_served_without_an_object() -> None:
    """A row stored before B-01 that misses a field is not dropped silently or crashing the list: it has no object and
    says why."""
    f = facts.Fact(business_object_id="variance:x", kind="variance_case", metric_id="variance_vs_budget:Revenue",
                   entity_id="up", period="2026-10", unit="USD m", certified_value=1.0, source_version="abcdef",
                   as_of=None, certification="CERTIFIED", evidence_refs=["fpa_variance_case:x@r1"],
                   owner_module="budgeting_fpa", data_scope={}, content={"revision": 1}, approved_by=None)
    out = facts._typed(f)
    assert out.object is None and out.content["object_error"] == "does not meet its object schema"
