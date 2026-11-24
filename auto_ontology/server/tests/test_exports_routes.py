"""Canvas → Exports: a kept export is read only by the person who made it, in their own organisation.

The routes take neither the organisation nor the owner from the request (``exports._who``: the signed person, then
``tenancy.require``), and every query matches both. A member of another organisation, or another person of the same
organisation, gets an empty list and 404 on the file; nobody signed in gets 401; a person without an organisation 403.

The SQL runs against a throw-away database on the configured Postgres server (POSTGRES_* in the environment);
skipped when none is reachable. The live databases are never touched.
"""

from __future__ import annotations

import inspect
import os
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

psycopg = pytest.importorskip("psycopg")

from auto_ontology.server import exports, tenancy  # noqa: E402
from auto_ontology.server.work import store  # noqa: E402

TENANT_OF = {"bank_user": "bank", "bank_colleague": "bank", "energy_user": "energy"}


def _server() -> str | None:
    host = os.environ.get("POSTGRES_HOST")
    if not host:
        return None
    url = (f"postgresql://{os.environ.get('POSTGRES_USER', 'postgres')}:{os.environ.get('POSTGRES_PASSWORD', '')}"
           f"@{host}:{os.environ.get('POSTGRES_PORT', '5432')}")
    try:
        with psycopg.connect(url + "/postgres", connect_timeout=3):
            return url
    except Exception:  # noqa: BLE001
        return None


SERVER = _server()


def test_the_routes_take_no_organisation_or_owner_from_the_request() -> None:
    assert list(inspect.signature(exports.list_exports).parameters) == ["request", "limit"]
    assert list(inspect.signature(exports.download_export).parameters) == ["fid", "request"]
    assert list(inspect.signature(exports.keep_export).parameters) == ["request", "title", "format", "source"]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    if SERVER is None:
        pytest.skip("no Postgres server reachable (POSTGRES_HOST)")
    name = f"exports_scope_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    monkeypatch.setattr(tenancy, "_dsn", lambda dbname: f"{SERVER}/{name}")
    monkeypatch.setattr(tenancy, "_ready", False)
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(exports, "_ready", False)
    monkeypatch.setattr(tenancy, "for_user",
                        lambda uid: SimpleNamespace(tenant_id=TENANT_OF[uid]) if uid in TENANT_OF else None)
    app = FastAPI()
    app.include_router(exports.router, prefix="/api")
    yield TestClient(app)
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _as(user: str) -> dict[str, str]:
    return {tenancy.USER_HEADER: user}


def _keep(client: TestClient, user: str, title: str) -> int:
    r = client.post("/api/exports", params={"title": title, "format": "pdf"}, content=b"%PDF-1.4 " + title.encode(),
                    headers=_as(user))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_an_export_is_read_by_its_owner_only(client: TestClient) -> None:
    mine = _keep(client, "bank_user", "ECL by stage")
    theirs = _keep(client, "energy_user", "Flaring")

    listed = client.get("/api/exports", headers=_as("bank_user"))
    assert listed.status_code == 200 and [e["id"] for e in listed.json()["exports"]] == [mine]
    got = client.get(f"/api/exports/{mine}/file", headers=_as("bank_user"))
    assert got.status_code == 200 and got.content == b"%PDF-1.4 ECL by stage"

    # a member of another organisation: their own list only, and the file by its id is not there
    assert [e["id"] for e in client.get("/api/exports", headers=_as("energy_user")).json()["exports"]] == [theirs]
    assert client.get(f"/api/exports/{mine}/file", headers=_as("energy_user")).status_code == 404
    assert client.get(f"/api/exports/{theirs}/file", headers=_as("bank_user")).status_code == 404
    # another person of the same organisation sees neither
    assert client.get("/api/exports", headers=_as("bank_colleague")).json()["exports"] == []
    assert client.get(f"/api/exports/{mine}/file", headers=_as("bank_colleague")).status_code == 404


def test_nobody_signed_in_gets_401_and_nobody_without_an_organisation_403(client: TestClient) -> None:
    mine = _keep(client, "bank_user", "ECL by stage")
    for method, path in (("GET", "/api/exports"), ("GET", f"/api/exports/{mine}/file"),
                         ("POST", "/api/exports?title=x&format=pdf")):
        assert client.request(method, path, content=b"x").status_code == 401
        assert client.request(method, path, content=b"x", headers=_as("stranger")).status_code == 403
