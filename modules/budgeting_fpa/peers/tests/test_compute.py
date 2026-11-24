"""Normalisation and KPI computation (PEER-01, -03, -04, -05), offline."""

from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest

from modules.budgeting_fpa.peers.build_fixtures import load_real_fixtures
from modules.budgeting_fpa.peers.compute import (
    ComparabilityBasis,
    MixedPeerSetError,
    benchmark,
    compute_company_kpis,
    compute_kpi,
    fye_gap_days,
    own_vs_peers,
    peer_statistics,
    percentile,
)
from modules.budgeting_fpa.peers.normalize import FxRate, normalize_company, normalize_fixture

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
ACCN = re.compile(r"^\d{10}-\d{2}-\d{6}$")


def fact(concept, value, end, start=None, *, accn="0000000001-24-000001", form="10-K", filed="2024-02-20",
         fy=None, unit="USD", taxonomy="us-gaap"):
    return {"taxonomy": taxonomy, "concept": concept, "unit": unit, "value": value, "start": start, "end": end,
            "fy": fy, "fp": "FY", "form": form, "filed": filed, "accn": accn, "frame": None}


def year(concept, value, period_year, **kw):
    return fact(concept, value, f"{period_year}-12-31", f"{period_year}-01-01", **kw)


def bal(concept, value, period_year, **kw):
    return fact(concept, value, f"{period_year}-12-31", **kw)


def company(facts, **meta):
    return normalize_company(facts, company={"company_id": meta.pop("company_id", "c1"), "name": "Test Co",
                                             "fiscal_year_end": "12-31", **meta})


def row(company_id, value, *, metric="ebitda_margin", fy=2024, synthetic=False, **extra):
    base = {"company_id": company_id, "company_name": company_id, "metric_id": metric, "fiscal_year": fy,
            "value": value, "status": "ok" if value is not None else "not_available",
            "na_reasons": [] if value is not None else ["missing"], "synthetic": synthetic,
            "fiscal_year_end": "12-31", "review_status": "not_reviewed",
            "ebitda_definition": "computed_operating_income_plus_da" if metric in {
                "ebitda_margin", "cfo_conversion", "net_debt_to_ebitda"} else None}
    base.update(extra)
    return base


# ------------------------------------------------------------- KPI arithmetic


def test_values_follow_the_formula() -> None:
    c = company([
        year("Revenues", 1000, 2023), year("Revenues", 1100, 2024),
        year("OperatingIncomeLoss", 110, 2024), year("DepreciationDepletionAndAmortization", 40, 2024),
        bal("AccountsReceivableNetCurrent", 100, 2023), bal("AccountsReceivableNetCurrent", 120, 2024),
        bal("LongTermDebt", 300, 2024), bal("CashAndCashEquivalentsAtCarryingValue", 50, 2024),
        year("PaymentsToAcquirePropertyPlantAndEquipment", 55, 2024),
    ])
    assert compute_kpi(c, "revenue_growth", 2024)["value"] == pytest.approx(0.1)
    assert compute_kpi(c, "operating_margin", 2024)["value"] == pytest.approx(0.1)
    assert compute_kpi(c, "ebitda_margin", 2024)["value"] == pytest.approx(150 / 1100)
    assert compute_kpi(c, "dso", 2024)["value"] == pytest.approx(110 / 1100 * 365)
    assert compute_kpi(c, "net_debt_to_ebitda", 2024)["value"] == pytest.approx(250 / 150)
    capex = compute_kpi(c, "capex_intensity", 2024)
    assert capex["value"] == pytest.approx(0.05)  # capex payments stay positive
    assert capex["inputs"][0]["readings"][0]["facts"][0]["tag"] == "PaymentsToAcquirePropertyPlantAndEquipment"


def test_missing_denominator_gives_na_never_zero() -> None:
    c = company([year("OperatingIncomeLoss", 110, 2024)])
    kpi = compute_kpi(c, "operating_margin", 2024)
    assert kpi["value"] is None and kpi["normalized_value"] is None
    assert kpi["value"] != 0 and kpi["status"] == "not_available"
    assert any("revenue" in r and "FY2024" in r for r in kpi["na_reasons"])
    assert kpi["formula"] == "operating_income(t) / revenue(t)"


