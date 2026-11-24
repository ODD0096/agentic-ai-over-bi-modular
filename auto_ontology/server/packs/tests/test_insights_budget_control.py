"""Budget Control's own tiles (burn-down, project progress, contingency pool) draw their rows themselves; their
``columns`` are what the AI analysis reads. Without them every row read as "Value: —" and the analysis said the tile
"shows no values" (19 Nov 2026)."""

from __future__ import annotations

from pathlib import Path

import yaml

from auto_ontology.server.packs import insights

DASH = Path(__file__).resolve().parents[4] / "modules/budgeting_fpa/dashboards/fpa-budget-control.yaml"
OWN_TYPES = ("burn_down", "project_progress", "contingency_pool")


def _tiles() -> dict[str, dict]:
    return {t["id"]: t for t in yaml.safe_load(DASH.read_text())["tiles"] if t["type"] in OWN_TYPES}


def test_every_own_tile_names_the_columns_the_analysis_reads():
    tiles = _tiles()
    assert {t["type"] for t in tiles.values()} == set(OWN_TYPES)
    for tid, t in tiles.items():
        keys = [c["key"] for c in t.get("columns") or []]
        assert keys, tid
        # every column is one the tile's query returns
        assert all(f" {k}" in t["sql"] or f".{k}" in t["sql"] or f'"{k}"' in t["sql"] for k in keys), (tid, keys)


def test_a_burn_down_row_is_read_with_its_figures():
    tile = {**_tiles()["burn"], "rows": []}
    row = {"code": "AFE-UP-2240", "name": "Field A infill wells", "budget": 520.0, "spent": 345.1, "committed": 142.0,
           "available": 32.9, "pace": 34.8, "plan_pace": 28.9, "months_left": 8, "gap": -103.3, "runs_out": "Apr-27",
           "start": "2026-01-01", "end": "2027-06-01", "months": [{"x": "2026-01-01", "y": 487.7}], "requests": []}
    text = insights._row_sentence(row, tile)
    assert "Value: —" not in text
    for part in ("AFE-UP-2240", "520.0", "345.1", "-103.3", "Apr-27", "2027-06-01"):
        assert part in text.replace("−", "-"), (part, text)
    # the month series and the requests are drawn, not read as evidence
    assert "487.7" not in text


def test_the_reading_says_what_each_own_tile_is():
    for t in _tiles().values():
        assert insights._TYPE_WORDS[t["type"]] in insights.reading({**t, "rows": []})
