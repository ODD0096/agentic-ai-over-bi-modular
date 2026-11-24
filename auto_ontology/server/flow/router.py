"""Admin → Data Operations → Data & AI Flow Explorer: read-only routes for the caller's own organisation.

Every route resolves the organisation from the signed caller (``tenancy.require``) and admits only an administrator of
*that* organisation (``tenancy.is_org_admin``; a refusal is recorded with ``tenancy.record_denial``). No route takes an
organisation from the request, so another organisation's node, run or subject id is simply not found (404, the same
answer as an id that never existed). Responses are ``Cache-Control: private, no-store``. Bounds: depth 1–6, at most
200 nodes / 400 edges, 100 events per page, 120 requests a minute per person. ``FRONTIER_FLOW_EXPLORER=0`` turns the
routes off (404) without touching any record — the rollback switch.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from datetime import date
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from . import build, views
from .graph import MAX_DEPTH, MAX_NODES
from .sources import Reader, Unavailable

router = APIRouter(prefix="/admin/data-ops/flow", tags=["data-ops"])

READER: Reader = Reader()
RATE_PER_MIN = 120
_hits: dict[str, deque[float]] = {}
_hits_lock = threading.Lock()
_ID = re.compile(r"^[A-Za-z0-9_:.\-]{1,120}$")


def enabled() -> bool:
    return os.environ.get("FRONTIER_FLOW_EXPLORER", "1").strip() not in (
        "0",
        "false",
        "off",
    )


def _limit_rate(uid: str) -> None:
    now = time.monotonic()
    with _hits_lock:
        q = _hits.setdefault(uid, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_PER_MIN:
            raise HTTPException(
                429, "Too many requests to the Flow Explorer; wait a minute."
            )
        q.append(now)


def _ctx(request: Request, cutoff: str | None = None) -> build.Ctx:
    if not enabled():
        raise HTTPException(404, "Not found.")
    tenant = tenancy.require(request)
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not tenancy.is_org_admin(uid, tenant.tenant_id):
        tenancy.record_denial(
            uid or None, tenant.tenant_id, "admin:data-ops:flow", "admin"
        )
        raise HTTPException(403, "Administrators of this organisation only.")
    _limit_rate(uid)
    if cutoff is not None:
        try:
            d = date.fromisoformat(cutoff)
        except ValueError as exc:
            raise HTTPException(422, "as_of must be a date (YYYY-MM-DD).") from exc
        if d > date.today():
            raise HTTPException(422, "as_of cannot be in the future.")
    return build.Ctx(tenant=tenant, user_id=uid, reader=READER, cutoff=cutoff)


def _id(value: str | None, name: str) -> str | None:
    if value is not None and not _ID.match(value):
        raise HTTPException(422, f"{name} is not a valid id.")
    return value


async def _run(response: Response, fn: Callable[[], Any]) -> Any:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await run_in_threadpool(fn)
    except LookupError as exc:
        raise HTTPException(
            404, "Not found."
        ) from exc  # one answer for "hidden" and "never existed"
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(
            503, f"A data source of the Flow Explorer is unavailable: {exc}."
        ) from exc


class ViewParams(BaseModel):
    view: str = Field(pattern="^(module|agent|lineage)$")
    module_id: str | None = Field(default=None, max_length=120)
    agent_id: str | None = Field(default=None, max_length=120)
    run_id: str | None = Field(default=None, max_length=120)
    subject_id: str | None = Field(default=None, max_length=120)
    depth: int = Field(default=3, ge=1, le=MAX_DEPTH)
    limit: int = Field(default=MAX_NODES, ge=1, le=MAX_NODES)
    as_of: str | None = Field(default=None, max_length=10)


def _graph(ctx: build.Ctx, p: ViewParams) -> dict[str, Any]:
    for k in ("module_id", "agent_id", "run_id", "subject_id"):
        _id(getattr(p, k), k)
    g, pin, scope, extra = views.view_graph(
        ctx,
        p.view,
        module_id=p.module_id,
        agent_id=p.agent_id,
        run_id=p.run_id,
        subject_id=p.subject_id,
        depth=p.depth,
    )
    return views.respond(
        ctx,
        p.view,
        {**scope, "as_of": p.as_of, "entity_ids": []},
        g,
        pin,
        p.limit,
        extra,
    )


@router.get("/facets")
async def get_facets(
    request: Request, response: Response, as_of: str | None = None
) -> dict[str, Any]:
    """The modules (9 canonical + unmapped folders), agents, lineage subjects and adapter states of the caller's
    organisation; nothing of another organisation is listed or counted."""
    ctx = await run_in_threadpool(_ctx, request, as_of)
    return await _run(response, lambda: views.facets(ctx))


@router.get("/graph")
async def get_graph(
    request: Request,
    response: Response,
    view: str = Query(pattern="^(module|agent|lineage)$"),
    module_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    subject_id: str | None = None,
    depth: int = Query(default=3, ge=1, le=MAX_DEPTH),
    limit: int = Query(default=MAX_NODES, ge=1, le=MAX_NODES),
    as_of: str | None = None,
) -> dict[str, Any]:
    """One view of the organisation's flow: nodes with independent processing / quality / certification / evidence
    states and edges with their evidence class. A small graph is a true graph: nothing is filled in."""
    p = ViewParams(
        view=view,
        module_id=module_id,
        agent_id=agent_id,
        run_id=run_id,
        subject_id=subject_id,
        depth=depth,
        limit=limit,
        as_of=as_of,
    )
    ctx = await run_in_threadpool(_ctx, request, as_of)
    return await _run(response, lambda: _graph(ctx, p))


@router.get("/nodes/{node_id}")
async def get_node(
    node_id: str,
    request: Request,
    response: Response,
    view: str = Query(pattern="^(module|agent|lineage)$"),
    module_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    subject_id: str | None = None,
    depth: int = Query(default=3, ge=1, le=MAX_DEPTH),
    as_of: str | None = None,
    tab: str = Query(
        default="overview", pattern="^(overview|quality|lineage|runs|usage|access)$"
    ),
) -> dict[str, Any]:
    """A node of the given view with its six tabs (overview, quality, lineage, runs, usage, access), resolved only
    inside the caller's organisation's graph."""
    _id(node_id, "node_id")
    ctx = await run_in_threadpool(_ctx, request, as_of)

    def go() -> dict[str, Any]:
        for k, v in (
            ("module_id", module_id),
            ("agent_id", agent_id),
            ("run_id", run_id),
            ("subject_id", subject_id),
        ):
            _id(v, k)
        g, _, _, _ = views.view_graph(
            ctx,
            view,
            module_id=module_id,
            agent_id=agent_id,
            run_id=run_id,
            subject_id=subject_id,
            depth=depth,
        )
        return {
            **views.node_detail(ctx, g, node_id),
            "tab": tab,
            "policy_version": views.POLICY_VERSION,
        }

    return await _run(response, go)


@router.get("/impact")
async def get_impact(
    request: Request,
    response: Response,
    node_id: str,
    view: str = Query(pattern="^(module|agent|lineage)$"),
    module_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    subject_id: str | None = None,
    direction: str = Query(default="downstream", pattern="^(downstream|upstream)$"),
    max_depth: int = Query(default=4, ge=1, le=MAX_DEPTH),
    as_of: str | None = None,
) -> dict[str, Any]:
    """What a node reaches, bounded, each target confirmed / possible / unknown by the weakest link on its path."""
    _id(node_id, "node_id")
    ctx = await run_in_threadpool(_ctx, request, as_of)

    def go() -> dict[str, Any]:
        g, _, _, _ = views.view_graph(
            ctx,
            view,
            module_id=module_id,
            agent_id=agent_id,
            run_id=run_id,
            subject_id=subject_id,
            depth=max_depth,
        )
        return views.impact(g, node_id, direction, max_depth)

    return await _run(response, go)


@router.get("/agent-runs")
async def get_agent_runs(
    request: Request,
    response: Response,
    agent_id: str | None = None,
    cursor: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    """The organisation's recorded Chief of Staff runs (newest first), optionally those the agent took part in. The
    person's message is never listed."""
    _id(agent_id, "agent_id")
    ctx = await run_in_threadpool(_ctx, request)
    if cursor is not None:
        try:
            from datetime import datetime  # noqa: PLC0415

            datetime.fromisoformat(cursor)
        except ValueError as exc:
            raise HTTPException(422, "cursor is not valid.") from exc

    def go() -> dict[str, Any]:
        rows = READER.agent_runs(ctx.tid, agent_id=agent_id, limit=limit, before=cursor)
        names = READER.people(ctx.tid)
        runs = [
            {
                "run_id": r["thread_id"],
                "status": r["status"],
                "started_at": build.iso(r["created_at"]),
                "finished_at": build.iso(r["updated_at"]),
                "agents": r["agents"],
                "person": (names.get(r["user_id"]) or {}).get("name") or "a member",
            }
            for r in rows
        ]
        return {
            "runs": runs,
            "pagination": {
                "cursor": runs[-1]["started_at"] if len(runs) == limit else None,
                "has_more": len(runs) == limit,
            },
        }

    return await _run(response, go)


