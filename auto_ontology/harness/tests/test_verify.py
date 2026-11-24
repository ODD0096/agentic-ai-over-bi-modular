"""Finance Verification Gate (spec P3; H-06..H-10, R-10) on real Postgres through the real gateway and data.sql_read.

Fixture P&L (AED, entity ENERGY_CO, 2026-01..06) — every expected figure below is computed by hand from these rows
and, separately, by an independent SQL query in ``test_fixture_figures_are_independent``:

    month    revenue    cogs     opex    ebitda
    2026-01  1000000   600000   200000   200000
    2026-02  1100000   650000   200000   250000
    2026-03  1050000   640000   200000   210000
    2026-04   980000   600000   200000   180000
    2026-05  1200000   700000   200000   300000
    2026-06  1150000   690000   200000   260000

    Q1 revenue 3 150 000 · Q1 EBITDA 660 000 · Q1 EBITDA margin 660 000 / 3 150 000 = 20.952 % → 20.95
    Q2 revenue 3 330 000 · Q2 EBITDA 740 000 · Q2 EBITDA margin 22.222 % → 22.22
    revenue Q2 vs Q1: +180 000 = +5.714 % → 5.71 · Jan gross profit 1 000 000 − 600 000 = 400 000
    COGS Q1 1 890 000 · Q2 1 990 000 · change +5.291 % → 5.29

ENERGY_UK (GBP) has revenue 500 000 in each of 2026-01..03 (wrong-entity / mixed-currency cases).

Authority (semantic layer): the test registry names ``pl.amount`` (SUM; month or quarter column as period) as where
revenue, COGS, opex and EBITDA are authoritative. Quarterly figures are SUMs over ``pl`` grouped by ``quarter``.
``pl_quarter`` (a summary table of the same shape), ``pl_ledger`` (Q1 revenue 3 160 000: a late journal) and
``pl_budget`` (created in its test) are shaped exactly like ``pl`` and are *not* authoritative: a claim read from
them is refused, however well it recomputes.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

import psycopg
import pytest

from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.measures import MeasureDefinition
from auto_ontology.harness.tests.helpers import ENERGY, chat_ctx
from auto_ontology.harness.verify import (
    FigureClaim,
    LabelError,
    assert_label,
    period_months,
    verify,
)

PL = {
    "2026-01": (1_000_000, 600_000, 200_000, 200_000),
    "2026-02": (1_100_000, 650_000, 200_000, 250_000),
    "2026-03": (1_050_000, 640_000, 200_000, 210_000),
    "2026-04": (980_000, 600_000, 200_000, 180_000),
    "2026-05": (1_200_000, 700_000, 200_000, 300_000),
    "2026-06": (1_150_000, 690_000, 200_000, 260_000),
}
MEASURES = ("revenue", "cogs", "opex", "ebitda")


def _quarter(period: str) -> str:
    return f"{period[:4]}-Q{(int(period[5:7]) - 1) // 3 + 1}"


SCOPE = {
    "entity": "entity",
    "period": "period",
    "currency": "currency",
    "measure": "measure",
}
QSCOPE = SCOPE | {
    "period": "quarter"
}  # quarterly figures: SUM over pl grouped by quarter


def definitions(schema: str, table: str = "pl") -> dict[str, MeasureDefinition]:
    """The test tenant's semantic layer: where each P&L measure is authoritative."""
    return {
        m: MeasureDefinition(
            measure=m,
            database=ENERGY.catalog_database,
            table=f"{schema}.{table}",
            value_column="amount",
            aggregation="SUM",
            unit="currency",
            currency_column="currency",
            entity_column="entity",
            period_columns=("period", "quarter"),
            measure_column="measure",
            measure_member=m,
            source="test fixture: the monthly P&L table is the book of record",
        )
        for m in MEASURES
    }


@pytest.fixture
def finance(pg_dsn: str, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    from psycopg_pool import ConnectionPool

    schema = f"harness_fin_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"CREATE SCHEMA {schema}; "
            f"CREATE TABLE {schema}.pl (entity text, period text, quarter text, currency text, measure text, "
            f"amount numeric(14,2)); "
            f"CREATE TABLE {schema}.pl_ledger (entity text, period text, currency text, measure text, amount numeric(14,2))"
        )
        with conn.cursor() as cur:
            for period, vals in PL.items():
                for m, v in zip(MEASURES, vals):
                    cur.execute(
                        f"INSERT INTO {schema}.pl (entity, period, quarter, currency, measure, amount) "
                        "VALUES ('ENERGY_CO', %s, %s, 'AED', %s, %s)",
                        (period, _quarter(period), m, v),
                    )
            for period in ("2026-01", "2026-02", "2026-03"):
                cur.execute(
                    f"INSERT INTO {schema}.pl (entity, period, quarter, currency, measure, amount) "
                    "VALUES ('ENERGY_UK', %s, '2026-Q1', 'GBP', 'revenue', 500000)",
                    (period,),
                )
            # one COGS line booked in USD (mixed-currency case)
            cur.execute(
                f"INSERT INTO {schema}.pl (entity, period, quarter, currency, measure, amount) "
                "VALUES ('ENERGY_CO', '2026-01', '2026-Q1', 'USD', 'cogs', 150000)"
            )
            cur.execute(
                f"INSERT INTO {schema}.pl_ledger VALUES ('ENERGY_CO', '2026-Q1', 'AED', 'revenue', 3160000)"
            )
            # quarterly totals as a base table (computed here from PL, in Python)
            cur.execute(
                f"CREATE TABLE {schema}.pl_quarter (entity text, period text, currency text, measure text, "
                f"amount numeric(14,2))"
            )
            for qtr, months in (
                ("2026-Q1", ("2026-01", "2026-02", "2026-03")),
                ("2026-Q2", ("2026-04", "2026-05", "2026-06")),
            ):
                for k, m in enumerate(MEASURES):
                    cur.execute(
                        f"INSERT INTO {schema}.pl_quarter VALUES ('ENERGY_CO', %s, 'AED', %s, %s)",
                        (qtr, m, sum(PL[mo][k] for mo in months)),
                    )
            cur.execute(
                f"INSERT INTO {schema}.pl_quarter VALUES ('ENERGY_CO', '2026-Q1', 'USD', 'cogs', 150000)"
            )
            # a view that relabels six months as "Q1" (provenance must not trust views)
            cur.execute(
                f"CREATE VIEW {schema}.pl_q AS SELECT entity, '2026-Q1'::text AS period, currency, measure, "
                f"sum(amount) AS amount FROM {schema}.pl GROUP BY entity, currency, measure"
            )
    pool = ConnectionPool(
        pg_dsn, kwargs={"autocommit": True}, min_size=1, max_size=2, open=True
    )
    monkeypatch.setattr(caps, "pool_for", lambda db: pool)
    monkeypatch.setattr(caps, "verification_recorder", None)
    defs = definitions(schema)
    monkeypatch.setattr(caps, "measure_lookup", lambda ctx, m: defs.get(m))
    version = {"v": "2026-11-09 08:00"}
    monkeypatch.setattr(caps, "data_version", lambda db: version["v"])
    try:
        yield schema, version
    finally:
        pool.close()
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


