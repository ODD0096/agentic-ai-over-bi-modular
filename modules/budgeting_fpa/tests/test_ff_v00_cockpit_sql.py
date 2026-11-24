# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): the Performance & Variance cockpit SQL, executed on PostgreSQL against the Halvard fixture.

A throw-away database ``ffv00_<hex>`` gets the structure of every table the cockpit binding reads and the fixture's
rows (``dev_tools/fixtures/ff_v00_baseline.seed``), and is dropped at the end. Each tile's SQL is composed exactly as
the app composes it (``packs.dashboards._folder_pack``: the Corvane binding's CTEs, then the module part's shared
CTEs, then the tile), its tokens filled by ``render`` with the ``windows`` of the as-of date the pack's own
``asof_sql`` returns. Results are compared to ``goldens.json``. Needs PostgreSQL (POSTGRES_HOST); without it the module
is skipped and FF-V-00 reports the database cases as BLOCKED, never as passed.

Open review findings the goldens reproduce are ``xfail(strict=True)`` with their review id.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from dev_tools.fixtures import ff_v00_baseline as ffv

REPRODUCED = (
    AssertionError,
    pytest.fail.Exception,
)  # a finding fails on its assertion; any other error is not an xfail

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"),
    reason="needs PostgreSQL (FF-V-00 database cases)",
)

G = ffv.goldens()["cases"]
TOL = 1e-6


@pytest.fixture(scope="module")
def db() -> Iterator[str]:
    name = ffv.create_db_or_skip()
    try:
        ffv.seed(name)
        yield name
    finally:
        ffv.drop_db(name)


@pytest.fixture(scope="module")
def cockpit() -> dict[str, Any]:
    from auto_ontology.server.packs import dashboards

    # the binding the cockpit reads through (the Corvane contract mapping), composed as the app composes it
    tenant = SimpleNamespace(
        tenant_id="corvane_energy_group", modules=["budgeting_fpa"], profile={}
    )
    return dashboards._folder_pack(tenant)


def _query(db: str, sql: str) -> list[dict[str, Any]]:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(ffv.dsn(db), row_factory=dict_row) as c:
        rows = c.execute(sql).fetchall()
    return [
        {k: float(v) if isinstance(v, Decimal) else v for k, v in r.items()}
        for r in rows
    ]


def run_tile(
    db: str,
    pack: dict[str, Any],
    tile_id: str,
    entity: str = "all",
    region: str = "all",
    period: str = "mom",
) -> list[dict[str, Any]]:
    from auto_ontology.server.packs import dashboards

    asof = _query(db, pack["asof_sql"])[0]["asof"]
    values: dict[str, Any] = {
        **(pack.get("thresholds") or {}),
        "entity": entity,
        "region": region,
    }
    values.update(dashboards.windows(asof, period, pack.get("period_basis", "flow")))
    dash = next(d for d in pack["dashboards"] if d["id"] == "fpa-performance")
    tile = next(t for t in dash["tiles"] if t["id"] == tile_id)
    return _query(db, dashboards.render(tile["sql"], values))


def _row(rows: list[dict[str, Any]], **match: Any) -> dict[str, Any]:
    hits = [r for r in rows if all(r.get(k) == v for k, v in match.items())]
    assert len(hits) == 1, (match, len(hits))
    return hits[0]


def _close(got: Any, want: float, tol: float = TOL) -> bool:
    return got is not None and abs(float(got) - want) <= tol * max(1.0, abs(want))


# ----------------------------------------------------------------------------------------------- the as-of date


def test_asof_is_the_last_closed_month_of_the_fixture(db: str, cockpit: dict[str, Any]):
    assert str(_query(db, cockpit["asof_sql"])[0]["asof"]) == "2026-11-30"


# ----------------------------------------------------------------------------------------------- G04: KPI by scope


@pytest.mark.parametrize(
    ("entity", "region", "key"),
    [
        ("all", "all", "all"),
        ("all", "RN", "region_RN"),
        ("all", "RS", "region_RS"),
        ("HUP", "all", "entity_HUP"),
        ("HDN", "all", "entity_HDN"),
    ],
)
def test_g04_kpi_actual_vs_budget_last_month_by_scope(
    db: str, cockpit: dict[str, Any], entity: str, region: str, key: str
):
    rows = run_tile(db, cockpit, "kpis", entity=entity, region=region)
    got = _row(rows, label="Actual vs budget, last month")["value"]
    assert _close(
        got,
        G["G04_scope_and_gl_reconciliation"]["kpi_actual_vs_budget_last_month"][key],
    ), got


