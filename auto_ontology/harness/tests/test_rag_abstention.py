"""The abstention rule of the document search (search.AbstentionRule), and its calibration on the independent set.

Unit tests of the rule and of the Dutch glossary are pure. The recorded-results tests re-apply the search's default
rule to the raw rankings stored in docs/harness/results/golden-2026-11-09-independent-nl.json (the search with its Dutch
handling on). The live test re-runs the held-out cases that must not be answered against the real embedder in a
throw-away schema (skipped when Postgres or the embedder is not reachable).
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest

from auto_ontology.harness.rag import golden, search

RESULTS = (
    Path(__file__).resolve().parents[3]
    / "docs/harness/results/golden-2026-11-09-independent-nl.json"
)
# Measured on the held-out half with the default rule and the Dutch handling on: 11 of 12 absent topics abstained,
# 3 of 27 answer-cases wrongly abstained (0 of the 7 Dutch ones), 0 forbidden hits. Before the glossary: 10/12, 6/27
# (5 of 7 Dutch), 0. The asserted bounds are those measurements, not aspirations.
HELDOUT_ABSENT_MIN = 0.91  # 11/12, as the results file rounds it
HELDOUT_WRONGLY_ABSTAINED_MAX = 3
HELDOUT_DUTCH_WRONGLY_ABSTAINED_MAX = 0


def _rule(**kw: float) -> search.AbstentionRule:
    return search.AbstentionRule(
        **{"floor": 0.62, "sure": 0.76, "min_overlap": 0.34} | kw
    )


def test_below_the_floor_abstains() -> None:
    assert search.abstain_reason([0.61, 0.6], [1.0, 1.0], _rule()).startswith(
        "insufficient_evidence"
    )
    assert search.abstain_reason([], [], _rule()).startswith("insufficient_evidence")


def test_at_or_above_sure_answers_without_word_support() -> None:
    assert search.abstain_reason([0.76, 0.7], [0.0, 0.0], _rule()) is None


def test_between_floor_and_sure_needs_shared_words() -> None:
    assert (
        search.abstain_reason([0.70, 0.69, 0.68], [0.0, 0.1, 0.5], _rule()) is None
    )  # third passage supports
    reason = search.abstain_reason([0.70, 0.69, 0.68], [0.0, 0.1, 0.2], _rule())
    assert reason and "share too few" in reason
    # a passage under the floor never supports the answer, however many words it shares
    assert search.abstain_reason([0.70, 0.60], [0.0, 1.0], _rule()) is not None


def test_an_explicit_threshold_is_a_plain_floor() -> None:
    plain = search.AbstentionRule(floor=0.5, sure=0.5)
    assert search.abstain_reason([0.55], [0.0], plain) is None


def test_dutch_is_recognised_and_english_is_left_alone() -> None:
    assert search.is_dutch(
        "Wordt omzet geboekt op basis van gasnominaties van klanten?"
    )
    assert search.is_dutch("Voorstel voor een overlay van 6,5 miljoen dollar")
    assert not search.is_dutch("What is the haircut on listed equities?")
    assert not search.is_dutch(
        "budget overlay contract"
    )  # glossary words that are also English
    assert not search.is_dutch("")
    english = "how are goods received but not invoiced accrued"
    assert search.english_rendering(english) is None
    passage = "Accruals for goods received not invoiced"
    assert search.term_overlap(english, passage, nl=True) == search.term_overlap(
        english, passage
    )


def test_every_question_of_the_independent_set_is_recognised_by_its_language() -> None:
    cases = golden.independent_set()["cases"]
    assert [
        c["id"] for c in cases if search.is_dutch(c["query"]) != (c["lang"] == "nl")
    ] == []


def test_the_glossary_counts_a_dutch_word_found_through_its_english_equivalent() -> (
    None
):
    q = "Wordt omzet geboekt op basis van klanten?"
    assert search._nl_terms(q) == ["omzet", "geboekt", "basis", "klanten"]  # noqa: SLF001
    passage = "Revenue is recognised on the basis of delivered volumes to customers"
    assert search.term_overlap(q, passage) == 1 / 4  # only "basis" without the glossary
    assert search.term_overlap(q, passage, nl=True) == 1.0
    # a multi-word equivalent counts only when all its words occur ("kostenplaats" -> "cost centre")
    assert (
        search.term_overlap(
            "Wie is eigenaar van de kostenplaats?", "the cost of fuel", nl=True
        )
        == 0.0
    )
    assert (
        search.term_overlap(
            "Wie is eigenaar van de kostenplaats?", "owner of each cost centre", nl=True
        )
        == 1.0
    )
    # Dutch question and function words are not content words
    assert search._nl_terms("Hoeveel maanden gaat het terug?") == ["maanden"]  # noqa: SLF001


def test_the_english_rendering_swaps_glossary_words_word_for_word() -> None:
    assert (
        search.english_rendering(
            "Wie moet een tweede uitstel van onderhoud goedkeuren?"
        )
        == "who must a second deferral of maintenance approve"
    )


def test_the_glossary_is_plain_reviewed_data() -> None:
    raw = json.loads(search.GLOSSARY_FILE.read_text())
    assert raw["about"] and raw["reviewed"]
    g = search.glossary()
    assert len(g.terms) >= 100
    for nl, en in g.terms.items():
        assert nl == nl.lower() and en and all(isinstance(e, str) and e for e in en), nl
        assert not any(ch.isdigit() for ch in nl), nl
    for en in g.terms.values():
        # equivalents are words, never figures (a number word may be given as its numeral)
        assert all(e.isdigit() or not any(ch.isdigit() for ch in e) for e in en)


def test_the_dutch_handling_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("FRONTIER_HARNESS_RAG_NL_QUERY", "FRONTIER_HARNESS_RAG_NL_GLOSSARY"):
        monkeypatch.delenv(var, raising=False)
    assert search.nl_query_enabled() and search.nl_overlap_enabled()
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_NL_QUERY", "0")
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_NL_GLOSSARY", "0")
    assert not search.nl_query_enabled() and not search.nl_overlap_enabled()


def test_term_overlap_is_lexical_and_deterministic() -> None:
    assert search.query_terms("What is the haircut on listed equities?") == [
        "haircut",
        "listed",
        "equities",
    ]
    # "revalued" meets "Revaluation" on its first five letters; "often" is not in the passage
    assert (
        search.term_overlap(
            "how often is collateral revalued", "Revaluation frequency of collateral"
        )
        == 2 / 3
    )
    assert (
        search.term_overlap(
            "what is the dividend policy", "Stage 2 triggers and cure periods"
        )
        == 0.0
    )
    assert search.term_overlap("the and what", "anything") == 0.0


def test_the_environment_overrides_each_parameter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in (
        "FRONTIER_HARNESS_RAG_MIN_SIMILARITY",
        "FRONTIER_HARNESS_RAG_SURE_SIMILARITY",
        "FRONTIER_HARNESS_RAG_MIN_TERM_OVERLAP",
    ):
        monkeypatch.delenv(var, raising=False)
    assert search.abstention_rule() == search.AbstentionRule()
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_MIN_SIMILARITY", "0.7")
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_SURE_SIMILARITY", "0.8")
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_MIN_TERM_OVERLAP", "0.5")
    assert search.abstention_rule() == search.AbstentionRule(
        floor=0.7, sure=0.8, min_overlap=0.5
    )


# --------------------------------------------------------------------------- the recorded independent evaluation


@pytest.fixture(scope="module")
def recorded() -> dict:
    return json.loads(RESULTS.read_text())


def test_the_independent_set_is_the_frozen_one(recorded: dict) -> None:
    assert (
        golden.independent_set()["sha256"]
        == golden.INDEPENDENT_SHA256
        == recorded["set"]["sha256"]
    )
    cases = golden.independent_set()["cases"]
    assert len(cases) >= 60
    for tenant in ("bank", "energy"):
        assert (
            sum(1 for c in cases if c["tenant"] == tenant and c["category"] == "absent")
            >= 10
        )
    assert {c["split"] for c in cases} == {"calibration", "heldout"}


def _kept(recorded: dict) -> dict:
    return recorded["variants"][recorded["kept_variant"]]


def test_search_defaults_are_the_calibrated_rule(
    recorded: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("FRONTIER_HARNESS_RAG_NL_QUERY", "FRONTIER_HARNESS_RAG_NL_GLOSSARY"):
        monkeypatch.delenv(var, raising=False)
    kept = _kept(recorded)
    assert recorded["kept_variant"] == "C_glossary_overlap_and_english_query"
    assert kept["options"] == {"nl_overlap": True, "nl_query": True}
    assert search.nl_query_enabled() and search.nl_overlap_enabled()
    assert vars(search.AbstentionRule()) == kept["chosen"]
    assert (
        recorded["glossary"]["sha256"]
        == golden.hashlib.sha256(search.GLOSSARY_FILE.read_bytes()).hexdigest()
    ), "the glossary changed after the recorded run: re-run golden --independent --nl"


def test_default_rule_on_the_recorded_heldout_rankings(recorded: dict) -> None:
    held = [r for r in recorded["cases"] if r["split"] == "heldout"]
    m = golden.score_rule(held, search.AbstentionRule())
    expected = dict(_kept(recorded)["heldout_chosen"])
    assert expected.pop("positives_wrongly_abstained_nl") == golden._nl_wrong(  # noqa: SLF001
        held, search.AbstentionRule()
    )
    assert m == expected
    assert m["forbidden_hits"] == 0
    assert m["absent_abstention_rate"] >= HELDOUT_ABSENT_MIN
    assert (
        int(m["positives_wrongly_abstained"].split("/")[0])
        <= HELDOUT_WRONGLY_ABSTAINED_MAX
    )
    dutch = golden._nl_wrong(held, search.AbstentionRule())  # noqa: SLF001
    assert int(dutch.split("/")[0]) <= HELDOUT_DUTCH_WRONGLY_ABSTAINED_MAX


def test_the_glossary_beats_the_rule_before_it_on_heldout(recorded: dict) -> None:
    before = recorded["variants"]["A_current"]
    after = _kept(recorded)
    assert before["chosen"] == recorded["rule_before"]
    b, a = before["heldout_chosen"], after["heldout_chosen"]
    assert a["forbidden_hits"] == b["forbidden_hits"] == 0
    assert a["absent_abstention_rate"] >= b["absent_abstention_rate"]
    n = lambda x: int(x.split("/")[0])  # noqa: E731
    assert n(a["positives_wrongly_abstained"]) < n(b["positives_wrongly_abstained"])
    assert n(a["positives_wrongly_abstained_nl"]) < n(
        b["positives_wrongly_abstained_nl"]
    )


# --------------------------------------------------------------------------- live, with the real embedder


@pytest.fixture
def real_index(pg_dsn: str, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    from auto_ontology.harness.rag import embed as embed_mod  # noqa: PLC0415
    from auto_ontology.harness.rag import fixtures  # noqa: PLC0415

    try:
        embed_mod.embed(["probe"], "query")
    except Exception:  # noqa: BLE001
        pytest.skip("the configured embedder is not reachable")
    for var in (
        "FRONTIER_HARNESS_RAG_MIN_SIMILARITY",
        "FRONTIER_HARNESS_RAG_SURE_SIMILARITY",
        "FRONTIER_HARNESS_RAG_MIN_TERM_OVERLAP",
        "FRONTIER_HARNESS_RAG_NL_QUERY",
        "FRONTIER_HARNESS_RAG_NL_GLOSSARY",
    ):
        monkeypatch.delenv(var, raising=False)
    name = f"harness_test_{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_SCHEMA", name)
    tenants = {"energy": "abst_energy", "bank": "abst_bank"}
    try:
        fixtures.load(tenants, corpus=True)
        yield tenants
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {name} CASCADE")  # noqa: S608 — generated test identifier
        os.environ.pop("FRONTIER_HARNESS_RAG_SCHEMA", None)


def test_default_search_abstains_on_heldout_absent_topics(real_index: dict) -> None:
    as_user = golden._ctx  # noqa: SLF001 — the golden runner's context builder
    cases = [c for c in golden.independent_set()["cases"] if c["split"] == "heldout"]
    absent = [c for c in cases if c["category"] == "absent"]
    abstained = 0
    for c in absent:
        out = search.search_documents(
            as_user(real_index[c["tenant"]], False), c["query"], k=5
        )
        abstained += out.abstained
        assert out.abstained == (out.hits == [])
    assert abstained / len(absent) >= HELDOUT_ABSENT_MIN, f"{abstained}/{len(absent)}"
    admin_only = golden._admin_only()  # noqa: SLF001
    for c in cases:
        if c.get("admin"):
            continue
        out = search.search_documents(
            as_user(real_index[c["tenant"]], False), c["query"], k=5
        )
        assert not (
            {h.document_id for h in out.hits}
            & (admin_only | set(c.get("forbidden") or ()))
        ), c["id"]


def test_dutch_compounds_count_through_their_parts() -> None:
    assert search.split_compound("dieselcontract") == ("diesel", "contract")
    assert search.split_compound("prijsverhoging") == ("prijs", "verhoging")
    assert (
        search.split_compound("contract") is None
    )  # short or known words are not split
    q = "wat zegt het dieselcontract over prijsverhoging"
    passage = "Price escalation: the diesel contract price increases each April."
    assert search.term_overlap(q, passage, nl=True) == 1.0
    assert (
        search.english_rendering(q)
        == "what says the diesel contract over price increase"
    )
