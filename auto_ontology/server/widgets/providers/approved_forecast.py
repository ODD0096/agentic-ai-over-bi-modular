"""Every approved forecast is a widget (owner, 13 Nov 2026: "the forecasts that are approved must be widgets, so no
separate navbar item is needed for them").

One forecast widget, the prediction its variable (owner, 19 Nov 2026: "for me this is the same widget with another
variable"): the registry offers ``FCST-01`` "Approved forecast", generated here and never stored, published, origin
``derived``, with the filter ``forecast_spec_id`` (type ``prediction``: one of the organisation's approved forecasts, its
choices served by ``/api/widgets/scope-options``) and ``view``. Its content does not list the predictions, so its hash
stays put when a forecast is approved or withdrawn. Without a choice it shows the first approved forecast and says so.

Before that, each prediction had a definition of its own; those ids still resolve, so a widget saved or placed with
one keeps working, but they are no longer offered (retired from the listings, not deleted):

- logical id ``FCST-<spec>`` (``FCST-007`` for prediction 7, ``FCST12-345`` for 12345 — the registry's id pattern),
- revision 1, published, origin ``derived``: nobody drafts, publishes or edits it; its content depends on the
  prediction only (name and id), so its hash does not move with each new run and saved instances keep resolving,
- two views (the registry's filter ``view``): ``forecast_path`` — the forecast with its 80% band and the latest
  actuals of the run's data — and ``next_value`` — the next month with its band, as a KPI.

A prediction without an approved forecast offers no definition. A widget someone already saved stays resolvable after
its forecast lost its approval and then says so (NOT_READY), never a figure. Every figure is a row of
``approved_forecasts``; the history (actuals) is the run's own training data, shown only for that same run. Who
approved it, which model version and as of when are on the result's face (its subtitle) and in its evidence.
"""

from __future__ import annotations

import re
from typing import Any

from . import Ctx, Output, denied, not_ready

REF = "predict.approved"
_LID = re.compile(r"^FCST([1-9][0-9]{0,3})?-([0-9]{3})$")
VIEWS = ("forecast_path", "next_value")
NO_LONGER = (
    "This prediction has no approved forecast any more (its model left production or the run was withdrawn), so "
    "there is nothing to show. Remove the widget or wait for a new approved forecast."
)


GENERIC = "FCST-01"


def lid_of(spec_id: int) -> str | None:
    """The logical id of a prediction's forecast widget (None when the id cannot be one)."""
    if not 0 < int(spec_id) < 10_000_000:
        return None
    k, r = divmod(int(spec_id), 1000)
    return f"FCST{k or ''}-{r:03d}"


def spec_of(lid: str) -> int | None:
    m = _LID.match(lid or "")
    if not m:
        return None
    n = int(m.group(1) or 0) * 1000 + int(m.group(2))
    return n or None


def is_derived(lid: str) -> bool:
    return lid == GENERIC or spec_of(lid) is not None


def generic_content() -> dict[str, Any]:
    """The one forecast widget: any approved forecast of the organisation, chosen by the filter ``prediction``."""
    c = content(1, "an approved forecast")
    return {
        **c,
        "logical_id": GENERIC,
        "display_name": "Approved forecast",
        "description": (
            "An approved forecast from Predictive Intelligence: choose the prediction. The latest official run of the "
            "model in production, with its 80% interval and the latest actuals. Read-only."
        ),
        "business_question": "Where is this measure expected to go, and within which range?",
        "filter_schema": {
            "forecast_spec_id": {"type": "prediction", "label": "Prediction"},
            **c["filter_schema"],
        },
    }


def chosen(tenant_id: str, lid: str, config: dict[str, Any]) -> int | None:
    """The prediction a widget shows: its own (a per-prediction id), the one chosen, else the first approved one."""
    sid = spec_of(lid)
    if sid is not None:
        return sid
    if config.get("forecast_spec_id"):
        return int(config["forecast_spec_id"])
    specs = approved_specs(tenant_id)
    return min(specs) if specs else None


