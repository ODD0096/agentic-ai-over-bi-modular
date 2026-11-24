"""Acceptance 7: the October 2026 Upstream EBITDA fixture computes 468 / 431 / -37 and +26 / -44 / -11 / -3 / -5 from traceable rows."""

from data_demo.nerava.analytics import fixtures as FX
from data_demo.nerava.analytics.bridge import TARGETS, TOLERANCE_USD
from data_demo.nerava.tests.conftest import q


def test_bridge_from_canonical_rows(con):
    b = FX.bridge(con)
    for k, t in TARGETS.items():
        assert abs(b[k] - t) <= TOLERANCE_USD, (k, b[k])
    assert round(b["variance"] / 1e6) == -37
    assert abs(b["residual"]) < 1.0
    assert {k: round(v / 1e6) for k, v in b.items() if k in TARGETS} == {"budget_ebitda": 468, "actual_ebitda": 431, "price": 26,
                                                                        "volume": -44, "lift_interv": -11, "fx": -3, "other": -5}


def test_python_twin_equals_sql(con):
    ok, detail = FX.a_bridge_python(con)
    assert ok, detail


def test_drivers_are_traceable(con):
    for name in ("uaeb_shutdown_nine_days", "intervention_afe_linked", "oct_closed_and_locked"):
        ok, detail = FX.ASSERTIONS[name](con)
        assert ok, (name, detail)
    # the price driver sits in the market source; the volume driver in liftings; costs in GR-based GL lines
    assert q(con, "SELECT osp_diff_usd_bbl FROM canon.fact_osp_adjustment WHERE grade = 'ALPHA-BLEND' AND period_id = '2026-10'")[0][0] > 0.8
    assert q(con, "SELECT count(*) FROM canon.fact_gl_line WHERE period_id = '2026-10' AND txn_ccy = 'GBP' AND entity_id = 'NEG-003'")[0][0] >= 2


def test_fixture_registry_all_pass(pipeline):
    assert all(f["status"] == "pass" for f in pipeline["report"]["fixtures"]), pipeline["report"]["fixtures"]
