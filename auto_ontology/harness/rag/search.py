"""Tenant- and ACL-filtered document retrieval, and re-authorized evidence fetch.

The filter is part of the SQL that ranks: tenant, source active, document active, chunk of the current version, and
an ACL row for one of the caller's principals — all before ORDER BY / LIMIT, so nothing outside the caller's rights is
ranked, counted or returned. ``fetch_chunk`` applies the identical predicate to one chunk id.
"""

from __future__ import annotations

import functools
import json
import logging
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from psycopg import sql

from auto_ontology.harness.contracts import ServerContext
from auto_ontology.harness.rag import embed as embed_mod
from auto_ontology.harness.rag import store
from auto_ontology.harness.rag.screen import injection_suspect

logger = logging.getLogger(__name__)


def min_similarity() -> float:
    """Absolute floor: below this cosine similarity the best hit is never evidence. Override:
    FRONTIER_HARNESS_RAG_MIN_SIMILARITY. Part of :func:`abstention_rule`, which is what the search applies."""
    return float(os.environ.get("FRONTIER_HARNESS_RAG_MIN_SIMILARITY", "0.68"))


@dataclass(frozen=True)
class AbstentionRule:
    """When the best passages are not evidence for the question, the search abstains.

    - ``floor``: best cosine similarity below it → abstain.
    - ``sure``: best similarity at or above it → answer on similarity alone.
    - in between, answer only when one of the ``depth`` best passages that clear the floor contains at least
      ``min_overlap`` of the question's content words (:func:`term_overlap`).

    Why two signals: on the 31-document synthetic corpus a single cosine floor cannot separate absent topics from
    covered ones with the local ``bge-small-local`` embedder — every finance-sounding question scores 0.55-0.75
    against some passage. A covered question shares words with its passage; an absent one mostly does not.
    Calibrated on the calibration half of the independent golden set (``rag/golden_independent.json``) with the
    search's Dutch handling on (a likely-Dutch question is also embedded in its English rendering, and the overlap
    reads the reviewed Dutch-English glossary ``glossary_nl_en.json``); the held-out figures, the sweep and the
    comparison with the rule before the glossary (floor 0.62, sure 0.76, overlap 0.34) are in
    docs/harness/results/golden-2026-11-09-independent-nl.json.
    The index refuses another embedding model, so a new model needs a new index and a new calibration.
    Overrides: FRONTIER_HARNESS_RAG_MIN_SIMILARITY, FRONTIER_HARNESS_RAG_SURE_SIMILARITY,
    FRONTIER_HARNESS_RAG_MIN_TERM_OVERLAP (and FRONTIER_HARNESS_RAG_NL_QUERY / FRONTIER_HARNESS_RAG_NL_GLOSSARY for the
    Dutch handling, which the calibration assumes on). Not a permission: access is decided by the tenant/ACL predicate, never by
    a score."""

    floor: float = 0.68
    sure: float = 0.76
    min_overlap: float = 0.40
    depth: int = 3


def abstention_rule() -> AbstentionRule:
    d = AbstentionRule()
    return AbstentionRule(
        floor=min_similarity(),
        sure=float(os.environ.get("FRONTIER_HARNESS_RAG_SURE_SIMILARITY", str(d.sure))),
        min_overlap=float(
            os.environ.get("FRONTIER_HARNESS_RAG_MIN_TERM_OVERLAP", str(d.min_overlap))
        ),
    )


def abstain_reason(
    scores: list[float], overlaps: list[float], rule: AbstentionRule
) -> str | None:
    """Why the search abstains, or None when the best passages are evidence. ``scores`` are the ranked
    similarities (best first), ``overlaps`` the term overlap of the same passages (at least ``rule.depth`` of them
    when there are that many). Pure and deterministic, so the golden set can sweep it without re-querying."""
    if not scores or scores[0] < rule.floor:
        best = f"{scores[0]:.2f}" if scores else "none"
        return f"insufficient_evidence: no document passage reaches similarity {rule.floor:.2f} (best {best})"
    if scores[0] >= rule.sure:
        return None
    support = [o for s, o in zip(scores[: rule.depth], overlaps) if s >= rule.floor]
    if max(support, default=0.0) >= rule.min_overlap:
        return None
    return (
        f"insufficient_evidence: the best passages (similarity {scores[0]:.2f}, below {rule.sure:.2f}) share too few "
        f"of the question's words (best {max(support, default=0.0):.2f}, needed {rule.min_overlap:.2f})"
    )


