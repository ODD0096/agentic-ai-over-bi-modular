"""Fixtures for the canonical project facade tests (Step 04).

The Work, FP&A and project tables live in the Work tests' throw-away database (``work_test_<hex>``, dropped at the end);
the warehouse is the loaded demo warehouse of **Qarnet Energy Group** (``qarnet_energy_group``), read read-only through
the module's binding exactly as the app reads it. People are the plan fixture's people (keyed by e-mail). Settings, roles,
data scopes, plan versions and the seven templates are seeded the way the demo seeds them; peers and scenario branches
are not needed here and are skipped. Skipped without PostgreSQL or without the Qarnet warehouse.
"""

from __future__ import annotations

import dataclasses
import os
import uuid
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from auto_ontology.server import tenancy
from auto_ontology.server.work.tests.conftest import ORG_A, ORG_B, World, work_db, world  # noqa: F401,F811 — fixtures
from modules.budgeting_fpa.tests.conftest import _plain, uid

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)

QRN = "qarnet_energy_group"


def _warehouse_ready() -> bool:
    try:
        with psycopg.connect(tenancy._dsn(QRN), connect_timeout=5) as c:
            return bool(
                c.execute(
                    "SELECT 1 FROM information_schema.schemata WHERE schema_name='erp_gl'"
                ).fetchone()
            )
    except Exception:  # noqa: BLE001
        return False


def key() -> str:
    return f"test-{uuid.uuid4().hex}"


@pytest.fixture
def qarnet(world, monkeypatch):  # noqa: F811
    """Qarnet as an organisation of the test, with its fixture people, roles and scopes, the warehouse readable and
    the FP&A store seeded (settings, plans, the seven templates)."""
    if not _warehouse_ready():
        pytest.skip("the Qarnet demo warehouse is not loaded")
    from auto_ontology.server.fpa import data, model, seed
    from auto_ontology.server.packs import tenantdb
    from auto_ontology.server.projects import store as pstore
    from auto_ontology.server.work import items, templates

    qrn = next(t for t in tenancy.SEED if t.tenant_id == QRN)
    tenants = {
        QRN: qrn,
        ORG_A: dataclasses.replace(
            qrn, tenant_id=ORG_A, display_name="Alpha", modules=("operations",)
        ),
        ORG_B: dataclasses.replace(
            qrn,
            tenant_id=ORG_B,
            display_name="Beta",
            modules=("budgeting_fpa",),
            catalog_database=QRN,
        ),
    }
    fx = seed.fixture(QRN)
    people = {uid(p["email"]): p for p in fx["people"]}
    world.members[QRN] = set(people) | {"admin_q", "outsider"}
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
    monkeypatch.setattr(pstore, "_ready", False)
    data.clear()
    model.clear()
    ids = {p["email"].lower(): u for u, p in people.items()}
    seed.seed_settings(QRN, fx)
    seed.seed_people(QRN, fx, ids)
    seed.seed_plans(QRN, fx)
    seed.seed_templates(QRN, "admin_q")
    # as on the live demo since 13 Nov 2026 (fpa/retire_legacy.py): the legacy fpa_* templates are retired; the
    # rebuilt pp_* Planning & Performance template is published through Work's own flow (projects/setup.py)
    from auto_ontology.server.projects import setup
    from auto_ontology.server.work import store as wstore

    wstore.q(
        "UPDATE process_template SET status='retired' WHERE tenant_id=%s AND code LIKE 'fpa\\_%%'",
        (QRN,),
    )
    setup.ensure_published(QRN, "admin_q")
    pstore.ensure()
    h = data.hierarchy(QRN)
    return {
        "tenant": QRN,
        "ids": ids,
        "entities": sorted(h["entities"]),
        "hierarchy": h,
        "head": uid("hessa.almansoori@qarnet.example"),
        "cfo": uid("khalid.alsuwaidi@qarnet.example"),
        "analyst": uid("priya.raman@qarnet.example"),
        "controller": uid("omar.farouk@qarnet.example"),
        "bu_owner": uid("saeed.alketbi@qarnet.example"),
        "steward": uid("arjun.menon@qarnet.example"),
        "auditor": uid("samira.qureshi@qarnet.example"),
        "tenants": tenants,
    }
