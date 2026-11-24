"""Pure steps of the Qarnet GL pipeline: checksums, signs, balance, mapping and the equivalence hash."""

from __future__ import annotations

from decimal import Decimal

import pytest

from auto_ontology.data_ops import etl
from auto_ontology.data_ops.sap_sim import CLEARING

H = [
    {
        "bukrs": "COR",
        "belnr": "1",
        "gjahr": 2025,
        "monat": 1,
        "budat": "2025-01-31",
        "waers": "AED",
        "xblnr": "JE-COR-2025-01",
        "cpudt": "2025-02-02T17:00:00Z",
    }
]
L = [
    {
        "bukrs": "COR",
        "belnr": "1",
        "gjahr": 2025,
        "buzei": 1,
        "hkont": "610000",
        "kostl": "COR-GNA",
        "prctr": "COR",
        "shkzg": "S",
        "dmbtr": Decimal("10.00"),
    },
    {
        "bukrs": "COR",
        "belnr": "1",
        "gjahr": 2025,
        "buzei": 900,
        "hkont": CLEARING,
        "kostl": None,
        "prctr": None,
        "shkzg": "H",
        "dmbtr": Decimal("10.00"),
    },
]
MAPS = {
    "le": {"COR": "oe-cor"},
    "bu": {"COR": "ob-cor"},
    "cc": {"COR-GNA": "occ-cor-gna"},
    "acct": {"610000": "gl-610000"},
    "line": {"gl-610000": "other_opex"},
}


def test_checksum_is_order_independent_and_change_sensitive() -> None:
    assert etl.checksum(H, L) == etl.checksum(H, list(reversed(L)))
    changed = [dict(L[0], dmbtr=Decimal("10.01")), L[1]]
    assert etl.checksum(H, changed) != etl.checksum(H, L)


def test_debit_credit_sign() -> None:
    assert etl.amount_dc("S", Decimal("5")) == Decimal("5")
    assert etl.amount_dc("H", Decimal("5")) == Decimal("-5")
    with pytest.raises(ValueError):
        etl.amount_dc("X", Decimal("1"))


def test_balanced_and_unbalanced_documents() -> None:
    assert etl.unbalanced(L) == []
    assert etl.unbalanced(L[:1]) == ["COR/1/2025"]


def test_silver_drops_clearing_and_maps_codes() -> None:
    rows, bad = etl.to_silver(H, L, MAPS, "b1")
    assert bad == [] and len(rows) == 1
    r = rows[0]
    assert (r["le_id"], r["bu_id"], r["cc_id"], r["acct_id"]) == (
        "oe-cor",
        "ob-cor",
        "occ-cor-gna",
        "gl-610000",
    )
    assert (
        r["amount_dc"] == Decimal("10.00")
        and r["period_key"] == "2025-01"
        and r["journal_id"] == "JE-COR-2025-01"
    )


def test_unmapped_code_is_reported_never_defaulted() -> None:
    rows, bad = etl.to_silver(H, [dict(L[0], kostl="NOPE")], MAPS, "b1")
    assert rows == [] and bad == ["COR/1/1"]


def test_business_hash_ignores_order_and_source_system() -> None:
    a = {
        "period": "2025-01",
        "entity_id": "e",
        "bu_id": "b",
        "cost_center_id": "c",
        "account_id": "a",
        "line": "revenue",
        "amount": Decimal("1.50"),
        "source_record_id": "J/1",
        "currency": "AED",
        "source_system": "X",
    }
    b = dict(a, source_record_id="J/2", amount=Decimal("2"))
    assert etl.business_hash([a, b]) == etl.business_hash(
        [b, dict(a, source_system="Y", amount=Decimal("1.5"))]
    )
