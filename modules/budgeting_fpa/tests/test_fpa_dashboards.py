"""The Budgeting & FP&A dashboards in the platform's dashboard engine (provider dashboards, auto_ontology/server/fpa/tiles.py).

They are served by the same catalog and dashboard API as every other organisation's dashboards, so they get the same
switcher, KPI strip, interactive charts and Analyse pop-up. These tests prove the contract the shared page relies on,
the reader's data scope on every tile, and that a stored AI analysis is keyed by that scope.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import tiles as T
from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import deck as DK
from auto_ontology.server.packs import insights



@pytest.fixture(autouse=True)
def _legacy_presentation_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the legacy FP&A provider dashboards, switched off by default since the owner's deprecation
    (fpa/legacy.py). Their tile computations are still served (the widget registry wraps them), so they run with the
    rollback flag on; the default-off behaviour is tested in auto_ontology/server/tests/test_fpa_legacy_switch.py."""
    monkeypatch.setenv("FF_LEGACY_FPA_UI", "1")



@pytest.fixture
def dash(fpa):
    D._provider_packs.clear()
    D._packs.clear()
    yield fpa
    D._provider_packs.clear()


def _tenant(fpa):
    return fpa["tenants"][fpa["tenant"]]


def test_catalog_lists_the_fpa_dashboards_with_their_currency(dash):
    cat = D.catalog(_tenant(dash), dash["head"])
    assert [d["id"] for d in cat["dashboards"]] == [d["id"] for d in T.DASHBOARDS]
    assert all(d["module"] == "budgeting_fpa" and not d["fixed_period"] for d in cat["dashboards"])
    assert cat["currency"] == {"code": "EUR", "symbol": "€"}
    # every dashboard lists its own periods (the ones its figures can be computed for) and opens on its own default
    own = {d["id"]: ([p["value"] for p in d["periods"]], d["default_period"]) for d in cat["dashboards"]}
    assert own == {"planning": (["next12"], "next12"),
                   "budget-control": (["month", "qtd", "ytd"], "ytd"),
                   "actuals-variance": (["month", "qtd", "ytd", "year"], "ytd"),
                   "peer-benchmarking": (["fy"], "fy")}
    labels = {p["value"]: p["label"] for d in cat["dashboards"] for p in d["periods"]}
    assert labels == {"month": "Month", "qtd": "Quarter to date", "ytd": "Year to date", "year": "Last 12 months",
                      "next12": "Next 12 months", "fy": "Latest filed year"}
    assert {p["value"] for p in cat["periods"]} == set(labels) and cat["default_period"] == "ytd"


def test_every_tile_follows_the_tile_contract(dash):
    t = _tenant(dash)
    for d in T.DASHBOARDS:
        out = D.dashboard(t, d["id"], None, {}, dash["head"])
        assert not out["fixed_period"] and out["currency"]["symbol"] == "€" and out["window_label"].startswith("Actuals to")
        assert out["period"] == T.DEFAULT_PERIOD.get(d["id"], "ytd") and out["periods"] == T.PERIODS[d["id"]]
        assert all({"label", "value", "tone"} <= set(b) for b in out["badges"])
        ids = [x["id"] for x in out["tiles"]]
        assert ids == [i for i, _, _ in T.TILES[d["id"]]], d["id"]  # a group-scope reader gets every tile
        for tile in out["tiles"]:
            assert tile["type"] in ("kpis", "line", "bars", "columns", "donut", "table", "waterfall") and isinstance(tile["rows"], list)
            assert "error" not in tile, (d["id"], tile["id"], tile.get("error"))
            if tile["type"] == "line":
                assert all({"x", "series", "value"} <= set(r) for r in tile["rows"])
            if tile["type"] == "kpis":
                assert tile["rows"] and all("label" in r and "format" in r for r in tile["rows"])
            if tile["type"] == "donut":  # booked + committed + still available, each a row of the control view
                assert [r["label"] for r in tile["rows"]] == ["Booked actuals", "Open commitments", "Still available"]
        # every KPI names a definition in the dashboard's methodology
        kp = next(x for x in out["tiles"] if x["type"] == "kpis")
        assert {r["metric_id"] for r in kp["rows"]} <= {g["metric_id"] for g in out["glossary"]}


