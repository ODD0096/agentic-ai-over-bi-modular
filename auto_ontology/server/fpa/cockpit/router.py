"""``/api/fpa-cockpit/scenario`` — Scenario Planning on the FP&A cockpit.

GET: the baseline (each driver of the promoted Group EBITDA driver model with its history's min, last, max, sd and
P10/P90, the presets, and the year: actual to date, the model's open months at the drivers' last values, the budget,
the latest and the prior latest estimate). POST ``{"drivers": {label: value}}``: the same year with those drivers.

The organisation comes from the signed request (``tenancy.require_module``: it must use the cockpit), never from the body. A what-if is never written
to a plan version; each POST leaves an audit line (``pi_audit``, the forecast engine's audit trail).
"""

from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server import tenancy
from auto_ontology.server.packs import tenantdb
from auto_ontology.server.predict import engines

from . import forecasting, scenario

router = APIRouter()


def require_cockpit(request: Request) -> tenancy.Tenant:
    """Budgeting & FP&A switched on for the caller's organisation, with the cockpit part of its contract bound (the
    scenario planner, the bridge and the forecast read that part); else 404, as for a module that is off."""
    tenant = tenancy.require_module(request, forecasting.MODULE)
    from modules._platform import registry  # noqa: PLC0415

    mod = registry.get(forecasting.MODULE)
    if not mod or not mod.binds(tenant.tenant_id, forecasting.PART):
        raise HTTPException(
            404,
            "The FP&A cockpit of Budgeting & FP&A is not set up for your organisation: its data "
            "binding does not provide the cockpit part.",
        )
    return tenant


P = "/fpa-cockpit/scenario"

_cache: dict[str, tuple[float, Any, dict[str, Any]]] = {}
_lock = threading.Lock()


GOVERNED_NOTE = (
    "The approved, deployed Group EBITDA driver model of Predictive Studio, as its latest official run refitted it: "
    "a what-if is inference on that model with the drivers moved, never written to a forecast or a plan version."
)
DEMO_NOTE = (
    "Not approved: no Group EBITDA driver model is approved and deployed in Predictive Studio yet, so this what-if runs "
    "on the demo forecast run's driver model. Approve and deploy “Group EBITDA with drivers” in Admin → Predictive to "
    "run it on the governed model."
)


def governed_version(tenant_id: str) -> dict[str, Any] | None:
    """The deployed Group EBITDA driver model version of Predictive Studio (owner, 20 Nov 2026: scenarios run on the
    same governed model as the forecasts), with its latest official run; None when there is none."""
    from auto_ontology.server.predict import store  # noqa: PLC0415

    try:
        return store.q(
            """SELECT mv.id, mv.version_label, mv.engine, mv.metrics, mv.artifact_path, mv.artifact_sha256, s.name,
                      s.config, mv.tenant_id, r.id AS run_id, r.prediction_as_of, r.model_artifact,
                      r.refit->>'artifact_sha256' AS run_sha256, r.created_at AS run_at,
                      ds.last_period, mv.created_at
                 FROM pi_model_version mv JOIN pi_spec s ON s.id = mv.spec_id
                 JOIN pi_deployment d ON d.model_version_id = mv.id AND d.status = 'active'
                 LEFT JOIN pi_dataset ds ON ds.id = (mv.evidence->>'dataset_id')::bigint
                 LEFT JOIN LATERAL (SELECT id, prediction_as_of, model_artifact, refit, created_at FROM pi_forecast_run
                                     WHERE model_version_id = mv.id AND official ORDER BY created_at DESC LIMIT 1) r ON true
                WHERE mv.tenant_id = %s AND mv.engine = 'gbm_drivers' AND s.name LIKE %s
                ORDER BY d.at DESC LIMIT 1""",
            (tenant_id, f"{forecasting.GROUP_EBITDA}%"),
            one=True,
        )
    except Exception:  # noqa: BLE001 — no predict store: the demo model, labelled as such
        return None


