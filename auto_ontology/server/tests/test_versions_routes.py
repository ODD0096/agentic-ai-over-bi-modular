"""Admin → versions: an administrator reads the history of their own organisation's agents, skills and tools.

The route takes no organisation from the request (``tenancy.require`` on the signed person, then
``tenancy.is_org_admin``), and the history is read by that organisation's id. Nobody signed in gets 401; a person
without an organisation 403; a member who is not an administrator 403; an administrator of another organisation sees
none of this one's versions of the same subject.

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

from auto_ontology.server import identity, tenancy, versions  # noqa: E402

TENANT_OF = {"bank_admin": "bank", "bank_member": "bank", "energy_admin": "energy"}
ADMINS = {("bank_admin", "bank"), ("energy_admin", "energy")}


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


def test_the_route_takes_no_organisation_from_the_request() -> None:
    assert list(inspect.signature(versions.versions).parameters) == ["subject", "request", "limit"]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    if SERVER is None:
        pytest.skip("no Postgres server reachable (POSTGRES_HOST)")
    name = f"versions_scope_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    monkeypatch.setenv(identity.SECRET_ENV, "s" * 40)
    monkeypatch.setattr(tenancy, "_dsn", lambda dbname: f"{SERVER}/{name}")
    monkeypatch.setattr(versions, "_ready", False)
    monkeypatch.setattr(versions, "_names", lambda tenant_id, ids: {})
    monkeypatch.setattr(tenancy, "for_user",
                        lambda uid: SimpleNamespace(tenant_id=TENANT_OF[uid]) if uid in TENANT_OF else None)
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: (uid, tid) in ADMINS)
    app = FastAPI()
    identity.install(app)
    app.include_router(versions.router, prefix="/api")
    yield TestClient(app)
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _history(client: TestClient, user: str, subject: str = "agent:cos"):  # type: ignore[no-untyped-def]
    return client.get("/api/admin/versions", params={"subject": subject}, headers=identity.signed_headers(user))


def test_an_administrator_reads_their_own_organisations_versions_only(client: TestClient) -> None:
    versions.record("bank", "agent:cos", {"model": {"before": "a", "after": "b"}}, "bank_admin", "bank change")
    versions.record("energy", "agent:cos", {"model": {"before": "a", "after": "c"}}, "energy_admin", "energy change")

    bank = _history(client, "bank_admin")
    assert bank.status_code == 200 and [v["reason"] for v in bank.json()["versions"]] == ["bank change"]
    energy = _history(client, "energy_admin")
    assert [v["reason"] for v in energy.json()["versions"]] == ["energy change"]


def test_401_unsigned_403_without_organisation_or_administration_422_bad_subject(client: TestClient) -> None:
    assert client.get("/api/admin/versions", params={"subject": "agent:cos"}).status_code == 401
    assert _history(client, "stranger").status_code == 403
    assert _history(client, "bank_member").status_code == 403
    assert _history(client, "bank_admin", "table:x").status_code == 422
