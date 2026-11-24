"""The Forecast tab's binding to Predictive Intelligence (spec v2.0 D2.2, E4, L4; ADR-FPA-006).

Predictive Intelligence (``auto_ontology/server/predict``) owns training, backtests, intervals, explanations and model
governance; FP&A never re-forecasts. This module only finds the organisation's OFFICIAL forecast runs (an approved
model in production, run officially) and hands their identifiers to the existing Forecast / Drivers / Model widget.
An approved model is not an approved outlook: releasing the business outlook is gate G4 of the forecast cycle (W02).
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server.predict import forecasts as pf
from auto_ontology.server.predict import insights as pi
from auto_ontology.server.predict import store as ps

from . import scope as sc


def may_read(s: sc.Scope) -> bool:
    """Official forecasts are company-level objects (PF-P1-07): only a whole-organisation FP&A scope reads them. A
    forecast selected on a column is not mapped to the FP&A hierarchy, so it is not opened to an entity or unit scope."""
    return s.all


def limited(tenant_id: str, user_id: str) -> bool:
    """Does this person hold an FP&A scope narrower than the organisation? (No module or no scope row: not limited.)"""
    try:
        if not sc.tenant_of(tenant_id).has_module(sc.MODULE):
            return False
    except HTTPException:  # not a registered organisation: it has no FP&A scope to narrow
        return False
    s = sc.of(tenant_id, user_id)
    return not s.empty and not may_read(s)


def official_runs(tenant_id: str) -> list[dict[str, Any]]:
    """The latest official run per prediction, newest first."""
    ps.ensure()
    rows = ps.q("""SELECT DISTINCT ON (r.spec_id) r.id, r.spec_id, s.name AS spec_name, r.model_version_id,
                          mv.version_label, mv.engine, mv.metrics, r.prediction_as_of, r.data_version, r.created_at
                     FROM pi_forecast_run r JOIN pi_spec s ON s.id = r.spec_id
                     JOIN pi_model_version mv ON mv.id = r.model_version_id
                    WHERE r.tenant_id=%s AND r.official ORDER BY r.spec_id, r.created_at DESC""", (tenant_id,))
    return sorted(rows, key=lambda r: str(r["created_at"]), reverse=True)


# Official-forecast readiness (engine-reuse prompt D): the states in order, from nothing to a released outlook.
READINESS_STATES = ("NO_MODEL", "MODEL_DRAFT", "MODEL_APPROVED_NO_OFFICIAL_RUN", "OFFICIAL_RUN_NOT_RELEASED",
                    "OUTLOOK_RELEASED")


def classify_readiness(models: list[dict[str, Any]], approved: int, official_runs: int,
                       released_outlooks: list[dict[str, Any]]) -> str:
    """The readiness state from what exists (pure; the order of READINESS_STATES). An approved model is not an official
    run, and an official run is not a released business outlook (W02 gate G4 / an approved or published outlook)."""
    if released_outlooks:
        return "OUTLOOK_RELEASED"
    if official_runs:
        return "OFFICIAL_RUN_NOT_RELEASED"
    if approved:
        return "MODEL_APPROVED_NO_OFFICIAL_RUN"
    if models:
        return "MODEL_DRAFT"
    return "NO_MODEL"


def readiness(tenant_id: str) -> dict[str, Any]:
    """Read-only: how far the organisation is from an official forecast and a released outlook. Never creates one."""
    ps.ensure()
    models = ps.q("SELECT id, status FROM pi_model_version WHERE tenant_id=%s", (tenant_id,))
    # approved = the governance status of the model version (approved, or deployed after approval)
    approved = sum(1 for m in models if m["status"] in ("approved", "deployed"))
    runs = official_runs(tenant_id)
    from . import store  # noqa: PLC0415

    outlooks = store.q("SELECT id, kind, fiscal_year, status, published_at FROM fpa_plan WHERE tenant_id=%s AND "
                       "((kind='outlook' AND status IN ('approved','published')) OR "
                       "(kind='forecast' AND status='published'))", (tenant_id,))
    state = classify_readiness(models, approved, len(runs), outlooks)
    return {"tenant_id": tenant_id, "state": state, "models": len(models), "approved_models": approved,
            "official_runs": [{"run_id": r["id"], "spec": r["spec_name"], "as_of": r["prediction_as_of"],
                               "data_version": r["data_version"]} for r in runs],
            "released_outlooks": outlooks,
            "official_forecast_available": state in ("OFFICIAL_RUN_NOT_RELEASED", "OUTLOOK_RELEASED"),
            "outlook_released": state == "OUTLOOK_RELEASED",
            "needs": None if state == "OUTLOOK_RELEASED" else
            "OFFICIAL_FORECAST_NOT_AVAILABLE: use the qualified FY YTD baseline; the open months stay explicit gaps"
            if state in ("NO_MODEL", "MODEL_DRAFT", "MODEL_APPROVED_NO_OFFICIAL_RUN") else
            "An official run exists but no business outlook was released (W02 gate G4)."}


def readiness_for(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    """Readiness as this person may see it: a narrower scope gets no model, run or outlook detail."""
    if may_read(s):
        return readiness(tenant_id)
    return {"tenant_id": tenant_id, "state": None, "models": None, "approved_models": None, "official_runs": [],
            "released_outlooks": [], "official_forecast_available": None, "outlook_released": None,
            "needs": OUTSIDE_SCOPE}


OUTSIDE_SCOPE = "Forecasts cover the whole organisation, and your FP&A scope is narrower. Ask your administrator."


def forecast_tab(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    if not may_read(s):
        return {"runs": [], "needs": OUTSIDE_SCOPE}
    runs = official_runs(tenant_id)
    out = []
    for r in runs:
        payload = pi.forecast_payload(tenant_id, r["spec_id"], None)
        rolling = (r.get("metrics") or {}).get("rolling") or {}
        out.append({"run_id": r["id"], "spec_id": r["spec_id"], "name": r["spec_name"],
                    "model_version_id": r["model_version_id"], "version": r["version_label"], "engine": r["engine"],
                    "as_of": r["prediction_as_of"], "data_version": r["data_version"],
                    "quality": {"wape": rolling.get("wape"), "bias": rolling.get("bias"),
                                "coverage80": rolling.get("coverage80")},
                    "widget": payload})
    return {"runs": out,
            "needs": None if out else "No official forecast yet: a model has to be approved and run officially in "
                                      "Predictive Intelligence (its own governance) before it shows here."}


def passport(tenant_id: str, model_version_id: int) -> dict[str, Any]:
    return pf.passport(sc.tenant_of(tenant_id), model_version_id)
