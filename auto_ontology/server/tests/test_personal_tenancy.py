# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Business memories and the risk policy belong to one organisation (security review of 9 Nov 2026, P0).

A business memory saved for the bank is never returned to, or injected into a prompt for, the energy company,
and the other way round; the memory routes are scoped; a memory or policy without an organisation is never read.

The first group runs everywhere against a fake store that refuses any unscoped read of business memories. The
second group runs the real SQL against a throw-away Postgres when PERSONAL_TEST_PG is set to a server URL such as
postgresql://postgres:pw@host:5432 (it creates and uses a database ``ecl_narrator`` there: never point it at a
live server).
"""

from __future__ import annotations

import os
import re
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.server import tenancy
from auto_ontology.server.ecl_dashboard import personal, store

TENANT_OF = {"bank_user": "bank", "bank_admin": "bank", "energy_user": "energy", "energy_admin": "energy"}


def _for_user(user_id: str | None):
    tid = TENANT_OF.get(user_id or "")
    return SimpleNamespace(tenant_id=tid, persona_name=None) if tid else None


@pytest.fixture
def tenants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tenancy, "for_user", _for_user)


# ------------------------------------------------------------------ fake store (always runs)


class FakeStore:
    def __init__(self) -> None:
        self.business = [
            {"id": 1, "tenant_id": "bank", "text": "Board wants IFRS 9 stage tables first.", "kind": "format",
             "applies_to": ["chat", "visuals", "insights", "reports"], "status": "active", "enabled": True},
            {"id": 2, "tenant_id": "energy", "text": "Report flaring volumes in MMSCF.", "kind": "format",
             "applies_to": ["chat", "visuals", "insights", "reports"], "status": "active", "enabled": True},
            {"id": 3, "tenant_id": None, "text": "Legacy memory of unknown origin.", "kind": "other",
             "applies_to": ["chat", "visuals", "insights", "reports"], "status": "active", "enabled": True},
        ]
        self.sql: list[str] = []

    def q(self, sql: str, args: tuple = (), one: bool = False):
        self.sql.append(sql)
        if "FROM memory_business" in sql:
            assert re.search(r"tenant_id\s*=\s*%s", sql), f"unscoped read of business memories: {sql}"
            rows = [dict(r, scope="business") for r in self.business if r["tenant_id"] == args[0]]
            return rows[0] if one else rows
        if "FROM risk_policy" in sql:
            assert "tenant_id=%s" in sql, f"unscoped read of the risk policy: {sql}"
            return None if one else []
        return None if one else []


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, tenants: None) -> FakeStore:
    f = FakeStore()
    monkeypatch.setattr(store, "_q", f.q)
    monkeypatch.setattr(personal, "_ready", True)
    return f


@pytest.mark.parametrize("kind", ["chat", "insights", "report", "canvas"])
def test_skill_text_injects_only_the_readers_organisation(fake: FakeStore, kind: str) -> None:
    bank = personal.skill_text("bank_user", kind)
    energy = personal.skill_text("energy_user", kind)
    assert "IFRS 9 stage tables" in bank and "flaring" not in bank
    assert "flaring" in energy and "IFRS 9 stage tables" not in energy
    assert "Legacy memory" not in bank + energy


def test_an_explicit_tenant_wins_and_no_tenant_reads_no_business_memory(fake: FakeStore) -> None:
    assert "flaring" in personal.skill_text("bank_user", "chat", tenant_id="energy")
    for text in (personal.skill_text(None, "insights"), personal.skill_text("unassigned", "insights")):
        assert "Remembered preferences" not in text
    assert personal._active("unassigned", "chat") == []
    assert personal._active(None, "chat") == []


def test_skill_hash_and_persona_prompt_follow_the_tenant(fake: FakeStore) -> None:
    assert personal.skill_hash("bank_user", "insights") != personal.skill_hash("energy_user", "insights")
    assert "flaring" not in personal.persona_prompt("bank_user")


def test_policy_falls_back_to_the_defaults(fake: FakeStore) -> None:
    th = personal.thresholds("energy_user")
    assert {k: th[k] for k in personal.ORG_THRESHOLDS} == personal.ORG_THRESHOLDS
    assert personal.org_thresholds(None) == personal.ORG_THRESHOLDS


def test_a_business_memory_is_never_written_without_an_organisation(fake: FakeStore) -> None:
    assert personal._upsert("x", "business", "text", "other", "", "active", False, "manual", None) is None
    assert not any("INSERT INTO memory_business" in s for s in fake.sql)


# ------------------------------------------------------------------ real Postgres (PERSONAL_TEST_PG)

PG = os.environ.get("PERSONAL_TEST_PG")
# never the live compose database (its service is called "postgres"): these tests drop and recreate tables
needs_pg = pytest.mark.skipif(not PG or "@postgres:" in PG or "@postgres/" in PG,
                              reason="PERSONAL_TEST_PG (a throw-away Postgres server URL) is not set")


@pytest.fixture
def pg(monkeypatch: pytest.MonkeyPatch, tenants: None):
    base = PG.rstrip("/")
    monkeypatch.setattr(store, "_dsn", lambda dbname: f"{base}/{dbname}")
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(personal, "_ready", False)
    monkeypatch.setattr(personal, "_user_tenants", lambda ids: {u: TENANT_OF[u] for u in ids if u in TENANT_OF})
    store._ensure()
    # each test starts from empty tables (the throw-away server only)
    store._q("CREATE TABLE IF NOT EXISTS chat_page (message_id text PRIMARY KEY)")
    for table in ("memory_business", "memory_personal", "risk_policy", "personal_migration"):
        store._q(f"DROP TABLE IF EXISTS {table}")
    personal._ensure()
    return store._q


def _app() -> TestClient:
    app = FastAPI()
    app.include_router(personal.router)
    return TestClient(app)


def _h(user: str, admin: bool = False) -> dict[str, str]:
    h = {"x-auto-ontology-user-id": user}
    if admin:
        h["x-ecl-admin"] = "1"
    return h


@needs_pg
def test_pg_memory_saved_for_one_tenant_is_not_returned_or_injected_for_another(pg) -> None:
    c = _app()
    r = c.post("/me/memories", json={"scope": "business", "text": "Board wants stage tables first."}, headers=_h("bank_admin", True))
    assert r.status_code == 200, r.text
    assert r.json()["tenant_id"] == "bank"
    mid = r.json()["id"]

    assert [m["id"] for m in c.get("/me/memories", headers=_h("bank_user")).json()["business"]] == [mid]
    assert c.get("/me/memories", headers=_h("energy_user")).json()["business"] == []
    assert c.get("/me/memories", headers=_h("energy_admin", True)).json()["business"] == []

    assert "stage tables" in personal.skill_text("bank_user", "insights")
    assert "stage tables" not in personal.skill_text("energy_user", "insights")
    assert "stage tables" not in personal.skill_text("energy_user", "chat", tenant_id="energy")
    assert all(m["scope"] == "personal" for m in personal._active("energy_user"))

    # the other organisation's administrator can neither change nor delete it
    assert c.patch(f"/me/memories/business/{mid}", json={"text": "Hijacked"}, headers=_h("energy_admin", True)).status_code == 404
    assert c.delete(f"/me/memories/business/{mid}", headers=_h("energy_admin", True)).status_code == 404
    assert pg("SELECT text FROM memory_business WHERE id=%s", (mid,), one=True)["text"] == "Board wants stage tables first."
    # the same text may exist once per organisation
    r2 = c.post("/me/memories", json={"scope": "business", "text": "Board wants stage tables first."}, headers=_h("energy_admin", True))
    assert r2.status_code == 200 and r2.json()["tenant_id"] == "energy"
    # without an organisation, no business memory can be written
    assert c.post("/me/memories", json={"scope": "business", "text": "Nobody's."}, headers=_h("stranger", True)).status_code == 403


@needs_pg
def test_pg_risk_policy_is_one_row_per_tenant_with_defaults(pg) -> None:
    c = _app()
    custom = {k: v / 2 for k, v in personal.ORG_THRESHOLDS.items()}
    assert c.put("/me/policy", json=custom, headers=_h("bank_admin", True)).status_code == 200
    assert personal.org_thresholds("bank") == custom
    assert personal.org_thresholds("energy") == personal.ORG_THRESHOLDS
    assert c.get("/me/profile", headers=_h("energy_user")).json()["org_thresholds"] == personal.ORG_THRESHOLDS
    assert c.get("/me/profile", headers=_h("bank_user")).json()["org_thresholds"] == custom
    energy = {k: v * 2 for k, v in personal.ORG_THRESHOLDS.items()}
    assert c.put("/me/policy", json=energy, headers=_h("energy_admin", True)).status_code == 200
    assert c.put("/me/policy", json=custom, headers=_h("bank_admin", True)).status_code == 200  # update in place
    assert personal.org_thresholds("energy") == energy and personal.org_thresholds("bank") == custom
    assert pg("SELECT count(*) AS n FROM risk_policy", one=True)["n"] == 2


@needs_pg
def test_pg_backfill_assigns_legacy_rows_to_their_writers_tenant_only(pg) -> None:
    # legacy rows, as the shared table held them before the tenant column existed
    pg("DELETE FROM personal_migration")  # the throw-away database only: run the one-time backfill again
    ids = {}
    for who in ("bank_admin", "energy_admin", "someone_unassigned", ""):
        ids[who] = pg("INSERT INTO memory_business (text, created_by) VALUES (%s,%s) RETURNING id",
                      (f"legacy from {who or 'nobody'} {uuid.uuid4().hex[:6]}", who), one=True)["id"]
    pg("INSERT INTO risk_policy (id, thresholds, updated_by) VALUES (1, %s, 'energy_admin')",
       ('{"stage3_critical": 0.5}',))

    plan = personal.backfill_plan()
    assert plan["memories"] == {"bank": [ids["bank_admin"]], "energy": [ids["energy_admin"]]}
    assert sorted(plan["memories_unassigned"]) == sorted([ids["someone_unassigned"], ids[""]])
    assert plan["policies"] == {"energy": 1}

    personal._backfill_tenants()
    rows = {r["id"]: r["tenant_id"] for r in pg("SELECT id, tenant_id FROM memory_business")}
    assert rows[ids["bank_admin"]] == "bank" and rows[ids["energy_admin"]] == "energy"
    assert rows[ids["someone_unassigned"]] is None and rows[ids[""]] is None  # kept, never shown
    assert pg("SELECT count(*) AS n FROM memory_business", one=True)["n"] == 4  # nothing deleted
    assert personal.org_thresholds("energy") == {"stage3_critical": 0.5}
    assert personal.org_thresholds("bank") == personal.ORG_THRESHOLDS
    assert pg("SELECT result FROM personal_migration WHERE name=%s", (personal.BACKFILL,), one=True)["result"]["memories_unassigned"] == 2

    texts = personal.skill_text("bank_user", "chat")
    assert "legacy from bank_admin" in texts
    assert "legacy from energy_admin" not in texts and "legacy from someone_unassigned" not in texts
    assert "legacy from nobody" not in texts

    # it runs once: a row assigned later by hand is not re-labelled
    pg("UPDATE memory_business SET tenant_id=NULL WHERE id=%s", (ids["bank_admin"],))
    personal._backfill_tenants()
    assert pg("SELECT tenant_id FROM memory_business WHERE id=%s", (ids["bank_admin"],), one=True)["tenant_id"] is None


@needs_pg
def test_pg_learned_business_memory_belongs_to_the_learners_tenant(pg, monkeypatch: pytest.MonkeyPatch) -> None:
    learned = personal.Learned(memories=[personal.Candidate(text="Our committee wants stage 3 first.", kind="focus",
                                                            sensitive=False, scope="business")])
    monkeypatch.setattr(personal, "get_llm_client", lambda **_k: SimpleNamespace(model_name="m"))
    monkeypatch.setattr(personal, "invoke_with_structured_output", lambda *_a, **_k: learned)
    pg("INSERT INTO profile (user_id, learn_mode) VALUES ('energy_admin', 'auto') ON CONFLICT (user_id) DO UPDATE SET learn_mode='auto'")
    out = personal.learn("energy_admin", "Our committee always wants stage 3 first.", admin=True)
    assert out["pending"] and out["pending"][0]["tenant_id"] == "energy"
    assert pg("SELECT tenant_id FROM memory_business", one=True)["tenant_id"] == "energy"
