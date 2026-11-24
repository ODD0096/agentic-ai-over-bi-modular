"""The finance-view widgets for an organisation with only Budgeting & FP&A's cockpit part (providers/fpa_cockpit.py):
the figures are the cockpit dashboard's, the two derivations tie, and what the cockpit part cannot answer is NOT_READY.

The dashboard engine and the warehouse are stand-ins; the access check in front of them is fpa_legacy's own."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.widgets.providers import Ctx, Output, denied
from auto_ontology.server.widgets.providers import fpa_cockpit as C
from auto_ontology.server.widgets.providers import fpa_legacy as L

DASH = {
    "period": "ytd",
    "period_label": "YTD",
    "windows": {"asof": "2026-10-31"},
    "tiles": [
        {"id": "kpis", "rows": [{"label": "EBITDA", "value": 150.0, "prev": 140.0, "vs": "a year ago"},
                                {"label": "Revenue", "value": 280.0, "prev": 270.0, "vs": "a year ago"}]},
        {"id": "m_ebitda", "title": "EBITDA by month", "dashed": ["Budget", "Forecast", "Prior year"],
         "rows": [{"x": "2026-01-01", "series": "Actual", "value": 15.0},
                  {"x": "2026-01-01", "series": "Budget", "value": 14.0},
                  {"x": "2026-01-01", "series": "Forecast", "value": 15.0}]},
        {"id": "by_entity", "rows": [{"label": "Upstream", "value": 5.0, "current": 120.0},
                                     {"label": "Downstream", "value": -2.0, "current": 30.0}]},
    ],
}
LINES = [{"pl_line": "Revenue", "act": 280.0, "bud": 270.0}, {"pl_line": "Operating cost", "act": -130.0, "bud": -123.0}]
SHORT = [{"entity_name": "Upstream", "entity_short_name": "Up"}]
VERSIONS = [{"bud_status": "locked", "bud_name": "Budget FY26", "le_status": "working", "le_name": "LE-10"}]


class T:
    tenant_id = "org_cockpit"


@pytest.fixture
def cockpit(monkeypatch):
    monkeypatch.setattr(C, "only", lambda tid: True)
    monkeypatch.setattr(C, "versions", lambda ctx: {"catalog": "v1"})
    monkeypatch.setattr(L, "_reader", lambda ctx, dash: (None, None))
    monkeypatch.setattr(C.D, "dashboard", lambda *a, **k: DASH)
    monkeypatch.setattr(C, "_query", lambda ctx, period, sql: VERSIONS if "le_status" in sql else
                        SHORT if "short" in sql else LINES)


def ctx(**cfg: Any) -> Ctx:
    return Ctx(tenant=T(), user_id="u", logical_id="X", revision=1, definition={},
               config={"entity": "all", "unit": "all", "period": "ytd", **cfg})


def test_kpi_is_the_dashboards_figure(cockpit):
    out = L.run_kpi(ctx(kpi="ebitda_period"))
    assert out.data_status == "READY" and out.rows[0]["value"] == 150.0 and out.value_class == "ACTUAL"


def test_trend_labels_a_working_forecast_as_draft(cockpit):
    out = L.run_trend(ctx(view="ebitda_months"))
    classes = {s["name"]: s["value_class"] for s in out.series}
    assert classes == {"Actual": "ACTUAL", "Budget": "APPROVED_BUDGET", "Forecast": "DRAFT"}
    assert out.data_status == "QUALIFIED"


def test_bridge_ties_budget_to_actual(cockpit):
    out = L.run_variance(ctx(view="ebitda_bridge"))
    assert [r["step"] for r in out.rows] == ["Budget EBITDA", "Revenue", "Operating cost", "Actual EBITDA"]
    assert out.rows[0]["value"] == 147.0 and out.rows[-1]["value"] == 150.0
    assert out.control_state == "PASS" and not out.findings


def test_budget_by_entity_is_actual_minus_variance(cockpit):
    out = L.run_contribution(ctx(view="ebitda_by_unit"))
    assert [(r["label"], r["value"], r["prev"]) for r in out.rows] == [("Up", 120.0, 115.0),
                                                                        ("Downstream", 30.0, 32.0)]


def test_an_entity_without_a_budget_variance_has_no_budget(cockpit, monkeypatch):
    """FF-V-04: a missing variance is not 0 — before, the widget drew such an entity's budget equal to its actual."""
    rows = [{"label": "Upstream", "value": 5.0, "current": 120.0}, {"label": "Retail", "value": None, "current": 30.0}]
    dash = {**DASH, "tiles": [t if t["id"] != "by_entity" else {"id": "by_entity", "rows": rows} for t in DASH["tiles"]]}
    monkeypatch.setattr(C.D, "dashboard", lambda *a, **k: dash)
    out = L.run_contribution(ctx(view="ebitda_by_unit"))
    assert [(r["label"], r["prev"]) for r in out.rows] == [("Up", 115.0), ("Retail", None)]
    assert out.data_status == "QUALIFIED" and out.findings[0]["code"] == "NO_BUDGET"


@pytest.mark.parametrize("fn,cfg", [("run_kpi", {"kpi": "min_cash"}), ("run_trend", {"view": "cash_path"}),
                                    ("run_variance", {"view": "open_cases"}),
                                    ("run_contribution", {"view": "available_by_unit"}),
                                    ("run_kpi", {"kpi": "revenue_period", "period": "qtd"}),
                                    ("run_kpi", {"kpi": "revenue_period", "entity": "E1"})])
def test_what_the_cockpit_part_cannot_answer_is_not_ready(cockpit, fn, cfg):
    out = getattr(L, fn)(ctx(**cfg))
    assert out.data_status == "NOT_READY" and out.reason and not out.rows


def test_access_is_checked_first(cockpit, monkeypatch):
    monkeypatch.setattr(L, "_reader", lambda c, dash: (None, denied("no scope")))
    out: Output = L.run_kpi(ctx(kpi="revenue_period"))
    assert out.data_status == "ACCESS_DENIED"