@pytest.mark.parametrize(
    ("region", "key"), [("all", "all"), ("RN", "region_RN"), ("RS", "region_RS")]
)
def test_g04_kpi_actual_vs_budget_year_to_date_spans_both_closed_months(
    db: str, cockpit: dict[str, Any], region: str, key: str
):
    rows = run_tile(db, cockpit, "kpis", region=region, period="ytd")
    got = _row(rows, label="Actual vs budget, period")["value"]
    assert _close(
        got,
        G["G04_scope_and_gl_reconciliation"]["kpi_actual_vs_budget_period_ytd"][key],
    ), got


# ----------------------------------------------------------------------------------------------- G01, G05: the variance tree


def test_g01_tree_entities_vs_budget_and_prior_year(db: str, cockpit: dict[str, Any]):
    rows = run_tile(db, cockpit, "tree")
    for ent, want in G["G01_actual_vs_comparators"]["by_entity"].items():
        r = _row(rows, id=f"EBITDA|e:{ent}")
        assert _close(r["vs_budget"], want["vs_budget"]) and _close(
            r["vs_prior"], want["vs_prior"]
        ), (ent, r)


# fixed in M2 FF-V-05 (VE-P1-01; was a strict xfail)
def test_ve_p1_01_tree_compares_with_the_last_approved_forecast(
    db: str, cockpit: dict[str, Any]
):
    """Owner decision 22 Nov 2026: 'Actual vs Forecast' compares with the last approved forecast (LE-09, shown as
    'Last Approved Forecast (Sept)'). HUP: 98 vs 102 = -4; against the October draft the cockpit shows -1."""
    r = _row(run_tile(db, cockpit, "tree"), id="EBITDA|e:HUP")
    assert _close(
        r["vs_forecast"],
        G["G01_actual_vs_comparators"]["by_entity"]["HUP"]["vs_forecast"],
    ), (
        f"HUP vs forecast {r['vs_forecast']} (golden -4 against the Last Approved Forecast (Sept))"
    )


# fixed in M2 FF-V-05 (VE-P1-01; was a strict xfail)
def test_g05_tree_genuine_zero_forecast_row_is_a_real_comparison(
    db: str, cockpit: dict[str, Any]
):
    r = _row(run_tile(db, cockpit, "tree"), id="EBITDA|c:CC-HQ")
    assert _close(r["vs_forecast"], G["G05_missing_vs_zero"]["CC-HQ_vs_forecast"]), (
        f"CC-HQ vs forecast {r['vs_forecast']} (golden -5 against the genuine 0.0 of the Last Approved Forecast (Sept))"
    )


# fixed in M1 FF-V-02 (was a strict xfail in M0)
def test_ve_p0_07_missing_forecast_is_unavailable_not_zero(
    db: str, cockpit: dict[str, Any]
):
    rows = run_tile(db, cockpit, "tree")
    cc, ent = _row(rows, id="EBITDA|c:CC-RT1"), _row(rows, id="EBITDA|e:HDN")
    assert cc["vs_forecast"] is None and ent["vs_forecast"] is None, (
        cc["vs_forecast"],
        ent["vs_forecast"],
    )


# fixed in M1 FF-V-02 (was a strict xfail in M0)
def test_ve_p0_04_largest_forecast_variance_account_is_reachable(
    db: str, cockpit: dict[str, Any]
):
    """CC-RF1 account 5400 has the largest vs-forecast variance (-2 against -12 = +10) and no budget variance: under
    'vs Forecast' it must be in the tree (or in a disclosed 'Other accounts' node that ties out)."""
    rows = run_tile(db, cockpit, "tree")
    ids = {r["id"] for r in rows}
    assert "EBITDA|a:CC-RF1:5400" in ids or any(
        i.startswith("EBITDA|a:CC-RF1:other") for i in ids
    ), sorted(i for i in ids if i.startswith("EBITDA|a:CC-RF1"))


# ----------------------------------------------------------------------------------------------- G03, G06: the Upstream investigation


def test_g06_upstream_bridge_budget_to_actual(db: str, cockpit: dict[str, Any]):
    rows = [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "bridge"]
    want = G["G06_price_volume_fx"]["upstream_bridge"]
    for label, key in (
        ("Budget", "budget"),
        ("Price", "price"),
        ("Volume", "volume"),
        ("Lifting cost", "lifting_cost"),
        ("Unexplained", "other"),
        ("Actual", "actual"),
    ):
        assert _close(_row(rows, label=label)["value"], want[key]), (
            label,
            _row(rows, label=label)["value"],
        )


def test_g06_upstream_bridge_by_field(db: str, cockpit: dict[str, Any]):
    rows = [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "asset"]
    names = {a["asset_id"]: a["asset_name"] for a in ffv.fixture()["assets"]}
    for asset, want in G["G06_price_volume_fx"]["upstream_bridge"]["by_field"].items():
        for label, key in (
            ("Price", "price"),
            ("Volume", "volume"),
            ("Lifting cost", "lifting"),
            ("Unexplained", "other"),
            ("Total variance", "total"),
        ):
            assert _close(
                _row(rows, label=f"{names[asset]}|{label}")["value"], want[key]
            ), (asset, label)


