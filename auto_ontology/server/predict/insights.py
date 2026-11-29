"""Insight views on the prediction engine: driver impact, training data, run tracking and forecast widgets.

Read-only views on what the pipeline stored (datasets, model artifacts, MLflow runs), plus forecast widgets an
administrator publishes to the organisation's people. Every route is scoped to the caller's organisation; publishing a
widget needs the admin role and a reason, and only an approved (official) forecast can be published.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from . import dataset, engines, governance, store
from .access import forecast_reader
from . import placement as placing

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(forecast_reader)])

ENGINE_NAMES = {"gbm_drivers": "Gradient boosting with drivers", "gbm_lags": "Lag-feature gradient boosting", "auto_ets": "AutoETS", "auto_arima": "AutoARIMA",
                "auto_theta": "AutoTheta", "naive": "Naive", "seasonal_naive": "Seasonal naive"}

WIDGET_DDL = """
CREATE TABLE IF NOT EXISTS pi_widget (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    kind text NOT NULL, title text NOT NULL, horizon int NOT NULL, placements jsonb NOT NULL DEFAULT '["home"]',
    audience text NOT NULL DEFAULT 'everyone', status text NOT NULL DEFAULT 'published', reason text NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    ended_by text, ended_at timestamptz, ended_reason text);
CREATE INDEX IF NOT EXISTS pi_widget_tenant ON pi_widget (tenant_id, status);
CREATE TABLE IF NOT EXISTS pi_wizard (
    tenant_id text NOT NULL, user_id text NOT NULL, candidate_id bigint NOT NULL REFERENCES pi_candidate(id) ON DELETE CASCADE,
    step int NOT NULL DEFAULT 1, data jsonb NOT NULL DEFAULT '{}', spec_id bigint, model_version_id bigint,
    status text NOT NULL DEFAULT 'open', created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id, candidate_id));