_WORD = re.compile(r"\w+")
# Function words (English and Dutch) and question words: they say nothing about the topic of a question.
_STOP = frozenset(
    """
    the and for are was were has have had not but with from that this these those into onto over under than then
    what which who whom whose how when where why does did can could should would will shall may might must our its
    any all each per via about after before between there their them they you your also only such been being
    een het van voor naar met door over onder dat die dit deze wat wie hoe wanneer waar waarom welke welk wordt
    worden werd zijn heeft hebben niet maar ook nog bij aan als dan tot uit wel geen onze hun zij moet moeten kan
    kunnen zal zullen mag dus
    """.split()
)


def query_terms(text: str) -> list[str]:
    """The content words of a question: lower-cased, three letters or more, function words removed."""
    return [w for w in _WORD.findall(text.lower()) if len(w) >= 3 and w not in _STOP]


def term_overlap(query: str, passage: str, *, nl: bool = False) -> float:
    """Share of the question's content words that occur in the passage (words of 6+ letters match on their first
    5, so "revalued" meets "revaluation"). Deterministic; no model.

    With ``nl`` and a question that :func:`is_dutch` recognises, a Dutch word also counts as found when one of its
    English equivalents in the reviewed glossary (``glossary_nl_en.json``) occurs — all words of a multi-word
    equivalent — and a few more Dutch function words are left out. English questions are never changed."""
    dutch = nl and is_dutch(query)
    terms = _nl_terms(query) if dutch else query_terms(query)
    if not terms:
        return 0.0
    words = set(_WORD.findall(passage.lower()))
    stems = {w[:5] for w in words if len(w) >= 5}

    def found(t: str) -> bool:
        return t in words or (len(t) >= 6 and t[:5] in stems)

    if not dutch:
        return sum(1 for t in terms if found(t)) / len(terms)
    terms_nl = glossary().terms

    def found_nl(t: str) -> bool:
        alternatives = [(t,)] + [
            tuple(_WORD.findall(e.lower())) for e in terms_nl.get(t, ())
        ]
        return any(alt and all(found(w) for w in alt) for alt in alternatives)

    hit = 0
    for t in terms:
        if found_nl(t):
            hit += 1
            continue
        # a Dutch compound ("dieselcontract", "prijsverhoging") counts when each of its parts is found
        parts = split_compound(t)
        hit += bool(parts) and all(found_nl(x) for x in parts)
    return hit / len(terms)


_LINK = ("", "s", "e", "en")  # Dutch linking letters between the parts of a compound


def split_compound(word: str) -> tuple[str, ...] | None:
    """A Dutch compound split into two parts the glossary knows, or one known part and an English-looking word of
    4+ letters ("diesel"), e.g. ``prijsverhoging`` -> (prijs, verhoging). None when no split is found."""
    g = glossary().terms
    if word in g or len(word) < 8:
        return None
    best = None
    for i in range(4, len(word) - 3):
        head, tail = word[:i], word[i:]
        for link in _LINK:
            if link and not head.endswith(link):
                continue
            h = head[: len(head) - len(link)] if link else head
            if len(h) < 3:
                continue
            known = (h in g) + (tail in g)
            if known == 2 or (known == 1 and min(len(h), len(tail)) >= 4):
                cand = (h, tail)
                if best is None or known > best[0]:
                    best = (known, cand)
    return best[1] if best else None


# --------------------------------------------------------------------------- Dutch questions, English documents

GLOSSARY_FILE = Path(__file__).with_name("glossary_nl_en.json")
# Dutch words that mark a question as Dutch: function words that are not also English words.
_NL_MARKERS = frozenset(
    """
    een het van voor naar met dat deze wat wie hoe wanneer waar waarom welke welk wordt worden werd zijn heeft
    hebben niet maar ook nog bij aan als tot uit wel geen onze hun zij moet moeten kan kunnen zal zullen mag dus
    hoeveel volgens zonder tussen gaat terug keurt
    """.split()
)
# Dutch function words left out of the content words of a Dutch question, on top of ``_STOP``.
_NL_STOP = frozenset(
    "hoeveel gaat terug volgens zonder tussen goed welk wel dan staan staat zegt zeggen".split()
)


