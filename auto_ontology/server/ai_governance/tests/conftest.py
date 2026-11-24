"""A throw-away database for the Step 03 governance tests (``gov_test_<random>``, dropped at the end): the prompt
revisions, aliases, eval runs, agent settings and the legacy override table live there, never in the real
``platform_store``. The organisations are stand-ins; the store, its triggers and transactions are the real ones."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from typing import Any

import psycopg
import pytest

from auto_ontology.server import tenancy

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)

ORG_A, ORG_B = "org_gov_a", "org_gov_b"


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    display_name: str
    modules: tuple[str, ...] = ("budgeting_fpa",)
    catalog_database: str = "none"
    profile: dict[str, Any] = field(default_factory=dict)

    def databases(self) -> list[str]:
        return [self.catalog_database]


TENANTS = {
    ORG_A: Tenant(ORG_A, "Qarnet Test Group"),
    ORG_B: Tenant(ORG_B, "Other Test Org", ("operations",)),
}
TABLES = (
    "prompt_revision",
    "prompt_revision_event",
    "prompt_active_alias",
    "agent_eval_run",
    "prompt_migration_report",
    "org_agent_setting",
    "agent_tool_denial",
    "org_prompt_override",
    "org_admin_audit",
    "ai_agent_run",
)


@pytest.fixture(scope="session")
def gov_db():
    name = f"gov_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    yield name
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def gov(gov_db, monkeypatch):
    from auto_ontology.server import agents_registry
    from auto_ontology.server.ai_governance import revisions
    from auto_ontology.server.packs import library

    monkeypatch.setattr(tenancy, "DB", gov_db)
    monkeypatch.setattr(tenancy, "_ready", True)
    monkeypatch.setattr(tenancy, "_load", lambda t: TENANTS.get(t))
    monkeypatch.setattr(library, "_ready", False)
    monkeypatch.setattr(agents_registry.STORE, "_ready", False)
    revisions._snapped.clear()
    revisions.ensure()
    library._ensure()
    agents_registry.STORE.ensure()
    with psycopg.connect(tenancy._dsn(gov_db), autocommit=True) as c:
        c.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY")
    return TENANTS
