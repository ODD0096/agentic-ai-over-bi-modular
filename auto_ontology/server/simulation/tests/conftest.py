"""Fixtures for the Scenario Simulation tests.

The FP&A store, the simulation tables, Work and the ledger live in the Work tests' throw-away database
(``work_test_<hex>``, dropped at the end of the session); the warehouse is the loaded demo warehouse of Qarnet Energy
Group (``qarnet_energy_group``), read through the module's binding exactly as the app reads it, read-only. The FP&A
store is seeded from the Qarnet plan fixture (the same seed as the demo), so the facts hold: actuals through 2026-10,
a draft rolling forecast with driver values 2026-11 … 2027-10. Skipped without PostgreSQL or without the warehouse.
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
from auto_ontology.server.work.tests.conftest import ORG_A, ORG_B, World, work_db, world  # noqa: F401 — fixtures

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)

QRN = "qarnet_energy_group"


def _warehouse_ready() -> bool:
    try:
        with psycopg.connect(tenancy._dsn(QRN), connect_timeout=5) as c:
            return bool(
                c.execute(
                    "SELECT 1 FROM information_schema.schemata WHERE schema_name='erp_master'"
                ).fetchone()
            )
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
def qrn(world, monkeypatch):  # noqa: F811
    """Qarnet Energy Group as an organisation of the test, its people with their fixture roles and scopes, the
    warehouse readable, the FP&A store seeded (settings, plans, drivers, templates). ``entity_user`` has an entity
    scope (oe-ups) only; ``bu_user`` a business-unit scope only."""
    if not _warehouse_ready():
        pytest.skip("the Qarnet demo warehouse is not loaded")
    from auto_ontology.server.fpa import data, model, seed
    from auto_ontology.server.fpa import store as fstore
    from auto_ontology.server.packs import tenantdb
    from auto_ontology.server.simulation import service
    from auto_ontology.server.simulation import store as sstore
    from auto_ontology.server.work import items, templates

    q = next(t for t in tenancy.SEED if t.tenant_id == QRN)
    tenants = {
        QRN: q,
        ORG_A: dataclasses.replace(
            q, tenant_id=ORG_A, display_name="Alpha", modules=("operations",)
        ),
        ORG_B: dataclasses.replace(
            q,
            tenant_id=ORG_B,
            display_name="Beta",
            modules=("operations", "budgeting_fpa"),
        ),
    }
    fx = seed.fixture(QRN)
    people = {uid(p["email"]): p for p in fx["people"]}
    world.members[QRN] = set(people) | {"admin_q", "outsider", "u-entity-ups"}
    world.members[ORG_B] = world.members.get(ORG_B, set()) | {"zed"}
    world.admins |= {"admin_q"}
    monkeypatch.setattr(tenancy, "_load", lambda t: tenants.get(t))
    monkeypatch.setattr(tenancy, "all_tenants", lambda: list(tenants.values()))
    monkeypatch.setattr(templates, "_tenant", lambda t: tenants[t])
    monkeypatch.setattr(
        items,
        "people",
        lambda t: {
            u: {
                "id": u,
                "name": (people.get(u) or {}).get("name", u),
                "email": (people.get(u) or {}).get("email", f"{u}@x.test"),
            }
            for u in world.members.get(t, set())
        },
    )

    def query(database: str, sql: str, **_: Any) -> list[dict[str, Any]]:
        with psycopg.connect(tenancy._dsn(database), row_factory=dict_row) as c:
            c.execute("SET TRANSACTION READ ONLY")
            return [
                {k: _plain(v) for k, v in r.items()}
                for r in c.execute(tenantdb.guard(sql)).fetchall()
            ]

    monkeypatch.setattr(tenantdb, "query", query)
    monkeypatch.setattr(sstore, "_ready", False)
    data.clear()
    model.clear()
    service.clear_memo()
    ids = {p["email"].lower(): u for u, p in people.items()}
    seed.seed_settings(QRN, fx)
    seed.seed_people(QRN, fx, ids)
    seed.seed_plans(QRN, fx)
    seed.seed_templates(QRN, "admin_q")
    with fstore.tx() as cur:
        cur.execute(
            "INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,'u-entity-ups',"
            "'fpa_analyst','test') ON CONFLICT DO NOTHING",
            (QRN,),
        )
        cur.execute(
            "INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,'u-entity-ups',"
            "'entity','oe-ups','test') ON CONFLICT DO NOTHING",
            (QRN,),
        )
    return {
        "tenant": QRN,
        "fixture": fx,
        "ids": ids,
        "tenants": tenants,
        "head": uid("hessa.almansoori@qarnet.example"),
        "analyst": uid("priya.raman@qarnet.example"),
        "controller": uid("omar.farouk@qarnet.example"),
        "cfo": uid("khalid.alsuwaidi@qarnet.example"),
        "bu_user": uid("saeed.alketbi@qarnet.example"),
        "auditor": uid("samira.qureshi@qarnet.example"),
        "entity_user": "u-entity-ups",
        "admin": "admin_q",
        "outsider": "outsider",
        "plan": seed.FORECAST_PLAN,
    }
