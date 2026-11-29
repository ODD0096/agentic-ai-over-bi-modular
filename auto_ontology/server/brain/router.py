"""Company Brain read API (FF-V-09): certified facts, for the person's own module access."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from auto_ontology.server import tenancy

from . import facts, objects, outbox

router = APIRouter()


@router.get("/brain/facts", response_model=list[facts.Fact])
async def list_facts(request: Request, kind: str = "variance_case", period: str | None = None) -> list[facts.Fact]:
    """Certified business facts the person may read: the accepted variance cases (WS4, G1) of Budgeting & FP&A, or with
    ``kind=approved_forecast`` each prediction's current approved forecast by month (certified once published), or with
    ``kind=released_outlook`` the released FP&A outlook's P&L, balance sheet and cash flow by entity and month, each with its source record and version, certification ``CERTIFIED`` / ``STALE`` / ``PROJECTION_PENDING``. A person
    without the owning module gets an empty list — no titles, no counts."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    if kind == "released_outlook":
        return await run_in_threadpool(facts.outlook_facts, tenant.tenant_id, uid, period)
    if kind == "approved_forecast":
        return await run_in_threadpool(facts.forecast_facts, tenant.tenant_id, uid, period)
    if kind != "variance_case":
        return []
    return await run_in_threadpool(facts.variance_facts, tenant.tenant_id, uid, period)


@router.get("/brain/facts/{business_object_id}", response_model=facts.Fact)
async def get_fact(business_object_id: str, request: Request) -> facts.Fact:
    """One certified fact by its id; 404 when it does not exist or the person may not read its module."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(facts.fact, tenant.tenant_id, uid, business_object_id)


@router.get("/brain/schemas")
async def get_schemas() -> dict:
    """The typed business objects of the Company Brain (B-01): the JSON schema of KPI, Entity, Period, VarianceResult,
    PredictiveForecastRun, FinancialForecastVersion, OfficialOutlook and Approval — the contract every certified fact
    is served in (its ``object``)."""
    return objects.schemas()


def _org_admin(request: Request) -> tuple[str, str]:
    tenant = tenancy.require(request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    if not tenancy.is_org_admin(uid, tenant.tenant_id):
        raise HTTPException(403, "Only an administrator of this organisation manages the Brain outbox.")
    return tenant.tenant_id, uid


@router.get("/brain/outbox")
async def outbox_status(request: Request) -> dict:
    """The Company Brain outbox (B-02), for an administrator of the organisation: events per kind and status
    (pending, projected, stale, rejected, failed) and the failed or rejected ones with their error."""
    tenant_id, _ = await run_in_threadpool(_org_admin, request)
    return await run_in_threadpool(outbox.status, tenant_id)


class ReprocessIn(BaseModel):
    kind: str | None = None
    reason: str


@router.post("/brain/outbox/reprocess")
async def outbox_reprocess(body: ReprocessIn, request: Request) -> dict:
    """An administrator puts the outbox events of a kind (or all) back to pending, with a reason (audited), and
    projects them again; projection is idempotent, so nothing is written twice."""
    tenant_id, uid = await run_in_threadpool(_org_admin, request)
    n = await run_in_threadpool(outbox.reprocess, tenant_id, uid, body.kind, body.reason)
    return {"requeued": n, "result": await run_in_threadpool(outbox.drain, tenant_id, 500)}