def lid_is_open(ctx: Ctx) -> bool:
    """The one forecast widget with no prediction chosen (it then shows the first approved forecast and says so)."""
    return ctx.logical_id == GENERIC and not ctx.config.get("forecast_spec_id")


def choices(tenant_id: str) -> list[dict[str, str]]:
    """The approved forecasts to choose from, by name (scope-options); a name two predictions share gets its number."""
    rows = sorted(approved_specs(tenant_id).items())
    names = [_clean(r["prediction"]) for _, r in rows]
    return [{"value": str(sid), "label": n if names.count(n) == 1 else f"{n} · prediction {sid}"}
            for (sid, _), n in zip(rows, names)]


def _clean(name: str) -> str:
    return re.sub(r"[{}<>]", "", " ".join(str(name).split()))[:60] or "Prediction"


def content(spec_id: int, name: str) -> dict[str, Any]:
    """The definition of one prediction's forecast widget (the registry's contract, schemas.WidgetDefinition)."""
    n = _clean(name)
    return {
        "logical_id": lid_of(spec_id),
        "display_name": f"Forecast: {n}",
        "description": (
            f"The approved forecast of {n} from Predictive Intelligence: the latest official run of the model in "
            "production, with its 80% interval and the latest actuals. Read-only."
        ),
        "business_question": f"Where is {n} expected to go, and within which range?",
        "category": "planning",
        "module_namespace": "shared",
        "provider": {"kind": "forecast_run", "ref": REF},
        "visualization": {
            "kind": "forecast",
            "variants": ["compact", "expanded", "embedded"],
        },
        "dimensions": ["month"],
        "filter_schema": {
            "view": {
                "type": "enum",
                "label": "Show",
                "values": list(VIEWS),
                "default": "forecast_path",
            }
        },
        "time_basis": "flow",
        "currency_policy": {"basis": "none", "scale": "units", "rounding": 2},
        "status_policy": {"value_classes": ["ACTUAL", "OFFICIAL_FORECAST"]},
        "inspector_contract": {
            "id": "forecast_inspector",
            "tabs": ["forecast", "evidence"],
        },
        "allowed_placements": [
            "dashboard",
            "home",
            "project_reference",
            "task_evidence",
        ],
        "owner": "Predictive Intelligence",
        "ai_label_policy": "ml_model",
        "refresh_dependencies": ["forecast_runs"],
        "tags": ["forecast", "approved forecast", "prediction"],
        "synonyms": ["outlook", "projection", "predicted"],
        "release": "approved forecast",
    }


def approved_specs(tenant_id: str) -> dict[int, dict[str, Any]]:
    """spec id -> its latest approved run, for this organisation only."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    return {int(r["spec_id"]): r for r in approved.safe_latest(tenant_id)}


def definitions(tenant_id: str) -> dict[str, dict[str, Any]]:
    """logical id -> definition content offered to this organisation: the one forecast widget, while it has an
    approved forecast (the per-prediction ids are no longer offered; they still resolve, see :func:`definition`)."""
    return {GENERIC: generic_content()} if approved_specs(tenant_id) else {}


def definition(tenant_id: str, lid: str, *, placed: bool) -> dict[str, Any] | None:
    """The content of one id for this organisation: while its prediction has an approved forecast, or — for a widget
    already saved here (``placed``) — after it lost it, so the saved widget says why it is empty."""
    if lid == GENERIC:
        try:
            return generic_content() if (placed or approved_specs(tenant_id)) else None
        except Exception:  # noqa: BLE001 — no store, no forecast widget
            return None
    sid = spec_of(lid)
    if sid is None:
        return None
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    try:
        head = approved.latest(tenant_id, sid)
        if head:
            return content(sid, head[0]["prediction"])
        if placed:
            name = approved.spec_name(tenant_id, sid)
            return content(sid, name) if name else None
    except Exception:  # noqa: BLE001 — no store, no forecast widget
        return None
    return None


# ----------------------------------------------------------------------------------------------- the provider


def versions(ctx: Ctx) -> dict[str, Any]:
    sid = chosen(ctx.tenant.tenant_id, ctx.logical_id, ctx.config)
    head = approved_specs(ctx.tenant.tenant_id).get(sid or -1)
    return {"approved_run": head and head["forecast_run_id"]}


def _history(
    tenant_id: str, spec_id: int, run_id: int
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The actuals the run was made from (its own data), and its engine and backtest coverage — only when the
    latest official run is this approved run."""
    try:
        from auto_ontology.server.predict.insights import forecast_payload  # noqa: PLC0415

        p = forecast_payload(tenant_id, spec_id, None)
    except Exception:  # noqa: BLE001 — the forecast stands without its history
        return [], {}
    if not p or int(p.get("run_id") or 0) != int(run_id):
        return [], {}
    return list(p.get("history") or []), {
        "engine": p.get("engine"),
        "coverage80": p.get("coverage80"),
        "definition": p.get("definition"),
    }


