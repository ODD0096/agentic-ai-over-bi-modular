"""Tests for the budget and budget-control engine (DESIGN §5.4, spec D2.1, D3, D4, FIN-04)."""

from decimal import Decimal

import pytest

from modules.budgeting_fpa.engine.budget import (
    BudgetEngineError,
    availability,
    match_commitments,
    materiality,
    net_transfers,
    reconcile_targets,
    spread,
    top_exceptions,
    transfer_effect,
    variance_bridge,
)


def cents(values):
    """Exact sum of returned floats, in cents."""
    return sum(Decimal(str(v)) for v in values)


def amounts(result):
    return [line["amount"] for line in result["lines"]]


# --------------------------------------------------------------------------- spread


def test_spread_even_100_over_3_sums_exactly():
    res = spread(100, ["2027-01", "2027-02", "2027-03"])
    assert amounts(res) == [33.33, 33.33, 33.34]
    assert cents(amounts(res)) == Decimal("100")
    assert res["total"] == 100.0


def test_spread_negative_total_mirrors_positive():
    res = spread(-100, ["a", "b", "c"])
    assert amounts(res) == [-33.33, -33.33, -33.34]
    assert cents(amounts(res)) == Decimal("-100")


def test_spread_twelve_months_largest_remainder():
    months = [f"2027-{m:02d}" for m in range(1, 13)]
    res = spread(1000, months)
    assert amounts(res)[:8] == [83.33] * 8
    assert amounts(res)[8:] == [83.34] * 4
    assert cents(amounts(res)) == Decimal("1000")


def test_spread_weights_zero_weight_gets_nothing():
    res = spread(1000.01, ["q1", "q2", "q3", "q4"], method="weights", weights=[1, 2, 3, 0])
    # exact shares 166.668.., 333.336.., 500.005, 0 -> remainders decide the two spare cents
    assert amounts(res) == [166.67, 333.34, 500.0, 0.0]
    assert cents(amounts(res)) == Decimal("1000.01")


def test_spread_profile_mapping_and_total_rounded_half_up():
    profile = {"m1": 0.5, "m2": 0.25, "m3": 0.25}
    res = spread("10.005", ["m1", "m2", "m3"], method="profile", weights=profile)
    assert res["total"] == 10.01
    assert amounts(res) == [5.01, 2.5, 2.5]
    assert cents(amounts(res)) == Decimal("10.01")


def test_spread_many_awkward_totals_always_tie_out():
    for total in ("0.07", "-0.07", "123456.79", "-98765.43", "0"):
        res = spread(total, [str(i) for i in range(7)], method="weights",
                     weights=[3, 1, 4, 1, 5, 9, 2])
        assert cents(amounts(res)) == Decimal(total)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"method": "weights", "weights": [1, -1, 1]},
        {"method": "weights", "weights": [0, 0, 0]},
        {"method": "weights", "weights": [1, 2]},
        {"method": "weights"},
        {"method": "even", "weights": [1, 1, 1]},
        {"method": "monthly"},
    ],
)
def test_spread_rejects_bad_weights(kwargs):
    with pytest.raises(BudgetEngineError):
        spread(100, ["a", "b", "c"], **kwargs)


def test_spread_rejects_missing_total():
    with pytest.raises(BudgetEngineError) as err:
        spread(None, ["a"])
    assert err.value.code == "MISSING_INPUT"


# --------------------------------------------------------------------------- reconcile


