"""The versioned API behind the flag (G-1), and identity at the HTTP edge."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.harness import identity, runtime
from auto_ontology.harness.capabilities import register_all
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.router import router
from auto_ontology.harness.tests.helpers import BANK, ENERGY

H = {"x-auto-ontology-user-id": "u-1"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    tenants = {"u-1": ENERGY, "u-bank": BANK}
    real = identity.context_for_user
    monkeypatch.setattr(
        identity,
        "context_for_user",
        lambda uid, **kw: real(
            uid,
            conversation_id=kw.get("conversation_id"),
            tenant_lookup=tenants.get,
            admin_check=lambda u: False,
        ),
    )
    monkeypatch.setattr(runtime, "_gateway", register_all(Gateway()))
    return TestClient(app)


def test_flag_off_routes_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("FRONTIER_HARNESS_ENABLED", raising=False)
    assert client.get("/api/harness/v1/capabilities", headers=H).status_code == 404
    assert (
        client.post(
            "/api/harness/v1/invoke",
            headers=H,
            json={"capability_id": "data.sql_read", "input": {}},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/harness/v1/knowledge/evidence/" + "0" * 32, headers=H
        ).status_code
        == 404
    )
    assert (
        client.get("/api/harness/v1/capabilities").status_code == 404
    )  # 404 before identity: no probing
    malformed = client.post(
        "/api/harness/v1/invoke",
        headers={**H, "content-type": "application/json"},
        content=b"{not json",
    )
    assert malformed.status_code == 404  # flag checked before the body is read


def test_flag_on_lists_capabilities(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    monkeypatch.delenv("FRONTIER_HARNESS_RAG_ENABLED", raising=False)
    body = client.get("/api/harness/v1/capabilities", headers=H).json()
    by_id = {c["id"]: c for c in body}
    assert set(by_id) == {
        "data.sql_read",
        "ontology.search",
        "knowledge.search",
        "knowledge.fetch_evidence",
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
    assert all(c["authority"] == "read" for c in body)
    assert by_id["knowledge.search"]["available"] is False


def test_no_identity_is_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    assert client.get("/api/harness/v1/capabilities").status_code == 403
    assert (
        client.get(
            "/api/harness/v1/capabilities",
            headers={"x-auto-ontology-user-id": "u-unknown"},
        ).status_code
        == 403
    )


def test_body_cannot_choose_tenant(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    r = client.post(
        "/api/harness/v1/invoke",
        headers=H,
        json={
            "capability_id": "ontology.search",
            "input": {"query": "ebitda", "database": "bank_wh"},
        },
    )
    assert (
        r.status_code == 200
        and r.json()["status"] == "failed"
        and "database" in r.json()["error"]
    )
    r2 = client.post(
        "/api/harness/v1/invoke",
        headers=H,
        json={
            "capability_id": "ontology.search",
            "input": {"query": "ebitda"},
            "tenant_id": BANK.tenant_id,
        },
    )
    assert r2.status_code == 422  # unknown top-level field rejected outright
    r3 = client.post(
        "/api/harness/v1/invoke",
        headers=H,
        json={
            "capability_id": "ontology.search",
            "input": {"query": "ebitda"},
            "conversation_id": "someone-elses",
        },
    )
    assert (
        r3.status_code == 422
    )  # conversation ids are not taken from the body until they can be verified


def test_direct_api_call_cannot_run_sql(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-14: /invoke is not a chat turn, and nothing in the body can make it one."""
    from auto_ontology.harness import capabilities as caps

    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    touched: list[str] = []
    monkeypatch.setattr(caps, "pool_for", lambda db: touched.append(db))
    r = client.post(
        "/api/harness/v1/invoke",
        headers=H,
        json={"capability_id": "data.sql_read", "input": {"sql": "select 1"}},
    )
    assert r.status_code == 200 and r.json()["status"] == "denied"
    assert "direct_api" in r.json()["policy"]["reason"]
    for extra in (
        {"origin": "user_chat_turn"},
        {"invocation": {"origin": "user_chat_turn", "data_question": True}},
        {"turn_id": "t1"},
    ):
        r2 = client.post(
            "/api/harness/v1/invoke",
            headers=H,
            json={
                "capability_id": "data.sql_read",
                "input": {"sql": "select 1"},
                **extra,
            },
        )
        assert r2.status_code == 422, extra
        # the same names inside a capability input are reserved: refused on a capability that would otherwise run
        r3 = client.post(
            "/api/harness/v1/invoke",
            headers=H,
            json={
                "capability_id": "ontology.search",
                "input": {"query": "ebitda", **extra},
            },
        )
        assert r3.json()["status"] == "failed", extra
        assert next(iter(extra)) in r3.json()["error"], extra
    assert touched == []  # the warehouse was never reached
    listed = {
        c["id"]: c for c in client.get("/api/harness/v1/capabilities", headers=H).json()
    }
    assert listed["data.sql_read"]["available"] is False
    assert "chat message" in listed["data.sql_read"]["availability_reason"]
