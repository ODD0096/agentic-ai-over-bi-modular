"""Approved forecasts as a widget provider (FIN-02 view ``official_forecast``; later FCST-01). S02-R-04.

Predictive Intelligence owns training, runs and model governance; this provider never forecasts. It shows a forecast
only when BOTH hold:

1. an **official run** exists (an approved model in production, run officially: ``fpa/forecast.official_runs``), and
2. the business **outlook is released** (W02 gate G4: an ``fpa_plan`` of kind ``outlook`` or ``forecast`` that is
   approved or published for the current or a later fiscal year).

An approved model is not an official forecast; an official run is not a released outlook. Missing either, the result
is NOT_READY and says which one is missing — never a forecast seeded or drawn to fill the widget (Qarnet today has no
official run and no released FY2026 outlook).
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore

from . import Ctx, Output, denied, not_ready

NO_FORECAST = "No approved forecast for this organisation: there is no official forecast run in Predictive Intelligence."


def _runs(tenant_id: str) -> list[dict[str, Any]]:
    from auto_ontology.server.fpa import forecast  # noqa: PLC0415

    return forecast.official_runs(tenant_id)


def _released_outlook(tenant_id: str, cutoff: str | None) -> dict[str, Any] | None:
    fy = int(cutoff[:4]) if cutoff else 0
    return fstore.q(
        "SELECT id, kind, fiscal_year, status, version FROM fpa_plan WHERE tenant_id=%s "
        "AND kind IN ('outlook', 'forecast') AND status IN ('approved', 'published') "
        "AND coalesce(fiscal_year, 0) >= %s ORDER BY fiscal_year DESC, version DESC LIMIT 1",
        (tenant_id, fy),
        one=True,
    )


def versions(ctx: Ctx) -> dict[str, Any]:
    tid = ctx.tenant.tenant_id
    try:
        runs = [(r["id"], str(r["created_at"])) for r in _runs(tid)]
    except Exception as exc:  # noqa: BLE001
        runs = [f"unavailable:{type(exc).__name__}"]
    try:
        cut = data.cutoff(tid)
        rel = _released_outlook(tid, cut)
    except Exception:  # noqa: BLE001
        cut, rel = None, None
    return {
        "runs": runs,
        "cutoff": cut,
        "outlook": rel and f"{rel['id']}@v{rel['version']}",
    }


def run(ctx: Ctx) -> Output:
    tid = ctx.tenant.tenant_id
    if ctx.tenant.has_module("budgeting_fpa"):
        s = sc.of(tid, ctx.user_id)
        if "fpa:read" not in s.perms or s.empty:
            return denied(
                "You have no FP&A data scope yet: ask your administrator for one."
            )
        if not s.all:
            from auto_ontology.server.fpa import forecast  # noqa: PLC0415

            return denied(forecast.OUTSIDE_SCOPE)
    runs = _runs(tid)
    spec = ctx.config.get("forecast_spec_id")
    if spec is not None:
        runs = [r for r in runs if int(r["spec_id"]) == int(spec)]
    if not runs:
        return not_ready(
            NO_FORECAST,
            limitations=[
                "An approved model is not an official forecast, and a draft "
                "forecast version is not a released outlook."
            ],
        )
    r = runs[0]
    try:
        cut = data.cutoff(tid)
    except data.NeedsSetup:
        cut = None
    rel = _released_outlook(tid, cut)
    run_ref = f"pi_forecast_run:{r['id']}"
    if rel is None:
        return not_ready(
            f"An official model run exists ({r['spec_name']}, model {r['version_label']}), but no forecast "
            "outlook has been released (W02 gate G4): it is not an official forecast.",
            forecast_run_ref=run_ref,
            actuals_cutoff=cut,
        )
    from auto_ontology.server.predict.insights import forecast_payload  # noqa: PLC0415

    payload = forecast_payload(tid, int(r["spec_id"]), None)
    if payload is None:
        return not_ready(NO_FORECAST, forecast_run_ref=run_ref)
    findings = []
    hist = payload.get("history") or []
    late = [h["period"] for h in hist if cut and str(h["period"])[:7] > cut]
    if late:  # T13: history after the close is never shown as actual
        payload = {
            **payload,
            "history": [h for h in hist if str(h["period"])[:7] <= cut],
        }
        findings.append(
            {
                "code": "ACTUAL_AFTER_CUTOFF",
                "periods": late,
                "detail": "history rows after the last closed month are not shown as actuals",
            }
        )
    return Output(
        data_status="QUALIFIED" if findings else "READY",
        rows=[],
        title=payload.get("name") or "Forecast",
        render={"tile_type": "forecast", "kind": "line", "forecast": payload},
        value_class="OFFICIAL_FORECAST",
        series=[
            {"name": "History", "value_class": "ACTUAL"},
            {"name": "Forecast", "value_class": "OFFICIAL_FORECAST"},
        ],
        forecast_run_ref=run_ref,
        plan_artifact_ref=f"fpa_plan:{rel['id']}@v{rel['version']}",
        actuals_cutoff=cut,
        as_of=str(payload.get("as_of") or ""),
        engine_version=str(payload.get("engine")),
        findings=findings,
        control_state="WARN" if findings else "PASS",
        evidence_refs=[
            {
                "kind": "forecast_run",
                "ref": run_ref,
                "label": f"Model {r['version_label']}",
            },
            {
                "kind": "outlook",
                "ref": f"fpa_plan:{rel['id']}",
                "label": "Released outlook",
            },
        ],
        provenance_tier="model-output",
    )
