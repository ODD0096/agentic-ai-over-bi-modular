"""Spec 1.3: every chat answer is checked strictly, units come from the metric or the column, and an answer built
from a registered metric carries a label bound to its figure (D3, D4, D5)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from types import SimpleNamespace

import psycopg
import pytest

from auto_ontology.retrieval.text_to_sql import answer_from_rows as afr
from auto_ontology.server.chat import answer_check

# --------------------------------------------------------------------------- units (D5)


@pytest.mark.parametrize(
    "column, value, written",
    [
        ("amount_local", 1_250_000, "1.25M"),  # a local currency: no symbol is invented
        ("credit_limit_aed", 5_000_000, "AED 5.00M"),
        ("invoices", 17, "17"),  # the 9 Nov "$17.00": a count of invoices
        ("invoice_count", 17, "17"),
        ("number_of_invoices", 17, "17"),
        ("total_amount_usd", 182_265_761.42, "$182.3M"),
        (
            "total_ecl",
            182_265_761.42,
            "182.3M",
        ),  # money by its name, but no currency known: no $
        (
            "stage2_share_change",
            0.008,
            "+0.8 pp",
        ),  # a change of a share is in percentage points
        ("coverage_pp", -0.4, "-0.4 pp"),
        ("oil_bbl", 42524.1, "42,524"),
    ],
)
def test_units_from_the_column(column: str, value: float, written: str) -> None:
    assert afr.fmt(column, value) == written
    assert "$" not in afr.fmt("amount_local", 1_250_000) + afr.fmt(
        "credit_limit_aed", 5_000_000
    )


def test_a_registered_metric_gives_its_unit_and_currency() -> None:
    measures = [
        {
            "measure": "ecl",
            "name": "ECL",
            "version": 1,
            "table": "public.ecl_snapshot",
            "value_column": "ecl_amount",
            "aggregation": "SUM",
            "unit": "currency",
            "currency": "USD",
        },
        {
            "measure": "ecl_accounts",
            "name": "Accounts",
            "version": 1,
            "table": "public.ecl_snapshot",
            "value_column": "*",
            "aggregation": "COUNT",
            "unit": "count",
        },
    ]
    sql = (
        "select snapshot_date, sum(s.ecl_amount) as total_ecl, count(*) as how_many, sum(s.outstanding_balance) as os "
        "from public.ecl_snapshot s group by 1"
    )
    mets = afr.column_metrics(sql, measures)
    assert (
        mets["total_ecl"]["measure"] == "ecl"
        and mets["how_many"]["measure"] == "ecl_accounts"
    )
    assert "os" not in mets  # a column of the table that is no registered metric
    # another table's column of the same name is not the metric
    assert not afr.column_metrics(
        "select sum(ecl_amount) as e from public.budget_ecl", measures
    )


# --------------------------------------------------------------------------- the strict check in the answer (D4)

ROWS = [
    {
        "revenue_usd": 12_350_000,
        "revenue_change_pct": 0.103,
        "margin_pct": 4.2,
        "accounts": 1_234_567,
    }
]


def _answer(text: str):  # noqa: ANN202
    calls = []

    def invoke(llm, messages, schema):  # noqa: ANN001, ANN202
        calls.append(messages)
        return SimpleNamespace(text=text)

    return afr.write_answer(
        None, "How did revenue do?", ROWS, invoke, tenant_id=""
    ), calls


@pytest.mark.parametrize(
    "wrong",
    [
        "Revenue fell 10.3%.",  # direction (it rose)
        "Margin was $4.2M.",  # unit (it is a percentage)
        "Revenue was $12.35B.",  # scale
        "There are 1,234,999 accounts.",  # digits
    ],
)
def test_the_four_wrong_examples_are_refused(wrong: str) -> None:
    text, calls = _answer(wrong)
    assert text is None  # the caller keeps its own description, never the wrong figure
    assert len(calls) == 2  # asked once more, naming the figure


def test_a_wrong_sentence_is_removed_and_the_rest_kept() -> None:
    text, _ = _answer("Revenue was $12.35M, up 10.3%. Margin was $4.2M.")
    assert text == "Revenue was $12.35M, up 10.3%."


def test_a_right_answer_passes_unchanged() -> None:
    text, calls = _answer(
        "Revenue was $12.35M, up 10.3%; the margin was 4.2% across 1,234,567 accounts."
    )
    assert text and len(calls) == 1


def test_numbers_of_the_question_are_not_evidence() -> None:
    """The old check waved through any number of the question; now only its dates and periods count."""
    ev = afr.evidence(
        [{"revenue_usd": 5_000_000}],
        {"revenue_usd": afr.Unit("money", "USD")},
        "Is revenue above $7M in October 2026?",
    )
    from auto_ontology.server import grounding

    assert grounding.ungrounded("Revenue was $7M.", ev) == ["$7M"]
    assert grounding.ungrounded("Revenue was $5M in October 2026.", ev) == []


def test_the_label_block_is_stripped_and_attached() -> None:
    text = answer_check.attach(
        "Revenue was $1.23M.", {"state": "checked", "figures": [], "unchecked": []}
    )
    assert (
        "```answer-check" in text and answer_check.strip(text) == "Revenue was $1.23M."
    )
    assert answer_check.attach("x", None) == "x"


# --------------------------------------------------------------------------- the label (D3)


@dataclass(frozen=True)
class Org:
    tenant_id: str
    catalog_database: str
    display_name: str

    def databases(self) -> list[str]:
        return [self.catalog_database]


@pytest.fixture
def pg_dsn() -> str:
    from auto_ontology.harness.tests.conftest import _dsn

    dsn = _dsn()
    if dsn is None:
        pytest.skip("postgres not reachable")
    return dsn


@pytest.fixture
def warehouse(pg_dsn: str, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    """A throw-away table shaped like the energy company's revenue allocation, in its own schema; the gateway's
    data.sql_read reads it through a pool of this test (the tenant warehouse seam)."""
    from psycopg_pool import ConnectionPool

    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.measures import MeasureDefinition

    schema = f"p1_label_{uuid.uuid4().hex[:8]}"
    table = f"{schema}.revenue_allocation_monthly"
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            f"CREATE SCHEMA {schema}; CREATE TABLE {table} (revenue_month date, field_id text, "
            "allocated_revenue_usd numeric(14,2))"
        )
        c.execute(
            f"INSERT INTO {table} VALUES ('2026-10-01', 'F1', 1000000.00), ('2026-10-01', 'F2', 234567.00), "
            "('2026-09-01', 'F1', 900000.00)"
        )
    pool = ConnectionPool(
        pg_dsn, kwargs={"autocommit": True}, min_size=1, max_size=2, open=True
    )
    org = Org("p1_label_org", "p1_label_wh", "Label Test Energy")
    definition = MeasureDefinition(
        measure="revenue",
        database=org.catalog_database,
        table=table,
        value_column="allocated_revenue_usd",
        aggregation="SUM",
        unit="currency",
        currency="USD",
        period_columns=("revenue_month",),
        period_dates={"revenue_month": "month_start"},
        entity=org.display_name,
        source="a throw-away table for the label test",
    )
    monkeypatch.setattr(caps, "pool_for", lambda db: pool)
    monkeypatch.setattr(caps, "data_version", lambda db: "v1")
    monkeypatch.setattr(
        caps, "measure_lookup", lambda ctx, m: definition if m == "revenue" else None
    )
    monkeypatch.setattr(caps, "verification_recorder", None)
    measures = [
        {
            "measure": "revenue",
            "name": "Revenue",
            "version": 3,
            "table": table,
            "value_column": "allocated_revenue_usd",
            "aggregation": "SUM",
            "unit": "currency",
            "currency": "USD",
            "period_columns": ["revenue_month"],
            "period_dates": {"revenue_month": "month_start"},
        }
    ]
    try:
        yield org, table, measures, pg_dsn
    finally:
        pool.close()
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            c.execute(f"DROP SCHEMA {schema} CASCADE")


def _label(
    org: Org, table: str, measures: list, answer: str, rows: list
) -> dict | None:  # noqa: ANN001
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.tests.helpers import ctx

    gw = caps.register_all(Gateway())
    turn = gw.open_turn(
        ctx(org, "u-label"), message="What was revenue in October 2026?"
    )  # type: ignore[arg-type]
    assert turn.invocation.data_question
    sql = (
        f"select revenue_month, sum(allocated_revenue_usd) as revenue from {table} "
        "where revenue_month = '2026-10-01' group by revenue_month"
    )
    return answer_check.build(
        tenant=org,
        gw=gw,
        turn=turn,
        question="What was revenue in October 2026?",
        answer=answer,
        sql=sql,
        rows=rows,
        measures=measures,
    )


def test_a_registered_metric_answer_is_labelled_checked_and_loses_it_when_the_figure_changes(
    warehouse,
) -> None:  # noqa: ANN001
    org, table, measures, dsn = warehouse
    rows = [{"revenue_month": "2026-10-01", "revenue": 1234567.00}]
    label = _label(org, table, measures, "Revenue was $1.23M in October 2026.", rows)
    assert label and label["state"] == "checked" and label["unchecked"] == []
    fig = label["figures"][0]
    assert (
        fig["text"],
        fig["metric"],
        fig["version"],
        fig["source_table"],
        fig["period"],
    ) == ("$1.23M", "revenue", 3, table, "2026-10")
    # the stored figure changes: the answer's figure is no longer the data's, and the label is gone
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute(
            f"UPDATE {table} SET allocated_revenue_usd = 2000000.00 WHERE field_id = 'F1' "
            "AND revenue_month = '2026-10-01'"
        )
    assert (
        _label(org, table, measures, "Revenue was $1.23M in October 2026.", rows)
        is None
    )


def test_partly_checked_names_the_figures(warehouse) -> None:  # noqa: ANN001
    org, table, measures, _ = warehouse
    rows = [{"revenue_month": "2026-10-01", "revenue": 1234567.00, "margin_pct": 4.2}]
    label = _label(
        org,
        table,
        measures,
        "Revenue was $1.23M in October 2026, with a margin of 4.2%.",
        rows,
    )
    assert label and label["state"] == "partly"
    assert [f["text"] for f in label["figures"]] == ["$1.23M"] and label[
        "unchecked"
    ] == ["4.2%"]


def test_a_figure_with_the_wrong_currency_or_period_is_not_checked(warehouse) -> None:  # noqa: ANN001
    org, table, measures, _ = warehouse
    rows = [{"revenue_month": "2026-10-01", "revenue": 1234567.00}]
    assert (
        _label(org, table, measures, "Revenue was AED 1.23M in October 2026.", rows)
        is None
    )
    assert (
        _label(org, table, measures, "Revenue was 1.23M in October 2026.", rows) is None
    )
    # no month in the row or the query: nothing to check the figure for
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.tests.helpers import ctx

    gw = caps.register_all(Gateway())
    turn = gw.open_turn(ctx(org, "u-label"), message="What was revenue in total?")  # type: ignore[arg-type]
    assert (
        answer_check.build(
            tenant=org,
            gw=gw,
            turn=turn,
            question="What was revenue in total?",
            answer="Revenue was $2.13M.",
            sql=f"select sum(allocated_revenue_usd) as revenue from {table}",
            rows=[{"revenue": 2134567.0}],
            measures=measures,
        )
        is None
    )
