"""Provenance tiers (fpa/provenance.py): the FP&A warehouses are demo fixtures, never reported as ETL or certified."""

from __future__ import annotations

from auto_ontology.server.fpa import provenance as pv


def test_fpa_warehouses_are_direct_fixtures() -> None:
    for t in ("qarnet_energy_group", "cedarline_group"):
        d = pv.describe(t)
        assert d["tier"] == pv.DIRECT_WAREHOUSE_FIXTURE
        assert d["certified"] is False and d["etl_verified"] is False


def test_unknown_tenant_is_unverified() -> None:
    assert pv.warehouse_tier("nobody") == pv.UNVERIFIED


def test_every_tier_has_a_label_and_order() -> None:
    assert set(pv.LABELS) == set(pv.TIERS)
    assert pv.TIERS.index(pv.UNVERIFIED) < pv.TIERS.index(pv.APPROVED_FINANCE)
