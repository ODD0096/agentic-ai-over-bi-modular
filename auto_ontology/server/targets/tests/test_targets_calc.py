"""Target arithmetic without a database (Step 06 §6, §9; TP-004…TP-027): calendar, comparisons, margin, allocation
through the budget engine's largest-remainder spread, and the controls over a revision's content."""

from __future__ import annotations

import random
from decimal import Decimal

import pytest

from auto_ontology.server.targets import calc, definitions as defs

KIDS = [
    {"bu_id": "ob-cor", "entity_id": "oe-cor", "name": "Corporate"},
    {"bu_id": "ob-dwn", "entity_id": "oe-dwn", "name": "Refining"},
    {"bu_id": "ob-mid", "entity_id": "oe-mid", "name": "Midstream & Gas"},
    {"bu_id": "ob-mkt", "entity_id": "oe-mkt", "name": "Marketing & Trading"},
    {"bu_id": "ob-ups", "entity_id": "oe-ups", "name": "Upstream"},
]


def err(fn, code: str) -> calc.CalcError:  # noqa: ANN001
    with pytest.raises(calc.CalcError) as e:
        fn()
    assert e.value.code == code, e.value.message
    return e.value


def test_tp004_tp005_calendar_is_jan_dec_with_the_bridge_listed():
    cal = calc.calendar(2027, "2026-10")
    assert cal["reported_target_periods"] == [f"2027-{m:02d}" for m in range(1, 13)]
    assert cal["bridge_periods"] == ["2026-11", "2026-12"]
    assert (
        cal["calculated_periods"][0] == "2026-11"
        and cal["calculated_periods"][-1] == "2027-12"
    )
    assert calc.calendar_problems(cal) == []
    rolling = {
        **cal,
        "reported_target_periods": [f"2026-{m}" for m in ("11", "12")]
        + [f"2027-{m:02d}" for m in range(1, 11)],
    }  # the old Nov–Oct default horizon
    p = calc.calendar_problems(rolling)
    assert p and "2027-11" in p[0] and "2027-12" in p[0]
    assert calc.calendar_problems(
        {**cal, "actuals_cutoff": "2027-02"}
    )  # a year with closed months


def test_tp008_tp018_growth_only_on_a_positive_full_year_base():
    refs = {
        "fiscal_year": 2027,
        "budget_fy": Decimal("100"),
        "prior_fy": Decimal("-10"),
        "ytd": Decimal("80"),
        "missing_periods": ["2026-11", "2026-12"],
        "ytd_window": "Jan 2026 – Oct 2026",
    }
    rows = {r["basis"]: r for r in calc.comparisons("EBITDA_FY", Decimal("110"), refs)}
    assert (
        rows["PRIOR_APPROVED_BUDGET"]["growth_pct"] == 10.0
        and rows["PRIOR_APPROVED_BUDGET"]["delta"] == "10.00"
    )
    assert (
        rows["PRIOR_FY_ACTUAL"]["growth_pct"] is None
        and rows["PRIOR_FY_ACTUAL"]["delta"] == "120.00"
    )  # TP-018
    assert (
        rows["CURRENT_YTD_ACTUAL"]["growth_pct"] is None
        and rows["CURRENT_YTD_ACTUAL"]["delta"] is None
    )
    assert (
        rows["CURRENT_FULL_YEAR"]["status"] == "DATA_MISSING"
        and rows["CURRENT_FULL_YEAR"]["value"] is None
    )
    capex = calc.comparisons("CAPEX_FY", Decimal("5"), refs)
    assert capex[0]["status"] == "DATA_MISSING" and capex[0]["growth_pct"] is None
    opex = {r["basis"]: r for r in calc.comparisons("OPEX_FY", Decimal("90"), refs)}
    assert (
        opex["PRIOR_APPROVED_BUDGET"]["favourable"] is True
    )  # lower spend is good news


def test_tp015_margin_from_totals_never_an_average():
    assert calc.margin(Decimal("37.5"), Decimal("110")) == 34.09
    assert (
        calc.margin(Decimal("10"), Decimal("0")) is None
        and calc.margin(None, Decimal("1")) is None
    )


def test_money_is_exact_to_the_cent_and_missing_is_not_zero():
    assert (
        calc.money("1,000.50") == Decimal("1000.50")
        and calc.money(None) is None
        and calc.money("") is None
    )
    for bad in ("1.005", "abc", "NaN", "Infinity", True, "1e17"):
        err(lambda b=bad: calc.money(b), "INVALID_AMOUNT")


