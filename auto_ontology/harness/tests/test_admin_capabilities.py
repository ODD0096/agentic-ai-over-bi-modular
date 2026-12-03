"""Admin → Tools shows the Chief of Staff capabilities; an administrator's switch-off is enforced in the gateway."""

from __future__ import annotations

import dataclasses
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.harness import admin_view, runtime
from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.tests.helpers import ENERGY, chat_ctx, ctx

SQL = {"sql": "select 1 as one"}


@pytest.fixture
def no_warehouse(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    touched: list[str] = []

    def pool_for(db: str):  # noqa: ANN202
        touched.append(db)
        raise RuntimeError("warehouse not reached in this test")

    monkeypatch.setattr(caps, "pool_for", pool_for)
    return touched


# --------------------------------------------------------------------------- enforcement in the gateway


def test_switched_off_is_refused_even_in_a_data_chat_turn(
    no_warehouse: list[str],
) -> None:
    gw = caps.register_all(
        Gateway(org_switch=lambda tenant, cap: cap != "data.sql_read")
    )
    r = gw.invoke(chat_ctx(gw), "data.sql_read", SQL)
    assert (
        r.status == "denied" and "switched off for your organisation" in r.policy.reason
    )
    assert no_warehouse == []
    listed = {c.id: c for c in gw.describe(chat_ctx(gw))}
    assert listed["data.sql_read"].available is False
    assert (
        listed["ontology.search"].available is True
        or "switched off" not in listed["ontology.search"].availability_reason
    )


def test_switching_on_never_loosens_the_sql_rule(no_warehouse: list[str]) -> None:
    gw = caps.register_all(Gateway(org_switch=lambda tenant, cap: True))
    for c in (ctx(), dataclasses.replace(ctx())):
        r = gw.invoke(c, "data.sql_read", SQL)  # direct_api: still not a chat turn
        assert r.status == "denied" and "direct_api" in r.policy.reason
    assert no_warehouse == []


def test_an_unreadable_setting_refuses(no_warehouse: list[str]) -> None:
    def broken(tenant: str, cap: str) -> bool:
        raise RuntimeError("settings store down")

    gw = caps.register_all(Gateway(org_switch=broken))
    r = gw.invoke(chat_ctx(gw), "data.sql_read", SQL)
    assert r.status == "denied" and "could not be read" in r.policy.reason


def test_the_switch_is_per_organisation(no_warehouse: list[str]) -> None:
    gw = caps.register_all(
        Gateway(org_switch=lambda tenant, cap: tenant != ENERGY.tenant_id)
    )
    from auto_ontology.harness.tests.helpers import BANK

    assert (
        "switched off"
        in gw.invoke(chat_ctx(gw, ENERGY), "data.sql_read", SQL).policy.reason
    )
    assert (
        "switched off"
        not in gw.invoke(chat_ctx(gw, BANK), "data.sql_read", SQL).policy.reason
    )


# --------------------------------------------------------------------------- what Admin → Tools shows


def test_catalogue_lists_the_five_capabilities_with_rules_and_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    monkeypatch.delenv("FRONTIER_HARNESS_RAG_ENABLED", raising=False)
    gw = caps.register_all(
        Gateway(org_switch=lambda tenant, cap: cap != "finance.verify")
    )
    cat = {c["id"]: c for c in admin_view.catalogue(ENERGY.tenant_id, gw=gw, used={})}
    assert set(cat) == {
        "data.sql_read",
        "knowledge.search",
        "knowledge.fetch_evidence",
        "ontology.search",
        "finance.verify",
        "metric.read",
        "forecast.read",
        "fpa.plan.read",
        "brain.read",
        "work.decisions.read",
        "variance.read",
        "scenario.preview",
        "memory.read",
        "web.search",
    }
    sql = cat["data.sql_read"]
    assert sql["authority"] == "read" and sql["chat_only"] and sql["rule_fixed"]
    assert "ADR-14" in sql["when"] and "own chat question about the data" in sql["when"]
    assert set(sql["refused_origins"]) == {
        "direct_api", "proactive", "background", "scheduled", "tile_analysis", "refresh", "agent_pipeline"
    }  # fmt: skip
    assert any("calls per chat turn" in x for x in sql["limits"]) and any(
        "rows" in x for x in sql["limits"]
    )
    assert sql["status"] == "on" and sql["usage"] == {
        "calls": 0,
        "denied": 0,
        "last_used": None,
    }
    assert (
        cat["knowledge.search"]["status"] == "off"
        and "FRONTIER_HARNESS_RAG_ENABLED" in cat["knowledge.search"]["status_reason"]
    )
    assert (
        cat["finance.verify"]["status"] == "switched_off"
        and cat["finance.verify"]["enabled_for_organisation"] is False
    )
    assert all(
        c["refused_origins"] == [] for k, c in cat.items() if k != "data.sql_read"
    )
    monkeypatch.delenv("FRONTIER_HARNESS_ENABLED")
    off = admin_view.catalogue(ENERGY.tenant_id, gw=gw, used={})
    assert {c["status"] for c in off} == {"off"}


def test_usage_comes_from_the_ledger_for_this_organisation_only(
    rag_schema: str, no_warehouse: list[str]
) -> None:
    from auto_ontology.harness.rag.store import record_call
    from auto_ontology.harness.tests.helpers import BANK

    gw = caps.register_all(Gateway(recorder=record_call))
    gw.invoke(ctx(), "data.sql_read", SQL)  # denied (direct_api)
    gw.invoke(ctx(), "data.sql_read", SQL)
    gw.invoke(ctx(BANK), "data.sql_read", SQL)
    used = admin_view.usage(ENERGY.tenant_id)
    assert used["data.sql_read"]["calls"] == 2 and used["data.sql_read"]["denied"] == 2
    assert used["data.sql_read"]["last_used"]
    assert set(used["data.sql_read"]) == {
        "calls",
        "denied",
        "last_used",
    }  # counts and a time, no payload


# --------------------------------------------------------------------------- the admin API, end to end


@pytest.fixture
def admin_api(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    from auto_ontology.server.packs import library

    tid = f"test_caps_{uuid.uuid4().hex[:8]}"
    tenant = SimpleNamespace(
        tenant_id=tid, display_name="Synthetic Test Org", modules=()
    )
    monkeypatch.setattr(library, "_admin", lambda request: (tenant, "admin-1"))
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    gw = caps.register_all(Gateway(org_switch=runtime.org_allows))
    monkeypatch.setattr(runtime, "_gateway", gw)
    app = FastAPI()
    app.include_router(library.router, prefix="/api")
    yield TestClient(app), tenant, gw
    with library._conn() as c:  # noqa: SLF001
        c.execute("DELETE FROM org_tool_setting WHERE tenant_id=%s", (tid,))


def _put(client: TestClient, cap: str, body: dict):  # noqa: ANN202
    return client.put(f"/api/packs/admin/library/tools/cap%3A{cap}", json=body)


def test_admin_switches_a_capability_off_and_the_gateway_refuses_it(
    admin_api, no_warehouse: list[str]
) -> None:  # noqa: ANN001
    client, tenant, gw = admin_api
    lib = client.get("/api/packs/admin/library").json()
    caps_by_id = {c["id"]: c for c in lib["capabilities"]}
    assert caps_by_id["data.sql_read"]["enabled_for_organisation"] is True
    r = _put(
        client, "data.sql_read", {"enabled": False, "reason": "Not during the audit"}
    )
    assert r.status_code == 200, r.text
    row = next(c for c in r.json()["capabilities"] if c["id"] == "data.sql_read")
    assert row["status"] == "switched_off" and row["enabled_for_organisation"] is False
    turn = gw.open_turn(
        dataclasses.replace(ctx(), tenant_id=tenant.tenant_id),
        message="how many rows per table",
    )
    refused = gw.invoke(turn, "data.sql_read", SQL)
    assert (
        refused.status == "denied"
        and "switched off for your organisation" in refused.policy.reason
    )
    # on again: the switch's refusal is gone, the chat-only rule is untouched
    assert (
        _put(
            client, "data.sql_read", {"enabled": True, "reason": "Audit finished"}
        ).status_code
        == 200
    )
    again = gw.invoke(turn, "data.sql_read", SQL)
    assert "switched off" not in again.policy.reason
    direct = gw.invoke(
        dataclasses.replace(ctx(), tenant_id=tenant.tenant_id), "data.sql_read", SQL
    )
    assert direct.status == "denied" and "direct_api" in direct.policy.reason


def test_admin_cannot_change_rules_through_the_switch(admin_api) -> None:  # noqa: ANN001
    client, _, _ = admin_api
    assert (
        _put(
            client,
            "data.sql_read",
            {"content_skill": "builtin:report:board", "reason": "try"},
        ).status_code
        == 422
    )
    assert (
        _put(client, "data.sql_read", {"reason": "no change given"}).status_code == 422
    )
    assert (
        _put(
            client, "data.write_anything", {"enabled": True, "reason": "unknown"}
        ).status_code
        == 404
    )
    assert _put(
        client, "data.sql_read", {"enabled": False, "reason": ""}
    ).status_code in (400, 422)
