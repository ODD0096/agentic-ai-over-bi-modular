"""The frontend's own tables and the answer page belong to one organisation or person (review of 11 Nov 2026, S3
and S7; roadmap spec 0.3). Backend half; the frontend half is e2e/tests/safety-net.spec.ts.

- The SQL agent gets only the asker's organisation's acronyms and custom prompts, and none without one.
- A chat question's analytics row carries the asker's organisation.
- An answer's composed page is read only by the person who asked: another person gets 404; a page stored before
  owners were kept reads as not composed; nobody signed in gets 401; another person cannot overwrite it.

The SQL runs against a throw-away database on the configured Postgres server (POSTGRES_* in the environment);
skipped when none is reachable. The live databases are never touched.
"""

from __future__ import annotations

import os
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

psycopg = pytest.importorskip("psycopg")

from auto_ontology.server import tenancy  # noqa: E402
from auto_ontology.server.chat import conversation_dal, settings_dal  # noqa: E402
from auto_ontology.server.ecl_dashboard import personal, store  # noqa: E402

TENANT_OF = {"bank_user": "bank", "energy_user": "energy"}


def _server() -> str | None:
    host = os.environ.get("POSTGRES_HOST")
    if not host:
        return None
    url = (f"postgresql://{os.environ.get('POSTGRES_USER', 'postgres')}:{os.environ.get('POSTGRES_PASSWORD', '')}"
           f"@{host}:{os.environ.get('POSTGRES_PORT', '5432')}")
    try:
        with psycopg.connect(url + "/postgres", connect_timeout=3):
            return url
    except Exception:  # noqa: BLE001
        return None


SERVER = _server()
pytestmark = pytest.mark.skipif(SERVER is None, reason="no Postgres server reachable (POSTGRES_HOST)")


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch):
    name = f"p0_scope_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    url = f"{SERVER}/{name}"
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("CREATE SCHEMA frontend")
        c.execute("CREATE TABLE frontend.acronyms (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id text, "
                  "name text NOT NULL, description text NOT NULL DEFAULT '', created_at timestamptz DEFAULT now())")
        c.execute("CREATE TABLE frontend.prompts (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id text, "
                  "content text NOT NULL DEFAULT '')")
        c.execute("CREATE TABLE frontend.conversation_analytics (id uuid PRIMARY KEY, user_id text NOT NULL, "
                  "source text, question text, question_timestamp timestamptz, tenant_id text)")
        c.execute("INSERT INTO frontend.acronyms (tenant_id, name, description) VALUES "
                  "('bank', 'ECL', 'expected credit loss'), ('energy', 'MMSCF', 'million standard cubic feet'), "
                  "(NULL, 'OLD', 'from before the boundary')")
        c.execute("INSERT INTO frontend.prompts (tenant_id, content) VALUES ('bank', 'bank rules'), "
                  "('energy', 'energy rules'), (NULL, 'legacy rules')")
    for mod in (settings_dal, conversation_dal):
        monkeypatch.setattr(mod, "get_postgres_connection_string", lambda: url)
    monkeypatch.setattr(store, "_dsn", lambda dbname: f"{SERVER}/{name if dbname == 'ecl_narrator' else dbname}")
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(tenancy, "for_user",
                        lambda uid: SimpleNamespace(tenant_id=TENANT_OF[uid]) if uid in TENANT_OF else None)
    yield url
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_the_agent_gets_only_the_askers_glossary_and_prompts(db: str) -> None:
    assert [a["name"] for a in settings_dal.fetch_acronyms("bank")] == ["ECL"]
    assert [a["name"] for a in settings_dal.fetch_acronyms("energy")] == ["MMSCF"]
    assert settings_dal.fetch_custom_prompts("bank") == "bank rules"
    assert settings_dal.fetch_custom_prompts("energy") == "energy rules"
    # no organisation: nothing, and a row from before the boundary is nobody's
    assert settings_dal.fetch_acronyms(None) == [] and settings_dal.fetch_custom_prompts(None) == ""


def test_an_analytics_row_carries_the_askers_organisation(db: str) -> None:
    a = conversation_dal.create_stateless_analytics(user_id="energy_user", question="flaring?", source="api")
    b = conversation_dal.create_stateless_analytics(user_id="nobody", question="?", source="api")
    with psycopg.connect(db) as c:
        rows = dict(c.execute("SELECT id::text, tenant_id FROM frontend.conversation_analytics").fetchall())
    assert rows == {a: "energy", b: None}


@pytest.fixture
def client(db: str) -> TestClient:
    from auto_ontology.server.ecl_dashboard import router as ecl_router

    store._ensure()
    personal._ready = False  # another test module may have run it against another database
    personal._ensure()
    app = FastAPI()
    app.include_router(ecl_router.router, prefix="/api")
    return TestClient(app)


def _as(user: str) -> dict[str, str]:
    return {tenancy.USER_HEADER: user}


def test_an_answer_page_is_read_by_its_owner_only(client: TestClient) -> None:
    store.chat_page_save("m-1", "ECL by stage?", "root = Page([])", owner="bank_user")
    store.chat_page_save("m-legacy", "old", "root = Page([])")  # from before owners were kept

    mine = client.get("/api/openui/answer/m-1", headers=_as("bank_user"))
    assert mine.status_code == 200 and mine.json()["source"] == "root = Page([])"
    assert client.get("/api/openui/answer/m-1", headers=_as("energy_user")).status_code == 404
    assert client.get("/api/openui/answer/m-1").status_code == 401
    # not composed yet, or stored before owners: not composed, for anyone
    assert client.get("/api/openui/answer/m-none", headers=_as("bank_user")).json() == {"source": None, "applied": []}
    assert client.get("/api/openui/answer/m-legacy", headers=_as("energy_user")).json()["source"] is None


def test_another_person_cannot_overwrite_an_answer_page(db: str) -> None:
    store._ensure()
    store.chat_page_save("m-2", "q", "mine", owner="bank_user")
    store.chat_page_save("m-2", "q", "theirs", owner="energy_user")
    assert store._q("SELECT source, owner FROM chat_page WHERE message_id='m-2'", one=True) == \
        {"source": "mine", "owner": "bank_user"}
    # a page from before owners were kept is taken over by the person who composes it again
    store._q("INSERT INTO chat_page (message_id, question, source) VALUES ('m-3', 'q', 'old')")
    store.chat_page_save("m-3", "q", "new", owner="bank_user")
    assert store._q("SELECT source, owner FROM chat_page WHERE message_id='m-3'", one=True) == \
        {"source": "new", "owner": "bank_user"}
