"""Deterministic KPI computation, peer statistics and own-company comparison.

* A KPI is computed per company and fiscal year from normalised facts. A missing
  numerator or denominator, a zero denominator, or a negative denominator where
  the ratio is not meaningful gives ``None`` with the reason - never 0.
* Every value carries its formula and the facts used (tag, accn, period, value).
* Peer statistics (median, P25, P75, min, max, n) are returned ONLY when at least
  ``min_valid_peers`` comparable valid values exist; otherwise the status is
  ``insufficient_peers`` with n and no percentiles (PEER-04).
* A value flagged non-comparable (EBITDA definition mismatch, fiscal year end more
  than 3 months apart, a reviewer's exclusion) leaves the pool with the reason
  (PEER-03). Real and synthetic rows are never pooled (MixedPeerSetError).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable, Mapping, Sequence

from .catalog import (
    AVERAGE,
    CLOSING,
    CORE_KPIS,
    DAYS_IN_YEAR,
    EBITDA_DEFINITION_COMPUTED,
    PERIOD,
    PRIOR_PERIOD,
    MetricDefinition,
    Term,
    get_concept,
    get_metric,
)
from .normalize import ConceptValue, MixedPeerSetError, NormalizedCompany

__all__ = [
    "MixedPeerSetError", "ComparabilityBasis", "compute_kpi", "compute_company_kpis",
    "percentile", "peer_statistics", "build_pool", "benchmark", "own_vs_peers",
    "assert_not_mixed", "fye_gap_days",
]

STATUS_OK = "ok"
STATUS_NA = "not_available"
POOL_OK = "ok"
POOL_INSUFFICIENT = "insufficient_peers"
DEFAULT_MIN_VALID_PEERS = 3
PERCENTILE_METHOD = (
    "linear interpolation between closest ranks (Hyndman-Fan type 7; "
    "numpy.percentile 'linear', Excel PERCENTILE.INC)"
)
FYE_MAX_GAP_DAYS = 92  # "more than 3 months"
REVIEWED_STATUSES = frozenset({"reviewed", "approved"})

_BASIS_LABEL = {
    PERIOD: "fiscal-year value",
    PRIOR_PERIOD: "prior fiscal-year value",
    CLOSING: "year-end balance",
    AVERAGE: "average of opening and closing balance",
}


# ------------------------------------------------------------------ KPI values


def _missing_reason(company: NormalizedCompany, concept_id: str, fy: int, basis: str) -> str:
    concept = get_concept(concept_id)
    if concept.requires_report_extraction:
        return f"{concept_id} for FY{fy}: requires report extraction (not an XBRL fact); not computed"
    tried = ", ".join(company.tried(concept_id)) or "no tag"
    return f"{concept_id} ({_BASIS_LABEL[basis]}) for FY{fy}: not reported under any catalogue tag (tried {tried})"


def _read_term(company: NormalizedCompany, term: Term, fy: int) -> tuple[float | None, list[ConceptValue], list[str]]:
    if term.basis == PERIOD or term.basis == CLOSING:
        wanted = [fy]
    elif term.basis == PRIOR_PERIOD:
        wanted = [fy - 1]
    elif term.basis == AVERAGE:
        wanted = [fy - 1, fy]
    else:  # pragma: no cover - catalogue is validated by tests
        raise ValueError(f"unknown basis {term.basis!r}")
    values: list[ConceptValue] = []
    reasons: list[str] = []
    for year in wanted:
        cv = company.get(term.concept, year)
        if cv is None:
            reasons.append(_missing_reason(company, term.concept, year, term.basis))
        else:
            values.append(cv)
    if reasons:
        return None, values, reasons
    if term.basis == AVERAGE:
        return (values[0].value + values[1].value) / 2.0, values, []
    return values[0].value, values, []


def _input_record(role: str, term: Term, value: float | None, cvs: list[ConceptValue]) -> dict[str, Any]:
    return {
        "role": role,
        "concept": term.concept,
        "basis": term.basis,
        "sign": term.sign,
        "value": value,
        "readings": [
            {
                "fiscal_year": cv.fiscal_year,
                "value": cv.value,
                "candidate": cv.candidate,
                "note": cv.note,
                "alternatives": list(cv.alternatives),
                "facts": [f.provenance() for f in cv.facts],
            }
            for cv in cvs
        ],
    }


def _flags(inputs: list[dict[str, Any]]) -> list[str]:
    flags: list[str] = []
    candidates_by_concept: dict[str, dict[int, str]] = {}
    accns: set[str] = set()
    for item in inputs:
        for reading in item["readings"]:
            if reading["note"]:
                flag = f"{item['concept']}: {reading['note']} ({reading['candidate']})"
                if flag not in flags:
                    flags.append(flag)
            candidates_by_concept.setdefault(item["concept"], {})[reading["fiscal_year"]] = reading["candidate"]
            for fact in reading["facts"]:
                if fact["accn"]:
                    accns.add(fact["accn"])
                if fact["restated"]:
                    flag = (f"{fact['tag']} FY{fact['fiscal_year']}: value differs between filing vintages "
                            f"(latest filed used; {fact['vintage_count']} vintages kept)")
                    if flag not in flags:
                        flags.append(flag)
                if fact["form"] and fact["form"].endswith("/A"):
                    flag = f"{fact['tag']} FY{fact['fiscal_year']}: taken from an amended filing ({fact['form']})"
                    if flag not in flags:
                        flags.append(flag)
    for concept, by_year in candidates_by_concept.items():
        if len(set(by_year.values())) > 1:
            series = "; ".join(f"FY{y}: {c}" for y, c in sorted(by_year.items()))
            flags.append(f"{concept}: tag differs between years ({series})")
    if len(accns) > 1:
        flags.append(f"inputs come from {len(accns)} filings")
    return flags


def _plausibility(metric: MetricDefinition, value: float | None) -> list[str]:
    """Flags (never corrections) for values a reviewer should look at first."""
    if value is None:
        return []
    if metric.unit == "days" and value > DAYS_IN_YEAR:
        return [f"{metric.metric_id} above {DAYS_IN_YEAR} days: check that the base tag covers the whole "
                f"base (e.g. cogs may be one segment's cost of sales)"]
    if metric.metric_id in {"operating_margin", "ebitda_margin"} and abs(value) > 1:
        return [f"{metric.metric_id} beyond +/-100%: check the revenue tag"]
    return []


def compute_kpi(company: NormalizedCompany, metric: MetricDefinition | str, fiscal_year: int) -> dict[str, Any]:
    """One KPI for one company-year, in the PeerKPI fact contract shape (spec M5)."""
    metric = get_metric(metric) if isinstance(metric, str) else metric
    reasons: list[str] = []
    inputs: list[dict[str, Any]] = []
    sums: dict[str, float] = {}
    for role, terms in (("numerator", metric.numerator), ("denominator", metric.denominator)):
        total = 0.0
        complete = True
        for term in terms:
            value, cvs, missing = _read_term(company, term, fiscal_year)
            inputs.append(_input_record(role, term, value, cvs))
            if value is None:
                complete = False
                reasons.extend(missing)
            else:
                total += term.sign * value
        if complete:
            sums[role] = total

    value: float | None = None
    if not reasons:
        den = sums["denominator"]
        if den == 0:
            reasons.append("denominator is zero; ratio not defined")
        elif den < 0 and metric.requires_positive_denominator:
            reasons.append(f"denominator is negative ({den:,.0f}); ratio not meaningful")
        else:
            value = sums["numerator"] / den * metric.multiplier + metric.offset
            if not math.isfinite(value):  # pragma: no cover - defensive
                value, reasons = None, ["result not finite"]

    period_fact = None
    for item in inputs:
        if item["basis"] == PERIOD:
            for reading in item["readings"]:
                if reading["facts"]:
                    period_fact = reading["facts"][0]
                    break
        if period_fact:
            break
    accns = sorted({f["accn"] for i in inputs for r in i["readings"] for f in r["facts"] if f["accn"]})
    tags = []
    for i in inputs:
        for r in i["readings"]:
            for f in r["facts"]:
                label = f"{f['taxonomy']}:{f['tag']}"
                if label not in tags:
                    tags.append(label)

    return {
        "company_id": company.company_id,
        "company_name": company.name,
        "synthetic": company.synthetic,
        "metric_id": metric.metric_id,
        "metric_name": metric.name,
        "fiscal_year": fiscal_year,
        "fiscal_year_end": company.fiscal_year_end,
        "scope": "consolidated",
        "period_start": period_fact["period_start"] if period_fact else None,
        "period_end": period_fact["period_end"] if period_fact else None,
        "filing_id": period_fact["accn"] if period_fact else None,
        "filing_ids": accns,
        "reported_currency": company.currency,
        "reported_value": None,  # computed by us, not a KPI the company reports
        "normalized_value": value,
        "value": value,
        "status": STATUS_OK if value is not None else STATUS_NA,
        "na_reasons": reasons,
        "unit": metric.unit,
        "formula": metric.formula_text,
        "metric_definition_version": metric.definition_version,
        "non_gaap": metric.non_gaap,
        "non_gaap_label": metric.non_gaap_label,
        "ebitda_definition": EBITDA_DEFINITION_COMPUTED if metric.uses_ebitda else None,
        "numerator": sums.get("numerator") if value is not None else None,
        "denominator": sums.get("denominator") if value is not None else None,
        "inputs": inputs,
        "comparability_flags": _flags(inputs) + _plausibility(metric, value),
        "comparability_controls": list(metric.comparability_controls),
        "definition_notes": list(metric.definition_notes),
        "noncomparable_reasons": [],
        "source": {
            "document_url": company.source.get("document_url"),
            "xbrl_concept_or_page": "; ".join(tags) or None,
            "document_hash": company.source.get("document_hash"),
            "fetched_at": company.source.get("fetched_at"),
        },
        "extraction_status": company.extraction_status,
        "review_status": company.review_status,
        "exclusion_reason": None,
    }


def compute_company_kpis(
    company: NormalizedCompany,
    *,
    metrics: Iterable[MetricDefinition] = CORE_KPIS,
    fiscal_years: Iterable[int] | None = None,
) -> list[dict[str, Any]]:
    years = list(fiscal_years) if fiscal_years is not None else company.fiscal_years
    return [compute_kpi(company, m, fy) for m in metrics for fy in years]


# ------------------------------------------------------------------- statistics


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """Type-7 percentile of an already sorted, non-empty sequence (0 <= p <= 1)."""
    if not sorted_values:
        raise ValueError("no values")
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must be within [0, 1]")
    h = (len(sorted_values) - 1) * p
    lo = math.floor(h)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (h - lo) * (sorted_values[hi] - sorted_values[lo])


def peer_statistics(values: Sequence[float], *, min_valid_peers: int = DEFAULT_MIN_VALID_PEERS) -> dict[str, Any]:
    """Median, P25, P75, min, max, n - or ``insufficient_peers`` with n and nothing else."""
    if min_valid_peers < 2:
        raise ValueError("min_valid_peers must be at least 2")
    clean = [float(v) for v in values if v is not None]
    n = len(clean)
    if n < min_valid_peers:
        return {
            "status": POOL_INSUFFICIENT,
            "n_valid": n,
            "min_valid_peers": min_valid_peers,
            "coverage_label": f"{n} valid peer(s); at least {min_valid_peers} needed - no percentiles shown",
        }
    s = sorted(clean)
    return {
        "status": POOL_OK,
        "n_valid": n,
        "min_valid_peers": min_valid_peers,
        "median": percentile(s, 0.5),
        "p25": percentile(s, 0.25),
        "p75": percentile(s, 0.75),
        "min": s[0],
        "max": s[-1],
        "interpolation": PERCENTILE_METHOD,
        "coverage_label": f"{n} valid peers",
    }


# ------------------------------------------------------------- comparability


@dataclass(frozen=True)
class ComparabilityBasis:
    """What a peer value must match to enter the pool (usually the own company's basis)."""

    fiscal_year_end: str | None = "12-31"
    ebitda_definition: str | None = EBITDA_DEFINITION_COMPUTED
    max_fye_gap_days: int = FYE_MAX_GAP_DAYS


def fye_gap_days(a: str, b: str) -> int:
    """Days between two fiscal year ends (MM-DD), the shorter way round the year."""

    def doy(mmdd: str) -> int:
        month, day = int(mmdd[:2]), int(mmdd[3:5])
        return date(2001, month, min(day, 28) if month == 2 else day).timetuple().tm_yday

    gap = abs(doy(a) - doy(b))
    return min(gap, 365 - gap)


def assert_not_mixed(rows: Iterable[Mapping[str, Any]]) -> bool | None:
    """The common ``synthetic`` flag of the rows; raises if real and synthetic are mixed."""
    flags = {bool(r.get("synthetic")) for r in rows}
    if len(flags) > 1:
        raise MixedPeerSetError("real SEC peer data and synthetic peer data may never be pooled together")
    return flags.pop() if flags else None


def exclusion_reasons(row: Mapping[str, Any], basis: ComparabilityBasis | None, *,
                      require_reviewed: bool = False) -> list[str]:
    reasons = [str(r) for r in (row.get("noncomparable_reasons") or [])]
    if basis is not None:
        row_def = row.get("ebitda_definition")
        if row_def is not None and basis.ebitda_definition is not None and row_def != basis.ebitda_definition:
            reasons.append(
                f"EBITDA definition mismatch: value uses {row_def!r}, comparison requires "
                f"{basis.ebitda_definition!r}; not pooled"
            )
        row_fye = row.get("fiscal_year_end")
        if basis.fiscal_year_end and row_fye:
            gap = fye_gap_days(row_fye, basis.fiscal_year_end)
            if gap > basis.max_fye_gap_days:
                reasons.append(
                    f"fiscal year ends {row_fye} vs {basis.fiscal_year_end}: {gap} days apart "
                    f"(more than 3 months); not comparable"
                )
    if require_reviewed and row.get("review_status") not in REVIEWED_STATUSES:
        reasons.append(f"review status {row.get('review_status')!r}: only reviewed values enter this benchmark")
    return reasons


def build_pool(
    rows: Iterable[Mapping[str, Any]],
    metric_id: str,
    fiscal_year: int,
    *,
    basis: ComparabilityBasis | None = None,
    require_reviewed: bool = False,
    exclude_company_ids: Iterable[str] = (),
) -> dict[str, Any]:
    skip = set(exclude_company_ids)
    selected = [
        r for r in rows
        if r["metric_id"] == metric_id and r["fiscal_year"] == fiscal_year and r["company_id"] not in skip
    ]
    synthetic = assert_not_mixed(selected)
    included, excluded, not_available = [], [], []
    for r in sorted(selected, key=lambda r: r["company_id"]):
        who = {"company_id": r["company_id"], "company_name": r.get("company_name")}
        if r.get("status") != STATUS_OK or r.get("value") is None:
            not_available.append({**who, "na_reasons": list(r.get("na_reasons") or ["no value"])})
            continue
        reasons = exclusion_reasons(r, basis, require_reviewed=require_reviewed)
        if reasons:
            excluded.append({**who, "value": r["value"], "exclusion_reasons": reasons})
            continue
        included.append(r)
    return {
        "metric_id": metric_id,
        "fiscal_year": fiscal_year,
        "synthetic": synthetic,
        "included": included,
        "excluded": excluded,
        "not_available": not_available,
    }


def benchmark(
    rows: Iterable[Mapping[str, Any]],
    metric_id: str,
    fiscal_year: int,
    *,
    basis: ComparabilityBasis | None = None,
    min_valid_peers: int = DEFAULT_MIN_VALID_PEERS,
    require_reviewed: bool = False,
    exclude_company_ids: Iterable[str] = (),
) -> dict[str, Any]:
    pool = build_pool(rows, metric_id, fiscal_year, basis=basis, require_reviewed=require_reviewed,
                      exclude_company_ids=exclude_company_ids)
    stats = peer_statistics([r["value"] for r in pool["included"]], min_valid_peers=min_valid_peers)
    metric = get_metric(metric_id)
    return {
        "metric_id": metric_id,
        "metric_name": metric.name,
        "unit": metric.unit,
        "fiscal_year": fiscal_year,
        "metric_definition_version": metric.definition_version,
        "synthetic": pool["synthetic"],
        "benchmark_basis": "reviewed values only" if require_reviewed else "unreviewed preview",
        "n_candidates": len(pool["included"]) + len(pool["excluded"]) + len(pool["not_available"]),
        "statistics": stats,
        "included": [
            {"company_id": r["company_id"], "company_name": r.get("company_name"), "value": r["value"],
             "review_status": r.get("review_status")}
            for r in pool["included"]
        ],
        "excluded": pool["excluded"],
        "not_available": pool["not_available"],
    }


def own_vs_peers(
    own_value: float | None,
    metric_id: str,
    fiscal_year: int,
    peer_rows: Iterable[Mapping[str, Any]],
    *,
    own_company_id: str | None = None,
    own_fiscal_year_end: str | None = "12-31",
    own_ebitda_definition: str = EBITDA_DEFINITION_COMPUTED,
    min_valid_peers: int = DEFAULT_MIN_VALID_PEERS,
    require_reviewed: bool = False,
) -> dict[str, Any]:
    """Own value (passed in) against the compatible peers: delta to median and rank."""
    metric = get_metric(metric_id)
    basis = ComparabilityBasis(
        fiscal_year_end=own_fiscal_year_end,
        ebitda_definition=own_ebitda_definition if metric.uses_ebitda else None,
    )
    bench = benchmark(peer_rows, metric_id, fiscal_year, basis=basis, min_valid_peers=min_valid_peers,
                      require_reviewed=require_reviewed,
                      exclude_company_ids=[own_company_id] if own_company_id else ())
    peers = [p["value"] for p in bench["included"]]
    n = len(peers)
    out: dict[str, Any] = {
        **bench,
        "own_company_id": own_company_id,
        "own_value": own_value,
        "favourable_direction": metric.favourable_direction,
        "delta_to_median": None,
        "rank": None,
        "rank_of": None,
        "rank_label": None,
    }
    if own_value is None:
        out["own_status"] = "own_not_available"
        return out
    out["own_status"] = STATUS_OK
    stats = bench["statistics"]
    if stats["status"] == POOL_OK:
        out["delta_to_median"] = own_value - stats["median"]
    if n:
        if metric.favourable_direction == "lower":
            better = sum(1 for v in peers if v < own_value)
            how = "lower is favourable"
        else:
            better = sum(1 for v in peers if v > own_value)
            how = "higher is favourable" if metric.favourable_direction == "higher" else \
                "ranked by value, no favourable direction"
        out["rank"] = better + 1
        out["rank_of"] = n + 1
        out["rank_label"] = f"Rank {better + 1} of {n + 1} based on {n} compatible peers ({how})"
    return out