def test_reconcile_targets_reports_gap_without_plug():
    targets = [
        {"bu_id": "BU-A", "line": "revenue", "amount": 1000},
        {"bu_id": "BU-B", "line": "revenue", "amount": 500},
        {"bu_id": "BU-C", "line": "revenue", "amount": 0},
        {"bu_id": "BU-D", "line": "revenue", "amount": 300},
    ]
    lines = [
        {"bu_id": "BU-A", "line": "revenue", "period": "2027-01", "amount": 600},
        {"bu_id": "BU-A", "line": "revenue", "period": "2027-02", "amount": 380},
        {"bu_id": "BU-B", "line": "revenue", "period": "2027-01", "amount": 500.4},
        {"bu_id": "BU-C", "line": "revenue", "period": "2027-01", "amount": 50},
        {"bu_id": "BU-E", "line": "revenue", "period": "2027-01", "amount": 70},
    ]
    res = reconcile_targets(targets, lines, tolerance_abs=1)
    rows = {r["bu_id"]: r for r in res["rows"]}

    assert rows["BU-A"]["bottom_up"] == 980.0  # the submission itself, not adjusted
    assert rows["BU-A"]["gap"] == -20.0
    assert rows["BU-A"]["gap_pct"] == -2.0
    assert rows["BU-A"]["status"] == "below"
    assert rows["BU-A"]["period_count"] == 2
    assert rows["BU-B"]["status"] == "on_target"
    assert rows["BU-B"]["gap"] == 0.4
    assert rows["BU-C"]["status"] == "above"
    assert rows["BU-C"]["gap_pct"] is None  # target 0
    assert rows["BU-D"]["status"] == "no_submission"
    assert rows["BU-D"]["bottom_up"] is None and rows["BU-D"]["gap"] is None
    assert rows["BU-E"]["status"] == "no_target"
    assert rows["BU-E"]["target"] is None

    (rev,) = res["totals"]["by_line"]
    assert rev["target"] == 1800.0
    assert rev["bottom_up"] == 1600.4
    assert rev["gap"] == -199.6  # reported as it is, never allocated to a unit
    assert rev["target_without_submission"] == 300.0
    assert rev["bottom_up_without_target"] == 70.0
    assert res["totals"]["status_counts"] == {
        "below": 1, "on_target": 1, "above": 1, "no_submission": 1, "no_target": 1}


def test_reconcile_pct_tolerance_and_duplicate_target():
    res = reconcile_targets([{"bu_id": "X", "line": "revenue", "amount": 1000}],
                            [{"bu_id": "X", "line": "revenue", "period": "p", "amount": 1004}],
                            tolerance_pct=0.5)
    assert res["rows"][0]["status"] == "on_target"
    with pytest.raises(BudgetEngineError):
        reconcile_targets([{"bu_id": "X", "line": "revenue", "amount": 1},
                           {"bu_id": "X", "line": "revenue", "amount": 2}], [])


# --------------------------------------------------------------------------- availability


def test_availability_with_and_without_pr_reservation():
    approved = {"C1": 1000, "C2": 500, "C3": 200}
    transfers = {"C1": -100, "C2": 100}
    actuals = {"C1": 300, "C2": 100, "C3": 150, "C4": 50}
    commitments = {"C1": {"pr_open": 250, "po_open": 300},
                   "C2": {"pr_open": 0, "po_open": 0}}

    on = availability(approved, transfers, actuals, commitments, True, elapsed_share=0.75)
    rows = {r["budget_code"]: r for r in on["rows"]}
    c1 = rows["C1"]
    assert c1["budget"] == 900.0
    assert c1["open_commitments"] == 550.0
    assert c1["available"] == 50.0  # 900 - 300 - 300 - 250
    assert c1["utilisation_pct"] == 94.44
    assert c1["status"] == "near_exhausted"
    assert rows["C2"]["utilisation_pct"] == 16.67
    assert rows["C2"]["status"] == "underused"  # <= 50% of 75% elapsed
    assert rows["C3"]["status"] == "ok"
    assert rows["C4"]["available"] == -50.0
    assert rows["C4"]["status"] == "overspent"
    assert rows["C4"]["utilisation_pct"] is None
    assert on["totals"]["available"] == 50.0 + 500.0 + 50.0 - 50.0
    assert on["totals"]["open_pr_reserved"] == 250.0

    off = availability(approved, transfers, actuals, commitments, False, elapsed_share=0.75)
    c1_off = next(r for r in off["rows"] if r["budget_code"] == "C1")
    assert c1_off["open_pr"] == 250.0 and c1_off["open_pr_reserved"] == 0.0
    assert c1_off["available"] == 300.0
    assert c1_off["status"] == "ok"
    assert off["totals"]["available"] - on["totals"]["available"] == 250.0


