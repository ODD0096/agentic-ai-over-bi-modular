"""Designed decks: what the agent gets per slide, and the check that keeps invented numbers out (no database)."""

import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from auto_ontology.server.packs import designed


def _deck(text: str, values: list[float] | None = None) -> bytes:
    p = Presentation()
    s = p.slides.add_slide(p.slide_layouts[6])
    s.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1)).text_frame.text = text
    if values:
        cd = CategoryChartData()
        cd.categories = ["East", "West"]
        cd.add_series("Margin", values)
        s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(6), Inches(4), cd)
    b = io.BytesIO()
    p.save(b)
    return b.getvalue()


SOURCE = _deck("Operating margin fell 7.3% to $86.7M", [118.3, 135.4])


def test_slides_of_reads_texts_and_chart_series():
    s = designed.slides_of(SOURCE)
    assert s[0]["texts"] == ["Operating margin fell 7.3% to $86.7M"]
    assert s[0]["charts"][0]["categories"] == ["East", "West"] and s[0]["charts"][0]["series"][0]["values"] == [118.3, 135.4]


def _data():
    return {"slides": designed.slides_of(SOURCE)}


def test_a_deck_with_only_the_datas_numbers_passes():
    out = designed.check(_deck("Margin down 7.3% to $86.7M · page 2 · 2026", [118.3, 135.4]), "", _data())
    assert out["ok"], out


def test_an_invented_number_in_text_is_caught():
    out = designed.check(_deck("Margin down 9.1% to $86.7M"), "", _data())
    assert not out["ok"] and "9.1" in out["not_in_data"]


def test_an_invented_chart_value_is_caught():
    out = designed.check(_deck("Margin by division", [118.3, 140.0]), "", _data())
    assert not out["ok"] and 140.0 in out["chart_values_not_in_data"]


def test_the_brief_keeps_every_slide_and_the_synthetic_note():
    b = designed.brief_for("Overview", "Azirra", "Quarter", designed.slides_of(SOURCE), True)
    assert "## Slide 1" in b and "$86.7M" in b and "synthetic demo data" in b