def run(ctx: Ctx) -> Output:
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    tid = ctx.tenant.tenant_id
    if fpa_forecast.limited(tid, ctx.user_id):
        return denied(fpa_forecast.OUTSIDE_SCOPE)
    sid = chosen(tid, ctx.logical_id, ctx.config)
    head = approved.latest(tid, sid) if sid else []
    if not head:
        return not_ready(NO_LONGER)
    h = head[0]
    run_id = int(h["forecast_run_id"])
    vals = approved.values(tid, run_id)
    if not vals:
        return not_ready(NO_LONGER, forecast_run_ref=f"pi_forecast_run:{run_id}")
    view = ctx.config.get("view") or "forecast_path"
    hist, meta = _history(tid, int(sid), run_id)
    who = approved.approver_name(h.get("authorized_by"))
    as_of = str(h["prediction_as_of"])[:10]
    unit = vals[0].get("unit") or h.get("unit")
    shown = vals[:1] if view == "next_value" else vals
    payload = {
        "spec_id": int(sid),
        "name": h["prediction"],
        "unit": unit,
        "definition": meta.get("definition"),
        "as_of": as_of,
        "run_id": run_id,
        "version": h["model_version"],
        "engine": meta.get("engine") or "",
        "values": [
            {
                "date": str(v["target_date"])[:10],
                "value": v["predicted_value"],
                "lo80": v["lower_80"],
                "hi80": v["upper_80"],
                "lo95": v["lower_95"],
                "hi95": v["upper_95"],
            }
            for v in shown
        ],
        "history": hist,
        "coverage80": meta.get("coverage80"),
        "authorised_by": h.get("authorized_by"),
        "approved_by": who,
        "in_production": True,
    }
    run_ref = f"pi_forecast_run:{run_id}"
    series = [{"name": "Forecast", "value_class": "OFFICIAL_FORECAST"}]
    if hist and view == "forecast_path":
        series.insert(0, {"name": "Actual", "value_class": "ACTUAL"})
    return Output(
        data_status="READY",
        rows=[],
        title=f"Forecast: {h['prediction']}",
        subtitle=("No prediction chosen: the first approved forecast · " if lid_is_open(ctx) else "")
        + f"Approved by {who or 'the approver'}, model {h['model_version']}, as of {as_of}"
        + (f" · {unit}" if unit else ""),
        render={
            "tile_type": "forecast",
            "kind": "kpi" if view == "next_value" else "line",
            "forecast": payload,
            "span": 1 if view == "next_value" else 2,
        },
        value_class="OFFICIAL_FORECAST",
        series=series,
        forecast_run_ref=run_ref,
        as_of=as_of,
        engine_version=str(h["model_version"]),
        control_state="PASS",
        evidence_refs=[
            {
                "kind": "forecast_run",
                "ref": run_ref,
                "label": f"Approved run {run_id}, model {h['model_version']}",
            },
            {
                "kind": "approval",
                "ref": f"pi_deployment:spec {sid}",
                "label": f"Approved by {who or 'the approver'}",
            },
            {
                "kind": "source",
                "ref": "approved_forecasts",
                "label": "Approved forecasts",
            },
        ],
        limitations=[
            "The 80% interval is the model's; intervals are not additive across months."
        ],
        provenance_tier="model-output",
        resolved_scope={
            "all": True,
            "note": "an approved forecast is the organisation's, the same for every reader",
        },
    )