def test_a_figure_is_a_row_of_the_fpa_view(dash):
    t = _tenant(dash)
    from auto_ontology.server.fpa import control, scope as sc

    pos = control.position(dash["tenant"], sc.of(dash["tenant"], dash["head"]))
    out = D.dashboard(t, "budget-control", None, {}, dash["head"])
    kp = {r["metric_id"]: r["value"] for r in out["tiles"][0]["rows"]}
    avail = next(x for x in pos["tiles"] if x["id"] == "available")["value"]
    assert kp["available"] == pytest.approx(avail)


def test_a_budget_owner_sees_only_their_scope_and_no_group_statements(dash):
    t = _tenant(dash)
    ids = [d["id"] for d in D.catalog(t, dash["owner_dist"])["dashboards"]]
    assert "peer-benchmarking" not in ids and "planning" in ids  # audience of each dashboard (spec H1)
    plan = D.dashboard(t, "planning", None, {}, dash["owner_dist"])
    assert not {"ebitda_path", "cash_path"} & {x["id"] for x in plan["tiles"]}  # group statements need group scope
    assert "your scope" in plan["window_label"]
    with pytest.raises(HTTPException):
        D.dashboard(t, "peer-benchmarking", None, {}, dash["owner_dist"])
    assert T.scope_key(t, dash["head"]) == "all" and T.scope_key(t, dash["owner_dist"]) != "all"


def test_an_outsider_sees_no_fpa_dashboard(dash):
    assert not [d for d in D.catalog(_tenant(dash), "outsider")["dashboards"] if d.get("module") == "budgeting_fpa"]


def test_stored_analyses_are_keyed_by_the_readers_scope(dash):
    t = _tenant(dash)
    pack = D.pack_for(t)
    assert insights.reader_scope(t, dash["head"], pack, "planning") == ["who~all"]
    owner = insights.reader_scope(t, dash["owner_dist"], pack, "planning")
    assert owner and owner != ["who~all"]
    assert insights.reader_scope(t, "", pack, "planning") == ["who~all"]  # the background refresh: group scope only
    assert insights.money_symbol(pack, "planning") == "€"


def test_money_is_written_in_the_dashboards_currency():
    assert DK.fmt(1_234_000, "money") == "$1.2M"
    token = DK.MONEY.set("€")
    try:
        assert DK.fmt(1_234_000, "money") == "€1.2M" and DK.fmt(-2_500, "money") == "−€2.5K"
    finally:
        DK.MONEY.reset(token)
    assert DK.fmt(1_234_000, "money") == "$1.2M"


def test_planning_kpis_say_their_window_and_what_is_submitted(dash):
    """Audit P5/P6: the forecast KPIs read "next 12 months" (a rolling window, not a fiscal year), and the budget KPI
    is what is submitted against the whole target with the units in; units not in are named on the gap chart."""
    t = _tenant(dash)
    out = D.dashboard(t, "planning", None, {}, dash["head"])
    kp = {r["metric_id"]: r for r in out["tiles"][0]["rows"]}
    assert kp["revenue_fy"]["label"] == "Revenue, next 12 months"
    assert not any("full year" in r["label"].lower() for r in out["tiles"][0]["rows"])
    from auto_ontology.server.fpa import plans, scope as sc

    bv = plans.budget_view(dash["tenant"], sc.of(dash["tenant"], dash["head"]))
    sub = next(x for x in bv["tiles"] if x["id"] == "submitted_proposal")
    assert sub["units_total"] == len(bv["submissions"])
    assert sub["units_in"] == sum(1 for x in bv["submissions"] if x["state"] in ("submitted", "accepted"))
    assert len(bv["not_submitted"]) == sub["units_total"] - sub["units_in"]
    if "target_gap" in kp:
        assert kp["target_gap"]["label"] == "Budget submitted"
        assert kp["target_gap"]["value"] == pytest.approx(sub["value"], abs=0.01)
        assert f"{sub['units_in']} of {sub['units_total']} units in" in kp["target_gap"]["sub"]
    gaps = next(x for x in out["tiles"] if x["id"] == "target_gaps")
    if bv["not_submitted"] and "error" not in gaps:
        assert all(m["bu_name"] in gaps["caption"] for m in bv["not_submitted"])
    for line in bv["lines"]:  # a reader sees names, never the cost centre's code
        assert line["cost_center_name"] and line["bu_name"]


# ----------------------------------------------------------------------------------------------- the period filter