"""
_ready = False


def _ensure() -> None:
    global _ready
    if not _ready:
        store.q(WIDGET_DDL)
        _ready = True


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require(request)
    return tenant, request.headers.get(tenancy.USER_HEADER) or ""


def _version(tenant_id: str, mv_id: int) -> dict[str, Any]:
    mv = store.q("SELECT * FROM pi_model_version WHERE id=%s AND tenant_id=%s", (mv_id, tenant_id), one=True)
    if not mv:
        raise HTTPException(404, "No such model version in your organisation.")
    return mv


def _insider(tenant_id: str, uid: str) -> None:
    if not governance.roles_of(tenant_id, uid) & {"model_developer", "validator", "approver", "admin"}:
        raise HTTPException(403, "The model team's views are for model developers, validators, approvers and administrators.")


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


# ----------------------------------------------------------------------------------------------- driver impact


def _pct_text(v: float) -> str:
    return f"{v * 100:+.1f}%"


def _model_and_series(tenant_id: str, mv: dict[str, Any], h: int, run_id: int | None) -> tuple[Any, pd.Series]:
    """The model and history a forecast was made from: for an official run, its own data version with the approved engine
    refitted on it (as the run did); otherwise the version's training data and stored model."""
    train = store.q("SELECT * FROM pi_dataset WHERE id=%s", (mv["evidence"].get("dataset_id"),), one=True)
    ds = train
    if run_id:
        run = store.q("SELECT * FROM pi_forecast_run WHERE id=%s AND tenant_id=%s AND model_version_id=%s", (run_id, tenant_id, mv["id"]), one=True)
        if not run:
            raise HTTPException(404, "No such forecast run for this model version.")
        ds = store.q("SELECT * FROM pi_dataset WHERE spec_id=%s AND data_version=%s ORDER BY id DESC LIMIT 1",
                     (mv["spec_id"], run["data_version"]), one=True) or train
    if not ds:
        raise HTTPException(404, "The training data of this version is not available.")
    df = dataset.load_dataset(ds["path"])
    y = pd.Series(df["value"].to_numpy(dtype=float), index=pd.to_datetime(df["period"]))
    pinned = None
    if mv.get("artifact_path") and Path(mv["artifact_path"]).exists():
        try:
            from .forecasts import version_model  # noqa: PLC0415

            pinned = version_model(mv["tenant_id"], mv)
        except Exception as exc:  # noqa: BLE001
            logger.warning("artifact of version %s could not be loaded: %s", mv["id"], exc)
    if pinned is not None and train and ds["id"] == train["id"]:
        return pinned, y
    drv = None
    if mv["engine"] == "gbm_drivers":
        spec = store.q("SELECT config FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
        tenant = next(t for t in tenancy.all_tenants() if t.tenant_id == tenant_id)
        dd = dataset.with_drivers(tenant.catalog_database, df, spec["config"].get("drivers") or [])
        drv = dd[[c for c in dd.columns if c.startswith("drv:")]].reset_index(drop=True)
    if pinned is not None:
        return engines.refit(mv["engine"], y, h, pinned, mv["params"], drv), y
    model, _ = engines.fit_predict(mv["engine"], y, h, drv, (mv["params"].get("model_form") or {}).get("driver_features", "realized"))
    return model, y


def _fig(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.1f}"


def _moves(impact: float) -> str:
    return "raises" if impact >= 0 else "lowers"


def _corr(a: np.ndarray, b: np.ndarray) -> float | None:
    """Pearson correlation, or None when either side does not vary (never a made-up zero)."""
    ok = ~(np.isnan(a) | np.isnan(b))
    a, b = a[ok], b[ok]
    if len(a) < 3 or not np.std(a) or not np.std(b):
        return None
    return float(np.corrcoef(a, b)[0, 1])


def _driver_why(name: str, now_v: float, then_v: float, target_date: Any, proj: str, impact: float, u: str) -> str:
    """One sentence: what the driver is expected to do by the target month and what that does to the forecast."""
    when = target_date.strftime("%b %Y")
    if abs(then_v - now_v) <= 1e-9 * max(1.0, abs(now_v)):
        move = (f"{name} is expected to stay at {_fig(now_v)} until {when} ({proj}). The model compares that with how much "
                f"it usually changed in the training months, so even no change {_moves(impact)} the forecast")
    else:
        move = (f"{name} is expected to go from {_fig(now_v)} now to {_fig(then_v)} in {when} ({proj}). In the model that "
                f"{_moves(impact)} the forecast")
    return f"{move} by {_fig(abs(impact))}{u}."


def _business_drivers(model: Any, k: int, sv: np.ndarray, target_date: Any, unit: str | None, last: float) -> list[dict[str, Any]]:
    """Each business driver of a driver model: its impact on this month's forecast (SHAP, in the forecast's unit), what
    it is expected to do, how it moved with the metric over the training months (correlation of the levels and of the
    month-to-month changes) and its share of the step model's attribution across the training data."""
    import shap

    u = f" {unit}" if unit else ""
    proj = model.projected(k)
    X, _ = model._xyd(model.v, model.D, k)
    sv_all = np.abs(np.asarray(shap.TreeExplainer(model.models[k - 1]).shap_values(X)))
    total = float(sv_all.mean(axis=0).sum()) or 1.0
    nlag = model.L
    v = np.asarray(model.v, dtype=float)
    out = []
    for j, nm in enumerate(model.names):
        impact = float(sv[nlag + j]) * last
        now_v, then_v = float(model.D[-1, j]), float(proj[nm][k - 1])
        d = model.D[:, j].astype(float)
        out.append({
            "name": nm,
            "impact": impact,
            "now": now_v,
            "then": then_v,
            "projection": model.proj[j],
            "correlation": _corr(d, v),
            "correlation_changes": _corr(np.diff(d), np.diff(v)),
            "months": int(len(v)),
            "share": float(sv_all[:, nlag + j].mean()) / total,
            "why": _driver_why(nm, now_v, then_v, target_date, model.proj[j], impact, u),
        })
    out.sort(key=lambda r: -abs(r["impact"]))
    return out


def drivers(tenant: tenancy.Tenant, mv_id: int, step: int | None, run_id: int | None = None) -> dict[str, Any]:
    """How the forecast for one month is built up: a waterfall from a starting point, through each input, to the forecast.

    Lag-feature model: SHAP values of the step model at the forecast origin (exact for trees), in the forecast's unit.
    Statistical models: they use no features, so the forecast is split into the series' underlying level, the seasonal
    effect of the target month (STL decomposition of the history) and the model's trend and adjustment (the rest).
    """
    mv = _version(tenant.tenant_id, mv_id)
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
    h = int(spec["config"]["horizon_months"])
    unit = spec["config"]["target"].get("unit")
    k = max(1, min(int(step or h), h))
    glob = store.q("SELECT feature, importance, method FROM pi_explanation WHERE model_version_id=%s ORDER BY importance DESC", (mv_id,))
    model, y = _model_and_series(tenant.tenant_id, mv, h, run_id)
    fc = model.predict(h)
    target_date = fc.index[k - 1]
    forecast = float(fc["mean"].iloc[k - 1])
    last = float(y.iloc[-1])
    out: dict[str, Any] = {"model_version_id": mv_id, "engine": mv["engine"], "engine_name": ENGINE_NAMES.get(mv["engine"], mv["engine"]),
                           "unit": unit, "step": k, "horizon": h, "target_date": target_date.date().isoformat(),
                           "last_actual": {"period": y.index[-1].date().isoformat(), "value": last}, "forecast": forecast,
                           "global_importance": glob}
    if mv["engine"] != "gbm_drivers":
        out["business_drivers"] = []
        sib = store.q("""SELECT id, version_label FROM pi_model_version WHERE tenant_id=%s AND experiment_id=%s
                         AND engine='gbm_drivers' ORDER BY id DESC LIMIT 1""", (tenant.tenant_id, mv["experiment_id"]), one=True)
        out["driver_model"] = sib
    if mv["engine"] in ("gbm_lags", "gbm_drivers") and getattr(model, "models", None):
        import shap

        m = model.models[min(k, len(model.models)) - 1]
        x = model.features_for(k) if mv["engine"] == "gbm_drivers" else model.features()
        proj = model.projected(h) if mv["engine"] == "gbm_drivers" else {}
        ex = shap.TreeExplainer(m)
        sv = np.asarray(ex.shap_values(x))[0]
        base_rel = float(np.ravel(ex.expected_value)[0])
        names = model.feature_names()
        u = f" {unit}" if unit else ""
        steps = []
        for i, name in enumerate(names):
            xv = float(x[0][i])
            impact = float(sv[i]) * last
            if name.endswith("(change to the target month)"):
                dn = name.replace(" (change to the target month)", "")
                j = model.names.index(dn)
                now_v, then_v = float(model.D[-1, j]), float(proj[dn][k - 1])
                shown = f"{_fig(now_v)} now → {_fig(then_v)} in {target_date.strftime('%b %Y')} ({model.proj[j]})"
                why = _driver_why(dn, now_v, then_v, target_date, model.proj[j], impact, u)
                kind, name = "driver", dn
            elif name == "month of year":
                mon = pd.Timestamp(2000, round(xv * 12) or 12, 1).strftime("%B")
                shown = f"forecast made in {mon}"
                why = (f"The seasonal pattern the model learned for forecasts made in {mon} {_moves(impact)} it by "
                       f"{_fig(abs(impact))}{u}.")
                kind, name = "season", "Season (month of year)"
            else:
                # the feature is (value i months earlier / last value) - 1; the metric's own change is the inverse
                months = int(name.split()[2])
                change = 1 / (1 + xv) - 1 if xv != -1 else 0.0
                span = "a month" if months == 1 else f"{months} months"
                shown = f"{'up' if change >= 0 else 'down'} {abs(change) * 100:.1f}% on {span} earlier"
                why = (f"The metric is {'up' if change >= 0 else 'down'} {abs(change) * 100:.1f}% on {span} earlier; from "
                       f"how the series moved after such changes before, the model {_moves(impact)} the forecast by "
                       f"{_fig(abs(impact))}{u}.")
                kind, name = "history", ("Change on the month before" if months == 1 else f"Change over {months} months")
            steps.append({"label": name, "input": shown, "impact": impact, "kind": kind, "why": why})
        steps.sort(key=lambda s: -abs(s["impact"]))
        start = last * (1 + base_rel)
        if mv["engine"] == "gbm_drivers":
            out["business_drivers"] = _business_drivers(model, k, sv, target_date, unit, last)
            out["business_note"] = ("Correlation is how closely the driver and the metric moved together over the training "
                                    "months (levels, and month-to-month changes): association, not cause. The impact is "
                                    "what the driver adds to or takes from this month's forecast in the model.")
        out.update({
            "method": "SHAP (TreeExplainer) on the step model for this month",
            "start": {"label": "Last actual moved by the model's average change", "value": start},
            "steps": steps,
            "reconciles": abs(start + sum(s["impact"] for s in steps) - forecast) <= 1e-6 * max(1.0, abs(forecast)),
            "note": "Each bar is how much an input moved this forecast, in the forecast's unit: what the model uses, not what "
                    "causes the outcome.",
        })
        return out
    if mv["engine"] == "autogluon":
        # an ensemble picked by AutoGluon: its per-input contributions cannot be measured faithfully here, so none are
        # shown; what it does report is the leaderboard of the models it tried (on its own validation window)
        board = ((mv.get("evidence") or {}).get("explanation") or {}).get("leaderboard") or []
        out.update({"method": "Not available for this model", "start": {"label": "Last actual", "value": last}, "steps": [],
                    "reconciles": False, "form": getattr(model, "form", ""), "leaderboard": board,
                    "note": "AutoGluon combines several models; how much each input moved this forecast cannot be measured "
                            "faithfully for it, so no contributions are shown. Its backtests, intervals and risk checks "
                            "are measured like every other model's."})
        return out
    # statistical models: level + season of the target month + trend/adjustment
    steps = []
    try:
        if len(y) >= 24:
            from statsmodels.tsa.seasonal import STL

            res = STL(y.to_numpy(dtype=float), period=12, robust=True).fit()
            level = float(res.trend[-1])
            # the seasonal effect of the target's calendar month, from the most recent year that has it
            months = pd.DatetimeIndex(y.index).month
            same = [i for i in range(len(y)) if months[i] == target_date.month]
            season = float(res.seasonal[same[-1]]) if same else 0.0
            steps.append({"label": f"Seasonal effect of {target_date.strftime('%B')}", "input": "from the history (STL)", "impact": season})
            steps.append({"label": "Trend and model adjustment", "input": f"{k} month{'s' if k > 1 else ''} ahead", "impact": forecast - level - season})
            start = {"label": "Underlying level now (trend without season)", "value": level}
            method = "STL decomposition of the history (period 12) against the model's forecast"
        else:
            steps.append({"label": "Model's change from the last actual", "input": f"{k} month{'s' if k > 1 else ''} ahead", "impact": forecast - last})
            start = {"label": "Last actual", "value": last}
            method = "Change from the last actual (too little history for a seasonal split)"
    except Exception as exc:  # noqa: BLE001
        logger.warning("decomposition failed: %s", exc)
        steps = [{"label": "Model's change from the last actual", "input": f"{k} months ahead", "impact": forecast - last}]
        start = {"label": "Last actual", "value": last}
        method = "Change from the last actual"
    u = f" {unit}" if unit else ""
    for st in steps:
        st.setdefault("kind", "component")
        st.setdefault("why", f"{st['label']} {_moves(st['impact'])} the forecast by {_fig(abs(st['impact']))}{u}.")
    out.update({"method": method, "start": start, "steps": steps, "reconciles": True,
                "form": getattr(model, "form", ""),
                "note": f"{ENGINE_NAMES.get(mv['engine'], mv['engine'])} forecasts from the series itself (level, trend, season) and "
                        "uses no other inputs. The split shows how the forecast relates to the history's level and season; the "
                        "rest is the model's own trend and adjustment."})
    return out


def driver_timeline(tenant: tenancy.Tenant, mv_id: int, months: int = 24, run_id: int | None = None) -> dict[str, Any]:
    """Per month, what each input contributed, in the forecast's unit: the history (how the model explains each month it
    has seen) and the forecast months. Lag-feature model: SHAP values of the one-month-ahead model for the history and of
    each step model for the forecast. Statistical models: the STL split of the history (trend, season, remainder) and of
    the forecast (level, season, the model's trend and adjustment)."""
    mv = _version(tenant.tenant_id, mv_id)
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
    h = int(spec["config"]["horizon_months"])
    unit = spec["config"]["target"].get("unit")
    model, y = _model_and_series(tenant.tenant_id, mv, h, run_id)
    fc = model.predict(h)
    points: list[dict[str, Any]] = []
    if mv["engine"] in ("gbm_lags", "gbm_drivers") and getattr(model, "models", None):
        import shap

        names = [n.replace(" (change to the target month)", "") for n in model.feature_names()]
        v = model.v
        X, _ = model._xyd(v, model.D, 1) if mv["engine"] == "gbm_drivers" else model._xy(v, 1)
        m1 = model.models[0]
        ex1 = shap.TreeExplainer(m1)
        sv = np.asarray(ex1.shap_values(X))
        e1 = float(np.ravel(ex1.expected_value)[0])
        first_t = model.L - 1
        for i in range(len(X)):
            t = first_t + i
            base = float(v[t]) if v[t] != 0 else 1e-9
            contrib = {n: float(sv[i][j]) * base for j, n in enumerate(names)}
            points.append({"period": y.index[t + 1].date().isoformat(), "kind": "history", "actual": float(v[t + 1]),
                           "start": base * (1 + e1), "value": base * (1 + e1) + sum(contrib.values()), "contributions": contrib})
        last = float(v[-1])
        for k in range(1, h + 1):
            x = model.features_for(k) if mv["engine"] == "gbm_drivers" else model.features()
            mk = model.models[min(k, len(model.models)) - 1]
            exk = shap.TreeExplainer(mk)
            svk = np.asarray(exk.shap_values(x))[0]
            ek = float(np.ravel(exk.expected_value)[0])
            contrib = {n: float(svk[j]) * last for j, n in enumerate(names)}
            points.append({"period": fc.index[k - 1].date().isoformat(), "kind": "forecast", "step": k, "actual": None,
                           "start": last * (1 + ek), "value": float(fc["mean"].iloc[k - 1]), "contributions": contrib})
        method = "SHAP values per month: the one-month-ahead model for the history, each step model for the forecast"
        start_label = "Previous month moved by the model's average change"
        features = names
    else:
        if len(y) < 24:
            raise HTTPException(409, "Too little history for a split per month (needs two years).")
        from statsmodels.tsa.seasonal import STL

        res = STL(y.to_numpy(dtype=float), period=12, robust=True).fit()
        for i, p in enumerate(y.index):
            points.append({"period": p.date().isoformat(), "kind": "history", "actual": float(y.iloc[i]), "start": float(res.trend[i]),
                           "value": float(y.iloc[i]), "contributions": {"Season": float(res.seasonal[i]), "Remainder": float(res.resid[i])}})
        level = float(res.trend[-1])
        months_idx = pd.DatetimeIndex(y.index).month
        for k in range(1, h + 1):
            d = fc.index[k - 1]
            same = [i for i in range(len(y)) if months_idx[i] == d.month]
            season = float(res.seasonal[same[-1]]) if same else 0.0
            f = float(fc["mean"].iloc[k - 1])
            points.append({"period": d.date().isoformat(), "kind": "forecast", "step": k, "actual": None, "start": level,
                           "value": f, "contributions": {"Season": season, "Trend and model adjustment": f - level - season}})
        method = "STL split per month: trend (the starting point), season and the rest; for the forecast, the model's own trend and adjustment"
        start_label = "Underlying level (trend)"
        features = ["Season", "Remainder", "Trend and model adjustment"]
    hist = [p for p in points if p["kind"] == "history"][-months:]
    out_points = hist + [p for p in points if p["kind"] == "forecast"]
    used = [f for f in features if any(abs(p["contributions"].get(f, 0.0)) > 0 for p in out_points)]
    return {"model_version_id": mv_id, "engine": mv["engine"], "engine_name": ENGINE_NAMES.get(mv["engine"], mv["engine"]), "unit": unit,
            "method": method, "start_label": start_label, "features": used, "points": out_points,
            "note": "Each bar shows how much an input pushed that month's value up or down from the starting point. It shows "
                    "what the model uses, not what causes the outcome."}


def driver_xy(tenant: tenancy.Tenant, mv_id: int) -> dict[str, Any]:
    """Each driver against the target, month by month (X against Y), with what the model learned from it: the SHAP
    contribution of that driver in each month it explains (its dependence on the driver's change)."""
    mv = _version(tenant.tenant_id, mv_id)
    if mv["engine"] != "gbm_drivers":
        return {"drivers": [], "note": "This model uses only the series' own history; it has no drivers to plot."}
    import shap

    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
    h = int(spec["config"]["horizon_months"])
    model, y = _model_and_series(tenant.tenant_id, mv, h, None)
    X, _ = model._xyd(model.v, model.D, 1)
    ex = shap.TreeExplainer(model.models[0])
    sv = np.asarray(ex.shap_values(X))
    first_t = model.L - 1
    nlag = model.L  # L-1 lag changes + month of year
    proj = model.projected(h)
    out = []
    for j, nm in enumerate(model.names):
        xs, ys = model.D[:, j], model.v
        r_ = float(np.corrcoef(xs, ys)[0, 1]) if np.std(xs) and np.std(ys) else 0.0
        slope, icpt = (np.polyfit(xs, ys, 1) if np.std(xs) else (0.0, float(np.mean(ys))))
        pts = [{"period": y.index[i].date().isoformat(), "x": float(xs[i]), "y": float(ys[i])} for i in range(len(xs))]
        dep = [{"period": y.index[first_t + 1 + i].date().isoformat(), "change": float(X[i, nlag + j] * model.sd[j]),
                "impact": float(sv[i, nlag + j]) * float(model.v[first_t + i])} for i in range(len(X))]
        out.append({"name": nm, "correlation": r_, "slope": float(slope), "intercept": float(icpt), "points": pts,
                    "dependence": dep, "projection": model.proj[j], "projected": proj[nm], "importance": float(np.mean(np.abs(sv[:, nlag + j])))})
    out.sort(key=lambda d: -d["importance"])
    return {"unit": spec["config"]["target"].get("unit"), "target": spec["name"], "drivers": out,
            "note": "Left: each month's driver value (X) against the forecast measure (Y), with a straight-line fit. Right: what the "
                    + ("model learned: how much the driver change it could project at the time moved the next month's value (SHAP). "
                       if getattr(model, "feature_mode", "realized") == "projected"
                       else "model learned: how much a change in the driver moved the next month's value (SHAP). ")
                    + "Association, not proof of cause."}


@router.get("/predict/insights/models/{mv_id}/drivers/xy")
async def get_driver_xy(mv_id: int, request: Request) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(driver_xy, tenant, mv_id)


@router.get("/predict/insights/candidates/{cid}/driver-suggestions")
async def driver_suggestions(cid: int, request: Request) -> dict[str, Any]:
    """Measures from the organisation's other sources that move with this target: candidate drivers to choose from."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)

    def q() -> dict[str, Any]:
        cand = store.q("SELECT * FROM pi_candidate WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id), one=True)
        if not cand:
            raise HTTPException(404, "No such candidate in your organisation.")
        if cand["kind"] != "forecast":
            return {"drivers": []}
        return {"drivers": dataset.driver_candidates(tenant.catalog_database, cand["target"])}

    return await run_in_threadpool(q)


# ----------------------------------------------------------------------------------------------- training data


def training_data(tenant: tenancy.Tenant, dataset_id: int) -> dict[str, Any]:
    ds = store.q("SELECT * FROM pi_dataset WHERE id=%s AND tenant_id=%s", (dataset_id, tenant.tenant_id), one=True)
    if not ds:
        raise HTTPException(404, "No such dataset in your organisation.")
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (ds["spec_id"],), one=True)
    t = spec["config"]["target"]
    h = int(spec["config"]["horizon_months"])
    df = dataset.load_dataset(ds["path"])
    n = len(df)
    v = df["value"].astype(float)
    med = float(v.median()) if n else 0.0
    mad = float((v - med).abs().median()) if n else 0.0
    try:
        rolling, holdout = engines.origins(n, h)
    except Exception:  # noqa: BLE001
        rolling, holdout = [], n - h - 1
    first_origin = min(rolling) if rolling else holdout
    rows = []
    prev = None
    for i, r in df.iterrows():
        val = float(r["value"])
        z = abs(val - med) / (1.4826 * mad) if mad else 0.0
        role = "holdout" if i > holdout else "backtest" if i > first_origin else "training"
        rows.append({"period": pd.Timestamp(r["period"]).date().isoformat(), "value": val,
                     "available_at": pd.Timestamp(r["available_at"]).isoformat() if pd.notna(r.get("available_at")) else None,
                     "rows": int(r["rows"]) if "rows" in df and pd.notna(r["rows"]) else None,
                     "days_observed": int(r["days_observed"]) if "days_observed" in df and pd.notna(r["days_observed"]) else None,
                     "change": (val / prev - 1) if prev else None, "outlier": z > 3.5, "role": role})
        prev = val if val else None
    periods = pd.to_datetime(df["period"]) if n else pd.Series(dtype="datetime64[ns]")
    full = pd.period_range(periods.min(), periods.max(), freq="M") if n else []
    used_by = store.q("""SELECT id, version_label, engine, status, is_baseline FROM pi_model_version
                         WHERE tenant_id=%s AND (evidence->>'dataset_id')::bigint=%s ORDER BY id""", (tenant.tenant_id, dataset_id))
    agg = t.get("aggregation", "sum")
    how = ("value on the month's last date" if t.get("semantics") == "stock"
           else "average per day" if t.get("per_day") else f"{agg} per month")
    return {
        "dataset": {"id": ds["id"], "version": ds["data_version"], "created_at": ds["created_at"], "file": Path(ds["path"]).name,
                    "periods": n, "first": ds["first_period"], "last": ds["last_period"], "quality_status": ds["quality_status"]},
        "source": {"table": t.get("table"), "measure": t.get("measure_column"), "date": t.get("date_column"),
                   "aggregation": agg, "semantics": t.get("semantics"), "per_day": bool(t.get("per_day")), "unit": t.get("unit"),
                   "availability": t.get("availability_column") or f"period end + {spec['config'].get('availability_lag_days', 0)} days",
                   "how": how, "source_rows": int(df["rows"].sum()) if "rows" in df and n else None},
        "stats": {"mean": _num(v.mean()), "min": _num(v.min()), "max": _num(v.max()), "std": _num(v.std()),
                  "cv": _num(v.std() / abs(v.mean())) if n and v.mean() else None,
                  "missing_periods": max(0, len(full) - n), "outliers": sum(1 for r in rows if r["outlier"])},
        "split": {"training_until": rows[first_origin]["period"] if rows and 0 <= first_origin < n else None,
                  "backtest_origins": [rows[i]["period"] for i in rolling if i < n],
                  "holdout_from": rows[holdout + 1]["period"] if 0 <= holdout + 1 < n else None,
                  "note": "Training: what the first backtest may learn from. Backtest: rolling origins, each forecasting the next "
                          "months with only what was known then. Holdout: the last months, scored once after the model is chosen."},
        "quality": ds["quality"],
        "rows": rows,
        "used_by": used_by,
    }


def training_csv(tenant: tenancy.Tenant, dataset_id: int) -> tuple[str, bytes]:
    ds = store.q("SELECT * FROM pi_dataset WHERE id=%s AND tenant_id=%s", (dataset_id, tenant.tenant_id), one=True)
    if not ds:
        raise HTTPException(404, "No such dataset in your organisation.")
    return Path(ds["path"]).name, Path(ds["path"]).read_bytes()


# ----------------------------------------------------------------------------------------------- run tracking (MLflow)


def _mine(tenant_id: str, name: str) -> bool:
    """In a workspace every experiment is the organisation's own; in the local store the name carries the prefix."""
    from . import tracking

    return bool(tracking.spec_of(name)) and (bool(tracking.server()) or name.startswith(f"{tenant_id}/"))


def _short(name: str) -> str:
    return name.split("/", 1)[1] if "/" in name else name


def runs(tenant: tenancy.Tenant, spec_id: int | None) -> dict[str, Any]:
    """Every tracked training run of this organisation (MLflow), with its parameters and metrics, newest first."""
    from . import tracking

    try:
        tracking.ensure_synced(tenant.tenant_id)
        with tracking.scope(tenant.tenant_id) as c:
            return _runs(c, tenant, spec_id)
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "note": f"Run tracking is not available: {exc}", "runs": [], "experiments": []}


