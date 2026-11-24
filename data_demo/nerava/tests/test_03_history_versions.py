"""Acceptance 3: credible history, controlled versions, official versions immutable, working versions labelled."""

from data_demo.nerava.tests.conftest import q
from data_demo.nerava.world.finance import version_checksum


def test_closed_and_open_periods(params, con):
    closed = [r[0] for r in q(con, "SELECT period_id FROM canon.dim_fiscal_period WHERE status = 'closed' ORDER BY 1")]
    assert closed[0] == f"{params.history_start:%Y-%m}" and closed[-1] == "2026-10"
    assert q(con, "SELECT status FROM canon.dim_fiscal_period WHERE period_id = '2026-11'")[0][0] == "open"
    # daily operations run to D-1 and the open month has partial actuals only
    assert str(q(con, "SELECT max(prod_date) FROM canon.fact_production_daily")[0][0]) == "2026-11-12"


def test_version_register(con):
    rows = {r[0]: r[1:] for r in q(con, "SELECT version_id, kind, status, locked, cutover_period, content_matches_register, label "
                                        "FROM canon.reg_dataset_version")}
    assert rows["BUD-2026"][2] is True and rows["BUD-2026"][4] is True
    assert rows["LE4-2026-WRK"][1] == "working" and rows["LE4-2026-WRK"][2] is False and "working" in rows["LE4-2026-WRK"][5]
    assert rows["LE3-2026"][3] == "2026-08" and rows["BUD-2027-WRK"][1] == "working" and rows["TGT-2027"][2] is True
    assert all(v[4] for v in rows.values() if v[2])  # every locked version recomputes to its registered checksum


def test_budget_actual_forecast_are_separate(con):
    # plan rows never land in the GL and the GL never carries plan versions
    assert q(con, "SELECT count(*) FROM canon.fact_gl_line WHERE doc_type IS NULL")[0][0] == 0
    a = q(con, "SELECT -sum(amount_usd) FROM canon.fact_gl_line WHERE in_ebitda AND period_id = '2026-10'")[0][0]
    b = q(con, "SELECT -sum(amount_usd) FROM canon.fact_plan WHERE in_ebitda AND period_id = '2026-10' AND version_id = 'BUD-2026'")[0][0]
    assert a != b
    # LE versions: actual months equal the GL, forecast months come after the cutover
    le = q(con, """SELECT -sum(amount_usd) FROM canon.fact_plan WHERE version_id = 'LE3-2026' AND in_ebitda AND period_id = '2026-07'""")[0][0]
    gl = q(con, """SELECT -sum(amount_usd) FROM canon.fact_gl_line WHERE in_ebitda AND period_id = '2026-07'""")[0][0]
    assert abs(float(le) - float(gl)) < 0.01


def test_locked_version_tamper_is_detected(world):
    rows = [dict(r) for r in world.plans["BUD-2026"]]
    reg = version_checksum(rows)
    rows[0]["usd"] += 1
    assert version_checksum(rows) != reg


def test_close_versions_immutable(con):
    assert q(con, "SELECT count(*), count(*) FILTER (WHERE immutable_ok) FROM canon.reg_close_version")[0] == \
        (q(con, "SELECT count(*) FROM canon.dim_fiscal_period WHERE status = 'closed'")[0][0],) * 2
