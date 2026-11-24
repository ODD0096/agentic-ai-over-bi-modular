"""Acceptance 1: 16 entities / 5 countries / 4 segments / assets / JV shares connected; ownership kept separate from WI."""

from collections import defaultdict
from datetime import date

from data_demo.nerava.tests.conftest import q
from data_demo.nerava.world.master import wi_on


def test_entities_countries_segments(con):
    assert q(con, "SELECT count(*), count(DISTINCT country), count(DISTINCT segment) FROM canon.dim_entity")[0] == (16, 5, 4)
    assert q(con, "SELECT count(*) FROM canon.dim_entity WHERE ccy IS NULL OR segment IS NULL")[0][0] == 0
    # every USD functional entity states why
    assert q(con, "SELECT count(*) FROM canon.dim_entity WHERE ccy = 'USD' AND fx_rationale IS NULL")[0][0] == 0


def test_hierarchy_and_ownership(con):
    assert q(con, "SELECT count(*) FROM canon.dim_entity e WHERE NOT EXISTS (SELECT 1 FROM canon.dim_hierarchy h WHERE h.node = e.entity_id)")[0][0] == 0
    # effective-dated ownership change (NEG-009 60% -> 75% on 2025-07-01)
    rows = q(con, "SELECT share, \"from\", \"to\" FROM canon.dim_entity_ownership WHERE entity = 'NEG-009' ORDER BY \"from\"")
    assert [r[0] for r in rows] == [0.6, 0.75] and rows[0][2] == "2025-06-30"


def test_fields_and_working_interests(world, con):
    assert q(con, "SELECT count(*) FROM canon.dim_asset WHERE kind = 'field'")[0][0] == 5
    assert q(con, "SELECT count(*) FROM canon.dim_asset WHERE kind IN ('gas_plant', 'pipeline', 'refinery')")[0][0] == 3
    # WI is per asset and effective-dated, separate from entity ownership
    assert wi_on(world.m, "FLD-QAT-JV", date(2026, 6, 30)) == 0.30
    assert wi_on(world.m, "FLD-QAT-JV", date(2026, 7, 1)) == 0.325
    # JV partner shares + NEG share = 100% on every date
    for d in (date(2026, 6, 30), date(2026, 7, 1)):
        tot = defaultdict(float)
        for r in world.m["jv_partner_interest"]:
            if r["from"] <= d.isoformat() and (r["to"] is None or d.isoformat() <= r["to"]):
                tot[r["jv"]] += r["share"]
        for j in world.m["jv"]:
            tot[j["id"]] += wi_on(world.m, j["field"], d)
        assert all(abs(v - 1.0) < 1e-9 for v in tot.values()), tot


def test_master_tables_present(con):
    for t, n in [("dim_cost_centre", 40), ("dim_profit_centre", 20), ("dim_account", 50), ("dim_supplier", 100), ("dim_customer", 30),
                 ("dim_product", 8), ("dim_unit", 8), ("dim_persona", 8), ("ref_doa", 6), ("dim_jv", 2), ("dim_well", 6),
                 ("dim_position", 2900), ("dim_afe", 30), ("dim_price_deck", 10), ("dim_scenario", 3), ("dim_kpi", 14)]:
        assert q(con, f"SELECT count(*) FROM canon.{t}")[0][0] >= n, t


def test_positions_without_personal_identifiers(world):
    assert len(world.people.positions) == 3000  # synthetic positions; a few are created after the last HR drop
    allowed = {"id", "hr", "entity", "cc", "cc_hr", "grade", "family", "fte", "ccy", "created", "persona"}
    assert all(set(p) <= allowed for p in world.people.positions)
