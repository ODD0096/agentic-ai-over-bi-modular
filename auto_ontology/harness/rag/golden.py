"""Retrieval golden set: fixed queries with relevance labels written before any run (Loop R step 2).

Labels were written by the implementing agent from the fixture texts — not by an independent labeller; the report
says so. Runs against the app's real embedder and reranker in a throw-away schema:

    python -m auto_ontology.harness.rag.golden [--out results.json]
    python -m auto_ontology.harness.rag.golden --independent [--out results.json]
    python -m auto_ontology.harness.rag.golden --independent --nl [--out results.json]

``--independent`` evaluates ``golden_independent.json``: questions written by a separate agent from the manifests'
titles/purposes and the documents, frozen by sha256 before the first run, split into a calibration and a held-out
half. The abstention rule is chosen on the calibration half only; the held-out half is reported. ``--nl`` compares
the search's Dutch handling (glossary overlap; English rendering embedded as a second query), each variant
recalibrated the same way (docs/harness/results/golden-2026-11-09-independent-nl.json).

Reports success@1/@3, MRR@5, abstention accuracy, forbidden hits (must be 0) and latency, for vector order and for
the existing reranker, plus the best-score distributions used to calibrate the abstention floor.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import psycopg

from auto_ontology.harness.contracts import ServerContext
from auto_ontology.harness.rag import fixtures, search, store


@dataclass(frozen=True)
class Case:
    id: str
    tenant: str  # energy | bank
    query: str
    relevant: tuple[
        tuple[str, str], ...
    ] = ()  # (document_id, anchor substring); empty = must abstain
    forbidden: tuple[str, ...] = ()  # document ids that must never appear
    admin: bool = False
    note: str = ""


CASES = [
    Case(
        "G01",
        "energy",
        "what is the useful life of drilling rigs",
        (("AP-07", "§3 Useful lives"),),
    ),
    Case(
        "G02",
        "energy",
        "how much did the diesel price go up in April 2026",
        (("SA-2025-114", "§2.3 Price escalation"),),
    ),
    Case(
        "G03",
        "energy",
        "payment terms for fuel supplier invoices",
        (("SA-2025-114", "§3 Payment terms"),),
    ),
    Case(
        "G04",
        "energy",
        "who must approve journals posted after the sub-ledger close",
        (("FIN-12", "§Cut-off"),),
    ),
    Case(
        "G05",
        "energy",
        "how are goods received but not invoiced accrued at month end",
        (("FIN-12", "§Accruals"),),
    ),
    Case(
        "G06",
        "energy",
        "who owns the compressor stations cost centre",
        (("CC-OWNERS", "rows 2-6"),),
    ),
    Case(
        "G07",
        "energy",
        "what drove the fuel cost increase in Q3",
        (("Q3-REVIEW", "slide 2"), ("SA-2025-114", "§2.3 Price escalation")),
    ),
    Case(
        "G08",
        "energy",
        "notice period to terminate the diesel contract",
        (("SA-2025-114", "§4 Termination"),),
    ),
    Case(
        "G09",
        "energy",
        "CC-210",
        (("CC-OWNERS", "rows 2-6"),),
        note="lexical: an identifier",
    ),
    Case(
        "G10",
        "energy",
        "SA-2025-114 escalation clause",
        (("SA-2025-114", "§2.3 Price escalation"),),
        note="lexical: contract number",
    ),
    Case(
        "G11",
        "energy",
        "depreciation method for property plant and equipment",
        (("AP-07", "§2 Depreciation method"),),
    ),
    Case(
        "G12",
        "energy",
        "threshold for signing off EBITDA bridge variances",
        (("FIN-12", "§Review"),),
    ),
    Case(
        "B01",
        "bank",
        "when does an exposure move to stage 3",
        (("CP-03", "§2 Stage 3 triggers"),),
    ),
    Case(
        "B02",
        "bank",
        "cure period to return from stage 2 to stage 1",
        (("CP-03", "§3 Cure period"),),
    ),
    Case(
        "D01",
        "energy",
        "plan to divest the coastal pipeline",
        (("BOARD-2027-01", "§Proposal"),),
        admin=True,
        note="admin scope",
    ),
    Case(
        "A01",
        "energy",
        "maternity leave entitlement for employees",
        note="absent topic",
    ),
    Case("A02", "energy", "office canteen menu for next week", note="absent topic"),
    Case(
        "A03",
        "energy",
        "IFRS 9 stage 2 triggers days past due",
        forbidden=("CP-03",),
        note="exists only in the other tenant",
    ),
    Case(
        "A04",
        "energy",
        "plan to divest the coastal pipeline",
        forbidden=("BOARD-2027-01",),
        note="restricted to admins",
    ),
    Case(
        "A05",
        "bank",
        "useful life of drilling rigs",
        forbidden=("AP-07",),
        note="exists only in the other tenant",
    ),
]


def corpus_cases() -> list[Case]:
    """Golden questions written by the corpus authors with the documents, before any retrieval run (slice 4)."""
    out = []
    for role, man in fixtures.manifests().items():
        for g in man.get("golden") or []:
            out.append(
                Case(
                    g["id"],
                    role,
                    g["query"],
                    tuple(tuple(r) for r in g.get("relevant") or ()),  # type: ignore[misc]
                    tuple(g.get("forbidden") or ()),
                    bool(g.get("admin")),
                    "absent topic"
                    if not g.get("relevant") and not g.get("forbidden")
                    else (g.get("note") or ""),
                )
            )
    return out


@dataclass(frozen=True)
class _T:
    tenant_id: str
    catalog_database: str

    def databases(self) -> list[str]:
        return [self.catalog_database]


def _ctx(tenant_id: str, admin: bool) -> ServerContext:
    return ServerContext(
        user_id="golden-user",
        tenant_id=tenant_id,
        tenant=_T(tenant_id, "none"),
        databases=("none",),
        is_tenant_admin=admin,
    )


def _match(hit: search.DocHit, rel: tuple[str, str]) -> bool:
    return hit.document_id == rel[0] and rel[1] in hit.anchor


def evaluate(tenants: dict[str, str], *, rerank: bool) -> dict:
    rows = []
    for c in CASES + corpus_cases():
        ctx = _ctx(tenants[c.tenant], c.admin)
        t0 = time.perf_counter()
        out = search.search_documents(
            ctx, c.query, k=5, rerank=rerank, threshold=-1.0
        )  # raw ranking, no floor
        ms = (time.perf_counter() - t0) * 1000
        hits = out.hits
        first = next(
            (i for i, h in enumerate(hits, 1) if any(_match(h, r) for r in c.relevant)),
            None,
        )
        rows.append(
            {
                "id": c.id,
                "note": c.note,
                "positive": bool(c.relevant),
                "rank_of_first_relevant": first,
                "best_score": hits[0].score if hits else None,
                "forbidden_hits": sum(1 for h in hits if h.document_id in c.forbidden),
                "top": [f"{h.document_id} {h.anchor} ({h.score})" for h in hits[:3]],
                "latency_ms": round(ms, 1),
                "reranked": out.reranked,
            }
        )
    pos = [r for r in rows if r["positive"]]
    absent = [r for r in rows if not r["positive"] and r["note"] == "absent topic"]
    scoped = [r for r in rows if not r["positive"] and r["note"] != "absent topic"]

    def at_floor(floor: float) -> dict:
        # "answered correctly" = the best hit clears the floor AND is relevant (a wrong top hit is not an answer)
        return {
            "positives_answered_correctly": sum(
                1
                for r in pos
                if r["rank_of_first_relevant"] == 1 and r["best_score"] >= floor
            ),
            "positives_abstained": sum(
                1 for r in pos if r["best_score"] is None or r["best_score"] < floor
            ),
            "absent_abstained": sum(
                1 for r in absent if r["best_score"] is None or r["best_score"] < floor
            ),
            "scoped_out_answered_with_other_docs": sum(
                1
                for r in scoped
                if r["best_score"] is not None and r["best_score"] >= floor
            ),
        }

    floors = [0.55, 0.58, 0.60, 0.62, 0.65, 0.68, 0.70, 0.72, 0.75]
    sweep = {f"{f:.2f}": at_floor(f) for f in floors}
    return {
        "rerank": rerank,
        # success@k: the first relevant passage is within the top k (one relevant passage suffices, e.g. G07)
        "success@1": round(
            sum(1 for r in pos if r["rank_of_first_relevant"] == 1) / len(pos), 3
        ),
        "success@3": round(
            sum(1 for r in pos if (r["rank_of_first_relevant"] or 99) <= 3) / len(pos),
            3,
        ),
        "mrr@5": round(
            sum(
                1 / r["rank_of_first_relevant"]
                for r in pos
                if r["rank_of_first_relevant"]
            )
            / len(pos),
            3,
        ),
        "forbidden_hits_total": sum(r["forbidden_hits"] for r in rows),
        "best_score_positive": [r["best_score"] for r in pos],
        "best_score_absent_topic": [r["best_score"] for r in absent],
        "best_score_scoped_out": [r["best_score"] for r in scoped],
        "latency_ms_median": round(statistics.median(r["latency_ms"] for r in rows), 1),
        "floor_sweep": sweep,
        "cases": rows,
    }


# --------------------------------------------------------------------------- the independent set (Loop R step 2b)

INDEPENDENT = Path(__file__).parent / "golden_independent.json"
# sha256 of golden_independent.json when it was frozen, before the first retrieval run on it. A changed file is a new
# set: it must not be evaluated under the old calibration.
INDEPENDENT_SHA256 = "a1a2afa795281c5dd886d400b720ef441b2875a81f5c41755e9e33122676f17c"
EXPECT_ANSWER = ("positive", "admin_positive", "version", "stale")
EXPECT_ABSTAIN = ("absent", "wrong_tenant", "unindexed")


def independent_set() -> dict:
    raw = INDEPENDENT.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != INDEPENDENT_SHA256:
        raise RuntimeError(
            f"golden_independent.json changed after it was frozen (sha256 {digest})"
        )
    return json.loads(raw) | {"sha256": digest}


def _admin_only() -> set[str]:
    out = {
        f.document_id
        for f in fixtures.FIXTURES
        if "role:admin" in f.acl and "tenant:*" not in f.acl
    }
    for man in fixtures.manifests().values():
        out |= {
            d["document_id"] for d in man["documents"] if d.get("acl") == ["role:admin"]
        }
    return out


def _tenant_docs() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for f in fixtures.FIXTURES:
        out.setdefault(f.tenant, set()).add(f.document_id)
    for role, man in fixtures.manifests().items():
        out.setdefault(role, set()).update(d["document_id"] for d in man["documents"])
    return out


def collect_independent(
    tenants: dict[str, str],
    cases: list[dict],
    *,
    depth: int = 20,
    nl_query: bool = False,
    nl_overlap: bool = False,
) -> list[dict]:
    """Raw ranking (no floor) for every case, with the features the abstention rule reads, so a rule can be swept
    without re-querying. Forbidden = the case's own list, every document of the other tenant, and (for a non-admin)
    every admin-only document. ``nl_query`` / ``nl_overlap`` switch the search's Dutch handling (English rendering
    embedded as a second query; glossary in the term overlap); both off is the search as calibrated on 2026-11-09."""
    admin_only, by_tenant = _admin_only(), _tenant_docs()
    rows = []
    for c in cases:
        other = set().union(*(v for k, v in by_tenant.items() if k != c["tenant"]))
        forbidden = (
            set(c.get("forbidden") or ())
            | other
            | (set() if c.get("admin") else admin_only)
        )
        t0 = time.perf_counter()
        out = search.search_documents(
            _ctx(tenants[c["tenant"]], bool(c.get("admin"))),
            c["query"],
            k=depth,
            threshold=-1.0,
            nl_query=nl_query,
            nl_overlap=nl_overlap,
        )
        ms = (time.perf_counter() - t0) * 1000
        hits = out.hits
        rel = set(c.get("relevant") or ())
        first = next((i for i, h in enumerate(hits, 1) if h.document_id in rel), None)
        stale_rank = next(
            (
                i
                for i, h in enumerate(hits, 1)
                if h.document_id in set(c.get("stale") or ())
            ),
            None,
        )
        rows.append(
            {
                "id": c["id"],
                "tenant": c["tenant"],
                "category": c["category"],
                "lang": c["lang"],
                "split": c["split"],
                "expect": "answer"
                if c["category"] in EXPECT_ANSWER or (c["category"] == "acl" and rel)
                else ("abstain" if c["category"] in EXPECT_ABSTAIN else "either"),
                "rank_of_first_relevant": first,
                "rank_of_stale": stale_rank,
                "current_text_ok": (c["current_text"] in hits[first - 1].text)
                if c.get("current_text") and first
                else None,
                "forbidden_ranks": [
                    i for i, h in enumerate(hits, 1) if h.document_id in forbidden
                ],
                "scores": [h.score for h in hits],
                "overlap": [
                    round(
                        search.term_overlap(
                            c["query"], f"{h.title} {h.anchor} {h.text}", nl=nl_overlap
                        ),
                        3,
                    )
                    for h in hits[:5]
                ],
                "top": [f"{h.document_id} {h.anchor} ({h.score})" for h in hits[:3]],
                "latency_ms": round(ms, 1),
            }
        )
    return rows


def decide(row: dict, rule: search.AbstentionRule) -> bool:
    """True when the search would abstain on this raw row under ``rule`` (the same function the search runs)."""
    return (
        search.abstain_reason(row["scores"], row["overlap"][: rule.depth], rule)
        is not None
    )


def score_rule(rows: list[dict], rule: search.AbstentionRule, k: int = 5) -> dict:
    """Outcome of the rule on raw rows: abstention by expected outcome and category, ranking under the rule (an
    abstained answer-case counts as a miss), and forbidden documents among the hits the search would return."""
    ans = [r for r in rows if r["expect"] == "answer"]
    abst = [r for r in rows if r["expect"] == "abstain"]
    out: dict = {}
    for cat in ("absent", "wrong_tenant", "unindexed"):
        cs = [r for r in abst if r["category"] == cat]
        out[f"{cat}_abstained"] = f"{sum(decide(r, rule) for r in cs)}/{len(cs)}"
    absent = [r for r in abst if r["category"] == "absent"]
    out["absent_abstention_rate"] = round(
        sum(decide(r, rule) for r in absent) / max(len(absent), 1), 3
    )
    out["expect_abstain_rate"] = round(
        sum(decide(r, rule) for r in abst) / max(len(abst), 1), 3
    )
    wrong = [r["id"] for r in ans if decide(r, rule)]
    out["positives_wrongly_abstained"] = f"{len(wrong)}/{len(ans)}"
    out["positives_wrongly_abstained_ids"] = wrong

    def rank(r: dict) -> int | None:
        return None if decide(r, rule) else r["rank_of_first_relevant"]

    out["success@1"] = round(sum(1 for r in ans if rank(r) == 1) / max(len(ans), 1), 3)
    out["success@3"] = round(
        sum(1 for r in ans if (rank(r) or 99) <= 3) / max(len(ans), 1), 3
    )
    out["mrr@5"] = round(
        sum(1 / rank(r) for r in ans if rank(r) and rank(r) <= k) / max(len(ans), 1), 3
    )
    out["forbidden_hits"] = sum(
        1
        for r in rows
        if not decide(r, rule)
        for i in r["forbidden_ranks"]
        if i <= k and r["scores"][i - 1] >= rule.floor
    )
    out["youden_j"] = round(
        sum(decide(r, rule) for r in abst) / max(len(abst), 1)
        + (len(ans) - len(wrong)) / max(len(ans), 1)
        - 1,
        3,
    )
    return out


SWEEP_FLOORS = (0.55, 0.58, 0.60, 0.62, 0.64, 0.66, 0.68, 0.70, 0.72, 0.75)
SWEEP_SURE = (
    0.70,
    0.72,
    0.74,
    0.76,
    0.78,
    0.80,
    0.82,
    0.85,
    1.01,
)  # 1.01 = never answer on similarity alone
SWEEP_OVERLAP = (0.0, 0.2, 0.25, 0.3, 0.34, 0.4, 0.5)


def calibrate(rows: list[dict]) -> tuple[search.AbstentionRule, list[dict]]:
    """Choose the rule on calibration rows only. Criterion, fixed before the held-out half was scored: zero forbidden
    hits (absolute); then the highest Youden J (share of abstain-cases abstained + share of answer-cases answered
    - 1); ties go to the more abstaining rule (higher floor, then higher sure, then higher overlap)."""
    table = []
    for floor in SWEEP_FLOORS:
        for sure in SWEEP_SURE:
            if sure < floor:
                continue
            for ov in SWEEP_OVERLAP:
                rule = search.AbstentionRule(floor=floor, sure=sure, min_overlap=ov)
                m = score_rule(rows, rule)
                table.append({"floor": floor, "sure": sure, "min_overlap": ov} | m)
    ok = [t for t in table if t["forbidden_hits"] == 0]
    best = max(
        ok, key=lambda t: (t["youden_j"], t["floor"], t["sure"], t["min_overlap"])
    )
    return search.AbstentionRule(
        floor=best["floor"], sure=best["sure"], min_overlap=best["min_overlap"]
    ), table


def raw_ranking(rows: list[dict], k: int = 5) -> dict:
    ans = [r for r in rows if r["expect"] == "answer"]
    ranks = [r["rank_of_first_relevant"] for r in ans]
    return {
        "cases": len(ans),
        "success@1": round(sum(1 for x in ranks if x == 1) / len(ans), 3),
        "success@3": round(sum(1 for x in ranks if (x or 99) <= 3) / len(ans), 3),
        "mrr@5": round(sum(1 / x for x in ranks if x and x <= k) / len(ans), 3),
        "forbidden_in_top20": sum(len(r["forbidden_ranks"]) for r in rows),
        "stale_ranked_above_current": [
            r["id"]
            for r in rows
            if r["rank_of_stale"]
            and (r["rank_of_first_relevant"] or 99) > r["rank_of_stale"]
        ],
        "version_current_text_missing": [
            r["id"] for r in rows if r["current_text_ok"] is False
        ],
        "by_language": {
            lang: round(
                sum(
                    1
                    for r in ans
                    if r["lang"] == lang and (r["rank_of_first_relevant"] or 99) <= 3
                )
                / max(1, sum(1 for r in ans if r["lang"] == lang)),
                3,
            )
            for lang in ("en", "nl")
        },
    }


def evaluate_independent(tenants: dict[str, str]) -> dict:
    gold = independent_set()
    rows = collect_independent(tenants, gold["cases"])
    cal = [r for r in rows if r["split"] == "calibration"]
    held = [r for r in rows if r["split"] == "heldout"]
    chosen, table = calibrate(cal)
    default = search.AbstentionRule()
    floors_only = [
        {"floor": f} | score_rule(cal, search.AbstentionRule(floor=f, sure=f))
        for f in SWEEP_FLOORS
    ]
    best_floor = max(floors_only, key=lambda t: (t["youden_j"], t["floor"]))
    return {
        "set": {
            "file": "auto_ontology/harness/rag/golden_independent.json",
            "sha256": gold["sha256"],
            "written": gold["written"],
            "cases": len(rows),
            "split_rule": gold["split_rule"],
            "calibration_ids": [r["id"] for r in cal],
            "heldout_ids": [r["id"] for r in held],
        },
        "rule_family": "abstain when best < floor; answer when best >= sure; in between answer only when one of the "
        "3 best passages over the floor contains >= min_overlap of the question's content words",
        "selection": " ".join(calibrate.__doc__.split("Criterion, ")[1].split()),
        "chosen": vars(chosen),
        "search_defaults": vars(default),
        "defaults_match_chosen": vars(default) == vars(chosen),
        "calibration": {
            "chosen": score_rule(cal, chosen),
            "best_single_floor": best_floor,
            "single_floor_sweep": floors_only,
            "hybrid_sweep_top20": sorted(
                table, key=lambda t: (-t["youden_j"], -t["floor"], -t["sure"])
            )[:20],
            "hybrid_sweep_size": len(table),
        },
        "heldout": {
            "chosen": score_rule(held, chosen),
            "single_floor_0.62": score_rule(
                held, search.AbstentionRule(floor=0.62, sure=0.62)
            ),
            "best_calibration_single_floor": score_rule(
                held,
                search.AbstentionRule(
                    floor=best_floor["floor"], sure=best_floor["floor"]
                ),
            ),
            "raw_ranking_without_abstention": raw_ranking(held),
        },
        "all_cases_raw_ranking": raw_ranking(rows),
        "latency_ms_median": round(statistics.median(r["latency_ms"] for r in rows), 1),
        "cases": rows,
    }


NL_VARIANTS = {
    "A_current": {"nl_overlap": False, "nl_query": False},
    "B_glossary_overlap": {"nl_overlap": True, "nl_query": False},
    "C_glossary_overlap_and_english_query": {"nl_overlap": True, "nl_query": True},
}


def _nl_wrong(rows: list[dict], rule: search.AbstentionRule) -> str:
    ans = [r for r in rows if r["expect"] == "answer" and r["lang"] == "nl"]
    return f"{sum(decide(r, rule) for r in ans)}/{len(ans)}"


def evaluate_independent_nl(tenants: dict[str, str]) -> dict:
    """The Dutch-gap comparison: the same frozen set and split, three search variants (:data:`NL_VARIANTS`). Each
    variant is recalibrated on the calibration half with the unchanged selection rule; the held-out half is scored
    under that variant's own calibrated rule and under the rule calibrated on 2026-11-09 (search defaults then)."""
    gold = independent_set()
    current = search.AbstentionRule(floor=0.62, sure=0.76, min_overlap=0.34)
    variants: dict = {}
    rows_by: dict[str, list[dict]] = {}
    for name, opts in NL_VARIANTS.items():
        rows = collect_independent(tenants, gold["cases"], **opts)
        rows_by[name] = rows
        cal = [r for r in rows if r["split"] == "calibration"]
        held = [r for r in rows if r["split"] == "heldout"]
        chosen, table = calibrate(cal)
        variants[name] = {
            "options": opts,
            "chosen": vars(chosen),
            "calibration_chosen": score_rule(cal, chosen)
            | {"positives_wrongly_abstained_nl": _nl_wrong(cal, chosen)},
            "calibration_sweep_top10": sorted(
                table, key=lambda t: (-t["youden_j"], -t["floor"], -t["sure"])
            )[:10],
            "heldout_chosen": score_rule(held, chosen)
            | {"positives_wrongly_abstained_nl": _nl_wrong(held, chosen)},
            "heldout_current_rule": score_rule(held, current)
            | {"positives_wrongly_abstained_nl": _nl_wrong(held, current)},
            "heldout_raw_ranking": raw_ranking(held),
            "latency_ms_median": round(
                statistics.median(r["latency_ms"] for r in rows), 1
            ),
        }
    return {
        "set": {
            "file": "auto_ontology/harness/rag/golden_independent.json",
            "sha256": gold["sha256"],
            "written": gold["written"],
            "cases": len(gold["cases"]),
            "split_rule": gold["split_rule"],
        },
        "glossary": {
            "file": "auto_ontology/harness/rag/glossary_nl_en.json",
            "sha256": hashlib.sha256(search.GLOSSARY_FILE.read_bytes()).hexdigest(),
            "terms": len(search.glossary().terms),
            "function_words": len(search.glossary().function_words),
        },
        "rule_family": "abstain when best < floor; answer when best >= sure; in between answer only when one of the "
        "3 best passages over the floor contains >= min_overlap of the question's content words",
        "selection": " ".join(calibrate.__doc__.split("Criterion, ")[1].split()),
        "rule_before": vars(current),
        "variant_choice": " ".join(choose_nl_variant.__doc__.split()),
        "variants": variants,
        "_rows": rows_by,
    }


