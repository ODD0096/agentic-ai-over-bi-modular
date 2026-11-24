"""A count is written as a number, never as money, whatever is counted (12 Nov 2026).

The bug: "How many invoices per month in 2026?" answered "$17.00 in Jan", because any column with "invoice" in its
name was money."""

from __future__ import annotations

import pytest

from auto_ontology.retrieval.text_to_sql.answer_from_rows import facts, fmt


@pytest.mark.parametrize(
    "column",
    ["invoice_count", "invoices", "invoices_per_month", "number_of_invoices", "n_invoices", "num_invoices",
     "invoice_cnt", "total_invoices", "loss_count", "exposure_count", "cost_centre_count"],
)
def test_a_count_is_not_money(column: str) -> None:
    assert fmt(column, 17) == "17"
    assert fmt(column, 1200) == "1,200"


@pytest.mark.parametrize(
    ("column", "value", "text"),
    [
        # money stays money; its currency is the one the column names, never assumed (spec 1.3, D5)
        ("invoiced_usd", 182_300_000, "$182.3M"),
        ("invoices_usd", 17, "$17.00"),
        ("discount_usd", 12, "$12.00"),
        ("invoice_amount", 17, "17.00"),
        ("invoice_total", 2500, "2.50K"),
        ("avg_invoice", 950.5, "950.50"),
        ("stage_2_exposure", 1500, "1.50K"),
        ("accounts_balance", 40, "40.00"),
    ],
)
def test_money_stays_money(column: str, value: float, text: str) -> None:
    assert fmt(column, value) == text


def test_a_registered_metric_gives_money_its_currency() -> None:
    """A column that is a registered metric's sum takes the metric's currency: invoice_amount summed from the
    authoritative column is US dollars."""
    from auto_ontology.retrieval.text_to_sql.answer_from_rows import column_units

    measures = [{"measure": "invoiced_amount", "name": "Invoiced amount", "version": 1,
                 "table": "erp_finance.commercial_invoice", "value_column": "amount_usd", "aggregation": "SUM",
                 "unit": "currency", "currency": "USD"}]
    units = column_units("select sum(amount_usd) as invoice_amount, count(*) as invoice_count "
                         "from erp_finance.commercial_invoice", ["invoice_amount", "invoice_count"],
                         measures=measures)
    assert fmt("invoice_amount", 17, unit=units["invoice_amount"]) == "$17.00"
    assert fmt("invoice_count", 17, unit=units["invoice_count"]) == "17"


def test_the_invoice_answer_reads_as_counts() -> None:
    rows = [{"month": "2026-01-01", "invoice_count": 17}, {"month": "2026-02-01", "invoice_count": 16}]
    text = facts(rows)
    assert "17" in text and "16" in text
    assert "$" not in text