def test_tp019_tp020_tp027_allocation_ties_to_the_cent_whatever_the_input_order():
    total = Decimal("100000000000.01")
    refs = {
        "ob-cor": Decimal("0"),
        "ob-dwn": Decimal("3"),
        "ob-mid": Decimal("3"),
        "ob-mkt": Decimal("3"),
        "ob-ups": Decimal("3"),
    }
    a = calc.allocate("REV_FY", total, "PRIOR_YTD_SHARE", KIDS, references=refs)
    assert (
        sum(Decimal(c["value"]) for c in a["children"]) == total
        and a["residual"] == "0.00"
    )
    for _ in range(
        5
    ):  # equal remainders: the tie-break is the stable key order, never the input order
        kids = KIDS[:]
        random.shuffle(kids)
        b = calc.allocate(
            "REV_FY",
            total,
            "PRIOR_YTD_SHARE",
            kids,
            references=dict(reversed(list(refs.items()))),
        )
        assert [(c["bu_id"], c["value"]) for c in b["children"]] == [
            (c["bu_id"], c["value"]) for c in a["children"]
        ]
    assert {c["bu_id"]: c["value"] for c in a["children"]}["ob-cor"] == "0.00"
    e = calc.allocate(
        "CAPEX_FY",
        Decimal("100.00"),
        "EQUAL",
        KIDS[1:4],
        rationale="Equal pending phasing.",
    )
    assert [c["value"] for c in e["children"]] == ["33.33", "33.33", "33.34"] or sorted(
        c["value"] for c in e["children"]
    ) == ["33.33", "33.33", "33.34"]
    assert "arbitrary" in e["warnings"][0]


def test_tp024_stocks_and_ratios_are_never_split():
    for mid in ("CASH_YE", "EBITDA_MARGIN"):
        err(
            lambda m=mid: calc.allocate(
                m, Decimal("1"), "EQUAL", KIDS, rationale="Split it evenly."
            ),
            "NON_ADDITIVE_ALLOCATION",
        )


def test_tp025_signed_ebitda_by_explicit_amounts_and_no_share_on_mixed_signs():
    refs = {
        "ob-cor": Decimal("-778"),
        "ob-dwn": Decimal("486"),
        "ob-mid": Decimal("1507"),
        "ob-mkt": Decimal("389"),
        "ob-ups": Decimal("26126"),
    }
    err(
        lambda: calc.allocate(
            "EBITDA_FY", Decimal("37500"), "PRIOR_YTD_SHARE", KIDS, references=refs
        ),
        "MIXED_SIGN_REFERENCE",
    )
    amounts = {
        "ob-cor": "-1000",
        "ob-dwn": "2900",
        "ob-mid": "3200",
        "ob-mkt": "2400",
        "ob-ups": "30000",
    }
    a = calc.allocate(
        "EBITDA_FY",
        Decimal("37500"),
        "MANUAL_AMOUNTS",
        KIDS,
        amounts=amounts,
        rationale="Corporate carries its cost.",
    )
    assert {c["bu_id"]: c["value"] for c in a["children"]}["ob-cor"] == "-1000.00"
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("37500"),
            "MANUAL_AMOUNTS",
            KIDS,
            amounts=amounts,
            rationale="Revenue cannot be negative.",
        ),
        "INVALID_AMOUNT",
    )


def test_tp026_tp027_adjustment_is_explicit_and_no_plug_is_added():
    amounts = {
        "ob-cor": "0",
        "ob-dwn": "30",
        "ob-mid": "30",
        "ob-mkt": "20",
        "ob-ups": "15",
    }
    e = err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("100"),
            "MANUAL_AMOUNTS",
            KIDS,
            amounts=amounts,
            rationale="Units as planned.",
        ),
        "ALLOCATION_DOES_NOT_TIE",
    )
    assert e.extra["difference"] == "5.00"
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("100"),
            "MANUAL_AMOUNTS",
            KIDS,
            amounts=amounts,
            adjustment={"amount": "5", "reason": "short", "source": "x"},
            rationale="Units as planned.",
        ),
        "MISSING_INPUT",
    )
    a = calc.allocate(
        "REV_FY",
        Decimal("100"),
        "MANUAL_AMOUNTS",
        KIDS,
        amounts=amounts,
        adjustment={
            "amount": "5",
            "reason": "Intercompany sales eliminated at group level.",
            "source": "ic-elimination",
        },
        rationale="Units as planned.",
    )
    assert (
        a["group_adjustment"]["amount"] == "5.00"
        and a["sum_children"] == "95.00"
        and a["residual"] == "0.00"
    )


