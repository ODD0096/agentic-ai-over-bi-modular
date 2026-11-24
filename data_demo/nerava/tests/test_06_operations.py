"""Acceptance 6: production gross/net, inventory, revenue, FX, payroll, commitments, JV WI and AFE EAC reconcile."""

import pytest

from data_demo.nerava.pipeline.reconcile import reconcile
from data_demo.nerava.tests.conftest import q


@pytest.mark.parametrize("rid", ["R03", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R13", "R15"])
def test_reconciliation_passes(con, rid):
    r = next(x for x in reconcile(con, "2026-10") if x["id"] == rid)
    assert r["status"] == "pass", r["sample"]


def test_net_is_not_gross_and_not_liftings(con):
    g, n = q(con, "SELECT sum(gross_oil_bbl), sum(net_oil_bbl) FROM canon.fact_production_daily WHERE period_id = '2026-10'")[0]
    lifted = q(con, "SELECT sum(bl_qty) FROM canon.fact_lifting WHERE strftime(bl_date, '%Y-%m') = '2026-10'")[0][0]
    sold = q(con, "SELECT sum(qty) FROM canon.fact_sale WHERE period_id = '2026-10' AND product_id = 'PRD-CRUDE' AND kind = 'crude'")[0][0]
    assert n < g and lifted != n
    assert sold == lifted  # crude is invoiced per lifting


def test_commitment_policy_no_double_count(con):
    # GL actual (GR) + open commitment == PO value for every open, non-final PO line
    bad = q(con, """SELECT count(*) FROM canon.fact_commitment WHERE NOT final_delivery AND abs(received + open_commitment - net_value) > 0.005""")[0][0]
    assert bad == 0


def test_afe_budget_identity(con):
    from data_demo.nerava.pipeline.reconcile import METRIC_DIR, run_sql
    cols, rows = run_sql(con, (METRIC_DIR / "project_eac.sql").read_text(), {})
    for r in (dict(zip(cols, x)) for x in rows):
        assert r["approved_usd"] == r["baseline_usd"] + r["approved_changes_usd"]
        assert r["remaining_usd"] == r["approved_usd"] - r["actual_usd"] - r["open_commitment_usd"]
