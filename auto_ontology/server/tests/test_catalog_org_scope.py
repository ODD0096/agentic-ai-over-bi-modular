"""The inherited catalogue routers show each organisation only its own catalogue (review of 11 Nov 2026, S4;
roadmap spec 0.4).

Two organisations, each with a database, a schema, a table, a column and a term, written into the migrated
catalogue under a unique prefix and removed afterwards (the pattern of ``auto_ontology/dal/tests``). As the bank's
person: terms, search, exploration, connections, the catalogue tree and model export show nothing of the energy
company's database, and naming one of its objects is a 404. Needs a migrated database; skips without one.
"""

from __future__ import annotations

import os
import uuid
from types import SimpleNamespace

import pytest

pytest.importorskip("sqlalchemy")

from fastapi import Depends, FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from auto_ontology.dal import schema as s  # noqa: E402
from auto_ontology.dal.session import store  # noqa: E402
from auto_ontology.server import scope, tenancy  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def require_schema():
    if not os.environ.get("POSTGRES_USER"):
        pytest.skip("POSTGRES_* not set")
    try:
        store().query_read("SELECT 1 FROM catalog_database LIMIT 1")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"auto_ontology schema unavailable (alembic upgrade head): {exc}")


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch):
    prefix = f"p0s{uuid.uuid4().hex[:8]}"
    ids: dict[str, str] = {"prefix": prefix}

    def insert(table, **values):
        return store().query_write(table.insert().values(**values).returning(table.c.id))[0]["id"]

    for org in ("bank", "energy"):
        name = f"{prefix}_{org}"
        db = insert(s.catalog_database, name=name,
                    connection={"database": name, "engine": "postgres", "host": f"{org}.example"})
        sch = insert(s.catalog_schema, database_id=db, name="main")
        tab = insert(s.catalog_table, schema_id=sch, name=f"{prefix}_{org}_ledger")
        col = insert(s.catalog_column, table_id=tab, name=f"{prefix}_{org}_amount")
        term = insert(s.term, name=f"{prefix} {org} revenue", source="semantic")
        store().query_write(s.table__term.insert().values(table_id=tab, term_id=term))
        ids.update({f"{org}.db": db, f"{org}.schema": sch, f"{org}.table": tab, f"{org}.column": col,
                    f"{org}.term": term, f"{org}.name": name})

    people = {"bank_user": "bank", "energy_user": "energy"}
    monkeypatch.setattr(tenancy, "for_user", lambda uid: SimpleNamespace(
        tenant_id=people[uid], databases=lambda: [ids[f"{people[uid]}.name"]]) if uid in people else None)
    monkeypatch.setattr(tenancy, "people_of", lambda tid: frozenset(u for u, t in people.items() if t == tid))
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)
    monkeypatch.setattr(tenancy, "is_platform_admin", lambda uid: False)
    scope.invalidate()
    yield ids
    scope.invalidate()
    store().query_write(s.term.delete().where(s.term.c.name.like(f"{prefix}%")))
    store().query_write(s.catalog_database.delete().where(s.catalog_database.c.name.like(f"{prefix}%")))


@pytest.fixture
def client(world) -> TestClient:
    from auto_ontology.server.connections.router import router as connections
    from auto_ontology.server.datasources.router import router as datasources
    from auto_ontology.server.exploration.router import router as exploration
    from auto_ontology.server.model_interchange.router import router as model
    from auto_ontology.server.search.router import router as search
    from auto_ontology.server.terms.router import router as terms

    app = FastAPI()
    for r in (connections, datasources, exploration, model, search, terms):
        app.include_router(r, prefix="/api", dependencies=[Depends(scope.tenant_scope)])
    return TestClient(app)


BANK = {tenancy.USER_HEADER: "bank_user"}


def _names(payload) -> str:
    return repr(payload)


def test_terms_show_only_the_organisations_terms(client: TestClient, world) -> None:
    got = _names(client.get("/api/terms", params={"limit": 100}, headers=BANK).json())
    assert f"{world['prefix']} bank revenue" in got and "energy" not in got.replace(world["prefix"], "")
    assert client.get(f"/api/terms/{world['energy.term']}", headers=BANK).status_code == 404
    assert client.get(f"/api/terms/{world['bank.term']}", headers=BANK).status_code == 200


def test_search_finds_only_the_organisations_objects(client: TestClient, world) -> None:
    body = {"search_term": world["prefix"]}
    hits = client.post("/api/search/global-search", json=body, headers=BANK).json()["data"]
    assert hits, "the bank's own objects are found"
    assert not [h for h in hits if "energy" in repr(h)], hits
    counts = client.post("/api/search/global-search/count", json=body, headers=BANK).json()["data"]
    assert sum(counts.values()) == len(hits)


def test_exploration_refuses_the_other_organisations_objects(client: TestClient, world) -> None:
    for path in (f"/api/exploration/tables/{world['energy.table']}/details",
                 f"/api/exploration/terms/{world['energy.term']}/details",
                 f"/api/exploration/columns/{world['energy.column']}/details",
                 f"/api/exploration/graph?database_id={world['energy.db']}"):
        assert client.get(path, headers=BANK).status_code == 404, path
    assert client.get(f"/api/exploration/tables/{world['bank.table']}/details", headers=BANK).status_code == 200
    graph = repr(client.get("/api/exploration/graph", headers=BANK).json())
    assert world["energy.table"] not in graph


def test_connections_list_only_the_organisations_databases(client: TestClient, world) -> None:
    rows = client.get("/api/connections", headers=BANK).json()["data"]
    names = {r.get("database_name") for r in rows}
    assert world["bank.name"] in names and world["energy.name"] not in names
    # managing connections is for platform administrators
    assert client.delete(f"/api/connections/{world['bank.name']}", headers=BANK).status_code == 403


def test_the_catalogue_tree_and_export_stop_at_the_organisation(client: TestClient, world) -> None:
    assert client.get(f"/api/tables/{world['energy.schema']}", headers=BANK).status_code == 404
    assert client.get(f"/api/columns/{world['energy.table']}", headers=BANK).status_code == 404
    assert client.get(f"/api/columns/{world['bank.table']}", headers=BANK).status_code == 200
    assert client.post("/api/model/export", json={"databases": [world["energy.db"]]}, headers=BANK).status_code == 404


def test_without_an_organisation_nothing(client: TestClient) -> None:
    assert client.get("/api/terms", headers={tenancy.USER_HEADER: "stranger"}).status_code == 403
    assert client.get("/api/terms").status_code == 401