def _governed_meta(mv: dict[str, Any], path: str) -> dict[str, Any]:
    rolling = (mv.get("metrics") or {}).get("rolling") or {}
    last = mv["prediction_as_of"] if mv.get("run_id") else mv["last_period"]
    return {
        "prediction": forecasting.GROUP_EBITDA,
        "engine": mv["engine"],
        "run_at": (mv.get("run_at") or mv["created_at"]).isoformat(),
        "last_month": str(last)[:10],
        "horizon": int(
            (mv.get("config") or {}).get("horizon_months") or forecasting.SCENARIO_H
        ),
        "note": GOVERNED_NOTE,
        "governed": True,
        "model_version_id": mv["id"],
        "model_version": mv["version_label"],
        "specification": mv["name"],
        "official_run_id": mv.get("run_id"),
        "artifact": path,
        "drivers": [
            {
                "label": d["label"],
                "table": d["table"],
                "column": d.get("measure_column"),
                "unit": forecasting.unit_of(d.get("measure_column") or ""),
            }
            for d in (mv.get("config") or {}).get("drivers") or []
        ],
        "backtest": {
            "wape_pct": None
            if rolling.get("wape") is None
            else float(rolling["wape"]) * 100,
            "n_origins": rolling.get("n"),
            "horizon": int(
                (mv.get("config") or {}).get("horizon_months") or forecasting.SCENARIO_H
            ),
        },
    }


def _model(tenant_id: str, twelve: bool = False) -> tuple[Any, dict[str, Any]]:
    """The model a what-if runs on: the governed Group EBITDA driver model when one is approved and deployed (its
    official run's refitted artifact, else the version's own), otherwise the demo forecast run's driver model, labelled
    as not approved (``twelve``: its twelve-month fit, ``fit_scenario_model``, when there is one). Reloaded when the
    artifact changes."""
    mv = governed_version(tenant_id)
    if mv:
        path = next(
            (
                p
                for p in (mv.get("model_artifact"), mv.get("artifact_path"))
                if p and Path(p).exists()
            ),
            None,
        )
        if path:
            mtime = Path(path).stat().st_mtime
            with _lock:
                hit = _cache.get(tenant_id)
                if hit and hit[0] == mtime and hit[2].get("artifact") == path:
                    return hit[1], hit[2]
                # checked before it is deserialized (PF-P2-02): the run's recorded hash, or the version's
                if path == mv.get("model_artifact"):
                    model = engines.load(path, mv.get("run_sha256"))
                else:
                    from auto_ontology.server.predict.forecasts import version_model  # noqa: PLC0415

                    model = version_model(tenant_id, mv)
                meta = _governed_meta(mv, path)
                _cache[tenant_id] = (mtime, model, meta)
                return model, meta
    path, meta_p = (
        forecasting.artifact_path(tenant_id),
        forecasting.meta_path(tenant_id),
    )
    long_p = forecasting.scenario_artifact_path(tenant_id)
    if (
        twelve
        and long_p.exists()
        and forecasting.scenario_meta_path(tenant_id).exists()
    ):
        path, meta_p = long_p, forecasting.scenario_meta_path(tenant_id)
    key = f"{tenant_id}|{path.name}"
    if not path.exists() or not meta_p.exists():
        raise HTTPException(
            503,
            {
                "code": "NO_MODEL_RUN",
                "message": "Not connected yet: the forecast engine has not run "
                "for this organisation (python -m auto_ontology.server.fpa.cockpit.forecasting).",
            },
        )
    mtime = path.stat().st_mtime
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == mtime:
            return hit[1], hit[2]
        model, meta = engines.load(str(path)), json.loads(meta_p.read_text())
        meta = {**meta, "governed": False, "note": DEMO_NOTE}
        _cache[key] = (mtime, model, meta)
        return model, meta


def _context(tenant: tenancy.Tenant, meta: dict[str, Any]) -> dict[str, Any]:
    try:
        binding = forecasting.binding_with(tenant.tenant_id)
    except LookupError as exc:
        raise HTTPException(404, {"code": "NO_BINDING", "message": str(exc)}) from exc
    return forecasting.year_context(
        lambda sql: tenantdb.query(tenant.catalog_database, sql),
        binding,
        date.fromisoformat(meta["last_month"]),
        int(meta.get("horizon", forecasting.H)),
    )