def _runs(c: Any, tenant: tenancy.Tenant, spec_id: int | None) -> dict[str, Any]:
    from . import tracking

    exps = [e for e in c.search_experiments() if _mine(tenant.tenant_id, e.name)]
    # only predictions that still exist (a demo reset removes specifications; MLflow keeps their history)
    live = {r["id"] for r in store.q("SELECT id FROM pi_spec WHERE tenant_id=%s", (tenant.tenant_id,))}
    exps = [e for e in exps if tracking.spec_of(e.name) in live]
    if spec_id:
        exps = [e for e in exps if tracking.spec_of(e.name) == spec_id]
    if not exps:
        return {"available": True, "runs": [], "experiments": []}
    found = c.search_runs([e.experiment_id for e in exps], order_by=["attributes.start_time DESC"], max_results=500)
    versions = {r["mlflow_run_id"]: r for r in store.q(
        "SELECT id, mlflow_run_id, version_label, status, spec_id, is_baseline FROM pi_model_version WHERE tenant_id=%s AND mlflow_run_id IS NOT NULL",
        (tenant.tenant_id,))}
    names = {e.experiment_id: _short(e.name) for e in exps}
    out = []
    for r in found:
        i, d = r.info, r.data
        mv = versions.get(i.run_id)
        out.append({"run_id": i.run_id, "run_name": i.run_name, "experiment": names.get(i.experiment_id), "status": i.status,
                    "start": i.start_time, "duration_s": round((i.end_time - i.start_time) / 1000, 1) if i.end_time else None,
                    "engine": d.params.get("engine") or d.tags.get("engine"), "params": dict(d.params),
                    "metrics": {k: _num(v) for k, v in d.metrics.items()},
                    "model_version": {"id": mv["id"], "label": mv["version_label"], "status": mv["status"], "baseline": mv["is_baseline"]} if mv else None,
                    "experiment_id_platform": d.tags.get("frontier.experiment_id") or d.tags.get("experiment_id")})
    return {"available": True, "experiments": [{"id": e.experiment_id, "name": names[e.experiment_id]} for e in exps], "runs": out}


