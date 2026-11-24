"""People are named, never shown as a raw id or an e-mail (UI/UX audit PR1, AD6, H2)."""

from __future__ import annotations

import pytest

from auto_ontology.server import tenancy
from auto_ontology.server.work import items, permissions


def test_display_name_never_an_email() -> None:
    assert tenancy.display_name("Daan Kuipers", "daan.kuipers@cedarline.example") == "Daan Kuipers"
    # an e-mail stored as the name (the old bootstrap seed) gives way to the account's own e-mail's local part
    assert tenancy.display_name("admin@nvidia.com", "admin@sahragulfbank.example") == "Admin"
    assert tenancy.display_name("", "rania.aziz@demo.example") == "Rania Aziz"
    assert tenancy.display_name(None, "first_last-x@x.example") == "First Last X"
    assert "@" not in tenancy.display_name("someone@x.example", None)


@pytest.fixture()
def org(monkeypatch: pytest.MonkeyPatch) -> dict:
    names = {"nQ3VI9I1t8J9yBLmdE2HN2WbqtF4gAZY": {"id": "nQ3VI9I1t8J9yBLmdE2HN2WbqtF4gAZY", "name": "Daan Kuipers",
                                                     "email": "daan@x.example"}}
    calls: list[str] = []

    def roles_of(tenant_id: str, user_id: str) -> set[str]:
        calls.append(user_id)
        return {"head_fpa"}

    monkeypatch.setattr(permissions, "roles_of", roles_of)
    return {"names": names, "calls": calls}


def test_decisions_carry_name_and_role(org: dict) -> None:
    uid = "nQ3VI9I1t8J9yBLmdE2HN2WbqtF4gAZY"
    rows = [{"id": "d1", "actor_id": uid, "route_key": "approve"},
            {"id": "d2", "actor_id": uid, "route_key": "approve"},
            {"id": "d3", "actor_id": "agent:work_preparer", "route_key": "prepare"}]
    items.label_actors("org", rows, org["names"])
    assert rows[0]["actor_name"] == "Daan Kuipers"
    assert rows[0]["actor_role"] == "Head of FP&A"
    assert rows[1]["actor_role"] == "Head of FP&A"
    assert org["calls"] == [uid]  # one role lookup per person, not per row
    assert rows[2]["actor_name"] == "Agent work preparer" and rows[2]["actor_role"] is None
    assert all(r["actor_id"] not in r["actor_name"] for r in rows[:2])
