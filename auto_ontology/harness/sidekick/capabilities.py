"""The Sidekick's read capabilities beyond slice 1 (ADR-21 §2): metric definitions, the approved forecast, a what-if
scenario, the person's memories and web search. Each reuses the app's own function, with the organisation and person
taken from the server context, and keeps to its Admin settings (``sidekick.settings``) and Admin → Tools switch.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from auto_ontology.harness.contracts import EvidenceRef, ServerContext, StrictInput
from auto_ontology.harness.gateway import CapabilityError, CapabilitySpec, Gateway


def _cfg(ctx: ServerContext) -> dict[str, Any]:
    from auto_ontology.harness.sidekick import settings  # noqa: PLC0415

    return settings.values(ctx.tenant_id)


# --------------------------------------------------------------------------- metric.read


class MetricIn(StrictInput):
    query: str = Field(default="", max_length=200)


class MetricOut(BaseModel):
    metrics: list[dict[str, Any]]


def metric_read(ctx: ServerContext, inp: MetricIn) -> tuple[MetricOut, list[EvidenceRef]]:
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    words = {w for w in inp.query.casefold().split() if len(w) > 2}
    out = []
    for mid, v in registry.for_tenant(ctx.tenant).in_force().items():
        m = v.metric
        text = " ".join([m.id, m.name, *m.synonyms, m.description]).casefold()
        if words and not any(w in text for w in words):
            continue
        out.append({"id": m.id, "name": m.name, "unit": m.unit, "currency": m.currency, "description": m.description,
                    "version": v.version, "status": v.status, "owner": v.owner, "synonyms": list(m.synonyms)[:6]})
    out = out[:12]
    refs = [EvidenceRef(kind="metric_definition", ref=f"metric:{m['id']}:v{m['version']}") for m in out]
    return MetricOut(metrics=out), refs


# --------------------------------------------------------------------------- variance.read


class VarianceIn(StrictInput):
    period: str | None = Field(default=None, max_length=16, description="the dashboard's period, e.g. mom or ytd")
    entity: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)


class VarianceOut(BaseModel):
    facts: list[str]
    result: dict[str, Any]


def _variance_availability(ctx: ServerContext) -> str | None:
    no = _scenario_availability(ctx)  # the same condition: the organisation binds the FP&A cockpit's data
    return no.replace("(the driver model)", "(the variances)") if no else None


def variance_read(ctx: ServerContext, inp: VarianceIn) -> tuple[VarianceOut, list[EvidenceRef]]:
    """The cockpit's variance result (FF-V-04): the Performance & Variance dashboard's own figures, for the person's
    access and filters, with each figure's row. The agent takes variances from here, never from its own arithmetic."""
    from auto_ontology.server.fpa import variance_contract as vc  # noqa: PLC0415

    filters = {k: v for k, v in (("entity", inp.entity), ("region", inp.region)) if v}
    res = vc.result(ctx.tenant, ctx.user_id, inp.period, filters)
    top = [ln for ln in res.lines if ln.level == 0]  # the entities; the cost centres and accounts stay on the screen
    small = res.model_dump(include={"contract", "period", "filters", "sign", "comparisons", "headline", "bridge",
                                    "evidence"})
    small["entities"] = [ln.model_dump() for ln in top]
    refs = [EvidenceRef(kind="dashboard_tile", ref=f"{res.evidence.dashboard}#{t}") for t in res.evidence.tiles]
    lines = vc.facts(res)
    # the reviewed explanations (FF-V-09): certified Company Brain facts are the accepted cases; an open case is a draft
    # and is said to be one — an agent never presents a draft explanation as accepted, and never accepts one
    from auto_ontology.server.brain import facts as brain  # noqa: PLC0415
    from auto_ontology.server.fpa import store  # noqa: PLC0415

    certified = brain.variance_facts(ctx.tenant_id, ctx.user_id)
    for f in certified:
        c = f.content
        if f.certification == "STALE":  # never quoted as current: the accepted figure beside the current one
            lines.append(f"Accepted variance now STALE: {c.get('entity_name') or f.entity_id} {c.get('line')}, {f.period}: "
                         f"accepted {f.certified_value:+,.1f} {f.unit}, now {c.get('current_value'):+,.1f} {f.unit} "
                         f"(revision {c.get('current_revision')}): to be accepted again [brain:{f.business_object_id}]")
            continue
        lines.append(f"Accepted variance ({f.certification}, gate G1): {c.get('entity_name') or f.entity_id} "
                     f"{c.get('line')}, {f.period}: {f.certified_value:+,.1f} {f.unit} against {c.get('comparison_name')}; "
                     f"commentary: {c.get('commentary')} [brain:{f.business_object_id}]" if f.certified_value is not None
                     else f"Accepted variance {f.business_object_id}: {f.certification} [brain:{f.business_object_id}]")
    if brain._may_read(ctx.tenant_id, ctx.user_id):
        for c in store.q("SELECT id, entity_id, line, variance, state, materiality FROM fpa_variance_case "
                         "WHERE tenant_id=%s AND material AND state <> 'closed' AND source_hash IS NOT NULL "
                         "ORDER BY abs(variance) DESC LIMIT 6", (ctx.tenant_id,)):
            name = (c.get("materiality") or {}).get("entity_name") or c["entity_id"]
            lines.append(f"Open variance case (draft, not accepted; state {c['state']}): {name} {c['line']} "
                         f"{float(c['variance']):+,.1f} USD m [fpa_variance_case:{c['id']}]")
    small["certified_cases"] = [f.model_dump() for f in certified]
    refs += [EvidenceRef(kind="dashboard_tile", ref=f"brain:{f.business_object_id}") for f in certified]
    return VarianceOut(facts=lines, result=_plain(small)), refs


