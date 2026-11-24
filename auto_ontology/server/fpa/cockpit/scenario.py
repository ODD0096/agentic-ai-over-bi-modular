"""Scenario Planning arithmetic for the FP&A cockpit: the promoted Group EBITDA driver model (a fitted
``predict.engines.GbmDrivers``, saved by ``forecasting.py``) rerun for the open months with drivers the reader moves.

No new model: the step models the engine trained are evaluated with the driver change the reader asks for. A driver
held at its last value contributes no change, so the baseline (every driver at its last value) is the model's own
forecast with the drivers flat. Every figure returned is a row (actuals, plan lines, the model's output) or arithmetic
on them that the response states; nothing is written to a plan version.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np


def driver_stats(model: Any) -> list[dict[str, Any]]:
    """Per driver of the model: its history's min, max, last value, standard deviation (the one the model scales by,
    population sd), P10 and P90."""
    out = []
    for j, name in enumerate(model.names):
        col = np.asarray(model.D[:, j], dtype=float)
        out.append(
            {
                "label": name,
                "min": float(col.min()),
                "max": float(col.max()),
                "last": float(col[-1]),
                "sd": float(col.std()),
                "p10": float(np.percentile(col, 10)),
                "p90": float(np.percentile(col, 90)),
                "n_months": int(len(col)),
            }
        )
    return out


def predict_open(
    model: Any, h: int, drivers_at: dict[str, float] | None = None
) -> list[float]:
    """The model's forecast for the next h months with each driver held at ``drivers_at[label]`` over those months
    (default: its last known value). Same features as ``GbmDrivers.features_for``, with the reader's driver values in
    place of the engine's own projection."""
    drivers_at = drivers_at or {}
    v = np.asarray(model.v, dtype=float)
    t = len(v) - 1
    base = v[t] if v[t] != 0 else 1e-9
    lags = [(v[t - i] / base) - 1 for i in range(1, model.L)] + [model._moy(t)]  # noqa: SLF001
    last = np.asarray(model.D[t], dtype=float)
    x = np.array([float(drivers_at.get(n, last[j])) for j, n in enumerate(model.names)])
    drv = list((x - last) / model.sd)
    feats = np.array([lags + drv])
    return [
        float(base * (1 + float(model._step_model(k).predict(feats)[0])))
        for k in range(1, h + 1)
    ]  # noqa: SLF001


def sensitivity(model: Any, h: int) -> list[dict[str, Any]]:
    """For each driver: the change in the open months' total when it moves +1 sd and −1 sd from its last value, the
    other drivers at their last values."""
    base = sum(predict_open(model, h))
    out = []
    for s in driver_stats(model):
        up = sum(predict_open(model, h, {s["label"]: s["last"] + s["sd"]}))
        dn = sum(predict_open(model, h, {s["label"]: s["last"] - s["sd"]}))
        out.append({**s, "effect_plus_1sd": up - base, "effect_minus_1sd": dn - base})
    return out


_presets_cache: dict[tuple[int, int], dict[str, dict[str, float]]] = {}


def presets(model: Any, h: int) -> dict[str, dict[str, float]]:
    """Baseline: every driver at its last value. Best and worst case: of every combination of the drivers each at its
    history's P10, its last value or its P90 (3^n combinations, the model evaluated on each), the one with the highest
    and the lowest open-month total; the baseline is one of the combinations, so worst <= baseline <= best. Searched
    jointly because the model is not additive: drivers set one at a time by the sign of their own effect can combine
    into a "best" case below the "worst". Cached per loaded model."""
    import itertools  # noqa: PLC0415

    key = (id(model), h)
    if key in _presets_cache:
        return _presets_cache[key]
    stats = driver_stats(model)
    baseline = {s["label"]: s["last"] for s in stats}
    levels = [sorted({s["p10"], s["last"], s["p90"]}) for s in stats]
    scored = []
    for pick in itertools.product(*levels):
        combo = {s["label"]: float(v) for s, v in zip(stats, pick, strict=True)}
        scored.append((sum(predict_open(model, h, combo)), combo))
    out = {
        "Baseline": baseline,
        "Best case": max(scored, key=lambda x: x[0])[1],
        "Worst case": min(scored, key=lambda x: x[0])[1],
    }
    if len(_presets_cache) > 32:
        _presets_cache.clear()
    _presets_cache[key] = out
    return out


