"""Pinning a chat visual to your own dashboard, and the dashboard grid.

The pin is checked end to end through the HTTP route with the stores replaced in memory: only the owner may pin, only
to a dashboard of the same organisation; the query must be an answer in the person's own conversation and recorded by
the server as run by the chat for them in this organisation; it is re-run read-only through ``tenantdb.query`` (never
a model); the layout of the grid is validated and kept. No database and no model are needed."""

from __future__ import annotations

import copy
import uuid
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from auto_ontology.server.packs import custom

ENERGY = SimpleNamespace(
    tenant_id="demo_mena_energy_001",
    catalog_database="demo_mena_energy_001",
    databases=lambda: ["demo_mena_energy_001", "azirra_sap_s4hana"],
)
BANK = SimpleNamespace(
    tenant_id="sahra_gulf_bank", catalog_database="mena_ecl", databases=lambda: ["mena_ecl"]
)
CONV = str(uuid.uuid4())
SQL = (
    "SELECT DATE_TRUNC('month', ci.invoice_date) AS invoice_month, COUNT(ci.invoice_id) AS invoice_count\n"
    "FROM demo_mena_energy_001.erp_finance.commercial_invoice AS ci\n"
    "WHERE ci.invoice_date >= DATE '2026-01-01' AND ci.invoice_date < DATE '2027-01-01'\n"
    "GROUP BY 1 ORDER BY invoice_month;"
)
ROWS = [
    {"invoice_month": "2026-01-01T00:00:00", "invoice_count": 17},
    {"invoice_month": "2026-02-01T00:00:00", "invoice_count": 16},
]
LINE = {"type": "line", "x": "invoice_month", "values": ["invoice_count"], "labels": {"invoice_count": "Invoices"}}


class Store:
    """user_dashboard rows in memory, behind the same _fetch rules as the real store."""

    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {}

    def add(self, tenant_id: str, owner: str, tiles: list[dict[str, Any]] | None = None, shared: bool = False) -> int:
        i = len(self.rows) + 1
        self.rows[i] = {"id": i, "tenant_id": tenant_id, "owner_id": owner, "title": f"D{i}", "shared": shared,
                        "tiles": tiles or [], "updated_at": None}
        return i