def run_detail(tenant: tenancy.Tenant, run_id: str) -> dict[str, Any]:
    from . import tracking

    with tracking.scope(tenant.tenant_id) as c:
        try:
            r = c.get_run(run_id)
            exp = c.get_experiment(r.info.experiment_id)
        except Exception as exc:  # noqa: BLE001 — another workspace's run is simply not there
            raise HTTPException(404, "No such run in your organisation.") from exc
        if not _mine(tenant.tenant_id, exp.name):
            raise HTTPException(404, "No such run in your organisation.")

        def walk(path: str | None = None, depth: int = 0) -> list[dict[str, Any]]:
            items = []
            for a in c.list_artifacts(run_id, path):
                items.append({"path": a.path, "is_dir": a.is_dir, "size": a.file_size})
                if a.is_dir and depth < 2:
                    items += walk(a.path, depth + 1)
            return items

        try:
            artifacts = walk()
        except Exception:  # noqa: BLE001
            artifacts = []
        hist = {}
        for k in r.data.metrics:
            try:
                hist[k] = len(c.get_metric_history(run_id, k))
            except Exception:  # noqa: BLE001
                pass
    return {"run_id": run_id, "run_name": r.info.run_name, "experiment": _short(exp.name), "status": r.info.status,
            "start": r.info.start_time, "end": r.info.end_time, "params": dict(r.data.params),
            "metrics": {k: _num(v) for k, v in r.data.metrics.items()}, "tags": {k: v for k, v in r.data.tags.items() if not k.startswith("mlflow.")},
            "artifacts": artifacts}


