"""D1 Executive Overview (Budgeting & FP&A V3) on Nerava Energy Group's canonical layer.

Every tile is read through the platform's dashboard engine (packs/dashboards.py, provider fpa_v3) exactly as the app
reads it, only without the connector layer (a read-only connection to the same database). Each figure is compared
with an independent SQL statement written here, the October 2026 Upstream bridge with the fixture
FX-A-OCT2026-UPSTREAM-EBITDA, an organisation without the data binding gets the calm empty state, and another
organisation never reads Nerava's database. Skipped without PostgreSQL or without the loaded Nerava database.
"""

from __future__ import annotations

import dataclasses
import math
import os
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from auto_ontology.server import tenancy
from auto_ontology.server.fpa_v3 import tiles as T
from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import tenantdb

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)
NEG = "nerava_energy_group"
M = 1e6


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _ready() -> bool:
    try:
        with psycopg.connect(tenancy._dsn(NEG), connect_timeout=5) as c:
            return bool(
                c.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_name = 'fact_gl_line'"
                ).fetchone()
            )
    except Exception:  # noqa: BLE001
        return False


def sql(q: str) -> list[dict[str, Any]]:
    """An independent read of the Nerava database (the test's own statement)."""
    with psycopg.connect(tenancy._dsn(NEG), row_factory=dict_row) as c:
        return [{k: _plain(v) for k, v in r.items()} for r in c.execute(q).fetchall()]


def one(q: str) -> float:
    return float(next(iter(sql(q)[0].values())) or 0)


@pytest.fixture
def neg(monkeypatch):
    if not _ready():
        pytest.skip("the Nerava database is not loaded")
    seen: list[str] = []

    def query(database: str, statement: str, **_: Any) -> list[dict[str, Any]]:
        seen.append(database)
        with psycopg.connect(tenancy._dsn(database), row_factory=dict_row) as c:
            c.execute("SET TRANSACTION READ ONLY")
            return [
                {k: _plain(v) for k, v in r.items()}
                for r in c.execute(tenantdb.guard(statement)).fetchall()
            ]

    monkeypatch.setattr(tenantdb, "query", query)
    neg_t = next(t for t in tenancy.SEED if t.tenant_id == NEG)
    other = dataclasses.replace(
        next(t for t in tenancy.SEED if t.tenant_id == "cedarline_group"),
        modules=("fpa_v3",),
    )
    tenants = {NEG: neg_t, other.tenant_id: other}
    monkeypatch.setattr(tenancy, "_load", lambda t: tenants.get(t))
    monkeypatch.setattr(
        tenancy, "for_user", lambda u: {"u-neg": neg_t, "u-other": other}.get(u or "")
    )
    D._provider_packs.clear()
    D._packs.clear()
    yield {"tenant": neg_t, "other": other, "seen": seen}
    D._provider_packs.clear()


def dash(t, period: str = "month", **filters: str) -> dict[str, Any]:
    return D.dashboard(t, T.D1, period, filters, None)


def tile(d: dict[str, Any], tid: str) -> dict[str, Any]:
    return next(x for x in d["tiles"] if x["id"] == tid)


def kpi(d: dict[str, Any], label_start: str) -> dict[str, Any]:
    return next(
        r for r in tile(d, "kpis")["rows"] if r["label"].startswith(label_start)
    )


GL_EBITDA = "SELECT -sum(amount_usd) FROM fact_gl_line WHERE in_ebitda AND period_id BETWEEN '{a}' AND '{b}' {ents}"
PLAN = "SELECT -sum(amount_usd) FROM fact_plan WHERE {what} AND version_id = '{v}' AND period_id BETWEEN '{a}' AND '{b}' {ents}"
UP = "AND entity_id IN (SELECT entity_id FROM dim_entity WHERE segment = 'SEG-UP')"


# ----------------------------------------------------------------------------------------------- catalog