# --------------------------------------------------------------------------- forecast.read


class ForecastIn(StrictInput):
    spec_id: int | None = Field(default=None, ge=1)


class ForecastOut(BaseModel):
    official_only: bool
    forecasts: list[dict[str, Any]]


def forecast_read(ctx: ServerContext, inp: ForecastIn) -> tuple[ForecastOut, list[EvidenceRef]]:
    """The organisation's approved (official) forecasts; with a spec id, that prediction's compact card."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    official_only = bool(_cfg(ctx)["forecast.official_only"])
    if inp.spec_id is not None:
        card = approved.card(ctx.tenant_id, inp.spec_id)
        rows = [card] if card else []
    else:  # the approver by name, as people know them, beside the id the register keeps (F02, 19 Nov 2026)
        rows = [{**r, "approved_by": approved.approver_name(r.get("authorized_by"))}
                for r in approved.latest(ctx.tenant_id)[:20]]
    refs = [EvidenceRef(kind="forecast_run", ref=f"forecast_run:{r.get('forecast_run_id') or r.get('run_id')}")
            for r in rows if isinstance(r, dict) and (r.get("forecast_run_id") or r.get("run_id"))]
    return ForecastOut(official_only=official_only, forecasts=[_plain(r) for r in rows]), refs


# --------------------------------------------------------------------------- scenario.preview


class ScenarioIn(StrictInput):
    drivers: dict[str, float] = Field(default_factory=dict, max_length=12)


class ScenarioOut(BaseModel):
    drivers_used: dict[str, float]
    result: dict[str, Any]
    note: str


def _scenario_availability(ctx: ServerContext) -> str | None:
    tenant = ctx.tenant
    if hasattr(tenant, "has_module") and not tenant.has_module("budgeting_fpa"):
        return "your organisation does not use Budgeting & FP&A (the driver model)"
    from modules._platform import registry  # noqa: PLC0415

    mod = registry.get("budgeting_fpa")
    if not mod or not mod.binds(getattr(tenant, "tenant_id", ""), "cockpit"):
        return "your organisation's Budgeting & FP&A has no FP&A cockpit data (the driver model)"
    return None


def scenario_preview(ctx: ServerContext, inp: ScenarioIn) -> tuple[ScenarioOut, list[EvidenceRef]]:
    """A what-if on the driver model (the FP&A cockpit's): nothing is written to a plan; the what-if is audited."""
    from fastapi import HTTPException  # noqa: PLC0415

    from auto_ontology.server.fpa.cockpit import router as cockpit  # noqa: PLC0415

    limit = float(_cfg(ctx)["scenario.max_driver_change_pct"]) / 100.0
    if inp.drivers:
        base = cockpit.baseline(ctx.tenant)
        last = {d.get("label"): d.get("last") for d in base.get("drivers") or [] if isinstance(d, dict)}
        for name, value in inp.drivers.items():
            ref = last.get(name)
            if isinstance(ref, (int, float)) and ref and abs(value - ref) / abs(ref) > limit:
                raise CapabilityError(
                    f"{name} may move at most {limit:.0%} from its last value (Admin → Agents → Scenario)", "denied"
                )
    try:
        result = cockpit.what_if(ctx.tenant, ctx.user_id, dict(inp.drivers)) if inp.drivers else cockpit.baseline(ctx.tenant)
    except HTTPException as exc:
        detail = exc.detail.get("message") if isinstance(exc.detail, dict) else str(exc.detail)
        raise CapabilityError(str(detail)[:300], "denied" if exc.status_code in (403, 422) else "failed") from exc
    small = {k: result[k] for k in ("totals", "deltas", "drivers", "prediction", "unit") if k in result}
    return ScenarioOut(drivers_used=dict(inp.drivers), result=_plain(small),
                       note="a what-if on the driver model; the drivers are the person's input; nothing was saved"), [
        EvidenceRef(kind="scenario_preview", ref="budgeting_fpa.cockpit:what_if")]


# --------------------------------------------------------------------------- memory.read


class MemoryIn(StrictInput):
    pass


class MemoryOut(BaseModel):
    memories: list[dict[str, Any]]


def memory_read(ctx: ServerContext, inp: MemoryIn) -> tuple[MemoryOut, list[EvidenceRef]]:  # noqa: ARG001
    from auto_ontology.server.ecl_dashboard import personal  # noqa: PLC0415

    if not _cfg(ctx)["memory.use"]:
        raise CapabilityError("memories are switched off for your organisation (Admin → Memory)", "denied")
    rows = personal._active(ctx.user_id, tenant_id=ctx.tenant_id)  # noqa: SLF001 — the app's own read of active memories
    out = [{"scope": r.get("scope"), "text": str(r.get("text") or r.get("content") or "")[:300]} for r in rows[:12]]
    return MemoryOut(memories=out), [EvidenceRef(kind="memory", ref=f"memory:{len(out)}")]


# --------------------------------------------------------------------------- web.search


class WebIn(StrictInput):
    query: str = Field(min_length=3, max_length=300)


class WebOut(BaseModel):
    external: bool = True
    summary: str
    sources: list[str]


def web_search(ctx: ServerContext, inp: WebIn) -> tuple[WebOut, list[EvidenceRef]]:
    """The model's own web mode (decision of 19 Nov 2026). External: never a figure about the organisation itself."""
    from auto_ontology.server.ecl_dashboard import agent_tasks, personal  # noqa: PLC0415

    cfg = _cfg(ctx)
    if not cfg["web.enabled"]:
        raise CapabilityError("web search is switched off for your organisation (Admin → Agents → Web)", "denied")
    if not personal.web_search_allowed(ctx.user_id):
        raise CapabilityError("web search is off in your own settings", "denied")
    text = agent_tasks.web_search(ctx.tenant, inp.query)
    summary, _, tail = text.partition("\nSources: ")
    blocked = [b.casefold() for b in cfg["web.blocked_sites"]]
    sources = [s.strip() for s in tail.split(",") if s.strip() and not any(b in s.casefold() for b in blocked)]
    return WebOut(summary=summary.strip()[:1500], sources=sources[:6]), [
        EvidenceRef(kind="external_web", ref=f"web:{len(sources)}")]


def _plain(value: Any) -> Any:
    from auto_ontology.server.packs.tenantdb import _plain as plain  # noqa: PLC0415

    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return plain(value)


def register(gw: Gateway) -> Gateway:
    gw.register(CapabilitySpec("metric.read", "1.0.0", "read", "The organisation's registered metric definitions.",
                               MetricIn, MetricOut, metric_read, timeout_s=15))
    gw.register(CapabilitySpec("forecast.read", "1.0.0", "read", "The organisation's approved forecasts.",
                               ForecastIn, ForecastOut, forecast_read, timeout_s=20))
    gw.register(CapabilitySpec("variance.read", "1.0.0", "read",
                               "The FP&A cockpit's variance result: the dashboard's own variances with their scope, "
                               "comparison version, coverage and checks.",
                               VarianceIn, VarianceOut, variance_read, timeout_s=60,
                               availability=_variance_availability))
    gw.register(CapabilitySpec("scenario.preview", "1.0.0", "read",
                               "A what-if on the driver model; nothing is saved, the what-if is audited.",
                               ScenarioIn, ScenarioOut, scenario_preview, timeout_s=30,
                               availability=_scenario_availability))
    gw.register(CapabilitySpec("memory.read", "1.0.0", "read", "The person's and the organisation's active memories.",
                               MemoryIn, MemoryOut, memory_read, timeout_s=10))
    gw.register(CapabilitySpec("web.search", "1.0.0", "read",
                               "Web search in the model's own web mode; external sources, never organisation figures.",
                               WebIn, WebOut, web_search, timeout_s=60))
    return gw