def _rows(dash, months, line=None):
    """The scope's closed actuals of these months, summed straight from the warehouse rows (the test's own sum)."""
    from auto_ontology.server.fpa import data, scope as sc, variance

    s = sc.of(dash["tenant"], dash["head"])
    h = data.hierarchy(dash["tenant"])
    return sum(float(r["amount"]) for r in s.filter(data.read(dash["tenant"], "pl_actual"), h)
               if r["period"] in months and r["line"] in variance.LINES and (line is None or r["line"] == line))


def _budget(dash, months, line=None):
    from auto_ontology.server.fpa import plans, variance

    out = 0.0
    for fy in {int(m[:4]) for m in months}:
        plan = plans.budget_for_year(dash["tenant"], fy, ("approved", "published"))
        out += sum(float(r["amount"]) for r in plans.lines(dash["tenant"], plan["id"])
                   if r["period"] in months and r["line"] in variance.LINES and (line is None or r["line"] == line))
    return out


def test_month_and_year_to_date_give_the_sums_of_their_own_months(dash):
    from auto_ontology.server.fpa import data

    t = _tenant(dash)
    cut = data.cutoff(dash["tenant"])
    y, m = cut[:4], int(cut[5:7])
    ytd_months = [f"{y}-{i:02d}" for i in range(1, m + 1)]
    got = {}
    for period in ("month", "ytd"):
        out = D.dashboard(t, "actuals-variance", period, {}, dash["head"])
        assert out["period"] == period
        got[period] = {r["metric_id"]: r for r in out["tiles"][0]["rows"]}
    for metric, line in (("revenue_period", "revenue"), ("ebitda_period", None)):
        assert got["month"][metric]["value"] == pytest.approx(_rows(dash, [cut], line), abs=0.01)
        assert got["ytd"][metric]["value"] == pytest.approx(_rows(dash, ytd_months, line), abs=0.01)
        assert got["month"][metric]["prev"] == pytest.approx(_budget(dash, [cut], line), abs=0.01)
        assert got["ytd"][metric]["prev"] == pytest.approx(_budget(dash, ytd_months, line), abs=0.01)
    assert got["month"]["revenue_period"]["value"] != pytest.approx(got["ytd"]["revenue_period"]["value"])
    # the window is stated: on the label and on the comparison
    month = T._month_label(cut)
    assert got["month"]["revenue_period"]["label"] == "Revenue, last closed month"
    assert got["month"]["revenue_period"]["vs"] == f"budget, {month}"
    assert got["ytd"]["ebitda_period"]["label"] == "EBITDA, year to date"
    assert got["ytd"]["ebitda_period"]["vs"] == f"budget, {T._span(ytd_months)}"
    # the units and the bridge follow the window too
    out = D.dashboard(t, "actuals-variance", "month", {}, dash["head"])
    units = next(x for x in out["tiles"] if x["id"] == "ebitda_by_unit")
    assert sum(r["value"] for r in units["rows"]) == pytest.approx(_rows(dash, [cut]), abs=0.05)
    assert month in units["subtitle"]
    bridge = next(x for x in out["tiles"] if x["id"] == "ebitda_bridge")["rows"]
    assert bridge[0]["value"] == pytest.approx(_budget(dash, [cut]), abs=0.01)
    assert bridge[-1]["value"] == pytest.approx(_rows(dash, [cut]), abs=0.01)
    # the pop-up's scope line: the window's own dates, no previous window (the comparison is a budget)
    assert out["windows"]["cur_start"] == f"{cut}-01" and "prev_start" not in out["windows"]


def test_window_labels_name_their_months():
    assert T.window("month", "2026-10")["label"] == "Oct 2026"
    assert T.window("qtd", "2026-10")["label"] == "Q4 2026 to date"
    assert T.window("qtd", "2026-11")["months"] == ["2026-10", "2026-11"]
    assert T.window("ytd", "2026-10")["label"] == "Jan – Oct 2026"
    assert T.window("year", "2026-10")["label"] == "Nov 2025 – Oct 2026"
    assert T.window("year", "2026-10")["months"][0] == "2025-11" and len(T.window("year", "2026-10")["months"]) == 12
    assert T.window("next12", "2026-10")["label"] == "Nov 2026 – Oct 2027"