def test_tp022_tp023_scope_complete_or_justified_and_unknown_units_refused():
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("10"),
            "MANUAL_WEIGHTS",
            KIDS,
            weights={"ob-zzz": "1"},
            rationale="Unknown unit weight.",
        ),
        "UNKNOWN_SCOPE",
    )
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("10"),
            "MANUAL_WEIGHTS",
            KIDS,
            weights={"ob-ups": "1"},
            rationale="Upstream only, others missing.",
        ),
        "MISSING_INPUT",
    )
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("10"),
            "EQUAL",
            KIDS,
            exclusions=[{"bu_id": "ob-cor", "reason": "no"}],
            rationale="Equal split.",
        ),
        "MISSING_INPUT",
    )
    a = calc.allocate(
        "REV_FY",
        Decimal("10"),
        "EQUAL",
        KIDS,
        exclusions=[
            {"bu_id": "ob-cor", "reason": "Corporate earns no external revenue."}
        ],
        rationale="Equal split among the trading units.",
    )
    assert len(a["children"]) == 4 and a["excluded"][0]["bu_id"] == "ob-cor"
    content = {
        "targets": [{"metric_id": "REV_FY", "value": "10.00"}],
        "allocations": {"REV_FY": a},
    }
    ok, _ = calc.allocation_state(content, "REV_FY", {k["bu_id"] for k in KIDS})
    assert ok
    err(
        lambda: calc.allocate(
            "REV_FY",
            Decimal("10"),
            "MANUAL_WEIGHTS",
            KIDS,
            weights={k["bu_id"]: "0.3" for k in KIDS},
            rationale="Weights over one.",
        ),
        "INVALID_WEIGHT",
    )


def test_tp028_a_changed_group_target_makes_the_allocation_stale():
    a = calc.allocate(
        "REV_FY", Decimal("100"), "EQUAL", KIDS, rationale="Equal split for now."
    )
    content = {
        "targets": [{"metric_id": "REV_FY", "value": "120.00"}],
        "allocations": {"REV_FY": a},
    }
    ok, why = calc.allocation_state(content, "REV_FY", {k["bu_id"] for k in KIDS})
    assert not ok and "allocate again" in why


def _content(**kw) -> dict:
    a = {
        m: calc.allocate(
            m, Decimal(v), "EQUAL", KIDS, rationale="Equal split for the test."
        )
        for m, v in (("REV_FY", "100"), ("EBITDA_FY", "40"), ("CAPEX_FY", "10"))
    }
    c = {
        "calendar": calc.calendar(2027, "2026-10"),
        "policy": {
            "mandatory_metrics": list(defs.HEADLINE),
            "allocation_required": ["REV_FY", "EBITDA_FY", "CAPEX_FY"],
        },
        "scope": {"bu_ids": [k["bu_id"] for k in KIDS]},
        "targets": [
            {"metric_id": m, "value": v, "unit": "currency_units", "currency": "AED"}
            for m, v in (
                ("REV_FY", "100.00"),
                ("EBITDA_FY", "40.00"),
                ("CASH_YE", "5.00"),
                ("CAPEX_FY", "10.00"),
            )
        ],
        "allocations": a,
        "baseline_ref": {
            "use_class": "YTD_ONLY",
            "missing_outlook_periods": ["2026-11"],
        },
    }
    c.update(kw)
    return c


CTX = {
    "baseline_current": True,
    "cutoff_closed": True,
    "eligible_bus": [k["bu_id"] for k in KIDS],
    "currency": "AED",
    "financial": {"status": "NOT_FULLY_MODELLED", "reason": "10 of 12 months."},
    "stored_hash": "h",
    "computed_hash": "h",
}


def test_controls_pass_on_a_complete_revision_and_fail_closed_otherwise():
    s = calc.summary(calc.controls(_content(), CTX))
    assert s["hard_failures"] == [], s
    assert (
        "TP-A01" in s["advisories"] and "TP-H10" in s["advisories"]
    )  # disclosed, not blocking by default
    c = _content(
        targets=[
            {
                "metric_id": "REV_FY",
                "value": "100.00",
                "unit": "currency_units",
                "currency": "AED",
            }
        ]
    )
    s = calc.summary(calc.controls(c, CTX))
    assert {"TP-H07"} <= set(s["hard_failures"])
    s = calc.summary(
        calc.controls(
            _content(), {**CTX, "baseline_current": False, "computed_hash": "x"}
        )
    )
    assert {"TP-H01", "TP-H09"} <= set(s["hard_failures"])
    req = _content(
        policy={**_content()["policy"], "require_financial_validation": True}
    )
    assert "TP-H10" in calc.summary(calc.controls(req, CTX))["hard_failures"]
    zero = _content(
        targets=[
            *(_content()["targets"][:3]),
            {
                "metric_id": "CAPEX_FY",
                "value": "0.00",
                "unit": "currency_units",
                "currency": "AED",
            },
        ]
    )
    assert "TP-H11" in calc.summary(calc.controls(zero, CTX))["hard_failures"]
    usd = _content(targets=[{**t, "currency": "USD"} for t in _content()["targets"]])
    assert "TP-H05" in calc.summary(calc.controls(usd, CTX))["hard_failures"]


def test_catalog_semantics():
    assert defs.CATALOG["CASH_YE"]["aggregation"] == "LAST_STOCK"
    assert defs.CATALOG["EBITDA_MARGIN"]["settable"] is False
    assert set(defs.HEADLINE) == {"REV_FY", "EBITDA_FY", "CASH_YE", "CAPEX_FY"}
    assert (
        defs.label("CASH_YE", 2027) == "Closing cash at Dec 2027"
        and defs.label("REV_FY", 2027) == "Revenue FY2027"
    )
    assert defs.metric_set_hash().startswith("sha256:")
