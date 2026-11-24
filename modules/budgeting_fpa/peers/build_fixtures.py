"""Build the peer fixtures: real SEC companyfacts for two baskets, plus the synthetic set.

    python -m modules.budgeting_fpa.peers.build_fixtures --out modules/budgeting_fpa/peers/fixtures

Real data (``<out>/sec_real/``): for each basket member the ticker is looked up in
SEC's ``company_tickers.json`` (the CIK used is the one SEC returns; the expected
CIK is only cross-checked), ``companyfacts`` is fetched once, and a compact JSON
keeps ONLY the facts the catalogue needs for fiscal years 2021-2025 (plus fiscal
2020, the base year for growth and opening balances), every row as reported with
its accn/form/filed/tag. Every real row is ``synthetic: false``,
``review_status: "not_reviewed"``, ``extraction_status: "extracted_xbrl"``.

A member whose ticker is missing, whose SEC title does not match, whose
companyfacts cannot be fetched, or which reports no revenue for the years is
dropped, and the manifest says why. Requests: 1 ticker map + 1 per member, at most
5 per second (ADR-FPA-012). Nothing is fetched on import.

Synthetic data (``<out>/synthetic_peers.json``) is written by :mod:`.synthetic`,
offline, as a separate file.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .catalog import CANONICAL_CONCEPTS, METRIC_DEFINITION_VERSION, catalogue_tags
from .normalize import ANNUAL_FORMS, annual_fiscal_year, derive_fiscal_year_end, normalize_fixture
from .sec import (
    MAX_REQUESTS_PER_SECOND,
    TICKERS_URL,
    SecClient,
    SecError,
    company_facts_url,
    iter_company_facts,
    parse_ticker_map,
)

FIRST_YEAR = 2021
LAST_YEAR = 2025
REAL_DIR = "sec_real"
MANIFEST = "manifest.json"
DATASET = "sec_edgar_companyfacts"
REVIEW_STATUS = "not_reviewed"
EXTRACTION_STATUS = "extracted_xbrl"
TERMS = (
    "Public information disseminated by the US SEC through its EDGAR APIs; the figures are "
    "reported by the issuers in their filings. Access follows SEC fair access: identifying "
    "User-Agent, at most 5 requests/second here (SEC limit 10/s), cached, no unbounded crawling. "
    "Only the facts the KPI catalogue needs are kept, not the full responses. A software licence "
    "of any parsing tool grants no rights over data."
)


@dataclass(frozen=True)
class Member:
    ticker: str
    name_fragment: str  # must occur in SEC's title for the ticker
    expected_cik: int  # cross-check only; SEC's ticker map is authoritative
    review_notes: tuple[str, ...] = ()  # comparability questions for the human reviewer


@dataclass(frozen=True)
class Basket:
    basket_id: str
    sector: str
    name: str
    for_company: str
    members: tuple[Member, ...]


BASKETS: tuple[Basket, ...] = (
    Basket(
        "us_distribution_logistics_v1", "distribution_logistics",
        "US-listed distribution & logistics (SEC XBRL)",
        "Cedarline Group (fictional demo tenant)",
        (
            Member("GXO", "GXO", 1852244),
            Member("CHRW", "ROBINSON", 1043277),
            Member("EXPD", "EXPEDITORS", 746515),
            Member("R", "RYDER", 85961, (
                "This company is asset-heavy (fleet leasing and supply chain); capital intensity differs from "
                "asset-light brokers - the reviewer decides eligibility per KPI.",
            )),
            Member("HUBG", "HUB GROUP", 940942),
        ),
    ),
    Basket(
        "us_oil_gas_upstream_v1", "oil_gas_upstream",
        "US-listed oil & gas exploration and production (SEC XBRL)",
        "Qarnet Energy Group (fictional demo tenant)",
        (
            Member("COP", "CONOCOPHILLIPS", 1163165),
            Member("EOG", "EOG", 821189),
            Member("DVN", "DEVON", 1090012),
            Member("OXY", "OCCIDENTAL", 797468, (
                "This company also reports chemical and midstream segments; spec K4: no pooled "
                "upstream percentiles where upstream cannot be separated - the reviewer decides eligibility.",
            )),
            Member("APA", "APA", 1841666),
        ),
    ),
)


def _concepts_by_tag() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for concept in CANONICAL_CONCEPTS.values():
        for cand in concept.candidates:
            for tag in cand.tags:
                out.setdefault(tag, [])
                if concept.concept_id not in out[tag]:
                    out[tag].append(concept.concept_id)
    return out


def extract_facts(doc: dict[str, Any], first_year: int, last_year: int) -> tuple[list[dict[str, Any]], str | None]:
    """The catalogue's annual facts for fiscal years first_year-1 .. last_year, as rows."""
    raw = list(
        iter_company_facts(doc, taxonomies={"us-gaap"}, concepts=catalogue_tags(), forms=ANNUAL_FORMS)
    )
    fye = derive_fiscal_year_end(raw)
    by_tag = _concepts_by_tag()
    rows: list[dict[str, Any]] = []
    for f in raw:
        fy = annual_fiscal_year(f, fye)
        if fy is None or not (first_year - 1 <= fy <= last_year):
            continue
        row = f.to_dict()
        row.update(
            fiscal_year=fy,
            canonical_concepts=by_tag.get(f.concept, []),
            synthetic=False,
            review_status=REVIEW_STATUS,
            extraction_status=EXTRACTION_STATUS,
        )
        rows.append(row)
    rows.sort(key=lambda r: (r["concept"], r["unit"], r["end"], r["start"] or "", r["filed"] or "", r["accn"] or ""))
    return rows, fye