def test_last_12_months_without_a_budget_for_every_month_is_not_compared_with_one(dash):
    """The fixture has no approved budget before the current fiscal year: the last 12 months are not compared with a
    partial budget, and the reason is on the figure."""
    from auto_ontology.server.fpa import data

    t = _tenant(dash)
    cut = data.cutoff(dash["tenant"])
    months = T.window("year", cut)["months"]
    out = D.dashboard(t, "actuals-variance", "year", {}, dash["head"])
    kp = {r["metric_id"]: r for r in out["tiles"][0]["rows"]}
    assert kp["revenue_period"]["value"] == pytest.approx(_rows(dash, months, "revenue"), abs=0.01)
    if kp["revenue_period"]["prev"] is None:
        assert T._span(months) in kp["revenue_period"]["sub"] and "no approved budget" in kp["revenue_period"]["sub"]
        assert "empty" in next(x for x in out["tiles"] if x["id"] == "ebitda_bridge")
    else:  # compared with the same months a year earlier, and said so
        assert kp["revenue_period"]["vs"].startswith("a year earlier")


def test_period_independent_tiles_say_so(dash):
    t = _tenant(dash)
    a = D.dashboard(t, "budget-control", "month", {}, dash["head"])
    b = D.dashboard(t, "budget-control", "ytd", {}, dash["head"])
    ka = {r["metric_id"]: r for r in a["tiles"][0]["rows"]}
    kb = {r["metric_id"]: r for r in b["tiles"][0]["rows"]}
    for m in ("approved", "committed", "available"):
        assert ka[m]["value"] == kb[m]["value"] and T.INDEPENDENT in ka[m]["sub"]
    for tid in ("budget_use", "available_by_unit", "utilisation", "exceptions"):
        ta = next(x for x in a["tiles"] if x["id"] == tid)
        tb = next(x for x in b["tiles"] if x["id"] == tid)
        assert ta.get("period_independent") and T.INDEPENDENT in ta["subtitle"] and ta["rows"] == tb["rows"]
    # booked actuals follow the window; year to date they are the control view's booked actuals
    from auto_ontology.server.fpa import control, scope as sc

    pos = control.position(dash["tenant"], sc.of(dash["tenant"], dash["head"]))
    booked = next(x for x in pos["tiles"] if x["id"] == "booked_actuals")["value"]
    assert kb["booked"]["value"] == pytest.approx(booked, abs=0.01)
    assert ka["booked"]["value"] < kb["booked"]["value"] and ka["booked"]["vs"].startswith("phased budget, ")
    v = D.dashboard(t, "actuals-variance", "month", {}, dash["head"])
    kv = {r["metric_id"]: r for r in v["tiles"][0]["rows"]}
    assert T.INDEPENDENT in kv["open_cases"]["sub"] and T.INDEPENDENT in kv["reconciled"]["sub"]


def test_a_single_period_dashboard_answers_any_period_with_its_own(dash):
    t = _tenant(dash)
    out = D.dashboard(t, "planning", "month", {}, dash["head"])  # carried over from another dashboard
    assert out["period"] == "next12" and out["period_label"] == "Next 12 months"
    assert [p["value"] for p in out["periods"]] == ["next12"]
    assert out["windows"]["cur_start"] > out["windows"]["asof"]  # the forecast months after the last closed one


def test_a_stored_analysis_is_keyed_by_the_period_its_figures_cover(dash, monkeypatch):
    """An analysis written for year to date is never shown for a month: the scope carries the period the dashboard
    answered with (a period a dashboard does not offer is stored under the one it shows)."""
    t = _tenant(dash)
    seen: list[str] = []

    def stop(tenant_id, scope):
        seen.append(scope)
        raise RuntimeError("stop")

    monkeypatch.setattr(insights, "_latest", stop)
    monkeypatch.setattr(insights, "_ensure", lambda: None)
    from auto_ontology.server.packs import library

    monkeypatch.setattr(library, "require_tool", lambda *a, **k: None)
    monkeypatch.setattr(library, "stamp", lambda *a, **k: "x")
    for dash_id, period in (("actuals-variance", "ytd"), ("actuals-variance", "month"), ("planning", "month")):
        with pytest.raises(RuntimeError):
            insights._get(t, dash["head"], D.pack_for(t), dash_id, "kpis", period, {}, False)
    ytd, month, plan = (x.split("|") for x in seen)
    assert ytd[:3] == ["actuals-variance", "kpis", "ytd"] and month[:3] == ["actuals-variance", "kpis", "month"]
    assert plan[:3] == ["planning", "kpis", "next12"]
