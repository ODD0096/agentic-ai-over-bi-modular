"""Realtime voice routes: who may open, end and feed a voice session, and for which organisation.

Behind the identity middleware, as in the app: nobody signed in gets 401; the config holds platform defaults only; a
session is bound to the organisation of the signed caller (the body names no organisation) and ended by its owner only;
the bridge is public to the middleware (the speech server cannot sign) and refuses with its own 401 without the key.
"""

from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.server import identity, tenancy
from auto_ontology.server.voice import bridge, grants, router as voice

SECRET = "s" * 40
KEY = "k" * 40
TENANT_OF = {"bank_user": "bank", "energy_user": "energy"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv(identity.SECRET_ENV, SECRET)
    monkeypatch.setenv("VOICE_BRIDGE_KEY", KEY)
    monkeypatch.setenv("VOICE_ENABLED", "true")
    monkeypatch.setenv("VOICE_MAX_PARALLEL_LOCAL", "4")
    grants.reset_for_tests()

    async def ready() -> str:
        return "ready"

    monkeypatch.setattr(voice, "engine_status", ready)
    monkeypatch.setattr(tenancy, "for_user",
                        lambda uid: SimpleNamespace(tenant_id=TENANT_OF[uid]) if uid in TENANT_OF else None)
    app = FastAPI()
    identity.install(app)
    app.include_router(voice.router, prefix="/api")
    return TestClient(app)


def _as(user: str) -> dict[str, str]:
    return identity.signed_headers(user)


def test_the_session_body_names_no_organisation_or_person() -> None:
    assert set(voice.SessionIn.model_fields) == {"conversation_id", "evidence", "agent_name"}
    assert list(inspect.signature(voice.voice_session_end).parameters) == ["session_id", "request"]


def test_nobody_signed_in_gets_401(client: TestClient) -> None:
    assert client.get("/api/voice/config").status_code == 401
    assert client.post("/api/voice/session", json={}).status_code == 401
    assert client.post("/api/voice/session/x/end").status_code == 401


def test_the_config_holds_platform_defaults_only(client: TestClient) -> None:
    for user in ("bank_user", "energy_user", "stranger"):
        got = client.get("/api/voice/config", headers=_as(user)).json()
        assert {k: got[k] for k in voice.DEFAULTS} == voice.DEFAULTS
        assert set(got) - set(voice.DEFAULTS) == {"enabled", "engine_status", "max_session_seconds"}


def test_a_session_is_bound_to_the_callers_organisation_and_ended_by_its_owner(client: TestClient) -> None:
    assert client.post("/api/voice/session", json={}, headers=_as("stranger")).status_code == 403

    r = client.post("/api/voice/session", json={"conversation_id": "c1"}, headers=_as("bank_user"))
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    s = grants.get(sid)
    assert (s.tenant_id, s.user_id) == ("bank", "bank_user")
    assert grants.verify(r.json()["grant"], "ws")["tid"] == "bank"

    # a member of another organisation cannot end it, nor can someone without one
    assert client.post(f"/api/voice/session/{sid}/end", headers=_as("energy_user")).status_code == 404
    assert client.post(f"/api/voice/session/{sid}/end", headers=_as("stranger")).status_code == 404
    assert grants.get(sid).status != "ended"
    ended = client.post(f"/api/voice/session/{sid}/end", headers=_as("bank_user"))
    assert ended.status_code == 200 and grants.get(sid).status == "ended"


def test_the_bridge_refuses_by_its_own_key_not_the_identity_middleware(client: TestClient,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    path = "/api/voice/bridge/v1/chat/completions"
    assert identity.is_public_path(path)
    r = client.post(path, json={"messages": [], "stream": True})
    assert r.status_code == 401 and r.json()["detail"] == "Not the speech server"
    r = client.post(path, json={"messages": [], "stream": True}, headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401 and r.json()["detail"] == "Not the speech server"
    # with the key but no grant: past both checks, and the Chief of Staff is never asked
    asked: list[object] = []
    monkeypatch.setattr(bridge, "_ask_chief", lambda *a: asked.append(a))
    r = client.post(path, json={"messages": [{"role": "user", "content": "hi"}], "stream": True},
                    headers={"Authorization": f"Bearer {KEY}"})
    assert r.status_code == 200 and asked == []
