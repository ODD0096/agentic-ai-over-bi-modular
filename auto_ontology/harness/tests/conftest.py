"""Fixtures for harness tests that need the real Postgres + pgvector (skipped when it is not reachable).

Each test session gets its own throw-away schema (``harness_test_<hex>``) and drops it at the end; the production
schema ``harness_rag`` is never touched.
"""

from __future__ import annotations

import os
import uuid
from typing import Iterator

import psycopg
import pytest


def _dsn() -> str | None:
    try:
        from auto_ontology.infra.postgres import get_postgres_connection_string  # noqa: PLC0415

        dsn = get_postgres_connection_string()
        psycopg.connect(dsn, connect_timeout=3).close()
        return dsn
    except Exception:  # noqa: BLE001
        return None


@pytest.fixture(scope="session")
def pg_dsn() -> str:
    dsn = _dsn()
    if dsn is None:
        if os.environ.get(
            "HARNESS_REQUIRE_PG"
        ):  # CI / release runs: a missing database is a failure, not a skip
            pytest.fail("postgres not reachable and HARNESS_REQUIRE_PG is set")
        pytest.skip("postgres not reachable")
    return dsn


@pytest.fixture
def rag_schema(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    from auto_ontology.harness.rag import embed as embed_mod
    from auto_ontology.harness.tests.helpers import fake_embed

    name = f"harness_test_{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_SCHEMA", name)
    monkeypatch.setattr(embed_mod, "embed", fake_embed)
    monkeypatch.setattr(embed_mod, "model_name", lambda: "test-hash-256")
    try:
        yield name
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {name} CASCADE")  # noqa: S608 — generated test identifier
        os.environ.pop("FRONTIER_HARNESS_RAG_SCHEMA", None)
