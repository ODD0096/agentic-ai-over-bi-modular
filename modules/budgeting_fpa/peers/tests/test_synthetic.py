"""The synthetic peer set is deterministic, labelled and kept apart from the real set."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules.budgeting_fpa.peers import synthetic
from modules.budgeting_fpa.peers.build_fixtures import BASKETS, load_real_fixtures
from modules.budgeting_fpa.peers.compute import MixedPeerSetError, benchmark, compute_company_kpis, compute_kpi, own_vs_peers
from modules.budgeting_fpa.peers.normalize import normalize_fixture

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _companies():
    return [normalize_fixture(doc) for doc in synthetic.load_synthetic(FIXTURES)["companies"]]


def test_generation_is_deterministic_and_matches_the_file() -> None:
    assert synthetic.generate() == synthetic.generate()
    assert synthetic.generate(1) != synthetic.generate(2)
    on_disk = json.loads((FIXTURES / synthetic.FILE_NAME).read_text("utf-8"))
    assert on_disk == synthetic.generate(synthetic.SYNTHETIC_SEED)


def test_every_company_and_row_is_labelled_synthetic() -> None:
    doc = synthetic.load_synthetic(FIXTURES)
    assert doc["synthetic"] is True and "SYNTHETIC" in doc["label"]
    sectors = [c["company"]["sector"] for c in doc["companies"]]
    assert sectors.count("distribution_logistics") == 5 and sectors.count("oil_gas_upstream") == 5
    for c in doc["companies"]:
        meta = c["company"]
        assert meta["name"].endswith("(synthetic)") and meta["synthetic"] is True
        assert meta["cik"] is None and meta["ticker"] is None
        assert c["source"]["document_url"] is None and c["source"]["document_hash"] is None
        assert c["review_status"] == "synthetic_fixture"
        for f in c["facts"]:
            assert f["synthetic"] is True and f["review_status"] == "synthetic_fixture"
            assert f["accn"] is None and f["taxonomy"] == "synthetic" and f["form"] == "SYNTHETIC-FY"


def test_synthetic_names_are_not_real_peer_names() -> None:
    real_words = set()
    for basket in BASKETS:
        for member in basket.members:
            real_words.add(member.ticker.lower())
            real_words.update(member.name_fragment.lower().split())
    for doc in load_real_fixtures(FIXTURES):
        real_words.update(w.strip(".,").lower() for w in doc["company"]["issuer_name"].split() if len(w) > 3)
    generic = {"co.", "co", "oil", "gas", "&", "energy", "petroleum", "logistics", "(synthetic)", "group", "inc."}
    for c in synthetic.COMPANIES:
        words = {w.lower() for w in c.name.split()} - generic
        assert not words & real_words, (c.name, words & real_words)


def test_real_and_synthetic_sets_are_separate_files() -> None:
    real_dir = FIXTURES / "sec_real"
    assert (FIXTURES / synthetic.FILE_NAME).parent != real_dir
    for doc in load_real_fixtures(FIXTURES):
        assert doc["synthetic"] is False and all(f["synthetic"] is False for f in doc["facts"])


def test_pooling_real_with_synthetic_raises() -> None:
    real = normalize_fixture(load_real_fixtures(FIXTURES)[0])
    fake = _companies()[0]
    rows = compute_company_kpis(real, fiscal_years=[2024]) + compute_company_kpis(fake, fiscal_years=[2024])
    with pytest.raises(MixedPeerSetError):
        benchmark(rows, "revenue_growth", 2024)
    with pytest.raises(MixedPeerSetError):
        own_vs_peers(0.05, "revenue_growth", 2024, rows)


def test_built_in_cases_show_na_and_exclusions() -> None:
    by_id = {c.company_id: c for c in _companies()}
    assert compute_kpi(by_id["syn-dl-03"], "dio", 2024)["value"] is None
    assert compute_kpi(by_id["syn-dl-05"], "dso", 2021)["value"] is None
    assert compute_kpi(by_id["syn-dl-05"], "dso", 2022)["value"] is not None
    loss = compute_kpi(by_id["syn-up-02"], "net_debt_to_ebitda", 2020)
    assert loss["value"] is None and "negative" in loss["na_reasons"][0]
    upstream = [r for cid, c in by_id.items() if cid.startswith("syn-up")
                for r in compute_company_kpis(c, fiscal_years=[2024])]
    result = own_vs_peers(0.3, "operating_margin", 2024, upstream)
    assert [e["company_id"] for e in result["excluded"]] == ["syn-up-04"]
    assert result["statistics"]["status"] == "ok" and result["statistics"]["n_valid"] == 4
    assert all(r["synthetic"] for r in upstream)
