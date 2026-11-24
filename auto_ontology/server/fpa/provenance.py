"""Provenance tiers of finance data (master fix S01-R-10): where a figure's rows came from, shown on every surface that
renders them, never upgraded silently. Evidence: docs/data/FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md §4.

Order of trust, lowest first. A tier is only raised by evidence (a pipeline run, a quality certificate, an approval),
never by a label.
"""

from __future__ import annotations

from typing import Any

UNVERIFIED = "UNVERIFIED"  # nobody has checked where the rows came from
DIRECT_WAREHOUSE_FIXTURE = "DIRECT_WAREHOUSE_FIXTURE"  # written straight into the warehouse by a generator
SOURCE_DOCUMENT = "SOURCE_DOCUMENT"  # read from a document (a proposed assumption, never a booked fact)
SOURCE_ERP_SIMULATED = "SOURCE_ERP_SIMULATED"  # extracted from a separate simulated ERP source by a pipeline run
DERIVED_VALIDATED = "DERIVED_VALIDATED"  # derived by a pipeline run and passed every hard quality check
APPROVED_FINANCE = "APPROVED_FINANCE"  # a certified data-product version approved by named people

TIERS = (UNVERIFIED, DIRECT_WAREHOUSE_FIXTURE, SOURCE_DOCUMENT, SOURCE_ERP_SIMULATED, DERIVED_VALIDATED,
         APPROVED_FINANCE)
LABELS = {
    UNVERIFIED: "Origin not verified",
    DIRECT_WAREHOUSE_FIXTURE: "Demo data loaded straight into the warehouse",
    SOURCE_DOCUMENT: "From a document",
    SOURCE_ERP_SIMULATED: "Extracted from a simulated ERP",
    DERIVED_VALIDATED: "Pipeline-derived, quality checks passed",
    APPROVED_FINANCE: "Certified by Finance",
}

# what the runtime inventory established for each organisation's warehouse (12 Nov 2026): no ETL run exists anywhere,
# the FP&A warehouses are written by modules/budgeting_fpa/data/fixtures/generate.py --load
_WAREHOUSE: dict[str, str] = {
    "qarnet_energy_group": DIRECT_WAREHOUSE_FIXTURE,
    "cedarline_group": DIRECT_WAREHOUSE_FIXTURE,
    "demo_mena_energy_001": DIRECT_WAREHOUSE_FIXTURE,
    "sahra_gulf_bank": DIRECT_WAREHOUSE_FIXTURE,
}


def warehouse_tier(tenant_id: str) -> str:
    """The tier of the organisation's warehouse facts; an unknown organisation is UNVERIFIED, never trusted."""
    return _WAREHOUSE.get(tenant_id, UNVERIFIED)


def describe(tenant_id: str) -> dict[str, Any]:
    tier = warehouse_tier(tenant_id)
    return {"tier": tier, "label": LABELS[tier], "certified": tier == APPROVED_FINANCE,
            "etl_verified": tier in (SOURCE_ERP_SIMULATED, DERIVED_VALIDATED, APPROVED_FINANCE),
            "evidence": "docs/data/FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md §4"}
