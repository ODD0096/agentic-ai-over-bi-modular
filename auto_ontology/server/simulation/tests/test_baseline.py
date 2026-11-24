"""SIM-B: the immutable FY2027 baseline from cutoff 2026-10 (spec 01 §4; SIM-01…07, SIM-13, SIM-15, SIM-44)."""

from __future__ import annotations

import psycopg
import pytest
from fastapi import HTTPException

from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import data, model
from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV

from .helpers import copy_plan, set_value


def _head(q):
    return sc.of(q["tenant"], q["head"])


def test_sim01_sim02_inventory_and_cutoff_from_the_live_binding(qrn):
    t = qrn["tenant"]
    periods = data.periods(t)
    closed = [p["period"] for p in periods if p["status"] == "closed"]
    assert min(closed) == "2025-01" and max(closed) == "2026-10" == data.cutoff(t)
    assert not [
        p for p in periods if p["period"] > "2026-10" and p["status"] == "closed"
    ]  # no open month as actual
    cand = BL.candidates(t, _head(qrn))
    assert cand["cutoff"] == "2026-10"
    wf = next(c for c in cand["candidates"] if c["plan_id"] == qrn["plan"])
    assert wf["status"] == "draft" and wf["basis"] == "QUALIFIED_PLANNING_BRIDGE"
    assert (
        wf["driver_periods"]["first"] == "2026-11"
        and wf["driver_periods"]["last"] == "2027-10"
    )
    assert "No draft is used" in cand["note"] or "no draft" in cand["note"].lower()


def test_sim03_sim05_qarnet_fy2027_is_partial_with_a_qualified_bridge_never_extrapolated(
    qrn,
):
    t = qrn["tenant"]
    b = BL.resolve(t, _head(qrn), qrn["plan"], 2027)
    assert (
        b["status"] == "QUALIFIED"
        and b["basis"] == "QUALIFIED_PLANNING_BRIDGE"
        and b["coverage"] == "PARTIAL"
    )
    assert b["periods_reported"] == [f"2027-{m:02d}" for m in range(1, 13)]
    assert b["bridge_periods"] == ["2026-11", "2026-12"]
    assert (
        b["periods_calculated"][0] == "2026-11"
        and b["periods_calculated"][-1] == "2027-10"
    )
    assert b["missing_reported"] == ["2027-11", "2027-12"]
    assert (
        b["label"] == "Working estimate · Not approved"
        and b["is_official_forecast"] is False
    )
    text = " ".join(b["limitations"])
    assert (
        "UNAVAILABLE" in text
        and "not an official FY2026 outlook" in text
        and "DIRECT_WAREHOUSE_FIXTURE" in text
    )
    # the FY totals are unavailable, the covered months carry their own label
    pv = SV.preview(t, qrn["head"], {"baseline_id": b["id"], "assumptions": []})
    rev = next(r for r in pv["result"]["group"]["kpis"] if r["kpi"] == "revenue")
    assert (
        rev["status"] == "UNAVAILABLE"
        and rev["baseline"]["fy"] is None
        and rev["baseline"]["covered"] > 0
    )
    assert "10 of 12 months" in rev["window_label"]
    cash = next(r for r in pv["result"]["group"]["kpis"] if r["kpi"] == "closing_cash")
    assert cash["baseline"]["fy"] is None and cash["window_label"] == "at Oct 2027"


def test_sim03_sim15_complete_fy_has_14_calculated_and_12_reported_months(qrn):
    t = qrn["tenant"]
    full = copy_plan(t, qrn["plan"], extend_to_dec=True)
    b = BL.resolve(t, _head(qrn), full, 2027)
    assert b["coverage"] == "COMPLETE" and len(b["periods_calculated"]) == 14
    assert b["periods_reported_covered"] == b["periods_reported"]
    row = BL.get_row(t, b["id"])
    inp = BL.frozen_input(row)
    res = S.run(inp)
    pv = SV.preview(t, qrn["head"], {"baseline_id": b["id"], "assumptions": []})
    k = {r["kpi"]: r for r in pv["result"]["group"]["kpis"]}
    fy = [f"2027-{m:02d}" for m in range(1, 13)]
    # flows: FY2027 months only (the 2026 bridge months are calculated, never summed into FY2027)
    assert k["revenue"]["baseline"]["fy"] == pytest.approx(
        sum(res.group["revenue"][p] for p in fy), rel=1e-12
    )
    assert k["revenue"]["baseline"]["fy"] < sum(
        res.group["revenue"][p] for p in res.periods
    )
    # stocks: the December 2027 closing position
    assert k["closing_cash"]["baseline"]["fy"] == res.group["closing_cash"]["2027-12"]
    margin = (
        sum(res.group["ebitda"][p] for p in fy)
        / sum(res.group["revenue"][p] for p in fy)
        * 100
    )
    assert k["ebitda_margin_pct"]["baseline"]["fy"] == pytest.approx(margin)


def test_sim04_bridge_missing_blocks_and_no_scenario_starts_on_it(qrn):
    t = qrn["tenant"]
    nob = copy_plan(t, qrn["plan"], min_period="2027-01")
    b = BL.resolve(t, _head(qrn), nob, 2027)
    assert b["status"] == "BLOCKED" and b["blockers"][0]["code"] == "BRIDGE_MISSING"
    with pytest.raises(HTTPException) as e:
        BL.frozen_input(BL.get_row(t, b["id"]))
    assert e.value.status_code == 409 and e.value.detail["code"] == "BRIDGE_MISSING"
    with pytest.raises(HTTPException) as e:
        SV.preview(t, qrn["head"], {"baseline_id": b["id"]})
    assert e.value.detail["code"] == "BRIDGE_MISSING"


