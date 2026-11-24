"""Schema and connections for the harness store (schema ``harness_rag`` in the catalog database, next to ``vdb``).

Created at run time with CREATE … IF NOT EXISTS, the convention of the app stores (``packs/reports.py``,
``canvas.py``, ``vdb/postgres.py``); Alembic ignores it (``alembic/env.py`` ``include_object`` only takes the
default schema). Removing the harness: ``DROP SCHEMA harness_rag CASCADE`` — nothing else refers to it.
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any

import psycopg
from psycopg import sql

_SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_ready: set[tuple[str, str]] = set()
_lock = threading.RLock()


def schema_name() -> str:
    name = os.environ.get("FRONTIER_HARNESS_RAG_SCHEMA", "harness_rag")
    if not _SCHEMA_RE.match(name):
        raise ValueError(
            "FRONTIER_HARNESS_RAG_SCHEMA must be a plain lower-case identifier"
        )
    return name


def dsn() -> str:
    override = os.environ.get("FRONTIER_HARNESS_RAG_DSN")
    if override:
        return override
    from auto_ontology.infra.postgres import get_postgres_connection_string  # noqa: PLC0415

    return get_postgres_connection_string()


_pools: dict[tuple[str, bool], Any] = {}
POOL_MAX = int(os.environ.get("FRONTIER_HARNESS_POOL_MAX", "8"))


def _pool(autocommit: bool) -> Any:
    """One small pool per database and commit mode, per process (spec 2.1: no new connection per call)."""
    from psycopg_pool import ConnectionPool  # noqa: PLC0415

    key = (dsn(), autocommit)
    pool = _pools.get(key)
    if pool is None:
        with _lock:
            pool = _pools.get(key)
            if pool is None:
                pool = ConnectionPool(
                    key[0],
                    min_size=0,
                    max_size=POOL_MAX,
                    kwargs={"connect_timeout": 5, "autocommit": autocommit},
                    timeout=10,
                    check=ConnectionPool.check_connection,
                    open=True,
                    name=f"harness-{'ac' if autocommit else 'tx'}",
                )
                _pools[key] = pool
    return pool


def connect(**kwargs: Any) -> Any:
    """A connection to the harness store, as a context manager: from the pool unless unusual options are asked."""
    autocommit = bool(kwargs.pop("autocommit", False))
    if kwargs:
        return psycopg.connect(dsn(), connect_timeout=5, autocommit=autocommit, **kwargs)
    return _pool(autocommit).connection()


def pooled() -> Any:
    """An autocommit connection for the gateway's shared state (``harness.state``)."""
    return connect(autocommit=True)


def ensure_state(ddl: str) -> None:
    key = (schema_name(), "state")
    if key in _ready:
        return
    with _lock:
        if key not in _ready:
            _run_ddl(ddl)
            _ready.add(key)


def q(name: str) -> sql.Composed:
    """A table in the harness schema, safely quoted."""
    return sql.SQL("{}.{}").format(sql.Identifier(schema_name()), sql.Identifier(name))


_LEDGER_DDL = """
CREATE SCHEMA IF NOT EXISTS {s};
CREATE TABLE IF NOT EXISTS {s}.capability_call (
    execution_id text PRIMARY KEY,
    trace_id text NOT NULL,
    conversation_id text,
    tenant_id text,
    user_id text,
    capability_id text NOT NULL,
    capability_version text,
    status text NOT NULL,
    policy_reason text NOT NULL,
    input_hash text NOT NULL,
    output_hash text,
    evidence_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
    duration_ms integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS capability_call_tenant ON {s}.capability_call (tenant_id, created_at DESC);
-- slice 2 (ADR-14), additive only: how the call was started; the message text is never stored
ALTER TABLE {s}.capability_call ADD COLUMN IF NOT EXISTS invocation_origin text;
ALTER TABLE {s}.capability_call ADD COLUMN IF NOT EXISTS turn_id text;
ALTER TABLE {s}.capability_call ADD COLUMN IF NOT EXISTS data_question_basis text;
-- slice 3 (ADR-15), additive only: one row per verification; claim ids, statuses and check names — never figures
CREATE TABLE IF NOT EXISTS {s}.verification (
    verification_id text PRIMARY KEY,
    trace_id text NOT NULL,
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    state text NOT NULL,
    summary jsonb NOT NULL,
    claims jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS verification_tenant ON {s}.verification (tenant_id, created_at DESC);
-- Flow Explorer (19 Nov 2026), additive only: the resources a completed call actually read, from the executing
-- capability's own evidence (relation names, document ids) — never rows, SQL text or passages. NULL on earlier rows.
ALTER TABLE {s}.capability_call ADD COLUMN IF NOT EXISTS observed_resources jsonb;
"""