@dataclass(frozen=True)
class Glossary:
    terms: dict[
        str, tuple[str, ...]
    ]  # Dutch word -> English equivalents, most common first
    function_words: dict[
        str, str
    ]  # Dutch function word -> English, for the English rendering only


@functools.cache
def glossary() -> Glossary:
    raw = json.loads(GLOSSARY_FILE.read_text())
    return Glossary(
        terms={k: tuple(v) for k, v in raw["terms"].items()},
        function_words=dict(raw["function_words"]),
    )


def is_dutch(text: str) -> bool:
    """Likely Dutch: at least two Dutch markers (Dutch-only function words, or glossary words that are not their own
    English equivalent) making up at least a quarter of the words."""
    tokens = _WORD.findall(text.lower())
    if not tokens:
        return False
    g = glossary().terms
    marks = sum(
        1
        for w in tokens
        if w in _NL_MARKERS or (w in g and w not in {e.lower() for e in g[w]})
    )
    return marks >= 2 and marks / len(tokens) >= 0.25


def _nl_terms(text: str) -> list[str]:
    return [t for t in query_terms(text) if t not in _NL_STOP]


def english_rendering(query: str) -> str | None:
    """The question with every glossary word swapped for its first English equivalent (function words too), or None
    when the question is not likely Dutch. Word for word, so it reads clumsily; it is only embedded."""
    if not is_dutch(query):
        return None
    g = glossary()
    out = []
    for w in _WORD.findall(query.lower()):
        if w in g.terms:
            out.append(g.terms[w][0])
        elif w in g.function_words:
            out.append(g.function_words[w])
        elif parts := split_compound(w):
            out += [g.terms[x][0] if x in g.terms else x for x in parts]
        else:
            out.append(w)
    return " ".join(out)


def nl_query_enabled() -> bool:
    """Whether a Dutch question is also embedded in its English rendering (best score per passage kept). Override:
    FRONTIER_HARNESS_RAG_NL_QUERY=0/1."""
    return os.environ.get("FRONTIER_HARNESS_RAG_NL_QUERY", "1") == "1"


def nl_overlap_enabled() -> bool:
    """Whether the term-overlap check reads the glossary for a Dutch question. Override:
    FRONTIER_HARNESS_RAG_NL_GLOSSARY=0/1."""
    return os.environ.get("FRONTIER_HARNESS_RAG_NL_GLOSSARY", "1") == "1"


@dataclass(frozen=True)
class DocHit:
    chunk_id: str
    document_id: str
    title: str
    version: str
    anchor: str
    text: str
    score: float
    source_id: str
    source_name: str
    updated_at: str
    effective_date: str | None
    injection_suspect: bool
    content_hash: str = ""


@dataclass(frozen=True)
class DocSearch:
    hits: list[DocHit]
    abstained: bool
    reason: str
    reranked: bool


_SELECT = """
SELECT c.chunk_id, c.document_id, d.title, c.version, c.anchor, c.text, {score}, d.source_id, s.name,
       to_char(d.updated_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), d.effective_date::text, c.content_hash
  FROM {chunk} c
  JOIN {document} d ON d.tenant_id = c.tenant_id AND d.document_id = c.document_id AND d.version = c.version
  JOIN {source} s ON s.tenant_id = d.tenant_id AND s.source_id = d.source_id
 WHERE c.tenant_id = %(tenant)s
   AND d.status = 'active' AND s.status = 'active'
   AND EXISTS (SELECT 1 FROM {acl} a
                WHERE a.tenant_id = d.tenant_id AND a.document_id = d.document_id AND a.principal = ANY(%(principals)s))
"""


def _query(score: str, tail: str) -> sql.Composed:
    return sql.SQL(_SELECT + tail).format(
        score=sql.SQL(score),
        chunk=store.q("chunk"),
        document=store.q("document"),
        source=store.q("source"),
        acl=store.q("document_acl"),
    )


def _row(r: tuple) -> DocHit:
    return DocHit(
        chunk_id=r[0],
        document_id=r[1],
        title=r[2],
        version=r[3],
        anchor=r[4],
        text=r[5],
        score=round(float(r[6]), 4),
        source_id=r[7],
        source_name=r[8],
        updated_at=r[9],
        effective_date=r[10],
        injection_suspect=injection_suspect(r[5]),
        content_hash=r[11],
    )


