"""Admin → Data → Metrics: the organisation's registered metrics, their versions, a proposed change and its decision.

Reading is open to every member of the organisation (a definition is how a figure is made, not the figure).
Proposing and deciding are for the organisation's administrators. The person who proposed a change never approves it
(two administrators, like widgets and prompts; screen audit 20 Nov 2026), and an approved metric has a named owner.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy
from auto_ontology.server.metrics import compiler, conflicts, registry, store
from auto_ontology.server.metrics.definition import DefinitionError, MetricDef, check

router = APIRouter()

# the fields a proposed change may set (the id and module stay; status is the store's)
EDITABLE = (
    "name",
    "synonyms",
    "description",
    "expression",
    "where",
    "formula",
    "time_column",
    "time_basis",
    "period_dates",
    "per_day",
    "unit",
    "unit_label",
    "currency",
    "currency_column",
    "grain",
    "higher_is_better",
    "dimensions",
    "source",
    "decided",
    "shown_on",
)


def _approval_mode(tenant_id: str) -> str:
    try:
        from auto_ontology.server.predict import governance  # noqa: PLC0415

        return governance.approval_mode(tenant_id)
    except Exception:  # noqa: BLE001 — unknown: the stricter mode
        return "separated"


def _admin(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require(request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    if not tenancy.is_org_admin(uid, tenant.tenant_id):
        raise HTTPException(
            403, "Only an administrator of your organisation can change its metrics."
        )
    return tenant, uid


def _reason(text: str | None) -> str:
    t = " ".join((text or "").split())
    if len(t) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    return t[:500]


def _diff(a: dict[str, Any] | None, b: dict[str, Any]) -> list[dict[str, Any]]:
    a = a or {}
    return [
        {"field": k, "from": a.get(k), "to": b.get(k)}
        for k in EDITABLE
        if a.get(k) != b.get(k)
    ]


def _summary(org: registry.OrgMetrics, mid: str) -> dict[str, Any]:
    vs = org.versions.get(mid, [])
    cur = org.current(mid)
    show = cur or vs[-1]
    m = show.metric
    return {
        "id": mid,
        "name": m.name,
        "module": m.module,
        "unit": m.unit,
        "unit_label": m.unit_label,
        "currency": m.currency,
        "grain": m.grain,
        "version": show.version,
        "status": show.status,
        "in_force": cur is not None,
        "owner": show.owner,
        "definition": registry.readable(org, m),
        "source_tables": org.source_tables(m),
        "dimensions": sorted(m.dimensions),
        "shown_on": list(m.shown_on),
        "pending": next(
            (v.version for v in vs if v.status == "draft" and v is not show), None
        ),
        "synonyms": list(m.synonyms),
    }


def list_metrics(tenant: tenancy.Tenant) -> dict[str, Any]:
    org = registry.for_tenant(tenant)
    found = conflicts.find(org)
    return {
        "metrics": [_summary(org, k) for k in sorted(org.versions)],
        "conflicts": found,
        "store": org.store_state,
        "approval_mode": _approval_mode(tenant.tenant_id),
    }


def metric_detail(tenant: tenancy.Tenant, mid: str) -> dict[str, Any]:
    org = registry.for_tenant(tenant)
    if mid not in org.versions:
        raise HTTPException(404, "No such metric.")
    versions = []
    prev: dict[str, Any] | None = None
    for v in org.versions[mid]:
        d = v.public()
        d["diff"] = _diff(prev, d["definition"]) if prev is not None else []
        d["readable"] = registry.readable(org, v.metric)
        versions.append(d)
        prev = d["definition"]
    example = None
    if org.current(mid) is not None:
        try:
            # the statement the registry compiles for the latest month (read here, never run here)
            today = date.today()
            c = compiler.compile_sql(
                org, mid, start=date(today.year, today.month, 1), end=today
            )
            example = c.sql
        except compiler.CompileError as e:
            example = f"-- {e}"
    return {
        **_summary(org, mid),
        "versions": versions,
        "compiled_example": example,
        "conflicts": [c for c in conflicts.find(org) if c.get("metric") == mid],
        "approval_mode": _approval_mode(tenant.tenant_id),
        "store": org.store_state,
    }


class ProposeIn(BaseModel):
    changes: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    # the person accountable for the definition (a person of the organisation)
    owner: str | None = None


def _owner(tenant: tenancy.Tenant, owner: str | None) -> str | None:
    if not owner:
        return None
    if owner not in tenancy.people_of(tenant.tenant_id):
        raise HTTPException(422, "The owner must be a person of your organisation.")
    return owner


def propose(
    tenant: tenancy.Tenant, uid: str, mid: str, body: ProposeIn
) -> dict[str, Any]:
    reason = _reason(body.reason)
    org = registry.for_tenant(tenant)
    if mid not in org.versions:
        raise HTTPException(404, "No such metric.")
    unknown = sorted(set(body.changes) - set(EDITABLE))
    if unknown:
        raise HTTPException(
            422, f"These fields cannot be changed here: {', '.join(unknown)}."
        )
    base = (org.current(mid) or org.versions[mid][-1]).metric
    try:
        m = MetricDef(
            **{
                **base.public(),
                **body.changes,
                "id": mid,
                "module": base.module,
                "status": "draft",
            }
        )
        check(m, org.contract(m.module), set(org.versions))
        compiler.check_formula_dimensions(org, m)
    except (DefinitionError, ValueError) as e:
        raise HTTPException(
            422, f"The definition does not pass: {str(e).splitlines()[0][:300]}"
        ) from e
    if m.public() | {"status": None} == base.public() | {"status": None}:
        raise HTTPException(422, "Nothing changed.")
    if org.store_state != "ok":
        raise HTTPException(
            503,
            "Metric versions cannot be stored right now (the store is "
            f"{org.store_state.replace('_', ' ')}).",
        )
    seed = next((v for v in org.versions[mid] if v.origin == "seed"), None)
    try:
        version = store.propose(
            tenant.tenant_id,
            m,
            actor=uid,
            reason=reason,
            shipped=seed.metric if seed else None,
            shipped_owner=seed.owner if seed else None,
            owner=_owner(tenant, body.owner),
        )
    except store.StoreError as e:
        raise HTTPException(e.status, str(e)) from e
    registry.invalidate(tenant.tenant_id)
    return {"metric": mid, "version": version, "status": "draft"}


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = ""
    # names the owner with the approval when the proposed version has none
    owner: str | None = None


def decide(
    tenant: tenancy.Tenant, uid: str, mid: str, version: int, body: DecideIn
) -> dict[str, Any]:
    reason = (
        _reason(body.reason)
        if body.decision == "reject"
        else " ".join((body.reason or "").split())[:500]
    )
    org = registry.for_tenant(tenant)
    if mid not in org.versions:
        raise HTTPException(404, "No such metric.")
    if org.store_state != "ok":
        raise HTTPException(503, "Metric versions cannot be stored right now.")
    seed = next((v for v in org.versions[mid] if v.origin == "seed"), None)
    try:
        if seed is not None and version == 1 and seed.status == "draft":
            store.ensure_history(
                tenant.tenant_id, seed.metric, actor=uid, owner=seed.owner
            )
        out = store.decide(
            tenant.tenant_id,
            mid,
            version,
            actor=uid,
            approve=body.decision == "approve",
            reason=reason,
            mode=_approval_mode(tenant.tenant_id),
            owner=_owner(tenant, body.owner),
        )
    except store.StoreError as e:
        raise HTTPException(e.status, str(e)) from e
    registry.invalidate(tenant.tenant_id)
    return out


# ----------------------------------------------------------------------------------------------- API


@router.get("/metrics")
async def get_metrics(request: Request) -> dict[str, Any]:
    """Your organisation's registered metrics: each one's definition in force, its version and status, and every
    conflict with another source (glossary, dashboard cards, measure files)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(list_metrics, tenant)