def test_zero_and_negative_denominators_give_na() -> None:
    zero = company([year("Revenues", 0, 2024), year("OperatingIncomeLoss", 5, 2024)])
    kpi = compute_kpi(zero, "operating_margin", 2024)
    assert kpi["value"] is None and "zero" in kpi["na_reasons"][0]
    loss = company([year("OperatingIncomeLoss", -90, 2024), year("DepreciationDepletionAndAmortization", 40, 2024),
                    bal("LongTermDebt", 300, 2024), bal("CashAndCashEquivalentsAtCarryingValue", 50, 2024)])
    kpi = compute_kpi(loss, "net_debt_to_ebitda", 2024)
    assert kpi["value"] is None and "negative" in kpi["na_reasons"][0]


def test_average_needs_the_opening_balance() -> None:
    c = company([year("Revenues", 1000, 2024), bal("AccountsReceivableNetCurrent", 120, 2024)])
    kpi = compute_kpi(c, "dso", 2024)
    assert kpi["value"] is None and any("FY2023" in r for r in kpi["na_reasons"])


def test_report_only_concepts_are_never_filled() -> None:
    c = company([year("Revenues", 1000, 2024)])
    assert c.get("production_boe_per_day", 2024) is None


# --------------------------------------------------------------- normalising


def test_fiscal_year_comes_from_the_period_not_the_filing_fy() -> None:
    c = company([year("Revenues", 900, 2023, fy=2024, accn="0000000001-25-000001", filed="2025-02-20")])
    assert c.get("revenue", 2023).value == 900 and c.get("revenue", 2024) is None


def test_quarterly_and_non_annual_forms_are_ignored() -> None:
    c = company([
        fact("Revenues", 250, "2024-03-31", "2024-01-01"),
        year("Revenues", 999, 2024, form="10-Q"),
        year("Revenues", 1000, 2024),
        bal("Assets", 5, 2024, form="8-K"),
        fact("Assets", 7, "2024-06-30"),  # not the fiscal year end
    ])
    assert c.get("revenue", 2024).value == 1000
    assert c.get("total_assets", 2024) is None


def test_peer05_amended_filing_is_a_new_vintage_and_the_old_one_is_kept() -> None:
    facts = [
        year("Revenues", 100, 2023, accn="0000000001-24-000001", form="10-K", filed="2024-02-10"),
        year("Revenues", 105, 2023, accn="0000000001-24-000077", form="10-K/A", filed="2024-05-01"),
    ]
    before = copy.deepcopy(facts)
    c = company(facts)
    assert facts == before  # raw facts untouched
    selected = c.get("revenue", 2023).facts[0]
    assert selected.value == 105 and selected.accn == "0000000001-24-000077" and selected.form == "10-K/A"
    original, amended = selected.vintages
    assert (original.accn, original.value, original.superseded) == ("0000000001-24-000001", 100, True)
    assert (amended.value, amended.is_amendment, amended.value_changed, amended.superseded) == (105, True, True, False)
    assert selected.restated
    kpi = compute_kpi(company(facts + [year("OperatingIncomeLoss", 10, 2023)]), "operating_margin", 2023)
    assert any("amended filing" in f for f in kpi["comparability_flags"])
    assert any("vintages" in f for f in kpi["comparability_flags"])


def test_peer05_real_amendments_keep_the_prior_vintage() -> None:
    found = 0
    for doc in load_real_fixtures(FIXTURES):
        for sf in normalize_fixture(doc).selected.values():
            amended = [v for v in sf.vintages if v.is_amendment]
            if amended and len(sf.vintages) > 1:
                found += 1
                assert sf.vintages[0].superseded and not sf.vintages[0].is_amendment
                assert all(v.accn for v in sf.vintages)
    assert found, "the real fixtures hold at least one 10-K/A vintage"


