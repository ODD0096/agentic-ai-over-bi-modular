"""The Chief of Staff's figures checked in code against what its run read (review, 19 Nov 2026)."""

from __future__ import annotations

from auto_ontology.harness.sidekick import figure_check

READ = [
    {"columns": ["period_month", "ebitda_usd_m"], "row_count": 2,
     "rows": [{"period_month": "2026-01-01", "ebitda_usd_m": 1503.9},
              {"period_month": "2026-10-01", "ebitda_usd_m": 1482.4}]},
    {"forecast": {"run": 35, "lines": [{"period": "2026-11", "ebitda_usd_m": 1461.0}]}},
]


def test_figures_read_in_the_run_are_found_and_an_invented_one_is_not() -> None:
    out = figure_check.check(
        "Group EBITDA was 1,504 USD m in January 2026 and 1,482 USD m in October 2026. "
        "The approved forecast is 1,461 USD m for November. March was 1,650 USD m.",
        READ,
    )
    assert out is not None and out["figures"] >= 4
    assert any("1,650" in f for f in out["not_found"])
    assert not any(x in f for f in out["not_found"] for x in ("1,504", "1,482", "1,461"))


def test_charts_are_not_checked_and_an_answer_without_figures_has_no_label() -> None:
    assert figure_check.check("No figures here, only a plan.", READ) is None
    out = figure_check.check("EBITDA was 1,504 USD m.\n```chart\n{\"data\": [{\"v\": 999999}]}\n```", READ)
    assert out == {"figures": 1, "not_found": [], "derived": [], "read": 2}


def test_the_persons_own_figure_may_be_repeated() -> None:
    out = figure_check.check("With Brent 10% lower, EBITDA is 1,504 USD m.", READ, question="What if Brent falls 10%?")
    assert out is not None and out["not_found"] == []



def test_a_worked_out_difference_or_share_is_derived_not_missing() -> None:
    """Owner, 20 Nov 2026: arithmetic on figures read is no reason to send the answer back."""
    read = [{"rows": [{"period_month": "2026-05-01", "ebitda_usd_m": 1538.0, "budget_usd_m": 1471.0}]}]
    out = figure_check.check("May was 1,538 USD m against a budget of 1,471 USD m: +67 USD m (4.6%) favourable. "
                             "June was 1,612 USD m.", read)
    assert out is not None
    assert any("67" in d for d in out["derived"]) and any("4.6%" in d for d in out["derived"])
    assert any("1,612" in n for n in out["not_found"])
    assert not any("67" in n or "4.6" in n for n in out["not_found"])


def test_a_total_of_rows_read_is_read_not_missing() -> None:
    """Budgeting scan, 20 Nov 2026: totals of more than two rows were reported as not found."""
    months = [{"entity_id": e, "fiscal_period": f"2026-{m:02d}-01", "actual_usd_m": a}
              for e, base in (("up", 38.34), ("dn", 4.0)) for m, a in ((m, base) for m in range(1, 11))]
    requests = [{"request_id": i, "request_status": s, "amount_usd_m": a}
                for i, s, a in (("CT-2291", "Pending", 18.0), ("RV-0207", "Pending", 12.0), ("CT-0314", "Pending", 6.0),
                                ("TR-1051", "Pending", 2.2), ("TR-1042", "Approved", 4.5))]
    out = figure_check.check("Upstream spent 383.4 USD m year to date and the group 423.4 USD m. "
                             "The pending requests total 38.2 USD m.", [{"rows": months}, {"rows": requests}])
    assert out is not None and out["not_found"] == []


def test_the_persons_scaled_figure_matches_the_same_amount_in_millions() -> None:
    """Budgeting scan B11: "4 million USD" in the question is "4 USD m" in the answer."""
    out = figure_check.check("A contingency draw of 4 USD m goes to the FP&A Manager.", READ,
                             question="Who approves a contingency draw of 4 million USD?")
    assert out is not None and out["not_found"] == []
