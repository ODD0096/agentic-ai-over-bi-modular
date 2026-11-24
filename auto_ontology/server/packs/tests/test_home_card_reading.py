"""Home's lead insight card never rests on an empty reading of a tile that has values (screen audit, 20 Nov 2026:
"No field values shown" over the lifting-cost tile, whose bullet rows carry ``actual`` and ``plan``, not ``value``)."""

from __future__ import annotations

from auto_ontology.server.packs import cards, insights

TILE = {
    "id": "unit",
    "type": "bullet",
    "title": "Lifting cost per field",
    "rows": [
        {"label": "Field A", "actual": 43.27, "plan": 36.33, "unit": "USD/boe"},
        {"label": "Field B", "actual": 43.74, "plan": 35.53, "unit": "USD/boe"},
    ],
}


def test_a_bullet_row_is_read_as_actual_against_plan() -> None:
    text = insights._row_sentence(TILE["rows"][0], TILE)
    assert "—" not in text
    assert text.startswith("Field A: 43.27 USD/boe (the plan is 36.33 USD/boe")


def test_an_analysis_written_on_an_empty_reading_is_not_a_home_card() -> None:
    stale = {"evidence": [{"title": "Lifting cost per field", "text": "Field A: — USD/boe. Field B: — USD/boe."}]}
    assert cards.reads_tile_now(stale, TILE) is False
    now = " ".join(insights._row_sentence(r, TILE).rstrip(".") + "." for r in TILE["rows"])
    fresh = {"evidence": [{"title": "Lifting cost per field", "text": now}]}
    assert cards.reads_tile_now(fresh, TILE) is True
    assert cards.reads_tile_now({"evidence": []}, TILE) is True  # nothing to compare: not judged here
