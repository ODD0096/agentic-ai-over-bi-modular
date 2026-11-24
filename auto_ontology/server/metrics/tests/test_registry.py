"""The metric registry (spec 1.2) without a warehouse: definitions, the compiler, conflicts, generated measures and the
version store (in a throw-away database)."""

from __future__ import annotations

import json
from datetime import date

import pytest

from auto_ontology.server.metrics import compiler, conflicts, registry, store
from auto_ontology.server.metrics import measures as gen
from auto_ontology.server.metrics.definition import DefinitionError, MetricDef, check
from auto_ontology.server.metrics.tests.conftest import BANK, CEDARLINE, ENERGY, QARNET, shipped

CONTRACT = {
    "entities": {
        "sales": {"columns": {"amount": {}, "qty": {}, "day": {}, "region_id": {}}},
        "region": {"columns": {"region_id": {}, "region_name": {}}},
    }
}


def _m(**kw: object) -> MetricDef:
    base = {
        "id": "m",
        "module": "x",
        "name": "M",
        "entity": "sales",
        "expression": "sum(amount)",
        "unit": "count",
    }
    return MetricDef(**(base | kw))


# --------------------------------------------------------------------------- what the modules ship


def test_both_organisations_get_their_modules_metrics() -> None:
    bank, energy = shipped(BANK), shipped(ENERGY)
    assert not bank.seed_conflicts and not energy.seed_conflicts
    assert {
        "ecl",
        "ead",
        "outstanding",
        "ecl_accounts",
        "stage2_share",
        "stage3_share",
        "credit_limit",
    } <= set(bank.in_force())
    assert {
        "revenue",
        "operating_cost",
        "operating_margin",
        "production_boe",
        "production_oil",
        "trir",
        "invoiced_amount",
        "invoice_count",
    } <= set(energy.in_force())
    # a module the bank does not use gives it nothing
    assert "revenue" not in bank.versions
    # a shipped draft is known (its name is vocabulary) but never in force
    assert (
        energy.versions["ltif"][0].status == "draft" and "ltif" not in energy.in_force()
    )


def test_revenue_is_the_monthly_allocation_with_the_decision_recorded() -> None:
    org = shipped(ENERGY)
    m = org.metric("revenue")
    assert m is not None
    assert org.source_tables(m) == [
        "erp_finance.revenue_allocation_monthly",
        "well_ops.field",
    ]
    assert org.physical(m, "allocated_revenue_usd") == (
        "erp_finance.revenue_allocation_monthly",
        "allocated_revenue_usd",
    )
    assert "9 Nov 2026" in (m.decided or "")


@pytest.mark.parametrize(
    "bad, why",
    [
        ({"expression": "(select sum(amount) from sales)"}, "query"),
        ({"expression": "sum(price)"}, "not a column"),
        ({"expression": "sum(other.amount)"}, "column alone"),
        ({"expression": "sum(pg_sleep(1))"}, "not allowed"),
        ({"expression": "amount"}, "aggregates"),
        ({"where": "sum(amount) > 1"}, "does not aggregate"),
        ({"time_column": "nope"}, "not a column"),
        ({"dimensions": {"r": {"column": "region_name"}}}, "not a column"),
        (
            {
                "dimensions": {
                    "r": {
                        "column": "region_name",
                        "via": {"entity": "region", "key": "nope"},
                    }
                }
            },
            "joins on",
        ),
        ({"entity": "budget"}, "not an entity"),
    ],
)
def test_a_definition_says_only_how_a_figure_is_made(bad: dict, why: str) -> None:
    with pytest.raises((DefinitionError, ValueError), match=why):
        check(_m(**bad), CONTRACT, {"m"})


