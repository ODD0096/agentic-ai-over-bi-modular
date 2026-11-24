"""A tile's analysis is held to what the tile draws: the evidence states each series and what ``prev`` is (a budget,
target or peer-median tick is never "the previous period"), the saved analysis's version covers the tile's shape, and a
draft that contradicts the tile or is cut off is retried, then left out. No database and no model are needed."""

from __future__ import annotations

from auto_ontology.server.packs import insights

DASH = {"title": "Planning", "windows": {"cur_start": "2026-01-01", "cur_end": "2026-09-30",
                                        "prev_start": "2025-01-01", "prev_end": "2025-09-30"}}

REVENUE = {
    "id": "revenue_path", "type": "line", "title": "Revenue: actual, forecast and budget", "format": "money",
    "order": ["Actual", "Forecast", "Budget"], "dashed": ["Forecast", "Budget"],
    "subtitle": "Closed months, then the working forecast; budget is the approved budget of the year.",
    "rows": ([{"x": f"2026-{m:02d}-01", "series": "Actual", "value": 100.0 + m} for m in range(1, 9)]
             + [{"x": f"2026-{m:02d}-01", "series": "Forecast", "value": 110.0 + m} for m in range(9, 13)]
             + [{"x": f"2026-{m:02d}-01", "series": "Budget", "value": 105.0 + m} for m in range(1, 13)]),
}

PEERS = {
    "id": "vs_median", "type": "bars", "title": "Our KPIs against the peer median", "format": "pct",
    "prev_label": "peer median", "better": "up",
    "subtitle": "Basket A, FY2025; the tick is the peer median (reported).",
    "rows": [{"label": "EBITDA margin", "value": 0.21, "prev": 0.18}, {"label": "Net margin", "value": 0.06, "prev": 0.09}],
}


def _text(paras: list[dict[str, str]], title: str) -> str:
    return next(p["text"] for p in paras if p["title"] == title)


# ------------------------------------------------------------------------------------------------ the evidence


def test_a_line_tile_states_every_series_it_draws_even_when_actuals_end_before_the_last_six_months() -> None:
    paras = insights.evidence(DASH, REVENUE, "the whole organisation")
    reading = _text(paras, "Reading the tile")
    assert "Actual (Jan 2026 to Aug 2026)" in reading and "Forecast (Sep 2026 to Dec 2026)" in reading
    assert "Budget (Jan 2026 to Dec 2026)" in reading and "Closed months, then the working forecast" in reading
    figures = _text(paras, REVENUE["title"])
    assert "Actual · Aug 2026" in figures and "Budget · Dec 2026" in figures and "Forecast · Dec 2026" in figures


def test_a_peer_median_tick_is_never_called_the_previous_period() -> None:
    paras = insights.evidence(DASH, PEERS, "the whole organisation")
    figures = _text(paras, PEERS["title"])
    assert "previous period" not in figures
    assert "EBITDA margin: 21.0% (the peer median is 18.0%; 3.0 pp higher than the peer median)" in figures
    assert "the peer median (drawn as a tick), not the previous period and not last year" in _text(paras, "Reading the tile")
    stands_out = _text(paras, "What stands out")
    assert stands_out.startswith("Net margin is 3.0 pp lower than the peer median (6.0% against 9.0%)")
    assert insights.fallback_headline(PEERS).startswith("Net margin is 3.0 pp lower than the peer median")


def test_a_headline_figure_against_budget_says_so() -> None:
    tile = {"type": "kpis", "title": "Headline figures", "format": "money",
            "rows": [{"label": "EBITDA year to date", "value": 90.0, "prev": 100.0, "vs": "budget", "format": "money"}]}
    paras = insights.evidence(DASH, tile, "the whole organisation")
    assert "(the budget is" in _text(paras, "Headline figures")
    assert "lower than the budget" in _text(paras, "What stands out")


# ------------------------------------------------------------------------------------------------ the version


def test_the_version_changes_when_the_shape_changes_but_not_the_figures() -> None:
    base = insights._version(REVENUE)
    no_budget = {**REVENUE, "order": ["Actual", "Forecast"], "rows": [r for r in REVENUE["rows"] if r["series"] != "Budget"]}
    assert insights._version({**REVENUE, "subtitle": "Another reading."}) != base
    assert insights._version({**PEERS, "prev_label": "target"}) != insights._version(PEERS)
    assert not insights._same_shape(insights._version({**REVENUE, "subtitle": "x"}), base)
    assert insights._same_shape(insights._version({**REVENUE, "rows": REVENUE["rows"][:-1]}), base)
    assert insights._version(no_budget).split(".")[0] != base.split(".")[0]
    # a version saved before the shape was part of it is written again once
    assert not insights._same_shape("0123456789abcdef", base)