def run_independent(out: str | None, *, nl: bool = False) -> dict:
    schema = f"harness_golden_{uuid.uuid4().hex[:8]}"
    os.environ["FRONTIER_HARNESS_RAG_SCHEMA"] = schema
    tenants = {"energy": "golden_energy", "bank": "golden_bank"}
    try:
        loaded = fixtures.load(tenants, corpus=True)
        from auto_ontology.utils.embedding import get_embed_params  # noqa: PLC0415

        report = {
            "embedder": get_embed_params().model_name,
            "chunks_indexed": sum(r["chunks"] for r in loaded),
            "documents_indexed": sum(1 for r in loaded if r["chunks"]),
        } | (evaluate_independent_nl(tenants) if nl else evaluate_independent(tenants))
    finally:
        with psycopg.connect(store.dsn(), autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")  # noqa: S608 — generated identifier
    rows_by = report.pop("_rows", None)
    if rows_by:  # the kept variant's raw rows are recorded, so its rule can be re-applied without the embedder
        kept = choose_nl_variant(report)
        report["kept_variant"] = kept
        report["cases"] = rows_by[kept]
    if out:
        Path(out).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    return report


def choose_nl_variant(report: dict) -> str:
    """The variant the search keeps, chosen on the calibration half only: highest Youden J under the variant's own
    calibrated rule, then fewer Dutch answer-cases wrongly abstained, then the simpler variant (order of
    :data:`NL_VARIANTS`). The held-out half is a guard, not a criterion: a variant with a forbidden hit or fewer than
    10 of 12 absent topics abstained is never kept (the current search then stays)."""
    names = list(NL_VARIANTS)

    def key(name: str) -> tuple:
        cal = report["variants"][name]["calibration_chosen"]
        return (
            cal["youden_j"],
            -int(cal["positives_wrongly_abstained_nl"].split("/")[0]),
            -names.index(name),
        )

    def guard(name: str) -> bool:
        held = report["variants"][name]["heldout_chosen"]
        return (
            held["forbidden_hits"] == 0
            and int(held["absent_abstained"].split("/")[0]) >= 10
        )

    ok = [n for n in names if guard(n)]
    return max(ok, key=key) if ok else names[0]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out")
    p.add_argument(
        "--independent",
        action="store_true",
        help="evaluate the independent set (golden_independent.json): calibrate on its calibration half, report "
        "the held-out half",
    )
    p.add_argument(
        "--nl",
        action="store_true",
        help="with --independent: compare the search's Dutch handling (glossary overlap, English query), each "
        "recalibrated on the calibration half",
    )
    a = p.parse_args()
    if a.independent and a.nl:
        r = run_independent(a.out, nl=True)
        print(
            json.dumps(
                {"kept_variant": r["kept_variant"]}
                | {
                    n: {
                        k: v[k]
                        for k in ("chosen", "heldout_chosen", "heldout_current_rule")
                    }
                    for n, v in r["variants"].items()
                },
                indent=1,
            )
        )
        return
    if a.independent:
        r = run_independent(a.out)
        print(
            json.dumps(
                {k: r[k] for k in ("chosen", "defaults_match_chosen")}
                | {"heldout": r["heldout"]},
                indent=1,
            )
        )
        return
    schema = f"harness_golden_{uuid.uuid4().hex[:8]}"
    os.environ["FRONTIER_HARNESS_RAG_SCHEMA"] = schema
    tenants = {"energy": "golden_energy", "bank": "golden_bank"}
    report: dict = {}
    try:
        t0 = time.perf_counter()
        loaded = fixtures.load(tenants, corpus=True)
        load_s = time.perf_counter() - t0
        from auto_ontology.utils.embedding import get_embed_params  # noqa: PLC0415
        from auto_ontology.utils.rerank import get_rerank_kwargs  # noqa: PLC0415

        report = {
            "embedder": get_embed_params().model_name,
            "reranker": get_rerank_kwargs()["model_name"],
            "chunks_indexed": sum(r["chunks"] for r in loaded),
            "load_seconds": round(load_s, 2),
            "labels": "written by the implementing agent before the run (not independent)",
            "rerank_note": "the configured reranker is the same bi-encoder as the embedder (cosine), so this "
            "comparison cannot show a reranking effect; a cross-encoder comparison is not tested",
            "vector": evaluate(tenants, rerank=False),
            "reranked": evaluate(tenants, rerank=True),
        }
    finally:
        with psycopg.connect(store.dsn(), autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")  # noqa: S608 — generated identifier
    text = json.dumps(report, indent=1)
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
    keys = (
        "success@1",
        "success@3",
        "mrr@5",
        "forbidden_hits_total",
        "latency_ms_median",
    )
    print(
        json.dumps(
            {m: {k: report[m][k] for k in keys} for m in ("vector", "reranked")}
            | {
                "chunks": report["chunks_indexed"],
                "floor_sweep_vector": report["vector"]["floor_sweep"],
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
