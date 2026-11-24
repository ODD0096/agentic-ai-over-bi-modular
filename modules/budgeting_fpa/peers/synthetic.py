"""The synthetic peer set: fictional companies for UI fixtures and tests (ADR-FPA-008).

Five fictional distribution/logistics peers and five fictional upstream peers. Every
name ends in "(synthetic)" and none is (to our knowledge) a real listed company.
Facts are generated deterministically from a seed, carry ``synthetic: true`` and
``review_status: "synthetic_fixture"``, and have no CIK, no accession number and no
URL. They live in their own file (``synthetic_peers.json``) and are never pooled
with the real SEC set (:class:`~.normalize.MixedPeerSetError`).

A few cases are built in on purpose, so the screens can show them:

* ``syn-dl-03`` is asset-light: no inventory and no COGS (DIO/DPO are N/A).
* ``syn-dl-05`` has no receivables for fiscal 2020 (DSO 2021 is N/A: no opening balance).
* ``syn-up-02`` has an operating loss in fiscal 2020 (negative EBITDA: Net debt/EBITDA N/A).
* ``syn-up-04`` has a 30 June fiscal year end (excluded against a 31 December basis).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .catalog import CANONICAL_CONCEPTS
from .normalize import SYNTHETIC_FORM, SYNTHETIC_TAXONOMY

SYNTHETIC_SEED = 20261112
FIXTURE_VERSION = "peer-synthetic-1"
FILE_NAME = "synthetic_peers.json"
REVIEW_STATUS = "synthetic_fixture"
EXTRACTION_STATUS = "generated_synthetic"
YEARS = tuple(range(2020, 2026))
LABEL = (
    "SYNTHETIC - fictional peers generated for UI fixtures and tests. Not real companies, "
    "not SEC data, not for benchmarking decisions. Never pooled with the real SEC set."
)

# The tag each canonical concept is written under (the first catalogue candidate).
_TAG = {cid: c.candidates[0].tags[0] for cid, c in CANONICAL_CONCEPTS.items() if c.candidates}


@dataclass(frozen=True)
class SyntheticCompany:
    company_id: str
    name: str
    sector: str
    fiscal_year_end: str = "12-31"
    has_inventory: bool = True
    has_cogs: bool = True
    missing: tuple[tuple[str, int], ...] = ()  # (concept, fiscal_year) left out on purpose
    loss_years: tuple[int, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)


COMPANIES: tuple[SyntheticCompany, ...] = (
    SyntheticCompany("syn-dl-01", "Brackenfield Freight Co. (synthetic)", "distribution_logistics"),
    SyntheticCompany("syn-dl-02", "Tessaline Distribution Partners (synthetic)", "distribution_logistics"),
    SyntheticCompany("syn-dl-03", "Quorvane Brokerage Lines (synthetic)", "distribution_logistics",
                     has_inventory=False, has_cogs=False,
                     notes=("asset-light: no inventory, no COGS subtotal (DIO and DPO N/A)",)),
    SyntheticCompany("syn-dl-04", "Halvemark Carriers (synthetic)", "distribution_logistics"),
    SyntheticCompany("syn-dl-05", "Velmorra Logistics (synthetic)", "distribution_logistics",
                     missing=(("receivables", 2020),),
                     notes=("no receivables for fiscal 2020 (DSO 2021 N/A: no opening balance)",)),
    SyntheticCompany("syn-up-01", "Saltreach Petroleum (synthetic)", "oil_gas_upstream"),
    SyntheticCompany("syn-up-02", "Duneveil Energy (synthetic)", "oil_gas_upstream", loss_years=(2020,),
                     notes=("operating loss in fiscal 2020 (negative EBITDA: Net debt/EBITDA N/A)",)),
    SyntheticCompany("syn-up-03", "Kestrovar Oil & Gas (synthetic)", "oil_gas_upstream"),
    SyntheticCompany("syn-up-04", "Marrowind Upstream (synthetic)", "oil_gas_upstream", fiscal_year_end="06-30",
                     notes=("fiscal year ends 30 June (not comparable with a 31 December basis)",)),
    SyntheticCompany("syn-up-05", "Thornquill Exploration (synthetic)", "oil_gas_upstream"),
)

BASKETS = (
    {"basket_id": "synthetic_distribution_logistics_v1", "sector": "distribution_logistics",
     "name": "Synthetic distribution & logistics peers", "for_company": "Cedarline Group (fictional demo tenant)"},
    {"basket_id": "synthetic_oil_gas_upstream_v1", "sector": "oil_gas_upstream",
     "name": "Synthetic upstream oil & gas peers", "for_company": "Qarnet Energy Group (fictional demo tenant)"},
)

# Ranges the generator draws from (fractions of revenue unless stated).
PROFILES: dict[str, dict[str, tuple[float, float]]] = {
    "distribution_logistics": {
        "revenue": (2.0e9, 12.0e9), "growth": (-0.06, 0.12), "op_margin": (0.025, 0.08),
        "da": (0.02, 0.05), "capex": (0.015, 0.05), "cfo_conv": (0.7, 1.1), "debt_x_ebitda": (0.5, 2.5),
        "cash": (0.03, 0.09), "ar_days": (35, 60), "cogs": (0.78, 0.9), "ap_days": (25, 50),
        "inv_days": (6, 25), "assets": (0.55, 1.0), "cur_liab": (0.18, 0.3), "ni_of_oi": (0.6, 0.75),
    },
    "oil_gas_upstream": {
        "revenue": (3.0e9, 25.0e9), "growth": (-0.25, 0.35), "op_margin": (0.15, 0.4),
        "da": (0.15, 0.3), "capex": (0.25, 0.5), "cfo_conv": (0.8, 1.0), "debt_x_ebitda": (0.3, 1.5),
        "cash": (0.03, 0.1), "ar_days": (30, 55), "cogs": (0.3, 0.5), "ap_days": (40, 80),
        "inv_days": (10, 30), "assets": (2.0, 3.5), "cur_liab": (0.12, 0.25), "ni_of_oi": (0.65, 0.8),
    },
}


def _period(fiscal_year: int, fye: str) -> tuple[str, str]:
    month, day = int(fye[:2]), int(fye[3:5])
    end = f"{fiscal_year:04d}-{month:02d}-{day:02d}"
    if (month, day) == (12, 31):
        start = f"{fiscal_year:04d}-01-01"
    else:
        start_month = month % 12 + 1
        start_year = fiscal_year - 1 if start_month > month else fiscal_year
        start = f"{start_year:04d}-{start_month:02d}-01"
    return start, end


def _row(company: SyntheticCompany, concept: str, fy: int, value: float) -> dict[str, Any]:
    c = CANONICAL_CONCEPTS[concept]
    start, end = _period(fy, company.fiscal_year_end)
    duration = c.period_type == "duration"
    tag = _TAG[concept]
    return {
        "taxonomy": SYNTHETIC_TAXONOMY,
        "concept": tag,
        "unit": "USD",
        "value": int(round(value / 1000.0)) * 1000,
        "start": start if duration else None,
        "end": end,
        "fy": fy,
        "fp": "FY",
        "form": SYNTHETIC_FORM,
        "filed": None,
        "accn": None,
        "frame": None,
        "period_type": "duration" if duration else "instant",
        "fiscal_year": fy,
        "canonical_concepts": [concept],
        "synthetic": True,
        "review_status": REVIEW_STATUS,
        "extraction_status": EXTRACTION_STATUS,
        "fixture_id": f"{company.company_id}:{concept}:{fy}",
    }


def _company_doc(company: SyntheticCompany, rng: random.Random) -> dict[str, Any]:
    prof = PROFILES[company.sector]

    def draw(key: str) -> float:
        lo, hi = prof[key]
        return rng.uniform(lo, hi)

    base = {k: draw(k) for k in prof if k not in ("revenue", "growth")}
    revenue = draw("revenue")
    facts: list[dict[str, Any]] = []
    for i, fy in enumerate(YEARS):
        if i:
            revenue *= 1.0 + draw("growth")

        def jitter(key: str, spread: float = 0.12) -> float:
            return base[key] * rng.uniform(1.0 - spread, 1.0 + spread)

        op_margin = jitter("op_margin")
        if fy in company.loss_years:
            op_margin = -1.6 * base["da"]  # an operating loss deeper than D&A: EBITDA < 0
        oi = revenue * op_margin
        da = revenue * jitter("da")
        ebitda = oi + da
        values: dict[str, float] = {
            "revenue": revenue,
            "operating_income": oi,
            "depreciation_amortization": da,
            "capex": revenue * jitter("capex"),
            "operating_cash_flow": max(ebitda, revenue * 0.01) * jitter("cfo_conv", 0.08),
            "total_debt": max(ebitda, revenue * base["da"]) * jitter("debt_x_ebitda", 0.1),
            "cash": revenue * jitter("cash"),
            "receivables": revenue * jitter("ar_days", 0.08) / 365.0,
            "total_assets": revenue * jitter("assets", 0.05),
            "current_liabilities": revenue * jitter("cur_liab", 0.08),
            "net_income": oi * jitter("ni_of_oi", 0.05),
        }
        cogs = revenue * jitter("cogs", 0.03)
        if company.has_cogs:
            values["cogs"] = cogs
            values["payables"] = cogs * jitter("ap_days", 0.08) / 365.0
        else:
            values["payables"] = revenue * 0.8 * jitter("ap_days", 0.08) / 365.0
        if company.has_inventory:
            values["inventory"] = cogs * jitter("inv_days", 0.1) / 365.0
        for concept, value in values.items():
            if (concept, fy) in company.missing:
                continue
            facts.append(_row(company, concept, fy, value))
    return {
        "dataset": "synthetic_peer_fixture",
        "synthetic": True,
        "review_status": REVIEW_STATUS,
        "extraction_status": EXTRACTION_STATUS,
        "company": {
            "company_id": company.company_id,
            "name": company.name,
            "sector": company.sector,
            "basket_id": f"synthetic_{company.sector}_v1",
            "fiscal_year_end": company.fiscal_year_end,
            "cik": None,
            "ticker": None,
            "synthetic": True,
            "notes": list(company.notes),
        },
        "source": {"document_url": None, "document_hash": None, "generator": __name__,
                   "seed": SYNTHETIC_SEED, "fixture_version": FIXTURE_VERSION},
        "facts": facts,
    }


def generate(seed: int = SYNTHETIC_SEED) -> dict[str, Any]:
    """The whole synthetic set, deterministic for a seed."""
    rng = random.Random(seed)
    return {
        "dataset": "synthetic_peer_fixture",
        "synthetic": True,
        "label": LABEL,
        "review_status": REVIEW_STATUS,
        "seed": seed,
        "fixture_version": FIXTURE_VERSION,
        "generator": __name__,
        "fiscal_years": list(YEARS),
        "baskets": [dict(b) for b in BASKETS],
        "companies": [_company_doc(c, rng) for c in COMPANIES],
    }


def write_synthetic(out_dir: str | Path, seed: int = SYNTHETIC_SEED) -> Path:
    path = Path(out_dir) / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(generate(seed), indent=1, ensure_ascii=False) + "\n", "utf-8")
    return path


def load_synthetic(fixtures_dir: str | Path) -> dict[str, Any]:
    return json.loads((Path(fixtures_dir) / FILE_NAME).read_text("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the synthetic peer fixture (offline).")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=SYNTHETIC_SEED)
    args = parser.parse_args(argv)
    print(f"wrote {write_synthetic(args.out, args.seed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
