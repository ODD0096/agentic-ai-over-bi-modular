"""Admin → Agents → data objects: an administrator sees the tables and terms of their own organisation's warehouse.

The route takes no organisation or database from the request (``tenancy.require`` on the signed person, then
``tenancy.is_org_admin`` for that organisation). Nobody signed in gets 401; a person without an organisation 403; a
member who is not an administrator of it 403; an administrator of another organisation sees their own warehouse only.
"""

from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.server import agent_data, identity, tenancy

TENANTS = {"bank": SimpleNamespace(tenant_id="bank", catalog_database="bank_dw"),
           "energy": SimpleNamespace(tenant_id="energy", catalog_database="energy_dw"),
           "fresh": SimpleNamespace(tenant_id="fresh", catalog_database="")}
TENANT_OF = {"bank_admin": "bank", "bank_member": "bank", "energy_admin": "energy", "fresh_admin": "fresh"}
ADMINS = {("bank_admin", "bank"), ("energy_admin", "energy"), ("fresh_admin", "fresh")}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv(identity.SECRET_ENV, "s" * 40)
    monkeypatch.setattr(tenancy, "for_user", lambda uid: TENANTS[TENANT_OF[uid]] if uid in TENANT_OF else None)
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: (uid, tid) in ADMINS)
    monkeypatch.setattr(agent_data, "options",
                        lambda database: {"tables": [{"id": f"table:{database}.t"}], "ontology": []})
    app = FastAPI()
    identity.install(app)
    app.include_router(agent_data.router, prefix="/api")
    return TestClient(app)


PATH = "/api/admin/agents/data-objects"


def test_the_route_takes_no_organisation_or_database_from_the_request() -> None:
    assert list(inspect.signature(agent_data.data_objects).parameters) == ["request"]


def test_an_administrator_sees_their_own_warehouse_only(client: TestClient) -> None:
    got = client.get(PATH, params={"database": "energy_dw"}, headers=identity.signed_headers("bank_admin"))
    assert got.status_code == 200 and got.json()["tables"] == [{"id": "table:bank_dw.t"}]
    got = client.get(PATH, headers=identity.signed_headers("energy_admin"))
    assert got.json()["tables"] == [{"id": "table:energy_dw.t"}]
    # an organisation without a warehouse yet: nothing to pick
    assert client.get(PATH, headers=identity.signed_headers("fresh_admin")).json() == {"tables": [], "ontology": []}


def test_401_unsigned_403_without_organisation_or_administration(client: TestClient) -> None:
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=identity.signed_headers("stranger")).status_code == 403
    assert client.get(PATH, headers=identity.signed_headers("bank_member")).status_code == 403
