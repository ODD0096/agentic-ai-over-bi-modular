"""The evidence of a tile's Analyse pop-up is built from the tile's own rows, formatted as the dashboard shows them,
so the grounding check can hold the model to those figures. No database and no model are needed."""

from __future__ import annotations

from auto_ontology.server.ecl_dashboard.insights import ungrounded
from auto_ontology.server.packs import insights

DASH = {
    "title": "Fields and wells",
    "windows": {"cur_start": "2026-07-01", "cur_end": "2026-09-30", "prev_start": "2026-04-01", "prev_end": "2026-06-30"},
    "targets": [{"metric_id": "uptime", "target_value": 95, "unit": "%", "direction": "at_least",
                 "applies_to": "every field", "set_by": "Operations", "note": ""}],
    "glossary": [{"metric_id": "uptime", "metric_name": "Uptime", "numerator": "producing hours",
                  "denominator": "calendar hours", "unit": "%", "grain": "field", "owner": "Operations"}],
}
TILE = {
    "id": "by_field", "type": "bars", "title": "Oil by field", "format": "number", "target_metric": "uptime",
    "metrics": ["uptime"], "sources": ["well_ops.production_daily"],
    "source_labels": [{"table": "well_ops.production_daily", "label": "Daily production"}],
    "rows": [{"label": "North Dome", "value": 120000, "prev": 150000}, {"label": "Wadi Sur", "value": 80500.5, "prev": 80000}],
}


def test_evidence_states_rows_with_their_previous_period_and_change() -> None:
    paras = insights.evidence(DASH, TILE, "all divisions")
    titles = [p["title"] for p in paras]
    assert titles[0] == "Scope and period" and "Oil by field" in titles and "Target" in titles
    figures = next(p for p in paras if p["title"] == "Oil by field")["text"]
    assert "North Dome: 120,000 (previous period 150,000, down 20.0%)" in figures
    assert "1 Jul 2026 – 30 Sep 2026" in paras[0]["text"]
    definition = next(p for p in paras if p["title"].startswith("Definition"))
    assert definition["calc"] == "producing hours ÷ calendar hours"


def test_a_sentence_with_only_evidence_figures_is_grounded_and_an_invented_one_is_not() -> None:
    ev = insights.evidence_text(insights.evidence(DASH, TILE, "all divisions"))
    assert ungrounded("North Dome fell 20.0% to 120,000 against 150,000.", ev) == []
    assert ungrounded("North Dome fell 23.4% to 120,000.", ev) == ["23.4%"]


def test_long_trends_keep_the_last_six_months() -> None:
    rows = [{"x": f"2025-{m:02d}-01", "series": "Oil", "value": m} for m in range(1, 13)] * 3
    out = insights._rows_for({"type": "line", "rows": rows})
    assert {r["x"] for r in out} <= {f"2025-{m:02d}-01" for m in range(7, 13)}


# ------------------------------------------------------------------------------------- the strict check in generate


class _Tenant:
    tenant_id = "t"
    display_name = "Test Co"
    domain_brief = ""


def _draft(headline: str, finding: str = "North Dome fell 20.0% to 120,000 against 150,000."):
    return insights.Insight(headline=headline,
                            findings=[insights.Finding(title="Output", text=finding, severity="high")] * 3,
                            actions=[insights.Action(action="Check the North Dome pumps.", owner="Operations")])


def _run(monkeypatch, drafts: list):  # noqa: ANN001, ANN202
    from auto_ontology.server.ecl_dashboard import insights as E
    from auto_ontology.server.packs import library

    queue = list(drafts)
    monkeypatch.setattr(insights, "_llm_and_tools", lambda: (object(), lambda llm, msgs, schema: queue.pop(0), E))
    monkeypatch.setattr(library, "content_for", lambda *a: "")
    monkeypatch.setattr(library, "prompt_text", lambda t, k, d: d)
    monkeypatch.setattr(E, "_model_label", lambda llm: "fake")
    return insights.generate(_Tenant(), {**DASH, "module": None}, TILE, "all divisions")


def test_a_retry_never_replaces_a_better_draft_and_misses_are_flagged(monkeypatch) -> None:
    good_head = "North Dome fell 20.0% to 120,000, the largest drop."
    first = _draft(good_head, "North Dome fell 20.0% to 120,000; Wadi Sur rose 9.9%.")   # one miss
    worse = _draft("North Dome fell 25.0%.", "North Dome rose 20.0%; Wadi Sur fell 3.0%.")  # more misses
    out = _run(monkeypatch, [first, worse, worse])
    assert out["attempts"] == 3
    assert out["headline"]["text"] == good_head and out["headline_grounded"] is True
    assert out["findings"][0]["grounded"] is False and "9.9%" in out["findings"][0]["ungrounded_numbers"]
    assert out["grounding"]["grounded"] is False


def test_an_ungrounded_headline_falls_back_to_the_code_written_one(monkeypatch) -> None:
    bad = _draft("North Dome output rose 20.0%.")  # wrong direction
    out = _run(monkeypatch, [bad, bad, bad])
    head = out["headline"]
    assert head["written_by"] == "code" and head["grounded"] is True and out["headline_grounded"] is True
    assert head["text"] == insights.fallback_headline(TILE)
    assert head["model_ungrounded_numbers"] == ["20.0% (wrong direction)"]


def test_a_grounded_first_draft_is_kept(monkeypatch) -> None:
    out = _run(monkeypatch, [_draft("North Dome fell 20.0% to 120,000 against 150,000.")])
    assert out["attempts"] == 1 and out["grounding"]["grounded"] is True and out["headline"]["written_by"] == "model"


