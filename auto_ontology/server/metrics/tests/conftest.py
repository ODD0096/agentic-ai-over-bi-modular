"""Shared fixtures of the metric registry tests: the two demo organisations as shipped, and a throw-away database for
the version store (the live store database is never written)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest

from auto_ontology.server import tenancy
from auto_ontology.server.metrics import registry


def seed_tenant(tenant_id: str) -> tenancy.Tenant:
    return next(t for t in tenancy.SEED if t.tenant_id == tenant_id)


BANK = seed_tenant("sahra_gulf_bank")
ENERGY = seed_tenant("demo_mena_energy_001")
QARNET = seed_tenant("qarnet_energy_group")
CEDARLINE = seed_tenant("cedarline_group")


def shipped(tenant: tenancy.Tenant) -> registry.OrgMetrics:
    """The organisation's registry as its modules ship it (no stored versions, no glossary owners)."""
    return registry.build(tenant, stored=[], store_state="ok", owners={})


@pytest.fixture
def metric_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A throw-away database with the two registry tables (Alembic 5d2f8a1c7e40's shape, from dal/schema.py), wired
    into the store; dropped afterwards."""
    if not os.environ.get("POSTGRES_USER"):
        pytest.skip("POSTGRES_* not set")
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    from auto_ontology.dal.schema import METADATA, metric, metric_version
    from auto_ontology.dal.session import sqlalchemy_url
    from auto_ontology.server.metrics import store

    base = make_url(sqlalchemy_url())
    name = f"p1_metrics_{uuid.uuid4().hex[:10]}"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
    except Exception as e:  # noqa: BLE001
        admin.dispose()
        pytest.skip(f"cannot create a throw-away database here: {e}")
    eng = create_engine(base.set(database=name))
    METADATA.create_all(eng, tables=[metric, metric_version])
    monkeypatch.setattr(store, "engine_factory", lambda: eng)
    registry.invalidate()
    try:
        yield
    finally:
        registry.invalidate()
        eng.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