def test_availability_needs_explicit_policy_and_no_null_amounts():
    with pytest.raises(BudgetEngineError):
        availability({"C1": 1}, {}, {}, {}, "yes")
    with pytest.raises(BudgetEngineError) as err:
        availability({"C1": None}, {}, {}, {}, True)
    assert err.value.code == "MISSING_INPUT"


def test_net_transfers_counts_only_approved():
    net = net_transfers([
        {"source_code": "C1", "dest_code": "C2", "amount": 100, "status": "approved"},
        {"source_code": "C2", "dest_code": "C3", "amount": 40, "status": "approved"},
        {"source_code": "C1", "dest_code": "C3", "amount": 999, "status": "requested"},
    ])
    assert net == {"C1": -100.0, "C2": 60.0, "C3": 40.0}
    assert sum(net.values()) == 0


# --------------------------------------------------------------------------- commitments (FIN-04)

PRS = [
    {"pr_id": "PR1", "pr_line_no": 1, "budget_code": "B1", "amount": 1000, "status": "approved"},
    {"pr_id": "PR2", "pr_line_no": 1, "budget_code": "B1", "amount": 800, "status": "converted"},
    {"pr_id": "PR3", "pr_line_no": 1, "budget_code": "B1", "amount": 500, "status": "cancelled"},
]
POS = [
    {"po_id": "PO1", "po_line_no": 1, "pr_id": "PR1", "pr_line_no": 1, "budget_code": "B1",
     "amount": 600, "status": "partially_received", "supplier_name": "Supplier one"},
    {"po_id": "PO2", "po_line_no": 1, "pr_id": "PR2", "pr_line_no": 1, "budget_code": "B1",
     "amount": 800, "status": "received"},
    {"po_id": "PO3", "po_line_no": 1, "pr_id": None, "pr_line_no": None, "budget_code": "B2",
     "amount": 200, "status": "received"},
    {"po_id": "PO4", "po_line_no": 1, "pr_id": None, "pr_line_no": None, "budget_code": "B2",
     "amount": 300, "status": "cancelled"},
]
GRS = [
    {"gr_id": "GR1", "po_id": "PO1", "po_line_no": 1, "amount": 300, "reversal_of_gr_id": None},
    {"gr_id": "GR2", "po_id": "PO1", "po_line_no": 1, "amount": 300, "reversal_of_gr_id": None},
    {"gr_id": "GR3", "po_id": "PO1", "po_line_no": 1, "amount": -300, "reversal_of_gr_id": "GR2"},
    {"gr_id": "GR4", "po_id": "PO2", "po_line_no": 1, "amount": 800, "reversal_of_gr_id": None},
]
INVOICES = [
    {"invoice_id": "INV1", "po_id": "PO1", "po_line_no": 1, "amount": 250, "status": "posted",
     "gl_journal_id": "J1"},
    {"invoice_id": "INV2", "po_id": "PO1", "po_line_no": 1, "amount": 100, "status": "reversed",
     "gl_journal_id": "J2"},
    {"invoice_id": "INV3", "po_id": "PO2", "po_line_no": 1, "amount": 800, "status": "posted",
     "gl_journal_id": "J3"},
    {"invoice_id": "INV3", "po_id": "PO2", "po_line_no": 1, "amount": 800, "status": "posted",
     "gl_journal_id": "J3"},
    {"invoice_id": "INV4", "po_id": "PO3", "po_line_no": 1, "amount": 260, "status": "posted",
     "gl_journal_id": "J4"},
    {"invoice_id": "INV5", "po_id": None, "po_line_no": None, "amount": 100, "status": "posted",
     "gl_journal_id": "J5"},
]


def _kinds(res):
    return sorted(e["kind"] for e in res["exceptions"])


