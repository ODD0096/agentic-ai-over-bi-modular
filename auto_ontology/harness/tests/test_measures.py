"""The authoritative measure definitions (harness/measures/<tenant_id>.json, ADR-15): strict, read-only, true to the
live warehouse."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from auto_ontology.harness import measures
from auto_ontology.harness.rag.fixtures import DEMO_TENANTS

TENANTS = sorted(DEMO_TENANTS.values())


def test_both_demo_tenants_have_definitions() -> None:
    assert measures.tenants() == TENANTS
    for tenant_id in TENANTS:
        defs = measures.load(tenant_id)
        assert defs and all(k == d.measure for k, d in defs.items())


def test_definitions_name_the_tenants_own_warehouse() -> None:
    from auto_ontology.server.tenancy import SEED  # noqa: PLC0415

    catalog = {t.tenant_id: t.catalog_database for t in SEED}
    for tenant_id in TENANTS:
        for d in measures.load(tenant_id).values():
            # data.sql_read only reads the tenant's warehouse: a definition elsewhere could never be met
            assert d.database == catalog[tenant_id], (tenant_id, d.measure)


def test_registry_is_read_only() -> None:
    defs = measures.load(TENANTS[0])
    with pytest.raises(TypeError):
        defs["revenue"] = next(iter(defs.values()))  # type: ignore[index]
    d = next(iter(defs.values()))
    with pytest.raises(ValueError):
        d.table = "public.budget"  # type: ignore[misc]


def _doc(**overrides: object) -> dict:
    base = {
        "measure": "ecl",
        "database": "mena_ecl",
        "table": "public.ecl_snapshot",
        "value_column": "ecl_amount",
        "aggregation": "SUM",
        "unit": "currency",
        "currency": "USD",
        "period_columns": ["snapshot_date"],
        "source": "a source that justifies this declaration",
    }
    return base | overrides


def _parse(*defs: dict, tenant_id: str = "t1") -> measures.Registry:
    return measures.parse(
        json.dumps({"tenant_id": tenant_id, "measures": list(defs)}), "t1"
    )


def test_strict_validation() -> None:
    assert _parse(_doc())["ecl"].table == "public.ecl_snapshot"
    bad = [
        _doc(owner="someone"),  # unknown key
        _doc(table="ecl_snapshot"),  # not schema-qualified
        _doc(table="Public.ECL"),  # not as Postgres names it
        _doc(aggregation="MAX"),
        _doc(aggregation="COUNT"),  # a COUNT is a count, not a currency
        _doc(value_column="*"),  # * only for COUNT(*)
        _doc(currency=None),  # a currency measure says which currency
        _doc(currency_column="currency"),  # … exactly once
        _doc(measure_column="measure"),  # without its member
        _doc(source="x"),  # an unjustified declaration
        _doc(value_column=1),  # strict types
    ]
    for d in bad:
        with pytest.raises(ValueError):
            _parse(d)
    with pytest.raises(ValueError):
        _parse(_doc(), _doc())  # defined twice
    with pytest.raises(ValueError):
        _parse(_doc(), tenant_id="t2")  # the file must be the tenant's own
    with pytest.raises(ValueError):
        measures.parse(json.dumps({"tenant_id": "t1", "measures": [], "x": 1}), "t1")


def test_unknown_or_unsafe_tenant_has_no_definitions() -> None:
    for tenant_id in (
        "tenant_energy_test",
        "../measures/sahra_gulf_bank",
        "",
        "Sahra_Gulf_Bank",
    ):
        assert dict(measures.load(tenant_id)) == {}


def _warehouse_reachable(database: str) -> bool:
    try:
        from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

        tenantdb.query(database, "select 1 as one")
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.parametrize("tenant_id", TENANTS)
def test_declared_tables_and_columns_exist_in_the_live_warehouse(
    tenant_id: str,
) -> None:
    """Every declared table is a plain table of the warehouse and every declared column one of its columns."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    def catalog(database: str, sql: str) -> list[dict]:
        # system catalogs are refused by the read-only guard on tenantdb.query (by design); the test reads them through
        # the same connector's plain execute (still a read-only session)
        df = tenantdb._connector(database).execute(sql)  # noqa: SLF001
        return [{k: tenantdb._plain(v) for k, v in r.items()} for r in df.to_dict(orient="records")]  # noqa: SLF001

    for d in measures.load(tenant_id).values():
        if not _warehouse_reachable(d.database):
            pytest.skip(f"warehouse {d.database} not reachable here")
        schema, table = d.table.split(".")
        kind = catalog(
            d.database,
            "select c.relkind::text as kind from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            f"where n.nspname = '{schema}' and c.relname = '{table}'",
        )
        assert [r["kind"] for r in kind] in (["r"], ["p"]), (tenant_id, d.table, kind)
        cols = {
            r["column_name"]
            for r in catalog(
                d.database,
                "select column_name from information_schema.columns "
                f"where table_schema = '{schema}' and table_name = '{table}'",
            )
        }
        declared = {
            d.value_column,
            d.entity_column,
            d.currency_column,
            d.measure_column,
            *d.period_columns,
        } - {None, "*"}
        assert declared <= cols, (tenant_id, d.measure, declared - cols)