def search_documents(
    ctx: ServerContext,
    query: str,
    *,
    k: int = 5,
    rerank: bool = False,
    threshold: float | None = None,
    nl_query: bool | None = None,
    nl_overlap: bool | None = None,
) -> DocSearch:
    meta = store.index_meta()
    if not meta.get("embedding_dim"):
        return DocSearch([], True, "no documents are indexed for search", False)
    dim = int(meta["embedding_dim"])
    if meta.get("embedding_model") != embed_mod.model_name():
        raise RuntimeError(
            "the document index was built with another embedding model; re-index first"
        )
    nl_query = nl_query_enabled() if nl_query is None else nl_query
    nl_overlap = nl_overlap_enabled() if nl_overlap is None else nl_overlap
    texts = [query]
    rendering = english_rendering(query) if nl_query else None
    if rendering:
        texts.append(rendering)
    vectors = embed_mod.embed(texts, "query")
    if any(len(v) != dim for v in vectors):
        raise RuntimeError(
            f"query embedding has {len(vectors[0])} dimensions, the index {dim}"
        )
    base = {
        "tenant": ctx.tenant_id,
        "principals": list(ctx.principals()),
        "limit": max(k * 4, 20),
    }
    rows = []
    with store.connect() as conn, conn.transaction():
        # Filtered HNSW can stop early and return too few rows; iterative scan keeps going (pgvector >= 0.8).
        conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        conn.execute("SET LOCAL hnsw.ef_search = 200")
        for vector in vectors:
            rows += conn.execute(
                _query(
                    "1 - (c.embedding <=> %(qv)s::halfvec)",
                    " ORDER BY c.embedding <=> %(qv)s::halfvec LIMIT %(limit)s",
                ),
                base | {"qv": embed_mod.to_halfvec(vector)},
            ).fetchall()
    # With an English rendering a passage can come back twice: its better score stands.
    best: dict[str, DocHit] = {}
    for h in map(_row, rows):
        if h.chunk_id not in best or h.score > best[h.chunk_id].score:
            best[h.chunk_id] = h
    hits = sorted(best.values(), key=lambda h: -h.score)
    seen: set[str] = set()
    unique = []
    for (
        h
    ) in hits:  # identical text in two places of one corpus: keep the best-scored one
        if h.content_hash in seen:
            continue
        seen.add(h.content_hash)
        unique.append(h)
    # An explicit threshold is a plain similarity floor (raw ranking for tests and the golden runs); the default is
    # the calibrated rule.
    rule = (
        abstention_rule()
        if threshold is None
        else AbstentionRule(floor=threshold, sure=threshold)
    )
    floor = rule.floor
    reason = abstain_reason(
        [h.score for h in unique],
        [
            term_overlap(query, f"{h.title} {h.anchor} {h.text}", nl=nl_overlap)
            for h in unique[: rule.depth]
        ],
        rule,
    )
    if reason:
        return DocSearch([], True, reason, False)
    kept = [h for h in unique if h.score >= floor]
    reranked = False
    if rerank and len(kept) > 1:
        try:
            from auto_ontology.utils.rerank import get_rerank_kwargs, rerank_hits  # noqa: PLC0415

            order = rerank_hits(
                query,
                [{"i": i, "text": h.text} for i, h in enumerate(kept)],
                **get_rerank_kwargs(),
            )
            kept = [kept[o["i"]] for o in order]
            reranked = True
        except Exception:  # noqa: BLE001 — rerank is an optimisation; vector order stands, and it is reported
            logger.warning("harness rerank failed; using vector order", exc_info=True)
    return DocSearch([replace(h) for h in kept[:k]], False, "", reranked)


def fetch_chunk(ctx: ServerContext, chunk_id: str) -> DocHit | None:
    """The chunk if this caller may read it *now*; otherwise None (not found and denied are indistinguishable)."""
    if store.indexed_dim() is None:
        return None
    params = {
        "tenant": ctx.tenant_id,
        "principals": list(ctx.principals()),
        "chunk": chunk_id,
    }
    with store.connect() as conn:
        row = conn.execute(
            _query("1.0", " AND c.chunk_id = %(chunk)s"), params
        ).fetchone()
    return _row(row) if row else None