def test_shape_rules() -> None:
    with pytest.raises(ValueError):
        _m(formula="a + b")  # an expression or a formula, not both
    with pytest.raises(ValueError):
        _m(unit="currency")  # a currency metric names its currency
    with pytest.raises(ValueError):
        _m(currency="USD")  # only a currency metric has a currency
    with pytest.raises(ValueError):
        _m(per_day=True)  # a daily average needs a date column
    with pytest.raises(ValueError):
        _m(shown_on=("executive",))
    f = MetricDef(id="f", module="x", name="F", formula="a - b", unit="count")
    with pytest.raises(DefinitionError, match="registered metric"):
        check(f, CONTRACT, {"a"})
    check(f, CONTRACT, {"a", "b"})


# --------------------------------------------------------------------------- the compiler


def test_standalone_sql_reads_through_the_binding() -> None:
    org = shipped(ENERGY)
    c = compiler.compile_sql(
        org,
        "revenue",
        start=date(2026, 10, 1),
        end=date(2026, 10, 31),
        dimensions=["product"],
        filters={"division": "DIV-E"},
    )
    assert (
        c.sql.startswith("WITH ")
        and "FROM erp_finance.revenue_allocation_monthly" in c.sql
    )
    assert "m.revenue_month BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'" in c.sql
    assert (
        "LEFT JOIN field j1 ON j1.field_id = m.field_id" in c.sql
        and "j1.division_id = 'DIV-E'" in c.sql
    )
    assert "GROUP BY m.product" in c.sql and c.version == 1


def test_snapshot_and_daily_average() -> None:
    bank, energy = shipped(BANK), shipped(ENERGY)
    ecl = compiler.compile_sql(
        bank, "ecl", start=date(2026, 10, 1), end=date(2026, 11, 30)
    ).sql
    # a balance: the last snapshot on or before the period's end, never a sum over snapshots
    assert (
        "m.snapshot_date = coalesce((SELECT max(snapshot_date) FROM loan_book WHERE snapshot_date <= DATE '2026-11-30')"
        in ecl
    )
    oil = compiler.compile_sql(
        energy, "production_oil", start=date(2026, 10, 1), end=date(2026, 10, 31)
    ).sql
    assert "/ ((DATE '2026-10-31') - (DATE '2026-10-01') + 1)" in oil


def test_filter_values_are_quoted_and_dimensions_checked() -> None:
    org = shipped(BANK)
    c = compiler.compile_sql(
        org,
        "ecl",
        start=date(2026, 1, 1),
        end=date(2026, 1, 31),
        filters={"region": "x' OR '1'='1"},
    )
    assert "m.region_name = 'x'' OR ''1''=''1'" in c.sql
    with pytest.raises(
        compiler.CompileError, match="cannot be split or filtered by 'division'"
    ):
        compiler.compile_sql(
            org,
            "ecl",
            start=date(2026, 1, 1),
            end=date(2026, 1, 31),
            filters={"division": "a"},
        )
    with pytest.raises(compiler.CompileError, match="formula"):
        compiler.compile_sql(
            shipped(ENERGY),
            "operating_margin",
            start=date(2026, 1, 1),
            end=date(2026, 1, 31),
            dimensions=["division"],
        )


def test_a_draft_or_unknown_metric_is_not_compiled() -> None:
    org = shipped(ENERGY)
    with pytest.raises(compiler.CompileError, match="draft"):
        compiler.compile_sql(org, "ltif", start=date(2026, 1, 1), end=date(2026, 1, 31))
    with pytest.raises(compiler.CompileError, match="not a registered metric"):
        compiler.compile_sql(
            org, "ebitda_margin", start=date(2026, 1, 1), end=date(2026, 1, 31)
        )


@pytest.mark.parametrize(
    "period, bounds",
    [
        ("2026-10", (date(2026, 10, 1), date(2026, 10, 31))),
        ("2026-Q3", (date(2026, 7, 1), date(2026, 9, 30))),
        ("2026", (date(2026, 1, 1), date(2026, 12, 31))),
        ("2026-02-01..2026-02-28", (date(2026, 2, 1), date(2026, 2, 28))),
    ],
)
def test_periods(period: str, bounds: tuple[date, date]) -> None:
    assert compiler.period_bounds(period) == bounds