def _common(model: Any, meta: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    h = len(ctx["open_months"])
    units = {d["label"]: d.get("unit", "") for d in meta.get("drivers", [])}
    sens = {s["label"]: s for s in scenario.sensitivity(model, h)}
    return {
        "prediction": meta["prediction"],
        "engine": meta["engine"],
        "run_at": meta["run_at"],
        "form": meta.get("form"),
        "note": meta.get("note"),
        # whether the what-if runs on the approved, deployed model (and which version, for its lineage)
        "governed": bool(meta.get("governed")),
        "model_version_id": meta.get("model_version_id"),
        "model_version": meta.get("model_version"),
        "specification": meta.get("specification"),
        "official_run_id": meta.get("official_run_id"),
        "backtest": meta.get("backtest"),
        "year": ctx["year"],
        "closed_months": ctx["closed_months"],
        "open_months": ctx["open_months"],
        "versions": ctx["versions"],
        "drivers": [
            {
                **{
                    k: sens[s["label"]][k]
                    for k in ("effect_plus_1sd", "effect_minus_1sd")
                },
                **s,
                "unit": units.get(s["label"], ""),
            }
            for s in scenario.driver_stats(model)
        ],
        "presets": scenario.presets(model, h),
        "presets_how": scenario.PRESET_HOW,
        "how": {
            "actual": "posted GL lines with their P&L sign, summed by month (gl_line.pl_amount_usd_m)",
            "model": (
                f"the approved {meta['engine']} model {meta.get('model_version')} of “{meta.get('specification')}”"
                if meta.get("governed")
                else f"the promoted {meta['engine']} model of the demo forecast run (not approved)"
            )
            + ", its step models evaluated for the open months with each driver held at the value shown (unset "
            "drivers at their last value)",
            "fy": "actual to date + the model's open months",
            "budget": "plan lines of the newest budget version of the year",
            "le": "plan lines of the newest latest estimate of the year; prior LE: the one before it",
        },
    }


def baseline(tenant: tenancy.Tenant) -> dict[str, Any]:
    model, meta = _model(tenant.tenant_id)
    ctx = _context(tenant, meta)
    return {**_common(model, meta, ctx), **scenario.evaluate(model, ctx)}


def what_if(
    tenant: tenancy.Tenant, user_id: str, drivers: dict[str, float]
) -> dict[str, Any]:
    model, meta = _model(tenant.tenant_id)
    stats = {s["label"]: s for s in scenario.driver_stats(model)}
    unknown = sorted(set(drivers) - set(stats))
    if unknown:
        raise HTTPException(
            422,
            {
                "code": "UNKNOWN_DRIVER",
                "message": f"Not a driver of this model: {', '.join(unknown)}",
            },
        )
    for k, v in drivers.items():
        s = stats[k]
        if not math.isfinite(v) or v < s["min"] or v > s["max"]:
            raise HTTPException(
                422,
                {
                    "code": "OUT_OF_RANGE",
                    "message": f"{k} must lie within its history ({s['min']:.4g} to {s['max']:.4g}).",
                },
            )
    ctx = _context(tenant, meta)
    out = {**_common(model, meta, ctx), **scenario.evaluate(model, ctx, drivers)}
    try:
        from auto_ontology.server.predict import store  # noqa: PLC0415

        store.audit(
            tenant.tenant_id,
            user_id or "unknown",
            "scenario.what_if",
            "fpa_cockpit_scenario",
            meta["prediction"],
            {
                "drivers": drivers,
                "fy_working": out["totals"]["fy_working"],
                "fy_baseline": out["totals"]["fy_baseline"],
                "model_run_at": meta["run_at"],
                "note": "a what-if; nothing written to a plan version",
            },
        )
    except Exception as exc:  # noqa: BLE001 — refuse rather than answer without the audit line
        raise HTTPException(
            503,
            {
                "code": "AUDIT_UNAVAILABLE",
                "message": "The what-if could not be recorded.",
            },
        ) from exc
    return out


class WhatIf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    drivers: dict[str, float] = Field(default_factory=dict)


@router.get(P)
async def get_scenario(request: Request) -> dict[str, Any]:
    """The Group EBITDA scenario baseline of your organisation: the driver model's drivers with their history ranges
    and presets, and the year at the drivers' last values against the budget and the latest estimates."""
    tenant = await run_in_threadpool(require_cockpit, request)
    return await run_in_threadpool(baseline, tenant)


@router.post(P)
async def post_scenario(body: WhatIf, request: Request) -> dict[str, Any]:
    """The year with the drivers you set (others at their last value): monthly series, FY totals and the deltas against
    the baseline, the latest estimates and the budget. Never written to a plan version; recorded in the audit trail."""
    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(what_if, tenant, uid, body.drivers)


# ----------------------------------------------------------------------------------------------- the driver bridge

B = "/fpa-cockpit/bridge"


def _bridge_ctx(tenant: tenancy.Tenant) -> dict[str, Any]:
    from . import bridge  # noqa: PLC0415

    try:
        binding = forecasting.binding_with(tenant.tenant_id)
    except LookupError as exc:
        raise HTTPException(404, {"code": "NO_BINDING", "message": str(exc)}) from exc
    return bridge.load(
        lambda sql: tenantdb.query(tenant.catalog_database, sql),
        lambda sql: forecasting.bound(binding, sql),
    )


def bridge_view(
    tenant: tenancy.Tenant, user_id: str, changes: dict[str, float] | None
) -> dict[str, Any]:
    from . import bridge  # noqa: PLC0415

    if changes:
        try:
            bridge.check(changes)
        except ValueError as exc:
            raise HTTPException(
                422, {"code": "BAD_CHANGE", "message": str(exc)}
            ) from exc
    ctx = _bridge_ctx(tenant)
    out = {
        "last_month": ctx["last_month"],
        "year": ctx["year"],
        "versions": ctx["versions"],
        "actual": [{"month": m, "value": v} for m, v in sorted(ctx["actual"].items())],
        "latest": ctx["latest"],
        "units": bridge.UNITS,
        "pass_through": ctx["pass_through"],
        "presets": ctx["presets"],
        "limit_pct": bridge.LIMIT_PCT,
        **bridge.evaluate(ctx, changes),
    }
    if changes:
        from auto_ontology.server.predict import store  # noqa: PLC0415

        try:
            store.audit(
                tenant.tenant_id,
                user_id or "unknown",
                "scenario.bridge",
                "fpa_cockpit_scenario",
                "Group EBITDA",
                {
                    "changes": changes,
                    "next12_change": out["totals"]["next12_change"],
                    "note": "a what-if; nothing written to a plan version",
                },
            )
        except Exception as exc:  # noqa: BLE001 — refuse rather than answer without the audit line
            raise HTTPException(
                503,
                {
                    "code": "AUDIT_UNAVAILABLE",
                    "message": "The what-if could not be recorded.",
                },
            ) from exc
    return out


class BridgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: dict[str, float] = Field(default_factory=dict)


@router.get(B)
async def get_bridge(request: Request) -> dict[str, Any]:
    """Scenario Planning's driver bridge: finance's plan path for the next twelve months, the drivers' latest values,
    Brent's measured pass-through and the named what-if scenarios."""
    tenant = await run_in_threadpool(require_cockpit, request)
    return await run_in_threadpool(bridge_view, tenant, "", None)


@router.post(B)
async def post_bridge(body: BridgeIn, request: Request) -> dict[str, Any]:
    """The next twelve months with the drivers moved by the given % of their latest month: each driver's effect by its
    stated arithmetic and the path against the plan. Never written to a plan version; recorded in the audit trail."""
    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(bridge_view, tenant, uid, body.changes)


_insights: dict[str, dict[str, Any]] = {}


def bridge_insight(
    tenant: tenancy.Tenant, user_id: str, changes: dict[str, float], label: str
) -> dict[str, Any]:
    """AI Insights on a what-if: the bridge's result as rows, written by the platform's tile analyst (the same
    analysis, grounding check, AI budget and agent record as a dashboard tile's) and kept for the same what-if."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import insights as I  # noqa: PLC0415

    from . import bridge  # noqa: PLC0415

    if changes:
        try:
            bridge.check(changes)
        except ValueError as exc:
            raise HTTPException(
                422, {"code": "BAD_CHANGE", "message": str(exc)}
            ) from exc
    key = f"{tenant.tenant_id}|{json.dumps(changes, sort_keys=True)}"
    if key in _insights:
        return _insights[key]
    ctx = _bridge_ctx(tenant)
    out = bridge.evaluate(ctx, changes)
    t = out["totals"]
    rows: list[dict[str, Any]] = [
        {
            "driver": d["driver"],
            "change_pct": d["change_pct"],
            "latest": d["from"],
            "moved_to": d["to"],
            "unit": d["unit"],
            "ebitda_effect_usd_m": d["effect"],
            "how": d["how"],
        }
        for d in out["by_driver"]
        if d["change_pct"]
    ]
    rows += [
        {
            "measure": "Group EBITDA, next 12 months, plan path",
            "usd_m": t["next12_plan"],
        },
        {
            "measure": "Group EBITDA, next 12 months, what-if",
            "usd_m": t["next12_scenario"],
        },
        {
            "measure": f"FY {ctx['year']} landing, plan path ({ctx['versions']['le']})",
            "usd_m": t["fy_this_plan"],
        },
        {
            "measure": f"FY {ctx['year']} landing, what-if",
            "usd_m": t["fy_this_scenario"],
        },
        {
            "measure": f"FY {ctx['year'] + 1} first months, plan ({ctx['versions']['bud_next']}, draft)",
            "usd_m": t["next_year_plan"],
        },
        {
            "measure": f"FY {ctx['year'] + 1} first months, what-if",
            "usd_m": t["next_year_scenario"],
        },
    ]
    pack = D.pack_for(tenant)
    dash = D.dashboard(tenant, "fpa-scenarios", D.default_period(pack), {}, user_id)
    tile = {
        "id": "bridge",
        "type": "table",
        "title": f"What-if: {label or 'drivers moved'} · Group EBITDA, next 12 months",
        "rows": [{k: v for k, v in r.items() if v is not None} for r in rows],
        "ai_kv": True,
        "ai_max_rows": 20,
        "sources": ["plan_line", "gl_line", "driver_series", "scenario_preset"],
    }
    skill, _ = I._skill(user_id)  # noqa: SLF001
    with ai_budget.for_tenant(
        tenant.tenant_id,
        ai_budget.feature_for(tenant.tenant_id, "tile_analysis"),
        agent="tile_analyst",
        subject=("scenario", "fpa-scenarios/bridge"),
    ):
        result = I.generate(
            tenant, dash, tile, "the whole organisation", "en", skill, []
        )
    _insights[key] = result
    return result


class BridgeInsightIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: dict[str, float] = Field(default_factory=dict)
    label: str = Field(default="", max_length=80)


@router.post(B + "/insight")
async def post_bridge_insight(
    body: BridgeInsightIn, request: Request
) -> dict[str, Any]:
    """AI Insights and recommendations on a what-if: the driver bridge's result analysed by the tile analyst, every
    figure checked against the result's rows."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415

    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    try:
        return await run_in_threadpool(
            bridge_insight, tenant, uid, body.changes, body.label
        )
    except HTTPException:
        raise
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            502, f"The analysis could not be written: {str(exc).splitlines()[0][:200]}"
        ) from exc