def _coverage(doc: dict[str, Any], years: Iterable[int]) -> dict[str, list[int]]:
    company = normalize_fixture(doc)
    out: dict[str, list[int]] = {}
    for concept in CANONICAL_CONCEPTS:
        hit = [y for y in years if company.get(concept, y) is not None]
        out[concept] = hit
    return out


def _write_json(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=False, ensure_ascii=False) + "\n", "utf-8")


def build_real(
    out_dir: Path,
    client: SecClient,
    *,
    baskets: Iterable[Basket] = BASKETS,
    first_year: int = FIRST_YEAR,
    last_year: int = LAST_YEAR,
    log=print,
) -> dict[str, Any]:
    years = list(range(first_year, last_year + 1))
    real_dir = out_dir / REAL_DIR
    from_cache = 0
    tickers_resp = client.company_tickers()
    from_cache += tickers_resp.from_cache
    tickers = parse_ticker_map(tickers_resp.json())
    manifest: dict[str, Any] = {
        "dataset": DATASET,
        "synthetic": False,
        "review_status": REVIEW_STATUS,
        "extraction_status": EXTRACTION_STATUS,
        "label": "REAL SEC EDGAR XBRL facts - extracted, NOT reviewed until a person reviews them in the app",
        "generator": "modules.budgeting_fpa.peers.build_fixtures",
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "fiscal_years_requested": years,
        "base_year_kept": first_year - 1,
        "user_agent": "default (FrontierFinance-PeerBenchmark/0.1, organisational demo contact)"
        if client.user_agent_is_default else "custom (SEC_EDGAR_USER_AGENT; value not recorded)",
        "rate_limit_requests_per_second": MAX_REQUESTS_PER_SECOND,
        "terms": TERMS,
        "ticker_map": {
            "url": TICKERS_URL,
            "sha256": tickers_resp.sha256,
            "fetched_at": tickers_resp.fetched_at,
        },
        "baskets": [],
    }
    for basket in baskets:
        entry_out: dict[str, Any] = {
            "basket_id": basket.basket_id,
            "sector": basket.sector,
            "name": basket.name,
            "for_company": basket.for_company,
            "members": [],
            "dropped": [],
        }
        for member in basket.members:
            entry = tickers.get(member.ticker)
            if entry is None:
                entry_out["dropped"].append({"ticker": member.ticker, "reason": "ticker not in SEC company_tickers.json"})
                log(f"drop {member.ticker}: ticker missing")
                continue
            if member.name_fragment.upper() not in entry.title.upper():
                entry_out["dropped"].append(
                    {"ticker": member.ticker, "reason": f"SEC title {entry.title!r} does not match "
                                                        f"expected issuer {member.name_fragment!r}"}
                )
                log(f"drop {member.ticker}: title mismatch {entry.title!r}")
                continue
            try:
                resp = client.company_facts(entry.cik)
            except SecError as exc:
                entry_out["dropped"].append({"ticker": member.ticker, "cik": entry.cik10, "reason": str(exc)})
                log(f"drop {member.ticker}: {exc}")
                continue
            from_cache += resp.from_cache
            doc = resp.json()
            facts, fye = extract_facts(doc, first_year, last_year)
            company = {
                "company_id": f"sec-cik-{entry.cik10}",
                "issuer_name": doc.get("entityName") or entry.title,
                "ticker": member.ticker,
                "ticker_map_title": entry.title,
                "cik": entry.cik10,
                "cik_check": "matches expected CIK" if entry.cik == member.expected_cik
                else f"differs from expected {member.expected_cik}; SEC ticker map used",
                "sector": basket.sector,
                "basket_id": basket.basket_id,
                "fiscal_year_end": fye,
                "synthetic": False,
                "review_notes": list(member.review_notes),
            }
            file_doc = {
                "dataset": DATASET,
                "synthetic": False,
                "review_status": REVIEW_STATUS,
                "extraction_status": EXTRACTION_STATUS,
                "company": company,
                "source": {
                    "document_url": company_facts_url(entry.cik),
                    "fetched_at": resp.fetched_at,
                    "document_hash": resp.sha256,
                    "hash_algorithm": "sha256 of the full companyfacts response body",
                    "response_bytes": len(resp.body),
                    "terms": TERMS,
                },
                "fiscal_years_requested": years,
                "facts": facts,
            }
            coverage = _coverage(file_doc, years)
            if not coverage.get("revenue"):
                entry_out["dropped"].append(
                    {"ticker": member.ticker, "cik": entry.cik10,
                     "reason": f"no revenue fact (catalogue tags) for FY{first_year}-{last_year} in companyfacts"}
                )
                log(f"drop {member.ticker}: no revenue facts")
                continue
            covered = sorted({y for ys in coverage.values() for y in ys})
            file_doc["fiscal_years_covered"] = covered
            file_doc["coverage"] = coverage
            rel = f"{REAL_DIR}/{member.ticker}.json"
            _write_json(out_dir / rel, file_doc)
            entry_out["members"].append(
                {
                    "ticker": member.ticker,
                    "cik": entry.cik10,
                    "issuer_name": company["issuer_name"],
                    "file": rel,
                    "fiscal_year_end": fye,
                    "fiscal_years_covered": covered,
                    "facts": len(facts),
                    "cik_check": company["cik_check"],
                }
            )
            log(f"kept {member.ticker} ({company['issuer_name']}, CIK {entry.cik10}): "
                f"{len(facts)} facts, FY {covered}")
        manifest["baskets"].append(entry_out)
    manifest["requests_sent_this_run"] = client.request_count
    manifest["responses_from_cache_this_run"] = from_cache
    manifest["fetch_note"] = (
        "Each source's fetched_at is when SEC served it; a rebuild from the on-disk cache sends no request."
    )
    _write_json(real_dir / MANIFEST, manifest)
    return manifest


