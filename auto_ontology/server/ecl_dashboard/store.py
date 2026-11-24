"""Stored insights: one row per generation, in its own database (ecl_narrator).

A generation is keyed by tile and scope and stamped with the data version it was
made from. Opening a tile reads the latest row; Refresh only generates again when
the data version has changed.
"""

from __future__ import annotations

import json
import threading
from typing import Any

import psycopg
from psycopg.rows import dict_row

from . import data

_ready = False
_lock = threading.Lock()


def _dsn(dbname: str) -> str:
    from auto_ontology.server.tenancy import app_dsn_override  # noqa: PLC0415

    override = app_dsn_override(dbname)  # the store's own application login (roadmap spec 0.5)
    if override:
        return override
    base = data._dsn()
    return base.rsplit("/", 1)[0] + "/" + dbname


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        with psycopg.connect(_dsn("postgres"), autocommit=True) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname='ecl_narrator'").fetchone():
                c.execute("CREATE DATABASE ecl_narrator")
        with psycopg.connect(_dsn("ecl_narrator"), autocommit=True) as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS insight (
                    id bigserial PRIMARY KEY,
                    tile text NOT NULL,
                    region text NOT NULL,
                    product text NOT NULL,
                    period text NOT NULL,
                    as_of date NOT NULL,
                    data_version text NOT NULL,
                    payload jsonb NOT NULL,
                    generated_at timestamptz NOT NULL DEFAULT now()
                );
                CREATE INDEX IF NOT EXISTS insight_key ON insight (tile, region, product, period, as_of, generated_at DESC);
                CREATE TABLE IF NOT EXISTS custom_dashboard (
                    id bigserial PRIMARY KEY,
                    name text NOT NULL,
                    prompt text NOT NULL,
                    source text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now(),
                    updated_at timestamptz NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS suggestion (
                    key text PRIMARY KEY,
                    data_version text NOT NULL,
                    payload jsonb NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS chat_page (
                    message_id text PRIMARY KEY,
                    question text NOT NULL,
                    source text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now()
                );
                -- whose answer it is (roadmap spec 0.3); rows from before have none and are not served
                ALTER TABLE chat_page ADD COLUMN IF NOT EXISTS owner text;
            """)
        _ready = True


def latest(p: dict[str, Any], tile: str) -> dict[str, Any] | None:
    _ensure()
    with psycopg.connect(_dsn("ecl_narrator"), row_factory=dict_row) as c:
        row = c.execute(
            """SELECT id, data_version, payload, generated_at FROM insight
               WHERE tile=%s AND region=%s AND product=%s AND period=%s AND as_of=%s
               ORDER BY generated_at DESC LIMIT 1""",
            (tile, p["region"], p["product"], p["period"], p["asof"]),
        ).fetchone()
    return row


def save(p: dict[str, Any], tile: str, version: str, payload: dict[str, Any]) -> int:
    _ensure()
    with psycopg.connect(_dsn("ecl_narrator"), autocommit=True) as c:
        return c.execute(
            """INSERT INTO insight (tile, region, product, period, as_of, data_version, payload)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (tile, p["region"], p["product"], p["period"], p["asof"], version, json.dumps(payload, default=str)),
        ).fetchone()[0]


def _q(sql: str, args: tuple = (), one: bool = False):
    _ensure()
    with psycopg.connect(_dsn("ecl_narrator"), row_factory=dict_row, autocommit=True) as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def dashboards() -> list[dict[str, Any]]:
    return _q("SELECT id, name, prompt, source, created_at, updated_at FROM custom_dashboard ORDER BY id")


def dashboard_save(name: str, prompt: str, source: str, dash_id: int | None = None) -> dict[str, Any]:
    if dash_id:
        return _q("UPDATE custom_dashboard SET name=%s, prompt=%s, source=%s, updated_at=now() WHERE id=%s "
                  "RETURNING id, name, prompt, source, created_at, updated_at", (name, prompt, source, dash_id), one=True)
    return _q("INSERT INTO custom_dashboard (name, prompt, source) VALUES (%s, %s, %s) "
              "RETURNING id, name, prompt, source, created_at, updated_at", (name, prompt, source), one=True)


def dashboard_get(dash_id: int) -> dict[str, Any] | None:
    return _q("SELECT id, name, prompt, source FROM custom_dashboard WHERE id=%s", (dash_id,), one=True)


def dashboard_delete(dash_id: int) -> None:
    _q("DELETE FROM custom_dashboard WHERE id=%s", (dash_id,))


def chat_page(message_id: str) -> dict[str, Any] | None:
    return _q("SELECT message_id, question, source FROM chat_page WHERE message_id=%s", (message_id,), one=True)


def chat_page_save(message_id: str, question: str, source: str, owner: str | None = None) -> None:
    """Store an answer's composed page for the person who asked (``owner``; roadmap spec 0.3). Another person's page
    with the same id is never overwritten; one from before owners were kept (no owner) is taken over."""
    _q("INSERT INTO chat_page (message_id, question, source, owner) VALUES (%s, %s, %s, %s) "
       "ON CONFLICT (message_id) DO UPDATE SET source=EXCLUDED.source, question=EXCLUDED.question, owner=EXCLUDED.owner "
       "WHERE chat_page.owner IS NULL OR chat_page.owner = EXCLUDED.owner", (message_id, question, source, owner))


def suggestion(key: str) -> dict[str, Any] | None:
    return _q("SELECT key, data_version, payload, created_at FROM suggestion WHERE key=%s", (key,), one=True)


def suggestion_save(key: str, version: str, payload: dict[str, Any]) -> None:
    _q("INSERT INTO suggestion (key, data_version, payload) VALUES (%s, %s, %s) "
       "ON CONFLICT (key) DO UPDATE SET data_version=EXCLUDED.data_version, payload=EXCLUDED.payload, created_at=now()",
       (key, version, json.dumps(payload, default=str)))