_INDEX_DDL = """
CREATE TABLE IF NOT EXISTS {s}.index_meta (key text PRIMARY KEY, value text NOT NULL);
CREATE TABLE IF NOT EXISTS {s}.source (
    tenant_id text NOT NULL,
    source_id text NOT NULL,
    name text NOT NULL,
    owner text NOT NULL,
    connector text NOT NULL,
    classification text NOT NULL DEFAULT 'internal',
    acl_model text NOT NULL DEFAULT 'document',
    status text NOT NULL DEFAULT 'active',
    refresh_policy text NOT NULL DEFAULT 'manual',
    retention_policy text NOT NULL DEFAULT 'until_deleted',
    synthetic boolean NOT NULL DEFAULT false,
    last_sync_at timestamptz,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, source_id)
);
CREATE TABLE IF NOT EXISTS {s}.document (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    source_id text NOT NULL,
    title text NOT NULL,
    filename text NOT NULL,
    version text,
    revision_label text,
    classification text NOT NULL DEFAULT 'internal',
    effective_date date,
    status text NOT NULL,
    status_reason text,
    chunk_count integer NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, document_id),
    FOREIGN KEY (tenant_id, source_id) REFERENCES {s}.source (tenant_id, source_id)
);
-- the original file of a document (owner, 19 Nov 2026: a cited line opens the document it came from)
CREATE TABLE IF NOT EXISTS {s}.document_file (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    filename text NOT NULL,
    content_type text NOT NULL,
    content bytea NOT NULL,
    stored_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, document_id)
);
CREATE TABLE IF NOT EXISTS {s}.document_acl (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    principal text NOT NULL,
    granted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, document_id, principal),
    FOREIGN KEY (tenant_id, document_id) REFERENCES {s}.document (tenant_id, document_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS {s}.chunk (
    chunk_id text PRIMARY KEY,
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    version text NOT NULL,
    ordinal integer NOT NULL,
    anchor text NOT NULL,
    anchor_kind text NOT NULL,
    section_title text NOT NULL DEFAULT '',
    text text NOT NULL,
    content_hash text NOT NULL,
    embedding halfvec({dim}) NOT NULL,
    FOREIGN KEY (tenant_id, document_id) REFERENCES {s}.document (tenant_id, document_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS chunk_tenant_document ON {s}.chunk (tenant_id, document_id);
CREATE INDEX IF NOT EXISTS chunk_embedding_hnsw ON {s}.chunk USING hnsw (embedding halfvec_cosine_ops);
CREATE TABLE IF NOT EXISTS {s}.ingest_event (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    document_id text,
    source_id text,
    action text NOT NULL,
    version text,
    detail text NOT NULL DEFAULT '',
    at timestamptz NOT NULL DEFAULT now()
);
-- additive (browser test of 6fb2f3be): a figure a document states, checked against the warehouse by a fixed query
CREATE TABLE IF NOT EXISTS {s}.document_figure_check (
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    version text NOT NULL,
    figure text NOT NULL,
    warehouse_value text NOT NULL,
    matches boolean NOT NULL,
    checked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, document_id, version, figure),
    FOREIGN KEY (tenant_id, document_id) REFERENCES {s}.document (tenant_id, document_id) ON DELETE CASCADE
);
"""


def _run_ddl(template: str, **fmt: Any) -> None:
    s = sql.Identifier(schema_name()).as_string(None)
    with connect(autocommit=True) as conn:
        conn.execute(template.format(s=s, **fmt))  # type: ignore[arg-type] — identifiers quoted above


def ensure_ledger() -> None:
    key = (schema_name(), "ledger")
    if key in _ready:
        return
    with _lock:
        if key not in _ready:
            _run_ddl(_LEDGER_DDL)
            _ready.add(key)