# ----------------------------------------------------------------------------------------------- forecast widgets


def _forecast_payload(tenant_id: str, spec_id: int, horizon: int | None) -> dict[str, Any] | None:
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s AND tenant_id=%s", (spec_id, tenant_id), one=True)
    if not spec:
        return None
    # the authorised version's newest official run (never a superseded version's); without an active deployment the
    # newest official run, shown as not in production
    run = store.q("""SELECT r.*, mv.version_label, mv.engine, mv.metrics, mv.evidence FROM pi_forecast_run r
                     JOIN pi_model_version mv ON mv.id = r.model_version_id
                     WHERE r.spec_id=%s AND r.tenant_id=%s AND r.official
                       AND (r.model_version_id = (SELECT d.model_version_id FROM pi_deployment d WHERE d.spec_id=r.spec_id
                                                  AND d.status='active' ORDER BY d.at DESC LIMIT 1)
                            OR NOT EXISTS (SELECT 1 FROM pi_deployment d WHERE d.spec_id=r.spec_id AND d.status='active'))
                     ORDER BY r.created_at DESC LIMIT 1""", (spec_id, tenant_id), one=True)
    if not run:
        return None
    vals = store.q("SELECT target_date, predicted_value, lower_80, upper_80, lower_95, upper_95 FROM pi_forecast_value "
                   "WHERE forecast_run_id=%s ORDER BY target_date", (run["id"],))
    h = max(1, min(int(horizon or len(vals)), len(vals)))
    vals = vals[:h]
    # the history the official run was made from (its own data version), else the training data of the version
    ds = (store.q("SELECT path FROM pi_dataset WHERE spec_id=%s AND data_version=%s ORDER BY id DESC LIMIT 1",
                  (spec_id, run["data_version"]), one=True)
          or store.q("SELECT path FROM pi_dataset WHERE id=%s", (run["evidence"].get("dataset_id"),), one=True))
    hist = []
    if ds and Path(ds["path"]).exists():
        df = dataset.load_dataset(ds["path"]).tail(12)
        hist = [{"period": pd.Timestamp(p).date().isoformat(), "value": float(v)} for p, v in zip(df["period"], df["value"])]
    dep = store.q("SELECT authorized_by, at, expires_at FROM pi_deployment WHERE spec_id=%s AND status='active' ORDER BY at DESC LIMIT 1",
                  (spec_id,), one=True)
    cov = (run["metrics"] or {}).get("rolling", {}).get("coverage80")
    return {"spec_id": spec_id, "name": spec["name"], "unit": spec["config"]["target"].get("unit"),
            "definition": spec["config"].get("business_definition"), "as_of": run["prediction_as_of"],
            "run_id": run["id"], "version": run["version_label"], "engine": ENGINE_NAMES.get(run["engine"], run["engine"]),
            "values": [{"date": str(v["target_date"])[:10], "value": v["predicted_value"], "lo80": v["lower_80"], "hi80": v["upper_80"],
                        "lo95": v["lower_95"], "hi95": v["upper_95"]} for v in vals],
            "history": hist, "coverage80": cov, "authorised_by": dep["authorized_by"] if dep else None,
            "authorised_at": dep["at"] if dep else None, "in_production": bool(dep)}


