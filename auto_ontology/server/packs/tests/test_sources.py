"""Readable source names on tiles, and forecast tiles as stored references. No database and no model are needed."""

from __future__ import annotations

import pytest

from auto_ontology.server.packs import custom, dashboards

KINDS = {"kpi": "Headline figure", "line": "History and forecast", "next": "Next three months"}


def test_humanize_drops_the_schema_and_underscores() -> None:
    assert dashboards.humanize_table("well_ops.production_daily") == "Production daily"
    assert dashboards.humanize_table("well_ops.field") == "Field"
    assert dashboards.humanize_table("erp_finance.FX_rate") == "Fx rate"


def test_first_clause_is_a_short_name_or_nothing() -> None:
    assert dashboards.first_clause("General ledger extracts: invoices, revenue allocation") == "General ledger extracts"
    assert dashboards.first_clause("daily production per well. One row per well-day") == "Daily production per well"
    assert dashboards.first_clause("") == ""
    assert dashboards.first_clause(None) == ""
    assert dashboards.first_clause("x" * 80) == ""


def test_source_names_prefer_the_description_and_keep_the_system() -> None:
    names = dashboards.source_names(
        {"well_ops.production_daily": "", "erp_finance.fx_rate": "Daily FX rates against USD; from the treasury feed"},
        {"well_ops": "Daily well production reporting with field and well master data", "erp_finance": "General ledger extracts: invoices"},
    )
    assert names["well_ops.production_daily"] == {
        "table": "well_ops.production_daily",
        "label": "Production daily",
        "system": "Daily well production reporting with field and well master data",
    }
    assert names["erp_finance.fx_rate"]["label"] == "Daily FX rates against USD"
    assert names["erp_finance.fx_rate"]["system"] == "General ledger extracts"


def test_label_sources_humanizes_unknown_tables() -> None:
    assert dashboards.label_sources(["hse_portal.safety_event"], {}) == [
        {"table": "hse_portal.safety_event", "label": "Safety event"}
    ]


def test_forecast_ref_is_a_reference_only() -> None:
    ref = custom.forecast_ref(7, "next", 6, "  Oil   output  ", KINDS)
    assert ref == {"source": "forecast", "spec_id": 7, "kind": "next", "horizon": 6, "title": "Oil output"}
    assert custom.forecast_ref(7, "kpi", None, "", KINDS)["title"] is None


@pytest.mark.parametrize(
    ("spec_id", "kind", "horizon"),
    [(0, "kpi", 3), ("7", "kpi", 3), (True, "kpi", 3), (7, "pie", 3), (7, "kpi", 0), (7, "kpi", 99), (7, "kpi", "3")],
)
def test_forecast_ref_refuses_what_it_cannot_draw(spec_id: object, kind: object, horizon: object) -> None:
    with pytest.raises(ValueError):
        custom.forecast_ref(spec_id, kind, horizon, None, KINDS)