def ensure_index(dim: int, model: str) -> None:
    """Create the document index for *model*'s *dim*-sized embeddings; refuse if it exists for another model or size
    (vectors from two models are not comparable, and the abstention floor is calibrated per model)."""
    if not 1 <= dim <= 4000:
        raise ValueError(
            f"embedding dimension {dim} cannot be indexed with HNSW on halfvec"
        )
    key = (schema_name(), f"index:{dim}:{model}")
    if key in _ready:
        return
    with _lock:
        if key in _ready:
            return
        ensure_ledger()
        _run_ddl(_INDEX_DDL, dim=int(dim))
        with connect(autocommit=True) as conn:
            for k, v in (("embedding_dim", str(dim)), ("embedding_model", model)):
                conn.execute(
                    sql.SQL(
                        "INSERT INTO {} (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING"
                    ).format(q("index_meta")),
                    (k, v),
                )
            meta = dict(
                conn.execute(
                    sql.SQL("SELECT key, value FROM {}").format(q("index_meta"))
                ).fetchall()
            )
        if (
            meta.get("embedding_dim") != str(dim)
            or meta.get("embedding_model") != model
        ):
            raise RuntimeError(
                f"document index holds {meta.get('embedding_dim')}-d '{meta.get('embedding_model')}' embeddings; "
                f"this embedder is {dim}-d '{model}' — re-index before switching models"
            )
        _ready.add(key)


def index_meta() -> dict[str, str]:
    try:
        with connect() as conn:
            return dict(
                conn.execute(
                    sql.SQL("SELECT key, value FROM {}").format(q("index_meta"))
                ).fetchall()
            )
    except psycopg.errors.UndefinedTable:
        return {}


def indexed_dim() -> int | None:
    dim = index_meta().get("embedding_dim")
    return int(dim) if dim else None


def record_call(ctx: Any, result: Any, input_hash: str) -> None:
    """Gateway recorder: one row per call, hashes and references only — never input text, rows or excerpts."""
    ensure_ledger()
    output_hash = None
    if result.output is not None:
        output_hash = (
            __import__("hashlib")
            .sha256(json.dumps(result.output, sort_keys=True, default=str).encode())
            .hexdigest()[:32]
        )
    refs = [
        {
            "kind": r.kind,
            "ref": r.ref,
            "source": r.source,
            "version": r.version,
            "anchor": r.anchor,
        }
        for r in result.evidence_refs
    ]
    observed = observed_resources(result)
    with connect(autocommit=True) as conn:
        conn.execute(
            sql.SQL(
                "INSERT INTO {} (execution_id, trace_id, conversation_id, tenant_id, user_id, capability_id, capability_version, "
                "status, policy_reason, input_hash, output_hash, evidence_refs, duration_ms, invocation_origin, turn_id, "
                "data_question_basis, observed_resources) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s::jsonb) ON CONFLICT (execution_id) DO NOTHING"
            ).format(q("capability_call")),
            (
                result.execution_id,
                result.trace_id,
                result.conversation_id,
                getattr(ctx, "tenant_id", None),
                getattr(ctx, "user_id", None),
                result.capability_id,
                result.capability_version,
                result.status,
                result.policy.reason[:300],
                input_hash,
                output_hash,
                json.dumps(refs),
                result.duration_ms,
                getattr(getattr(ctx, "invocation", None), "origin", None),
                getattr(getattr(ctx, "invocation", None), "turn_id", None),
                getattr(getattr(ctx, "invocation", None), "basis", None),
                json.dumps(observed) if observed is not None else None,
            ),
        )


def observed_resources(result: Any) -> list[dict[str, Any]] | None:
    """What a call actually read, from its own evidence after execution: the relations a completed ``data.sql_read``
    resolved in the warehouse (``detail.relations``, ADR-15) and the documents of fetched or found passages. ``None``
    for a call that did not complete (a denied or failed call read nothing confirmed); ``[]`` when it completed and its
    evidence names no resource. Names only — never rows, SQL text or passage text."""
    if getattr(result, "status", None) != "completed":
        return None
    out: list[dict[str, Any]] = []
    for r in getattr(result, "evidence_refs", None) or []:
        detail = getattr(r, "detail", None) or {}
        if r.kind == "query_result":
            for name, info in sorted((detail.get("relations") or {}).items()):
                if not (info or {}).get("kind"):
                    continue  # not a relation the database resolved (a CTE name, a dropped table): no read claimed
                out.append(
                    {
                        "kind": "relation",
                        "database": r.source,
                        "relation": name,
                        "relkind": (info or {}).get("kind"),
                        "snapshot": detail.get("snapshot"),
                        "query_fingerprint": r.ref,
                    }
                )
        elif r.kind == "document":
            out.append({"kind": "document", "ref": r.ref, "version": r.version, "source": r.source})
    return out


