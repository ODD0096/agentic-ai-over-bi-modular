"""SIM-G: PLAN-02 / PLAN-03 / RISK-01 through the widget registry (SIM-38 parity, SIM-39 access on every read)."""

from __future__ import annotations

import pytest

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV
from auto_ontology.server.widgets import execute, registry

from .helpers import adj, key


def _eval(q, user, lid, cfg=None):
    t = q["tenant"]
    _st, rev = registry.readable(t, q[user], lid)
    return execute.evaluate(
        q["tenants"][t], q[user], lid, rev, cfg or {}, use_cache=True
    )


@pytest.fixture
def scen(qrn):
    t = qrn["tenant"]
    execute.invalidate()
    SV.clear_memo()
    b = BL.resolve(t, sc.of(t, qrn["head"]), qrn["plan"], 2027)
    ids = []
    for name, kind, a in (
        (
            "Conservative",
            "CONSERVATIVE",
            adj("price", None, "2027-01", "PCT_CHANGE", -8.0),
        ),
        ("Stretch", "STRETCH", adj("price", None, "2027-01", "PCT_CHANGE", 6.0)),
    ):
        ids.append(
            SV.create_scenario(
                t,
                qrn["head"],
                {
                    "baseline_id": b["id"],
                    "display_name": name,
                    "scenario_kind": kind,
                    "assumptions": [a],
                    "rationale": "Widget test scenario, illustrative",
                    "idempotency_key": key(),
                },
            )["scenario_id"]
        )
    return b, ids


def test_plan02_lists_bound_and_unbound_drivers_of_the_baseline(qrn, scen):
    r = _eval(qrn, "head", "PLAN-02")
    assert r.data_status == "QUALIFIED" and r.rows
    assert {x["binding"] for x in r.rows} == {"BOUND"}
    r_all = _eval(qrn, "head", "PLAN-02", {"view": "all"})
    assert "UNBOUND" in {x["binding"] for x in r_all.rows}
    assert (
        any(e["ref"].startswith("baseline:") for e in r.evidence_refs)
        and r.currency == "AED"
    )
    assert r.actuals_cutoff == "2026-10"


def test_sim38_plan03_equals_the_comparison_service(qrn, scen):
    b, ids = scen
    t = qrn["tenant"]
    r = _eval(qrn, "head", "PLAN-03")
    assert r.data_status == "QUALIFIED" and r.value_class == "SIMULATION"
    latest = b  # the baseline of the most recent revision is the one people work on
    cmp = SV.compare(
        t,
        qrn["head"],
        {
            "items": [
                {"scenario_id": x["id"]}
                for x in fstore.q(
                    "SELECT id FROM fpa_scenario WHERE tenant_id=%s AND baseline_id=%s AND status <> 'withdrawn' "
                    "ORDER BY created_at LIMIT 6",
                    (t, latest["id"]),
                )
            ],
            "baseline_id": latest["id"],
        },
    )
    want = {
        c["scenario_id"]: next(k for k in c["kpis"] if k["kpi"] == "ebitda")[
            "scenario"
        ]["covered"]
        for c in cmp["columns"][1:]
    }
    got = {x["scenario_id"]: x["value"] for x in r.rows}
    assert got == want
    assert set(ids) <= set(got)
    assert all(x["value_class"] == "SIMULATION" for x in r.rows)
    assert "10 of 12 months" in r.subtitle  # the partial fiscal year keeps its label
    assert any("not ranked" in x for x in r.limitations)


def test_sim39_access_is_checked_on_every_read_even_from_the_cache(qrn, scen):
    t = qrn["tenant"]
    ent = _eval(qrn, "entity_user", "PLAN-03")
    assert ent.data_status in ("QUALIFIED", "NOT_READY")
    if ent.rows:
        assert "oe-ups" in ent.subtitle
    bu = _eval(qrn, "bu_user", "PLAN-03")
    assert bu.data_status == "ACCESS_DENIED" and not bu.rows
    assert _eval(qrn, "entity_user", "RISK-01").data_status == "ACCESS_DENIED"
    with (
        fstore.tx() as cur
    ):  # the scope is revoked: the cached result is not served to them
        cur.execute(
            "DELETE FROM fpa_scope WHERE tenant_id=%s AND user_id=%s",
            (t, qrn["entity_user"]),
        )
    try:
        again = _eval(qrn, "entity_user", "PLAN-03")
        assert again.data_status == "ACCESS_DENIED" and not again.rows
    finally:
        with fstore.tx() as cur:
            cur.execute(
                "INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,%s,'entity',"
                "'oe-ups','test') ON CONFLICT DO NOTHING",
                (t, qrn["entity_user"]),
            )


def test_risk01_reads_the_latest_sensitivity_run(qrn, scen):
    b, _ids = scen
    t = qrn["tenant"]
    run = SV.sensitivity(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "kind": "ONE_WAY",
            "driver_refs": ["price", "other_opex", "volume"],
            "pct": 10.0,
            "idempotency_key": key(),
        },
    )
    execute.invalidate()
    r = _eval(qrn, "head", "RISK-01")
    assert r.data_status == "QUALIFIED" and len(r.rows) == 6
    top = run["result"]["rows"][0]
    assert r.rows[0]["value"] == top["kpis"]["ebitda"]["impact_high"]
    assert any(e["ref"] == f"run:{run['run_id']}" for e in r.evidence_refs)


def test_flag_off_rolls_back_to_not_ready(qrn, scen, monkeypatch):
    monkeypatch.setenv("FF_SIMULATION_V1", "0")
    execute.invalidate()
    r = _eval(qrn, "head", "PLAN-03")
    assert r.data_status == "NOT_READY" and "switched off" in r.reason
