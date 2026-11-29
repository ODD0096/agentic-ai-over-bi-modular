"""Who may read Predictive Intelligence at all (FF-PF-15, PF-P1-07).

Official forecasts are company-level objects. A member whose Budgeting & FP&A data scope is narrower than the
organisation (an entity, business unit or cost centre) reads none of them — not on the Forecasts screens, not through
the model work areas, not in a dashboard tile. Owner decision taken as the safe option (25 Nov 2026), reversible: until
a forecast can be tied to the FP&A hierarchy, a narrower scope is a deny, including for model roles.
"""

from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from auto_ontology.server import tenancy


def _limited(request: Request) -> bool:
    try:
        tenant = tenancy.require(request)
    except HTTPException:
        return False  # the route itself refuses an unsigned or unknown caller
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    return fpa_forecast.limited(tenant.tenant_id, request.headers.get(tenancy.USER_HEADER) or "")


async def forecast_reader(request: Request) -> None:
    """A dependency on every Predictive route: 403 for a narrower FP&A scope."""
    if await run_in_threadpool(_limited, request):
        from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": fpa_forecast.OUTSIDE_SCOPE})