@pytest.fixture
def world(monkeypatch):
    store = Store()
    w = SimpleNamespace(store=store, tenant=ENERGY, uid="alice", queries=[], answers={}, ledger=set(),
                        analytics=set(), rows=ROWS)

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(custom, "_conn", lambda row_factory=None: FakeConn())

    def fetch(c, tenant, uid, dash_id, write):
        r = store.rows.get(dash_id)
        if r is not None and r["tenant_id"] != tenant.tenant_id:
            r = None
        if r is None or not (r["owner_id"] == uid or r["shared"]):
            raise HTTPException(404, "No such dashboard.")
        if write and r["owner_id"] != uid:
            raise HTTPException(403, "Only the person who made this dashboard can change it.")
        return copy.deepcopy(r)

    def change(tenant, uid, dash_id, fn):
        r = fetch(None, tenant, uid, dash_id, True)
        title, shared, tiles = fn(r)
        store.rows[dash_id].update(title=title, shared=shared, tiles=copy.deepcopy(tiles))
        return custom._summary(store.rows[dash_id], uid)

    monkeypatch.setattr(custom, "_fetch", fetch)
    monkeypatch.setattr(custom, "change", change)
    monkeypatch.setattr(custom, "_conversation_answers",
                        lambda conv, uid: [{"sql_code": s, "question": "Invoices per month in 2026?"}
                                           for s in w.answers.get((conv, uid), [])])
    monkeypatch.setattr(custom, "_ran_in_chat",
                        lambda tenant_id, uid, conv, sql: (tenant_id, uid, conv, sql) in w.ledger)
    monkeypatch.setattr(custom.tenancy, "require", lambda request: w.tenant)
    pack = {"filters": [], "dashboards": []}
    monkeypatch.setattr(custom.dashboards, "pack_for", lambda tenant: pack)
    monkeypatch.setattr(custom.dashboards, "default_period", lambda pack: "ytd")
    monkeypatch.setattr(custom.dashboards, "filter_values", lambda *a: {})
    monkeypatch.setattr(custom.dashboards, "period_values",
                        lambda *a: {"cur_start": date(2026, 1, 1), "cur_end": date(2026, 10, 31)})
    monkeypatch.setattr(custom.dashboards, "source_labels", lambda *a: {})
    monkeypatch.setattr(custom.dashboards, "pack_meta", lambda *a: {})
    monkeypatch.setattr(custom.dashboards, "period_label", lambda *a: "Year to date")
    monkeypatch.setattr(custom, "_names", lambda ids: {})
    monkeypatch.setattr(custom, "_warm", lambda *a: None)
    monkeypatch.setattr(custom.tenantdb, "tables",
                        lambda db: {"erp_finance.commercial_invoice"} if db == "demo_mena_energy_001" else set())

    def query(db, sql, **kw):
        w.queries.append((db, sql))
        return copy.deepcopy(w.rows)

    monkeypatch.setattr(custom.tenantdb, "query", query)

    def no_model(*a, **k):
        raise AssertionError("a pin must never call a model")

    monkeypatch.setattr(custom, "_ask_model", no_model)
    import auto_ontology.utils.llm_invoke as llm

    monkeypatch.setattr(llm, "get_llm_client", no_model)
    monkeypatch.setattr(llm, "invoke_with_structured_output", no_model)

    app = FastAPI()
    app.include_router(custom.router)
    w.client = TestClient(app, headers={custom.tenancy.USER_HEADER: "alice"})
    w.ran = lambda conv=CONV, uid="alice", tenant_id=ENERGY.tenant_id, sql=SQL: (
        w.answers.setdefault((conv, uid), []).append(sql), w.ledger.add((tenant_id, uid, conv, sql)))
    return w


def _pin(w, dash_id, sql=SQL, conv=CONV, visual=None, title="Invoices per month in 2026"):
    return w.client.post(f"/packs/custom-dashboards/{dash_id}/pins",
                         json={"conversation_id": conv, "sql": sql, "visual": visual or LINE, "title": title})


# ------------------------------------------------------------------------------------------------ pin


def test_pin_keeps_the_chat_query_and_re_runs_it_read_only(world) -> None:
    world.ran()
    d = world.store.add(ENERGY.tenant_id, "alice")
    res = _pin(world, d)
    assert res.status_code == 201, res.text
    tile = world.store.rows[d]["tiles"][0]
    assert tile["source"] == "chat" and tile["type"] == "line" and tile["conversation_id"] == CONV
    # the stored statement is the chat's own, on schema.table, without the trailing semicolon
    assert tile["sql"].startswith("SELECT DATE_TRUNC") and "FROM erp_finance.commercial_invoice" in tile["sql"]
    assert "demo_mena_energy_001." not in tile["sql"] and not tile["sql"].endswith(";")
    assert tile["question"] == "Invoices per month in 2026?"
    assert tile["snapshot"]["rows"] == [
        {"x": "2026-01-01", "value": 17, "series": "Invoices"},
        {"x": "2026-02-01", "value": 16, "series": "Invoices"},
    ]
    assert tile["layout"] == {"x": 0, "y": 0, "w": 4, "h": 6}
    # it ran on the organisation's own database, capped
    assert world.queries[-1][0] == "demo_mena_energy_001" and "LIMIT" in world.queries[-1][1]

    # the dashboard re-runs the same statement and draws the same figures
    world.queries.clear()
    world.rows = [*ROWS, {"invoice_month": "2026-03-01T00:00:00", "invoice_count": 20}]
    body = world.client.get(f"/packs/custom-dashboards/{d}").json()
    t = body["tiles"][0]
    assert t["live"] is True and t["source"] == "chat" and t["sources"] == ["erp_finance.commercial_invoice"]
    assert [r["value"] for r in t["rows"]] == [17, 16, 20]
    assert len(world.queries) == 1 and "erp_finance.commercial_invoice" in world.queries[0][1]


