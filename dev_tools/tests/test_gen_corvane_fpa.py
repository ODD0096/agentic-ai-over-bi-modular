"""Corvane (fictional) warehouse generator: the rows reconcile to the cockpit's story, without a database."""

from collections import defaultdict
from datetime import date
from decimal import Decimal as D

import pytest

from auto_ontology.server.predict import forecasts
from dev_tools import gen_corvane_fpa as g
from dev_tools.gen_corvane_fpa import ACC, CODES, generate


@pytest.fixture(scope="module")
def t():
    return {name: [dict(zip([c for c, _ in cols], r)) for r in rows] for name, (cols, rows) in generate().items()}


def _ebitda(lines, pred=lambda r: True):
    return sum(r["pl_amount_usd_m"] for r in lines if pred(r))


def test_shape(t):
    assert len(t) == 56
    assert len({n.split(".")[0] for n in t}) == 10
    assert len(t["predictive.approved_forecast"]) == 48 and len(t["fpa_store.process_task"]) == 40


def test_actual_and_budget(t):
    fy = [r for r in t["erp_fin.gl_line"] if r["fiscal_period"].year == 2026]
    assert _ebitda(fy) == D("15008")
    assert _ebitda(fy, lambda r: r["fiscal_period"] == date(2026, 10, 1)) == D("1482")
    assert sum(r["pl_amount_usd_m"] for r in fy if r["pl_line"] == "Revenue") == D("28050")
    plan = defaultdict(list)
    for r in t["erp_fin.plan_line"]:
        plan[r["version_id"]].append(r)
    assert _ebitda(plan["BUD-26"]) == D("17640")
    assert _ebitda(plan["BUD-26"], lambda r: r["fiscal_period"].month <= 10) == D("14704")
    assert _ebitda(plan["BUD-26"], lambda r: r["fiscal_period"].month == 10) == D("1471")
    assert sum(r["pl_amount_usd_m"] for r in plan["BUD-26"] if r["pl_line"] == "Revenue") == D("32350")
    assert _ebitda(plan["LE-09"]) == D("17918")
    assert _ebitda(plan["LE-10"]) == D("17927")
    assert _ebitda(plan["LE-10"], lambda r: r["fiscal_period"].month >= 11) == D("2919")
    assert sum(r["pl_amount_usd_m"] for r in plan["LE-10"] if r["pl_line"] == "Revenue") == D("33405")


def test_entities(t):
    cc = {r["cost_centre_id"]: r["entity_id"] for r in t["erp_fin.cost_centre"]}
    fy = [r for r in t["erp_fin.gl_line"] if r["fiscal_period"].year == 2026]
    got = {e: _ebitda(fy, lambda r, e=e: cc[r["cost_centre_id"]] == e) for e in ("up", "dn", "mc")}
    assert got == {"up": D("12778"), "dn": D("1346"), "mc": D("884")}


def test_budget_codes(t):
    bc = t["erp_fin.budget_code"]
    assert len(bc) == 20 and sum(r["approved_budget_usd_m"] for r in bc) == 4184
    docs = [r for r in t["proc.commitment_document"] if r["document_status"] == "open" and not r["is_duplicate"]]
    assert sum(r["open_value_usd_m"] for r in docs) == D("776.1")
    by_code = defaultdict(D)
    for r in docs:
        by_code[r["budget_code"]] += r["open_value_usd_m"]
    assert all(by_code[c[0]] == c[7] for c in CODES)
    # opex actual: controllable GL on the code's cost centre; capex actual: AFE monthly cost
    cc_code = {r["cost_centre_id"]: r["budget_code"] for r in t["erp_fin.cost_centre"]}
    actual = defaultdict(D)
    for r in t["erp_fin.gl_line"]:
        if r["fiscal_period"].year == 2026 and ACC[r["account_id"]][4]:
            actual[cc_code[r["cost_centre_id"]]] += r["amount_usd_m"]
    for r in t["capex.afe_cost_monthly"]:
        actual[r["afe_id"]] += r["actual_usd_m"]
    assert all(actual[c[0]] == c[6] for c in CODES)
    assert sum(actual.values()) == D("3368")
    over = [c[0] for c in CODES if actual[c[0]] + by_code[c[0]] > c[5]]
    assert len(over) == 9


def test_series_follow_the_ledger(t):
    gl = defaultdict(D)
    for r in t["erp_fin.gl_line"]:
        gl[r["fiscal_period"]] += r["pl_amount_usd_m"]
    rows = t["fpa_series.group_ebitda_monthly"]
    # the months the ledger has follow it; the two years before the ERP come from the legacy reporting archive
    assert len(rows) == 34 + 24
    for r in rows:
        if r["period_month"] in gl:
            assert r["ebitda_usd_m"] == gl[r["period_month"]]
    assert sum(1 for r in rows if r["period_month"] not in gl) == 24
    prod = [r["production_kboe_d"] for r in t["fpa_series.upstream_production_monthly"]][24:]
    assert min(prod) == D("401.26") and prod[-1] == max(prod) == D("430.37")
    brent = [r["brent_usd_bbl"] for r in t["mkt.market_price_monthly"]]
    assert min(brent) == D("63.900") and max(brent) == D("84.490") and brent[-1] == D("83.800")