# ------------------------------------------------------------------------------------------------ the gate


def test_a_claim_that_a_drawn_series_is_missing_is_a_contradiction() -> None:
    bad = insights.contradictions("There is no budget comparison: the tile shows forecast months only.", REVENUE)
    assert any("no budget" in b for b in bad) and any("only forecast" in b for b in bad)
    assert insights.contradictions("Actuals are not shown for the closed months.", REVENUE)
    assert insights.contradictions("Revenue runs ahead of budget in every closed month.", REVENUE) == []
    # "no budget code" is a statement about codes, not about a missing series
    control = {"type": "table", "title": "Budget codes that need attention", "columns": [{"key": "code", "label": "Budget code"}],
               "rows": [{"code": "A1"}]}
    assert insights.contradictions("No budget code is overspent.", control) == []
    # a series the tile really does not draw may be said to be missing
    assert insights.contradictions("There is no budget line on this chart.", {**REVENUE, "title": "Revenue", "subtitle": "",
                                   "order": ["Actual"], "dashed": [], "rows": REVENUE["rows"][:8]}) == []


def test_last_year_or_previous_period_against_a_labelled_tick_is_a_contradiction() -> None:
    assert insights.contradictions("Net margin fell 3.0 pp against the same period last year.", PEERS)
    assert insights.contradictions("Net margin is down on the previous period.", PEERS)
    assert insights.contradictions("Net margin trails the peer median by 3.0 pp.", PEERS) == []
    # without a labelled comparison "last year" is not judged
    assert insights.contradictions("Revenue is above last year.", {"type": "bars", "rows": []}) == []


def test_a_cut_off_sentence_is_caught() -> None:
    q = insights.quality_problems("Revenue trails budget", ["Budget is used up in the IT unit and", "Fine finding."],
                                  ["Review the open commitments of the"], REVENUE)
    assert set(q) == {"Budget is used up in the IT unit and", "Review the open commitments of the"}
    assert insights.quality_problems("H", ["A finding without a stop"], [], REVENUE) == {
        "A finding without a stop": ["the sentence is cut off"]}


# ------------------------------------------------------------------------------------------------ in generate


class _Tenant:
    tenant_id = "t"
    display_name = "Test Co"
    domain_brief = ""


def _draft(headline: str, finding: str) -> insights.Insight:
    return insights.Insight(headline=headline,
                            findings=[insights.Finding(title="Margin", text=finding, severity="high")] * 3,
                            actions=[insights.Action(action="Review the net margin drivers with the peers.", owner="Finance")])


def _run(monkeypatch, tile, drafts):  # noqa: ANN001, ANN202
    from auto_ontology.server.ecl_dashboard import insights as E
    from auto_ontology.server.packs import library

    queue, seen = list(drafts), []

    def invoke(llm, msgs, schema):  # noqa: ANN001, ANN202
        seen.append(msgs[-1].content)
        return queue.pop(0)

    monkeypatch.setattr(insights, "_llm_and_tools", lambda: (object(), invoke, E))
    monkeypatch.setattr(library, "content_for", lambda *a: "")
    monkeypatch.setattr(library, "prompt_text", lambda t, k, d: d)
    monkeypatch.setattr(E, "_model_label", lambda llm: "fake")
    return insights.generate(_Tenant(), {**DASH, "module": None}, tile, "all"), seen


def test_a_contradicting_draft_is_retried_and_the_better_one_kept(monkeypatch) -> None:
    wrong = _draft("Net margin fell 3.0 pp on last year.", "Net margin fell 3.0 pp against the same period last year.")
    right = _draft("Net margin is 3.0 pp lower than the peer median.", "Net margin trails the peer median by 3.0 pp.")
    out, prompts = _run(monkeypatch, PEERS, [wrong, right])
    assert out["attempts"] == 2 and out["quality"]["passed"] is True
    assert out["headline"]["text"] == "Net margin is 3.0 pp lower than the peer median."
    assert "the comparison is the peer median" in prompts[1]


def test_what_still_contradicts_after_the_attempts_is_left_out(monkeypatch) -> None:
    wrong = _draft("Net margin fell 3.0 pp on last year.", "Net margin fell 3.0 pp against the same period last year.")
    out, _ = _run(monkeypatch, PEERS, [wrong] * insights.MAX_ATTEMPTS)
    assert out["quality"]["passed"] is False and out["findings"] == []
    assert out["headline"]["written_by"] == "code"
    assert out["headline"]["text"] == insights.fallback_headline(PEERS)
    assert {r["text"] for r in out["quality"]["rejected"]} >= {"Net margin fell 3.0 pp on last year."}