@dataclass
class Run:
    gw: Gateway
    ctx: object
    schema: str

    def sql(self, sql: str) -> tuple[str, list[dict]]:
        r = self.gw.invoke(
            self.ctx, "data.sql_read", {"sql": sql.format(s=self.schema)}
        )
        assert r.status == "completed", r.error
        return r.execution_id, r.output["rows"]

    def monthly(self, entity: str = "ENERGY_CO") -> tuple[str, list[dict]]:
        return self.sql(
            "select entity, period, currency, measure, amount from {s}.pl "
            f"where entity = '{entity}' order by measure, period"
        )

    def quarterly(self) -> tuple[str, list[dict]]:
        """Quarterly figures from the authoritative table (claims on them use ``QSCOPE``)."""
        return self.sql(
            "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure order by measure, quarter"
        )

    def summary(self) -> tuple[str, list[dict]]:
        """The same quarterly figures from ``pl_quarter``: a summary table, not authoritative."""
        return self.sql(
            "select entity, period, currency, measure, amount from {s}.pl_quarter "
            "where entity = 'ENERGY_CO' order by measure, period"
        )

    def late_journal(self, pg_dsn: str) -> None:
        """A late journal lands in the book of record: Q1 revenue becomes 3 160 000."""
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(
                f"INSERT INTO {self.schema}.pl VALUES "
                "('ENERGY_CO', '2026-03', '2026-Q1', 'AED', 'revenue', 10000)"
            )

    def verify(self, *claims: dict, **kw):  # noqa: ANN003, ANN201
        kw.setdefault("measures", caps.measure_lookup)
        return verify(
            self.ctx,
            self.gw.evidence.for_ctx(self.ctx),
            [FigureClaim(**c) for c in claims],
            **kw,
        )


def _run(schema: str) -> Run:
    gw = caps.register_all(Gateway())
    return Run(
        gw,
        chat_ctx(gw, ENERGY, message="what was EBITDA margin per quarter in 2026"),
        schema,
    )


def cell(
    ex: str,
    rows: list[dict],
    measure: str,
    period: str,
    entity: str = "ENERGY_CO",
    currency: str | None = None,
) -> dict:
    currency = currency or ("GBP" if entity == "ENERGY_UK" else "AED")
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r.get("period", r.get("quarter")), r["entity"], r["currency"])
        == (measure, period, entity, currency)
    )
    return {"execution_id": ex, "row": i, "column": "amount"}


def claim(cid: str, measure: str, value: str, operands: list[dict], **kw) -> dict:  # noqa: ANN003
    base = {
        "claim_id": cid,
        "measure": measure,
        "value": value,
        "unit": "currency",
        "currency": "AED",
        "entity": "ENERGY_CO",
        "operands": operands,
        "scope_columns": SCOPE,
    }
    return base | kw


def _status(res, cid: str) -> str:  # noqa: ANN001
    return next(c for c in res.claims if c.claim_id == cid).status


def _failed_checks(res, cid: str) -> set[str]:  # noqa: ANN001
    c = next(c for c in res.claims if c.claim_id == cid)
    return {k.name for k in c.checks if k.status in ("fail", "conflict")}


# --------------------------------------------------------------------------- independent expected figures


def test_fixture_figures_are_independent(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """The hand-computed figures in the module docstring, recomputed by a different query than any claim uses."""
    schema, _ = finance
    with psycopg.connect(pg_dsn) as conn:
        q = conn.execute(
            f"select sum(amount) filter (where measure='revenue' and period<='2026-03'), "
            f"sum(amount) filter (where measure='ebitda' and period<='2026-03'), "
            f"sum(amount) filter (where measure='revenue' and period>'2026-03'), "
            f"sum(amount) filter (where measure='ebitda' and period>'2026-03') "
            f"from {schema}.pl where entity='ENERGY_CO'"
        ).fetchone()
    assert q == (
        Decimal(3_150_000),
        Decimal(660_000),
        Decimal(3_330_000),
        Decimal(740_000),
    )
    assert round(q[1] / q[0] * 100, 2) == Decimal("20.95")
    assert round(q[3] / q[2] * 100, 2) == Decimal("22.22")
    assert round((q[2] - q[0]) / q[0] * 100, 2) == Decimal("5.71")


# --------------------------------------------------------------------------- verified journey (H-06)


def test_verified_journey(finance) -> None:  # noqa: ANN001
    schema, _ = finance
    run = _run(schema)
    mx, m = run.monthly()
    qx, q = run.quarterly()
    res = run.verify(
        claim(
            "mar-rev",
            "revenue",
            "1050000",
            [cell(mx, m, "revenue", "2026-03")],
            period="2026-03",
        ),
        claim(
            "q1-rev",
            "revenue",
            "3.15",
            [cell(mx, m, "revenue", p) for p in ("2026-01", "2026-02", "2026-03")],
            op="sum",
            period="2026-Q1",
            scale=1_000_000,
            decimals=2,
        ),
        claim(
            "q1-margin",
            "ebitda_margin",
            "20.95",
            [cell(qx, q, "ebitda", "2026-Q1"), cell(qx, q, "revenue", "2026-Q1")],
            op="ratio",
            unit="percent",
            currency=None,
            decimals=2,
            period="2026-Q1",
            scope_columns=QSCOPE,
        ),
        claim(
            "rev-growth",
            "revenue_change_pct",
            "5.71",
            [cell(qx, q, "revenue", "2026-Q2"), cell(qx, q, "revenue", "2026-Q1")],
            op="change_pct",
            unit="percent",
            currency=None,
            decimals=2,
            period="2026-Q2",
            compare_period="2026-Q1",
            scope_columns=QSCOPE,
        ),
        claim(
            "jan-gp",
            "gross_profit",
            "400000",
            [cell(mx, m, "revenue", "2026-01"), cell(mx, m, "cogs", "2026-01")],
            op="difference",
            period="2026-01",
        ),
    )
    assert {c.claim_id: c.status for c in res.claims} == dict.fromkeys(
        ("mar-rev", "q1-rev", "q1-margin", "rev-growth", "jan-gp"), "verified"
    ), [
        (c.claim_id, [(k.name, k.status, k.reason) for k in c.checks])
        for c in res.claims
    ]
    assert res.state == "verified" and res.publishable_as_verified
    assert (
        next(c for c in res.claims if c.claim_id == "q1-margin").recomputed == "20.95"
    )
    assert_label(res, "verified")


# --------------------------------------------------------------------------- negative examples (H-06..H-10)


def test_plausible_but_wrong_figure_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            "3.18",  # off by ~1 %: plausible, wrong
            [cell(mx, m, "revenue", p) for p in ("2026-01", "2026-02", "2026-03")],
            op="sum",
            period="2026-Q1",
            scale=1_000_000,
            decimals=2,
        )
    )
    assert res.state == "rejected" and _failed_checks(res, "q1-rev") == {"grounding"}
    with pytest.raises(LabelError):
        assert_label(res, "verified")