def test_g06_upstream_ebitda_and_revenue_metrics(db: str, cockpit: dict[str, Any]):
    rows = [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "metric"]
    m = G["G06_price_volume_fx"]["upstream_bridge"]["metrics"]
    e = _row(rows, label="Upstream EBITDA · USD m")
    assert (
        _close(e["a"], m["upstream_ebitda"]["actual"])
        and _close(e["b"], m["upstream_ebitda"]["budget"])
        and _close(e["py"], m["upstream_ebitda"]["prior_year"])
        and _close(e["fc"], m["upstream_ebitda"]["forecast_le_prev"])
    ), e
    r = _row(rows, label="Upstream revenue · USD m")
    assert _close(r["a"], m["upstream_revenue"]["actual"]) and _close(
        r["b"], m["upstream_revenue"]["budget"]
    ), r


# fixed in M1 FF-V-01 (was a strict xfail in M0)
def test_ve_p0_01_upstream_production_counts_upstream_fields_only(
    db: str, cockpit: dict[str, Any]
):
    rows = [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "metric"]
    p, want = (
        _row(rows, label="Production · kboe · last month"),
        G["G03_units"]["upstream_production_kboe"],
    )
    assert _close(p["a"], want["actual"]) and _close(p["b"], want["plan"]), (
        p["a"],
        p["b"],
    )


# fixed in M1 FF-V-01 (was a strict xfail in M0)
def test_ve_p0_01_lifting_cost_per_boe(db: str, cockpit: dict[str, Any]):
    rows = [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "metric"]
    lc, want = (
        _row(rows, label="Lifting cost · USD per boe · last month"),
        G["G03_units"]["lifting_cost_usd_per_boe"],
    )
    assert _close(lc["a"], want["actual"], 1e-9) and _close(
        lc["b"], want["plan"], 1e-9
    ), (lc["a"], lc["b"])


# fixed in M1 FF-V-01 (was a strict xfail in M0)
def test_ve_p0_05_region_filter_reaches_the_production_figures(
    db: str, cockpit: dict[str, Any]
):
    rows = [
        r
        for r in run_tile(db, cockpit, "investigation", region="RS")
        if r["part"] == "metric"
    ]
    p, want = (
        _row(rows, label="Production · kboe · last month"),
        G["G04_scope_and_gl_reconciliation"]["upstream_investigation_region_RS"],
    )
    assert _close(p["a"], want["production_kboe_actual"]) and _close(
        p["b"], want["production_kboe_plan"]
    ), (p["a"], p["b"])


# fixed in M2 FF-V-05 (VE-P1-01; was a strict xfail)
def test_ve_p1_01_one_forecast_on_one_screen(db: str, cockpit: dict[str, Any]):
    """Performance & Variance: the Upstream fields' forecast behind the tree equals the one the investigation shows,
    the Last Approved Forecast (Sept) (golden 102). The tree's forecast is recovered as budget + vs budget - vs forecast,
    with the budget taken from the goldens."""
    want = G["G01_actual_vs_comparators"]
    tree = run_tile(db, cockpit, "tree")
    fc_tree = 0.0
    for cc in ("CC-F1", "CC-F2"):
        r = _row(tree, id=f"EBITDA|c:{cc}")
        fc_tree += want["by_cost_centre"][cc]["B26"] + r["vs_budget"] - r["vs_forecast"]
    inv = _row(
        [r for r in run_tile(db, cockpit, "investigation") if r["part"] == "metric"],
        label="Upstream EBITDA · USD m",
    )
    golden = want["one_forecast_per_screen"]["upstream_fields_forecast"]
    assert _close(inv["fc"], golden) and _close(fc_tree, golden), (
        f"tree reads {fc_tree}, investigation reads {inv['fc']}; both should read {golden}"
    )


# fixed in M2 FF-V-05 (VE-P1-01; was a strict xfail)
def test_ve_p1_01_the_forecast_is_named_for_users(db: str, cockpit: dict[str, Any]):
    """The cockpit's version names come from its shared `vname` CTE (read here through the Forecast badge SQL)."""
    from auto_ontology.server.packs import dashboards

    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    values: dict[str, Any] = {
        **(cockpit.get("thresholds") or {}),
        "entity": "all",
        "region": "all",
    }
    values.update(dashboards.windows(asof, "mom", cockpit.get("period_basis", "flow")))
    dash = next(d for d in cockpit["dashboards"] if d["id"] == "fpa-performance")
    badge = next(b for b in dash["badges"] if b["label"] == "Forecast")
    label = _query(db, dashboards.render(badge["sql"], values))[0]["value"]
    want = G["G01_actual_vs_comparators"]["user_facing_name"]["expected"]
    assert want in label, f"the forecast is shown as {label!r}, not {want!r}"