def test_fin04_partial_match_without_double_counting():
    res = match_commitments(PRS, POS, GRS, INVOICES)
    lines = {r["po_id"]: r for r in res["po_lines"]}

    po1 = lines["PO1"]
    assert po1["received"] == 300.0  # GR2 cancelled by its reversal GR3
    assert po1["invoiced"] == 250.0  # INV2 is reversed and does not count
    assert po1["open_commitment"] == 350.0
    assert po1["status"] == "partially_invoiced"
    assert po1["lineage"]["pr"]["pr_id"] == "PR1"
    assert [g["net"] for g in po1["lineage"]["gr"]] == [300.0, 0.0]
    assert [i["counted"] for i in po1["lineage"]["invoices"]] == [True, False]

    assert lines["PO2"]["invoiced"] == 800.0  # duplicate INV3 counted once
    assert lines["PO2"]["open_commitment"] == 0.0
    assert lines["PO3"]["flags"] == ["no_pr"]
    assert lines["PO4"]["open_commitment"] == 0.0  # cancelled PO contributes nothing

    prs = {p["pr_id"]: p for p in res["pr_lines"]}
    assert prs["PR1"]["open"] == 400.0  # 1000 - 600 converted into PO1
    assert prs["PR2"]["open"] == 0.0  # converted: the amount sits in PO2 only
    assert prs["PR3"]["open"] == 0.0  # cancelled

    b1 = res["by_budget_code"]["B1"]
    assert b1 == {"pr_open": 400.0, "po_open": 350.0, "invoiced": 1050.0, "received": 1100.0}

    # Every PO line: open commitment + invoiced (up to the PO) never exceeds the PO.
    for line in res["po_lines"]:
        assert line["open_commitment"] + min(line["invoiced"], line["po_amount"]) \
            <= line["po_amount"]

    # Booked actuals = the posted, matched invoices (GL). PR1 (1000) and PR2 (800) are
    # consumed exactly once across open PR, open PO and actuals: 400 + 350 + 1050 = 1800.
    pos = availability({"B1": 3000}, {}, {"B1": 1050}, res, True)
    b1_pos = pos["rows"][0]
    assert b1_pos["consumed"] == 1800.0
    assert b1_pos["available"] == 1200.0
    assert cents([b1_pos["open_pr_reserved"], b1_pos["open_po"], b1_pos["booked_actuals"]]) \
        == Decimal("1800")


def test_commitment_exceptions_over_invoiced_unmatched_received_not_invoiced():
    res = match_commitments(PRS, POS, GRS, INVOICES)
    by_kind = {}
    for e in res["exceptions"]:
        by_kind.setdefault(e["kind"], []).append(e)

    (over,) = by_kind["over_invoiced"]
    assert over["po_id"] == "PO3" and over["amount"] == 60.0
    po3 = next(r for r in res["po_lines"] if r["po_id"] == "PO3")
    assert po3["open_commitment"] == 0.0  # not negative
    assert po3["status"] == "over_invoiced"

    (unmatched,) = by_kind["unmatched_invoice"]
    assert unmatched["invoice_id"] == "INV5" and unmatched["amount"] == 100.0
    assert res["totals"]["unmatched_invoiced"] == 100.0
    assert "INV5" not in {i["invoice_id"] for r in res["po_lines"]
                          for i in r["lineage"]["invoices"]}

    (rni,) = by_kind["received_not_invoiced"]
    assert rni["po_id"] == "PO1" and rni["amount"] == 50.0
    assert _kinds(res) == ["duplicate_invoice", "over_invoiced", "received_not_invoiced",
                           "unmatched_invoice"]


def test_duplicate_invoice_flagged_once_and_counted_once():
    po = [{"po_id": "P", "po_line_no": "1", "budget_code": "B", "amount": 1000,
           "status": "open"}]
    inv = [{"invoice_id": "I1", "po_id": "P", "po_line_no": 1, "amount": 400,
            "status": "posted"}] * 3
    res = match_commitments([], po, [], inv)
    dups = [e for e in res["exceptions"] if e["kind"] == "duplicate_invoice"]
    assert len(dups) == 1
    assert res["po_lines"][0]["invoiced"] == 400.0
    assert res["po_lines"][0]["open_commitment"] == 600.0


