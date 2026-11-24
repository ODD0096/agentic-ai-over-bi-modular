"""Source registration and the document lifecycle: ingest → update → revoke → delete (tombstone).

Every write is tenant-scoped by the caller (an operator CLI or a test); no user request reaches these functions in
slice 1. Re-ingesting identical content is a no-op; a new version replaces the old chunks in one transaction.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date

from psycopg import sql

from auto_ontology.harness.rag import embed as embed_mod
from auto_ontology.harness.rag import store
from auto_ontology.harness.rag.chunk import make_chunks
from auto_ontology.harness.rag.parse import Unsupported, parse

_PRINCIPAL = re.compile(r"^(tenant:\*|user:[A-Za-z0-9_.@-]{1,120}|role:admin)$")
_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


@dataclass(frozen=True)
class IngestResult:
    action: str  # ingested | updated | unchanged | acl_updated | unsupported
    document_id: str
    version: str | None
    chunks: int
    reason: str = ""


def _check_id(value: str, what: str) -> str:
    if not _ID.match(value or ""):
        raise ValueError(f"invalid {what}")
    return value


def _check_acl(acl: list[str]) -> list[str]:
    if not acl:
        raise ValueError("a document needs at least one ACL principal")
    bad = [p for p in acl if not _PRINCIPAL.match(p)]
    if bad:
        raise ValueError(f"invalid ACL principal(s): {bad}")
    return sorted(set(acl))


def _event(
    conn,
    tenant_id: str,
    action: str,
    *,
    document_id: str | None = None,
    source_id: str | None = None,  # noqa: ANN001
    version: str | None = None,
    detail: str = "",
) -> None:
    conn.execute(
        sql.SQL(
            "INSERT INTO {} (tenant_id, document_id, source_id, action, version, detail) VALUES (%s,%s,%s,%s,%s,%s)"
        ).format(store.q("ingest_event")),
        (tenant_id, document_id, source_id, action, version, detail[:500]),
    )


def _check_source(conn, tenant_id: str, source_id: str, document_id: str) -> None:  # noqa: ANN001
    """The source must be this tenant's, active, and the document id must not belong to another source."""
    src = conn.execute(
        sql.SQL("SELECT status FROM {} WHERE tenant_id=%s AND source_id=%s").format(
            store.q("source")
        ),
        (tenant_id, source_id),
    ).fetchone()
    if src is None:
        raise ValueError("unknown source for this tenant")
    if src[0] != "active":
        raise ValueError("source is disabled")
    owner = conn.execute(
        sql.SQL(
            "SELECT source_id FROM {} WHERE tenant_id=%s AND document_id=%s"
        ).format(store.q("document")),
        (tenant_id, document_id),
    ).fetchone()
    if owner is not None and owner[0] != source_id:
        raise ValueError("this document id belongs to another source")


def _lock(conn, tenant_id: str, document_id: str) -> None:  # noqa: ANN001
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 7))",
        (f"harness_rag:{tenant_id}:{document_id}",),
    )


def register_source(
    tenant_id: str,
    source_id: str,
    *,
    name: str,
    owner: str,
    connector: str = "fixture",
    classification: str = "internal",
    synthetic: bool = True,
    dim: int,
) -> None:
    store.ensure_index(dim, embed_mod.model_name())
    _check_id(tenant_id, "tenant"), _check_id(source_id, "source")
    with store.connect() as conn, conn.transaction():
        conn.execute(
            sql.SQL(
                "INSERT INTO {} (tenant_id, source_id, name, owner, connector, classification, synthetic, last_sync_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,now()) ON CONFLICT (tenant_id, source_id) DO UPDATE SET name=EXCLUDED.name, "
                "owner=EXCLUDED.owner, connector=EXCLUDED.connector, classification=EXCLUDED.classification, "
                "synthetic=EXCLUDED.synthetic"  # status is left alone: re-registering never re-enables a disabled source
            ).format(store.q("source")),
            (tenant_id, source_id, name, owner, connector, classification, synthetic),
        )
        _event(
            conn, tenant_id, "source_registered", source_id=source_id, detail=connector
        )


