# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Connection credentials are encrypted at rest (review of 11 Nov 2026, S6; roadmap spec 0.5).

The catalogue row of a connection holds no readable password: a test reads the row itself. A row from before is
sealed in place on its first read; without a key a password is refused rather than stored in plain text; a key
rotation keeps old rows readable. Needs a migrated database and skips without one; its rows carry a unique prefix
and are removed.

Every read here is of the test's own row (``get_connection``), never ``list_connections``: that reads, and would seal
with this test's throw-away key, every connection in the database.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import select  # noqa: E402

from auto_ontology.dal import connections as dal  # noqa: E402
from auto_ontology.dal import credential_crypto as crypto  # noqa: E402
from auto_ontology.dal import schema as s  # noqa: E402
from auto_ontology.dal.session import store  # noqa: E402

PASSWORD = "Tr0ub4dor&3-not-a-real-one"


@pytest.fixture(scope="module", autouse=True)
def require_schema():
    if not os.environ.get("POSTGRES_USER"):
        pytest.skip("POSTGRES_* not set")
    try:
        store().query_read("SELECT 1 FROM catalog_database LIMIT 1")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"auto_ontology schema unavailable (alembic upgrade head): {exc}")


@pytest.fixture(autouse=True)
def _only_our_row(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> None:
        raise AssertionError("list_connections would seal every real connection with the test key")

    monkeypatch.setattr(dal, "list_connections", refuse)


@pytest.fixture
def name(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(crypto.KEY_ENV, crypto.generate_key())
    monkeypatch.setattr(dal, "read_secret", lambda _name: None)  # no Vault in this test
    db = f"p0enc_{uuid.uuid4().hex[:10]}"
    yield db
    store().query_write(s.catalog_database.delete().where(s.catalog_database.c.name == db))


def _raw(db: str) -> str:
    rows = store().query_read(select(s.catalog_database.c.connection).where(s.catalog_database.c.name == db))
    return json.dumps(rows[0]["connection"])


def _conn(db: str) -> dict:
    return {"engine": "postgres", "host": "warehouse.example", "database": db, "user": "app", "password": PASSWORD}


def _listed(db: str) -> dict:
    return dal.get_connection(db)


def test_the_catalogue_row_holds_no_readable_password(name: str) -> None:
    dal.insert_connection(connection=json.dumps(_conn(name)), database_name=name)
    raw = _raw(name)
    assert PASSWORD not in raw and '"password"' not in raw
    assert crypto.ENVELOPE in raw and "warehouse.example" in raw  # the rest stays readable for listings
    assert _listed(name)["password"] == PASSWORD


def test_a_row_from_before_is_sealed_on_first_read(name: str) -> None:
    store().query_write(s.catalog_database.insert().values(name=name, connection=_conn(name)))
    assert PASSWORD in _raw(name)
    assert _listed(name)["password"] == PASSWORD
    assert PASSWORD not in _raw(name)


def test_without_a_key_a_password_is_refused(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(crypto.KEY_ENV)
    with pytest.raises(ValueError, match=crypto.KEY_ENV):
        dal.insert_connection(connection=json.dumps(_conn(name)), database_name=name)


def test_a_rotated_key_still_reads_old_rows(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    old = os.environ[crypto.KEY_ENV]
    dal.insert_connection(connection=json.dumps(_conn(name)), database_name=name)
    monkeypatch.setenv(crypto.KEY_ENV, f"{crypto.generate_key()},{old}")
    assert _listed(name)["password"] == PASSWORD


def test_a_wrong_key_makes_the_connection_unusable_not_readable(name: str, monkeypatch: pytest.MonkeyPatch,
                                                               caplog: pytest.LogCaptureFixture) -> None:
    dal.insert_connection(connection=json.dumps(_conn(name)), database_name=name)
    monkeypatch.setenv(crypto.KEY_ENV, crypto.generate_key())
    with caplog.at_level("ERROR"):
        assert dal.get_connection(name) is None
    assert name in caplog.text and PASSWORD not in caplog.text