def test_a_card_reads_the_metric_with_the_dashboards_filters() -> None:
    org = shipped(ENERGY)
    sql, used = compiler.expand_tile_sql(
        org,
        "SELECT 'Revenue', {{metric:revenue}}, {{metric_prev:revenue}}",
        filters=["division"],
        module="executive",
    )
    assert used == ["revenue"] and "{{" not in sql
    assert (
        "BETWEEN :cur_start AND :cur_end" in sql
        and "BETWEEN :prev_start AND :prev_end" in sql
    )
    assert "(:division = 'all' OR j1.division_id = :division)" in sql
    # TRIR is the HSE module's metric; the executive module provides the same entities, so its card may read it
    sql, _ = compiler.expand_tile_sql(
        org, "SELECT {{metric:trir}}", filters=["division"], module="executive"
    )
    assert (
        "FROM safety_event m" in sql and ":division" not in sql
    )  # organisation-wide: TRIR has no division
    # a module that does not provide the metric's entity cannot show it
    with pytest.raises(compiler.CompileError, match="does not provide"):
        compiler.expand_tile_sql(
            org, "SELECT {{metric:revenue}}", filters=[], module="hse"
        )


# --------------------------------------------------------------------------- generated measures and conflicts


@pytest.mark.parametrize("tenant", [BANK, ENERGY, QARNET, CEDARLINE], ids=lambda t: t.tenant_id)
def test_the_measure_file_is_generated_output(tenant) -> None:  # noqa: ANN001
    """harness/measures/<tenant>.json is what the registry generates for the shipped definitions (regenerate with
    `python -m auto_ontology.server.metrics.measures`)."""
    org = shipped(tenant)
    on_disk = json.loads((gen.OUT_DIR / f"{tenant.tenant_id}.json").read_text())
    assert on_disk == gen.document(org)


def test_conflicts_are_reported_not_resolved() -> None:
    org = shipped(ENERGY)
    glossary = [
        {
            "metric_id": "revenue",
            "metric_name": "Revenue",
            "version": 1,
            "status": "certified",
            "owner": "Hala Nasser",
            "numerator": "SUM(erp_finance.commercial_invoice.amount_usd)",
            "denominator": None,
        },
        {
            "metric_id": "production_oil",
            "metric_name": "Oil production",
            "version": 1,
            "status": "certified",
            "owner": "Maya Fares",
            "numerator": "SUM(well_ops.production_daily.oil_bbl)",
            "denominator": None,
        },
    ]
    pack = {
        "dashboards": [
            {
                "id": "commercial",
                "tiles": [
                    {
                        "id": "kpis",
                        "type": "kpis",
                        "sql": "SELECT 'Gas revenue' AS label, 1 AS value, 'revenue' AS metric_id, 'local currency' AS how",
                    }
                ],
            }
        ]
    }
    found = conflicts.find(
        org, glossary=glossary, pack=pack, measure_file=gen.document(org)
    )
    rev = [c for c in found if c["metric"] == "revenue"]
    g = next(c for c in rev if c["kind"] == "glossary")
    assert (
        "commercial_invoice" in g["says"]
        and "revenue_allocation_monthly" in g["registry_says"]
    )
    assert "9 Nov 2026" in g["chosen"]
    assert any(c["kind"] == "tile_tag" and "Gas revenue" in c["says"] for c in rev)
    # the glossary and the registry agree on oil production: nothing to report
    assert not [c for c in found if c["metric"] == "production_oil"]
    # a hand edit of the measure file is a conflict
    edited = gen.document(org)
    edited["measures"][0]["table"] = "erp_finance.budget"
    assert any(
        c["kind"] == "measure_file"
        for c in conflicts.find(org, glossary=[], pack={}, measure_file=edited)
    )


