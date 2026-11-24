"""The daily feed's generated business days: deterministic, shaped by the business, linked to the market."""

from __future__ import annotations

from datetime import date

import pytest

from auto_ontology.data_ops.daily_feed import market
from auto_ontology.data_ops.daily_feed.profiles import AED_PER_USD, Ctx, profile_for

PRICES = market.Prices([
    {"series": s, "obs_date": date(2026, 11, 2), "value": v}
    for s, v in (("brent", 90.0), ("henry_hub", 3.0), ("diesel", 6.0), ("sofr", 4.0), ("eurusd", 1.1))
] + [{"series": "brent", "obs_date": date(2026, 11, 9), "value": 100.0}])

ORGS = (("qarnet_energy_group", "oil_gas_upstream", "AED"), ("demo_mena_energy_001", "energy", "USD"),
        ("cedarline_group", "distribution_logistics", "EUR"), ("sahra_gulf_bank", "banking", "USD"))


def _rows(tenant: str, sector: str, cur: str, day: date) -> dict[str, list[dict]]:
    p = profile_for(tenant, sector)
    ctx = Ctx(tenant, cur, PRICES, p.weekend)
    return {t.name: t.rows(day, ctx) for s in p.systems for t in s.tables}


@pytest.mark.parametrize(("tenant", "sector", "cur"), ORGS)
def test_every_organisation_has_several_source_systems_with_sound_rows(tenant, sector, cur) -> None:
    p = profile_for(tenant, sector)
    assert len(p.systems) >= 3 and len({s.database for s in p.systems}) == len(p.systems)
    rows = _rows(tenant, sector, cur, date(2026, 11, 12))
    for s in p.systems:
        for t in s.tables:
            got = rows[t.name]
            assert got, t.name
            keys = [tuple(r[k] for k in t.key) for r in got]
            assert len(keys) == len(set(keys)), f"{t.name}: duplicate key"
            assert all(r[m] >= 0 for r in got for m in t.measures)
    # the same day is generated identically on a rerun
    assert rows == _rows(tenant, sector, cur, date(2026, 11, 12))


def test_unknown_sector_has_no_feed() -> None:
    assert profile_for("x", "retail_pharmacy") is None


def test_oil_sales_follow_the_days_brent_and_the_peg() -> None:
    before = _rows("qarnet_energy_group", "oil_gas_upstream", "AED", date(2026, 11, 6))["lifting_daily"][0]
    after = _rows("qarnet_energy_group", "oil_gas_upstream", "AED", date(2026, 11, 10))["lifting_daily"][0]
    assert before["benchmark_price_usd"] == 90.0 and after["benchmark_price_usd"] == 100.0
    assert after["amount_local"] == pytest.approx(after["amount_usd"] * AED_PER_USD, rel=1e-6)


def test_warehouses_rest_on_sunday_and_bank_lends_less_at_the_weekend() -> None:
    wd = sum(r["orders_shipped"] for r in _rows("cedarline_group", "distribution_logistics", "EUR",
                                                 date(2026, 11, 11))["dc_throughput_daily"])
    sun = sum(r["orders_shipped"] for r in _rows("cedarline_group", "distribution_logistics", "EUR",
                                                  date(2026, 11, 8))["dc_throughput_daily"])
    assert sun < wd * 0.15
    bank = lambda d: sum(r["loans"] for r in _rows("sahra_gulf_bank", "banking", "USD", d)["loan_origination_daily"])  # noqa: E731
    assert bank(date(2026, 11, 7)) < bank(date(2026, 11, 11)) * 0.4


def test_wells_decline_over_the_year() -> None:
    oil = lambda d: sum(r["oil_bbl"] for r in _rows("qarnet_energy_group", "oil_gas_upstream", "AED", d)[  # noqa: E731
        "well_production_daily"])
    assert oil(date(2026, 12, 1)) < oil(date(2026, 2, 1))


def test_market_parse_skips_days_without_trading() -> None:
    s = market.SERIES["brent"]
    assert market.parse(s, b"observation_date,DCOILBRENTEU\n2026-11-10,90.16\n2026-11-11,.\n") == [
        (date(2026, 11, 10), 90.16)]
    fx = market.parse(market.SERIES["eurusd"], b'{"rates":{"2026-11-12":{"USD":1.1081}}}')
    assert fx == [(date(2026, 11, 12), 1.1081)]
