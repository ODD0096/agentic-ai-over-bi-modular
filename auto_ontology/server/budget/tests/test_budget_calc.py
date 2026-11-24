"""Budget arithmetic without a database (Step 07 §5; BD-033…BD-055): spreads, signs, P&L summaries, gaps, the
completion manifest and the candidate tie-outs. Pure Decimal; the engine's spread and reconciliation are reused."""

from __future__ import annotations

from decimal import Decimal

import pytest

from auto_ontology.server.budget import calc

P27 = calc.fy_periods(2027)
UNIT = {
    "bu_id": "ob-x",
    "cost_center_ids": ["cc-1", "cc-2"],
    "cc_names": {"cc-1": "Ops", "cc-2": "G&A"},
}
ACC = {
    "gl-400000": {"statement": "PL", "line": "revenue", "account_name": "Revenue"},
    "gl-500000": {"statement": "PL", "line": "cogs", "account_name": "Cost of sales"},
    "gl-620000": {"statement": "PL", "line": "other_opex", "account_name": "Opex"},
    "gl-800000": {
        "statement": "PL",
        "line": "interest",
        "account_name": "Finance costs",
    },
    "gl-100000": {"statement": "BS", "line": "cash", "account_name": "Cash"},
}
D = Decimal


def test_bd033_bd035_spreads_conserve_the_signed_total_to_the_cent():
    three = ["2027-01", "2027-02", "2027-03"]
    assert calc.spread("100.00", three, "even") == [D("33.33"), D("33.33"), D("33.34")]
    neg = calc.spread("-100.00", three, "even")
    assert sum(neg) == D("-100.00") and all(x < 0 for x in neg)
    twelve = calc.spread("-1234567.89", P27, "even")
    assert len(twelve) == 12 and sum(twelve) == D("-1234567.89")
    w = calc.spread("1000.00", P27, "weights", [1] * 6 + [3] * 6)
    assert sum(w) == D("1000.00") and w[11] > w[0]


def test_bd036_bd038_bad_weights_and_non_money_are_refused():
    for bad in ([-1] + [1] * 11, [0] * 12, ["nan"] + [1] * 11, [1] * 11):
        with pytest.raises(calc.CalcError):
            calc.spread("100", P27, "weights", bad)
    for amt in ("12%", "1.234", "abc", True):
        with pytest.raises(calc.CalcError) as e:
            calc.money(amt)
        assert e.value.code == "INVALID_AMOUNT"


def test_bd019_bd021_line_changes_are_checked_against_the_registries():
    ok = calc.check_change(
        {
            "cost_center_id": "cc-1",
            "account_id": "gl-400000",
            "period": "2027-05",
            "amount": "10.00",
        },
        UNIT,
        ACC,
        P27,
    )
    assert ok == (("cc-1", "gl-400000", "2027-05"), D("10.00"), "revenue")
    cases = [
        (
            {
                "cost_center_id": "cc-9",
                "account_id": "gl-400000",
                "period": "2027-05",
                "amount": "1",
            },
            "SCOPE_CONFLICT",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-800000",
                "period": "2027-05",
                "amount": "-1",
            },
            "INVALID_ACCOUNT_PERIOD",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-100000",
                "period": "2027-05",
                "amount": "1",
            },
            "INVALID_ACCOUNT_PERIOD",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-999",
                "period": "2027-05",
                "amount": "1",
            },
            "INVALID_ACCOUNT_PERIOD",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-400000",
                "period": "2026-10",
                "amount": "1",
            },
            "INVALID_ACCOUNT_PERIOD",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-400000",
                "period": "2026-11",
                "amount": "1",
            },
            "INVALID_ACCOUNT_PERIOD",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-400000",
                "period": "2027-05",
                "amount": "-1",
            },
            "UNSUPPORTED_SIGN",
        ),
        (
            {
                "cost_center_id": "cc-1",
                "account_id": "gl-500000",
                "period": "2027-05",
                "amount": "5",
            },
            "UNSUPPORTED_SIGN",
        ),
    ]
    for ch, code in cases:
        with pytest.raises(calc.CalcError) as e:
            calc.check_change(ch, UNIT, ACC, P27)
        assert e.value.code == code, ch
    k = ("cc-1", "gl-400000", "2027-05")
    with pytest.raises(calc.CalcError) as e:
        calc.apply_changes({}, [(k, D("1"), "revenue"), (k, D("2"), "revenue")])
    assert e.value.code == "DUPLICATE_LINE"
    assert (
        calc.apply_changes({k: D("1")}, [(k, None, "revenue")]) == {}
    )  # null removes: missing, not zero


def test_bd039_bd041_pl_summaries_signs_and_undefined_margin():
    p = calc.pl(
        {
            "revenue": D("100"),
            "cogs": D("-60"),
            "other_opex": D("-10"),
            "depreciation": D("-5"),
        }
    )
    assert (
        p["gross_profit"] == "40.00" and p["ebitda"] == "30.00" and p["ebit"] == "25.00"
    )
    assert p["ebitda_margin_pct"] == 30.0 and p["ebitda_margin_status"] == "DEFINED"
    z = calc.pl({"other_opex": D("-10")})
    assert z["revenue"] is None and z["ebitda"] == "-10.00"
    assert (
        z["ebitda_margin_pct"] is None
        and z["ebitda_margin_status"] == "UNDEFINED_DENOMINATOR"
    )