PRESET_HOW = (
    "Baseline: every driver at its last value. Best and worst case: of every combination of the drivers each at "
    "its history's P10, its last value or its P90, the one where the model gives the highest and the lowest "
    "open-month EBITDA."
)


def _sum(by_month: dict[str, float], months: list[str]) -> float | None:
    vals = [by_month[m] for m in months if m in by_month]
    return float(sum(vals)) if vals else None


def _minus(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def evaluate(
    model: Any, ctx: dict[str, Any], drivers: dict[str, float] | None = None
) -> dict[str, Any]:
    """The year with the drivers set to ``drivers`` (unset ones at their last value): monthly series, the table rows
    (actual to date, model for the open months, full year) and the deltas against the baseline, the latest estimates
    and the budget.

    ``ctx``: ``open_months`` (ISO month starts the model forecasts), ``closed_months`` (this year's months with
    actuals), ``actual`` / ``budget`` / ``le`` / ``le_prev`` ({month: USD m}) and the version ids."""
    open_m: list[str] = ctx["open_months"]
    closed: list[str] = ctx["closed_months"]
    h = len(open_m)
    pre = presets(model, h)
    work = predict_open(model, h, drivers or {})
    base = predict_open(model, h)
    best = predict_open(model, h, pre["Best case"])
    worst = predict_open(model, h, pre["Worst case"])
    actual = ctx["actual"]
    last_closed = closed[-1] if closed else None
    series: list[dict[str, Any]] = [
        {"x": m, "series": "Actual", "value": actual[m]} for m in closed if m in actual
    ]
    for name, vals in (
        ("Working forecast", work),
        ("Best case", best),
        ("Worst case", worst),
    ):
        # each forecast line starts at the last actual month so it reads as a continuation of the actuals
        if last_closed and last_closed in actual:
            series.append(
                {"x": last_closed, "series": name, "value": actual[last_closed]}
            )
        series += [{"x": m, "series": name, "value": v} for m, v in zip(open_m, vals)]
    act = _sum(actual, closed)
    w, b = float(sum(work)), float(sum(base))
    fy_w = None if act is None else act + w
    fy_b = None if act is None else act + b

    def row(
        metric: str, months: list[str], working: float | None, baseline: float | None
    ) -> dict[str, Any]:
        return {
            "metric": metric,
            "working": working,
            "vs_baseline": _minus(working, baseline),
            "vs_le": _minus(working, _sum(ctx["le"], months)),
            "vs_prior_le": _minus(working, _sum(ctx["le_prev"], months)),
            "vs_budget": _minus(working, _sum(ctx["budget"], months)),
        }

    span = lambda ms: f"{_mon(ms[0])}–{_mon(ms[-1])}" if ms else ""  # noqa: E731
    rows = [
        row(f"Actual {span(closed)}", closed, act, act),
        row(f"Model {span(open_m)}", open_m, w, b),
        row("FY Group EBITDA", closed + open_m, fy_w, fy_b),
    ]
    return {
        "driver_values": {
            s: float((drivers or {}).get(s, pre["Baseline"][s]))
            for s in pre["Baseline"]
        },
        "monthly": series,
        "open_forecast": [
            {"month": m, "working": v, "baseline": bb}
            for m, v, bb in zip(open_m, work, base)
        ],
        "rows": rows,
        "totals": {
            "actual_to_date": act,
            "model_open_months": w,
            "fy_working": fy_w,
            "fy_baseline": fy_b,
            "fy_budget": _sum(ctx["budget"], closed + open_m),
            "fy_le": _sum(ctx["le"], closed + open_m),
            "fy_prior_le": _sum(ctx["le_prev"], closed + open_m),
            "fy_best": None if act is None else act + float(sum(best)),
            "fy_worst": None if act is None else act + float(sum(worst)),
            "vs_baseline": _minus(fy_w, fy_b),
            "vs_le": _minus(fy_w, _sum(ctx["le"], closed + open_m)),
            "vs_prior_le": _minus(fy_w, _sum(ctx["le_prev"], closed + open_m)),
            "vs_budget": _minus(fy_w, _sum(ctx["budget"], closed + open_m)),
        },
    }


def _mon(iso: str) -> str:
    return date.fromisoformat(iso[:10]).strftime("%b")


# ----------------------------------------------------------------------------------------------- the planner's check
CHECK_HOW = (
    "Over the months both cover: the formulas' change = the planner's working forecast − its baseline; the model's "
    "change = the driver model with the same driver moves − the same model with every driver at its last value. Each "
    "planner driver the model also has moves by the planner's change (value − latest) from the model's last value; a "
    "driver the model has that the planner does not move stays at its last value. Level: the planner's baseline "
    "(finance's latest estimate or budget) against the model's own forecast with the drivers flat."
)


def model_check(
    model: Any,
    meta: dict[str, Any],
    planner_out: dict[str, Any],
    latest: dict[str, float | None],
    values: dict[str, float],
    adjusted: bool = False,
) -> dict[str, Any]:
    """The Group EBITDA driver model run beside the planner's formulas as a check (owner, 20 Nov 2026: "model as a
    check"): over the months the model forecasts and the planner's path covers, the change the formulas give for the
    driver moves against the change the model gives for the same moves, and the two baselines. The model forecasts the
    whole group's EBITDA only, so the check is offered for EBITDA at the full scope; otherwise it says why not."""
    head = {
        "governed": bool(meta.get("governed")),
        "engine": meta.get("engine"),
        "model_version_id": meta.get("model_version_id"),
        "model_version": meta.get("model_version"),
        "specification": meta.get("specification"),
        "note": meta.get("note"),
        "how": CHECK_HOW,
    }
    if (
        planner_out.get("metric") != "EBITDA"
        or planner_out.get("scope_segments")
        or planner_out.get("scope_regions")
    ):
        return {
            **head,
            "available": False,
            "why": "The driver model forecasts the whole group's EBITDA: choose EBITDA with all segments and all regions.",
        }
    last = date.fromisoformat(str(meta["last_month"])[:10])
    h = int(meta.get("horizon") or 12)
    model_m = [
        date(
            last.year + (last.month - 1 + k) // 12, (last.month - 1 + k) % 12 + 1, 1
        ).isoformat()
        for k in range(1, h + 1)
    ]
    by = {
        s: {
            r["x"]: float(r["value"])
            for r in planner_out.get("chart", [])
            if r["series"] == s
        }
        for s in ("Working forecast", "Baseline")
    }
    months = [
        m
        for m in model_m
        if m in by["Working forecast"]
        and m in by["Baseline"]
        and m > min(by["Baseline"], default=m)
    ]
    if not months:
        return {
            **head,
            "available": False,
            "why": f"The driver model forecasts {_mon(model_m[0])}–{_mon(model_m[-1])}: "
            "outside the planned year.",
        }
    names = list(model.names)
    stats = {s["label"]: s["last"] for s in driver_stats(model)}
    moved = {
        d: v
        for d, v in values.items()
        if latest.get(d) is not None and abs(v - float(latest[d])) > 1e-12
    }
    at = {d: stats[d] + (v - float(latest[d])) for d, v in moved.items() if d in stats}
    work, base = predict_open(model, h, at), predict_open(model, h)
    idx = [model_m.index(m) for m in months]
    f_change = sum(by["Working forecast"][m] - by["Baseline"][m] for m in months)
    m_change = sum(work[i] - base[i] for i in idx)
    f_base, m_base = sum(by["Baseline"][m] for m in months), sum(base[i] for i in idx)
    return {
        **head,
        "available": True,
        "months": [months[0], months[-1]],
        "n_months": len(months),
        "formula_change": f_change,
        "model_change": m_change,
        "change_gap": m_change - f_change,
        "formula_baseline": f_base,
        "model_baseline": m_base,
        "baseline_gap": m_base - f_base,
        "not_in_model": sorted(d for d in moved if d not in stats),
        "held": sorted(n for n in names if n not in moved),
        "adjustments_not_in_model": adjusted,
    }