def test_catalog_lists_d1_with_its_filters_periods_and_currency(neg):
    cat = D.catalog(neg["tenant"])
    assert [d["id"] for d in cat["dashboards"]] == [T.D1]
    d = cat["dashboards"][0]
    assert (
        d["title"] == "Executive Overview"
        and d["module"] == "fpa_v3"
        and d["default_period"] == "month"
    )
    assert [p["value"] for p in d["periods"]] == ["month", "ytd"]
    assert (
        cat["currency"] == {"code": "USD", "symbol": "$"}
        and cat["asof"] == "2026-10-31"
    )
    f = {x["id"]: x for x in cat["filters"]}
    assert set(f) == {"month", "entity", "segment", "version"}
    closed = [
        r["period_id"]
        for r in sql(
            "SELECT period_id FROM fact_period_status WHERE status = 'closed' "
            "AND period_id LIKE '2026-%' ORDER BY 1"
        )
    ]
    # "all" = the last closed month; the other closed months of the year are options, never an open month
    assert f["month"]["all_label"] == "Last closed month (Oct 2026)"
    assert sorted(o["value"] for o in f["month"]["options"]) == closed[:-1]
    assert {o["label"] for o in f["entity"]["options"]} == {
        r["name"] for r in sql("SELECT name FROM dim_entity")
    }
    assert f["version"]["all_label"] == "Official versions"


def test_unknown_filter_value_is_refused(neg):
    with pytest.raises(HTTPException) as e:
        dash(neg["tenant"], month="2026-11")  # an open month is not offered
    assert e.value.status_code == 422


def test_every_tile_follows_the_tile_contract(neg):
    d = dash(neg["tenant"])
    assert [t["id"] for t in d["tiles"]] == [i for i, _, _ in T.TILES[T.D1]]
    assert d["header_meta"] and d["currency"]["code"] == "USD"
    for t in d["tiles"]:
        assert not t.get("error"), (t["id"], t.get("error"))
        assert t["rows"] and t["source_labels"], t["id"]
        if t["type"] == "table":
            keys = {c["key"] for c in t["columns"]}
            assert all(set(r) <= keys for r in t["rows"]), t["id"]
    used = {r["metric_id"] for r in tile(d, "kpis")["rows"]}
    assert used <= {g["metric_id"] for g in d["glossary"]}


# ----------------------------------------------------------------------------------------------- KPI row


def test_kpis_equal_independent_sql(neg):
    d = dash(neg["tenant"])
    bud_rev = one(
        PLAN.format(
            what="mgmt_line LIKE 'REV%'",
            v="BUD-2026",
            a="2026-01",
            b="2026-12",
            ents="",
        )
    )
    assert kpi(d, "FY 2026 approved budget")["value"] == pytest.approx(
        bud_rev, abs=0.01
    )
    a = one(GL_EBITDA.format(a="2026-01", b="2026-10", ents=""))
    b = one(
        PLAN.format(what="in_ebitda", v="BUD-2026", a="2026-01", b="2026-10", ents="")
    )
    k = kpi(d, "EBITDA, year to date")
    assert k["value"] == pytest.approx(a, abs=0.01) and k["prev"] == pytest.approx(
        b, abs=0.01
    )
    assert kpi(d, "EBITDA variance")["value"] == pytest.approx(a - b, abs=0.02)
    # LE: actual Jan–Oct + LE3-2026 (latest locked LE with cutover by Oct) for Nov–Dec, against the FY budget
    le = a + one(
        PLAN.format(what="in_ebitda", v="LE3-2026", a="2026-11", b="2026-12", ents="")
    )
    k = kpi(d, "EBITDA latest estimate")
    assert k["value"] == pytest.approx(le, abs=0.02)
    assert k["prev"] == pytest.approx(
        one(
            PLAN.format(
                what="in_ebitda", v="BUD-2026", a="2026-01", b="2026-12", ents=""
            )
        ),
        abs=0.01,
    )
    assert "LE3-2026" in k["how"]
    ocf = one(
        "SELECT -sum(amount_usd) FROM fact_gl_line WHERE period_id BETWEEN '2026-01' AND '2026-10' AND "
        "(in_ebitda OR (account_native IN ('110100','110200','130100','200100','200200','200300','200400') "
        "AND doc_type <> 'OB'))"
    )
    assert kpi(d, "Operating cash flow")["value"] == pytest.approx(ocf, abs=0.05)
    cap = one(
        "SELECT sum(x.amount_usd) FROM fact_afe_actual x JOIN dim_afe a USING (afe_id) WHERE NOT a.expensed "
        "AND x.period_id BETWEEN '2026-01' AND '2026-10'"
    )
    ph = one(
        "SELECT sum(p.current_usd) FROM fact_afe_phasing p JOIN dim_afe a USING (afe_id) WHERE NOT a.expensed "
        "AND p.period_id BETWEEN '2026-01' AND '2026-10'"
    )
    k = kpi(d, "Capex vs AFE budget")
    assert k["value"] == pytest.approx(cap, abs=0.01) and k["prev"] == pytest.approx(
        ph, abs=0.01
    )
    # decisions: a labelled empty slot, never a number
    k = kpi(d, "Decisions awaiting me")
    assert (
        k["value"] is None
        and k["sub"] == "No workflow yet"
        and "No decision workflow" in k["how"]
    )


