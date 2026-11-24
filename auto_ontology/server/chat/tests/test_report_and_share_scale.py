"""A report request gives a PDF / Word file of the answer; a share column is read on its whole column (10 Nov 2026)."""

from __future__ import annotations

import pytest

from auto_ontology.retrieval.text_to_sql.answer_from_rows import facts, fmt, share_scale
from auto_ontology.server.chat import export


@pytest.mark.parametrize(
    ("message", "topic", "fmt_"),
    [
        ("create a report of the latest numbers", "the latest numbers", "pdf"),
        ("maak een rapport van de cijfers van vorige week", "de cijfers van vorige week", "pdf"),
        ("make a word report on revenue by field", "revenue by field", "docx"),
        ("create a deck for me on last weeks numbers", "last weeks numbers", "pptx"),
    ],
)
def test_a_file_request_names_its_question_and_format(message: str, topic: str, fmt_: str) -> None:
    assert export.deck_request(message) == topic
    assert export.request_format(message) == fmt_


@pytest.mark.parametrize("message", ["export this as PDF", "create a report", "maak er een powerpoint van"])
def test_an_export_of_the_chat_is_not_a_new_question(message: str) -> None:
    assert export.deck_request(message) is None


def test_the_report_link_names_its_format() -> None:
    line = export.deck_reply("c1", 3, "en", "pdf")
    assert "format=pdf" in line and "turn=3" in line and "PDF" in line
    assert "format=pptx" in export.deck_reply("c1", 3, "en")


def test_a_share_column_is_scaled_as_a_whole() -> None:
    # the bug: -1.1 and -0.74 were read as fractions (-110.1%, -74.1%) next to -3.9 read as a percentage
    rows = [{"field": "Zafran", "change_pct": -1.101}, {"field": "Hadeel", "change_pct": -3.857},
            {"field": "Nuwair", "change_pct": -0.741}]
    text = facts(rows)
    assert "-1.1%" in text and "-3.9%" in text and "-0.7%" in text
    assert "-110.1%" not in text and "-74.1%" not in text


def test_fractions_stay_fractions() -> None:
    assert share_scale([0.052, 0.31, None, ""]) == "fraction"
    assert share_scale([0.5, 12.0]) == "percent"
    assert share_scale(["x", None]) is None
    assert fmt("share_pct", 0.052, "fraction") == "5.2%"
    assert fmt("change_pct", 1.2, "percent") == "1.2%"