def test_closed_po_releases_remainder_and_partial_pr_conversion():
    prs = [{"pr_id": "R", "pr_line_no": 1, "budget_code": "B", "amount": 500, "status": "open"}]
    pos = [{"po_id": "P", "po_line_no": 1, "pr_id": "R", "pr_line_no": 1, "budget_code": "B",
            "amount": 300, "status": "closed"}]
    inv = [{"invoice_id": "I", "po_id": "P", "po_line_no": 1, "amount": 120, "status": "posted"}]
    res = match_commitments(prs, pos, [], inv)
    line = res["po_lines"][0]
    assert line["open_commitment"] == 0.0 and line["released"] == 180.0
    assert res["by_budget_code"]["B"]["pr_open"] == 200.0


def test_line_numbers_match_whatever_type_the_warehouse_sends():
    # A nullable integer column can reach the engine as a float (1.0) or as text ("1.0"); it is the same PO line.
    prs = [{"pr_id": "R", "pr_line_no": "1.0", "budget_code": "B", "amount": 500, "status": "approved"}]
    pos = [{"po_id": "PO-4412", "po_line_no": 1, "pr_id": "R", "pr_line_no": 1.0, "budget_code": "B",
            "amount": 1000, "status": "open"}]
    grs = [{"gr_id": "G", "po_id": "PO-4412", "po_line_no": "1", "amount": 400, "reversal_of_gr_id": None}]
    inv = [{"invoice_id": "I1", "po_id": "PO-4412", "po_line_no": 1.0, "amount": 400, "status": "posted"},
           {"invoice_id": "I2", "po_id": "PO-4412", "po_line_no": "1.0", "amount": 100, "status": "posted"}]
    res = match_commitments(prs, pos, grs, inv)
    (line,) = res["po_lines"]
    assert line["po_line_no"] == "1"
    assert line["invoiced"] == 500.0 and line["received"] == 400.0 and line["open_commitment"] == 500.0
    assert res["totals"]["unmatched_invoiced"] == 0.0
    assert not [e for e in res["exceptions"] if e["kind"] in ("unmatched_invoice", "unmatched_gr", "pr_not_found")]
    assert "pr_not_found" not in line["flags"]


def test_match_commitments_rejects_missing_amount():
    with pytest.raises(BudgetEngineError) as err:
        match_commitments([], [{"po_id": "P", "po_line_no": 1, "budget_code": "B",
                                "amount": None, "status": "open"}], [], [])
    assert err.value.code == "MISSING_INPUT"


# --------------------------------------------------------------------------- variance bridge


def test_variance_bridge_volume_price_mix_residual_sum_exactly():
    detail = [
        {"key": "A", "actual_volume": 120, "actual_price": 11, "budget_volume": 100,
         "budget_price": 10},
        {"key": "B", "actual_volume": 40, "actual_price": 19, "budget_volume": 50,
         "budget_price": 20},
    ]
    res = variance_bridge(2100, 2000, detail)
    c = res["components"]
    assert res["total_variance"] == 100.0
    assert c == {"volume": 133.33, "price": 80.0, "mix": -133.33, "residual": 20.0}
    assert cents(c.values()) == Decimal("100")
    assert res["explained_actual"] == 2080.0 and res["explained_budget"] == 2000.0
    assert res["basis"] == "calculated_contribution"
    assert "ΣBV" in res["formulas"]["mix"]


def test_variance_bridge_awkward_prices_still_tie_out():
    detail = [
        {"key": "x", "actual_volume": 333.3, "actual_price": 1.237, "budget_volume": 310,
         "budget_price": 1.199},
        {"key": "y", "actual_volume": 77, "actual_price": 9.991, "budget_volume": 91.5,
         "budget_price": 10.07},
        {"key": "z", "actual_volume": 5, "actual_price": None, "budget_volume": 5,
         "budget_price": 2},
    ]
    res = variance_bridge(1203.17, 1299.99, detail)
    assert res["excluded_keys"] == ["z"]
    assert cents(res["components"].values()) == Decimal(str(res["total_variance"]))
    assert res["total_variance"] == -96.82