# ----------------------------------------------------------------------------------------------- the planner

PL = "/fpa-cockpit/planner"


class PlannerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int | None = None
    metric: str = "EBITDA"
    segments: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    values: dict[str, float] = Field(default_factory=dict)
    adjust: dict[str, float] = Field(default_factory=dict)


def planner_view(
    tenant: tenancy.Tenant, user_id: str, body: PlannerIn
) -> dict[str, Any]:
    return _plan(tenant, user_id, body)[1]


def _plan(
    tenant: tenancy.Tenant, user_id: str, body: PlannerIn
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The planner's context (what it read) and its view of the what-if."""
    from . import planner  # noqa: PLC0415

    try:
        binding = forecasting.binding_with(tenant.tenant_id)
    except LookupError as exc:
        raise HTTPException(404, {"code": "NO_BINDING", "message": str(exc)}) from exc
    ctx = planner.load(
        lambda sql: tenantdb.query(tenant.catalog_database, sql),
        lambda sql: forecasting.bound(binding, sql),
        body.year,
    )
    try:
        planner.check(body.values, planner.drivers(ctx))
    except ValueError as exc:
        raise HTTPException(422, {"code": "BAD_VALUE", "message": str(exc)}) from exc

    def v(x: dict[str, Any] | None) -> dict[str, Any] | None:
        return (
            {
                "id": x["version_id"],
                "name": x["version_name"],
                "status": x["status"],
                "year": int(x["fiscal_year"]),
            }
            if x
            else None
        )

    out = {
        "year": ctx["year"],
        "years": ctx["years"],
        "last_month": ctx["last_month"],
        "versions": {
            "baseline": v(ctx["baseline_version"]),
            "prior": v(ctx["prior_version"]),
            "plan": v(ctx["plan_version"]),
        },
        "segments": ["Upstream", "Downstream", "Midstream"],
        "regions": [
            {"id": k, "name": n}
            for k, n in sorted(ctx["regions"].items(), key=lambda kv: kv[1])
        ],
        "metrics": planner.LINES,
        "presets": ctx["presets"],
        "pass_through": ctx["pass_through"],
        **planner.evaluate(
            ctx, body.metric, body.segments, body.regions, body.values, body.adjust
        ),
        # the saved scenarios side by side (screen audit, 20 Nov 2026): each preset with its owner, the year's metric
        # and free cash flow, through the same formulas
        "compare": planner.compare(ctx, body.metric, body.segments, body.regions),
    }
    # the governed Group EBITDA driver model beside the formulas, as a check (owner, 20 Nov 2026); a model governance
    # has not approved is not put in front of a business reader (screen audit, 20 Nov 2026: "a model not approved shows
    # no forecast" on Forecast & Outlook, so none here either)
    try:
        model, meta = _model(tenant.tenant_id, twelve=True)
        out["model_check"] = (
            scenario.model_check(
                model,
                meta,
                out,
                {d: x["latest"] for d, x in planner.drivers(ctx).items()},
                body.values,
                bool(body.adjust),
            )
            if meta.get("governed")
            else {
                "available": False,
                "governed": False,
                "why": "No driver model is approved yet: the check runs once governance approves and deploys the "
                "Group EBITDA driver model (Admin → Predictive).",
            }
        )
    except HTTPException:
        out["model_check"] = {
            "available": False,
            "why": "No driver model has run for this organisation yet.",
        }
    if body.values or body.adjust:
        from auto_ontology.server.predict import store  # noqa: PLC0415

        try:
            store.audit(
                tenant.tenant_id,
                user_id or "unknown",
                "scenario.planner",
                "fpa_cockpit_scenario",
                body.metric,
                {
                    "year": ctx["year"],
                    "segments": body.segments,
                    "regions": body.regions,
                    "values": body.values,
                    "adjust": body.adjust,
                    "working": out["figures"]["working"],
                    "note": "a what-if; nothing written to a plan version",
                },
            )
        except Exception as exc:  # noqa: BLE001 — refuse rather than answer without the audit line
            raise HTTPException(
                503,
                {
                    "code": "AUDIT_UNAVAILABLE",
                    "message": "The what-if could not be recorded.",
                },
            ) from exc
    return ctx, out


@router.post(PL)
async def post_planner(body: PlannerIn, request: Request) -> dict[str, Any]:
    """Scenario Planning: a fiscal year of net revenue, operating costs, EBITDA and operating cash flow for a scope
    (segments, regions), the chosen metric's drivers set to the values given (others at their latest), its up and down
    scenarios, and the year against the baseline, the prior forecast and the plan. Never written to a plan version;
    a what-if is recorded in the audit trail."""
    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(planner_view, tenant, uid, body)


_planner_insights: dict[str, dict[str, Any]] = {}


def planner_insight(
    tenant: tenancy.Tenant, user_id: str, body: PlannerIn
) -> dict[str, Any]:
    """AI Insights on a what-if of the planner: its result recomputed here, as rows, read by the platform's tile analyst
    (the same analysis, grounding check, AI budget and agent record as a dashboard tile's); kept per what-if."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415
    from auto_ontology.server.packs import insights as I  # noqa: PLC0415

    key = f"{tenant.tenant_id}|{body.model_dump_json()}"
    if key in _planner_insights:
        return _planner_insights[key]
    out = planner_view(tenant, user_id, body)
    tile, dash, scope = _planner_tile(tenant, user_id, body, out)
    skill, _ = I._skill(user_id)  # noqa: SLF001
    with ai_budget.for_tenant(
        tenant.tenant_id,
        ai_budget.feature_for(tenant.tenant_id, "tile_analysis"),
        agent="tile_analyst",
        subject=("scenario", "fpa-scenarios/planner"),
    ):
        result = I.generate(tenant, dash, tile, scope, "en", skill, [])
    _planner_insights[key] = result
    return result


def _planner_tile(
    tenant: tenancy.Tenant,
    user_id: str,
    body: PlannerIn,
    out: dict[str, Any],
    extra_rows: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """A what-if as a table tile (its rows are the evidence an agent reads and is checked against), the dashboard it
    sits on, and its scope line."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    rows: list[dict[str, Any]] = [
        {
            "line": t["line"],
            "unit": t["unit"],
            "fy": out["year"],
            "working": t["working"],
            "baseline": t["baseline"],
            "prior_forecast": t["prior"],
            "plan": t["plan"],
        }
        for t in out["table"]
    ]
    rows += [
        {
            "driver": d["label"],
            "set_to": d["value"],
            "latest": d["latest"],
            "unit": d["unit"],
            f"effect_on_{out['metric'].lower().replace(' ', '_')}_usd_m": d["effect"],
        }
        for d in out["drivers"]
        if d["value"] != d["latest"]
    ]
    rows += [
        {"scenario": f"{out['metric']} best case", "usd_m": out["figures"]["best"]},
        {"scenario": f"{out['metric']} worst case", "usd_m": out["figures"]["worst"]},
    ]
    rows += extra_rows or []
    pack = D.pack_for(tenant)
    dash = D.dashboard(tenant, "fpa-scenarios", D.default_period(pack), {}, user_id)
    scope = (
        ", ".join(body.segments or ["all segments"])
        + " · "
        + ", ".join(body.regions or ["all regions"])
    )
    tile = {
        "id": "planner",
        "type": "table",
        "title": f"What-if on FY{out['year']} · {out['metric']} · {scope}",
        "rows": [{k: v for k, v in r.items() if v is not None} for r in rows],
        "ai_kv": True,
        "ai_max_rows": 40,
        "sources": ["plan_line", "gl_line", "driver_series", "scenario_preset"],
    }
    return tile, dash, scope