def test_two_modules_defining_one_metric_differently_is_a_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = registry.seed_definitions

    def seeds(module):  # noqa: ANN001, ANN202
        out = real(module)
        if module.id == "commercial":
            out["revenue"] = MetricDef(
                id="revenue",
                module="commercial",
                name="Revenue",
                entity="commercial_invoice",
                expression="sum(amount_usd)",
                unit="currency",
                currency="USD",
            )
        return out

    monkeypatch.setattr(registry, "seed_definitions", seeds)
    org = shipped(ENERGY)
    c = next(x for x in org.seed_conflicts if x["metric"] == "revenue")
    assert (
        c["kind"] == "module_definitions"
        and org.metric("revenue").module == "executive"
    )


# --------------------------------------------------------------------------- versions (throw-away store)


def _org(tenant=ENERGY) -> registry.OrgMetrics:  # noqa: ANN001
    return registry.build(tenant, owners={})


def test_a_change_is_used_only_once_approved_and_the_old_version_stays(
    metric_store: None,
) -> None:
    org = _org()
    before = org.metric("operating_cost")
    proposed = MetricDef(
        **{
            **before.public(),
            "where": "cost_category <> 'royalties'",
            "status": "draft",
        }
    )
    v = store.propose(
        ENERGY.tenant_id,
        proposed,
        actor="u-ana",
        reason="exclude royalties",
        shipped=before,
    )
    assert v == 2
    org = _org()
    # proposed: still the old definition everywhere (compiler, measures)
    assert org.current("operating_cost").version == 1
    assert (
        "royalties"
        not in compiler.compile_sql(
            org, "operating_cost", start=date(2026, 1, 1), end=date(2026, 1, 31)
        ).sql
    )
    with pytest.raises(store.StoreError, match="waiting"):
        store.propose(
            ENERGY.tenant_id, proposed, actor="u-ana", reason="again", shipped=before
        )
    # two administrators, even in admin mode: the proposer does not approve (screen audit 20 Nov 2026)
    with pytest.raises(store.StoreError, match="someone other"):
        store.decide(ENERGY.tenant_id, "operating_cost", 2, actor="u-ana", approve=True, reason="",
                     mode="admin", owner="u-owner")
    store.decide(
        ENERGY.tenant_id,
        "operating_cost",
        2,
        actor="u-ben",
        approve=True,
        reason="",
        mode="admin",
        owner="u-owner",
    )
    org = _org()
    cur = org.current("operating_cost")
    assert (
        cur.version == 2 and cur.approver == "u-ben" and cur.effective_from is not None
    )
    assert (
        "royalties"
        in compiler.compile_sql(
            org, "operating_cost", start=date(2026, 1, 1), end=date(2026, 1, 31)
        ).sql
    )
    hist = org.versions["operating_cost"]
    assert [(x.version, x.status) for x in hist] == [(1, "retired"), (2, "approved")]
    assert (
        hist[0].metric.model_copy(update={"status": "approved"}) == before
    )  # the previous definition stays readable
    # a condition makes it no plain measure: the verification gate stops using it (unknown, never verified)
    assert "operating_cost" not in {d["measure"] for d in gen.measure_dicts(org)}


def test_separated_mode_needs_four_eyes(metric_store: None) -> None:
    org = _org(BANK)
    before = org.metric("ecl")
    v = store.propose(
        BANK.tenant_id,
        MetricDef(
            **{**before.public(), "name": "Expected credit loss", "status": "draft"}
        ),
        actor="u-a",
        reason="the full name",
        shipped=before,
    )
    with pytest.raises(store.StoreError, match="someone other") as e:
        store.decide(
            BANK.tenant_id,
            "ecl",
            v,
            actor="u-a",
            approve=True,
            reason="",
            mode="separated",
        )
    assert e.value.status == 403
    store.decide(
        BANK.tenant_id,
        "ecl",
        v,
        actor="u-b",
        approve=False,
        reason="keep the short name",
        mode="separated",
    )
    org = _org(BANK)
    assert (
        org.current("ecl").version == 1 and org.versions["ecl"][-1].status == "retired"
    )
    assert "turned down: keep the short name" in (org.versions["ecl"][-1].reason or "")