def test_bd046_bd048_gaps_and_engine_parity():
    rev = calc.gap_row("REV_FY", D("100"), D("95"), 0)
    assert rev["gap"] == "-5.00" and rev["status"] == "BELOW" and rev["gap_pct"] == -5.0
    worse = calc.gap_row("EBITDA_FY", D("-30"), D("-34"), 0)
    assert worse["gap"] == "-4.00" and worse["favourable"] is False
    better = calc.gap_row("EBITDA_FY", D("-30"), D("-27"), 0)
    assert better["gap"] == "3.00" and better["favourable"] is True
    none = calc.gap_row("REV_FY", D("100"), None, 0)
    assert none["gap"] is None and none["status"] == "NO_SUBMISSION"
    assert calc.gap_row("REV_FY", D("100"), D("104"), 5)["status"] == "ON_TARGET"
    rows = [
        {**r, "bu_id": b}
        for r, b in ((rev, "a"), (worse, "b"), (better, "c"), (none, "d"))
    ]
    assert calc.engine_cross_check(
        rows
    )  # the same gaps as engine.budget.reconcile_targets


def test_bd009_bd056_bd063_manifest_is_exact_set_equality():
    cycle = {
        "tenant_id": "t",
        "id": "bc-1",
        "process_id": "pc-1",
        "fiscal_year": 2027,
        "target_revision_id": "tr-1",
        "target_hash": "sha256:t",
        "content_hash": "sha256:c",
        "content": {"scope": {"bu_ids": ["a", "b"]}},
    }

    def acc(b):
        return {
            "bu_id": b,
            "status": "ACCEPTED",
            "submission_id": f"s-{b}",
            "revision_id": f"r-{b}",
            "revision_no": 1,
            "content_hash": "h",
            "line_set_hash": "l",
            "submitted_by": "o",
            "review_id": "rv",
            "reviewed_by": "an",
        }

    assert (
        calc.manifest(cycle, [], "p")["status"] == "BLOCKED_INCOMPLETE"
    )  # zero submissions never pass (BD-056)
    one = calc.manifest(cycle, [acc("a"), {"bu_id": "b", "status": "SUBMITTED"}], "p")
    assert one["status"] == "BLOCKED_INCOMPLETE" and one["unresolved_bu_ids"] == ["b"]
    full = calc.manifest(cycle, [acc("a"), acc("b")], "p")
    assert full["status"] == "READY_FOR_G2" and full["candidate_hash"].startswith(
        "sha256:"
    )
    empty = calc.manifest({**cycle, "content": {"scope": {"bu_ids": []}}}, [], "p")
    assert (
        empty["status"] == "BLOCKED_INCOMPLETE"
        and "at least one" in empty["problems"][0]
    )
    extra = calc.manifest(cycle, [acc("a"), acc("b"), acc("z")], "p")
    assert (
        extra["status"] == "BLOCKED_INCOMPLETE"
    )  # BD-064: a unit outside the target scope


def test_bd009_bd010_calendar_must_be_jan_to_dec():
    cal = calc.calendar(2027, "2026-10")
    assert (
        cal["budget_periods"][0] == "2027-01" and cal["budget_periods"][-1] == "2027-12"
    )
    assert cal["bridge_periods"] == ["2026-11", "2026-12"]
    assert not calc.calendar_problems(cal)
    short = {**cal, "budget_periods": cal["budget_periods"][:10]}
    assert calc.calendar_problems(short)  # a horizon that stops at Oct 2027 is invalid
    lines = {("cc-1", "gl-400000", p): D("1") for p in P27[:11]}
    v = {c["id"]: c for c in calc.validate(lines, UNIT, ACC, P27, {}, 5)}
    assert (
        v["BV-H02"]["outcome"] == "FAIL" and "Dec" in v["BV-H02"]["detail"]
    )  # Dec missing ≠ zero


def test_bd042_bd043_tieouts_count_each_leaf_once():
    h = {"cost_centers": {"cc-1": {"bu_id": "a"}, "cc-2": {"bu_id": "b"}}}
    a = {
        "bu_id": "a",
        "entity_id": "e1",
        "lines": {("cc-1", "gl-400000", p): D("10.01") for p in P27},
    }
    b = {
        "bu_id": "b",
        "entity_id": "e2",
        "lines": {("cc-2", "gl-500000", p): D("-3.00") for p in P27},
    }
    t = calc.candidate_tieouts([a, b], ACC, h, P27)
    assert all(t["ties"].values()) and t["unit_ties"] and t["duplicate_leaves"] == 0
    assert t["group_total"] == "84.12" and t["by_entity"] == {
        "e1": "120.12",
        "e2": "-36.00",
    }
    assert t["pl"]["gross_profit"] == "84.12" and not t["months_missing"]
    dup = calc.candidate_tieouts([a, a], ACC, h, P27)
    assert dup["duplicate_leaves"] == 12  # a unit counted twice is caught, never summed
    wrong = calc.candidate_tieouts([{**b, "bu_id": "a"}], ACC, h, P27)
    assert wrong["lines_outside_unit"] == 12