def test_only_the_owner_pins_and_only_in_the_same_organisation(world) -> None:
    world.ran()
    bobs = world.store.add(ENERGY.tenant_id, "bob", shared=True)
    assert _pin(world, bobs).status_code == 403
    other_org = world.store.add(BANK.tenant_id, "alice")
    assert _pin(world, other_org).status_code == 404
    assert world.queries == [] and world.store.rows[bobs]["tiles"] == []


def test_a_query_not_in_your_conversation_is_refused(world) -> None:
    d = world.store.add(ENERGY.tenant_id, "alice")
    world.ran(uid="bob")  # someone else's conversation holds it
    assert _pin(world, d).status_code == 404
    assert world.queries == []


def test_a_query_the_server_did_not_record_is_refused(world) -> None:
    """A message added to the conversation from the browser has no gateway record: it cannot be pinned."""
    d = world.store.add(ENERGY.tenant_id, "alice")
    forged = "SELECT invoice_id AS label, 1 AS value FROM demo_mena_energy_001.erp_finance.commercial_invoice"
    world.answers[(CONV, "alice")] = [forged]
    assert _pin(world, d, sql=forged).status_code == 409
    # recorded, but in another organisation
    world.ledger.add((BANK.tenant_id, "alice", CONV, forged))
    assert _pin(world, d, sql=forged).status_code == 409
    assert world.queries == []


def test_a_query_outside_the_organisation_catalog_is_refused(world) -> None:
    d = world.store.add(ENERGY.tenant_id, "alice")
    for sql in ("SELECT * FROM mena_ecl.public.loan_accounts",
                "SELECT * FROM erp_finance.commercial_invoice; DELETE FROM erp_finance.commercial_invoice",
                "SELECT pg_sleep(5) FROM erp_finance.commercial_invoice"):
        world.ran(sql=sql)
        res = _pin(world, d, sql=sql)
        assert res.status_code == 422, (sql, res.text)
    assert world.queries == []


def test_a_query_that_can_no_longer_be_read_shows_its_dated_snapshot(world, monkeypatch) -> None:
    world.ran()
    d = world.store.add(ENERGY.tenant_id, "alice")
    assert _pin(world, d).status_code == 201

    def broken(db, sql, **kw):
        raise RuntimeError("relation erp_finance.commercial_invoice does not exist")

    monkeypatch.setattr(custom.tenantdb, "query", broken)
    t = world.client.get(f"/packs/custom-dashboards/{d}").json()["tiles"][0]
    assert t["live"] is False and t["snapshot_at"]
    assert t["notice"].startswith(f"Snapshot of {t['snapshot_at'][:10]}")
    assert [r["value"] for r in t["rows"]] == [17, 16]


def test_chat_spec_maps_each_visual_honestly() -> None:
    cols = ["region", "ecl", "ead"]
    rows = [{"region": "North", "ecl": 1.5, "ead": 10.0}, {"region": "South", "ecl": 2.5, "ead": 20.0}]
    bars = custom.chat_spec(custom.ChatVisual(type="bar", x="region", values=["ecl"]), "ECL", cols, rows)
    assert bars["type"] == "bars"
    assert custom.chat_rows(bars, rows) == [{"label": "North", "value": 1.5}, {"label": "South", "value": 2.5}]
    two = custom.chat_spec(custom.ChatVisual(type="grouped-bar", x="region", values=["ecl", "ead"]), "", cols, rows)
    assert two["type"] == "table" and custom.chat_rows(two, rows) == rows
    one = [{"total_ecl": 4.0, "accounts": 12}]
    kpis = custom.chat_spec(custom.ChatVisual(type="table"), "", ["total_ecl", "accounts"], one)
    assert kpis["type"] == "table"
    kpis = custom.chat_spec(custom.ChatVisual(type="kpis", values=["total_ecl", "accounts"],
                                              format="currency"), "", ["total_ecl", "accounts"], one)
    assert custom.chat_rows(kpis, one) == [
        {"label": "Total ecl", "value": 4.0, "format": "money"},
        {"label": "Accounts", "value": 12, "format": "money"},
    ]
    with pytest.raises(ValueError):
        custom.chat_spec(custom.ChatVisual(type="bar", x="nope", values=["ecl"]), "", cols, rows)