def set_source_status(tenant_id: str, source_id: str, status: str) -> None:
    if status not in ("active", "disabled"):
        raise ValueError("status must be active or disabled")
    with store.connect() as conn, conn.transaction():
        conn.execute(
            sql.SQL(
                "UPDATE {} SET status=%s WHERE tenant_id=%s AND source_id=%s"
            ).format(store.q("source")),
            (status, tenant_id, source_id),
        )
        _event(conn, tenant_id, f"source_{status}", source_id=source_id)


def ingest_document(
    tenant_id: str,
    source_id: str,
    document_id: str,
    filename: str,
    data: bytes,
    *,
    acl: list[str],
    title: str | None = None,
    classification: str = "internal",
    effective_date: date | None = None,
    revision_label: str | None = None,
) -> IngestResult:
    (
        _check_id(tenant_id, "tenant"),
        _check_id(source_id, "source"),
        _check_id(document_id, "document"),
    )
    principals = _check_acl(acl)
    title = (title or filename)[:300]

    try:
        sections = parse(filename, data)
        # The version is the extracted content, not the file bytes: re-saving a file without changing its text (a deck
        # carries save timestamps) is not a new version; any change to text or anchors is.
        version = hashlib.sha256(
            "\x1e".join(f"{s.anchor}\x1f{s.text}" for s in sections).encode()
        ).hexdigest()[:16]
        chunks = make_chunks(
            sections, tenant_id=tenant_id, document_id=document_id, version=version
        )
    except Unsupported as exc:
        version = hashlib.sha256(data).hexdigest()[:16]
        store.ensure_index(
            store.indexed_dim()
            or len(embed_mod.embed(["dimension probe"], "query")[0]),
            embed_mod.model_name(),
        )
        with store.connect() as conn, conn.transaction():
            _lock(conn, tenant_id, document_id)
            _check_source(conn, tenant_id, source_id, document_id)
            conn.execute(
                sql.SQL(
                    "INSERT INTO {} (tenant_id, document_id, source_id, title, filename, version, status, status_reason, chunk_count) "
                    "VALUES (%s,%s,%s,%s,%s,%s,'unsupported',%s,0) ON CONFLICT (tenant_id, document_id) DO UPDATE SET "
                    "status='unsupported', status_reason=EXCLUDED.status_reason, version=EXCLUDED.version, chunk_count=0, updated_at=now()"
                ).format(store.q("document")),
                (tenant_id, document_id, source_id, title, filename, version, str(exc)),
            )
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
                    store.q("chunk")
                ),
                (tenant_id, document_id),
            )
            # who may know the document exists (its title only: nothing of it is indexed)
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
                    store.q("document_acl")
                ),
                (tenant_id, document_id),
            )
            for p in principals:
                conn.execute(
                    sql.SQL(
                        "INSERT INTO {} (tenant_id, document_id, principal) VALUES (%s,%s,%s)"
                    ).format(store.q("document_acl")),
                    (tenant_id, document_id, p),
                )
            _event(
                conn,
                tenant_id,
                "unsupported",
                document_id=document_id,
                source_id=source_id,
                version=version,
                detail=str(exc),
            )
        return IngestResult("unsupported", document_id, version, 0, str(exc))

    # Embed before taking the lock: embedding is slow and touches no rows.
    # The document title goes into the embedded text (not the stored excerpt), so a query naming the document
    # (a contract number, a policy code) can find any of its passages.
    vectors = embed_mod.embed([f"{title}\n{c.text}" for c in chunks], "passage")
    dim = len(vectors[0])
    store.ensure_index(dim, embed_mod.model_name())

    with store.connect() as conn, conn.transaction():
        _lock(conn, tenant_id, document_id)
        _check_source(conn, tenant_id, source_id, document_id)
        cur = conn.execute(
            sql.SQL(
                "SELECT version, status, title, classification, effective_date, revision_label FROM {} "
                "WHERE tenant_id=%s AND document_id=%s"
            ).format(store.q("document")),
            (tenant_id, document_id),
        ).fetchone()
        old_acl = {
            r[0]
            for r in conn.execute(
                sql.SQL(
                    "SELECT principal FROM {} WHERE tenant_id=%s AND document_id=%s"
                ).format(store.q("document_acl")),
                (tenant_id, document_id),
            )
        }
        if cur is not None and cur[0] == version and cur[1] == "active":
            meta = (title, classification, effective_date, revision_label)
            if tuple(cur[2:6]) != meta:
                conn.execute(
                    sql.SQL(
                        "UPDATE {} SET title=%s, classification=%s, effective_date=%s, revision_label=%s, updated_at=now() "
                        "WHERE tenant_id=%s AND document_id=%s"
                    ).format(store.q("document")),
                    (*meta, tenant_id, document_id),
                )
                _replace_acl(conn, tenant_id, document_id, principals)
                _event(
                    conn,
                    tenant_id,
                    "metadata_updated",
                    document_id=document_id,
                    source_id=source_id,
                    version=version,
                )
                return IngestResult(
                    "metadata_updated", document_id, version, len(chunks)
                )
            if old_acl == set(principals):
                _event(
                    conn,
                    tenant_id,
                    "unchanged",
                    document_id=document_id,
                    source_id=source_id,
                    version=version,
                )
                return IngestResult("unchanged", document_id, version, len(chunks))
            _replace_acl(conn, tenant_id, document_id, principals)
            _event(
                conn,
                tenant_id,
                "acl_updated",
                document_id=document_id,
                source_id=source_id,
                version=version,
                detail=",".join(principals),
            )
            return IngestResult("acl_updated", document_id, version, len(chunks))

        action = "ingested" if cur is None else "updated"
        conn.execute(
            sql.SQL(
                "INSERT INTO {} (tenant_id, document_id, source_id, title, filename, version, revision_label, classification, "
                "effective_date, status, status_reason, chunk_count) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'active',NULL,%s) "
                "ON CONFLICT (tenant_id, document_id) DO UPDATE SET source_id=EXCLUDED.source_id, title=EXCLUDED.title, "
                "filename=EXCLUDED.filename, version=EXCLUDED.version, revision_label=EXCLUDED.revision_label, "
                "classification=EXCLUDED.classification, effective_date=EXCLUDED.effective_date, status='active', "
                "status_reason=NULL, chunk_count=EXCLUDED.chunk_count, updated_at=now()"
            ).format(store.q("document")),
            (
                tenant_id,
                document_id,
                source_id,
                title,
                filename,
                version,
                revision_label,
                classification,
                effective_date,
                len(chunks),
            ),
        )
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
                store.q("chunk")
            ),
            (tenant_id, document_id),
        )
        with conn.cursor() as cur2:
            cur2.executemany(
                sql.SQL(
                    "INSERT INTO {} (chunk_id, tenant_id, document_id, version, ordinal, anchor, anchor_kind, section_title, text, "
                    "content_hash, embedding) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::halfvec)"
                ).format(store.q("chunk")),
                [
                    (
                        c.chunk_id,
                        tenant_id,
                        document_id,
                        version,
                        c.ordinal,
                        c.anchor,
                        c.anchor_kind,
                        c.section_title,
                        c.text,
                        c.content_hash,
                        embed_mod.to_halfvec(v),
                    )
                    for c, v in zip(chunks, vectors)
                ],
            )
        _replace_acl(conn, tenant_id, document_id, principals)
        conn.execute(
            sql.SQL(
                "UPDATE {} SET last_sync_at=now(), last_error=NULL WHERE tenant_id=%s AND source_id=%s"
            ).format(store.q("source")),
            (tenant_id, source_id),
        )
        _event(
            conn,
            tenant_id,
            action,
            document_id=document_id,
            source_id=source_id,
            version=version,
            detail=f"{len(chunks)} chunks",
        )
    return IngestResult(action, document_id, version, len(chunks))