def test_critical_risks_count_their_records(neg):
    d = dash(neg["tenant"])
    breaches = one(
        "SELECT count(*) FROM fact_threshold_breach WHERE period_id = '2026-10' AND level = 'entity' "
        "AND variance_usd < 0"
    )
    disputes = one(
        "SELECT count(*) FROM fact_jv_dispute WHERE status = 'open' AND raised_on <= '2026-10-31'"
    )
    outages = one(
        "SELECT count(*) FROM fact_downtime_event WHERE kind = 'U' AND start_date <= '2026-10-31' "
        "AND end_date >= '2026-10-01'"
    )
    afes = one("""WITH ch AS (SELECT afe_id, sum(amount_usd) s FROM fact_afe_change WHERE status = 'approved'
                              AND decided_on <= '2026-10-31' GROUP BY 1),
                       e AS (SELECT DISTINCT ON (afe_id) afe_id, eac_usd FROM fact_afe_eac
                             WHERE version_date <= '2026-10-31' ORDER BY afe_id, version DESC)
                  SELECT count(*) FROM dim_afe a LEFT JOIN ch USING (afe_id) JOIN e USING (afe_id)
                  WHERE a.status = 'in_progress'
                    AND e.eac_usd - (a.baseline_amount + coalesce(ch.s, 0)) >=
                        (SELECT abs_usd FROM ref_materiality WHERE level = 'entity')""")
    assert kpi(d, "Critical risks")["value"] == breaches + disputes + outages + afes
    assert (
        outages == 2 and disputes == 2
    )  # INC-2026-UAEB-01 (EV-0007, EV-0008); DSP-QJV-2026-01, DSP-UJV-2026-02


# ----------------------------------------------------------------------------------------------- cards


def test_bridge_ties_to_the_october_upstream_fixture(neg):
    d = dash(neg["tenant"], segment="SEG-UP")
    rows = {r["step"]: r["value"] / M for r in tile(d, "bridge")["rows"]}
    expect = {
        "Budget EBITDA": 468,
        "Price": 26,
        "Volume / downtime": -44,
        "Lifting / intervention": -11,
        "FX": -3,
        "Other": -5,
        "Actual EBITDA": 431,
    }
    assert set(rows) == set(expect)  # no "Unexplained" step: the identity holds
    for k, v in expect.items():
        assert rows[k] == pytest.approx(v, abs=0.001), k  # fixture tolerance: USD 1,000
    assert abs(tile(d, "bridge")["residual"]) < 1


def test_bridge_identity_holds_for_the_group_and_ytd(neg):
    for period in ("month", "ytd"):
        t = tile(dash(neg["tenant"], period), "bridge")
        start = t["rows"][0]["value"]
        end = t["rows"][-1]["value"]
        assert start + sum(
            r["value"] for r in t["rows"] if r["kind"] == "delta"
        ) == pytest.approx(end, abs=1)
    a = one(GL_EBITDA.format(a="2026-01", b="2026-10", ents=""))
    assert end == pytest.approx(a, abs=0.01)


