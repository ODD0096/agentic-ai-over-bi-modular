"""Acceptance 5: GL debit/credit, TB, period and group roll-ups reconcile."""

from data_demo.nerava.pipeline.reconcile import reconcile
from data_demo.nerava.tests.conftest import q


def _rec(con, rid):
    return next(r for r in reconcile(con, "2026-10") if r["id"] == rid)


def test_documents_balance(con):
    assert _rec(con, "R01")["status"] == "pass"


def test_tb_equals_gl(con):
    assert _rec(con, "R02")["status"] == "pass"
    assert q(con, "SELECT count(*) FROM canon.fact_period_balance")[0][0] > 500


def test_rollups_and_eliminations(con):
    assert _rec(con, "R04")["status"] == "pass"
    assert _rec(con, "R14")["status"] == "pass"
    elim = _rec(con, "R16")["sample"][0]
    seg = q(con, """SELECT sum(v) FROM (SELECT e.segment, -sum(g.amount_usd) AS v FROM canon.fact_gl_line g
                    JOIN canon.dim_entity e USING (entity_id) WHERE g.in_ebitda AND g.period_id = '2026-10' GROUP BY 1)""")[0][0]
    assert abs(float(elim[1]) - float(seg)) < 0.01  # sum of entities == sum of segments


def test_signed_conventions(con):
    # revenue credits are negative signed amounts; EBITDA uses the management (income +) sign
    assert q(con, "SELECT max(amount_usd) FROM canon.fact_gl_line WHERE mgmt_line = 'REV_OIL' AND doc_type = 'RV'")[0][0] < 0
    assert q(con, "SELECT min(amount_usd) FROM canon.fact_gl_line WHERE mgmt_line = 'STAFF'")[0][0] > 0