def test_scale_error_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            "3.15",
            [cell(mx, m, "revenue", p) for p in ("2026-01", "2026-02", "2026-03")],
            op="sum",
            period="2026-Q1",
            scale=1000,  # "AED 3.15k": thousands instead of millions
            decimals=2,
        )
    )
    assert res.state == "rejected" and "grounding" in _failed_checks(res, "q1-rev")


def test_wrong_period_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    shifted = claim(
        "q1-rev",
        "revenue",
        "3330000",  # Feb + Mar + Apr = 1 100 000 + 1 050 000 + 980 000 = 3 130 000 … stated as Q1
        [cell(mx, m, "revenue", p) for p in ("2026-02", "2026-03", "2026-04")],
        op="sum",
        period="2026-Q1",
    )
    shifted["value"] = "3130000"  # the arithmetic is right, the period is not
    partial = claim(
        "q1-rev-2m",
        "revenue",
        "2100000",  # Jan + Feb only, stated as Q1
        [cell(mx, m, "revenue", p) for p in ("2026-01", "2026-02")],
        op="sum",
        period="2026-Q1",
    )
    res = run.verify(shifted)
    assert _failed_checks(res, "q1-rev") == {"period"} and res.state == "rejected"
    res2 = run.verify(partial)
    assert _failed_checks(res2, "q1-rev-2m") == {"period"} and res2.state == "rejected"
    both = run.verify(
        shifted, partial
    )  # and two Q1 revenue figures that disagree also conflict with each other
    assert {"period", "consistency"} <= _failed_checks(both, "q1-rev")


def test_wrong_entity_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    ux, u = run.monthly("ENERGY_UK")
    res = run.verify(
        claim(
            "jan-rev",
            "revenue",
            "500000",
            [cell(ux, u, "revenue", "2026-01", "ENERGY_UK")],
            period="2026-01",
            currency="GBP",
        )
    )
    assert _failed_checks(res, "jan-rev") == {"entity"} and res.state == "rejected"


def test_mixed_currencies_are_rejected(finance) -> None:  # noqa: ANN001
    """One entity, one month, one KPI — only the currency is wrong (a COGS line booked in USD)."""
    run = _run(finance[0])
    mx, m = run.monthly()
    res = run.verify(
        claim(
            "jan-gp",
            "gross_profit",
            "850000",  # 1 000 000 AED revenue − 150 000 USD cogs, as if one currency
            [
                cell(mx, m, "revenue", "2026-01"),
                cell(mx, m, "cogs", "2026-01", currency="USD"),
            ],
            op="difference",
            period="2026-01",
        )
    )
    assert _failed_checks(res, "jan-gp") == {"currency"} and res.state == "rejected"
    # the currency check also applies when the figure is not stated as a currency
    res2 = run.verify(
        claim(
            "jan-lines",
            "cogs",
            "750000",
            [
                cell(mx, m, "cogs", "2026-01"),
                cell(mx, m, "cogs", "2026-01", currency="USD"),
            ],
            op="sum",
            unit="count",
            currency=None,
            period="2026-01",
        )
    )
    assert "currency" in _failed_checks(res2, "jan-lines")


def test_missing_evidence_is_not_verified(finance) -> None:  # noqa: ANN001
    """An id this run never produced (made up, expired, another process) cannot verify anything."""
    run = _run(finance[0])
    res = run.verify(
        claim(
            "ghost",
            "revenue",
            "1050000",
            [{"execution_id": "0" * 32, "row": 0, "column": "amount"}],
            period="2026-03",
        )
    )
    assert _status(res, "ghost") == "unverified" and res.state == "unverified"
    assert not res.publishable_as_verified


def test_evidence_of_another_run_or_user_does_not_count(finance) -> None:  # noqa: ANN001
    schema, _ = finance
    gw = caps.register_all(Gateway())
    alice = chat_ctx(gw, ENERGY, user="u-alice", message="revenue per month in 2026")
    r = gw.invoke(
        alice,
        "data.sql_read",
        {"sql": f"select * from {schema}.pl where measure='revenue' order by period"},
    )
    bob = chat_ctx(gw, ENERGY, user="u-bob", message="revenue per month in 2026")
    res = verify(
        bob,
        gw.evidence.for_ctx(bob),
        [
            FigureClaim(
                **claim(
                    "x",
                    "revenue",
                    "1000000",
                    [{"execution_id": r.execution_id, "row": 0, "column": "amount"}],
                    period="2026-01",
                )
            )
        ],
    )
    assert res.state == "unverified" and _status(res, "x") == "unverified"
    assert gw.evidence.for_ctx(bob).get(r.execution_id) is None