@router.post(PL + "/insight")
async def post_planner_insight(body: PlannerIn, request: Request) -> dict[str, Any]:
    """AI Insights and recommendations on a what-if of the planner: the result recomputed and analysed by the tile
    analyst, every figure checked against its rows."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415

    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    try:
        return await run_in_threadpool(planner_insight, tenant, uid, body)
    except HTTPException:
        raise
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            502, f"The analysis could not be written: {str(exc).splitlines()[0][:200]}"
        ) from exc


SCENARIO_AGENT = "budgeting_fpa.scenario_agent"
CHAT_SYSTEM = """You are the scenario agent of {org}'s FP&A cockpit, beside Scenario Planning. A planner asks about the
what-if on their screen; the evidence below is that what-if, computed by the planner: the year by line against the
baseline, the prior forecast and the plan; each driver set and its effect; each driver's swing at the up and the down
end of its year-on-year moves; the best and the worst case.
- Answer the question in two to four plain sentences, for a CFO. No markdown, no lists, no headings.
- Use only figures that are in the evidence, written exactly as it writes them, with their unit (write money as
  "USD m", not "usd m"). Do not add, subtract or combine figures. If the evidence cannot answer, say what is missing.
- You never change a plan version, a driver or a figure. You may suggest a driver setting to try; say it is a
  suggestion the planner applies.