def test_variance_bridge_without_detail_returns_total_only():
    res = variance_bridge(950, 1000)
    assert res["total_variance"] == -50.0
    assert res["decomposed"] is False
    assert res["components"] is None
    assert "volume" in res["note"] and "price" in res["note"]


def test_variance_bridge_mixed_units_does_not_separate_mix():
    detail = [
        {"key": "oil", "unit": "bbl", "actual_volume": 10, "actual_price": 70,
         "budget_volume": 12, "budget_price": 65},
        {"key": "gas", "unit": "mmbtu", "actual_volume": 100, "actual_price": 3,
         "budget_volume": 90, "budget_price": 3.5},
    ]
    res = variance_bridge(1000, 1095, detail)
    c = res["components"]
    assert c["mix"] is None
    assert c["volume"] == (10 - 12) * 65 + (100 - 90) * 3.5
    assert cents([c["volume"], c["price"], c["residual"]]) == Decimal("-95")


# --------------------------------------------------------------------------- materiality


def test_materiality_needs_both_tests():
    material, reason = materiality(12000, 100000, 5, 10000)
    assert material is True and reason.startswith("material")
    assert materiality(-12000, 400000, 5, 10000)[0] is False  # below 5% of 400k
    assert materiality(9000, 100000, 5, 10000)[0] is False  # below the absolute floor
    material, reason = materiality(10000, 0, 5, 10000)
    assert material is True  # zero budget: the absolute test decides
    assert "10,000.00" in reason and "5%" in reason
    with pytest.raises(BudgetEngineError):
        materiality(1, 1, -1, 0)


# --------------------------------------------------------------------------- transfers


def _positions():
    return availability({"C1": 1000, "C2": 500}, {}, {"C1": 400, "C2": 450},
                        {"C1": {"pr_open": 100, "po_open": 200}}, True)


def test_transfer_refused_when_insufficient():
    pos = _positions()  # C1 available 300
    res = transfer_effect(pos, "C1", "C2", 300.01)
    assert res["ok"] is False and res["error"] == "INSUFFICIENT_AVAILABLE"
    assert res["source"]["after"] is None
    assert res["source"]["before"]["available"] == 300.0


def test_transfer_before_after_and_invalid_amounts():
    pos = _positions()
    res = transfer_effect(pos, "C1", "C2", 250)
    assert res["ok"] is True
    assert res["source"]["after"]["available"] == 50.0
    assert res["source"]["after"]["approved_transfers"] == -250.0
    assert res["dest"]["before"]["available"] == 50.0
    assert res["dest"]["after"]["available"] == 300.0
    assert res["dest"]["after"]["status"] == "ok"
    assert res["source"]["after"]["status"] == "near_exhausted"
    for bad in (0, -5, None, "1.005"):
        assert transfer_effect(pos, "C1", "C2", bad)["error"] == "INVALID_AMOUNT"
    assert transfer_effect(pos, "C1", "C1", 10)["error"] == "SAME_CODE"
    assert transfer_effect(pos, "C1", "C9", 10)["error"] == "NOT_FOUND"


# --------------------------------------------------------------------------- top exceptions


def test_top_exceptions_sorted_by_absolute_amount():
    res = availability(
        {"A": 1000, "B": 100, "C": 10000, "D": 500, "E": 100},
        {}, {"A": 1300, "B": 95, "C": 100, "D": 300, "E": 150}, {}, True,
        elapsed_share=0.5,
    )
    top = top_exceptions(res, n=3)
    assert [(t["budget_code"], t["status"]) for t in top] == [
        ("C", "underused"), ("A", "overspent"), ("E", "overspent")]
    assert [t["exception_amount"] for t in top] == [9900.0, 300.0, 50.0]
    assert all(t["status"] != "ok" for t in top_exceptions(res["rows"], n=10))