# ------------------------------------------------------------------------------------------------ grid layout


def test_place_keeps_stored_places_and_flows_the_rest() -> None:
    tiles = [{"key": "k", "type": "kpis"}, {"key": "a", "type": "line"}, {"key": "b", "type": "bars"},
             {"key": "c", "type": "table", "layout": {"x": 0, "y": 20, "w": 6, "h": 4}}]
    out = {t["key"]: t["layout"] for t in custom.place(tiles)}
    assert out["k"] == {"x": 0, "y": 0, "w": 12, "h": 3}
    assert out["a"] == {"x": 0, "y": 3, "w": 4, "h": 6}
    assert out["b"] == {"x": 4, "y": 3, "w": 4, "h": 6}
    assert out["c"] == {"x": 0, "y": 20, "w": 6, "h": 4}
    # an invalid or overlapping stored place is replaced, never trusted
    out = custom.place([{"key": "a", "layout": {"x": 0, "y": 0, "w": 6, "h": 6}},
                        {"key": "b", "layout": {"x": 3, "y": 0, "w": 6, "h": 6}},
                        {"key": "c", "layout": {"x": 11, "y": 0, "w": 4, "h": 2}}])
    cells: set = set()
    for t in out:
        mine = custom._cells(t["layout"])
        assert not (mine & cells)
        cells |= mine


def test_apply_layout_validates_and_orders_by_the_grid() -> None:
    tiles = [{"key": "a"}, {"key": "b"}]
    out = custom.apply_layout(tiles, {"a": {"x": 0, "y": 6, "w": 12, "h": 3}, "b": {"x": 0, "y": 0, "w": 6, "h": 6}})
    assert [t["key"] for t in out] == ["b", "a"]
    for bad in ({"a": {"x": 8, "y": 0, "w": 6, "h": 3}},      # past the 12th column
                {"a": {"x": 0, "y": 0, "w": 0, "h": 3}},
                {"a": {"x": 0, "y": 0, "w": 6, "h": 40}},
                {"zz": {"x": 0, "y": 0, "w": 6, "h": 3}},
                {"a": {"x": 0, "y": 0, "w": 6, "h": 3}, "b": {"x": 3, "y": 1, "w": 6, "h": 3}}):
        with pytest.raises(ValueError):
            custom.apply_layout(tiles, bad)


def test_layout_is_saved_and_rendered(world) -> None:
    world.ran()
    d = world.store.add(ENERGY.tenant_id, "alice")
    assert _pin(world, d).status_code == 201
    key = world.store.rows[d]["tiles"][0]["key"]
    res = world.client.patch(f"/packs/custom-dashboards/{d}",
                             json={"layout": {key: {"x": 6, "y": 2, "w": 6, "h": 8}}})
    assert res.status_code == 200, res.text
    body = world.client.get(f"/packs/custom-dashboards/{d}").json()
    assert body["tiles"][0]["layout"] == {"x": 6, "y": 2, "w": 6, "h": 8}
    bad = world.client.patch(f"/packs/custom-dashboards/{d}", json={"layout": {key: {"x": 10, "y": 0, "w": 6, "h": 2}}})
    assert bad.status_code == 422
    # someone else's dashboard: no layout change
    bobs = world.store.add(ENERGY.tenant_id, "bob", shared=True)
    assert world.client.patch(f"/packs/custom-dashboards/{bobs}", json={"layout": {}}).status_code == 403