# ----------------------------------------------------------------------------------------------- M1 FF-V-01: scope


@pytest.mark.parametrize(("region", "key"), [("all", "all"), ("RS", "region_RS")])
def test_ve_p0_06_investigation_states_its_share_of_the_kpi(
    db: str, cockpit: dict[str, Any], region: str, key: str
):
    """The KPI opening the pop-up is the EBITDA of everything in the filter; the pop-up carries that and the Upstream
    fields' part of it, so it can say which share it explains (golden G11)."""
    want = G["G11_scope_of_the_investigation"][key]
    rows = [
        r
        for r in run_tile(db, cockpit, "investigation", region=region)
        if r["part"] == "scope"
    ]
    every, fields = (
        _row(rows, label="All segments in the filter · EBITDA · USD m"),
        _row(rows, label="Upstream fields · EBITDA · USD m"),
    )
    assert _close(every["a"], want["all_segments"]["actual"]) and _close(
        every["b"], want["all_segments"]["budget"]
    ), every
    assert _close(fields["a"], want["upstream_fields"]["actual"]) and _close(
        fields["b"], want["upstream_fields"]["budget"]
    ), fields
    kpi = _row(
        run_tile(db, cockpit, "kpis", region=region),
        label="Actual vs budget, last month",
    )["value"]
    assert _close(kpi, every["a"] - every["b"]), (
        "the pop-up's 'all segments' gap is the KPI that opens it"
    )


@pytest.mark.parametrize(("region", "key"), [("all", "all"), ("RS", "region_RS")])
def test_ve_p0_05_driver_volume_follows_the_region_filter(
    db: str, cockpit: dict[str, Any], region: str, key: str
):
    rows = run_tile(db, cockpit, "drivers", region=region)
    got = next(r["value"] for r in rows if r["step"] == "Volume")
    assert _close(got, G["G11_scope_of_the_investigation"]["driver_volume"][key]), got


def test_ve_p0_05_kpis_without_a_region_in_the_source_say_so(
    db: str, cockpit: dict[str, Any]
):
    note = "· all regions"
    rows = run_tile(db, cockpit, "kpis", region="RS")
    for label in (
        "Material variances",
        "Without accepted commentary",
        "Anomalies flagged",
        "Suggested fixes accepted",
    ):
        assert note in str(_row(rows, label=label)["sub"]), label
    assert all(note not in str(r["sub"]) for r in run_tile(db, cockpit, "kpis"))


def test_ve_p0_05_commentary_and_anomaly_items_say_all_regions_under_a_region_filter(
    db: str, cockpit: dict[str, Any]
):
    """Business review FF-V-01: the commentary and anomaly cards ignore the region (no region in the source), so each item
    says so under a region filter, and nothing is added without one."""
    from dev_tools.fixtures import ff_v00_baseline as _ffv  # noqa: F401 — the seed has no commentary rows: SQL only

    for tile in ("commentary", "anom"):
        rows = run_tile(db, cockpit, tile, region="RS")
        assert all(
            "· all regions" in str(r.get("text") or r.get("flag_description"))
            for r in rows
        ), tile


# ----------------------------------------------------------------------------------------------- M1 FF-V-02: comparators


def test_ve_p0_07_a_missing_comparison_says_how_many_lines_are_missing(
    db: str, cockpit: dict[str, Any]
):
    rows = run_tile(db, cockpit, "tree")
    hdn, rt1 = _row(rows, id="EBITDA|e:HDN"), _row(rows, id="EBITDA|c:CC-RT1")
    assert hdn["miss_vs_forecast"] == 2 and rt1["miss_vs_forecast"] == 2, (
        hdn,
        rt1,
    )  # retail revenue and cost of sales
    assert (
        hdn["vs_budget"] is not None and hdn["miss_vs_budget"] == 0
    )  # the budget is complete: a real comparison


def test_ve_p0_04_each_comparison_shows_its_own_largest_accounts(
    db: str, cockpit: dict[str, Any]
):
    g12 = G["G12_ranking_and_other_accounts"]
    rows = run_tile(db, cockpit, "tree")
    acct = {
        r["id"].rsplit(":", 1)[1]: r
        for r in rows
        if r["id"].startswith("EBITDA|a:CC-RF1:")
    }
    assert sorted(a for a, r in acct.items() if r["show_vs_budget"]) == sorted(
        g12["vs_budget"]["shown"]
    )
    assert acct["5400"]["show_vs_forecast"] and not acct["5400"]["show_vs_budget"]
    assert _close(
        acct["5400"]["vs_forecast"], g12["vs_forecast_either_version"]["account_5400"]
    )


