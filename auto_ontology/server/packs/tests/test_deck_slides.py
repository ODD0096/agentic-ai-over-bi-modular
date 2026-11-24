"""The instant deck's slides read as a reader sees them (owner, 19 Nov 2026): headline tables without the tile's own
settings, a move of several times its base as from-to, and a daily series labelled by day with readable axis labels."""

from __future__ import annotations

import io

from pptx import Presentation

from auto_ontology.server.packs import deck as DK

KPIS = {"id": "kpis", "type": "kpis", "title": "Headline figures", "rows": [
    {"label": "Non-routine flaring", "value": 584.2, "prev": 6.87, "unit": "MMscf", "format": "number1", "better": "down",
     "metric_id": "flaring_intensity", "how": "gas the plants could not take"},
    {"label": "Utilization", "value": 0.70, "prev": 0.75, "unit": "%", "format": "pct", "better": "up",
     "metric_id": "capacity_utilization", "how": "inlet ÷ nameplate"},
]}
DAILY = {"id": "cap", "type": "line", "x_type": "day", "title": "Inlet", "format": "number1",
         "rows": [{"x": f"2026-10-{d:02d}", "series": "East inlet", "value": 100 + d} for d in range(1, 31)]}


def _texts(tile: dict) -> tuple[list[str], list[list[str]], list]:
    d = DK.StoryDeck("Org", "Report", "31 Oct 2026", "Q4", True)
    d.tile(tile, DK.story_for(tile, "Q4"))
    slide = Presentation(io.BytesIO(d.bytes())).slides[-1]
    texts = [s.text_frame.text for s in slide.shapes if s.has_text_frame]
    tables = [[c.text for c in r.cells] for s in slide.shapes if s.has_table for r in s.table.rows]
    charts = [s.chart for s in slide.shapes if s.has_chart]
    return texts, tables, charts


def test_headline_table_shows_no_tile_settings():
    _, rows, _ = _texts(KPIS)
    flat = " ".join(" ".join(r) for r in rows)
    assert rows[0] == ["Indicator", "This period", "Previous", "Change", "How it is measured"]
    for internal in ("Format", "Better", "Metric id", "number1", "flaring_intensity", "pct"):
        assert internal not in flat, internal
    assert "584.2 MMscf" in flat and "70.0%" in flat and "−5.0 pp" in flat


def test_a_move_of_many_times_its_base_reads_from_to():
    title = DK.story_for(KPIS, "Q4").title
    assert title == "Non-routine flaring rose from 6.9 to 584.2 MMscf"
    assert "%" not in title


def test_daily_series_is_labelled_by_day_with_spaced_axis_labels():
    story = DK.story_for(DAILY, "Q4")
    assert story.title.endswith("on 30 Oct 2026") and "Highest day: 30 Oct 2026" in story.takeaway
    _, rows, charts = _texts(DAILY)
    assert rows[0][0] == "Day" and rows[-1][0] == "30 Oct 2026"
    assert len({r[0] for r in rows[1:]}) == len(rows) - 1  # six different days, not six times the same month
    skip = charts[0].category_axis._element.find(  # noqa: SLF001
        "{http://schemas.openxmlformats.org/drawingml/2006/chart}tickLblSkip")
    assert skip is not None and int(skip.get("val")) == 5  # 30 points, about six labels