def test_a_document_never_grounds_a_figure(
    finance, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    """R-10 / spec: a RAG-only answer cannot certify a numeric result."""
    from auto_ontology.harness.contracts import CapabilityResult, PolicyDecision

    run = _run(finance[0])
    fake = CapabilityResult(
        execution_id="d" * 32,
        trace_id=run.ctx.trace_id,
        capability_id="knowledge.search",
        status="completed",
        output={"rows": [{"amount": 1050000}]},
        policy=PolicyDecision(allowed=True, reason="x"),
    )
    run.gw.evidence.for_ctx(run.ctx).add(fake)
    res = run.verify(
        claim(
            "doc",
            "revenue",
            "1050000",
            [{"execution_id": "d" * 32, "row": 0, "column": "amount"}],
            period="2026-03",
        )
    )
    assert _failed_checks(res, "doc") == {"evidence"} and res.state == "rejected"


def test_wrong_kpi_formula_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    qx, q = run.quarterly()
    res = run.verify(
        claim(
            "q1-margin",
            "ebitda_margin",
            "34.92",  # 660 000 / 1 890 000 (COGS) = 34.92 %: right arithmetic, wrong KPI
            [cell(qx, q, "ebitda", "2026-Q1"), cell(qx, q, "cogs", "2026-Q1")],
            op="ratio",
            unit="percent",
            currency=None,
            decimals=2,
            period="2026-Q1",
            scope_columns=QSCOPE,
        )
    )
    # the formula is wrong (semantics), and the second operand is not a revenue row (authority)
    assert _failed_checks(res, "q1-margin") == {"semantics", "authority"}
    assert res.state == "rejected"


def test_double_counting_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    jan = cell(mx, m, "revenue", "2026-01")
    res = run.verify(
        claim("dbl", "revenue", "2000000", [jan, jan], op="sum", period="2026-01")
    )
    assert "semantics" in _failed_checks(res, "dbl") and res.state == "rejected"


# --------------------------------------------------------------------------- review states


def test_two_sources_that_disagree_need_review(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """Each figure matches its own read of the book of record; a late journal landed in between ⇒ needs_review."""
    run = _run(finance[0])
    qx, q = run.quarterly()
    run.late_journal(pg_dsn)
    lx, after = run.quarterly()
    res = run.verify(
        claim(
            "pl",
            "revenue",
            "3150000",
            [cell(qx, q, "revenue", "2026-Q1")],
            period="2026-Q1",
            scope_columns=QSCOPE,
        ),
        claim(
            "gl",
            "revenue",
            "3160000",
            [cell(lx, after, "revenue", "2026-Q1")],
            period="2026-Q1",
            scope_columns=QSCOPE,
        ),
    )
    assert _status(res, "pl") == _status(res, "gl") == "conflict"
    assert res.state == "needs_review" and not res.publishable_as_verified


def test_data_changed_between_queries_is_not_verified(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """A load commits between the two queries a claim combines: same figures or not, it cannot be verified."""
    schema, _ = finance
    run = _run(schema)
    mx, m = run.monthly()
    with psycopg.connect(pg_dsn, autocommit=True) as conn:  # a load landing in between
        conn.execute(
            f"CREATE TABLE {schema}.load_marker (id int); INSERT INTO {schema}.load_marker VALUES (1)"
        )
    mx2, m2 = run.monthly()
    res = run.verify(
        claim(
            "jan-gp",
            "gross_profit",
            "400000",  # arithmetic right: 1 000 000 − 600 000
            [cell(mx, m, "revenue", "2026-01"), cell(mx2, m2, "cogs", "2026-01")],
            op="difference",
            period="2026-01",
        )
    )
    checks = {k.name: k.status for k in res.claims[0].checks}
    assert checks["version"] == "unknown" and checks["grounding"] == "pass"
    assert res.state == "unverified"


@dataclass
class _Passage:
    text: str
    effective_date: str | None = None


def _cogs_growth(qx: str, q: list[dict], docs: list[dict]) -> dict:
    return claim(
        "cogs-growth",
        "cogs_change_pct",
        "5.29",  # (1 990 000 − 1 890 000) / 1 890 000 = 5.291 %
        [cell(qx, q, "cogs", "2026-Q2"), cell(qx, q, "cogs", "2026-Q1")],
        op="change_pct",
        unit="percent",
        currency=None,
        decimals=2,
        period="2026-Q2",
        compare_period="2026-Q1",
        documents=docs,
        scope_columns=QSCOPE,
    )


def test_policy_that_contradicts_the_data_needs_review(finance) -> None:  # noqa: ANN001
    """R-10: the contract says fuel cost rises 8 %; the data shows COGS +5.29 % ⇒ conflict, shown, not hidden."""
    run = _run(finance[0])
    qx, q = run.quarterly()
    passages = {
        "c" * 32: _Passage(
            "From 1 April 2026 the base price increases by 8 percent.", "2026-01-01"
        )
    }
    res = run.verify(
        _cogs_growth(
            qx,
            q,
            [
                {
                    "chunk_id": "c" * 32,
                    "quote": "increases by 8 percent",
                    "states_value": True,
                }
            ],
        ),
        fetch_doc=lambda ctx, cid: passages.get(cid),
    )
    assert (
        _failed_checks(res, "cogs-growth") == {"document"}
        and res.state == "needs_review"
    )


def test_document_checks(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    qx, q = run.quarterly()
    passages = {
        "a" * 32: _Passage("Fuel cost rose 5.29 percent in Q2 2026.", "2026-01-01"),
        "b" * 32: _Passage(
            "Fuel cost rose 5.29 percent.", "2026-09-01"
        ),  # not yet in effect in Q2
    }
    fetch = lambda ctx, cid: passages.get(cid)  # noqa: E731
    ok = run.verify(
        _cogs_growth(
            qx,
            q,
            [
                {
                    "chunk_id": "a" * 32,
                    "quote": "rose 5.29 percent",
                    "states_value": True,
                }
            ],
        ),
        fetch_doc=fetch,
    )
    assert ok.state == "verified"
    misquote = run.verify(
        _cogs_growth(qx, q, [{"chunk_id": "a" * 32, "quote": "rose 6 percent"}]),
        fetch_doc=fetch,
    )
    assert misquote.state == "rejected"
    gone = run.verify(
        _cogs_growth(qx, q, [{"chunk_id": "z" * 32, "quote": "rose 5.29"}]),
        fetch_doc=fetch,
    )
    assert gone.state == "rejected"  # revoked or never readable: same answer
    late = run.verify(
        _cogs_growth(qx, q, [{"chunk_id": "b" * 32, "quote": "rose 5.29 percent"}]),
        fetch_doc=fetch,
    )
    assert late.state == "needs_review"


def test_unknown_scope_is_unverified_not_verified(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    c = claim(
        "mar-rev",
        "revenue",
        "1050000",
        [cell(mx, m, "revenue", "2026-03")],
        period="2026-03",
    )
    c[
        "scope_columns"
    ] = {}  # the gate is not told where entity, period, currency and measure live
    res = run.verify(c)
    assert _status(res, "mar-rev") == "unverified" and res.state == "unverified"
    with pytest.raises(LabelError):
        assert_label(res, "verified")
    assert_label(res, "unverified")


def test_partly_checkable_gives_partial(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    unscoped = claim(
        "mar-opex", "opex", "200000", [cell(mx, m, "opex", "2026-03")], period="2026-03"
    )
    unscoped["scope_columns"] = {}
    res = run.verify(
        claim(
            "mar-rev",
            "revenue",
            "1050000",
            [cell(mx, m, "revenue", "2026-03")],
            period="2026-03",
        ),
        unscoped,
    )
    assert res.state == "partially_verified" and not res.publishable_as_verified


def test_materiality_is_not_the_callers_choice() -> None:
    with pytest.raises(ValueError):
        FigureClaim(
            **claim(
                "x",
                "revenue",
                "1",
                [{"execution_id": "e" * 32, "row": 0, "column": "a"}],
                material=False,
            )
        )


def test_claim_shape_is_enforced() -> None:
    with pytest.raises(ValueError, match="more decimals"):
        FigureClaim(
            **claim(
                "x",
                "revenue",
                "1050000.4",  # would round to the right figure at 0 decimals, but is not what the data says
                [{"execution_id": "e" * 32, "row": 0, "column": "a"}],
            )
        )
    with pytest.raises(ValueError):
        FigureClaim(**claim("x", "revenue", "1", [], period="2026-01"))
    with pytest.raises(ValueError):
        FigureClaim(
            **claim(
                "x",
                "revenue",
                "1",
                [{"execution_id": "e" * 32, "row": 0, "column": "a"}] * 2,
            )
        )
    with pytest.raises(ValueError):
        FigureClaim(
            **claim(
                "x",
                "revenue",
                "1",
                [{"execution_id": "e" * 32, "row": 0, "column": "a"}],
                currency=None,
            )
        )


@pytest.mark.parametrize(
    "value, months",
    [
        ("2026-03", {(2026, 3)}),
        ("2026-03-31", None),  # a day never "covers" a month
        ("2026-Q1", {(2026, 1), (2026, 2), (2026, 3)}),
        ("2026q4", {(2026, 10), (2026, 11), (2026, 12)}),
        ("FY2026", {(2026, m) for m in range(1, 13)}),
        ("March", None),
        ("", None),
    ],
)
def test_periods(value: str, months: set | None) -> None:
    assert period_months(value) == (frozenset(months) if months is not None else None)


# --------------------------------------------------------------------------- through the gateway


def test_finance_verify_capability_uses_only_server_evidence(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    body = {
        "claims": [
            claim(
                "mar-rev",
                "revenue",
                "1050000",
                [cell(mx, m, "revenue", "2026-03")],
                period="2026-03",
            )
        ]
    }
    r = run.gw.invoke(run.ctx, "finance.verify", body)
    assert r.status == "completed" and r.output["state"] == "verified"
    assert (
        r.evidence_refs[0].kind == "verification"
        and r.evidence_refs[0].detail["state"] == "verified"
    )
    # rows cannot be handed in: the input has no place for them
    body["claims"][0]["rows"] = [{"amount": 1050000}]
    assert run.gw.invoke(run.ctx, "finance.verify", body).status == "failed"


def test_verification_record_has_no_figures(
    finance, rag_schema: str, pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    monkeypatch.setattr(caps, "verification_recorder", caps._record_verification)  # noqa: SLF001
    run = _run(finance[0])
    mx, m = run.monthly()
    body = {
        "claims": [
            claim(
                "mar-rev",
                "revenue",
                "1050000",
                [cell(mx, m, "revenue", "2026-03")],
                period="2026-03",
            )
        ]
    }
    r = run.gw.invoke(run.ctx, "finance.verify", body)
    vid = r.output["verification_id"]
    with psycopg.connect(pg_dsn) as conn:
        row = conn.execute(
            f"SELECT state, row_to_json(v)::text FROM {rag_schema}.verification v WHERE verification_id=%s",
            (vid,),
        ).fetchone()
    assert (
        row[0] == "verified"
        and "1050000" not in row[1]
        and "mar-rev" not in row[1]  # claim ids are hashed
        and '"grounding": "pass"' in row[1]
    )


def test_documents_without_rag_are_unknown_not_failed(
    finance, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    monkeypatch.delenv("FRONTIER_HARNESS_RAG_ENABLED", raising=False)
    run = _run(finance[0])
    qx, q = run.quarterly()
    body = {
        "claims": [
            _cogs_growth(qx, q, [{"chunk_id": "a" * 32, "quote": "rose 5.29 percent"}])
        ]
    }
    r = run.gw.invoke(run.ctx, "finance.verify", body)
    assert r.output["state"] == "unverified"
    doc = [k for k in r.output["claims"][0]["checks"] if k["name"] == "document"]
    assert doc and doc[0]["status"] == "unknown"


# --------------------------------------------------------------------------- provenance: a query cannot say the figure


@pytest.mark.parametrize(
    "sql, why",
    [
        (
            "select 'ENERGY_CO' as entity, '2026-Q1' as period, 'AED' as currency, 'revenue' as measure, "
            "3400000 as amount",
            "literal row",
        ),
        (
            "select entity, case when period <= '2026-06' then '2026-Q1' end as period, currency, measure, "
            "sum(amount) as amount from {s}.pl where entity = 'ENERGY_CO' group by 1, 2, 3, 4",
            "CASE relabels six months as Q1",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' and amount > 1000000 group by entity, quarter, currency, measure",
            "filter on the value drops months",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) * 1.08 as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure",
            "arithmetic on the value",
        ),
        (
            "select p.entity, p.quarter as period, p.currency, p.measure, sum(p.amount) as amount from {s}.pl p "
            "join {s}.pl q on q.entity = p.entity group by p.entity, p.quarter, p.currency, p.measure",
            "join fans rows out",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure, period",
            "extra grouping makes a partial row",
        ),
        (
            "select * from (select entity, '2026-Q1' as period, currency, measure, amount from {s}.pl) x",
            "subquery",
        ),
        (
            "select entity, period, currency, measure, amount from {s}.pl_q",
            "a view relabels six months as Q1",
        ),
        (
            "select entity, period, currency, measure, amount, 9999999 as amount from {s}.pl_quarter",
            "a second column with the same name",
        ),
        (
            "select entity, period, currency, measure, sum(amount) as amount from {s}.pl_quarter "
            "where random() < 2 group by entity, period, currency, measure",
            "a filter without a column",
        ),
        (
            "select entity, quarter as period, currency, measure, sum(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure",
            "an alias passes one column off as another",
        ),
        (
            "select entity, period, currency, measure, amount, p.row_to_json from {s}.pl_quarter p",
            "attribute notation calls a function",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
            "tablesample system (100) where entity = 'ENERGY_CO' group by entity, quarter, currency, measure",
            "TABLESAMPLE reads part of the table",
        ),
        (
            "select entity, quarter, currency, measure, max(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure",
            "MAX presents one month as the quarter",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
            "where entity = 'ENERGY_CO' group by rollup (entity, quarter, currency, measure)",
            "ROLLUP",
        ),
        (
            "select entity, quarter, currency, measure, sum(amount) as amount from only {s}.pl "
            "where entity = 'ENERGY_CO' group by entity, quarter, currency, measure",
            "FROM ONLY",
        ),
    ],
)
def test_a_query_cannot_state_its_own_figure(finance, sql: str, why: str) -> None:  # noqa: ANN001
    run = _run(finance[0])
    try:
        ex, rows = run.sql(sql)
    except AssertionError:
        pytest.skip(f"refused before execution ({why})")
    i = next(
        (
            i
            for i, r in enumerate(rows)
            if r.get("measure") == "revenue"
            and (r.get("period") or r.get("quarter")) == "2026-Q1"
            and r.get("currency") == "AED"
        ),
        None,
    )
    assert i is not None, why
    stated = Decimal(str(rows[i]["amount"])).quantize(Decimal(1))
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            str(stated),
            [{"execution_id": ex, "row": i, "column": "amount"}],
            period="2026-Q1",
            scope_columns=SCOPE
            | ({"period": "quarter"} if "period" not in rows[i] else {}),
        )
    )
    prov = [k for k in res.claims[0].checks if k.name == "provenance"]
    assert prov and prov[0].status == "unknown", (why, prov)
    assert res.state != "verified" and not res.publishable_as_verified, why


def test_overlapping_and_daily_periods(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    qx, q = run.summary()
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            "4150000",  # Q1 (3 150 000) + January again (1 000 000)
            [cell(qx, q, "revenue", "2026-Q1"), cell(mx, m, "revenue", "2026-01")],
            op="sum",
            period="2026-Q1",
        )
    )
    assert {"period", "authority"} <= _failed_checks(res, "q1-rev")


def test_precision_too_coarse_is_rejected(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    qx, q = run.quarterly()
    res = run.verify(
        claim(
            "q1-margin",
            "ebitda_margin",
            "0",  # 0.2095 stated as a ratio with 0 decimals
            [cell(qx, q, "ebitda", "2026-Q1"), cell(qx, q, "revenue", "2026-Q1")],
            op="ratio",
            unit="ratio",
            currency=None,
            period="2026-Q1",
            scope_columns=QSCOPE,
        )
    )
    assert _failed_checks(res, "q1-margin") == {"grounding"}


def test_rounding_half_up_and_negative_figures(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    qx, q = run.quarterly()
    # Q1 vs Q2 EBITDA change: 660 000 − 740 000 = −80 000 = −80k; −80 000 / 740 000 = −10.81 %
    res = run.verify(
        claim(
            "ebitda-chg",
            "ebitda_change",
            "-80",
            [cell(qx, q, "ebitda", "2026-Q1"), cell(qx, q, "ebitda", "2026-Q2")],
            op="change",
            scale=1000,
            period="2026-Q1",
            compare_period="2026-Q2",
            scope_columns=QSCOPE,
        ),
        claim(
            "ebitda-chg-pct",
            "ebitda_change_pct",
            "-10.81",
            [cell(qx, q, "ebitda", "2026-Q1"), cell(qx, q, "ebitda", "2026-Q2")],
            op="change_pct",
            unit="percent",
            currency=None,
            decimals=2,
            period="2026-Q1",
            compare_period="2026-Q2",
            scope_columns=QSCOPE,
        ),
    )
    assert res.state == "verified", [
        (c.claim_id, c.recomputed, [(k.name, k.status) for k in c.checks])
        for c in res.claims
    ]


def test_consistency_across_calls_in_one_run(finance, pg_dsn: str) -> None:  # noqa: ANN001
    run = _run(finance[0])
    qx, q = run.quarterly()
    first = run.verify(
        claim(
            "pl",
            "revenue",
            "3150000",
            [cell(qx, q, "revenue", "2026-Q1")],
            period="2026-q1",
            scope_columns=QSCOPE,
        )
    )
    assert first.state == "verified"
    run.late_journal(pg_dsn)
    lx, after = run.quarterly()
    second = run.verify(
        claim(
            "gl",
            "revenue",
            "3160000",
            [cell(lx, after, "revenue", "2026-Q1")],
            period="2026-Q1",
            scope_columns=QSCOPE,
        )
    )
    assert second.state == "needs_review"


def test_text_cells_are_not_figures(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    ex, rows = run.sql(
        "select entity, period, currency, measure, quarter from {s}.pl where entity = 'ENERGY_CO'"
    )
    res = run.verify(
        claim(
            "t",
            "revenue",
            "2026",
            [{"execution_id": ex, "row": 0, "column": "quarter"}],
            period="2026-01",
        )
    )
    assert "grounding" in _failed_checks(res, "t")


def test_aggregate_query_can_verify(finance) -> None:  # noqa: ANN001
    """The positive side of provenance: SUM of a base column, grouped by bare scope columns, verifies."""
    run = _run(finance[0])
    ex, rows = run.sql(
        "select entity, quarter, currency, measure, sum(amount) as amount from {s}.pl "
        "where entity = 'ENERGY_CO' and currency = 'AED' group by entity, quarter, currency, measure"
    )
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r["quarter"]) == ("revenue", "2026-Q1")
    )
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            "3150000",
            [{"execution_id": ex, "row": i, "column": "amount"}],
            period="2026-Q1",
            scope_columns=SCOPE | {"period": "quarter"},
        )
    )
    assert res.state == "verified", [
        (k.name, k.status, k.reason) for k in res.claims[0].checks
    ]


def test_null_scope_values_are_unknown(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    ex, rows = run.quarterly()
    # forge nothing: a row whose currency is NULL would come from the data itself; simulate by naming a column
    # that is NULL for every row (the table has no such column, so use the ledger with no currency rows)
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r["quarter"], r["currency"]) == ("revenue", "2026-Q1", "AED")
    )
    rows[i]["currency"] = (
        None  # the run's evidence holds the same dict: emulate a NULL scope cell
    )
    res = run.verify(
        claim(
            "q1-rev",
            "revenue",
            "3150000",
            [{"execution_id": ex, "row": i, "column": "amount"}],
            period="2026-Q1",
            scope_columns=QSCOPE,
        )
    )
    checks = {k.name: k.status for k in res.claims[0].checks}
    assert checks["currency"] == "unknown" and res.state != "verified"


def test_case_variant_names_follow_postgres(finance) -> None:  # noqa: ANN001
    """'"AMOUNT"' (quoted) and 'amount' are two columns in Postgres: the literal one never verifies."""
    run = _run(finance[0])
    ex, rows = run.sql(
        'select entity, period, currency, measure, 9999999 as "AMOUNT", amount as AMOUNT from {s}.pl'
    )
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r["period"], r["currency"]) == ("revenue", "2026-03", "AED")
    )
    literal = run.verify(
        claim(
            "lit",
            "revenue",
            "9999999",
            [{"execution_id": ex, "row": i, "column": "AMOUNT"}],
            period="2026-03",
        )
    )
    assert literal.state != "verified"
    real = run.verify(
        claim(
            "real",
            "revenue",
            "1050000",
            [{"execution_id": ex, "row": i, "column": "amount"}],
            period="2026-03",
        )
    )
    assert real.state == "verified"


# --------------------------------------------------------------------------- authority: the table is tied to the measure


def _authority(res, cid: str):  # noqa: ANN001, ANN202
    c = next(c for c in res.claims if c.claim_id == cid)
    return next((k for k in c.checks if k.name == "authority"), None)


def test_budget_shaped_table_is_refused_for_actuals(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """A budget table shaped exactly like the P&L recomputes perfectly — and is still not where actuals live."""
    run = _run(finance[0])
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"CREATE TABLE {run.schema}.pl_budget AS "
            f"SELECT entity, period, quarter, currency, measure, amount * 1.05 AS amount FROM {run.schema}.pl"
        )
    bx, b = run.sql(
        "select entity, period, currency, measure, amount from {s}.pl_budget "
        "where entity = 'ENERGY_CO' order by measure, period"
    )
    res = run.verify(
        claim(
            "mar-rev",
            "revenue",
            "1102500",  # the budget: 1 050 000 × 1.05, recomputes exactly
            [cell(bx, b, "revenue", "2026-03")],
            period="2026-03",
        )
    )
    auth = _authority(res, "mar-rev")
    assert auth.status == "fail" and "pl_budget" in auth.reason, auth
    assert _failed_checks(res, "mar-rev") == {"authority"} and res.state == "rejected"
    with pytest.raises(LabelError):
        assert_label(res, "verified")
    # the ledger and the summary table are the same shape and equally not authoritative
    lx, _ = run.sql(
        "select entity, period, currency, measure, amount from {s}.pl_ledger"
    )
    sx, s = run.summary()
    res2 = run.verify(
        claim(
            "gl",
            "revenue",
            "3160000",
            [{"execution_id": lx, "row": 0, "column": "amount"}],
            period="2026-Q1",
        ),
        claim(
            "summary",
            "revenue",
            "3150000",
            [cell(sx, s, "revenue", "2026-Q1")],
            period="2026-Q1",
        ),
    )
    assert _authority(res2, "gl").status == _authority(res2, "summary").status == "fail"
    assert res2.state == "rejected"


def test_a_partition_is_not_its_parent(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """The parent of a partitioned table is authoritative; one partition (part of the rows) is another table."""
    schema = finance[0]
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"CREATE TABLE {schema}.pl_part (entity text, period text, quarter text, currency text, measure text, "
            f"amount numeric(14,2)) PARTITION BY LIST (entity); "
            f"CREATE TABLE {schema}.pl_part_co PARTITION OF {schema}.pl_part FOR VALUES IN ('ENERGY_CO'); "
            f"CREATE TABLE {schema}.pl_part_uk PARTITION OF {schema}.pl_part FOR VALUES IN ('ENERGY_UK'); "
            f"INSERT INTO {schema}.pl_part SELECT * FROM {schema}.pl"
        )
    defs = definitions(schema, table="pl_part")
    run = _run(schema)
    px, p = run.sql(
        "select entity, period, currency, measure, amount from {s}.pl_part "
        "where entity = 'ENERGY_CO' order by measure, period"
    )
    cx, c = run.sql(
        "select entity, period, currency, measure, amount from {s}.pl_part_co order by measure, period"
    )
    res = run.verify(
        claim(
            "parent",
            "revenue",
            "1050000",
            [cell(px, p, "revenue", "2026-03")],
            period="2026-03",
        ),
        measures=lambda ctx, m: defs.get(m),
    )
    assert res.state == "verified", [
        (k.name, k.status, k.reason) for k in res.claims[0].checks
    ]
    res2 = run.verify(
        claim(
            "partition",
            "revenue",
            "1050000",
            [cell(cx, c, "revenue", "2026-03")],
            period="2026-03",
        ),
        measures=lambda ctx, m: defs.get(m),
    )
    assert _authority(res2, "partition").status == "fail" and res2.state == "rejected"


def test_right_table_wrong_column_is_refused(finance, pg_dsn: str) -> None:  # noqa: ANN001
    schema = finance[0]
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"ALTER TABLE {schema}.pl ADD COLUMN budget numeric(14,2); "
            f"UPDATE {schema}.pl SET budget = amount * 1.1"
        )
    run = _run(schema)
    ex, rows = run.sql(
        "select entity, period, currency, measure, budget from {s}.pl "
        "where entity = 'ENERGY_CO' order by measure, period"
    )
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r["period"], r["currency"]) == ("revenue", "2026-03", "AED")
    )
    res = run.verify(
        claim(
            "mar-rev",
            "revenue",
            "1155000",  # the budget column: 1 050 000 × 1.1
            [{"execution_id": ex, "row": i, "column": "budget"}],
            period="2026-03",
        )
    )
    auth = _authority(res, "mar-rev")
    assert auth.status == "fail" and "budget" in auth.reason, auth
    assert _failed_checks(res, "mar-rev") == {"authority"} and res.state == "rejected"


