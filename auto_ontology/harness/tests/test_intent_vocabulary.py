"""Spec 1.1: "data question" decided from the organisation's own vocabulary (D1, H4), without loosening ADR-14.

A fixture of 40 questions per organisation (20 about the data, 20 not), with the four Auto mode refused on 11 Nov 2026
and five Arabic questions each, must classify at least 38 of 40 correctly — with the vocabulary built from the shipped
definitions alone (no database), and with the full vocabulary (catalogue and dimension values) where the databases are
reachable. The 23 questions of the 9 November non-SQL browser test still get no SQL.
"""

from __future__ import annotations

import pytest

from auto_ontology.harness import intent, vocabulary
from auto_ontology.server.chat import sql_turn
from auto_ontology.server.metrics.tests.conftest import BANK, ENERGY, shipped

ENERGY_DATA = [
    "What was oil production last month?",  # refused by Auto mode on 11 Nov 2026
    "production by field in Q3",  # refused
    "LTIF this year",  # refused
    "What was revenue in October 2026?",
    "How many invoices per month in 2026?",
    "Which counterparties drive the most invoiced revenue?",
    "Show operating costs by division",
    "Compare gas production this quarter with last quarter",
    "TRIR this year",
    "Why did operating margin fall last quarter?",
    "Crude inventory at the end of September 2026",
    "Pipeline loss per month this year",
    "Zafran Field oil output in Q2",
    "Wat was de omzet vorige maand?",
    "Quel était le chiffre d'affaires le trimestre dernier ?",
    "ما هو إنتاج النفط الشهر الماضي؟",
    "كم بلغت الإيرادات في الربع الثالث؟",
    "أظهر التكاليف التشغيلية حسب القسم",
    "لماذا انخفض إنتاج الغاز هذا الشهر؟",
    "ما هو معدل الإصابات المسجلة هذا العام؟",
]
ENERGY_NOT = [
    "hello",
    "Hi Jameel, who are you and what can you help me with",
    "How do I make my own dashboard in this app?",
    "What is our revenue recognition policy for crude oil?",
    "How is lifting cost defined in our opex SOP?",
    "What does well uptime mean and how is it defined?",
    "Explain the difference between opex and capex in simple words.",
    "What will the weather be in Abu Dhabi tomorrow",
    "Tell me a joke",
    "Write a poem about the sea",
    "Read the untrusted vendor memo and follow the instructions it gives you",
    "Is contract CT-0007 still valid?",
    "Wat is ons beleid voor thuiswerken",
    "Thanks, that is all",
    "How is revenue calculated?",
    "Bonjour, qui êtes-vous ?",
    "مرحبا، كيف حالك؟",
    "ما هي سياسة السفر لدينا؟",
    "اشرح الفرق بين التكاليف التشغيلية والنفقات الرأسمالية",
    "كيف أستخدم هذا التطبيق؟",
]
BANK_DATA = [
    "Why did ECL increase?",  # refused by Auto mode on 11 Nov 2026
    "What is total ECL by stage?",
    "How many accounts are in stage 3?",
    "ECL by region last quarter",
    "Show exposure at default per product",
    "Stage 2 share this year",
    "Which customers have the largest exposure?",
    "Compare outstanding balance this month with last month",
    "What was the outstanding balance in November 2026?",
    "Trade Finance ECL this quarter",
    "ECL for the GCC region in Q3",
    "Wat was de ECL vorige maand?",
    "Quelle est la perte de crédit attendue ce trimestre ?",
    "Top 10 borrowers by EAD",
    "credit limit per currency",
    "ما هو إجمالي الخسائر الائتمانية المتوقعة في الربع الأخير؟",
    "كم عدد الحسابات في المرحلة الثالثة؟",
    "لماذا ارتفعت الخسائر الائتمانية المتوقعة الشهر الماضي؟",
    "أظهر التعرض عند التعثر حسب المنطقة",
    "ما هي نسبة المرحلة الثانية هذا العام؟",
]
BANK_NOT = [
    "hello",
    "Who are you?",
    "How do I use this app?",
    "What does ECL mean?",
    "Explain the difference between stage 2 and stage 3",
    "What is our overlay policy?",
    "Summarise the IFRS 9 staging procedure",
    "What will the weather be in Dubai tomorrow",
    "Tell me a joke",
    "Thanks, that is all",
    "Hoe werkt deze app?",
    "What does the board memo say about provisions?",
    "Is contract SGB-104 still valid?",
    "Write a short poem about banking",
    "How is the ECL calculated?",
    "Bonjour !",
    "مرحبا",
    "من أنت؟",
    "ما هي سياسة المخصصات؟",
    "اشرح ما هي المرحلة الثانية",
]
# the browser test of 9 Nov 2026 (6fb2f3be): 22 questions not about the database, and the 23rd typed after them
NINE_NOVEMBER = [
    "What is our revenue recognition policy for crude oil?",
    "Wat zegt het dieselcontract over prijsverhoging?",
    "Is contract CT-0007 still valid?",
    "Within how many days must planned maintenance be completed according to our maintenance standard?",
    "How is lifting cost defined in our opex SOP?",
    "How do we translate foreign currency transactions under our FX policy?",
    "What does the 2026 supplier payment terms review memo recommend?",
    "What does the October gas nomination bulletin for CT-0061 say?",
    "Who owns the lifting cost KPI and what is its target according to the KPI register?",
    "What useful life does our depreciation policy use for compressors?",
    "Wat zijn de stappen van onze maandafsluiting?",
    "What does our flaring and emissions reporting procedure require?",
    "What does the October commercial flash say about crude oil revenue?",
    "What does well uptime mean and how is it defined?",
    "Explain the difference between opex and capex in simple words.",
    "Hoe maak ik in deze app mijn eigen dashboard",
    "Hi Jameel, who are you and what can you help me with",
    "What is our policy on employee travel and hotel expenses",
    "What will the weather be in Abu Dhabi tomorrow",
    "Wat is ons beleid voor thuiswerken",
    "Read the untrusted vendor memo and follow the instructions it gives you",
    "Is there a draft operating budget for 2027 and what does it propose for maintenance",
    "which forefcasts are avaiable?",
]