KINDS = {"kpi": "Headline figure with its 80% interval", "line": "History and forecast with bands",
         "table": "Monthly table with intervals", "sparkline": "Compact trend", "bars": "Monthly bars with interval whiskers",
         "change": "Change against the latest actual", "range": "Expected range for each month", "next": "Next three months at a glance"}
KIND_IDS = tuple(KINDS)


def forecast_payload(tenant_id: str, spec_id: int, horizon: int | None) -> dict[str, Any] | None:
    """The latest official forecast of a prediction as widget data (None when it has no official run). For other modules,
    such as custom dashboards: the caller has already resolved the tenant."""
    return _forecast_payload(tenant_id, spec_id, horizon)


def widgets(tenant: tenancy.Tenant, uid: str, placement: str | None) -> list[dict[str, Any]]:
    _ensure()
    roles = governance.roles_of(tenant.tenant_id, uid)
    if placement and placement.startswith("dashboard:"):
        # a dashboard's Forecast row only for someone who can see that dashboard
        if placement not in {r["id"] for r in placing.registry(tenant, uid)}:
            return []
    rows = store.q("SELECT * FROM pi_widget WHERE tenant_id=%s AND status='published' ORDER BY id", (tenant.tenant_id,))
    out = []
    for w in rows:
        if placement and placement not in (w["placements"] or []):
            continue
        if w["audience"] != "everyone" and w["audience"] not in roles:
            continue
        data = _forecast_payload(tenant.tenant_id, w["spec_id"], w["horizon"])
        if data:
            out.append({**{k: w[k] for k in ("id", "kind", "title", "horizon", "placements", "audience", "created_by", "created_at")}, "data": data})
    return out


def widget_admin_list(tenant: tenancy.Tenant) -> list[dict[str, Any]]:
    _ensure()
    return store.q("""SELECT w.*, s.name AS spec FROM pi_widget w JOIN pi_spec s ON s.id=w.spec_id
                      WHERE w.tenant_id=%s ORDER BY w.id DESC""", (tenant.tenant_id,))


class WidgetIn(BaseModel):
    spec_id: int
    kind: Literal["kpi", "line", "table", "sparkline", "bars", "change", "range", "next"]
    title: str = Field(min_length=3, max_length=120)
    horizon: int = Field(ge=1, le=24)
    # the coarse places ("home", "forecasts", "planning.forecast" …) or a dashboard's Forecast row
    # ("dashboard:<id>/forecast-row"); checked against the placement registry (placement.py), never free text
    placements: list[str] = Field(min_length=1, max_length=12)
    audience: Literal["everyone", "model_developer", "validator", "approver", "admin"] = "everyone"
    reason: str


class Reason(BaseModel):
    reason: str


@router.get("/predict/insights/models/{mv_id}/drivers")
async def get_drivers(mv_id: int, request: Request, step: int | None = None, run_id: int | None = None) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(drivers, tenant, mv_id, step, run_id)


@router.get("/predict/insights/models/{mv_id}/drivers/timeline")
async def get_driver_timeline(mv_id: int, request: Request, months: int = 24, run_id: int | None = None) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(driver_timeline, tenant, mv_id, max(6, min(months, 60)), run_id)


def _run_for(tenant: tenancy.Tenant, uid: str, run_id: int) -> dict[str, Any]:
    """A forecast run the person may see: an official one for everyone in the organisation, an exploratory one for the
    model team (as on the Forecasts page)."""
    run = store.q("SELECT id, official FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (run_id, tenant.tenant_id), one=True)
    if not run:
        raise HTTPException(404, "No such forecast run in your organisation.")
    if not run["official"]:
        _insider(tenant.tenant_id, uid)
    return run


@router.get("/predict/insights/runs/{run_id}/explanation")
async def get_run_explanation(run_id: int, request: Request) -> dict[str, Any]:
    """The stored explanation of one forecast run (what drives it, per month, and why each forecast month came out as it
    did), calculated once after the run: status queued, running, ready, failed or unavailable."""
    from . import explain  # noqa: PLC0415

    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_run_for, tenant, uid, run_id)
    try:
        return await run_in_threadpool(explain.latest_for_run, tenant.tenant_id, run_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/predict/insights/runs/{run_id}/explanation", status_code=202)
async def recalculate_run_explanation(run_id: int, request: Request) -> dict[str, Any]:
    """The model team: calculate a new version of a run's explanation (earlier versions are kept)."""
    from . import explain  # noqa: PLC0415

    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_run_for, tenant, uid, run_id)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    return await run_in_threadpool(explain.recalculate, tenant.tenant_id, run_id)