@router.get("/agent-runs/{run_id}/events")
async def get_run_events(
    run_id: str,
    request: Request,
    response: Response,
    cursor: int = Query(default=0, ge=0, le=10_000),
    limit: int = Query(default=100, ge=1, le=100),
) -> dict[str, Any]:
    """A recorded run's events in order (run, model invocations, tool calls with what they read), read-only: replay
    never re-executes anything, and a run without recorded tool events says so."""
    _id(run_id, "run_id")
    ctx = await run_in_threadpool(_ctx, request)
    return await _run(response, lambda: views.run_events(ctx, run_id, cursor, limit))


class ExportIn(ViewParams):
    graph_version: str = Field(min_length=6, max_length=40)
    format: str = Field(default="json", pattern="^json$")


@router.post("/export")
async def export(
    body: ExportIn, request: Request, response: Response
) -> dict[str, Any]:
    """The same authorised view, rebuilt on the server from its sources, with its provenance labels; refused (409)
    when the graph changed since the version the person saw."""
    ctx = await run_in_threadpool(_ctx, request, body.as_of)

    def go() -> dict[str, Any]:
        out = _graph(ctx, body)
        if out["graph_version"] != body.graph_version:
            raise HTTPException(
                409,
                {
                    "code": "REVISION_MISMATCH",
                    "graph_version": out["graph_version"],
                    "message": "The graph changed since you loaded it; refresh and export again.",
                },
            )
        return {
            "export": "frontier-flow-explorer",
            "organisation": ctx.tenant.display_name,
            "format": "json",
            "exported_by": ctx.user_id,
            **out,
        }

    return await _run(response, go)
