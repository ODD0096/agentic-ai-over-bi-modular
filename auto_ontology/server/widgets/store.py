"""The Widget Registry's store (Step 02 §8.2; ADR: docs/widgets/ADR-widget-registry.md).

Lives in ``platform_store`` next to the Work and FP&A stores, created at run time with additive ``IF NOT EXISTS`` DDL
like them (no Alembic: the running stack checks the Alembic revision of the app database at start-up, and these
tables follow the platform-store pattern of ``work/store.py`` and ``fpa/store.py``). Every primary key starts with
``tenant_id`` and every reference is a composite ``(tenant_id, …)`` foreign key, so a row can never point at another
organisation's row.

Immutability, refused by triggers:
- ``widget_revision``: the content and its hash never change, and a revision is never deleted (its lifecycle columns
  — status, validation, publication, retirement — do change);
- ``widget_audit_event``: append-only (UPDATE and DELETE refused), hash-chained per tenant.

No finance figure is stored here: results belong to the providers (no second finance fact store, §8.2).
"""

from __future__ import annotations

import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy

_ready = False
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS widget_definition (
    tenant_id text NOT NULL, logical_id text NOT NULL, origin text NOT NULL,
    published_revision int, published_hash text, retired boolean NOT NULL DEFAULT false,
    pointer_version int NOT NULL DEFAULT 1, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, logical_id)
);
CREATE TABLE IF NOT EXISTS widget_revision (
    tenant_id text NOT NULL, logical_id text NOT NULL, revision int NOT NULL CHECK (revision >= 1),
    content jsonb NOT NULL, content_hash text NOT NULL, origin text NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'validated', 'published', 'superseded', 'retired')),
    created_by text NOT NULL, created_by_type text NOT NULL DEFAULT 'human', on_behalf_of text,
    idempotency_key text, created_at timestamptz NOT NULL DEFAULT now(),
    validation_id text, validated_by text, validated_at timestamptz,
    published_by text, published_at timestamptz, publish_reason text,
    retired_by text, retired_at timestamptz, retire_reason text,
    PRIMARY KEY (tenant_id, logical_id, revision),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, logical_id) REFERENCES widget_definition (tenant_id, logical_id)
);
CREATE TABLE IF NOT EXISTS widget_dependency (
    tenant_id text NOT NULL, logical_id text NOT NULL, revision int NOT NULL, dependency_type text NOT NULL,
    ref text NOT NULL,
    PRIMARY KEY (tenant_id, logical_id, revision, dependency_type, ref)
);
CREATE TABLE IF NOT EXISTS widget_validation (
    tenant_id text NOT NULL, validation_id text NOT NULL, logical_id text NOT NULL, revision int NOT NULL,
    validator_version text NOT NULL, status text NOT NULL CHECK (status IN ('PASS', 'FAIL')),
    checks jsonb NOT NULL, sample_scope jsonb NOT NULL DEFAULT '{}', created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, validation_id)
);
CREATE TABLE IF NOT EXISTS widget_instance (
    tenant_id text NOT NULL, instance_id text NOT NULL, logical_id text NOT NULL, revision int,
    source_policy text NOT NULL CHECK (source_policy IN ('latest_authorized', 'pin_versions')),
    owner_user_id text NOT NULL, visibility text NOT NULL CHECK (visibility IN ('private', 'shared', 'organization')),
    title text, saved_config jsonb NOT NULL, config_hash text NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'migration_required')),
    legacy_ref jsonb, version int NOT NULL DEFAULT 1, idempotency_key text NOT NULL, request_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, instance_id),
    UNIQUE (tenant_id, owner_user_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS widget_instance_owner ON widget_instance (tenant_id, owner_user_id);
CREATE TABLE IF NOT EXISTS widget_instance_share (
    tenant_id text NOT NULL, instance_id text NOT NULL, recipient_user_id text NOT NULL, granted_by text NOT NULL,
    granted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, instance_id, recipient_user_id),
    FOREIGN KEY (tenant_id, instance_id) REFERENCES widget_instance (tenant_id, instance_id)
);
CREATE TABLE IF NOT EXISTS widget_placement (
    tenant_id text NOT NULL, placement_id text NOT NULL, instance_id text NOT NULL,
    host_kind text NOT NULL CHECK (host_kind IN ('user_dashboard', 'project_artifact', 'task_evidence')),
    host_ref text NOT NULL, tile_key text NOT NULL, layout jsonb, density text NOT NULL DEFAULT 'compact',
    version int NOT NULL DEFAULT 1, created_by text NOT NULL, idempotency_key text NOT NULL, request_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, placement_id),
    UNIQUE (tenant_id, created_by, idempotency_key),
    FOREIGN KEY (tenant_id, instance_id) REFERENCES widget_instance (tenant_id, instance_id)
);
CREATE TABLE IF NOT EXISTS widget_legacy_alias (
    tenant_id text NOT NULL, legacy_source text NOT NULL, legacy_dash_id text NOT NULL, legacy_tile_id text NOT NULL,
    legacy_row_key text NOT NULL DEFAULT '', logical_id text, revision int, default_config jsonb NOT NULL DEFAULT '{}',
    mapping_state text NOT NULL, alias_key text NOT NULL, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, legacy_source, legacy_dash_id, legacy_tile_id, legacy_row_key)
);
CREATE SEQUENCE IF NOT EXISTS widget_audit_seq;
CREATE TABLE IF NOT EXISTS widget_audit_event (
    id bigint PRIMARY KEY DEFAULT nextval('widget_audit_seq'), tenant_id text NOT NULL,
    actor_type text NOT NULL, actor_id text NOT NULL, on_behalf_of text, action text NOT NULL,
    logical_id text, revision int, object_ref text, reason text, payload jsonb NOT NULL DEFAULT '{}',
    content_hash text, idempotency_key text, occurred_at timestamptz NOT NULL DEFAULT now(),
    prev_hash text NOT NULL, hash text NOT NULL,
    UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS widget_audit_object ON widget_audit_event (tenant_id, logical_id, id);
CREATE OR REPLACE FUNCTION widget_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
CREATE OR REPLACE FUNCTION widget_revision_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'widget_revision rows are never deleted'; END IF;
  IF NEW.content IS DISTINCT FROM OLD.content OR NEW.content_hash IS DISTINCT FROM OLD.content_hash
     OR NEW.revision IS DISTINCT FROM OLD.revision OR NEW.logical_id IS DISTINCT FROM OLD.logical_id
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
    RAISE EXCEPTION 'a widget revision is immutable: create a new revision';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS widget_audit_event_ro ON widget_audit_event;
CREATE TRIGGER widget_audit_event_ro BEFORE UPDATE OR DELETE ON widget_audit_event
    FOR EACH ROW EXECUTE FUNCTION widget_append_only();
DROP TRIGGER IF EXISTS widget_revision_ro ON widget_revision;
CREATE TRIGGER widget_revision_ro BEFORE UPDATE OR DELETE ON widget_revision
    FOR EACH ROW EXECUTE FUNCTION widget_revision_immutable();
"""

GENESIS = "0" * 64


def _jsonable(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        tenancy.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('widget_store_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('widget_store_ddl'))")
        _ready = True


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    ensure()
    with psycopg.connect(
        tenancy._dsn(tenancy.DB), row_factory=dict_row, autocommit=True
    ) as c:
        yield c


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    """One transaction: commits when the block ends, rolls back when it raises."""
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:
        with c.cursor() as cur:
            yield cur


def row(r: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if r is None else {k: _jsonable(v) for k, v in r.items()}


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    with conn() as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        out = [row(r) for r in cur.fetchall()]
    return (out[0] if out else None) if one else out


def j(v: Any) -> str:
    return json.dumps(v, default=_jsonable, sort_keys=True, separators=(",", ":"))


def sha256(v: Any) -> str:
    data = (
        v
        if isinstance(v, (bytes, bytearray))
        else (v if isinstance(v, str) else j(v)).encode()
    )
    return hashlib.sha256(data).hexdigest()


def audit(
    cur: psycopg.Cursor,
    tenant_id: str,
    action: str,
    *,
    actor_id: str,
    actor_type: str = "human",
    on_behalf_of: str | None = None,
    logical_id: str | None = None,
    revision: int | None = None,
    object_ref: str | None = None,
    reason: str | None = None,
    payload: dict[str, Any] | None = None,
    content_hash: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any] | None:
    """Append one event to the tenant's widget audit chain inside the caller's transaction. With an idempotency key
    that was already used, nothing is appended and the existing event is returned (a retried click is one event)."""
    if idempotency_key:
        hit = cur.execute(
            "SELECT * FROM widget_audit_event WHERE tenant_id=%s AND idempotency_key=%s",
            (tenant_id, idempotency_key),
        ).fetchone()
        if hit:
            return row(hit)
    cur.execute(
        "SELECT pg_advisory_xact_lock(hashtext('widget_audit:' || %s))", (tenant_id,)
    )
    prev = cur.execute(
        "SELECT hash FROM widget_audit_event WHERE tenant_id=%s ORDER BY id DESC LIMIT 1",
        (tenant_id,),
    ).fetchone()
    prev_hash = prev["hash"] if prev else GENESIS
    env = {
        "tenant_id": tenant_id,
        "actor_type": actor_type,
        "actor_id": actor_id,
        "on_behalf_of": on_behalf_of,
        "action": action,
        "logical_id": logical_id,
        "revision": revision,
        "object_ref": object_ref,
        "reason": reason,
        "payload": payload or {},
        "content_hash": content_hash,
        "idempotency_key": idempotency_key,
    }
    h = sha256(prev_hash + "\n" + j(env))
    cur.execute(
        "INSERT INTO widget_audit_event (tenant_id, actor_type, actor_id, on_behalf_of, action, logical_id, revision, "
        "object_ref, reason, payload, content_hash, idempotency_key, prev_hash, hash) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (
            tenant_id,
            actor_type,
            actor_id,
            on_behalf_of,
            action,
            logical_id,
            revision,
            object_ref,
            reason,
            j(payload or {}),
            content_hash,
            idempotency_key,
            prev_hash,
            h,
        ),
    )
    return row(cur.fetchone())


def verify_chain(tenant_id: str) -> dict[str, Any]:
    """Recompute the tenant's widget audit chain; a broken link names the first event that does not match."""
    prev = GENESIS
    n = 0
    for r in q(
        "SELECT * FROM widget_audit_event WHERE tenant_id=%s ORDER BY id", (tenant_id,)
    ):
        env = {
            k: r[k]
            for k in (
                "tenant_id",
                "actor_type",
                "actor_id",
                "on_behalf_of",
                "action",
                "logical_id",
                "revision",
                "object_ref",
                "reason",
                "payload",
                "content_hash",
                "idempotency_key",
            )
        }
        if r["prev_hash"] != prev or r["hash"] != sha256(prev + "\n" + j(env)):
            return {"ok": False, "events": n, "broken_at": r["id"]}
        prev = r["hash"]
        n += 1
    return {"ok": True, "events": n}