# --------------------------------------------------------------------------- month dates and single-entity warehouses


@pytest.mark.parametrize(
    "value, grain, months",
    [
        ("2026-10-01", "month_start", {(2026, 10)}),
        ("2026-10-02", "month_start", None),
        ("2026-11-30", "month_end", {(2026, 11)}),
        ("2026-02-28", "month_end", {(2026, 2)}),
        ("2024-02-28", "month_end", None),  # leap year: the 29th is the last day
        ("2026-11-29", "month_end", None),
        ("2026-10-01T00:00:00", "month_start", None),  # a timestamp is not a month
        ("2026-10", "month_start", None),
        (None, "month_start", None),
    ],
)
def test_month_of_date(value, grain: str, months) -> None:  # noqa: ANN001
    from auto_ontology.harness.verify import month_of_date

    got = month_of_date(value, grain)
    assert (set(got) if got is not None else None) == months


def test_definition_shape_for_entity_and_month_dates() -> None:
    base = {
        "measure": "m",
        "database": "db",
        "table": "s.t",
        "value_column": "v",
        "aggregation": "SUM",
        "unit": "currency",
        "currency": "USD",
        "source": "a test definition with a source",
    }
    from pydantic import ValidationError

    from auto_ontology.harness.measures import MeasureDefinition

    MeasureDefinition.model_validate_json(
        json.dumps(
            base
            | {
                "entity": "Org",
                "period_columns": ["p"],
                "period_dates": {"p": "month_start"},
            }
        )
    )
    for bad in (
        {"entity": "Org", "entity_column": "e"},
        {"period_columns": ["p"], "period_dates": {"q": "month_start"}},
        {"period_columns": ["p"], "period_dates": {"p": "week"}},
    ):
        with pytest.raises(ValidationError):
            MeasureDefinition.model_validate_json(json.dumps(base | bad))


