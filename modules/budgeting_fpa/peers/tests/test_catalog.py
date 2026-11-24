"""The KPI catalogue is complete and consistent (spec K3, K4)."""

from __future__ import annotations

import json

from modules.budgeting_fpa.peers import catalog

SPEC_K3_KPIS = (
    "revenue_growth", "operating_margin", "ebitda_margin", "roce", "capex_intensity",
    "cfo_conversion", "net_debt_to_ebitda", "dso", "dpo", "dio",
)
REQUIRED_CONCEPTS = {
    "revenue", "operating_income", "depreciation_amortization", "capex", "operating_cash_flow",
    "total_debt", "cash", "receivables", "payables", "inventory", "cogs", "total_assets",
    "current_liabilities", "net_income", "production_boe_per_day",
}


def test_the_ten_core_kpis_of_spec_k3() -> None:
    assert catalog.CORE_KPI_IDS == SPEC_K3_KPIS
    for m in catalog.CORE_KPIS:
        assert m.definition_version == "metric-v1"
        assert m.formula_text and m.numerator and m.denominator
        assert m.unit in {"ratio", "multiple", "days"}
        assert m.comparability_controls, m.metric_id
        assert m.favourable_direction in {"higher", "lower", "neutral"}
        for term in m.numerator + m.denominator:
            assert term.concept in catalog.CANONICAL_CONCEPTS, (m.metric_id, term.concept)
            assert term.basis in catalog.BASES
            assert term.sign in (1, -1)


def test_ebitda_is_marked_non_gaap_and_computed() -> None:
    for m in catalog.CORE_KPIS:
        uses_ebitda = {"operating_income", "depreciation_amortization"} <= m.concepts
        assert m.uses_ebitda == uses_ebitda, m.metric_id
        assert m.non_gaap == uses_ebitda, m.metric_id
        if uses_ebitda:
            assert m.non_gaap_label == (
                "computed EBITDA (operating income + D&A), not company-reported adjusted EBITDA"
            )
    assert catalog.get_metric("ebitda_margin").non_gaap


def test_days_metrics_and_growth_formulas() -> None:
    for kpi in ("dso", "dpo", "dio"):
        m = catalog.get_metric(kpi)
        assert m.unit == "days" and m.multiplier == 365
        assert m.numerator[0].basis == catalog.AVERAGE
    growth = catalog.get_metric("revenue_growth")
    assert growth.offset == -1.0 and growth.denominator[0].basis == catalog.PRIOR_PERIOD
    assert "credit" in " ".join(catalog.get_metric("dso").definition_notes).lower()


def test_canonical_concepts_with_ordered_tags() -> None:
    assert REQUIRED_CONCEPTS <= set(catalog.CANONICAL_CONCEPTS)
    for cid, concept in catalog.CANONICAL_CONCEPTS.items():
        assert concept.period_type in {"duration", "instant"}
        if concept.requires_report_extraction:
            assert concept.candidates == ()
        else:
            assert concept.candidates, cid
            for cand in concept.candidates:
                assert cand.taxonomy == "us-gaap" and cand.tags
                assert len(cand.tag_signs) == len(cand.tags)
    revenue = [c.tags[0] for c in catalog.get_concept("revenue").candidates]
    assert revenue[:2] == ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"]
    assert "SalesRevenueNet" in revenue
    capex = catalog.get_concept("capex")
    assert capex.candidates[0].tags == ("PaymentsToAcquirePropertyPlantAndEquipment",)
    assert "positive" in capex.sign_convention
    assert catalog.get_concept("production_boe_per_day").requires_report_extraction


def test_candidate_labels_show_the_arithmetic() -> None:
    gross = next(c for c in catalog.get_concept("receivables").candidates if len(c.tags) == 2)
    assert gross.label == (
        "us-gaap:AccountsReceivableGrossCurrent - us-gaap:AllowanceForDoubtfulAccountsReceivableCurrent"
    )
    summed = next(c for c in catalog.get_concept("total_debt").candidates if len(c.tags) == 2)
    assert " + " in summed.label
    assert "Revenues" in catalog.catalogue_tags()


def test_sector_catalogues_do_not_fake_report_only_kpis() -> None:
    assert set(catalog.SECTOR_CATALOGUES) == {"oil_gas_upstream", "distribution_logistics", "retail"}
    for sector in catalog.SECTOR_CATALOGUES.values():
        assert sector.kpis
        for kpi in sector.kpis:
            assert kpi.source in {catalog.XBRL_COMPUTABLE, catalog.REQUIRES_REPORT_EXTRACTION}
            assert kpi.formula_text and isinstance(kpi.required_disclosures, tuple) and kpi.required_disclosures
    upstream = {k.kpi_id: k for k in catalog.SECTOR_CATALOGUES["oil_gas_upstream"].kpis}
    assert upstream["lifting_cost_per_boe"].source == catalog.REQUIRES_REPORT_EXTRACTION
    assert upstream["production_boe_per_day"].source == catalog.REQUIRES_REPORT_EXTRACTION


def test_catalogue_serialises() -> None:
    doc = catalog.catalogue_as_dict()
    text = json.dumps(doc)
    assert doc["metric_definition_version"] == "metric-v1"
    assert len(doc["core_kpis"]) == 10 and "lifting_cost_per_boe" in text