def _replace_acl(conn, tenant_id: str, document_id: str, principals: list[str]) -> None:  # noqa: ANN001
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
            store.q("document_acl")
        ),
        (tenant_id, document_id),
    )
    for p in principals:
        conn.execute(
            sql.SQL(
                "INSERT INTO {} (tenant_id, document_id, principal) VALUES (%s,%s,%s)"
            ).format(store.q("document_acl")),
            (tenant_id, document_id, p),
        )


def revoke(tenant_id: str, document_id: str, principal: str) -> int:
    """Take one principal's access away. Effective for the very next search or evidence fetch (no excerpt cache)."""
    with store.connect() as conn, conn.transaction():
        _lock(conn, tenant_id, document_id)
        n = conn.execute(
            sql.SQL(
                "DELETE FROM {} WHERE tenant_id=%s AND document_id=%s AND principal=%s"
            ).format(store.q("document_acl")),
            (tenant_id, document_id, principal),
        ).rowcount
        _event(conn, tenant_id, "revoked", document_id=document_id, detail=principal)
    return n


def delete_document(tenant_id: str, document_id: str) -> bool:
    """Tombstone: the document row stays (status 'deleted', for freshness and audit); chunks and ACL go."""
    with store.connect() as conn, conn.transaction():
        _lock(conn, tenant_id, document_id)
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
                store.q("chunk")
            ),
            (tenant_id, document_id),
        )
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE tenant_id=%s AND document_id=%s").format(
                store.q("document_acl")
            ),
            (tenant_id, document_id),
        )
        n = conn.execute(
            sql.SQL(
                "UPDATE {} SET status='deleted', chunk_count=0, updated_at=now() WHERE tenant_id=%s AND document_id=%s"
            ).format(store.q("document")),
            (tenant_id, document_id),
        ).rowcount
        _event(conn, tenant_id, "deleted", document_id=document_id)
    return bool(n)