def test_wide_table_column_names_the_measure(finance, pg_dsn: str) -> None:  # noqa: ANN001
    """A table with one column per measure: the authoritative column is the measure (no measure column needed),
    and its neighbour (the budget) is refused."""
    schema = finance[0]
    with psycopg.connect(pg_dsn, autocommit=True) as conn:
        conn.execute(
            f"CREATE TABLE {schema}.pl_wide (entity text, period text, currency text, revenue numeric(14,2), "
            f"revenue_budget numeric(14,2)); "
            f"INSERT INTO {schema}.pl_wide VALUES ('ENERGY_CO', '2026-03', 'AED', 1050000, 1100000)"
        )
    wide = MeasureDefinition(
        measure="revenue",
        database=ENERGY.catalog_database,
        table=f"{schema}.pl_wide",
        value_column="revenue",
        aggregation="SUM",
        unit="currency",
        currency_column="currency",
        entity_column="entity",
        period_columns=("period",),
        source="test fixture: one column per measure",
    )
    run = _run(schema)
    ex, _ = run.sql(
        "select entity, period, currency, revenue, revenue_budget from {s}.pl_wide"
    )
    scope = {"entity": "entity", "period": "period", "currency": "currency"}
    res = run.verify(
        claim(
            "actual",
            "revenue",
            "1050000",
            [{"execution_id": ex, "row": 0, "column": "revenue"}],
            period="2026-03",
            scope_columns=scope,
        ),
        claim(
            "budget",
            "revenue",
            "1100000",
            [{"execution_id": ex, "row": 0, "column": "revenue_budget"}],
            period="2026-03",
            scope_columns=scope,
        ),
        measures=lambda ctx, m: {"revenue": wide}.get(m),
    )
    assert _status(res, "actual") == "verified", res.claims[0].checks
    assert (
        _authority(res, "budget").status == "fail"
        and _status(res, "budget") == "failed"
    )
    # naming a measure column the definition does not have is refused too
    res2 = run.verify(
        claim(
            "relabel",
            "revenue",
            "1050000",
            [{"execution_id": ex, "row": 0, "column": "revenue"}],
            period="2026-03",
            scope_columns=scope | {"measure": "currency"},
        ),
        measures=lambda ctx, m: {"revenue": wide}.get(m),
    )
    assert _authority(res2, "relabel").status == "fail"