@pytest.mark.parametrize("cmp", ["vs_budget", "vs_prior", "vs_forecast"])
def test_ve_p0_04_every_cost_centre_adds_up_to_its_accounts_and_other(
    db: str, cockpit: dict[str, Any], cmp: str
):
    """Under each comparison the accounts shown plus "Other accounts" equal the cost centre (where it is available)."""
    rows = [r for r in run_tile(db, cockpit, "tree") if str(r["metric"]) == "EBITDA"]
    for cc in (r for r in rows if r["level"] == 1):
        if cc[cmp] is None:
            continue
        kids = [
            r
            for r in rows
            if r["parent"] == cc["id"] and r[f"show_{cmp}"] and r[cmp] is not None
        ]
        assert _close(sum(k[cmp] for k in kids), cc[cmp]), (
            cc["id"],
            cmp,
            [(k["id"], k[cmp]) for k in kids],
        )


# ----------------------------------------------------------------------------------------------- M1 FF-V-03: honest checks


def test_ve_p0_08_checks_tie_the_bridge_to_the_ledger_on_a_complete_source(
    db: str, cockpit: dict[str, Any]
):
    """The 'check' rows the side panel grades (VE-P0-08): every Upstream field is in the bridge, and the ledger and the
    budget of those fields, summed apart from the bridge, equal its actual and budget."""
    rows = run_tile(db, cockpit, "investigation")
    fields = _row(rows, part="check", label="Fields with actual, budget and volume")
    ledger = _row(rows, part="check", label="Ledger · Upstream fields · EBITDA · USD m")
    act = _row(rows, part="bridge", label="Actual")["value"]
    bud = _row(rows, part="bridge", label="Budget")["value"]
    assert fields["a"] == fields["b"] == 2 and fields["kind"] is None  # Ardent and Brask, none left out
    assert _close(ledger["a"], act) and _close(ledger["b"], bud)
    mat = _row(rows, part="check", label="Materiality · USD m")
    assert mat["a"] == 5 and _close(mat["value"], 0.05 * abs(bud))  # the module default: 5 % of the budget


def test_ve_p0_08_a_field_without_volume_fails_coverage_and_the_ledger_tie(
    db: str, cockpit: dict[str, Any]
):
    """Brask has no production row for the month: it drops out of the bridge, which still adds up by construction
    (Other is the remainder). The checks must show it: one of two fields, and the ledger no longer ties. Run in one
    transaction that is rolled back, so the shared fixture is untouched."""
    import psycopg
    from psycopg.rows import dict_row

    from auto_ontology.server.packs import dashboards

    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    values: dict[str, Any] = {
        **(cockpit.get("thresholds") or {}),
        "entity": "all",
        "region": "all",
    }
    values.update(
        dashboards.windows(asof, "mom", cockpit.get("period_basis", "flow"))
    )
    dash = next(d for d in cockpit["dashboards"] if d["id"] == "fpa-performance")
    tile = next(t for t in dash["tiles"] if t["id"] == "investigation")
    with psycopg.connect(ffv.dsn(db), row_factory=dict_row) as c:
        c.execute(
            "DELETE FROM ops.production_monthly WHERE asset_id = 'F2' AND fiscal_period = date_trunc('month', %s::date)",
            (asof,),
        )
        rows = [
            {k: float(v) if isinstance(v, Decimal) else v for k, v in r.items()}
            for r in c.execute(dashboards.render(tile["sql"], values)).fetchall()
        ]
        c.rollback()
    fields = _row(rows, part="check", label="Fields with actual, budget and volume")
    ledger = _row(rows, part="check", label="Ledger · Upstream fields · EBITDA · USD m")
    act = _row(rows, part="bridge", label="Actual")["value"]
    assert (fields["a"], fields["b"], fields["kind"]) == (1, 2, "Brask field")
    assert not _close(ledger["a"], act), (ledger, act)
    # the old badge's arithmetic still holds on the incomplete bridge: why it could not be the check
    b = {r["label"]: r["value"] for r in rows if r["part"] == "bridge"}
    drivers = b["Price"] + b["Volume"] + b["Lifting cost"] + b["Unexplained"]
    assert _close(b["Budget"] + drivers, b["Actual"])


# ----------------------------------------------------------------------------------------------- M1 FF-V-04: one contract


