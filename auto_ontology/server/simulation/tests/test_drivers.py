"""SIM-C: driver bindings, units, temporal profiles (spec 01 §5; SIM-08, SIM-09, SIM-10, SIM-11, SIM-12)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import drivers as DR
from auto_ontology.server.simulation import service as SV

from .helpers import adj


@pytest.fixture
def base(qrn):
    t = qrn["tenant"]
    b = BL.resolve(t, sc.of(t, qrn["head"]), qrn["plan"], 2027)
    return t, b, BL.frozen_input(BL.get_row(t, b["id"]))


def _compile(q, inp, items, user="head", allowed=None):
    t = q["tenant"]
    return DR.compile_adjustments(t, sc.of(t, q[user]), inp, items, allowed, "AED")


def _err(fn, *a):
    with pytest.raises(HTTPException) as e:
        fn(*a)
    return e.value


def test_sim09_only_engine_bound_drivers_claim_impact(qrn, base):
    t, b, inp = base
    cat = DR.catalog(t, sc.of(t, qrn["head"]), inp, None, "AED")
    by = {(d["driver_ref"], d["entity_id"]): d for d in cat}
    assert (
        by[("brent", None)]["binding_status"] == "UNBOUND"
        and by[("brent", None)]["editable"] is False
    )
    assert (
        by[("ups_prod", "oe-ups")]["binding_status"] == "UNBOUND"
        and not by[("ups_prod", "oe-ups")]["metric_refs"]
    )
    price = by[("price", "oe-ups")]
    assert price["binding_status"] == "BOUND" and price["physical_unit"] == "AED/bbl"
    assert "revenue" in price["metric_refs"] and "ebitda" in price["metric_refs"]
    assert price["effect_binding"]["engine_version"] == S.ENGINE_VERSION
    assert (
        price["baseline_values"]["2026-11"] > 0
        and "2027-11" not in price["baseline_values"]
    )
    e = _err(_compile, qrn, inp, [adj("brent", None, "2027-01", "PCT_CHANGE", -10.0)])
    assert (
        e.status_code == 422
        and e.detail["code"] == "UNBOUND"
        and "price" in e.detail["bound_drivers"]
    )
    e = _err(
        _compile,
        qrn,
        inp,
        [adj("no_such_driver", "oe-ups", "2027-01", "PCT_CHANGE", 1.0)],
    )
    assert e.detail["code"] == "UNKNOWN_DRIVER"
    e = _err(
        _compile, qrn, inp, [adj("revenue", "oe-ups", "2027-01", "PCT_CHANGE", 1.0)]
    )  # no revenue for upstream
    assert e.detail["code"] == "UNBOUND"


def test_sim08_closed_and_out_of_window_months_are_refused(qrn, base):
    _t, _b, inp = base
    for p, code in (
        ("2026-10", "CLOSED_PERIOD"),
        ("2026-01", "CLOSED_PERIOD"),
        ("2027-11", "OUT_OF_HORIZON"),
    ):
        e = _err(_compile, qrn, inp, [adj("price", "oe-ups", p, "PCT_CHANGE", -10.0)])
        assert e.detail["code"] == code, p


def test_sim10_units_methods_ranges_and_finite_values(qrn, base):
    _t, _b, inp = base
    cases = [
        (
            adj("cogs_pct", "oe-ups", "2027-01", "ABS_CHANGE", 2.0),
            "UNIT_MISMATCH",
        ),  # % driver: use PP_CHANGE
        (
            adj("price", "oe-ups", "2027-01", "PP_CHANGE", 2.0),
            "UNIT_MISMATCH",
        ),  # pp only for % drivers
        (
            adj("price", "oe-ups", "2027-01", "SET_VALUE", 250.0, unit="USD/bbl"),
            "UNIT_MISMATCH",
        ),
        (
            adj("price", "oe-ups", "2027-01", "PCT_CHANGE", 5.0, unit="AED/bbl"),
            "UNIT_MISMATCH",
        ),
        (
            adj("price", "oe-ups", "2027-01", "SET_VALUE", 10_000.0),
            "OUT_OF_RANGE",
        ),  # register range 156–353
        (adj("dso_days", "oe-ups", "2027-01", "SET_VALUE", -5.0), "OUT_OF_RANGE"),
        (adj("price", "oe-ups", "2027-01", "BOGUS", 1.0), "UNKNOWN_METHOD"),
    ]
    for a, code in cases:
        assert _err(_compile, qrn, inp, [a]).detail["code"] == code, a
    with pytest.raises(HTTPException) as e:
        _compile(
            qrn,
            inp,
            [
                {
                    **adj("price", "oe-ups", "2027-01", "PCT_CHANGE"),
                    "value": float("nan"),
                }
            ],
        )
    assert e.value.detail["code"] == "NONFINITE_VALUE"
    with pytest.raises(HTTPException) as e:
        _compile(
            qrn,
            inp,
            [
                {
                    **adj("price", "oe-ups", "2027-01", "PCT_CHANGE", 1.0),
                    "sql": "select 1",
                }
            ],
        )
    assert e.value.detail["code"] == "UNKNOWN_FIELD"
    # a percentage-point change on a % driver is an absolute change of the % value
    d, n, _ = _compile(
        qrn, inp, [adj("cogs_pct", "oe-ups", "2027-01", "PP_CHANGE", 2.0, unit="pp")]
    )
    assert d == [
        {
            "driver_id": "cogs_pct",
            "entity_id": "oe-ups",
            "period_from": "2027-01",
            "abs_change": 2.0,
            "reason": "test",
        }
    ]
    assert n[0]["physical_unit"] == "%"


def test_profiles_compile_to_ordered_deltas_with_the_exact_target_series(qrn, base):
    _t, _b, inp = base
    months = [p for p in inp.periods if p >= "2027-01"]
    base_v = {p: SC._get(inp, "oe-ups", "price", p) for p in inp.periods}
    # temporary: -10 % Jan–Mar 2027, then back to the baseline value
    d, _n, _g = _compile(
        qrn,
        inp,
        [
            adj(
                "price",
                "oe-ups",
                "2027-01",
                "PCT_CHANGE",
                -10.0,
                period_to="2027-03",
                profile={"kind": "TEMPORARY"},
            )
        ],
    )
    out = SC.apply_deltas(inp, d)
    for p in inp.periods:
        want = base_v[p] * 0.9 if "2027-01" <= p <= "2027-03" else base_v[p]
        assert SC._get(out, "oe-ups", "price", p) == pytest.approx(want, rel=1e-12), p
    assert [x["period_from"] for x in d] == months  # chronological, one per month
    # ramp: to -12 % over 3 months, then held
    d, _n, _g = _compile(
        qrn,
        inp,
        [
            adj(
                "price",
                "oe-ups",
                "2027-01",
                "PCT_CHANGE",
                -12.0,
                profile={"kind": "RAMP", "ramp_months": 3},
            )
        ],
    )
    out = SC.apply_deltas(inp, d)
    for i, p in enumerate(months):
        f = min(1.0, (i + 1) / 3)
        assert SC._get(out, "oe-ups", "price", p) == pytest.approx(
            base_v[p] * (1 - 0.12 * f), rel=1e-12
        )
    # stepped: explicit levels
    d, _n, _g = _compile(
        qrn,
        inp,
        [
            adj(
                "price",
                "oe-ups",
                "2027-01",
                "SET_VALUE",
                profile={
                    "kind": "STEPPED",
                    "steps": [
                        {"period": "2027-01", "value": 200.0},
                        {"period": "2027-06", "value": 220.0},
                    ],
                },
            )
        ],
    )
    out = SC.apply_deltas(inp, d)
    assert (
        SC._get(out, "oe-ups", "price", "2027-05") == 200.0
        and SC._get(out, "oe-ups", "price", "2027-06") == 220.0
    )
    assert SC._get(out, "oe-ups", "price", "2026-12") == base_v["2026-12"]
    # sequential: the second adjustment applies to the first one's result
    d, _n, _g = _compile(
        qrn,
        inp,
        [
            adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -10.0),
            adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -10.0),
        ],
    )
    out = SC.apply_deltas(inp, d)
    assert SC._get(out, "oe-ups", "price", "2027-04") == pytest.approx(
        base_v["2027-04"] * 0.81, rel=1e-12
    )
    e = _err(
        _compile,
        qrn,
        inp,
        [
            adj(
                "price",
                "oe-ups",
                "2027-01",
                "PCT_CHANGE",
                -10.0,
                profile={"kind": "TEMPORARY"},
            )
        ],
    )
    assert e.detail["code"] == "INVALID_PROFILE"


def test_sim11_sim12_entity_scope_and_audited_group_wide_changes(qrn, base):
    t, b, inp = base
    e = _err(
        _compile,
        qrn,
        inp,
        [adj("price", "oe-dwn", "2027-01", "PCT_CHANGE", -5.0)],
        "entity_user",
        {"oe-ups"},
    )
    assert e.status_code == 403 and e.detail["code"] == "SCOPE_DENIED"
    e = _err(
        _compile,
        qrn,
        inp,
        [adj("price", None, "2027-01", "PCT_CHANGE", -5.0)],
        "entity_user",
        {"oe-ups"},
    )
    assert e.status_code == 403 and e.detail["code"] == "GROUP_SCOPE_REQUIRED"
    d, _n, gw = _compile(
        qrn,
        inp,
        [adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -5.0)],
        "entity_user",
        {"oe-ups"},
    )
    assert not gw and d[0]["entity_id"] == "oe-ups"
    d, n, gw = _compile(qrn, inp, [adj("price", None, "2027-01", "PCT_CHANGE", -5.0)])
    assert gw and n[0]["group_wide"]
    # the BU-only budget owner sees no simulated figure (the engine has no business-unit split)
    with pytest.raises(HTTPException) as e:
        SV.list_scenarios(t, qrn["bu_user"])
    assert e.value.status_code == 403 and e.value.detail["code"] == "SCOPE_GRANULARITY"
