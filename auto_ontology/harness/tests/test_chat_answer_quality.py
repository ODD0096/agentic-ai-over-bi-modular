"""Answer quality in the chat (browser test of 6fb2f3be, P2): passages, revisions, contradictions, unreadable documents,
definitions."""

from __future__ import annotations

import pytest

from auto_ontology.harness.rag import fixtures, store
from auto_ontology.harness.tests.helpers import BANK, ENERGY, ctx
from auto_ontology.server.chat import definitions, documents

TENANTS = {"energy": ENERGY.tenant_id, "bank": BANK.tenant_id}


def test_content_passages_come_before_the_title_chunk() -> None:
    title = "Accounting Policy ENG-POL-REV-01 — Revenue recognition for crude oil and sales gas"
    hits = [
        {
            "kind": "document",
            "document_id": "ENG-POL-REV-01",
            "title": title,
            "anchor": f"§{title}",
            "excerpt": "Owner",
        },
        {
            "kind": "document",
            "document_id": "ENG-POL-REV-01",
            "title": title,
            "anchor": "§6 Controls",
            "excerpt": "x",
        },
        {
            "kind": "document",
            "document_id": "ENG-POL-REV-01",
            "title": title,
            "anchor": "§3 Recognition",
            "excerpt": "y",
        },
    ]
    assert documents.is_header(hits[0]) and not documents.is_header(hits[1])
    assert [h["anchor"] for h in documents.pick(hits, 2)] == [
        "§6 Controls",
        "§3 Recognition",
    ]
    assert (
        documents.pick(hits[:1])[0] is hits[0]
    )  # a header is still shown when it is all there is


def test_a_contradicted_figure_is_flagged_next_to_its_passage() -> None:
    hit = {
        "kind": "document",
        "document_id": "ENG-RPT-FLASH-2026-10",
        "title": "Commercial flash",
        "anchor": "slide 2 · Slide 2 — Crude sales",
        "excerpt": "Crude oil allocated revenue October 2026: USD 88,235,691.04.",
    }
    conflict = {"document_id": hit["document_id"], "figure": "88,235,691.04", "warehouse_value": "83235691.04",
                "checked_at": "2026-11-09 10:00"}  # fmt: skip
    text = documents.format_answer([hit], "en", [conflict])
    assert "the data holds 83,235,691.04" in text and "The data is leading" in text
    nl = documents.format_answer([hit], "nl", [conflict])
    assert "de data bevat 83,235,691.04" in nl
    assert "Check:" not in documents.format_answer([hit], "en", [])


@pytest.fixture
def corpus(rag_schema: str) -> str:
    fixtures.load(TENANTS, corpus=True)
    return rag_schema


def test_the_demo_load_ends_at_the_latest_revision(corpus: str) -> None:
    with store.connect() as conn:
        rows = conn.execute(
            f"SELECT filename, revision_label, effective_date FROM {store.schema_name()}.document "  # noqa: S608
            "WHERE tenant_id = %s AND document_id = 'AP-07'",
            (ENERGY.tenant_id,),
        ).fetchall()
    assert rows == [
        (fixtures.AP07_V2, "rev 2", __import__("datetime").date(2026, 7, 1))
    ]


def test_slide_numbers_match_the_deck(corpus: str) -> None:
    with store.connect() as conn:
        anchors = [
            r[0]
            for r in conn.execute(
                f"SELECT anchor FROM {store.schema_name()}.chunk WHERE tenant_id = %s "  # noqa: S608
                "AND document_id = 'ENG-RPT-FLASH-2026-10' ORDER BY ordinal",
                (ENERGY.tenant_id,),
            )
        ]
    for a in anchors:
        if "Slide " in a:
            n = a.split("slide ", 1)[1].split(" ", 1)[0]
            assert f"Slide {n} " in a, (
                a
            )  # "slide 2 · Slide 2 — Crude sales", never "slide 3 · Slide 2"


def test_an_unreadable_document_is_named_not_hidden(corpus: str) -> None:
    text = documents.unreadable_answer(
        ctx(ENERGY), "What does the flaring and emissions procedure say?", "en"
    )
    assert text and "ENG-PRC-HSE-01" in text and "could not be read" in text
    assert (
        documents.unreadable_answer(
            ctx(BANK), "What does the flaring and emissions procedure say?", "en"
        )
        is None
    )
    assert (
        documents.unreadable_answer(ctx(ENERGY), "Who won the football match?", "en")
        is None
    )