def test_calc_notes_do_not_ground_figures() -> None:
    paras = insights.evidence(DASH, TILE, "all divisions")
    ev = insights.check_evidence(paras, TILE)
    # "− 1" lives only in the calculation note of "What stands out"; 2 is the number of rows (a count)
    assert ungrounded("1 field fell.", ev) == ["1"]
    assert ungrounded("Both 2 fields are listed.", ev) == []


def _saved(headline: str, version: str) -> dict:
    """A stored analysis as the store returns it: written from the evidence of the tile at the time."""
    return {"id": 7, "data_version": version, "payload": {
        "headline": {"text": headline, "written_by": "model"},
        "findings": [], "actions": [],
        "evidence": insights.evidence(DASH, TILE, "all divisions"),
    }}


def test_a_stored_analysis_of_changed_figures_is_stale_and_checked_against_the_tile_now() -> None:
    """VE-P1-06 (FF-V-07): once the tile's figures change, a saved analysis is out of date — never for sign-off — and its
    figures are checked against the tile as it is now: North Dome's 120,000 no longer holds when the tile says 99,000."""
    now = {**TILE, "rows": [{"label": "North Dome", "value": 99000, "prev": 150000}, TILE["rows"][1]]}
    current = insights.evidence(DASH, now, "all divisions")
    row = _saved("North Dome produced 120,000 against 150,000 the period before.", "old.v1")
    out = insights._stored(row, now, "new.v2", refresh=False, current=current)
    assert out["stale"] and out["data_changed"] and not out["for_signoff"]
    assert out["headline"]["written_by"] == "code" or not out["headline"]["grounded"]  # 120,000 is not in the rows now
    assert "120,000" in (out["headline"].get("model_ungrounded_numbers") or out["headline"]["ungrounded_numbers"])


def test_a_stored_analysis_of_unchanged_figures_can_be_signed_off() -> None:
    row = _saved("North Dome produced 120,000 against 150,000 the period before.", "same.v1")
    out = insights._stored(row, TILE, "same.v1", refresh=False, current=insights.evidence(DASH, TILE, "all divisions"))
    assert not out["stale"] and out["for_signoff"] and out["headline"]["grounded"]


def test_an_analysis_of_changed_figures_is_written_again_on_open() -> None:
    """The driver analysis opened from a KPI (a detail tile the AI refresh skips) showed correlations of the previous
    load, flagged "Not in the data": a read after the figures changed writes it again instead."""
    same, moved, reshaped = "shape1.rowsA", "shape1.rowsB", "shape2.rowsB"
    assert insights.serve_stored(same, same, False, True, False)
    assert insights.serve_stored(same, same, True, True, False)  # a refresh of a grounded, current analysis keeps it
    assert not insights.serve_stored(same, same, True, False, False)  # ... of an ungrounded one writes it again
    assert not insights.serve_stored(same, moved, False, True, False)  # figures changed: written again
    assert not insights.serve_stored(same, reshaped, False, True, False)
    assert insights.serve_stored(same, moved, False, True, True)  # stored-only reader: shown, flagged out of date
    assert not insights.serve_stored(same, reshaped, False, True, True)


def test_a_driver_analysis_names_each_driver_window_and_test() -> None:
    """The driver analysis rows carried no label, so the evidence read "Value: 0.91" and the general row limit cut the
    12-month window the chart opens on: the analysis quoted 6-month correlations without their drivers."""
    rows = [{"kind": "corr", "window": w, "o": o, "driver": d, "lag": lag, "value": v, "n": n, "t": t}
            for w, o, n in (("6 months", 6, 6), ("12 months", 12, 12), ("24 months", 24, 24), ("All months", 999, 34))
            for d, lag, v, t in (("Upstream production", 2, 0.75 if o == 12 else 0.91, 3.6), ("3-2-1 crack", 2, -0.58, -2.3),
                                 ("Rig services index", 0, 0.23, 0.7), ("Brent", 0, 0.53, 1.9), ("USD/EUR", 0, 0.72, 3.3),
                                 ("Gas price", 1, 0.71, 3.2), ("Cost inflation", 0, 0.49, 1.8))]
    rows += [{"kind": "sens", "window": "All months", "o": 999, "driver": "Brent", "lag": None, "value": 412.5}]
    tile = {"type": "driver_analysis", "title": "Driver analysis · EBITDA", "rows": rows}
    kept = insights._rows_for(tile)
    assert len(kept) == len(rows)  # nothing cut
    assert [r["window"] for r in kept[:7]] == ["12 months"] * 7 and kept[7]["kind"] == "sens"
    first = insights._row_sentence(kept[0], tile)
    assert first == ("12 months window, Upstream production: correlation +0.75 (driver 2 months ahead; n 12, t 3.60, "
                     "significant at 5%)")
    assert "not significant" in insights._row_sentence(next(r for r in kept if r["driver"] == "Rig services index"), tile)
    assert insights._row_sentence(kept[7], tile).startswith("Driver model sensitivity (all months), Brent:")
    assert "lead with it" in insights.reading(tile)


def test_a_model_health_row_reads_its_accuracy() -> None:
    """The model health rows have no ``value``: the evidence read "Group EBITDA: —" and the analysis said no model
    had a back-test score while the chart showed 99.7%."""
    tile = {"type": "model_health", "rows": []}
    r = {"label": "Group EBITDA", "engine": "auto_arima", "accuracy": 99.6545, "wape": 0.3455, "n": 6,
         "best_engine": "auto_ets", "best_accuracy": 99.6058}
    assert insights._row_sentence(r, tile) == ("Group EBITDA: deployed model auto_arima, back-test accuracy 99.7% "
                                                "(WAPE 0.35%, 6 origins); best other candidate auto_ets at 99.6%")
    assert "no back-test score" in insights._row_sentence({**r, "accuracy": None}, tile)
