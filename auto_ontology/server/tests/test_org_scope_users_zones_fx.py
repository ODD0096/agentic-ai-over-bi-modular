"""Organisation boundaries for people, groups, zones and display FX rates (production review, 9 Nov 2026).

No database: the tenancy, directory, zone and store reads are replaced."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from auto_ontology.server import tenancy
from auto_ontology.server.users import router as users
from auto_ontology.server.zones import router as zones

BANK = SimpleNamespace(tenant_id="bank", databases=lambda: ["bank_dw"])
ENERGY = SimpleNamespace(tenant_id="energy", databases=lambda: ["energy_dw"])
TENANT_OF = {"bank-admin": BANK, "bank-viewer": BANK, "energy-admin": ENERGY, "energy-viewer": ENERGY}
ASSIGN = [{"user_id": u, "tenant_id": t.tenant_id} for u, t in TENANT_OF.items()]


def _req(uid: str | None) -> Request:
    headers = [(tenancy.USER_HEADER.encode(), uid.encode())] if uid else []
    return Request({"type": "http", "method": "GET", "path": "/", "headers": headers, "query_string": b""})


@pytest.fixture(autouse=True)
def _tenancy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tenancy, "for_user", lambda uid: TENANT_OF.get(uid or ""))
    monkeypatch.setattr(tenancy, "is_platform_admin", lambda uid: uid == "platform")
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: uid in ("bank-admin", "energy-admin")
                        and TENANT_OF[uid].tenant_id == tid)
    monkeypatch.setattr(tenancy, "_assignment_rows", lambda: ASSIGN)
    monkeypatch.setattr(tenancy, "require", lambda request: _require(request))
    monkeypatch.setattr(users, "resolve_internal_user", lambda request, required=False: request.headers.get(
        tenancy.USER_HEADER))


def _require(request: Request) -> Any:
    t = TENANT_OF.get(request.headers.get(tenancy.USER_HEADER) or "")
    if t is None:
        raise HTTPException(403, "no organisation")
    return t


# --- people and groups -----------------------------------------------------------------------------------------

def _directory() -> dict[str, Any]:
    people = [{"id": u, "name": u, "email": f"{u}@x", "role": "viewer"} for u in TENANT_OF]
    groups = [
        {"id": "g-bank", "name": "Bank risk", "color": "#000", "role": "viewer", "users": [{"id": "bank-viewer"}]},
        {"id": "g-energy", "name": "Energy ops", "color": "#000", "role": "viewer", "users": [{"id": "energy-viewer"}]},
        {"id": "g-mixed", "name": "Mixed", "color": "#000", "role": "viewer",
         "users": [{"id": "bank-viewer"}, {"id": "energy-viewer"}]},
    ]
    return {"users": people, "groups": groups}


def test_owners_lists_only_your_own_organisation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(users.dal, "list_users_and_groups", _directory)
    ids = {o["id"] for o in users.list_owners(_req("bank-viewer"))["data"]}
    assert ids == {"bank-admin", "bank-viewer", "g-bank"}
    assert len(users.list_owners(_req("platform"))["data"]) == 7


def test_owners_needs_a_caller() -> None:
    with pytest.raises(HTTPException) as e:
        users.list_owners(_req(None))
    assert e.value.status_code == 401


def test_an_org_admin_sees_and_changes_only_their_groups(monkeypatch: pytest.MonkeyPatch) -> None:
    groups = {g["id"]: g for g in _directory()["groups"]}
    monkeypatch.setattr(users.dal, "list_groups", lambda: list(groups.values()))
    monkeypatch.setattr(users.dal, "get_group", lambda gid: groups.get(gid))
    monkeypatch.setattr(users, "_present", lambda g: g)
    assert [g["id"] for g in users.list_groups(_req("bank-admin"))["data"]] == ["g-bank"]
    for gid in ("g-energy", "g-mixed"):
        with pytest.raises(HTTPException) as e:
            users.get_group(_req("bank-admin"), gid)
        assert e.value.status_code == 404
        with pytest.raises(HTTPException) as e:
            users.delete_group(_req("bank-admin"), gid)
        assert e.value.status_code == 404


def test_an_org_admin_cannot_put_another_organisations_people_in_a_group() -> None:
    with pytest.raises(HTTPException) as e:
        users.create_group(_req("bank-admin"), users.GroupCreate(
            name="x", color="#0ea5e9", role="viewer", user_ids=["bank-viewer", "energy-viewer"]))
    assert e.value.status_code == 403


def test_a_viewer_is_not_a_group_admin() -> None:
    with pytest.raises(HTTPException) as e:
        users.list_groups(_req("bank-viewer"))
    assert e.value.status_code == 403


# --- zones -----------------------------------------------------------------------------------------------------

ZONES = [{"id": "z-bank"}, {"id": "z-energy"}, {"id": "z-both"}]
TOUCH = {"bank-db": {"z-bank", "z-both"}, "energy-db": {"z-energy", "z-both"}}


@pytest.fixture
def _zones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(zones, "_database_ids", lambda names: {"bank_dw": {"bank-db"}, "energy_dw": {"energy-db"}}
                        .get(names[0], set()))
    monkeypatch.setattr(zones, "_outside", lambda own: [d for d in ("bank-db", "energy-db") if d not in own])
    monkeypatch.setattr(zones.dal, "_zones_touching", lambda ids: sorted(set().union(*(TOUCH[i] for i in ids))))
    monkeypatch.setattr(zones.dal, "list_zones", lambda: ZONES)
    monkeypatch.setattr(zones.dal, "get_zone_by_id", lambda zid: {"id": zid})
    monkeypatch.setattr(zones.dal, "_databases_for_items", lambda items: ["energy-db" if "e" in i else "bank-db"
                                                                           for i in items])
    monkeypatch.setattr(zones.dal, "delete_zone", lambda zid: True)
    monkeypatch.setattr(zones.dal, "set_zone_enabled", lambda zid, on: {"id": zid})


def test_zones_list_is_limited_to_your_databases(_zones: None) -> None:
    assert {z["id"] for z in zones.list_zones(_req("bank-viewer"))["data"]} == {"z-bank", "z-both"}
    assert len(zones.list_zones(_req("platform"))["data"]) == 3
    with pytest.raises(HTTPException) as e:
        zones.get_zone("z-energy", _req("bank-viewer"))
    assert e.value.status_code == 404


def test_the_uid_in_the_url_is_ignored(_zones: None) -> None:
    out = zones.list_zones(_req("bank-viewer"), uid="energy-viewer")
    assert {z["id"] for z in out["data"]} == {"z-bank", "z-both"}


def test_zone_changes_need_the_right_admin(_zones: None) -> None:
    for caller, zid in (("bank-viewer", "z-bank"), ("bank-admin", "z-energy"), ("bank-admin", "z-both")):
        with pytest.raises(HTTPException):
            zones.delete_zone(zid, _req(caller))
    assert zones.delete_zone("z-bank", _req("bank-admin"))["data"]["id"] == "z-bank"
    assert zones.delete_zone("z-both", _req("platform"))["data"]["id"] == "z-both"
    with pytest.raises(HTTPException) as e:
        zones._require_manage(_req("bank-admin"), item_ids=["b1", "e1"])  # noqa: SLF001
    assert e.value.status_code == 403


def test_zone_reads_need_a_signed_caller(_zones: None) -> None:
    with pytest.raises(HTTPException) as e:
        zones.list_zones(_req(None))
    assert e.value.status_code == 401


# --- display FX rates ------------------------------------------------------------------------------------------

def test_fx_rates_are_per_organisation(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.ecl_dashboard import personal

    org = {("bank", "EGP"): {"currency": "EGP", "rate": 48.0, "source": "bank", "as_of": None, "set_by": "bank-admin"}}
    pegs = {"AED": {"currency": "AED", "rate": 3.6725, "source": "peg", "as_of": None, "set_by": "peg"}}

    def q(sql: str, args: tuple = (), one: bool = False) -> Any:
        if "fx_rate_org" in sql and "currency=%s" in sql:
            r = org.get((args[0], args[1]))
            return r
        if "fx_rate_org" in sql:
            return [v for (t, _), v in org.items() if t == args[0]]
        if "currency=%s" in sql:
            return pegs.get(args[0])
        return list(pegs.values())

    monkeypatch.setattr(personal.store, "_q", q)
    assert personal.fx_row("EGP", "bank")["rate"] == 48.0
    assert personal.fx_row("EGP", "energy") is None  # the bank's rate is not the energy company's
    assert personal.fx_row("AED", "energy")["rate"] == 3.6725  # official pegs are shared
    assert [r["currency"] for r in personal.fx_rates("bank")] == ["AED", "EGP"]
    assert [r["currency"] for r in personal.fx_rates("energy")] == ["AED"]