def test_other_currency_needs_an_explicit_rate() -> None:
    facts = [year("Revenues", 1000, 2024, unit="EUR")]
    plain = company(facts)
    assert plain.get("revenue", 2024) is None
    assert plain.exclusions and "no explicit FX rate" in plain.exclusions[0]["reason"]
    rate = FxRate("EUR", 1.1, "2024-12-31", "test rate")
    converted = normalize_company(facts, company={"company_id": "c", "fiscal_year_end": "12-31"},
                                  fx_rates={"EUR": rate})
    cv = converted.get("revenue", 2024)
    assert cv.value == pytest.approx(1100) and cv.facts[0].value == 1000
    assert cv.facts[0].fx == {"currency": "EUR", "rate": 1.1, "rate_date": "2024-12-31", "source": "test rate"}


def test_gross_less_allowance_and_tag_recorded() -> None:
    c = company([bal("AccountsReceivableGrossCurrent", 500, 2024), bal("AllowanceForDoubtfulAccountsReceivableCurrent", 20, 2024)])
    cv = c.get("receivables", 2024)
    assert cv.value == 480 and cv.tags == ("AccountsReceivableGrossCurrent", "AllowanceForDoubtfulAccountsReceivableCurrent")
    assert "allowance" in cv.note


def test_normalize_refuses_a_synthetic_row_in_a_real_company() -> None:
    with pytest.raises(MixedPeerSetError):
        company([{**year("Revenues", 1, 2024), "synthetic": True}])


# ---------------------------------------------------------------- statistics


def test_percentiles_are_type_7() -> None:
    assert percentile([1, 2, 3, 4, 5], 0.5) == 3 and percentile([1, 2, 3, 4, 5], 0.25) == 2
    four = [1.0, 2.0, 3.0, 4.0]
    assert (percentile(four, 0.25), percentile(four, 0.5), percentile(four, 0.75)) == (1.75, 2.5, 3.25)
    stats = peer_statistics([4, 1, 3, 2])
    assert stats["status"] == "ok" and stats["n_valid"] == 4
    assert (stats["p25"], stats["median"], stats["p75"], stats["min"], stats["max"]) == (1.75, 2.5, 3.25, 1, 4)
    assert "type 7" in stats["interpolation"]


def test_peer04_two_valid_peers_with_minimum_three_gives_no_percentile() -> None:
    rows = [row("a", 0.10), row("b", 0.12), row("c", None)]
    result = benchmark(rows, "ebitda_margin", 2024, min_valid_peers=3)
    stats = result["statistics"]
    assert stats["status"] == "insufficient_peers" and stats["n_valid"] == 2
    for key in ("median", "p25", "p75", "min", "max"):
        assert key not in stats
    assert "2 valid peer" in stats["coverage_label"]
    assert [n["company_id"] for n in result["not_available"]] == ["c"]
    with pytest.raises(ValueError):
        peer_statistics([1, 2], min_valid_peers=1)


def test_peer03_mismatched_ebitda_is_excluded_with_its_reason() -> None:
    rows = [row("a", 0.10), row("b", 0.12), row("c", 0.14),
            row("d", 0.30, ebitda_definition="company_reported_adjusted_ebitda")]
    result = benchmark(rows, "ebitda_margin", 2024, basis=ComparabilityBasis())
    assert [e["company_id"] for e in result["excluded"]] == ["d"]
    assert "EBITDA definition mismatch" in result["excluded"][0]["exclusion_reasons"][0]
    assert result["statistics"]["n_valid"] == 3 and result["statistics"]["median"] == pytest.approx(0.12)
    # an own company on adjusted EBITDA is compared with nobody, not pooled silently
    own = own_vs_peers(0.2, "ebitda_margin", 2024, rows[:3], own_ebitda_definition="company_reported_adjusted_ebitda")
    assert own["statistics"]["status"] == "insufficient_peers" and len(own["excluded"]) == 3
    assert own["delta_to_median"] is None


