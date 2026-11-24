"""The three defects the spec names in the legacy ``/api/fpa`` scenario services (§1.1, SR-01/SR-11/SR-12), fixed
in place: saved-branch staleness, scenario-name comparison keys, the Monte Carlo summary field (SIM-19, SIM-21,
SIM-25)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import model, scenarios
from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore

from .helpers import set_value


@pytest.fixture(autouse=True)
def _working_plan(qrn, monkeypatch):
    # other tests add draft copies; the legacy "working plan" is pinned to the seeded one here
    monkeypatch.setattr(model, "working_plan_id", lambda t: qrn["plan"])


def test_sim19_legacy_saved_branch_refuses_a_changed_base(qrn):
    t = qrn["tenant"]
    s = sc.of(t, qrn["head"])
    pid = model.working_plan_id(t)
    sv = scenarios.save(
        t,
        s,
        "Legacy downside",
        "downside",
        [
            {
                "driver_id": "price",
                "entity_id": "oe-ups",
                "period_from": "2027-01",
                "pct_change": -5.0,
            }
        ],
        plan_id=pid,
    )
    sid = sv["scenario_id"]
    r = scenarios.sensitivity(t, s, ["price"], 5.0, scenario_id=sid)  # same base: runs
    assert r["rows"]
    row = fstore.q(
        "SELECT value FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s AND driver_id='price' "
        "AND entity_id='oe-ups' AND period='2027-02'",
        (t, pid),
        one=True,
    )
    try:
        set_value(t, pid, "price", "oe-ups", "2027-02", row["value"] + 1.0)
        with pytest.raises(HTTPException) as e:
            scenarios.sensitivity(t, s, ["price"], 5.0, scenario_id=sid)
        assert e.value.status_code == 409 and e.value.detail["code"] == "STALE_VERSION"
        assert e.value.detail["saved_base_hash"] != e.value.detail["current_base_hash"]
        cmp = scenarios.compare(t, s, [sid])
        assert [x["scenario_id"] for x in cmp["stale"]] == [sid]
        assert sid not in {r["scenario_id"] for r in cmp["ranking"]}
    finally:
        set_value(t, pid, "price", "oe-ups", "2027-02", row["value"])


def test_sim21_legacy_compare_keys_by_id_with_duplicate_names(qrn):
    t = qrn["tenant"]
    s = sc.of(t, qrn["head"])
    pid = model.working_plan_id(t)
    a = scenarios.save(
        t,
        s,
        "Twin",
        "custom",
        [
            {
                "driver_id": "other_opex",
                "entity_id": "oe-ups",
                "period_from": "2027-01",
                "pct_change": 3.0,
            }
        ],
        plan_id=pid,
    )
    b = scenarios.save(
        t,
        s,
        "Twin",
        "custom",
        [
            {
                "driver_id": "other_opex",
                "entity_id": "oe-ups",
                "period_from": "2027-01",
                "pct_change": -3.0,
            }
        ],
        plan_id=pid,
    )
    cmp = scenarios.compare(t, s, [a["scenario_id"], b["scenario_id"]])
    ids = {r["scenario_id"] for r in cmp["ranking"]}
    assert {a["scenario_id"], b["scenario_id"], "base"} <= ids
    assert [r["name"] for r in cmp["ranking"]].count("Twin") == 2
    assert set(cmp["series"]) >= {a["scenario_id"], b["scenario_id"]}


def test_sim25_legacy_monte_carlo_summary_uses_the_engine_field(qrn):
    t = qrn["tenant"]
    s = sc.of(t, qrn["head"])
    r = scenarios.monte_carlo(
        t, s, {"price": {"kind": "normal", "mean": 0.0, "std": 5.0}}, None, 20, 3
    )
    stored = fstore.q(
        "SELECT summary FROM fpa_scenario_run WHERE tenant_id=%s AND id=%s",
        (t, r["run_id"]),
        one=True,
    )["summary"]
    assert stored["prob_cash_floor_breach"] == r["prob_cash_floor_breach"]
    assert stored["breach_count"] == r["breach_count"] and stored["seed"] == 3
    assert "probability_floor_breach" not in stored