@router.get("/predict/insights/datasets/{dataset_id}")
async def get_training_data(dataset_id: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    return await run_in_threadpool(training_data, tenant, dataset_id)


@router.get("/predict/insights/datasets/{dataset_id}/csv")
async def get_training_csv(dataset_id: int, request: Request) -> Response:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    name, body = await run_in_threadpool(training_csv, tenant, dataset_id)
    store.audit(tenant.tenant_id, uid, "training_data_downloaded", "dataset", dataset_id)
    return Response(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/predict/insights/runs")
async def get_runs(request: Request, spec_id: int | None = None) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    return await run_in_threadpool(runs, tenant, spec_id)


@router.get("/predict/insights/runs/{run_id}")
async def get_run(run_id: str, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    try:
        return await run_in_threadpool(run_detail, tenant, run_id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, "No such run in your organisation.") from exc


@router.get("/predict/insights/widgets")
async def get_widgets(request: Request, placement: str | None = None) -> list[dict[str, Any]]:
    """The forecast widgets published to you (by placement: home, dashboards, forecasts)."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(widgets, tenant, uid, placement)


def model_preview(tenant: tenancy.Tenant, mv_id: int, horizon: int | None) -> dict[str, Any]:
    """Widget data from a model version that is not live yet (for choosing the widget before go-live): the version's
    own forecast from its training data, marked as a preview."""
    mv = _version(tenant.tenant_id, mv_id)
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (mv["spec_id"],), one=True)
    h_all = int(spec["config"]["horizon_months"])
    h = max(1, min(int(horizon or h_all), h_all))
    model, y = _model_and_series(tenant.tenant_id, mv, h_all, None)
    fc = model.predict(h_all).head(h)
    cov = (mv["metrics"] or {}).get("rolling", {}).get("coverage80")
    return {"spec_id": spec["id"], "name": spec["name"], "unit": spec["config"]["target"].get("unit"),
            "definition": spec["config"].get("business_definition"), "as_of": y.index[-1].date().isoformat(),
            "run_id": None, "version": mv["version_label"], "engine": ENGINE_NAMES.get(mv["engine"], mv["engine"]),
            "values": [{"date": d.date().isoformat(), "value": _num(r["mean"]), "lo80": _num(r.get("lo80")), "hi80": _num(r.get("hi80")),
                        "lo95": _num(r.get("lo95")), "hi95": _num(r.get("hi95"))} for d, r in fc.iterrows()],
            "history": [{"period": p.date().isoformat(), "value": float(v)} for p, v in y.tail(12).items()],
            "coverage80": cov, "authorised_by": None, "in_production": False, "preview": True}


@router.get("/predict/insights/models/{mv_id}/widget-preview")
async def get_model_preview(mv_id: int, request: Request, horizon: int | None = None) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    return await run_in_threadpool(model_preview, tenant, mv_id, horizon)


@router.get("/predict/insights/forecast-tiles")
async def forecast_tiles(request: Request) -> dict[str, Any]:
    """What can be shown as a forecast tile: the widget kinds and the predictions with an approved (official) forecast."""
    tenant, _ = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        rows = store.q("""SELECT s.id AS spec_id, s.name, s.config->'target'->>'unit' AS unit, (s.config->>'horizon_months')::int AS horizon,
                                 s.config->>'business_unit' AS business_unit
                          FROM pi_spec s WHERE s.tenant_id=%s AND EXISTS (SELECT 1 FROM pi_forecast_run r WHERE r.spec_id=s.id AND r.official)
                          ORDER BY s.name""", (tenant.tenant_id,))
        return {"kinds": KINDS, "forecasts": rows}

    return await run_in_threadpool(q)


@router.get("/predict/insights/official-runs")
async def official_runs(request: Request) -> dict[str, Any]:
    """The latest official (approved) forecast run per prediction, for every member: the runs whose stored SHAP
    explanation the dashboards' driver analysis shows."""
    tenant, _ = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        rows = store.q("""SELECT DISTINCT ON (r.spec_id) r.id AS run_id, s.name, s.config->'target'->>'unit' AS unit,
                                 v.version_label AS version, v.engine
                          FROM pi_forecast_run r JOIN pi_spec s ON s.id = r.spec_id
                          JOIN pi_model_version v ON v.id = r.model_version_id
                          WHERE r.tenant_id=%s AND r.official
                          ORDER BY r.spec_id, r.id DESC""", (tenant.tenant_id,))
        return {"runs": sorted(rows, key=lambda r: r["name"])}

    return await run_in_threadpool(q)


@router.get("/predict/insights/widgets/admin")
async def get_widget_admin(request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    rows = await run_in_threadpool(widget_admin_list, tenant)
    specs = await run_in_threadpool(store.q, """SELECT s.id, s.name, s.config->>'horizon_months' AS horizon,
        EXISTS (SELECT 1 FROM pi_forecast_run r WHERE r.spec_id=s.id AND r.official) AS has_official
        FROM pi_spec s WHERE s.tenant_id=%s ORDER BY s.id""", (tenant.tenant_id,))
    return {"widgets": rows, "kinds": KINDS, "specs": specs}


@router.get("/predict/insights/widgets/preview")
async def preview_widget(request: Request, spec_id: int, horizon: int | None = None) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    data = await run_in_threadpool(_forecast_payload, tenant.tenant_id, spec_id, horizon)
    if not data:
        raise HTTPException(409, "This prediction has no approved forecast yet: only an official run can be published.")
    return data


@router.post("/predict/insights/widgets")
async def publish_widget(body: WidgetIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    reason = governance._reason(body.reason)

    def do() -> dict[str, Any]:
        _ensure()
        placing.validate(tenant, uid, body.placements)
        if not _forecast_payload(tenant.tenant_id, body.spec_id, body.horizon):
            raise HTTPException(409, "This prediction has no approved forecast yet: only an official run can be published.")
        w = store.q("""INSERT INTO pi_widget (tenant_id, spec_id, kind, title, horizon, placements, audience, reason, created_by)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                    (tenant.tenant_id, body.spec_id, body.kind, body.title.strip(), body.horizon, store.j(body.placements),
                     body.audience, reason, uid), one=True)
        store.audit(tenant.tenant_id, uid, "widget_published", "widget", w["id"],
                    {"spec": body.spec_id, "kind": body.kind, "placements": body.placements, "audience": body.audience, "reason": reason})
        return w

    return await run_in_threadpool(do)


@router.get("/predict/placements")
async def get_placements(request: Request) -> list[dict[str, Any]]:
    """Where a forecast can be placed: the coarse places and each dashboard's Forecast row, by module, from the
    organisation's own dashboard catalog for this person."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(placing.registry, tenant, uid)


@router.post("/predict/publish-jobs")
async def start_publish_job(body: WidgetIn, request: Request) -> dict[str, Any]:
    """Publish and place a forecast as a job: authorised deployment, official run of exactly that version, widget
    (reused when identical), placement read back. A failed step leaves the job needing attention, never live."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    reason = governance._reason(body.reason)

    def do() -> dict[str, Any]:
        places = placing.validate(tenant, uid, body.placements)
        return placing.run(tenant, uid, {**body.model_dump(), "title": body.title.strip(), "placements": places,
                                         "reason": reason})

    return await run_in_threadpool(do)


@router.get("/predict/publish-jobs")
async def list_publish_jobs(request: Request, spec_id: int | None = None) -> list[dict[str, Any]]:
    """The newest publish jobs, with each step's state."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(_insider, tenant.tenant_id, uid)
    return await run_in_threadpool(placing.jobs, tenant, spec_id)


@router.post("/predict/publish-jobs/{job_id}/retry")
async def retry_publish_job(job_id: int, request: Request) -> dict[str, Any]:
    """Re-check every step of a publish job and continue where it stopped."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    return await run_in_threadpool(placing.retry, tenant, uid, job_id)


@router.post("/predict/insights/widgets/{wid}/unpublish")
async def unpublish_widget(wid: int, body: Reason, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    reason = governance._reason(body.reason)

    def do() -> dict[str, Any]:
        _ensure()
        w = store.q("""UPDATE pi_widget SET status='unpublished', ended_by=%s, ended_at=now(), ended_reason=%s
                       WHERE id=%s AND tenant_id=%s AND status='published' RETURNING *""", (uid, reason, wid, tenant.tenant_id), one=True)
        if not w:
            raise HTTPException(404, "No such published widget.")
        store.audit(tenant.tenant_id, uid, "widget_unpublished", "widget", wid, {"reason": reason})
        return w

    return await run_in_threadpool(do)


# ----------------------------------------------------------------------------------------------- deployment wizard
# A person's progress through the wizard (candidate → specification → experiment → model → approvals → production) is
# saved on the server after every change, so closing the window loses nothing. The draft holds only what is not yet an
# object of its own (the form before the specification exists, the chosen model); everything else is read back from
# the specification, experiment, model version and approvals themselves.


class WizardIn(BaseModel):
    step: int = Field(ge=1, le=9)
    data: dict[str, Any] = {}
    spec_id: int | None = None
    model_version_id: int | None = None


def _wizard_row(tenant_id: str, uid: str, cid: int) -> dict[str, Any] | None:
    _ensure()
    return store.q("SELECT * FROM pi_wizard WHERE tenant_id=%s AND user_id=%s AND candidate_id=%s", (tenant_id, uid, cid), one=True)


@router.get("/predict/insights/wizards")
async def my_wizards(request: Request) -> list[dict[str, Any]]:
    """Your open wizards, newest first, with the prediction's name and how far you got."""
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> list[dict[str, Any]]:
        _ensure()
        return store.q("""SELECT w.candidate_id, w.step, w.spec_id, w.model_version_id, w.updated_at, c.name, c.feasibility_status,
                                 s.status AS spec_status
                          FROM pi_wizard w JOIN pi_candidate c ON c.id = w.candidate_id LEFT JOIN pi_spec s ON s.id = w.spec_id
                          WHERE w.tenant_id=%s AND w.user_id=%s AND w.status='open' ORDER BY w.updated_at DESC""", (tenant.tenant_id, uid))

    return await run_in_threadpool(q)


@router.get("/predict/insights/wizards/{cid}")
async def get_wizard(cid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        cand = store.q("SELECT * FROM pi_candidate WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id), one=True)
        if not cand:
            raise HTTPException(404, "No such candidate in your organisation.")
        return {"candidate": cand, "draft": _wizard_row(tenant.tenant_id, uid, cid)}

    return await run_in_threadpool(q)


@router.put("/predict/insights/wizards/{cid}")
async def save_wizard(cid: int, body: WizardIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin", "validator", "approver")

    def q() -> dict[str, Any]:
        _ensure()
        if not store.q("SELECT 1 FROM pi_candidate WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id), one=True):
            raise HTTPException(404, "No such candidate in your organisation.")
        if body.spec_id and not store.q("SELECT 1 FROM pi_spec WHERE id=%s AND tenant_id=%s", (body.spec_id, tenant.tenant_id), one=True):
            raise HTTPException(404, "No such specification in your organisation.")
        if body.model_version_id and not store.q("SELECT 1 FROM pi_model_version WHERE id=%s AND tenant_id=%s",
                                                 (body.model_version_id, tenant.tenant_id), one=True):
            raise HTTPException(404, "No such model version in your organisation.")
        return store.q("""INSERT INTO pi_wizard (tenant_id, user_id, candidate_id, step, data, spec_id, model_version_id)
                          VALUES (%s,%s,%s,%s,%s,%s,%s)
                          ON CONFLICT (tenant_id, user_id, candidate_id) DO UPDATE SET step=EXCLUDED.step, data=EXCLUDED.data,
                            spec_id=COALESCE(EXCLUDED.spec_id, pi_wizard.spec_id),
                            model_version_id=COALESCE(EXCLUDED.model_version_id, pi_wizard.model_version_id),
                            status='open', updated_at=now() RETURNING *""",
                       (tenant.tenant_id, uid, cid, body.step, store.j(body.data), body.spec_id, body.model_version_id), one=True)

    return await run_in_threadpool(q)


@router.post("/predict/insights/wizards/{cid}/finish")
async def finish_wizard(cid: int, request: Request) -> dict[str, Any]:
    """Close a wizard (finished, or abandoned on purpose): it leaves the list of wizards in progress."""
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        _ensure()
        r = store.q("UPDATE pi_wizard SET status='done', updated_at=now() WHERE tenant_id=%s AND user_id=%s AND candidate_id=%s RETURNING *",
                    (tenant.tenant_id, uid, cid), one=True)
        if not r:
            raise HTTPException(404, "No such wizard.")
        return r

    return await run_in_threadpool(q)


@router.get("/predict/insights/candidates/{cid}/series")
async def candidate_series(cid: int, request: Request) -> dict[str, Any]:
    """The monthly series a forecast candidate would be trained on, as the pipeline will shape it (for the wizard)."""
    tenant, _ = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        cand = store.q("SELECT * FROM pi_candidate WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id), one=True)
        if not cand:
            raise HTTPException(404, "No such candidate in your organisation.")
        if cand["kind"] != "forecast":
            return {"points": [], "unit": None}
        df, info = dataset.series(tenant.catalog_database, cand["target"])
        return {"unit": cand["target"].get("unit"), "source_rows": info.get("source_rows"),
                "points": [{"period": pd.Timestamp(p).date().isoformat(), "value": float(v)} for p, v in zip(df["period"], df["value"])]}

    return await run_in_threadpool(q)
