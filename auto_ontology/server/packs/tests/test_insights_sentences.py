"""An analysis reads as sentences and about the analysed period (audit B3): garbled prose ("has used 112.1% less only
slightly:") is rejected by the deterministic check, so the writer retries and then leaves it out; and the evidence of
a tile compared with a budget names only the analysed period, never last year's dates as if they were analysed. No
database and no model are needed."""

from __future__ import annotations

from auto_ontology.server.packs import insights

WINDOWS = {"cur_start": "2026-01-01", "cur_end": "2026-10-31", "prev_start": "2025-01-01", "prev_end": "2025-10-31"}
DASH = {"title": "Budget Control", "windows": WINDOWS}

CONSUMPTION = {
    "id": "consumption", "type": "bars", "title": "Consumption by unit", "format": "pct", "prev_label": "budget",
    "rows": [{"label": "Marketing · Retail", "value": 1.121, "prev": 1.0}, {"label": "Sales", "value": 0.8, "prev": 1.0}],
}
TREND = {
    "id": "trend", "type": "bars", "title": "Revenue by unit", "format": "money",
    "rows": [{"label": "Retail", "value": 120.0, "prev": 100.0}],
}
LEVELS = {"id": "levels", "type": "bars", "title": "Headcount by unit", "rows": [{"label": "Retail", "value": 12}]}


def _scope(tile: dict) -> str:
    return next(p["text"] for p in insights.evidence(DASH, tile, "the whole organisation") if p["title"] == "Scope and period")


def test_the_garbled_budget_control_sentence_is_rejected() -> None:
    bad = insights.garbled("Marketing · Retail has used 112.1% less only slightly:")
    assert bad and any("only slightly" in b for b in bad) and any("colon" in b for b in bad)
    assert insights.quality_problems("Spend is on budget.", ["Marketing · Retail has used 112.1% less only slightly:"],
                                     [], CONSUMPTION)


def test_other_garbled_forms_are_rejected() -> None:
    assert insights.garbled("Costs rose slightly, by 31% against budget.")
    assert insights.garbled("Usage was 112.1% less than budget.")
    assert insights.garbled("The the budget is used.")
    assert insights.garbled("Retail (the largest unit is over budget.")


def test_plain_sentences_pass() -> None:
    for ok in ("Marketing · Retail has used 112.1% of its budget, 12.1 pp above it.",
               "Gross margin is slightly lower at 41.2%.",
               "Spend is up 2.0%, slightly above plan.",
               "Sales has used 80.0% of its budget (the budget is 100.0%)."):
        assert insights.garbled(ok) == [], ok
        assert insights.contradictions(ok, CONSUMPTION) == [], ok


def test_a_budget_compared_tile_names_only_the_analysed_period() -> None:
    text = _scope(CONSUMPTION)
    assert "1 Jan 2026 – 31 Oct 2026" in text and "budget for the same period" in text
    assert "2025" not in text


def test_a_tile_compared_with_the_previous_period_names_both_windows() -> None:
    text = _scope(TREND)
    assert "compares 1 Jan 2026 – 31 Oct 2026 with 1 Jan 2025 – 31 Oct 2025" in text


def test_a_tile_without_a_comparison_names_only_its_period() -> None:
    text = _scope(LEVELS)
    assert "1 Jan 2026 – 31 Oct 2026" in text and "2025" not in text