@pytest.mark.parametrize("tenant_id", TENANTS)
def test_declared_month_dates_hold_in_the_live_warehouse(tenant_id: str) -> None:
    """Every row of a column declared month_start / month_end is the first / last day of its month."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    for d in measures.load(tenant_id).values():
        if not _warehouse_reachable(d.database):
            pytest.skip(f"warehouse {d.database} not reachable here")
        for col, grain in d.period_dates.items():
            want = (
                f"date_trunc('month', {col})::date"
                if grain == "month_start"
                else f"(date_trunc('month', {col}) + interval '1 month - 1 day')::date"
            )
            bad = tenantdb.query(
                d.database, f"select count(*) as n from {d.table} where {col} <> {want}"
            )
            assert bad[0]["n"] == 0, (tenant_id, d.measure, col, grain)


LIVE = [
    # (tenant id, display name, sql, period column, measure, claimed figure from the corpus manifest, period)
    (
        "demo_mena_energy_001",
        "Azirra Basin Energy",
        "select revenue_month, sum(allocated_revenue_usd) as allocated_revenue_usd "
        "from erp_finance.revenue_allocation_monthly where revenue_month = '2026-10-01' group by revenue_month",
        "revenue_month",
        "allocated_revenue",
        "110642266.80",
        "2026-10",
    ),
    (
        "sahra_gulf_bank",
        "Sahra Gulf Bank",
        "select snapshot_date, sum(ecl_amount) as ecl_amount from public.ecl_snapshot "
        "where snapshot_date = '2026-11-30' group by snapshot_date",
        "snapshot_date",
        "ecl",
        "182265761.42",
        "2026-11",
    ),
]


@pytest.mark.parametrize("tenant_id, name, sql, pcol, measure, figure, period", LIVE)
def test_live_demo_figure_reaches_verified(
    monkeypatch: pytest.MonkeyPatch,
    tenant_id,
    name,
    sql,
    pcol,
    measure,
    figure,
    period,  # noqa: ANN001
) -> None:
    """A figure the synthetic documents state, read from the authoritative table in a chat turn, is verified;
    the wrong entity or a balance summed across months is not."""
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.tests.helpers import FakeTenant, ctx
    from auto_ontology.harness.verify import FigureClaim, verify

    defs = measures.load(tenant_id)
    d = defs[measure]
    if not _warehouse_reachable(d.database):
        pytest.skip(f"warehouse {d.database} not reachable here")
    monkeypatch.setattr(caps, "verification_recorder", None)
    gw = caps.register_all(Gateway())
    c = gw.open_turn(
        ctx(FakeTenant(tenant_id, d.database), "u-live"),
        message=f"what was {measure} in {period}",
    )
    r = gw.invoke(c, "data.sql_read", {"sql": sql})
    assert r.status == "completed", r.error
    value_col = d.value_column

    def claim(**kw):  # noqa: ANN003, ANN202
        return FigureClaim(
            **{
                "claim_id": "live",
                "measure": measure,
                "value": figure,
                "decimals": 2,
                "unit": "currency",
                "currency": "USD",
                "entity": name,
                "period": period,
                "operands": [
                    {"execution_id": r.execution_id, "row": 0, "column": value_col}
                ],
                "scope_columns": {"period": pcol},
            }
            | kw
        )

    ok = verify(c, gw.evidence.for_ctx(c), [claim()], measures=caps.measure_lookup)
    assert ok.state == "verified", [
        (k.name, k.status, k.reason) for k in ok.claims[0].checks
    ]
    other = verify(
        c,
        gw.evidence.for_ctx(c),
        [claim(entity="Another Org")],
        measures=caps.measure_lookup,
    )
    assert other.state == "rejected"
    wrong_month = verify(
        c,
        gw.evidence.for_ctx(c),
        [claim(period="2026-09")],
        measures=caps.measure_lookup,
    )
    assert wrong_month.state == "rejected"


def test_month_end_balances_are_not_summed_across_months(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway
    from auto_ontology.harness.tests.helpers import FakeTenant, ctx
    from auto_ontology.harness.verify import FigureClaim, verify

    d = measures.load("sahra_gulf_bank")["ecl"]
    if not _warehouse_reachable(d.database):
        pytest.skip(f"warehouse {d.database} not reachable here")
    monkeypatch.setattr(caps, "verification_recorder", None)
    gw = caps.register_all(Gateway())
    c = gw.open_turn(
        ctx(FakeTenant("sahra_gulf_bank", d.database), "u-live"),
        message="what was ecl per month",
    )
    r = gw.invoke(
        c,
        "data.sql_read",
        {
            "sql": "select snapshot_date, sum(ecl_amount) as ecl_amount from public.ecl_snapshot "
            "where snapshot_date in ('2026-10-31', '2026-11-30') group by snapshot_date order by snapshot_date"
        },
    )
    assert r.status == "completed", r.error
    rows = r.output["rows"]
    total = sum(Decimal(str(x["ecl_amount"])) for x in rows).quantize(Decimal("0.01"))
    res = verify(
        c,
        gw.evidence.for_ctx(c),
        [
            FigureClaim(
                claim_id="sum",
                measure="ecl",
                value=total,
                decimals=2,
                unit="currency",
                currency="USD",
                entity="Sahra Gulf Bank",
                period="2026-Q4",
                op="sum",
                operands=[
                    {"execution_id": r.execution_id, "row": i, "column": "ecl_amount"}
                    for i in range(2)
                ],
                scope_columns={"period": "snapshot_date"},
            )
        ],
        measures=caps.measure_lookup,
    )
    period = next(k for k in res.claims[0].checks if k.name == "period")
    assert period.status == "fail" and "month-end balance" in period.reason
    assert res.state == "rejected"
