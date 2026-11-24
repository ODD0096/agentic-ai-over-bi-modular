"""Acceptance 11: every money value has a currency, every volume a unit; dated FX, ownership/WI and assumption versions apply."""

from data_demo.nerava.pipeline.reconcile import reconcile
from data_demo.nerava.tests.conftest import q


def test_currency_and_units_present(con):
    assert next(r for r in reconcile(con, "2026-10") if r["id"] == "R13")["status"] == "pass"


def test_dated_fx_applied(con):
    # EUR/GBP lines in different months carry different, market-dated rates; pegged currencies carry the peg
    rates = q(con, "SELECT DISTINCT round(fx_rate_usd, 6) FROM canon.fact_gl_line WHERE txn_ccy = 'GBP'")
    assert len(rates) > 5
    assert q(con, "SELECT DISTINCT fx_rate_usd FROM canon.fact_gl_line WHERE txn_ccy = 'AED'")[0][0] == round(1 / 3.6725, 8)
    assert next(r for r in reconcile(con, "2026-10") if r["id"] == "R03")["status"] == "pass"


def test_effective_dated_wi_applied(con):
    w = dict(q(con, "SELECT period_id, max(wi) FROM canon.fact_production_daily WHERE asset_id = 'FLD-QAT-JV' AND period_id IN ('2026-06', '2026-07') GROUP BY 1"))
    assert w == {"2026-06": 0.30, "2026-07": 0.325}


def test_plan_uses_its_own_deck_rates(con):
    r = dict(q(con, "SELECT version_id, max(plan_rate_usd) FROM canon.fact_plan WHERE plan_ccy = 'GBP' AND version_id IN ('BUD-2026', 'BUD-2027-WRK') GROUP BY 1"))
    assert r == {"BUD-2026": 1.21, "BUD-2027-WRK": 1.36}
