"""Forecasts are published with the organisation's writer role, never as the superuser (review of 11 Nov 2026,
S6; roadmap spec 0.5).

A throw-away database and a throw-away login role on the configured Postgres server stand in for an organisation's
warehouse and its writer (the grants of scripts/provision_app_roles.sql: schema ``predictive`` owned by the role,
no CREATE in ``public``). Publishing works with the role, writes all rows in one transaction or none, cannot touch
another schema, and without the role fails cleanly: the run stays unpublished and the reason is logged. Skipped
when no server is reachable.
"""

from __future__ import annotations

import os
import secrets
import uuid
from datetime import date
from types import SimpleNamespace

import pytest

psycopg = pytest.importorskip("psycopg")

from auto_ontology.server.predict import forecasts  # noqa: E402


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
def warehouse():
    name = f"p0pub_{uuid.uuid4().hex[:8]}"
    role, password = f"{name}_writer", secrets.token_hex(16)
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
        c.execute(f'CREATE ROLE "{role}" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %s'.replace("%s", f"'{password}'"))
    with psycopg.connect(f"{SERVER}/{name}", autocommit=True) as c:
        c.execute(f'GRANT CONNECT ON DATABASE "{name}" TO "{role}"')
        c.execute(f'CREATE SCHEMA predictive AUTHORIZATION "{role}"')
        c.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    host_part = SERVER.split("@", 1)[1]
    yield SimpleNamespace(name=name, admin=f"{SERVER}/{name}", writer=f"postgresql://{role}:{password}@{host_part}/{name}")
    with psycopg.connect(SERVER + "/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        c.execute(f'DROP ROLE IF EXISTS "{role}"')


def _row(month: int, value: float | None = 1.0) -> dict:
    return {"forecast_run_id": 7, "prediction": "gas_output", "model_version": "v1", "prediction_as_of": date(2026, 10, 1),
            "target_date": date(2026, month, 1), "scenario_id": "base", "predicted_value": value, "lower_80": None,
            "upper_80": None, "lower_95": None, "upper_95": None, "unit": "MMSCF", "authorized_by": "approver"}


def _published(admin_dsn: str) -> list[tuple]:
    with psycopg.connect(admin_dsn) as c:
        if not c.execute("SELECT to_regclass('predictive.approved_forecast')").fetchone()[0]:
            return []
        return c.execute("SELECT target_date, predicted_value FROM predictive.approved_forecast ORDER BY 1").fetchall()


def test_publishing_works_with_the_writer_role(warehouse) -> None:
    forecasts.publish_rows(warehouse.writer, [_row(11), _row(12)])
    assert [r[0].month for r in _published(warehouse.admin)] == [11, 12]
    with psycopg.connect(warehouse.admin) as c:
        owner = c.execute("SELECT tableowner FROM pg_tables WHERE schemaname='predictive'").fetchone()[0]
    assert owner.endswith("_writer")


def test_all_rows_or_none(warehouse) -> None:
    forecasts.publish_rows(warehouse.writer, [_row(11)])
    bad = _row(12)
    bad["authorized_by"] = None  # NOT NULL: the whole run is refused
    with pytest.raises(psycopg.Error):
        forecasts.publish_rows(warehouse.writer, [_row(10), bad])
    assert [r[0].month for r in _published(warehouse.admin)] == [11]


def test_the_writer_cannot_write_outside_predictive(warehouse) -> None:
    with psycopg.connect(warehouse.writer) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("CREATE TABLE public.not_mine (x int)")


def test_without_the_writer_role_publishing_fails_cleanly(warehouse, monkeypatch, caplog) -> None:
    env = forecasts.WRITER_ENV_PREFIX + warehouse.name.upper()
    monkeypatch.delenv(env, raising=False)
    writes: list[tuple] = []

    def fake_q(sql, args=(), one=False):
        if sql.startswith("SELECT * FROM approved_forecasts"):
            return [_row(11)]
        writes.append((sql, args))
        return None

    monkeypatch.setattr(forecasts.store, "q", fake_q)
    tenant = SimpleNamespace(catalog_database=warehouse.name, tenant_id="t")
    with caplog.at_level("WARNING"):
        forecasts._publish(tenant, 7)
    assert env in caplog.text and "superuser" in caplog.text
    assert not [w for w in writes if "published_to" in w[0]]  # the run stays unpublished
    assert _published(warehouse.admin) == []

    monkeypatch.setenv(env, warehouse.writer)
    monkeypatch.setattr("auto_ontology.dal.connections.list_connections", lambda: [])  # no re-ingest in a test
    forecasts._publish(tenant, 7)
    assert [w for w in writes if "published_to" in w[0]]
    assert len(_published(warehouse.admin)) == 1
