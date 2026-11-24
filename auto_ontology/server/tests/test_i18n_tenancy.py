"""The Arabic dictionary belongs to one organisation and needs a signed-in person (review of 11 Nov 2026, S1;
roadmap spec 0.1).

- Without a person, every i18n route answers 401.
- A person of organisation A never receives a translation stored for organisation B, nor a row from before the
  boundary (no organisation); the curated words are served to everyone.
- The dictionary takes interface words only: a text over 120 characters or with a run of four or more digits is
  refused (not translated, not stored).

The SQL runs against a throw-away database on the configured Postgres server (POSTGRES_* in the environment); the
module is skipped when no server is reachable. The live ``ecl_narrator`` database is never touched.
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
from auto_ontology.server.ecl_dashboard import i18n, store  # noqa: E402

TENANT_OF = {"bank_user": "bank", "energy_user": "energy"}


def _server() -> str | None:
    host = os.environ.get("POSTGRES_HOST")
    if not host:
        return None
    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ.get("POSTGRES_PASSWORD", "")
    port = os.environ.get("POSTGRES_PORT", "5432")
    url = f"postgresql://{user}:{pw}@{host}:{port}"
    try:
        with psycopg.connect(url + "/postgres", connect_timeout=3):
            return url
    except Exception:  # noqa: BLE001
        return None


SERVER = _server()
pytestmark = pytest.mark.skipif(SERVER is None, reason="no Postgres server reachable (POSTGRES_HOST)")


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch):
    """A throw-away database standing in for ecl_narrator, with the dictionary as it was before the boundary."""
    name = f"p0_i18n_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    with psycopg.connect(f"{SERVER}/{name}", autocommit=True) as c:
        # the old shape: one row per English text, shared by every organisation
        c.execute("CREATE TABLE translation (src text PRIMARY KEY, ar text NOT NULL, origin text NOT NULL DEFAULT 'ai', "
                  "created_at timestamptz NOT NULL DEFAULT now())")
        c.execute("INSERT INTO translation (src, ar) VALUES ('Board pack for Noor Industries', 'legacy-ar')")
        c.execute("CREATE TABLE dialect_text (dialect text NOT NULL, gender text NOT NULL, src text NOT NULL, "
                  "out text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (dialect, gender, src))")
    monkeypatch.setattr(store, "_dsn", lambda dbname: f"{SERVER}/{name if dbname == 'ecl_narrator' else dbname}")
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(i18n, "_ready", False)
    monkeypatch.setattr(tenancy, "for_user",
                        lambda uid: SimpleNamespace(tenant_id=TENANT_OF[uid]) if uid in TENANT_OF else None)
    yield name
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def client(db: str) -> TestClient:
    app = FastAPI()
    app.include_router(i18n.router, prefix="/api")
    return TestClient(app)


def _as(user: str) -> dict[str, str]:
    return {tenancy.USER_HEADER: user}


@pytest.mark.parametrize("method,path,body", [
    ("get", "/api/i18n/dict", None),
    ("post", "/api/i18n/translate", {"texts": ["Settings"]}),
    ("post", "/api/i18n/to-english", {"text": "ما هو"}),
    ("post", "/api/i18n/dialect", {"texts": ["x"], "dialect": "ae"}),
])
def test_every_route_needs_a_person(client: TestClient, method: str, path: str, body) -> None:
    r = client.request(method, path, json=body)
    assert r.status_code == 401


def test_a_person_without_an_organisation_gets_nothing(client: TestClient) -> None:
    assert client.get("/api/i18n/dict", headers=_as("nobody")).status_code == 403


def test_one_organisation_never_receives_anothers_rows(client: TestClient) -> None:
    i18n._ensure()
    i18n._save("energy", {"Flaring volume": "حجم الحرق"})
    i18n._save("bank", {"Watchlist": "قائمة المراقبة"})

    bank = client.get("/api/i18n/dict", headers=_as("bank_user")).json()["entries"]
    energy = client.get("/api/i18n/dict", headers=_as("energy_user")).json()["entries"]

    assert bank.get("Watchlist") == "قائمة المراقبة" and "Flaring volume" not in bank
    assert energy.get("Flaring volume") == "حجم الحرق" and "Watchlist" not in energy
    # a row from before the boundary belongs to nobody and is served to nobody
    assert "Board pack for Noor Industries" not in bank and "Board pack for Noor Industries" not in energy
    # the curated interface words are everyone's
    assert bank["Settings"] == energy["Settings"] == i18n.SEED["Settings"]


def test_translate_reads_and_writes_only_the_callers_organisation(client: TestClient, monkeypatch) -> None:
    i18n._ensure()
    i18n._save("energy", {"Watchlist": "energy-only"})
    asked: list[list[str]] = []

    def fake_invoke(_llm, messages, _schema):
        import json

        texts = json.loads(messages[-1].content.split("\n", 1)[1])
        asked.append(texts)
        return i18n.Batch(translations=[f"ar:{t}" for t in texts])

    monkeypatch.setattr(i18n, "get_llm_client", lambda **_: SimpleNamespace(model_name="m"))
    monkeypatch.setattr(i18n, "invoke_with_structured_output", fake_invoke)

    out = client.post("/api/i18n/translate", headers=_as("bank_user"), json={"texts": ["Watchlist"]}).json()
    assert out["entries"] == {"Watchlist": "ar:Watchlist"}  # translated for the bank, not the energy company's row
    assert asked == [["Watchlist"]]
    with psycopg.connect(store._dsn("ecl_narrator")) as c:
        rows = c.execute("SELECT tenant_id, ar FROM translation WHERE src='Watchlist' ORDER BY tenant_id").fetchall()
    assert rows == [("bank", "ar:Watchlist"), ("energy", "energy-only")]


@pytest.mark.parametrize("text", [
    "x" * 121,                                     # longer than an interface phrase
    "Account 00143 is overdue",                    # a digit run of four or more
    "Noor Industries owes 1250000 since March",
])
def test_content_is_refused_not_stored(client: TestClient, monkeypatch, text: str) -> None:
    monkeypatch.setattr(i18n, "get_llm_client", lambda **_: pytest.fail("refused text reached the model"))
    out = client.post("/api/i18n/translate", headers=_as("bank_user"), json={"texts": [text]}).json()
    assert out == {"entries": {}, "refused": 1}
    with psycopg.connect(store._dsn("ecl_narrator")) as c:
        assert c.execute("SELECT count(*) FROM translation WHERE src=%s", (text,)).fetchone()[0] == 0


def test_interface_words_still_pass() -> None:
    assert i18n.acceptable("Stage 2 share") and i18n.acceptable("{0} of {1} accounts")
    assert not i18n.acceptable("x" * 121) and not i18n.acceptable("SGB-00143")


def test_the_legacy_row_survives_the_migration(client: TestClient) -> None:
    i18n._ensure()
    with psycopg.connect(store._dsn("ecl_narrator")) as c:
        assert c.execute("SELECT ar, tenant_id FROM translation WHERE src='Board pack for Noor Industries'").fetchone() \
            == ("legacy-ar", None)