def test_peer03_fiscal_year_end_more_than_three_months_apart_is_excluded() -> None:
    assert fye_gap_days("03-31", "12-31") == 90 and fye_gap_days("06-30", "12-31") == 181
    rows = [row("a", 0.1, metric="operating_margin"), row("b", 0.2, metric="operating_margin", fiscal_year_end="03-31"),
            row("c", 0.3, metric="operating_margin", fiscal_year_end="06-30"),
            row("d", 0.4, metric="operating_margin", noncomparable_reasons=["reviewer: discontinued ops"])]
    result = benchmark(rows, "operating_margin", 2024, basis=ComparabilityBasis(fiscal_year_end="12-31"), min_valid_peers=2)
    excluded = {e["company_id"]: e["exclusion_reasons"] for e in result["excluded"]}
    assert set(excluded) == {"c", "d"} and "more than 3 months" in excluded["c"][0]
    assert excluded["d"] == ["reviewer: discontinued ops"]


def test_reviewed_only_benchmark_excludes_unreviewed_values() -> None:
    rows = [row("a", 0.1), row("b", 0.2, review_status="reviewed"), row("c", 0.3, review_status="reviewed")]
    result = benchmark(rows, "ebitda_margin", 2024, require_reviewed=True, min_valid_peers=2)
    assert [e["company_id"] for e in result["excluded"]] == ["a"]
    assert result["benchmark_basis"] == "reviewed values only" and result["statistics"]["n_valid"] == 2


def test_real_and_synthetic_rows_are_never_pooled() -> None:
    with pytest.raises(MixedPeerSetError):
        benchmark([row("a", 0.1), row("s", 0.2, synthetic=True)], "ebitda_margin", 2024)


def test_own_company_against_peers() -> None:
    rows = [row(c, v, metric="dso") for c, v in (("a", 40.0), ("b", 50.0), ("c", 60.0), ("d", 70.0))]
    result = own_vs_peers(45.0, "dso", 2024, rows, own_company_id="own")
    assert result["statistics"]["median"] == 55.0 and result["delta_to_median"] == -10.0
    assert (result["rank"], result["rank_of"]) == (2, 5)  # lower DSO is favourable; only 40 is better
    assert result["rank_label"].startswith("Rank 2 of 5 based on 4 compatible peers")
    missing = own_vs_peers(None, "dso", 2024, rows)
    assert missing["own_status"] == "own_not_available" and missing["rank"] is None


# --------------------------------------------------------- real fixtures


def test_peer01_every_real_kpi_carries_accn_tag_and_period() -> None:
    docs = load_real_fixtures(FIXTURES)
    assert len(docs) >= 6
    ok = 0
    for doc in docs:
        c = normalize_fixture(doc)
        assert c.synthetic is False and c.review_status == "not_reviewed"
        for kpi in compute_company_kpis(c, fiscal_years=range(2021, 2026)):
            assert kpi["synthetic"] is False and kpi["review_status"] == "not_reviewed"
            assert kpi["extraction_status"] == "extracted_xbrl"
            if kpi["status"] != "ok":
                assert kpi["value"] is None and kpi["na_reasons"]
                continue
            ok += 1
            assert ACCN.match(kpi["filing_id"]) and kpi["period_end"] and kpi["formula"]
            assert kpi["source"]["document_url"].startswith("https://data.sec.gov/api/xbrl/companyfacts/CIK")
            assert re.fullmatch(r"[0-9a-f]{64}", kpi["source"]["document_hash"])
            for item in kpi["inputs"]:
                assert item["readings"]
                for reading in item["readings"]:
                    for f in reading["facts"]:
                        assert ACCN.match(f["accn"]) and f["tag"] and f["form"] in {"10-K", "10-K/A"}
                        assert f["filed"] and f["period_end"]
                        if f["period_type"] == "duration":
                            assert f["period_start"]
    assert ok >= 50


def test_real_fixture_rows_are_labelled_real_and_unreviewed() -> None:
    for doc in load_real_fixtures(FIXTURES):
        assert doc["synthetic"] is False and doc["company"]["cik"] and doc["source"]["document_hash"]
        assert doc["source"]["fetched_at"] and doc["source"]["document_url"].endswith(f"CIK{doc['company']['cik']}.json")
        for f in doc["facts"]:
            assert f["synthetic"] is False
            assert f["review_status"] == "not_reviewed" and f["extraction_status"] == "extracted_xbrl"
            assert f["accn"] and f["form"] in {"10-K", "10-K/A"} and f["filed"] and f["concept"]
            assert 2020 <= f["fiscal_year"] <= 2025
