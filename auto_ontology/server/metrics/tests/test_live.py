"""The metric registry against the live demo warehouses (spec 1.2 acceptance): every registered metric's compiled SQL
returns the figure of the dashboard card that shows it, per organisation; the chat's definition of revenue names the
table the dashboard reads. Skipped where the warehouses are not reachable."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.metrics import compiler
from auto_ontology.server.metrics.tests.conftest import BANK, CEDARLINE, ENERGY, QARNET, shipped


def _reachable(database: str) -> bool:
    try:
        from auto_ontology.server.packs import tenantdb

        tenantdb.query(database, "select 1 as one")
        return True
    except Exception:  # noqa: BLE001
        return False


def _close(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    a, b = float(a), float(b)
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


# (organisation, the dashboards' filters to check with): unfiltered, and one filter value per organisation
CASES = [
    (BANK, {}),
    (BANK, {"region": "GCC"}),
    (BANK, {"product": "Trade Finance"}),
    (ENERGY, {}),
    (ENERGY, {"division": "DIV-E"}),
]


@pytest.mark.parametrize(
    "tenant, filters", CASES, ids=lambda x: getattr(x, "tenant_id", None) or str(x)
)
def test_compiled_metric_equals_the_card_that_shows_it(
    tenant, filters, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: ANN001
    from auto_ontology.server.metrics import registry
    from auto_ontology.server.packs import dashboards as D, tenantdb

    if not _reachable(tenant.catalog_database):
        pytest.skip(f"warehouse {tenant.catalog_database} not reachable here")
    org = shipped(tenant)
    monkeypatch.setattr(registry, "for_tenant", lambda t: org)
    monkeypatch.setattr(D, "_results", {})
    pack = D.pack_for(tenant)
    period = D.default_period(pack)
    w = D.windows(D._asof(tenant, pack), period, pack.get("period_basis", "flow"))
    dashes: dict[str, dict] = {}
    checked = 0
    for mid, v in sorted(org.in_force().items()):
        m = v.metric
        if any(k not in m.dimensions for k in filters):
            continue  # an organisation-wide metric: its card under a filter is not this metric (reported as a gap)
        for s in m.shown_on:
            dash, tile_id, label = s.split("/")
            if dash not in dashes:
                dashes[dash] = D.dashboard(tenant, dash, period, filters)
            tile = next(t for t in dashes[dash]["tiles"] if t["id"] == tile_id)
            assert not tile.get("error"), (s, tile.get("error"))
            row = next((r for r in tile["rows"] if r["label"] == label), None)
            assert row is not None, f"{s}: no such card"
            for key, (a, b) in (
                ("value", ("cur_start", "cur_end")),
                ("prev", ("prev_start", "prev_end")),
            ):
                c = compiler.compile_sql(
                    org, mid, start=w[a], end=w[b], filters=filters
                )
                got = tenantdb.query(tenant.catalog_database, c.sql)[0]["value"]
                assert _close(row.get(key), got), (s, key, row.get(key), got)
            checked += 1
    assert checked >= (3 if filters else 4)


def test_chat_defines_revenue_by_the_table_the_dashboard_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from auto_ontology.server import tenancy
    from auto_ontology.server.chat import definitions
    from auto_ontology.server.metrics import registry
    from auto_ontology.server.packs import dashboards as D

    if not _reachable(ENERGY.catalog_database):
        pytest.skip("warehouse not reachable here")
    org = shipped(ENERGY)
    monkeypatch.setattr(registry, "for_tenant", lambda t: org)
    monkeypatch.setattr(tenancy, "for_user", lambda uid: ENERGY)
    monkeypatch.setattr(definitions, "_CACHE", {})
    monkeypatch.setattr(D, "_results", {})
    text = definitions.definition_answer("u-energy", "What is revenue?").text or ""
    assert (
        "erp_finance.revenue_allocation_monthly" in text
        and "commercial_invoice" not in text
    )
    assert "Metric registry" in text and "version 1" in text
    pack = D.pack_for(ENERGY)
    dash = D.dashboard(ENERGY, "executive", D.default_period(pack), {})
    tile = next(t for t in dash["tiles"] if t["id"] == "kpis")
    assert "erp_finance.revenue_allocation_monthly" in [
        x["table"] for x in tile["source_labels"]
    ]
    # the dashboard's own definition of revenue is the registry's too
    g = next(x for x in dash["glossary"] if x["metric_id"] == "revenue")
    assert g["registry"] and "revenue_allocation_monthly" in g["numerator"]


def test_only_an_administrator_changes_a_metric(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import HTTPException

    from auto_ontology.server import tenancy
    from auto_ontology.server.metrics import router

    monkeypatch.setattr(tenancy, "require", lambda request: ENERGY)
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: uid == "u-admin")

    class Req:
        def __init__(self, uid: str) -> None:
            self.headers = {tenancy.USER_HEADER: uid}

    with pytest.raises(HTTPException) as e:
        router._admin(Req("u-viewer"))  # type: ignore[arg-type]
    assert e.value.status_code == 403
    assert router._admin(Req("u-admin"))[1] == "u-admin"  # type: ignore[arg-type]
    with pytest.raises(HTTPException) as e:
        router.propose(
            ENERGY,
            "u-admin",
            "revenue",
            router.ProposeIn(changes={"id": "x"}, reason="rename it"),
        )
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        router.propose(
            ENERGY,
            "u-admin",
            "revenue",
            router.ProposeIn(changes={"expression": "sum(x)"}, reason="a bad column"),
        )
    assert e.value.status_code == 422 and "does not pass" in e.value.detail


# The FP&A metrics against the general ledger itself (not the binding): revenue, EBITDA and net debt by a hand-written
# query on the warehouse tables must equal the registry's compiled figure.
LEDGER = {
    "revenue": ("2025", "select sum(-j.amount_dc) as value from erp_gl.journal_line j join erp_master.gl_account a "
                        "using (acct_id) where a.fpa_line = 'revenue' and j.period_key like '2025-%'"),
    "ebitda": ("2025", "select sum(-j.amount_dc) as value from erp_gl.journal_line j join erp_master.gl_account a "
                       "using (acct_id) where a.fpa_line in ('revenue','cogs','personnel','other_opex') "
                       "and j.period_key like '2025-%'"),
    "net_debt": ("2026-10", "select sum(case when a.fpa_line in ('debt','facility') then b.closing_dc * -1 "
                            "when a.fpa_line = 'cash' then -b.closing_dc end) as value "
                            "from erp_gl.balance_snapshot b join erp_master.gl_account a using (acct_id) "
                            "where b.period_key = '2026-10'"),
}


@pytest.mark.parametrize("tenant", [QARNET, CEDARLINE], ids=lambda t: t.tenant_id)
@pytest.mark.parametrize("metric", sorted(LEDGER))
def test_an_fpa_metric_equals_the_general_ledger(tenant, metric) -> None:  # noqa: ANN001
    from auto_ontology.server.packs import tenantdb

    if not _reachable(tenant.catalog_database):
        pytest.skip(f"{tenant.catalog_database} is not reachable here")
    period, ledger_sql = LEDGER[metric]
    s, e = compiler.period_bounds(period)
    c = compiler.compile_sql(shipped(tenant), metric, start=s, end=e)
    got = tenantdb.query(tenant.catalog_database, c.sql)[0]["value"]
    want = tenantdb.query(tenant.catalog_database, ledger_sql)[0]["value"]
    assert _close(got, want), (metric, got, want)