def test_sim06_official_basis_needs_a_released_outlook_not_a_label(qrn, monkeypatch):
    t = qrn["tenant"]
    outlook = copy_plan(t, qrn["plan"], kind="outlook", status="approved")
    b = BL.resolve(t, _head(qrn), outlook, 2027)
    # an approved outlook row without an official Predictive Intelligence run is not an approved outlook basis
    assert b["basis"] == "QUALIFIED_PLANNING_BRIDGE"
    assert b["refs"]["outlook_readiness"]["official_runs"] == 0
    monkeypatch.setattr(
        BL,
        "_readiness",
        lambda t: {
            "state": "OUTLOOK_RELEASED",
            "outlook_released": True,
            "official_runs": 1,
            "needs": None,
        },
    )
    b2 = BL.resolve(t, _head(qrn), outlook, 2027)
    assert (
        b2["basis"] == "APPROVED_OUTLOOK" and b2["status"] == "QUALIFIED"
    )  # uncertified data keeps it qualified
    assert b2["is_official_forecast"] is False
    with pytest.raises(HTTPException) as e:
        BL.resolve(t, _head(qrn), "plan-fy2026-approved", 2027)
    assert e.value.detail["code"] == "WRONG_PLAN_KIND"
    with pytest.raises(HTTPException) as e:
        BL.resolve(t, _head(qrn), qrn["plan"], 2026)
    assert e.value.detail["code"] == "FY_HAS_CLOSED_MONTHS"


def test_sim13_missing_inputs_block_or_stop_coverage_never_zero_fill(qrn, monkeypatch):
    t = qrn["tenant"]
    gap = copy_plan(t, qrn["plan"], drop=("cogs_pct", "oe-mid", "2027-03"))
    b = BL.resolve(t, _head(qrn), gap, 2027)
    assert b["coverage"] == "PARTIAL" and b["periods_reported_covered"][-1] == "2027-02"
    assert "oe-mid:cogs_pct" in " ".join(b["limitations"])
    real = BL._opening_absent
    monkeypatch.setattr(
        BL, "_opening_absent", lambda t, c: {**real(t, c), "oe-mkt": list(S.BS_LINES)}
    )
    b2 = BL.resolve(t, _head(qrn), gap, 2027)
    assert (
        b2["status"] == "BLOCKED" and b2["blockers"][0]["code"] == "OPENING_BS_MISSING"
    )
    monkeypatch.setattr(BL, "_opening_absent", real)

    def no_policy(_t):
        raise data.NeedsSetup(
            "Treasury policies not set in Admin → FP&A settings: minimum cash."
        )

    monkeypatch.setattr(model, "policies", no_policy)
    b3 = BL.resolve(t, _head(qrn), gap, 2027)
    assert b3["status"] == "BLOCKED" and "minimum cash" in b3["blockers"][0]["message"]


def test_sim07_baseline_is_frozen_append_only_and_idempotent(qrn):
    t = qrn["tenant"]
    b1 = BL.resolve(t, _head(qrn), qrn["plan"], 2027)
    b2 = BL.resolve(t, _head(qrn), qrn["plan"], 2027)
    assert b1["id"] == b2["id"]
    row = BL.get_row(t, b1["id"])
    assert S.input_hash(BL.frozen_input(row)) == row["base_hash"]
    with pytest.raises(psycopg.errors.RaiseException):
        with fstore.tx() as cur:
            cur.execute(
                "UPDATE fpa_simulation_baseline SET status='VALIDATED' WHERE tenant_id=%s AND id=%s",
                (t, b1["id"]),
            )
    before = fstore.q(
        "SELECT count(*) AS n, sum(value) AS s FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s",
        (t, qrn["plan"]),
        one=True,
    )
    SV.preview(
        t,
        qrn["head"],
        {
            "baseline_id": b1["id"],
            "assumptions": [
                {
                    "driver_ref": "price",
                    "entity_id": "oe-ups",
                    "period_from": "2027-01",
                    "method": "PCT_CHANGE",
                    "value": -10.0,
                    "reason": "illustrative downside",
                }
            ],
        },
    )
    after = fstore.q(
        "SELECT count(*) AS n, sum(value) AS s FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s",
        (t, qrn["plan"]),
        one=True,
    )
    assert before == after


def test_sim44_a_source_change_makes_the_baseline_stale_and_a_new_one_differs(qrn):
    t = qrn["tenant"]
    p = copy_plan(t, qrn["plan"])
    b = BL.resolve(t, _head(qrn), p, 2027)
    assert SV.baseline_stale(t, BL.get_row(t, b["id"]))["stale"] is False
    set_value(t, p, "other_opex", "oe-ups", "2027-02", 150_000_000.0)
    st = SV.baseline_stale(t, BL.get_row(t, b["id"]))
    assert st["stale"] and "resolved input changed" in st["reason"]
    b2 = BL.resolve(t, _head(qrn), p, 2027)
    assert b2["id"] != b["id"] and b2["base_hash"] != b["base_hash"]
    assert (
        BL.get_row(t, b["id"])["base_hash"] == b["base_hash"]
    )  # the old row is untouched