def test_approved_forecast_matches_the_working_estimate(t):
    af = [r for r in t["predictive.approved_forecast"] if r["prediction"] == "Group EBITDA"
          and r["target_date"] in (date(2026, 11, 30), date(2026, 12, 31))]
    assert round(sum(r["predicted_value"] for r in af)) == 3027  # 15,008 + 3,027 = 18,035 working estimate


def test_deterministic():
    a, b = generate(), generate()
    assert a["erp_fin.gl_line"][1][:50] == b["erp_fin.gl_line"][1][:50]


def test_reset_keeps_the_engines_publications(monkeypatch: pytest.MonkeyPatch) -> None:
    """FF-PF-13: the daily --reset rewrites only the demo runs' rows of predictive.approved_forecast; a run the engine
    published, the table's owner and its description stay."""
    import os
    import uuid

    psycopg = pytest.importorskip("psycopg")
    if not os.environ.get("POSTGRES_PASSWORD"):
        pytest.skip("needs the test Postgres")
    db = f"ff_test_gen_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(g._dsn("postgres"), autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{db}"')
    try:
        with psycopg.connect(g._dsn(db), autocommit=True) as pg:
            pg.execute("CREATE SCHEMA predictive")
            pg.execute(forecasts._FORECAST_DDL)
            pg.execute("INSERT INTO predictive.approved_forecast (forecast_run_id, prediction, model_version, "
                       "prediction_as_of, target_date, scenario, predicted_value, authorized_by) VALUES "
                       "(43, 'Upstream production', 'v1.1', '2026-10-01', '2026-11-30', 'baseline', 433.2, 'u'), "
                       "(8, 'old demo row', 'v0', '2026-01-01', '2026-02-28', 'baseline', 1, 'u')")
        monkeypatch.setattr(g, "TARGET_DB", db)
        cols = "forecast_run_id bigint, prediction text, model_version text, model_name text, target_date date, " \
               "scenario text, predicted_value double precision, authorized_by text, prediction_as_of date"
        demo = [(8, "Group EBITDA", "v1.3", "gbm_drivers", g.date(2026, 9, 30), "baseline", 1503.4, "CFO",
                 g.date(2026, 9, 1))]
        g.write({"predictive.approved_forecast": (g.T(cols), demo)}, reset=True)
        with psycopg.connect(g._dsn(db)) as pg:
            rows = pg.execute("SELECT forecast_run_id, prediction FROM predictive.approved_forecast "
                              "ORDER BY 1").fetchall()
            note = pg.execute("SELECT obj_description('predictive.approved_forecast'::regclass)").fetchone()[0]
        assert rows == [(8, "Group EBITDA"), (43, "Upstream production")]
        assert note.startswith("Approved forecasts published by Predictive")
    finally:
        with psycopg.connect(g._dsn("postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')


def test_every_operational_kpi_has_a_forecast_series(t):
    """Owner, 26 Nov 2026 ("ik wil voor alles forecasts"): the operational KPIs without a forecast get a prediction on
    a monthly series; uptime and flaring are the daily feed's months where it reaches, the archive before."""
    preds = {r["prediction"]: r for r in t["fpa_store.forecast_series"]}
    for p in ("Brent", "3-2-1 crack", "Uptime", "Flaring", "Cost of sales"):
        tbl = preds[p]["series_table"]
        rows = t[tbl] if tbl in t else None
        assert rows and preds[p]["value_column"] in rows[0], p
    up = {r["period_month"]: r["uptime_pct"] for r in t["fpa_series.uptime_monthly"]}
    fl = {r["period_month"]: r["flared_mmscf"] for r in t["fpa_series.flaring_monthly"]}
    assert len(up) == len(fl) == 58 and min(up) == date(2022, 1, 1) and max(up) == date(2026, 10, 1)
    days = [r for r in t["daily_feed.uptime_daily"] if r["business_date"].month == 10]
    assert abs(float(up[date(2026, 10, 1)]) - sum(float(r["uptime_pct"]) for r in days) / len(days)) < 1e-3
    oct_fl = sum(float(r["total_flared_mscf"]) for r in t["daily_feed.flaring_daily"] if r["flare_date"].month == 10)
    assert abs(float(fl[date(2026, 10, 1)]) - oct_fl / 1000) < 1e-3
    cos = {r["period_month"]: r["cost_of_sales_usd_m"] for r in t["fpa_series.cost_of_sales_monthly"]}
    oct_cos = -sum(r["pl_amount_usd_m"] for r in t["erp_fin.gl_line"]
                   if r["fiscal_period"] == date(2026, 10, 1) and r["pl_line"] == "Cost of sales")
    assert abs(float(cos[date(2026, 10, 1)]) - float(oct_cos)) < 1e-3