def test_trend_rows_are_the_monthly_actuals_budget_and_le(neg):
    t = tile(dash(neg["tenant"]), "trend")
    by = {(r["series"], r["x"][:7]): r["value"] for r in t["rows"]}
    for m in ("2026-01", "2026-10"):
        assert by[("EBITDA actual", m)] == pytest.approx(
            one(GL_EBITDA.format(a=m, b=m, ents="")), abs=0.01
        )
        assert by[("Revenue budget", m)] == pytest.approx(
            one(
                PLAN.format(
                    what="mgmt_line LIKE 'REV%'", v="BUD-2026", a=m, b=m, ents=""
                )
            ),
            abs=0.01,
        )
    assert ("EBITDA actual", "2026-11") not in by  # an open month is never an actual
    assert {m for s, m in by if s == "EBITDA LE"} == {"2026-11", "2026-12"}


def test_segments_and_drivers_equal_independent_sql(neg):
    d = dash(neg["tenant"])
    seg = {r["segment"]: r for r in tile(d, "segments")["rows"]}
    up = seg["Upstream"]
    assert up["ebitda"] == pytest.approx(431e6, abs=1e3) and up[
        "budget"
    ] == pytest.approx(468e6, abs=1e3)
    assert (
        up["status"] == "Off track"
    )  # −37m: beyond USD 10m and 3 % of budget (MAT-SEG)
    assert seg["Downstream"]["status"] == "On track"
    drv = tile(d, "drivers")["rows"]
    assert [abs(r["value"]) for r in drv] == sorted(
        (abs(r["value"]) for r in drv), reverse=True
    )
    lines = {
        r["name"]: r["v"]
        for r in sql(
            """SELECT m.name, coalesce(a.v, 0) - coalesce(b.v, 0) AS v FROM dim_mgmt_line m
           LEFT JOIN (SELECT mgmt_line, -sum(amount_usd) v FROM fact_gl_line WHERE in_ebitda AND period_id = '2026-10'
                      GROUP BY 1) a ON a.mgmt_line = m.id
           LEFT JOIN (SELECT mgmt_line, -sum(amount_usd) v FROM fact_plan WHERE in_ebitda AND period_id = '2026-10'
                      AND version_id = 'BUD-2026' GROUP BY 1) b ON b.mgmt_line = m.id"""
        )
    }
    for r in drv:
        assert r["value"] == pytest.approx(lines[r["label"]], abs=0.02)


def test_risks_cycle_operations_and_brief_carry_their_records(neg):
    d = dash(neg["tenant"])
    risks = {r["record"]: r for r in tile(d, "risks")["rows"]}
    assert risks["DSP-QJV-2026-01"]["value"] == pytest.approx(1655580.09)
    ev = sql(
        "SELECT deferred_gross_oil_bbl FROM fact_downtime_event WHERE event_id = 'EV-0007'"
    )[0]
    px = one("""SELECT -sum(p.amount_usd) / sum(p.qty) FROM fact_plan p JOIN dim_profit_centre pc ON pc.id = p.profit_centre_id
                WHERE pc.asset = 'FLD-UAE-B' AND p.version_id = 'BUD-2026' AND p.mgmt_line = 'REV_OIL'
                  AND p.period_id = '2026-10'""")
    assert risks["EV-0007"]["value"] == pytest.approx(
        ev["deferred_gross_oil_bbl"] * 1.0 * px, abs=0.05
    )
    low = risks["PD27-LOW"]
    bbl = one(
        "SELECT sum(qty) FROM fact_plan WHERE version_id = 'BUD-2027-WRK' AND mgmt_line = 'REV_OIL'"
    )
    assert low["kind"] == "Risk" and low["value"] == pytest.approx(
        (80 - 65) * bbl, abs=0.5
    )
    assert risks["PD27-HIGH"]["kind"] == "Opportunity"
    cyc = {r["step"]: r for r in tile(d, "cycle")["rows"]}
    assert (
        cyc["Actuals locked (W3)"]["status"] == "Locked"
        and "ACT-2026-10" in cyc["Actuals locked (W3)"]["record"]
    )
    assert cyc["Management pack (W7)"]["status"] == "Not recorded"
    assert "LE3-2026" in cyc["Forecast (W5)"]["record"]
    ops = {r["measure"]: r for r in tile(d, "operations")["rows"]}
    assert (
        ops["Brent break-even"]["actual"] is None
        and ops["Refining gross margin"]["plan"] is None
    )
    boe = one(
        "SELECT sum(net_boe) / count(DISTINCT prod_date) FROM fact_production_daily WHERE period_id = '2026-10'"
    )
    assert ops["Net production"]["actual"] == pytest.approx(boe, abs=0.05)
    brief = tile(d, "brief")
    assert brief["subtitle"] == "Draft · computed, not an AI text · not accepted"
    e = {r["measure"]: r for r in brief["rows"]}["EBITDA"]
    assert e["change"] == pytest.approx(
        one(GL_EBITDA.format(a="2026-10", b="2026-10", ents=""))
        - one(GL_EBITDA.format(a="2026-09", b="2026-09", ents="")),
        abs=0.02,
    )