def test_the_verification_gate_reads_the_approved_definition(
    metric_store: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from auto_ontology.harness import measures

    monkeypatch.setattr(
        registry, "tenant_by_id", lambda tid: BANK if tid == BANK.tenant_id else None
    )
    assert (
        measures.lookup(
            type("C", (), {"tenant_id": BANK.tenant_id})(), "ead"
        ).value_column
        == "exposure_at_default"
    )
    org = _org(BANK)
    before = org.metric("ead")
    v = store.propose(
        BANK.tenant_id,
        MetricDef(
            **{
                **before.public(),
                "expression": "sum(outstanding_balance)",
                "status": "draft",
            }
        ),
        actor="u-a",
        reason="test a change",
        shipped=before,
    )
    registry.invalidate()
    assert (
        measures.load(BANK.tenant_id)["ead"].value_column == "exposure_at_default"
    )  # a draft is not used
    # an approved metric has a named owner
    with pytest.raises(store.StoreError, match="owner"):
        store.decide(BANK.tenant_id, "ead", v, actor="u-b", approve=True, reason="", mode="admin")
    store.decide(
        BANK.tenant_id, "ead", v, actor="u-b", approve=True, reason="", mode="admin", owner="u-owner"
    )
    registry.invalidate()
    assert measures.load(BANK.tenant_id)["ead"].value_column == "outstanding_balance"


def test_without_a_migrated_store_the_shipped_definitions_are_in_force(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy import create_engine

    monkeypatch.setattr(
        store,
        "engine_factory",
        lambda: create_engine("postgresql+psycopg://nobody@127.0.0.1:1/none"),
    )
    rows, state = store.read_versions(ENERGY.tenant_id)
    assert rows == [] and state == "unreachable"
    org = registry.build(ENERGY, owners={})
    assert org.store_state == "unreachable" and org.current("revenue").version == 1


@pytest.mark.parametrize("tenant", [QARNET, CEDARLINE], ids=lambda t: t.tenant_id)
def test_the_fpa_organisations_get_the_engines_pl_definitions(tenant) -> None:  # noqa: ANN001
    """budgeting_fpa/metrics.yaml registers the engine's own P&L subtotals over the contract, in each entity's
    currency; CAPEX and operating cash flow stay unregistered (not facts in the contract)."""
    org = shipped(tenant)
    ids = set(org.in_force())
    assert {"revenue", "ebitda", "opex", "net_profit", "cash", "net_debt", "headcount", "ebitda_margin"} <= ids
    assert not {"capex", "operating_cash_flow"} & ids
    s, e = compiler.period_bounds("2025")
    sql = compiler.compile_sql(org, "ebitda", start=s, end=e, dimensions=["legal_entity"]).sql
    assert "line IN ('revenue', 'cogs', 'personnel', 'other_opex')" in sql and "FROM pl_actual" in sql


def test_the_chat_gets_a_named_metric_in_the_warehouses_own_sql() -> None:
    """The chat writes SQL on warehouse tables: a registered metric it names comes with its definition there, the
    binding's projections substituted (the ledger's credit-signed amount reversed), never a contract column."""
    org = shipped(QARNET)
    rule = registry.chat_rule(org, "What was revenue per legal entity in FY2025?")
    assert "- Revenue: SELECT SUM((-j.amount_dc)) FROM erp_gl.journal_line AS j" in rule
    assert "(a.fpa_line) = 'revenue'" in rule and "a.stmt = 'PL'" in rule
    assert "EBITDA" not in rule  # only what the question names
    nl = registry.chat_rule(org, "Hoe ontwikkelde de netto schuld zich?")
    assert "- Net debt:" in nl and "balance_snapshot" in nl
    assert registry.chat_rule(org, "Who approved the budget?") == ""


def test_a_plain_binding_keeps_its_own_columns() -> None:
    rule = registry.chat_rule(shipped(ENERGY), "What was revenue last month?")
    assert "SUM((allocated_revenue_usd)) FROM erp_finance.revenue_allocation_monthly" in rule