def load_real_fixtures(fixtures_dir: str | Path) -> list[dict[str, Any]]:
    """Every real company document listed in the manifest (offline)."""
    base = Path(fixtures_dir)
    manifest = json.loads((base / REAL_DIR / MANIFEST).read_text("utf-8"))
    docs = []
    for basket in manifest["baskets"]:
        for member in basket["members"]:
            docs.append(json.loads((base / member["file"]).read_text("utf-8")))
    return docs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path, help="fixtures directory")
    parser.add_argument("--cache-dir", type=Path, default=None,
                        help="optional on-disk cache of SEC responses (full responses; not a fixture)")
    parser.add_argument("--first-year", type=int, default=FIRST_YEAR)
    parser.add_argument("--last-year", type=int, default=LAST_YEAR)
    parser.add_argument("--skip-real", action="store_true", help="only write the synthetic set (offline)")
    parser.add_argument("--skip-synthetic", action="store_true", help="only fetch the real set")
    args = parser.parse_args(argv)

    if not args.skip_synthetic:
        from .synthetic import write_synthetic

        path = write_synthetic(args.out)
        print(f"wrote synthetic peer set {path}")
    if not args.skip_real:
        with SecClient(args.cache_dir) as client:
            manifest = build_real(args.out, client, first_year=args.first_year, last_year=args.last_year)
        print(f"SEC requests sent: {manifest['requests_sent_this_run']} "
              f"(from cache: {manifest['responses_from_cache_this_run']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
