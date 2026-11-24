"""SIM-D / SIM-E: numerical parity with the engines and independent checks (SIM-14, SIM-16, SIM-18, SIM-23…30)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from modules.budgeting_fpa.engine import montecarlo as MC
from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import sensitivity as SE
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV

from .helpers import adj, key


@pytest.fixture
def base(qrn):
    t = qrn["tenant"]
    b = BL.resolve(t, sc.of(t, qrn["head"]), qrn["plan"], 2027)
    return t, b, BL.frozen_input(BL.get_row(t, b["id"]))


def test_sim14_sim16_revenue_impact_equals_an_independent_calculation_and_ties_out(
    qrn, base
):
    t, b, inp = base
    pv = SV.preview(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "assumptions": [adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -10.0)],
        },
    )
    window = b["periods_reported_covered"]
    ent = inp.entity("oe-ups")
    independent = sum(
        ent.drivers["volume"][p] * ent.drivers["price"][p] * -0.10 for p in window
    )
    rev = next(r for r in pv["result"]["group"]["kpis"] if r["kpi"] == "revenue")
    assert rev["delta"]["covered"] == pytest.approx(independent, rel=1e-9)
    ups = next(
        r for r in pv["result"]["entities"]["oe-ups"]["kpis"] if r["kpi"] == "revenue"
    )
    assert ups["delta"]["covered"] == pytest.approx(independent, rel=1e-9)
    assert all(
        c["status"] == "PASS" for c in pv["result"]["checks"]
    )  # P&L/BS/CF ties, closed months untouched
    assert pv["result"]["engine_valid"] is True and pv["value_class"] == "SIMULATION"
    # the façade's hashes are the engine preview's
    eng = SC.preview(
        inp,
        [
            {
                "driver_id": "price",
                "entity_id": "oe-ups",
                "period_from": "2027-01",
                "pct_change": -10.0,
                "reason": "test",
            }
        ],
    )
    assert (
        pv["result_hash"] == eng["result_hash"]
        and pv["base_hash"] == b["base_hash"] == eng["base_hash"]
    )
    assert pv["is_official_forecast"] is False and pv["is_approved_target"] is False
    # statements: FY months only, each line baseline and scenario
    st = {r["line"]: r for r in pv["result"]["group"]["statements"]}
    assert (
        list(st["revenue"]["scenario"]) == window
        and "2026-11" not in st["closing_cash"]["baseline"]
    )


def test_sim18_a_valid_simulation_can_be_infeasible(qrn, base):
    t, b, _inp = base
    pv = SV.preview(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "assumptions": [adj("price", None, "2026-11", "PCT_CHANGE", -30.0)],
        },
    )
    assert (
        pv["result"]["engine_valid"] is True
        and pv["result"]["constraint_feasible"] is False
    )
    assert (
        pv["status"] == "QUALIFIED"
    )  # valid analysis, qualified basis; infeasibility is a separate flag
    assert any(c["status"] == "BREACH" for c in pv["result"]["constraints"].values())


def test_sim29_one_way_parity_with_the_engine_and_a_finite_difference(qrn, base):
    _t, _b, inp = base
    eng = SE.one_way(
        inp,
        ["price", "other_opex"],
        pct=10.0,
        kpis=("revenue_fy", "ebitda_fy", "closing_cash_end"),
    )
    mine = SV.one_way(
        inp,
        ["price", "other_opex"],
        10.0,
        ["revenue", "ebitda", "closing_cash"],
        list(inp.periods),
        inp.periods[0],
    )
    m = {
        "revenue": "revenue_fy",
        "ebitda": "ebitda_fy",
        "closing_cash": "closing_cash_end",
    }
    for re_, rm in zip(eng["rows"], mine["rows"], strict=True):
        assert re_["driver_id"] == rm["driver_id"]
        for k, ek in m.items():
            for side in ("low", "high", "base"):
                assert rm["kpis"][k][side] == pytest.approx(
                    re_["kpis"][ek][side], rel=1e-12
                )
    # finite difference: +10 % on every price is +10 % of revenue from the volume x price entities
    hi = next(r for r in mine["rows"] if r["driver_id"] == "price")["kpis"]["revenue"]
    vp = sum(
        e.drivers["volume"][p] * e.drivers["price"][p]
        for e in inp.entities
        if "price" in e.drivers
        for p in inp.periods
    )
    assert hi["impact_high"] == pytest.approx(0.10 * vp, rel=1e-9)
    assert hi["impact_low"] == pytest.approx(-0.10 * vp, rel=1e-9)


def test_sim30_two_way_cap_and_price_volume_interaction(qrn, base):
    t, b, inp = base
    with pytest.raises(HTTPException) as e:
        SV.sensitivity(
            t,
            qrn["head"],
            {
                "baseline_id": b["id"],
                "kind": "TWO_WAY",
                "driver_1": "price",
                "driver_2": "volume",
                "steps_1": list(range(12)),
                "steps_2": [0, 1],
                "idempotency_key": key(),
            },
        )
    assert e.value.detail["code"] == "GRID_TOO_LARGE"
    r = SV.sensitivity(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "kind": "TWO_WAY",
            "driver_1": "price",
            "driver_2": "volume",
            "steps_1": [-10, 0, 10],
            "steps_2": [-10, 0, 10],
            "kpi": "revenue",
            "window": "CALCULATION",
            "idempotency_key": key(),
        },
    )
    res = r["result"]
    eng = SE.two_way(
        inp, "price", "volume", [-10, 0, 10], [-10, 0, 10], kpi="revenue_fy"
    )
    for mine_row, eng_row in zip(res["grid"], eng["grid"], strict=True):
        assert mine_row == pytest.approx(eng_row, rel=1e-12)
    # price x volume: the corner is not the sum of the two single moves (interaction = +1 % of revenue)
    vp = sum(
        e.drivers["volume"][p] * e.drivers["price"][p]
        for e in inp.entities
        if "price" in e.drivers
        for p in inp.periods
    )
    assert res["interaction"][2][2] == pytest.approx(0.01 * vp, rel=1e-9)
    assert res["interaction"][1][1] == pytest.approx(0.0, abs=1e-6)


def test_parity_monte_carlo_and_sim23_seeded_replay(qrn, base):
    t, b, inp = base
    dists = {
        "price": {"kind": "triangular", "low": -15.0, "mode": 0.0, "high": 10.0},
        "other_opex": {"kind": "normal", "mean": 0.0, "std": 5.0},
    }
    corr = {"drivers": ["price", "other_opex"], "matrix": [[1.0, 0.3], [0.3, 1.0]]}
    eng = MC.monte_carlo(
        inp,
        dists,
        corr,
        iterations=60,
        seed=7,
        kpis=("ebitda_fy", "closing_cash_end", "min_closing_cash"),
    )
    mine = SV.mc_window(
        inp,
        dists,
        corr,
        60,
        7,
        ["ebitda", "closing_cash", "min_closing_cash"],
        list(inp.periods),
    )
    for mk, ek in (
        ("ebitda", "ebitda_fy"),
        ("closing_cash", "closing_cash_end"),
        ("min_closing_cash", "min_closing_cash"),
    ):
        for stat in ("p5", "p50", "p95", "mean", "std"):
            assert mine["kpis"][mk][stat] == pytest.approx(
                eng["kpis"][ek][stat], rel=1e-12
            )
    assert mine["prob_cash_floor_breach"] == eng["prob_cash_floor_breach"]
    assert mine["config"]["corr_factor"] == eng["config"]["corr_factor"] == "cholesky"
    body = {
        "baseline_id": b["id"],
        "distributions": dists,
        "correlation": corr,
        "iterations": 40,
        "seed": 11,
    }
    r1 = SV.monte_carlo(t, qrn["head"], {**body, "idempotency_key": key()})
    r2 = SV.monte_carlo(t, qrn["head"], {**body, "idempotency_key": key()})
    assert r1["run_id"] != r2["run_id"] and r1["result_hash"] == r2["result_hash"]
    r3 = SV.monte_carlo(t, qrn["head"], {**body, "seed": 12, "idempotency_key": key()})
    assert r3["result_hash"] != r1["result_hash"]
    # SIM-25: the stored summary carries the engine's own field name
    assert set(r1["summary"]) >= {
        "prob_cash_floor_breach",
        "breach_count",
        "iterations",
        "seed",
    }
    # SIM-26: percentiles are labelled as conditional simulated outcomes
    assert "not confidence intervals" in r1["result"]["interpretation"]
    assert r1["result"]["config"]["window"] == b["periods_reported_covered"]


def test_sim24_correlation_validation_reports_the_method(qrn, base):
    t, b, _inp = base
    dists = {
        "price": {"kind": "normal", "mean": 0.0, "std": 5.0},
        "volume": {"kind": "normal", "mean": 0.0, "std": 3.0},
    }
    bad = [
        [
            {"drivers": ["price", "volume"], "matrix": [[1.0, 0.5], [0.4, 1.0]]},
            "not symmetric",
        ],
        [
            {"drivers": ["price", "volume"], "matrix": [[1.0, 1.2], [1.2, 1.0]]},
            "[-1, 1]",
        ],
        [
            {"drivers": ["price", "volume"], "matrix": [[0.9, 0.0], [0.0, 1.0]]},
            "diagonal",
        ],
    ]
    for corr, why in bad:
        with pytest.raises(HTTPException) as e:
            SV.monte_carlo(
                t,
                qrn["head"],
                {
                    "baseline_id": b["id"],
                    "distributions": dists,
                    "correlation": corr,
                    "iterations": 10,
                    "seed": 1,
                    "idempotency_key": key(),
                },
            )
        assert (
            e.value.detail["code"] == "INVALID_DISTRIBUTION"
            and why in e.value.detail["message"]
        )
    r = SV.monte_carlo(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "distributions": dists,
            "iterations": 10,
            "seed": 1,
            "correlation": {
                "drivers": ["price", "volume"],
                "matrix": [[1.0, 1.0], [1.0, 1.0]],
            },
            "idempotency_key": key(),
        },
    )
    assert r["result"]["config"]["corr_factor"] == "eigen (singular PSD)"


def test_sim27_quotas_and_caps(qrn, base, monkeypatch):
    t, b, _inp = base
    dists = {"price": {"kind": "uniform", "low": -5.0, "high": 5.0}}
    with pytest.raises(HTTPException) as e:
        SV.monte_carlo(
            t,
            qrn["head"],
            {
                "baseline_id": b["id"],
                "distributions": dists,
                "iterations": 20_001,
                "seed": 1,
                "idempotency_key": key(),
            },
        )
    assert e.value.detail["code"] == "ITERATION_CAP"
    monkeypatch.setattr(SV, "TENANT_ITERATIONS_PER_HOUR", 5)
    with pytest.raises(HTTPException) as e:
        SV.monte_carlo(
            t,
            qrn["head"],
            {
                "baseline_id": b["id"],
                "distributions": dists,
                "iterations": 10,
                "seed": 1,
                "idempotency_key": key(),
            },
        )
    assert e.value.status_code == 429 and e.value.detail["code"] == "QUOTA_EXCEEDED"
    monkeypatch.setattr(SV, "TENANT_ITERATIONS_PER_HOUR", 10**9)
    monkeypatch.setattr(SV, "MAX_SYNC_SECONDS", 1e-6)
    with pytest.raises(HTTPException) as e:
        SV.monte_carlo(
            t,
            qrn["head"],
            {
                "baseline_id": b["id"],
                "distributions": dists,
                "iterations": 10,
                "seed": 1,
                "idempotency_key": key(),
            },
        )
    assert (
        e.value.detail["code"] == "ITERATION_BUDGET"
        and "max_iterations" in e.value.detail
    )
    monkeypatch.setattr(SV, "MAX_SYNC_SECONDS", 90.0)
    lock = SV._tenant_lock(t)
    lock.acquire()
    try:
        with pytest.raises(HTTPException) as e:
            SV.monte_carlo(
                t,
                qrn["head"],
                {
                    "baseline_id": b["id"],
                    "distributions": dists,
                    "iterations": 10,
                    "seed": 1,
                    "idempotency_key": key(),
                },
            )
        assert e.value.status_code == 429 and e.value.detail["code"] == "BUSY"
    finally:
        lock.release()
    with pytest.raises(
        HTTPException
    ) as e:  # a register-only driver cannot be given a distribution
        SV.monte_carlo(
            t,
            qrn["head"],
            {
                "baseline_id": b["id"],
                "distributions": {"brent": dists["price"]},
                "iterations": 10,
                "seed": 1,
                "idempotency_key": key(),
            },
        )
    assert e.value.detail["code"] == "UNBOUND"


def test_stress_cases_are_compositional_previews(qrn, base):
    t, b, inp = base
    r = SV.stress(
        t,
        qrn["head"],
        {
            "baseline_id": b["id"],
            "idempotency_key": key(),
            "shocks": [
                {
                    "name": "Price shock",
                    "adjustments": [adj("price", None, "2027-01", "PCT_CHANGE", -20.0)],
                },
                {
                    "name": "Cost overrun",
                    "adjustments": [
                        adj("other_opex", "oe-ups", "2027-01", "PCT_CHANGE", 15.0)
                    ],
                },
            ],
        },
    )
    res = r["result"]["results"]
    assert [x["name"] for x in res] == ["Price shock", "Cost overrun"]
    sinp = SC.apply_deltas(inp, res[0]["deltas"])
    sr = S.run(sinp)
    w = b["periods_reported_covered"]
    assert res[0]["kpis"]["ebitda"] == pytest.approx(
        sum(sr.group["ebitda"][p] for p in w), rel=1e-12
    )
    assert res[0]["delta_vs_base"]["ebitda"] < 0 and res[0]["engine_valid"]
