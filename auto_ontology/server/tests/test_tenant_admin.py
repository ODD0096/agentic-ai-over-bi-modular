# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Platform administrator vs organisation administrator (security review of 9 Nov 2026, P0).

An organisation's administrator administers their own tenant only; only a platform administrator (the operator, by
user id in PLATFORM_ADMIN_USER_IDS) may move people between organisations or list every organisation's people.
The requests go through the signed-identity middleware, as in the running app.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from auto_ontology.server import identity, tenancy
from auto_ontology.server.packs import admin as packs_admin

SECRET = "s" * 48

ROLES = {
    "platform": "admin",          # the operator, in the allow-list
    "bank_admin": "admin",        # organisation admin of the bank
    "energy_admin": "admin",      # organisation admin of the energy company
    "listed_viewer": "viewer",    # in the allow-list but not an admin: still not a platform admin
    "sneaky": "not_admin_really",
    "joined": "admin,viewer",
    "viewer": "viewer",
}
TENANT_OF = {
    "platform": "bank",
    "bank_admin": "bank",
    "energy_admin": "energy",
    "listed_viewer": "bank",
    "sneaky": "bank",
    "joined": "bank",
    "viewer": "energy",
}


class _T:
    def __init__(self, tid: str) -> None:
        self.tenant_id = tid
        self.display_name = tid.title()


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setenv("INTERNAL_IDENTITY_SECRET", SECRET)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", " platform , listed_viewer ")
    writes: list[tuple[str, str, str]] = []
    monkeypatch.setattr(tenancy, "_user_role", lambda uid: ROLES.get(uid))
    monkeypatch.setattr(tenancy, "_assigned_tenant", lambda uid: TENANT_OF.get(uid))
    monkeypatch.setattr(tenancy, "all_tenants", lambda: [_T("bank"), _T("energy")])
    monkeypatch.setattr(tenancy, "_app_users", lambda: [{"id": u, "email": f"{u}@x.example"} for u in ROLES])
    monkeypatch.setattr(tenancy, "_assignment_rows", lambda: [
        {"user_id": u, "tenant_id": t, "assigned_by": "initial mapping", "assigned_at": None} for u, t in TENANT_OF.items()])
    monkeypatch.setattr(tenancy, "_write_assignment", lambda u, t, a: writes.append((u, t, a)))
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)
    app = FastAPI()
    app.include_router(tenancy.router, prefix="/api")
    identity.install(app)
    return {"client": TestClient(app), "writes": writes}


def _as(uid: str) -> dict[str, str]:
    return identity.signed_headers(uid)


# ---------------------------------------------------------------------------------------------- the predicates


def test_role_must_be_exactly_admin(world: dict) -> None:
    assert tenancy.has_admin_role("admin")
    for role in ("not_admin_really", "admin,viewer", "Admin", " admin", "superadmin", "", None):
        assert not tenancy.has_admin_role(role), role
    assert not tenancy.is_org_admin("sneaky", "bank")
    assert not tenancy.is_org_admin("joined", "bank")
    assert not tenancy._is_admin("sneaky")


def test_org_admin_only_of_own_tenant(world: dict) -> None:
    assert tenancy.is_org_admin("bank_admin", "bank")
    assert not tenancy.is_org_admin("bank_admin", "energy")
    assert tenancy.is_org_admin("energy_admin", "energy")
    assert not tenancy.is_org_admin("energy_admin", "bank")
    assert not tenancy.is_org_admin("viewer", "energy")
    assert not tenancy.is_org_admin("", "bank")
    assert not tenancy.is_org_admin("bank_admin", None)
    # the compatibility name: their own organisation, never another
    assert tenancy._is_admin("bank_admin")
    assert not tenancy._is_admin("bank_admin", "energy")