def _contract(db: str, cockpit: dict[str, Any], monkeypatch: pytest.MonkeyPatch, period: str = "mom",
              region: str = "all") -> Any:
    """The variance contract over the fixture: the dashboard engine is a stand-in that runs the cockpit tiles on the
    fixture database exactly as ``run_tile`` composes them (the contract adds no arithmetic of its own)."""
    from auto_ontology.server.fpa import variance_contract as vc
    from auto_ontology.server.packs import dashboards

    def dashboard(tenant, dash_id, per, filters, uid, only=None):  # noqa: ANN001, ANN202
        asof = _query(db, cockpit["asof_sql"])[0]["asof"]
        w = dashboards.windows(asof, per, cockpit.get("period_basis", "flow"))
        tiles = [{"id": t, "rows": run_tile(db, cockpit, t, region=filters.get("region", "all"), period=per)}
                 for t in sorted(only or vc.TILES)]
        return {"period": per, "period_label": per, "windows": w, "tiles": tiles}

    def versions(tenant, uid, per, filters):  # noqa: ANN001, ANN202
        from modules._platform import registry

        shared = registry.get("budgeting_fpa").shared_sql("corvane_energy_group")
        asof = _query(db, cockpit["asof_sql"])[0]["asof"]
        values = {**(cockpit.get("thresholds") or {}), "entity": "all", "region": "all",
                  **dashboards.windows(asof, per, cockpit.get("period_basis", "flow"))}
        return _query(db, dashboards.render(dashboards.with_shared({"with": shared}, vc.VERSIONS_SQL), values))[0]

    monkeypatch.setattr(vc.D, "pack_for", lambda t: cockpit)
    monkeypatch.setattr(vc.D, "dashboard", dashboard)
    monkeypatch.setattr(vc, "_versions", versions)
    monkeypatch.setattr(vc, "_data_version", lambda t: "fixture")
    tenant = SimpleNamespace(tenant_id="halvard_energy_group", reporting_currency="USD")
    return vc.result(tenant, "u", period, {"region": region} if region != "all" else {})


def test_ff_v04_the_contract_is_the_dashboards_figures(db: str, cockpit: dict[str, Any], monkeypatch: pytest.MonkeyPatch):
    """One truth: every variance of the contract equals the tree row, the KPI and the investigation it cites; a
    missing comparison is null with its coverage (Halvard retail has no forecast), never 0."""
    res = _contract(db, cockpit, monkeypatch)
    tree = {r["id"]: r for r in run_tile(db, cockpit, "tree")}
    assert len(res.lines) == len(tree)
    for ln in res.lines:
        row = tree[ln.id]
        for v in ln.variances:
            col = {"budget": "vs_budget", "prior_year": "vs_prior", "forecast": "vs_forecast"}[v.comparison]
            assert v.variance == row[col] and v.coverage.missing == (row[f"miss_{col}"] or 0), (ln.id, v)
    def fc(line_id: str) -> Any:
        return next(v for v in next(ln for ln in res.lines if ln.id == line_id).variances if v.comparison == "forecast")

    rt1, hdn = fc("EBITDA|c:CC-RT1"), fc("EBITDA|e:HDN")
    assert rt1.variance is None and rt1.text == "No forecast" and (rt1.coverage.lines, rt1.coverage.missing) == (2, 2)
    n = hdn.coverage.lines
    assert hdn.variance is None and hdn.coverage.missing == 2 and hdn.text == f"Partial · {n - 2} of {n} lines"
    kpi = _row(run_tile(db, cockpit, "kpis"), label="Actual vs budget, last month")
    head = next(h for h in res.headline if h.label == "Actual vs budget, last month")
    assert head.variance == kpi["value"] and _close(head.actual - head.comparison, kpi["value"], 1e-3)
    inv = {r["label"]: r["value"] for r in run_tile(db, cockpit, "investigation") if r["part"] == "bridge"}
    assert {s.label: s.value for s in res.bridge.steps} == inv and res.bridge.residual == inv["Unexplained"]
    assert [c.status for c in res.bridge.checks] == ["ok", "ok", "ok", res.bridge.checks[3].status]
    assert {c.key: (c.version.id if c.version else None) for c in res.comparisons} == {
        "budget": "B26", "prior_year": None, "forecast": "LE-09"}  # the fixture's versions
    assert res.comparisons[0].version.status  # the budget's status is stated (approved/locked), never assumed
    assert (res.comparisons[2].label, res.comparisons[2].version.status) == ("Last Approved Forecast (Sept)", "published")


def test_ff_v04_the_contract_follows_the_region_filter(db: str, cockpit: dict[str, Any], monkeypatch: pytest.MonkeyPatch):
    res = _contract(db, cockpit, monkeypatch, region="RS")
    inv = {r["label"]: r["value"] for r in run_tile(db, cockpit, "investigation", region="RS") if r["part"] == "bridge"}
    assert {s.label: s.value for s in res.bridge.steps} == inv and res.filters["region"] == "RS"