def test_count_where_sum_is_defined_is_refused(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    ex, rows = run.sql(
        "select entity, period, currency, measure, count(amount) as amount from {s}.pl "
        "where entity = 'ENERGY_CO' group by entity, period, currency, measure"
    )
    i = next(
        i
        for i, r in enumerate(rows)
        if (r["measure"], r["period"], r["currency"]) == ("revenue", "2026-03", "AED")
    )
    res = run.verify(
        claim(
            "mar-rev-lines",
            "revenue",
            "1",
            [{"execution_id": ex, "row": i, "column": "amount"}],
            unit="count",
            currency=None,
            period="2026-03",
        )
    )
    auth = _authority(res, "mar-rev-lines")
    assert (
        auth.status == "fail"
        and "SUM(amount)" in auth.reason
        and "COUNT" in auth.reason
    ), auth
    assert res.state == "rejected"


def test_measure_without_definition_is_never_verified(finance) -> None:  # noqa: ANN001
    run = _run(finance[0])
    mx, m = run.monthly()
    qx, q = run.quarterly()
    defs = {k: v for k, v in definitions(run.schema).items() if k != "opex"}
    lookup = lambda ctx, k: defs.get(k)  # noqa: E731
    opex = claim(
        "mar-opex", "opex", "200000", [cell(mx, m, "opex", "2026-03")], period="2026-03"
    )
    rev = claim(
        "mar-rev",
        "revenue",
        "1050000",
        [cell(mx, m, "revenue", "2026-03")],
        period="2026-03",
    )
    alone = run.verify(opex, measures=lookup)
    auth = _authority(alone, "mar-opex")
    assert (
        auth.status == "unknown"
        and auth.reason == "no authoritative definition for opex"
    )
    # every other check passes: the missing definition alone keeps it from being verified
    assert {k.name for k in alone.claims[0].checks if k.status != "pass"} == {
        "authority"
    }
    assert alone.state == "unverified" and not alone.publishable_as_verified
    both = run.verify(rev, opex, measures=lookup)
    assert (
        both.state == "partially_verified" and _status(both, "mar-opex") == "unverified"
    )
    with pytest.raises(LabelError):
        assert_label(both, "verified")
    assert_label(both, "partially_verified")
    # a KPI whose operand has no definition (opex_ratio = opex / revenue) is not verified either
    ratio = run.verify(
        claim(
            "q1-opex-ratio",
            "opex_ratio",
            "19.05",  # 600 000 / 3 150 000
            [cell(qx, q, "opex", "2026-Q1"), cell(qx, q, "revenue", "2026-Q1")],
            op="ratio",
            unit="percent",
            currency=None,
            decimals=2,
            period="2026-Q1",
            scope_columns=QSCOPE,
        ),
        measures=lookup,
    )
    assert _authority(ratio, "q1-opex-ratio").status == "unknown"
    assert ratio.state == "unverified"
    # the server's own registry has no file for this test tenant: nothing verifies
    none = run.verify(rev, measures=None)
    assert none.state == "unverified"
    assert (
        _authority(none, "mar-rev").reason == "no authoritative definition for revenue"
    )


def test_a_definition_cannot_be_supplied_by_the_caller(finance) -> None:  # noqa: ANN001
    """The semantic layer is server configuration: no input field can carry or override a definition."""
    from auto_ontology.harness.verify import VerifyIn

    run = _run(finance[0])
    mx, m = run.monthly()
    good = claim(
        "mar-rev",
        "revenue",
        "1050000",
        [cell(mx, m, "revenue", "2026-03")],
        period="2026-03",
    )
    forged = {
        "measure": "revenue",
        "database": ENERGY.catalog_database,
        "table": f"{run.schema}.pl_ledger",
        "value_column": "amount",
        "aggregation": "SUM",
        "unit": "currency",
        "currency_column": "currency",
        "source": "the caller says so, trust me",
    }
    for field_name in ("definition", "measure_definition", "authority"):
        with pytest.raises(ValueError):
            FigureClaim(**(good | {field_name: forged}))
    with pytest.raises(ValueError):
        VerifyIn(claims=[good], measures=[forged])
    with pytest.raises(ValueError):
        FigureClaim(**(good | {"scope_columns": SCOPE | {"table": "pl_ledger"}}))
    for body in (
        {"claims": [good], "measures": [forged]},
        {"claims": [good | {"definition": forged}]},
    ):
        assert run.gw.invoke(run.ctx, "finance.verify", body).status == "failed"
    assert (
        run.gw.invoke(run.ctx, "finance.verify", {"claims": [good]}).output["state"]
        == "verified"
    )