def test_platform_admin_needs_allow_list_and_admin_role(world: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    assert tenancy.is_platform_admin("platform")
    assert not tenancy.is_platform_admin("listed_viewer")  # listed but not an admin
    assert not tenancy.is_platform_admin("bank_admin")  # an admin, not listed
    assert not tenancy.is_platform_admin("energy_admin")
    monkeypatch.delenv("PLATFORM_ADMIN_USER_IDS")
    assert not tenancy.is_platform_admin("platform")  # fail closed: nobody without the setting
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", "")
    assert not tenancy.is_platform_admin("platform")


def test_packs_admin_requires_admin_of_that_organisation(world: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    class Req:
        def __init__(self, uid: str) -> None:
            self.headers = {tenancy.USER_HEADER: uid}

    monkeypatch.setattr(tenancy, "require", lambda request: _T(TENANT_OF[request.headers[tenancy.USER_HEADER]]))
    tenant, uid = packs_admin._admin(Req("bank_admin"))
    assert (tenant.tenant_id, uid) == ("bank", "bank_admin")
    for who in ("sneaky", "joined", "viewer"):
        with pytest.raises(HTTPException) as exc:
            packs_admin._admin(Req(who))
        assert exc.value.status_code == 403
    # an administrator of another organisation who somehow resolves to this tenant is still refused
    monkeypatch.setattr(tenancy, "require", lambda request: _T("bank"))
    with pytest.raises(HTTPException):
        packs_admin._admin(Req("energy_admin"))


# ---------------------------------------------------------------------------------------------- the endpoints


def test_org_admin_cannot_reassign_themselves(world: dict) -> None:
    c = world["client"]
    r = c.put("/api/tenancy/assignments/bank_admin", json={"tenant_id": "energy"}, headers=_as("bank_admin"))
    assert r.status_code == 403
    r = c.put("/api/tenancy/assignments/viewer", json={"tenant_id": "bank"}, headers=_as("energy_admin"))
    assert r.status_code == 403
    assert world["writes"] == []


def test_org_admin_cannot_list_other_tenants_users(world: dict) -> None:
    c = world["client"]
    for who in ("bank_admin", "energy_admin", "sneaky", "viewer", "listed_viewer"):
        assert c.get("/api/tenancy/assignments", headers=_as(who)).status_code == 403, who


def test_platform_admin_can_list_and_assign(world: dict) -> None:
    c = world["client"]
    r = c.get("/api/tenancy/assignments", headers=_as("platform"))
    assert r.status_code == 200
    people = {p["user_id"]: p["tenant_id"] for p in r.json()["people"]}
    assert people["viewer"] == "energy" and people["bank_admin"] == "bank"
    r = c.put("/api/tenancy/assignments/viewer", json={"tenant_id": "bank"}, headers=_as("platform"))
    assert r.status_code == 200
    assert world["writes"] == [("viewer", "bank", "platform")]
    r = c.put("/api/tenancy/assignments/viewer", json={"tenant_id": "nope"}, headers=_as("platform"))
    assert r.status_code == 422


def test_unsigned_platform_admin_is_refused(world: dict) -> None:
    c = world["client"]
    r = c.put("/api/tenancy/assignments/viewer", json={"tenant_id": "bank"},
              headers={tenancy.USER_HEADER: "platform"})
    assert r.status_code == 401
    assert world["writes"] == []


# ---------------------------------------------------------------------------------------------- accounts (audit AD4)


@pytest.fixture()
def accounts(world: dict, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(tenancy, "_accounts", lambda: [
        {"id": u, "name": u.replace("_", " ").title(), "email": f"{u}@x.example", "role": r} for u, r in ROLES.items()])
    return world


def _ids(r) -> set[str]:  # noqa: ANN001
    return {a["id"] for a in r.json()["accounts"]}


def test_org_admin_of_a_never_sees_users_of_b(accounts: dict) -> None:
    c = accounts["client"]
    bank = {u for u, t in TENANT_OF.items() if t == "bank"}
    energy = {u for u, t in TENANT_OF.items() if t == "energy"}
    r = c.get("/api/tenancy/accounts", headers=_as("bank_admin"))
    assert r.status_code == 200
    assert _ids(r) == bank and not _ids(r) & energy
    r = c.get("/api/tenancy/accounts", headers=_as("energy_admin"))
    assert r.status_code == 200
    assert _ids(r) == energy and not _ids(r) & bank
    # the explicit platform view is refused to an organisation administrator
    assert c.get("/api/tenancy/accounts?scope=all", headers=_as("bank_admin")).status_code == 403


def test_platform_admin_defaults_to_own_organisation(accounts: dict) -> None:
    c = accounts["client"]
    r = c.get("/api/tenancy/accounts", headers=_as("platform"))
    assert r.status_code == 200
    body = r.json()
    assert body["scope"] == "organisation" and body["platform_admin"] is True
    assert body["organisation"]["tenant_id"] == "bank"
    assert all(a["tenant_id"] == "bank" for a in body["accounts"])
    # only the explicit scope shows every organisation, each account labelled with its organisation
    r = c.get("/api/tenancy/accounts?scope=all", headers=_as("platform"))
    assert r.status_code == 200
    assert _ids(r) == set(ROLES)
    assert {a["organisation"] for a in r.json()["accounts"]} == {"Bank", "Energy"}


def test_accounts_refused_to_non_admins(accounts: dict) -> None:
    c = accounts["client"]
    for who in ("viewer", "sneaky", "joined", "listed_viewer"):
        assert c.get("/api/tenancy/accounts", headers=_as(who)).status_code == 403, who
    assert c.get("/api/tenancy/accounts", headers={tenancy.USER_HEADER: "bank_admin"}).status_code == 401
    assert c.get("/api/tenancy/accounts?scope=nope", headers=_as("platform")).status_code == 422


# ---------------------------------------------------------------------------------------------- an organisation's own people


def test_only_an_org_admin_invites_or_removes(world: dict) -> None:
    """Screen audit 20 Nov 2026: organisation administrators invite and remove their own people; nobody else does."""
    c = world["client"]
    for who in ("viewer", "sneaky", "joined", "listed_viewer"):
        r = c.post("/api/tenancy/organisation/invitations", json={"email": "new@x.example"}, headers=_as(who))
        assert r.status_code == 403, who
        r = c.post("/api/tenancy/organisation/members/bank_admin/remove", json={"reason": "left the company"},
                   headers=_as(who))
        assert r.status_code == 403, who
        assert c.get("/api/tenancy/organisation/invitations", headers=_as(who)).status_code == 403, who


def test_an_org_admin_cannot_remove_outside_their_organisation(world: dict) -> None:
    c = world["client"]
    body = {"reason": "left the company"}
    # the energy administrator cannot reach a bank person
    assert c.post("/api/tenancy/organisation/members/sneaky/remove", json=body,
                  headers=_as("energy_admin")).status_code == 404
    # nobody removes themselves, and a reason is required
    assert c.post("/api/tenancy/organisation/members/bank_admin/remove", json=body,
                  headers=_as("bank_admin")).status_code == 409
    assert c.post("/api/tenancy/organisation/members/sneaky/remove", json={"reason": ""},
                  headers=_as("bank_admin")).status_code == 422
    # a platform administrator is not removed by an organisation's administrator
    assert c.post("/api/tenancy/organisation/members/platform/remove", json=body,
                  headers=_as("bank_admin")).status_code == 409


def test_an_invitation_needs_a_valid_address_and_role(world: dict) -> None:
    c = world["client"]
    assert c.post("/api/tenancy/organisation/invitations", json={"email": "nope"},
                  headers=_as("bank_admin")).status_code == 422
    assert c.post("/api/tenancy/organisation/invitations", json={"email": "a@b.example", "role": "owner"},
                  headers=_as("bank_admin")).status_code == 422
