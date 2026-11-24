"""Company Brain read API (FF-V-09): certified facts, for the person's own module access."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from auto_ontology.server import tenancy

from . import facts

router = APIRouter()


@router.get("/brain/facts", response_model=list[facts.Fact])
async def list_facts(request: Request, kind: str = "variance_case", period: str | None = None) -> list[facts.Fact]:
    """Certified business facts the person may read: today the accepted variance cases (WS4, G1) of Budgeting & FP&A,
    each with its source record and version, certification ``CERTIFIED`` / ``STALE`` / ``PROJECTION_PENDING``. A person
    without the owning module gets an empty list — no titles, no counts."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    if kind != "variance_case":
        return []
    return await run_in_threadpool(facts.variance_facts, tenant.tenant_id, uid, period)


@router.get("/brain/facts/{business_object_id}", response_model=facts.Fact)
async def get_fact(business_object_id: str, request: Request) -> facts.Fact:
    """One certified fact by its id; 404 when it does not exist or the person may not read its module."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(facts.fact, tenant.tenant_id, uid, business_object_id)
