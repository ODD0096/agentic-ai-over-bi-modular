"""A throw-away database and two fictional organisations for the Work tests.

The Work tables are created in a database of their own (``work_test_<random>``), dropped at the end, so no test row
ever lands in the real ``platform_store`` (the ledger is append-only: rows there could not be removed). The
organisations, their people and administrators, the dashboard figures, documents and the model are stand-ins set
per test; the store, its triggers, the transactions and the runtime are the real ones on PostgreSQL.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from typing import Any

import psycopg
import pytest

from auto_ontology.server import tenancy

pytestmark = pytest.mark.skipif(not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL")

ORG_A, ORG_B = "org_alpha", "org_beta"


@dataclass(frozen=True)
class FakeTenant:
    tenant_id: str
    display_name: str
    modules: tuple[str, ...]
    catalog_database: str = "none"
    reporting_currency: str = "USD"
    source_databases: tuple[str, ...] = ()
    profile: dict[str, Any] = field(default_factory=dict)

    def databases(self) -> list[str]:
        return [self.catalog_database]


@dataclass
class World:
    members: dict[str, set[str]] = field(default_factory=dict)
    admins: set[str] = field(default_factory=set)
    facts: list[dict[str, Any]] = field(default_factory=list)
    data_version: str = "v1"
    docs: list[dict[str, Any]] = field(default_factory=list)
    readable: dict[str, set[str]] = field(default_factory=dict)  # chunk/document id -> users who may read it
    doc_versions: dict[str, tuple[str, str]] = field(default_factory=dict)  # document id -> (version, status)
    model_out: Any = None
    model_error: Exception | None = None
    data_fresh: bool = True
    setup_evidence: bool = False


@pytest.fixture(scope="session")
def work_db():
    name = f"work_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    yield name
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def world(work_db, monkeypatch):
    from auto_ontology.server.work import adapters, documents, evidence, gates, items, prework, runtime, store

    w = World()
    w.members = {ORG_A: {"ana", "ben", "cora", "dan", "admin_a"}, ORG_B: {"zed", "admin_b"}}
    w.admins = {"admin_a", "admin_b"}
    tenants = {ORG_A: FakeTenant(ORG_A, "Alpha Bank", ("credit_risk", "operations")),
               ORG_B: FakeTenant(ORG_B, "Beta Energy", ("operations",))}
    monkeypatch.setattr(tenancy, "DB", work_db)
    monkeypatch.setattr(tenancy, "_ready", True)
    monkeypatch.setattr(store, "_ready", False)
    from auto_ontology.server.fpa import store as fpa_store  # noqa: PLC0415

    monkeypatch.setattr(fpa_store, "_ready", False)
    monkeypatch.setattr(tenancy, "people_of", lambda t: frozenset(w.members.get(t, set())))
    monkeypatch.setattr(tenancy, "is_org_admin", lambda u, t: u in w.admins and u in w.members.get(t, set()))
    monkeypatch.setattr(tenancy, "_load", lambda t: tenants.get(t))
    # module access is deny-default (B-04): the world's members were granted its modules, as the transition did
    from auto_ontology.server.packs import admin as packs_admin  # noqa: PLC0415

    monkeypatch.setattr(packs_admin, "module_access", lambda t, m: (sorted(tenancy.people_of(t)), []))
    monkeypatch.setattr(items, "people", lambda t: {u: {"id": u, "name": u.title(), "email": f"{u}@example.test"}
                                                    for u in w.members.get(t, set())})
    monkeypatch.setattr(adapters, "items_for", lambda *a, **k: [])
    monkeypatch.setattr(adapters, "get", lambda *a, **k: None)
    monkeypatch.setattr(evidence, "data_version", lambda t: w.data_version)
    evidence._FIGURES.clear()

    def facts(t, u, module_id, variances=False):
        return [{**f, "source_version": w.data_version} for f in w.facts]

    monkeypatch.setattr(evidence, "dashboard_facts", facts)
    monkeypatch.setattr(evidence, "forecast_facts", lambda t, limit=4: [])
    real_setup = evidence.setup_facts
    monkeypatch.setattr(evidence, "setup_facts", lambda t, p, s: real_setup(t, p, s) if w.setup_evidence else [])
    real_inputs = evidence.step_inputs
    monkeypatch.setattr(evidence, "step_inputs", lambda t, p, d: real_inputs(t, p, d) if w.setup_evidence else [])

    def search(t, u, q, k=6):
        return [d for d in w.docs if u in w.readable.get(d["chunk_id"], set())][:k]

    def passage(t, u, chunk):
        d = next((d for d in w.docs if d["chunk_id"] == chunk), None)
        if not d or u not in w.readable.get(chunk, set()):
            return None
        return {**d, "text": d["excerpt"]}

    monkeypatch.setattr(documents, "search", search)
    monkeypatch.setattr(documents, "passage", passage)

    def readable(t, u, doc_id):
        d = next((d for d in w.docs if d["document_id"] == doc_id), None)
        if not d or u not in w.readable.get(doc_id, set()):
            return None
        version, status = w.doc_versions.get(doc_id, (d["version"], "active"))
        return {"document_id": doc_id, "title": d["title"], "filename": f"{doc_id}.pdf", "version": version,
                "revision_label": None, "classification": "internal", "effective_date": None, "status": status,
                "source_id": "src", "source_name": "Policies", "updated_at": None}

    monkeypatch.setattr(documents, "_readable", readable)

    def version_state(t, doc_id, version):
        d = next((d for d in w.docs if d["document_id"] == doc_id), None)
        if not d:
            return "withdrawn"
        cur, status = w.doc_versions.get(doc_id, (d["version"], "active"))
        if status != "active":
            return "withdrawn"
        return "current" if version in (None, cur) else "outdated"

    monkeypatch.setattr(documents, "version_state", version_state)

    def call(agent, system, user, schema):
        if w.model_error:
            raise w.model_error
        return w.model_out(user) if callable(w.model_out) else w.model_out

    monkeypatch.setattr(prework, "_call", call)
    monkeypatch.setattr(runtime, "wake", lambda: None)
    real = gates.REGISTRY["data_fresh"]
    monkeypatch.setitem(gates.REGISTRY, "data_fresh", gates.Check(
        real.name, real.label, real.params,
        lambda c, p: gates.Result(True, "fresh", "fresh") if w.data_fresh else gates.Result(False, "stale_data", "old")))
    store.ensure()
    fpa_store.ensure()
    with psycopg.connect(tenancy._dsn(work_db), autocommit=True) as c:  # each test starts empty (TRUNCATE is not a row
        tables = [r[0] for r in c.execute(  # change, so the append-only triggers do not apply in this throw-away database)
            "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename ~ '^(work_|process_|decision_|"
            "evidence_|document_|context_|agent_work_|gate_|fpa_)'")]
        c.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
    return w


def fact(label: str, text: str) -> dict[str, Any]:
    return {"source_type": "DASHBOARD_FIGURE", "source_system": "dashboards", "source_id": f"dash:{label}",
            "locator": f"dashboard:dash#kpi:{label}", "statement": text, "business_scope": {"dashboard": "Credit risk"},
            "method": {"kind": "DASHBOARD_QUERY"}, "as_of": "2026-10-31", "verification_state": "VERIFIED",
            "authority": "governed"}


def doc(chunk: str, document: str, text: str, *, suspect: bool = False, version: str = "1") -> dict[str, Any]:
    return {"chunk_id": chunk, "document_id": document, "title": f"Doc {document}", "version": version, "anchor": "p.1",
            "excerpt": text, "score": 0.9, "source": "Policies", "effective_date": None, "updated_at": None,
            "content_hash": f"h-{chunk}-{version}", "injection_suspect": suspect}


def run_worker(n: int = 20) -> None:
    from auto_ontology.server.work import runtime

    for _ in range(n):
        if not runtime.tick():
            break