_CONTENT_TYPES = {".pdf": "application/pdf", ".md": "text/markdown", ".txt": "text/plain", ".csv": "text/csv",
                  ".html": "text/html"}


def keep_file(tenant_id: str, document_id: str, filename: str, data: bytes) -> None:
    """Keep a document's original file next to its chunks, so a citation can open the document it came from."""
    from psycopg import sql  # noqa: PLC0415

    ext = filename[filename.rfind("."):].lower() if "." in filename else ""
    with store.connect() as conn, conn.transaction():
        conn.execute(
            sql.SQL("INSERT INTO {} (tenant_id, document_id, filename, content_type, content) VALUES (%s,%s,%s,%s,%s) "
                    "ON CONFLICT (tenant_id, document_id) DO UPDATE SET filename = EXCLUDED.filename, "
                    "content_type = EXCLUDED.content_type, content = EXCLUDED.content, stored_at = now()").format(
                sql.Identifier(store.schema_name(), "document_file")),
            (tenant_id, document_id, filename, _CONTENT_TYPES.get(ext, "application/octet-stream"), data),
        )


def read_file(tenant_id: str, document_id: str) -> tuple[str, str, bytes] | None:
    """(filename, content type, bytes) of a document's kept file, or None."""
    from psycopg import sql  # noqa: PLC0415

    with store.connect() as conn:
        row = conn.execute(
            sql.SQL("SELECT filename, content_type, content FROM {} WHERE tenant_id = %s AND document_id = %s").format(
                sql.Identifier(store.schema_name(), "document_file")),
            (tenant_id, document_id),
        ).fetchone()
    return (row[0], row[1], bytes(row[2])) if row else None
