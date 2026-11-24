"""Exports kept as files, each with a task (owner, 19 Nov 2026): "when I export a file, a task is made where I can find
the PowerPoint, and I want to find it again in Spaces under a tab".

Every export the app makes — a chat answer as PDF, Word or PowerPoint, a dashboard deck, a deck an agent designed, a
canvas page — is kept here (``export_file``, in the platform store next to the work items) and gets a work item of
type ``task`` for the person who made it: "Export ready: <title>", with the file in ``impact.export_file`` so the task
shows a download card. Spaces lists the same files on its Exports tab. Kept per organisation and person: nobody sees
another person's exports.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from auto_ontology.server import tenancy
from auto_ontology.server.work import store

logger = logging.getLogger(__name__)
router = APIRouter()

MEDIA = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "csv": "text/csv",
}
LABEL = {
    "pptx": "PowerPoint",
    "docx": "Word",
    "xlsx": "Excel",
    "pdf": "PDF",
    "csv": "CSV",
}
SOURCES = {"chat", "dashboard", "designed_deck", "report", "canvas"}
MAX_BYTES = 60 * 1024 * 1024

DDL = """
CREATE TABLE IF NOT EXISTS export_file (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, owner_id text NOT NULL, title text NOT NULL,
    format text NOT NULL, source text NOT NULL, size int NOT NULL, body bytea NOT NULL, work_item_id text,
    created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS export_file_owner ON export_file (tenant_id, owner_id, created_at DESC);
-- the date the figures in the file are for (the dashboard's period end), when the exporter knows it
ALTER TABLE export_file ADD COLUMN IF NOT EXISTS as_of text;
-- what the file was made from (a dashboard export: its dashboards, period and filters), so it can be made again in another format
ALTER TABLE export_file ADD COLUMN IF NOT EXISTS params jsonb;
-- an export is made straight from the rows, nobody has reviewed it; a review step may set it later
ALTER TABLE export_file ADD COLUMN IF NOT EXISTS review_status text NOT NULL DEFAULT 'not_reviewed';
"""
_ready = False


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with store.conn() as c:
        c.execute(DDL)
    _ready = True


def _filename(title: str, fmt: str) -> str:
    base = re.sub(r"[^A-Za-z0-9 ._-]+", "", title).strip()[:80] or "export"
    return f"{base}.{fmt}"


def record(
    tenant_id: str,
    owner_id: str,
    *,
    title: str,
    fmt: str,
    source: str,
    body: bytes,
    as_of: str | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Keep an export and make its task. Never fails the export itself: a file that cannot be kept is logged and the
    download goes on."""
    if (
        not (tenant_id and owner_id and body)
        or fmt not in MEDIA
        or source not in SOURCES
        or len(body) > MAX_BYTES
    ):
        return None
    title = (title or "Export").strip()[:180] or "Export"
    try:
        _ensure()
        with store.tx() as cur:
            f = cur.execute(
                "INSERT INTO export_file (tenant_id, owner_id, title, format, source, size, body, as_of, params) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, created_at",
                (
                    tenant_id,
                    owner_id,
                    title,
                    fmt,
                    source,
                    len(body),
                    body,
                    as_of,
                    store.j(params) if params else None,
                ),
            ).fetchone()
            fid = f["id"]
            ref = {
                "id": fid,
                "title": title,
                "format": fmt,
                "size": len(body),
                "source": source,
                "as_of": as_of,
                "review_status": "not_reviewed",
                "filename": _filename(title, fmt),
            }
            it = cur.execute(
                """INSERT INTO work_item (tenant_id, type, title, description, state, priority, human_owner_id,
                       created_by, labels, impact, source_system, source_id)
                   VALUES (%s,'task',%s,%s,'READY',0,%s,%s,%s,%s,'export',%s) RETURNING id, state""",
                (
                    tenant_id,
                    f"Export ready: {title}"[:200],
                    f"Your {LABEL[fmt]} export is kept here and in Canvas → Exports. Open it, check it and share it.",
                    owner_id,
                    owner_id,
                    ["export", fmt],
                    store.j({"export_file": ref}),
                    f"export:{fid}",
                ),
            ).fetchone()
            cur.execute(
                "INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, "
                "assigned_by) VALUES (%s,%s,'human',%s,'accountable',%s)",
                (tenant_id, it["id"], owner_id, owner_id),
            )
            cur.execute(
                "UPDATE export_file SET work_item_id=%s WHERE id=%s", (it["id"], fid)
            )
            store.event(
                cur,
                tenant_id,
                "task_created",
                actor_type="human",
                actor_id=owner_id,
                correlation_id=f"export:{fid}",
                work_item_id=it["id"],
                after_state=it["state"],
                payload={
                    "title": title,
                    "owner": owner_id,
                    "type": "task",
                    "export_file": fid,
                },
            )
        return {**ref, "work_item_id": it["id"]}
    except Exception:  # noqa: BLE001 — keeping the file is a convenience; the export itself still downloads
        logger.warning("export not kept (%s, %s)", source, fmt, exc_info=True)
        return None


def recorded_headers(kept: dict[str, Any] | None) -> dict[str, str]:
    """Response headers that tell the browser where the kept export and its task are."""
    if not kept:
        return {}
    return {
        "X-Export-File-Id": str(kept["id"]),
        "X-Export-Task-Id": str(kept["work_item_id"]),
    }


# ----------------------------------------------------------------------------------------------- API


def _who(request: Request) -> tuple[str, str]:
    """The caller and their organisation, both from the signed identity: 401 without a person, 403 without an
    organisation. Every query below is limited to that organisation and person; no route takes either from the
    request, so another organisation's (or person's) export cannot be named."""
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not uid:
        raise HTTPException(401, "Sign in to see your exports.")
    tenant = tenancy.require(request)
    return tenant.tenant_id, uid


@router.get("/exports")
async def list_exports(request: Request, limit: int = 100) -> dict[str, Any]:
    """Your exports, newest first: title, format, size, where it came from, the data as-of date, its review status and its task."""
    tid, uid = await run_in_threadpool(_who, request)

    def q() -> list[dict[str, Any]]:
        _ensure()
        return store.q(
            "SELECT id, title, format, source, size, work_item_id, created_at, as_of, review_status, params FROM export_file "
            "WHERE tenant_id=%s AND owner_id=%s ORDER BY created_at DESC LIMIT %s",
            (tid, uid, max(1, min(limit, 500))),
        )

    rows = await run_in_threadpool(q)
    return {
        "exports": [{**r, "filename": _filename(r["title"], r["format"])} for r in rows]
    }


@router.get("/exports/{fid}/file")
async def download_export(fid: int, request: Request) -> Response:
    """Download one of your exports again."""
    tid, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any] | None:
        _ensure()
        with store.conn() as c:
            return c.execute(
                "SELECT title, format, body FROM export_file WHERE id=%s AND tenant_id=%s AND owner_id=%s",
                (fid, tid, uid),
            ).fetchone()

    r = await run_in_threadpool(q)
    if not r:
        raise HTTPException(404, "No such export.")
    return Response(
        bytes(r["body"]),
        media_type=MEDIA[r["format"]],
        headers={
            "Content-Disposition": f'attachment; filename="{_filename(r["title"], r["format"])}"'
        },
    )


@router.post("/exports")
async def keep_export(
    request: Request, title: str, format: str, source: str = "canvas"
) -> dict[str, Any]:  # noqa: A002
    """Keep a file the web app made itself (a canvas page export): the raw file is the request body."""
    tid, uid = await run_in_threadpool(_who, request)
    if format not in MEDIA or source not in SOURCES:
        raise HTTPException(422, "Unknown format or source.")
    body = await request.body()
    if not body or len(body) > MAX_BYTES:
        raise HTTPException(413 if body else 422, "An empty or too large file.")
    kept = await run_in_threadpool(
        record, tid, uid, title=title, fmt=format, source=source, body=body
    )
    if not kept:
        raise HTTPException(503, "The export could not be kept.")
    return kept