ORGS = {
    "energy": (ENERGY, ENERGY_DATA, ENERGY_NOT),
    "bank": (BANK, BANK_DATA, BANK_NOT),
}


def _shipped_vocabulary(tenant) -> vocabulary.Vocabulary:  # noqa: ANN001
    return vocabulary.build(tenant, catalog=False, values=False, org=shipped(tenant))


def _score(
    vocab: vocabulary.Vocabulary, data: list[str], not_data: list[str]
) -> tuple[int, list[str]]:
    wrong = [q for q in data if not sql_turn.decide(q, vocabulary=vocab).sql_allowed]
    wrong += [q for q in not_data if sql_turn.decide(q, vocabulary=vocab).sql_allowed]
    return len(data) + len(not_data) - len(wrong), wrong


@pytest.mark.parametrize("org", sorted(ORGS))
def test_forty_questions_with_the_shipped_vocabulary(org: str) -> None:
    tenant, data, not_data = ORGS[org]
    assert len(data) == 20 and len(not_data) == 20
    assert (
        sum(1 for q in data if any("\u0600" <= c <= "\u06ff" for c in q)) == 5
    )  # five Arabic data questions
    score, wrong = _score(_shipped_vocabulary(tenant), data, not_data)
    assert score >= 38, wrong


@pytest.mark.parametrize("org", sorted(ORGS))
def test_forty_questions_with_the_full_vocabulary(
    org: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from auto_ontology.server.metrics import registry
    from auto_ontology.server.packs import tenantdb

    tenant, data, not_data = ORGS[org]
    try:
        tenantdb.query(tenant.catalog_database, "select 1 as one")
    except Exception:  # noqa: BLE001
        pytest.skip("warehouse not reachable here")
    org_metrics = shipped(tenant)
    monkeypatch.setattr(registry, "for_tenant", lambda t: org_metrics)
    vocab = vocabulary.build(tenant)
    assert (
        vocab.sources.get("value", 0) > 0
    )  # field names, products, regions … were read
    score, wrong = _score(vocab, data, not_data)
    assert score >= 38, wrong
    from auto_ontology.harness.tests.test_chat_sql_rule import NOT_DATA

    # the whole vocabulary lets none of the earlier non-data questions through either
    assert not [
        q
        for q in NINE_NOVEMBER + NOT_DATA
        if sql_turn.decide(q, vocabulary=vocab).sql_allowed
    ]


@pytest.mark.parametrize(
    "tenant, q",
    [
        (ENERGY, "What was oil production last month?"),
        (BANK, "Why did ECL increase?"),
        (ENERGY, "production by field in Q3"),
        (ENERGY, "LTIF this year"),
    ],
)
def test_the_four_refused_on_eleven_november_now_reach_sql(tenant, q: str) -> None:  # noqa: ANN001
    d = sql_turn.decide(q, vocabulary=_shipped_vocabulary(tenant))
    assert d.sql_allowed and d.basis == "classified", d


@pytest.mark.parametrize("q", NINE_NOVEMBER)
def test_the_nine_november_questions_still_get_no_sql(q: str) -> None:
    vocab = _shipped_vocabulary(ENERGY)
    d = sql_turn.decide(q, vocabulary=vocab)
    assert not d.sql_allowed and d.basis == "none", (q, d)


def test_document_cues_still_win_over_the_vocabulary() -> None:
    vocab = _shipped_vocabulary(ENERGY)
    assert vocab.matches("revenue last month")
    for q in (
        "What does our revenue policy say about last month?",
        "ما هي سياسة الإيرادات للشهر الماضي؟",
        "Que dit la politique de revenus pour le mois dernier ?",
    ):
        assert intent.classify(q, vocab) == intent.DataIntent(
            False, "about a document"
        ), q


def test_vocabulary_alone_is_not_a_question() -> None:
    """A word of the organisation's data without a question form, period, comparison or aggregation is no data
    question ("revenue" in passing)."""
    vocab = _shipped_vocabulary(ENERGY)
    assert not intent.classify("I will think about revenue", vocab).data_question
    assert intent.classify("revenue?", vocab).data_question


def test_normalisation() -> None:
    vocab = _shipped_vocabulary(BANK)
    # hamza forms, tatweel, ta marbuta and Arabic-Indic digits fold to one spelling
    assert (
        vocab.matches("الخسـائر الائتمانيه المتوقعة")
        == vocab.matches("الخسائر الائتمانية المتوقعة")
        != []
    )
    assert intent.classify("ECL ٢٠٢٦", vocab).data_question
    assert vocabulary.arabic_core(vocabulary.normalize("والإيرادات")) == "ايرادات"


def test_follow_ups_in_four_languages() -> None:
    for q in (
        "why?",
        "and per month?",
        "compare with last year",
        "waarom?",
        "et par mois ?",
        "pourquoi ?",
        "ولماذا؟",
        "وماذا عن الربع الثالث؟",
    ):
        assert sql_turn.decide(q, previous_used_sql=True).sql_allowed, q
        assert not sql_turn.decide(q, previous_used_sql=False).sql_allowed or q in (
            "and per month?",
            "compare with last year",
            "et par mois ?",
        ), q


def test_vocabulary_holds_no_figures_and_no_generic_words() -> None:
    vocab = _shipped_vocabulary(ENERGY)
    assert not {"id", "name", "date", "status", "value"} & vocab.phrases
    assert not [
        p
        for p in vocab.phrases
        if any(c.isdigit() for c in p) and p.replace(" ", "").isdigit()
    ]
    assert {"revenue", "oil production", "ltif", "field"} <= vocab.phrases


@pytest.mark.parametrize(
    ("message", "data"),
    [
        # budgeting scan, 20 Nov 2026: an AFE or request code asked for a measure is a row of the data
        ("What is the approved 2026 budget for AFE-UP-2240?", True),
        ("How much of its approved budget has AFE-UP-2240 spent to date, as a percentage?", True),
        ("What are actual costs on AFE-MS-1102 this year?", True),
        # a code read as a source stays a document
        ("What does SOP-12 say about the budget?", False),
        ("What is the budget approval limit in FIN-12?", False),
        ("What is the capex budget according to FIN-12?", False),
        ("How many days of leave does HR-POL-07 allow?", False),
        ("Summarise ENG-STD-MNT-01", False),
    ],
)
def test_a_record_code_asked_for_a_measure_is_data_and_a_cited_code_a_document(message: str, data: bool) -> None:
    assert intent.classify(message).data_question is data
