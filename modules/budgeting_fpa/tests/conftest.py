"""Fixtures for the Budgeting & FP&A integration tests.

The FP&A store, Work tables and the ledger live in the Work tests' throw-away database (``work_test_<hex>``, dropped at
the end); the warehouse is the loaded demo warehouse of Cedarline Group (``cedarline_group``, built by
``data/fixtures/generate.py``), read through the module's binding exactly as the app reads it, only without the
connector layer. People are stand-ins keyed by the plan fixture's e-mails. Skipped without PostgreSQL or without the
demo warehouse.
"""

from __future__ import annotations

import dataclasses
import math
import os
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from auto_ontology.server import tenancy
from auto_ontology.server.work.tests.conftest import ORG_A, ORG_B, World, work_db, world  # noqa: F401,F811 — fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL")

CDL = "cedarline_group"


def _warehouse_ready() -> bool:
    try:
        with psycopg.connect(tenancy._dsn(CDL), connect_timeout=5) as c:
            return bool(c.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name='erp_gl'").fetchone())
    except Exception:  # noqa: BLE001
        return False


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def uid(email: str) -> str:
    return "u-" + email.split("@")[0].replace(".", "-")


@pytest.fixture
def fpa(world, monkeypatch):  # noqa: F811
    """Cedarline Group as an organisation of the test, its people with their fixture roles and scopes, the warehouse
    readable, the FP&A store seeded (settings, plans, drivers, peers, the seven templates)."""
    if not _warehouse_ready():
        pytest.skip("the Cedarline demo warehouse is not loaded")
    from auto_ontology.server.fpa import data, model, seed
    from auto_ontology.server.packs import tenantdb
    from auto_ontology.server.work import items, templates

    cdl = next(t for t in tenancy.SEED if t.tenant_id == CDL)
    tenants = {CDL: cdl, ORG_A: dataclasses.replace(cdl, tenant_id=ORG_A, display_name="Alpha", modules=("operations",)),
               ORG_B: dataclasses.replace(cdl, tenant_id=ORG_B, display_name="Beta", modules=("operations",))}
    fx = seed.fixture(CDL)
    people = {uid(p["email"]): p for p in fx["people"]}
    world.members[CDL] = set(people) | {"admin_c", "outsider"}
    world.admins |= {"admin_c"}
    monkeypatch.setattr(tenancy, "_load", lambda t: tenants.get(t))
    monkeypatch.setattr(tenancy, "all_tenants", lambda: list(tenants.values()))
    monkeypatch.setattr(templates, "_tenant", lambda t: tenants[t])
    monkeypatch.setattr(items, "people", lambda t: {u: {"id": u, "name": (people.get(u) or {}).get("name", u),
                                                        "email": (people.get(u) or {}).get("email", f"{u}@x.test")}
                                                    for u in world.members.get(t, set())})

    def query(database: str, sql: str, **_: Any) -> list[dict[str, Any]]:
        with psycopg.connect(tenancy._dsn(database), row_factory=dict_row) as c:
            c.execute("SET TRANSACTION READ ONLY")
            return [{k: _plain(v) for k, v in r.items()} for r in c.execute(tenantdb.guard(sql)).fetchall()]

    monkeypatch.setattr(tenantdb, "query", query)
    data.clear()
    model.clear()
    ids = {p["email"].lower(): u for u, p in people.items()}
    seed.seed_settings(CDL, fx)
    seed.seed_people(CDL, fx, ids)
    seed.seed_plans(CDL, fx)
    seed.peers.seed(CDL, seed.ACTOR)
    seed.seed_templates(CDL, "admin_c")
    # these tests exercise the legacy W01–W07 engine (gates G1–G6, freeze and publish): the Planning & Performance
    # target-setting template (pp_targets_fy, Step 06) would be preferred for W01, so it is retired here
    from auto_ontology.server.work import store as wstore

    wstore.q("UPDATE process_template SET status='retired' WHERE tenant_id=%s AND code LIKE 'pp\\_%%'", (CDL,))
    head = uid("daan.kuipers@cedarline.example")
    seed.seed_scenarios(CDL, fx, head)
    return {"tenant": CDL, "fixture": fx, "ids": ids, "head": head, "analyst": uid("mei.tan@cedarline.example"),
            "controller": uid("tom.bakker@cedarline.example"), "owner_dist": uid("sara.elidrissi@cedarline.example"),
            "hr": uid("lina.haddad@cedarline.example"), "project": uid("ruben.dewit@cedarline.example"),
            "auditor": uid("joost.hermans@cedarline.example"), "publisher": head,
            "steward": uid("femke.dejong@cedarline.example"), "cfo": uid("iris.vermeulen@cedarline.example"),
            "tenants": tenants}