def test_ff_v04_agent_facts_cite_the_contracts_rows(db: str, cockpit: dict[str, Any], monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.fpa import variance_contract as vc

    res = _contract(db, cockpit, monkeypatch)
    facts = vc.facts(res)
    assert facts[0].startswith("Compared with budget: ") and "forecast: " in facts[0]  # versions and their status
    assert facts[1].startswith("Actual vs budget, last month: ") and facts[1].endswith(
        "[fpa-performance#kpis:Actual vs budget, last month]")
    assert any("vs forecast: No forecast" in f or "vs forecast: Partial" in f for f in facts)  # never "+0.0"
    assert facts[-1].startswith("Upstream bridge, the last closed month") and "Checks: " in facts[-1]


def test_ff_v04_screen_and_contract_grade_the_checks_alike():
    """The four checks are written twice (the screen in TypeScript, the contract in Python): one case set binds them."""
    import json
    from pathlib import Path

    from auto_ontology.server.fpa import variance_contract as vc

    root = Path(__file__).resolve().parents[3]
    cases = json.loads((root / "frontend/components/packs/varianceChecks.cases.json").read_text())["cases"]
    assert len(cases) >= 7
    for c in cases:
        got = {x.id: [x.status, x.text] for x in vc.bridge_checks(c["rows"])}
        for cid, want in c["want"].items():
            assert got[cid] == want, (c["name"], cid, got[cid], want)


# ----------------------------------------------------------------------------------------------- M2 FF-V-05: comparison governance


def test_ve_p1_03_material_variances_follow_the_organisations_materiality(db: str, cockpit: dict[str, Any]):
    """VE-P1-03: the cockpit counts a variance as material above the organisation's absolute materiality (Admin →
    Modules, ``materiality_abs_usd_m``, default USD 5 m), not a fixed 5 in the SQL, and says the threshold it used.
    Three commentary rows (USD 8, 3 and 1.5 m) are added in a transaction that is rolled back."""
    import psycopg
    from psycopg.rows import dict_row

    from auto_ontology.server.packs import dashboards

    assert cockpit["thresholds"]["materiality_abs_usd_m"] == 5  # the module default
    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    dash = next(d for d in cockpit["dashboards"] if d["id"] == "fpa-performance")
    kpis = next(t for t in dash["tiles"] if t["id"] == "kpis")

    def material(threshold: float) -> dict[str, Any]:
        values = {**cockpit["thresholds"], "materiality_abs_usd_m": threshold, "entity": "all", "region": "all",
                  **dashboards.windows(asof, "mom", cockpit.get("period_basis", "flow"))}
        with psycopg.connect(ffv.dsn(db), row_factory=dict_row) as c:
            for no, amt, status in ((9001, 8.0, "Accepted"), (9002, 3.0, "Draft"), (9003, -1.5, "Draft")):
                c.execute("INSERT INTO fpa_store.variance_commentary (variance_no, entity_id, variance_line, pl_line, "
                          "amount_usd_m, commentary_status, owner_name, fiscal_period) "
                          "VALUES (%s, 'HUP', %s, 'Revenue', %s, %s, 'Owner', date_trunc('month', %s::date))",
                          (no, f"line {no}", amt, status, asof))
            rows = c.execute(dashboards.render(kpis["sql"], values)).fetchall()
            c.rollback()
        return next(r for r in rows if r["label"] == "Material variances")

    at5, at2 = material(5), material(2)
    assert (at5["value"], at2["value"]) == (1, 2)  # 8 only; then 8 and 3 (1.5 stays below either)
    assert at5["tag"].endswith("· above USD 5 m") and at2["tag"].endswith("· above USD 2 m")
    assert "above USD 2 m" in at2["how"]


def test_ve_p1_01_the_contract_and_the_badge_name_the_last_approved_forecast(db: str, cockpit: dict[str, Any]):
    """The Forecast badge says which forecast every variance compares with, and that a newer draft exists."""
    from auto_ontology.server.packs import dashboards

    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    values = {**cockpit["thresholds"], "entity": "all", "region": "all",
              **dashboards.windows(asof, "mom", cockpit.get("period_basis", "flow"))}
    dash = next(d for d in cockpit["dashboards"] if d["id"] == "fpa-performance")
    badge = next(b for b in dash["badges"] if b["label"] == "Forecast")
    got = _query(db, dashboards.render(badge["sql"], values))[0]
    assert got["value"] == "vs Forecast: Last Approved Forecast (Sept) · newer draft LE-10 (working)", got


# ----------------------------------------------------------------------------------------------- M2 FF-V-06: drivers and measures


def _tile_in_tx(db: str, cockpit: dict[str, Any], tile_id: str, setup: list[tuple[str, tuple]], period: str = "mom") -> list[dict[str, Any]]:
    """A tile run after ``setup`` statements, in one transaction that is rolled back (the shared fixture is untouched)."""
    import psycopg
    from psycopg.rows import dict_row

    from auto_ontology.server.packs import dashboards

    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    values = {**cockpit["thresholds"], "entity": "all", "region": "all",
              **dashboards.windows(asof, period, cockpit.get("period_basis", "flow"))}
    dash = next(d for d in cockpit["dashboards"] if d["id"] == "fpa-performance")
    tile = next(t for t in dash["tiles"] if t["id"] == tile_id)
    with psycopg.connect(ffv.dsn(db), row_factory=dict_row) as c:
        for sql, args in setup:
            c.execute(sql, args)
        rows = [{k: float(v) if isinstance(v, Decimal) else v for k, v in r.items()}
                for r in c.execute(dashboards.render(tile["sql"], values)).fetchall()]
        c.rollback()
    return rows


def test_ve_p1_08_the_driver_bridge_marks_its_rests(db: str, cockpit: dict[str, Any]):
    """VE-P1-08: the other Opex — the Opex gap the cost index does not explain — is marked `residual` and named
    "unexplained"; price and margin is the revenue gap after the measured volume effect (the price/volume split, as in
    the investigation) and stays a driver; the bridge still adds up from budget to actual."""
    rows = run_tile(db, cockpit, "drivers")
    kinds = {r["step"]: r["kind"] for r in rows}
    assert kinds["Other Opex (unexplained)"] == "residual" and kinds["Price and margin"] == "delta"
    assert kinds["Volume"] == "delta" and kinds["Cost inflation"] == "delta"
    v = {r["step"]: r["value"] for r in rows}
    steps = sum(x for k, x in v.items() if kinds[k] in ("delta", "residual") and x is not None)
    assert _close(v["Budget"] + steps, v["Actual"], 1e-9)


def test_ve_p1_02_an_unavailable_cost_index_is_not_a_zero_driver(db: str, cockpit: dict[str, Any]):
    """VE-P1-02: without a cost index for the period, cost inflation is unavailable (null, shown "n/a"), never 0; the
    whole Opex gap stays in the Opex rest, so the bridge still adds up."""
    rows = run_tile(db, cockpit, "drivers")
    v = {r["step"]: r["value"] for r in rows}
    assert v["Cost inflation"] is None
    assert v["Other Opex (unexplained)"] is not None


def test_ve_p1_07_tree_volumes_weigh_each_month_by_its_days(db: str, cockpit: dict[str, Any]):
    """VE-P1-07: an average daily rate over a period weighs each month by its days. Ardent (F1) gets an October row
    (31 days, 20 against a plan of 9) beside November (30 days, 10 against 9): year to date the variance is
    (20×31 + 10×30 − 9×61) / 61 = 6.082 kboe/d, not the month average (11 + 1) / 2 = 6.0."""
    rows = _tile_in_tx(db, cockpit, "tree", [(
        "INSERT INTO ops.production_monthly (asset_id, fiscal_period, actual_volume, plan_volume) "
        "VALUES ('F1', '2026-10-01', 20, 9)", ())], period="ytd")
    f1 = next(r for r in rows if r["metric"] == "Production volume" and str(r["id"]).endswith("F1"))
    assert _close(f1["vs_budget"], (20 * 31 + 10 * 30 - 9 * 61) / 61, 1e-6), f1


# ----------------------------------------------------------------------------------------------- M2 FF-V-08a: variance cases


def test_ff_v08_case_lines_add_up_to_the_trees_entities(db: str, cockpit: dict[str, Any]):
    """The WS4 cases read the dashboard's own ledger and budget (no second ledger): per entity, the cases' lines
    (actual − budget, P&L lines with a budget) add up to the variance tree's EBITDA against budget, last month."""
    from modules._platform import registry

    from auto_ontology.server.fpa import variance_cases as vcs
    from auto_ontology.server.packs import dashboards

    asof = _query(db, cockpit["asof_sql"])[0]["asof"]
    values = {**cockpit["thresholds"], "entity": "all", "region": "all",
              **dashboards.windows(asof, "mom", cockpit.get("period_basis", "flow"))}
    shared = registry.get("budgeting_fpa").shared_sql("corvane_energy_group")
    lines = _query(db, dashboards.render(dashboards.with_shared({"with": shared}, vcs.LINES_SQL), values))
    assert lines and all(r["comparison"] == "B26" for r in lines)
    by_ent: dict[str, float] = {}
    for r in lines:
        if r["budget"] is not None:
            by_ent[r["entity_id"]] = by_ent.get(r["entity_id"], 0.0) + (r["actual"] or 0.0) - r["budget"]
    tree = {r["id"]: r for r in run_tile(db, cockpit, "tree") if r["metric"] == "EBITDA" and r["level"] == 0}
    for ent, v in by_ent.items():
        assert _close(tree[f"EBITDA|e:{ent}"]["vs_budget"], v), (ent, v, tree[f"EBITDA|e:{ent}"])