def record_verification(ctx: Any, result: Any) -> None:
    """One row per Finance Verification Gate result: state, counts, claim ids, statuses and failing check names."""
    ensure_ledger()
    from auto_ontology.harness.verify import claim_ref  # noqa: PLC0415

    claims = [
        {
            "claim": claim_ref(
                c.claim_id
            ),  # hashed: a figure typed into an id is never stored
            "status": c.status,
            "checks": {k.name: k.status for k in c.checks},
        }
        for c in result.claims
    ]
    with connect(autocommit=True) as conn:
        conn.execute(
            sql.SQL(
                "INSERT INTO {} (verification_id, trace_id, tenant_id, user_id, state, summary, claims) "
                "VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb) ON CONFLICT (verification_id) DO NOTHING"
            ).format(q("verification")),
            (
                result.verification_id,
                result.trace_id,
                ctx.tenant_id,
                ctx.user_id,
                result.state,
                json.dumps(result.summary),
                json.dumps(claims),
            ),
        )


def fetch_verification(ctx: Any, verification_id: str) -> dict | None:
    """The stored verification, only for the user and tenant it was made for (anything else: None, fail closed)."""
    ensure_ledger()
    with connect() as conn:
        row = conn.execute(
            sql.SQL(
                "SELECT state, claims FROM {} WHERE verification_id = %s AND tenant_id = %s AND user_id = %s"
            ).format(q("verification")),
            (verification_id, ctx.tenant_id, ctx.user_id),
        ).fetchone()
    if row is None:
        return None
    return {"state": row[0], "claims": row[1] or []}


def record_figure_checks(
    tenant_id: str, document_id: str, rows: list[tuple[str, str, bool]]
) -> None:
    """Store (figure, warehouse value, matches) for the document's current version (replacing earlier checks)."""
    with connect(autocommit=True) as conn:
        version = conn.execute(
            sql.SQL(
                "SELECT version FROM {} WHERE tenant_id = %s AND document_id = %s"
            ).format(q("document")),
            (tenant_id, document_id),
        ).fetchone()
        if not version or not version[0]:
            return
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE tenant_id = %s AND document_id = %s").format(
                q("document_figure_check")
            ),
            (tenant_id, document_id),
        )
        for figure, value, matches in rows:
            conn.execute(
                sql.SQL(
                    "INSERT INTO {} (tenant_id, document_id, version, figure, warehouse_value, matches) "
                    "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING"
                ).format(q("document_figure_check")),
                (tenant_id, document_id, version[0], figure, value, matches),
            )


def figure_conflicts(tenant_id: str, document_ids: list[str]) -> list[dict]:
    """Figures in these documents' current versions that the warehouse contradicts."""
    if not document_ids:
        return []
    with connect() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT c.document_id, c.figure, c.warehouse_value, c.checked_at FROM {} c JOIN {} d "
                "ON d.tenant_id = c.tenant_id AND d.document_id = c.document_id AND d.version = c.version "
                "WHERE c.tenant_id = %s AND c.document_id = ANY(%s) AND NOT c.matches"
            ).format(q("document_figure_check"), q("document")),
            (tenant_id, list(document_ids)),
        ).fetchall()
    return [
        {
            "document_id": r[0],
            "figure": r[1],
            "warehouse_value": r[2],
            "checked_at": r[3],
        }
        for r in rows
    ]


def unreadable_documents(ctx: Any) -> list[dict]:
    """Documents of the caller's organisation that the index could not read and that the caller may see."""
    with connect() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT d.document_id, d.title, d.filename, d.status_reason FROM {} d WHERE d.tenant_id = %s "
                "AND d.status = 'unsupported' AND EXISTS (SELECT 1 FROM {} a WHERE a.tenant_id = d.tenant_id "
                "AND a.document_id = d.document_id AND a.principal = ANY(%s))"
            ).format(q("document"), q("document_acl")),
            (ctx.tenant_id, list(ctx.principals())),
        ).fetchall()
    return [
        {"document_id": r[0], "title": r[1], "filename": r[2], "reason": r[3] or ""}
        for r in rows
    ]