def test_figure_checks_against_the_live_warehouse(corpus: str) -> None:
    from auto_ontology.server.packs import tenantdb

    try:
        tenantdb.query("demo_mena_energy_001", "select 1 as one")
    except Exception:  # noqa: BLE001
        pytest.skip("demo warehouse not reachable here")
    stored = fixtures.check_figures({"energy": ENERGY.tenant_id})
    assert stored > 0
    bad = store.figure_conflicts(
        ENERGY.tenant_id, ["ENG-RPT-FLASH-2026-10", "ENG-RPT-MMR-2026-10"]
    )
    assert [(c["document_id"], c["figure"]) for c in bad] == [
        ("ENG-RPT-FLASH-2026-10", "88,235,691.04")
    ]


# --------------------------------------------------------------------------- definitions


PACK = {
    "dashboards": [
        {
            "id": "field-well",
            "title": "Fields and wells",
            "tiles": [
                {
                    "type": "kpis",
                    "sql": "SELECT 'Oil' AS label, sum(x) AS value, 'bbl/d' AS unit, 'number' AS format, 'up' AS better, "
                    "'production_oil' AS metric_id, 'average per day' AS how FROM p UNION ALL SELECT 'Well uptime', "
                    "sum(h) / nullif(24.0 * count(*), 0), '%', 'pct', 'up', NULL, 'hours on ÷ 24 h per well-day' FROM p",
                }
            ],
        }
    ]
}


def test_kpi_definitions_come_from_the_cards_and_the_glossary() -> None:
    cards = definitions.card_definitions(PACK)
    assert {(c["name"], c["how"]) for c in cards} == {
        ("Oil", "average per day"),
        ("Well uptime", "hours on ÷ 24 h per well-day"),
    }
    glossary = [
        {
            "kind": "glossary",
            "name": "Lifting cost",
            "owner": "Omar",
            "numerator": "SUM(opex)",
            "unit": "USD/boe",
        }
    ]
    found = definitions.match("What is well uptime?", cards + glossary)
    assert [f["name"] for f in found] == ["Well uptime"]
    text = definitions.format_answer("Azirra Basin Energy", found, "en")
    assert "hours on ÷ 24 h per well-day" in text and "Fields and wells" in text
    assert (
        definitions.match("How is lifting cost calculated?", cards + glossary)[0][
            "owner"
        ]
        == "Omar"
    )
    assert (
        definitions.match("What will the weather be tomorrow?", cards + glossary) == []
    )


def test_a_section_naming_the_question_comes_first() -> None:
    hits = [
        {
            "kind": "document",
            "document_id": "ENG-MEM-SUP-01",
            "title": "Memo ENG-MEM-SUP-01",
            "anchor": "§1 Background",
            "excerpt": "a",
        },
        {
            "kind": "document",
            "document_id": "ENG-MEM-SUP-01",
            "title": "Memo ENG-MEM-SUP-01",
            "anchor": "§5 Recommendation",
            "excerpt": "b",
        },
    ]
    assert (
        documents.pick(hits, question="What does the memo recommend?")[0]["anchor"]
        == "§5 Recommendation"
    )
    assert (
        documents.pick(hits, question="What does the memo say?")[0]["anchor"]
        == "§1 Background"
    )


def test_definitions_match_whole_words_only() -> None:
    items = [
        {
            "kind": "card",
            "name": "Differential",
            "how": "realized − benchmark",
            "dashboard": "Commercial",
        }
    ]
    assert (
        definitions.match("Explain the difference between opex and capex", items) == []
    )
    assert definitions.match("What is the differential?", items)


def test_general_answer_says_nothing_was_found_and_never_sends_people_to_the_chat() -> (
    None
):
    from auto_ontology.server.chat import general

    seen: list[str] = []

    class LLM:
        def invoke(self, messages):  # noqa: ANN001, ANN202
            seen.append(messages[0].content)
            return type("R", (), {"content": "ok"})()

    general.answer(None, "What is our travel policy?", llm=LLM(), searched=True)
    general.answer(None, "hello", llm=LLM())
    assert "none covers it" in seen[0] and "none covers it" not in seen[1]
    assert all('never tell them to "ask in the chat"' in x for x in seen)


def test_a_document_the_question_names_leads() -> None:
    sop = {"kind": "document", "document_id": "ENG-SOP-OPX-01", "title": "SOP — Operating cost control and monthly opex review",
           "anchor": "§6 Lifting cost KPI", "excerpt": "a"}  # fmt: skip
    reg = {"kind": "document", "document_id": "ENG-REG-KPI-01", "title": "KPI owner and target register",
           "anchor": "rows 2-16", "excerpt": "b"}  # fmt: skip
    q = "Who owns the lifting cost KPI and what is its target according to the KPI register?"
    assert documents.pick([sop, reg], question=q)[0] is reg