- Do not talk about the evidence, the rows or yourself."""


class PlannerChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: PlannerIn
    question: str = Field(min_length=2, max_length=500)


class _ChatAnswer(BaseModel):
    answer: str = Field(
        description="Two to four plain sentences answering the question from the evidence only"
    )


def planner_chat(
    tenant: tenancy.Tenant, user_id: str, body: PlannerChatIn
) -> dict[str, Any]:
    """The scenario agent's answer to a question about a what-if: a card the code computed (the metric against the
    baseline and each driver's effect) and the agent's words, every figure checked against the what-if's rows."""
    from langchain_core.messages import HumanMessage, SystemMessage  # noqa: PLC0415

    from auto_ontology.server import ai_budget, grounding  # noqa: PLC0415
    from auto_ontology.server.packs import insights as I  # noqa: PLC0415

    from . import planner  # noqa: PLC0415

    st = body.state
    ctx, out = _plan(tenant, user_id, st)
    metric, work = out["metric"], out["figures"]["working"]
    units = {d["label"]: d["unit"] for d in out["drivers"]}
    # each driver's swing on the year at the up and the down end of its own moves, the others as set (code, not AI)
    swings: list[dict[str, Any]] = []
    for d, up in out["up_down"]["best"].items():
        row: dict[str, Any] = {"driver": d}
        for case, v in (("up", up), ("down", out["up_down"]["worst"][d])):
            w = planner.evaluate(
                ctx, metric, st.segments, st.regions, {**st.values, d: v}, st.adjust
            )
            row[f"{case}_case_value"] = round(v, 2)
            row[f"swing_{case}_usd_m"] = w["figures"]["working"] - work
        swings.append(row)
    swings.sort(
        key=lambda r: -max(abs(r["swing_up_usd_m"]), abs(r["swing_down_usd_m"]))
    )
    tile, dash, scope = _planner_tile(tenant, user_id, st, out, swings)
    paras = I.evidence(dash, tile, scope)
    ev = I.check_evidence(paras, tile)
    llm, invoke, _ = I._llm_and_tools()  # noqa: SLF001
    messages = [
        SystemMessage(content=CHAT_SYSTEM.format(org=tenant.display_name)),
        HumanMessage(
            content=f"Evidence:\n{I.evidence_text(paras)}\n\nQuestion: {body.question.strip()}"
        ),
    ]
    with ai_budget.for_tenant(
        tenant.tenant_id,
        ai_budget.feature_for(tenant.tenant_id, "tile_analysis"),
        agent=SCENARIO_AGENT,
        subject=("scenario", "fpa-scenarios/planner"),
    ):
        got = invoke(llm, messages, _ChatAnswer)
        text = (got.answer if got else "").strip()
        misses = grounding.ungrounded(text, ev) if text else []
        if misses:
            again = invoke(
                llm,
                messages
                + [
                    HumanMessage(
                        content="These numbers are not in the evidence: "
                        + ", ".join(misses)
                        + ". Quote figures exactly as the evidence writes them; do not combine them."
                    )
                ],
                _ChatAnswer,
            )
            if again and again.answer.strip():
                m2 = grounding.ungrounded(again.answer, ev)
                if len(m2) <= len(misses):
                    text, misses = again.answer.strip(), m2
    if not text:
        raise HTTPException(502, "The scenario agent gave no answer.")
    changed = [d for d in out["drivers"] if d["value"] != d["latest"]]
    return {
        "question": body.question.strip(),
        "answer": text,
        "ungrounded": misses,
        "agent": {"id": SCENARIO_AGENT, "name": "Scenario agent"},
        # the card: the planner's own figures, so every figure on it is exact
        "card": {
            "metric": metric,
            "year": out["year"],
            "working": work,
            "baseline": out["figures"]["baseline"],
            "basis": "drivers set"
            if changed
            else "each driver at the up end of its moves",
            "drivers": [
                {
                    "label": d["label"],
                    "value": d["value"],
                    "unit": d["unit"],
                    "effect": d["effect"],
                }
                for d in changed
            ]
            or [
                {
                    "label": r["driver"],
                    "value": r["up_case_value"],
                    "unit": units.get(r["driver"], ""),
                    "effect": r["swing_up_usd_m"],
                }
                for r in swings[:5]
            ],
        },
    }


@router.post(PL + "/chat")
async def post_planner_chat(body: PlannerChatIn, request: Request) -> dict[str, Any]:
    """Scenario Planning's chat: the scenario agent answers a question about the what-if on the screen (read and
    propose only; nothing is written to a plan version), beside a card of the planner's own figures."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415

    tenant = await run_in_threadpool(require_cockpit, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    try:
        return await run_in_threadpool(planner_chat, tenant, uid, body)
    except HTTPException:
        raise
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            502,
            f"The scenario agent could not answer: {str(exc).splitlines()[0][:200]}",
        ) from exc
