# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""The forwarded identity is believed only with the gateway's signature (security review of 9 Nov 2026, P0)."""

from __future__ import annotations

import hashlib
import hmac
import time

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from auto_ontology.server import identity
from auto_ontology.server.identity import (
    INTERNAL_ADMIN_HEADER as ADMIN,
    INTERNAL_SIG_HEADER as SIG,
    INTERNAL_TS_HEADER as TS,
    INTERNAL_USER_HEADER as USER,
)

SECRET = "0123456789abcdef0123456789abcdef-test"


def _app() -> TestClient:
    app = FastAPI()

    @app.get("/who")
    def who(request: Request) -> dict:
        return {"user": identity.resolve_internal_user(request, required=False),
                "admin": request.headers.get(ADMIN)}

    @app.get("/api/health/live")
    def live() -> dict:
        return {"ok": True}

    identity.install(app)
    return TestClient(app)


def _sign(user: str, ts: int | str, admin: str = "", secret: str = SECRET) -> str:
    return hmac.new(secret.encode(), f"v1\n{user}\n{ts}\n{admin}".encode(), hashlib.sha256).hexdigest()


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("INTERNAL_IDENTITY_SECRET", SECRET)
    return _app()


def test_correctly_signed_identity_passes(client: TestClient) -> None:
    r = client.get("/who", headers=identity.signed_headers("u-1"))
    assert r.status_code == 200 and r.json() == {"user": "u-1", "admin": None}
    r = client.get("/who", headers=identity.signed_headers("u-1", admin=True))
    assert r.status_code == 200 and r.json() == {"user": "u-1", "admin": "1"}


def test_matches_the_frontend_contract(client: TestClient) -> None:
    ts = str(int(time.time()))
    r = client.get("/who", headers={USER: "u-1", TS: ts, SIG: _sign("u-1", ts)})
    assert r.status_code == 200 and r.json()["user"] == "u-1"


def test_no_identity_is_refused_except_on_public_paths(client: TestClient) -> None:
    # every request names a person (review of 11 Nov 2026, S5; roadmap spec 0.4)
    r = client.get("/who")
    assert r.status_code == 401 and r.json() == {"detail": "Sign in first."}
    assert client.get("/api/health/live").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    # a CORS preflight carries no data and no identity
    assert client.options("/who").status_code != 401
    # a look-alike of a public path is not public
    assert client.get("/api/healthz").status_code == 401


def test_unsigned_identity_is_rejected(client: TestClient) -> None:
    assert client.get("/who", headers={USER: "u-1"}).status_code == 401
    assert client.get("/who", headers={USER: "u-1", TS: str(int(time.time()))}).status_code == 401


def test_wrong_signature_is_rejected(client: TestClient) -> None:
    ts = str(int(time.time()))
    assert client.get("/who", headers={USER: "u-1", TS: ts, SIG: _sign("u-1", ts, secret="x" * 40)}).status_code == 401
    assert client.get("/who", headers={USER: "u-1", TS: ts, SIG: "00" * 32}).status_code == 401
    assert client.get("/who", headers={USER: "u-1", TS: ts, SIG: "not-hex-\xe9".encode("latin-1")}).status_code == 401


def test_other_users_signature_is_rejected(client: TestClient) -> None:
    signed = identity.signed_headers("victim")
    forged = {**identity.signed_headers("attacker"), USER: "victim"}
    assert client.get("/who", headers=signed).status_code == 200
    assert client.get("/who", headers=forged).status_code == 401


def test_stale_or_future_signature_is_rejected(client: TestClient) -> None:
    old = identity.signed_headers("u-1", now=time.time() - identity.MAX_SKEW_SECONDS - 5)
    future = identity.signed_headers("u-1", now=time.time() + identity.MAX_SKEW_SECONDS + 5)
    assert client.get("/who", headers=old).status_code == 401
    assert client.get("/who", headers=future).status_code == 401
    ts = "+" + str(int(time.time()))
    assert client.get("/who", headers={USER: "u-1", TS: ts, SIG: _sign("u-1", ts)}).status_code == 401


def test_admin_flag_is_covered_by_the_signature(client: TestClient) -> None:
    viewer = identity.signed_headers("u-1", admin=False)
    assert client.get("/who", headers={**viewer, ADMIN: "1"}).status_code == 401
    unclaimed = identity.signed_headers("u-1")
    assert client.get("/who", headers={**unclaimed, ADMIN: "1"}).status_code == 401
    assert client.get("/who", headers={ADMIN: "1"}).status_code == 401  # an admin claim with no user


def test_duplicate_identity_header_is_rejected(client: TestClient) -> None:
    h = identity.signed_headers("u-1")
    raw = [(k.encode(), v.encode()) for k, v in h.items()] + [(USER.encode(), b"u-2")]
    r = client.get("/who", headers=raw)
    assert r.status_code == 401


def test_without_a_secret_every_identity_is_refused(monkeypatch: pytest.MonkeyPatch,
                                                     caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv("INTERNAL_IDENTITY_SECRET", SECRET)
    signed = identity.signed_headers("u-1")
    for value in (None, "", "too-short"):
        if value is None:
            monkeypatch.delenv("INTERNAL_IDENTITY_SECRET")
        else:
            monkeypatch.setenv("INTERNAL_IDENTITY_SECRET", value)
        with caplog.at_level("ERROR"):
            c = _app()
        assert "INTERNAL_IDENTITY_SECRET" in caplog.text
        assert c.get("/who", headers=signed).status_code == 401
        assert c.get("/who").status_code == 401  # nobody: refused as well (spec 0.4)
        assert c.get("/api/health/live").status_code == 200
        with pytest.raises(identity.IdentityRejected):
            identity.signed_headers("u-1")
        caplog.clear()