def test_versions_and_badges_come_from_the_registers(neg):
    d = dash(neg["tenant"])
    badges = {b["label"]: b["value"] for b in d["badges"]}
    assert badges["Budget"] == "BUD-2026 · official (locked)"
    assert badges["Latest estimate"] == "LE3-2026 · official (locked)"
    assert badges["Actuals"] == "ACT-2026-10 · locked" and badges["Currency"] == "USD"
    assert badges["Price deck"] == "LE26Q3 v1 · Base"
    w = dash(neg["tenant"], version="working")
    assert {b["label"]: b["value"] for b in w["badges"]}[
        "Latest estimate"
    ] == "LE4-2026-WRK · working (not official)"
    # before any LE cutover there is no latest estimate: a labelled empty slot, not a figure
    jan = dash(neg["tenant"], month="2026-01")
    k = kpi(jan, "EBITDA latest estimate")
    assert k["value"] is None and "No official latest estimate" in k["sub"]


# ----------------------------------------------------------------------------------------------- isolation


def test_an_organisation_without_the_binding_gets_the_calm_empty_state(neg):
    d = D.dashboard(neg["other"], T.D1, None, {}, None)
    assert d["tiles"] and all(
        not t["rows"] and t["empty"] == T.UNBOUND for t in d["tiles"]
    )
    assert NEG not in neg["seen"]  # it never touched Nerava's database


def test_another_organisation_cannot_read_nerava_through_the_api(neg):
    from fastapi import FastAPI  # noqa: PLC0415

    app = FastAPI()
    app.include_router(
        D.router, prefix="/api"
    )  # the dashboard routes as the API serves them
    client = TestClient(app)
    own = client.get(
        f"/api/packs/dashboards/{T.D1}",
        params={"segment": "SEG-UP"},
        headers={tenancy.USER_HEADER: "u-neg"},
    )
    assert own.status_code == 200 and tile(own.json(), "bridge")["rows"]
    neg["seen"].clear()
    other = client.get(
        f"/api/packs/dashboards/{T.D1}", headers={tenancy.USER_HEADER: "u-other"}
    )
    assert other.status_code == 200
    assert all(not t["rows"] for t in other.json()["tiles"]) and NEG not in neg["seen"]
    # Nerava's filter values mean nothing to the other organisation: its tiles stay empty
    other = client.get(
        f"/api/packs/dashboards/{T.D1}",
        params={"entity": "NEG-002"},
        headers={tenancy.USER_HEADER: "u-other"},
    )
    assert all(not t["rows"] for t in other.json()["tiles"]) and NEG not in neg["seen"]
    assert (
        client.get(f"/api/packs/dashboards/{T.D1}").status_code == 403
    )  # no person, no data