@router.get("/metrics/{metric_id}")
async def get_metric(metric_id: str, request: Request) -> dict[str, Any]:
    """One metric: its definition in force, every version with what changed, and the SQL the registry compiles."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(metric_detail, tenant, metric_id)


def monthly(tenant: tenancy.Tenant, mid: str, asof: date, back: int = 6) -> dict[str, Any]:
    """A metric's approved version in force, month by month: the ``back`` months up to the month of ``asof`` and the same
    months a year earlier. A metric with no approved version is refused (a draft is never read)."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    org = registry.for_tenant(tenant)
    if org.current(mid) is None:
        raise HTTPException(404, "This metric has no approved version in force.")
    m = org.current(mid).metric
    first = date(asof.year, asof.month, 1)

    def shift(d: date, k: int) -> date:
        n = d.year * 12 + d.month - 1 + k
        return date(n // 12, n % 12 + 1, 1)

    def end_of(d: date) -> date:
        return date.fromordinal(shift(d, 1).toordinal() - 1)

    rows: list[dict[str, Any]] = []
    for k in range(-back, 1):
        for series, start in (("Actual", shift(first, k)), ("Prior year", shift(first, k - 12))):
            try:
                c = compiler.compile_sql(org, mid, start=start, end=end_of(start))
            except compiler.CompileError as e:
                raise HTTPException(422, str(e)) from e
            got = tenantdb.query(tenant.catalog_database, c.sql, timeout_s=30, max_rows=1)
            v = got[0].get("value") if got else None
            rows.append({"x": shift(first, k).isoformat(), "series": series, "value": None if v is None else float(v)})
    return {"id": mid, "name": m.name, "unit": m.unit_label or m.unit, "version": org.current(mid).version, "rows": rows}


@router.get("/metrics/{metric_id}/monthly")
async def get_metric_monthly(metric_id: str, request: Request, asof: date, back: int = 6) -> dict[str, Any]:
    """An approved metric month by month up to the month of ``asof``, with the same months a year earlier: what the
    forecast block draws for a metric added from the registry (no forecast model of its own yet)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(monthly, tenant, metric_id, asof, max(1, min(back, 24)))


@router.post("/metrics/{metric_id}/versions")
async def propose_version(
    metric_id: str, body: ProposeIn, request: Request
) -> dict[str, Any]:
    """Propose a change to a metric (an administrator, with a reason): stored as a draft, used once approved."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(propose, tenant, uid, metric_id, body)


@router.post("/metrics/{metric_id}/versions/{version}/decision")
async def decide_version(
    metric_id: str, version: int, body: DecideIn, request: Request
) -> dict[str, Any]:
    """Approve or turn down a proposed version (an administrator; in separated mode not the person who proposed it)."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(decide, tenant, uid, metric_id, version, body)
