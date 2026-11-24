"""Model risk checks (Predictive Admin V3, slice 2): could a candidate be misleading even when its error looks good?

Five checks, each with its measured value, the policy limit, how it was measured and a status:

- overfitting: one-step-ahead WAPE on rolling origins minus the final model's in-sample one-step WAPE, in percentage
  points (same step, same scale, so the gap is the train-to-test deterioration and not the horizon); plus the holdout
  against the rolling error and early against late origins;
- origin stability: the standard deviation of WAPE across rolling origins, in percentage points;
- bias by segment: the signed out-of-sample bias per horizon band and per calendar quarter of the target month, with
  their support; there are no entity or demographic attributes in a single series, so none are inferred;
- top-1 / top-2 dependence: the share of mean absolute attribution held by the largest one and two features; a
  predictive attribution, not a causal one; N/A for a model with no exogenous features; for a driver model, a
  re-backtest without its largest driver (ablation);
- leakage and time availability: the point-in-time gate recorded at every origin.

Statuses: ``pass``, ``review`` (outside the policy), ``not_measured`` (the evidence is missing: never shown as a pass)
and ``na`` (the check does not apply). A ``review`` makes the acceptance criterion of that check fail, so a version that
needs review is only submitted with an administrator's recorded override (governance.override).
"""

from __future__ import annotations

from typing import Any

import numpy as np

# the limits a check reads, with the product defaults (policy.FIELDS) for a specification that predates the policy
LIMITS = {
    "max_abs_bias": 0.08,
    "max_train_to_rolling_wape_gap_pp": 3.0,
    "max_origin_wape_sd_pp": 4.0,
    "max_top1_attribution_share_pct": 55.0,
    "max_top2_attribution_share_pct": 80.0,
}
MIN_SEGMENT_ROWS = 6
# the check whose review fails which acceptance criterion
CRITERION = {
    "overfitting": "Overfitting gap within the policy",
    "origin_stability": "Error stable across rolling origins",
    "segment_bias": "Bias within the policy in every segment",
    "top1_dependence": "Largest feature within the policy share",
    "top2_dependence": "Two largest features within the policy share",
}
DRIVER_SUFFIX = " (change to the target month)"


def _wape(actual: np.ndarray, forecast: np.ndarray) -> float | None:
    ok = ~(np.isnan(actual) | np.isnan(forecast))
    if ok.sum() == 0:
        return None
    return float(
        np.sum(np.abs(forecast[ok] - actual[ok]))
        / max(np.sum(np.abs(actual[ok])), 1e-9)
    )


def in_sample(engine: str, model: Any, y: Any) -> dict[str, Any] | None:
    """The final model's in-sample one-step WAPE, or None when the engine does not expose it (never guessed)."""
    try:
        if engine in ("gbm_lags", "gbm_drivers"):
            v = np.asarray(model.v, dtype=float)
            X, _ = (
                model._xyd(v, model.D, 1)
                if engine == "gbm_drivers"
                else model._xy(v, 1)
            )
            t = np.arange(model.L - 1, len(v) - 1)
            fitted = v[t] * (1 + model.models[0].predict(X))
            w = _wape(v[t + 1], fitted)
            return (
                None
                if w is None
                else {
                    "wape": w,
                    "n": len(t),
                    "basis": "fitted one-step values of the step-1 model",
                }
            )
        mf = model.sf.fitted_[0][0].model_
        res = np.asarray(mf.get("residuals"), dtype=float)
        yy = np.asarray(y, dtype=float)
        if res.size == 0 or len(yy) != len(res):
            return None
        ok = ~np.isnan(res)
        if ok.sum() == 0:
            return None
        return {
            "wape": float(np.sum(np.abs(res[ok])) / max(np.sum(np.abs(yy[ok])), 1e-9)),
            "n": int(ok.sum()),
            "basis": "one-step residuals of the fitted model",
        }
    except Exception:  # noqa: BLE001 — an engine without fitted values: the check says Not measured
        return None


def families(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each feature's share of the mean absolute attribution, largest first. A driver's feature is named by the driver
    and marked `driver`; the series' own lagged changes and the month count each on their own (grouping the lags would
    make the series' own history dominate every driver model and hide what the check is for)."""
    rows = []
    for f in features:
        name = str(f.get("feature", ""))
        driver = name.endswith(DRIVER_SUFFIX)
        rows.append(
            {
                "family": name.removesuffix(DRIVER_SUFFIX),
                "driver": driver,
                "imp": abs(float(f.get("importance") or 0.0)),
            }
        )
    total = sum(r["imp"] for r in rows)
    if total <= 0:
        return []
    return sorted(
        (
            {"family": r["family"], "driver": r["driver"], "share": r["imp"] / total}
            for r in rows
        ),
        key=lambda r: -r["share"],
    )


def ablation(
    df: Any, h: int, driver: str, base_wape: float | None, clock: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Re-run the rolling backtest without one driver (its value and availability columns): how much the error moves
    when the model cannot lean on it. The lag model stands in when no driver is left."""
    from . import engines

    drop = [c for c in (f"drv:{driver}", f"drv_at:{driver}") if c in df.columns]
    if not drop:
        return None
    rest = df.drop(columns=drop)
    engine = (
        "gbm_drivers" if any(c.startswith("drv:") for c in rest.columns) else "gbm_lags"
    )
    try:
        bt = engines.backtest(engine, rest, h, clock=clock)
    except Exception:  # noqa: BLE001 — the ablation is evidence, never a reason for the run to fail
        return None
    w = (bt.get("rolling") or {}).get("wape")
    return {
        "driver": driver,
        "engine": engine,
        "wape": w,
        "base_wape": base_wape,
        "change_pp": None if w is None or base_wape is None else (w - base_wape) * 100,
    }


def _bias(rows: list[dict[str, Any]]) -> float | None:
    if not rows:
        return None
    a = np.array([r["actual"] for r in rows], dtype=float)
    f = np.array([r["forecast"] for r in rows], dtype=float)
    return float(np.sum(f - a) / max(np.sum(np.abs(a)), 1e-9))


def segments(rows: list[dict[str, Any]], h: int) -> list[dict[str, Any]]:
    """Signed bias per horizon band and per calendar quarter of the target month, with the rows behind each."""
    bands = [(1, 3), (4, 6), (7, 12), (13, 24), (25, 60)]
    out = []
    for lo, hi in bands:
        if lo > h:
            break
        sel = [r for r in rows if lo <= int(r["step"]) <= hi]
        if sel:
            out.append(
                {
                    "segment": f"{lo}–{min(hi, h)} months ahead"
                    if lo != min(hi, h)
                    else f"{lo} month ahead",
                    "kind": "horizon",
                    "n": len(sel),
                    "bias": _bias(sel),
                }
            )
    for q in (1, 2, 3, 4):
        sel = [r for r in rows if (int(str(r["target"])[5:7]) - 1) // 3 + 1 == q]
        if sel:
            out.append(
                {
                    "segment": f"Q{q} target months",
                    "kind": "season",
                    "n": len(sel),
                    "bias": _bias(sel),
                }
            )
    return out


def _status(value: float | None, limit: float) -> str:
    if value is None:
        return "not_measured"
    return "pass" if value <= limit + 1e-12 else "review"


def checks(
    engine: str,
    ev: dict[str, Any],
    limits: dict[str, Any],
    h: int,
    insample: dict[str, Any] | None = None,
    ablation: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The five checks for one version from its stored evidence; `insample` and `ablation` come from the training run."""
    lim = {k: float(limits.get(k, d)) for k, d in LIMITS.items()}
    bt = ev.get("backtest") or {}
    rolling, holdout = bt.get("rolling") or {}, bt.get("holdout") or {}
    per_origin = [p for p in bt.get("per_origin") or [] if p.get("wape") is not None]
    rows = ev.get("backtest_rows") or []
    out: list[dict[str, Any]] = []

    # 1. overfitting
    step1 = (bt.get("by_step_wape") or {}).get(
        "1", (bt.get("by_step_wape") or {}).get(1)
    )
    gap = (
        None
        if insample is None or step1 is None
        else (float(step1) - float(insample["wape"])) * 100
    )
    notes = []
    if insample is not None and step1 is not None:
        notes.append(
            f"In-sample one-step WAPE {insample['wape']:.1%}, rolling one-step WAPE {float(step1):.1%}."
        )
    if rolling.get("wape") is not None and holdout.get("wape") is not None:
        notes.append(
            f"Holdout WAPE {holdout['wape']:.1%} against rolling {rolling['wape']:.1%}."
        )
    if len(per_origin) >= 4:
        half = len(per_origin) // 2
        early = float(np.mean([p["wape"] for p in per_origin[:half]]))
        late = float(np.mean([p["wape"] for p in per_origin[half:]]))
        notes.append(f"Early origins {early:.1%}, late origins {late:.1%}.")
    out.append(
        {
            "check": "overfitting",
            "label": "Overfitting gap",
            "value": gap,
            "unit": "pp",
            "limit": lim["max_train_to_rolling_wape_gap_pp"],
            "status": _status(gap, lim["max_train_to_rolling_wape_gap_pp"]),
            "basis": "Rolling one-step WAPE minus the final model's in-sample one-step WAPE.",
            "detail": " ".join(notes)
            if insample is not None
            else (
                "This engine does not expose in-sample fitted values, so the gap is not measured. "
                + " ".join(notes)
            ).strip(),
        }
    )

    # 2. origin stability
    sd = bt.get("stability_wape_sd")
    sd_pp = None if sd is None else float(sd) * 100
    out.append(
        {
            "check": "origin_stability",
            "label": "Origin stability",
            "value": sd_pp,
            "unit": "pp",
            "limit": lim["max_origin_wape_sd_pp"],
            "status": _status(sd_pp, lim["max_origin_wape_sd_pp"]),
            "basis": "Standard deviation of WAPE across the rolling origins.",
            "detail": (
                f"Measured over {len(per_origin)} origins: WAPE from {min(p['wape'] for p in per_origin):.1%} "
                f"to {max(p['wape'] for p in per_origin):.1%}."
            )
            if len(per_origin) > 1
            else "Fewer than two rolling origins: stability is not measured.",
        }
    )

    # 3. bias by segment
    segs = segments(rows, h)
    supported = [
        s for s in segs if s["n"] >= MIN_SEGMENT_ROWS and s["bias"] is not None
    ]
    worst = max(supported, key=lambda s: abs(s["bias"]), default=None)
    worst_v = None if worst is None else abs(worst["bias"])
    out.append(
        {
            "check": "segment_bias",
            "label": "Bias by segment",
            "value": worst_v,
            "unit": "share",
            "limit": lim["max_abs_bias"],
            "status": _status(worst_v, lim["max_abs_bias"]),
            "basis": f"Signed out-of-sample bias per horizon band and calendar quarter; segments with fewer than "
            f"{MIN_SEGMENT_ROWS} forecasts are listed but not judged.",
            "detail": (
                f"Largest: {worst['segment']}, {'over' if worst['bias'] > 0 else 'under'}-forecast by "
                f"{abs(worst['bias']):.1%} over {worst['n']} forecasts."
            )
            if worst
            else "Too few forecasts per segment to judge.",
            "segments": segs,
        }
    )

    # 4. top-1 / top-2 dependence
    fam = families((ev.get("explanation") or {}).get("features") or [])
    exogenous = [f for f in fam if f["driver"]]
    common = {
        "unit": "%",
        "basis": "Share of the mean absolute attribution (SHAP) per feature. It shows what the "
        "model leans on, not what causes the outcome.",
    }
    if not exogenous:
        why = (
            "N/A — no exogenous features: a statistical model explains itself by its level, trend and season."
            if engine not in ("gbm_lags", "gbm_drivers")
            else "N/A — no exogenous features: the model uses only the series' own history and the month."
        )
        for key, label, lk in (
            ("top1_dependence", "Top-1 dependence", "max_top1_attribution_share_pct"),
            ("top2_dependence", "Top-2 dependence", "max_top2_attribution_share_pct"),
        ):
            out.append(
                {
                    "check": key,
                    "label": label,
                    "value": None,
                    "limit": lim[lk],
                    "status": "na",
                    "detail": why,
                    "families": fam,
                    **common,
                }
            )
    else:
        t1 = fam[0]["share"] * 100
        t2 = sum(f["share"] for f in fam[:2]) * 100
        abl = ""
        if (
            ablation
            and ablation.get("wape") is not None
            and ablation.get("base_wape") is not None
        ):
            abl = (
                f" Re-tested without its largest driver ({ablation['driver']}): rolling WAPE {ablation['wape']:.1%}, "
                f"against {ablation['base_wape']:.1%} with it."
            )
        out.append(
            {
                "check": "top1_dependence",
                "label": "Top-1 dependence",
                "value": t1,
                "limit": lim["max_top1_attribution_share_pct"],
                "status": _status(t1, lim["max_top1_attribution_share_pct"]),
                "detail": f"{fam[0]['family'][0].upper() + fam[0]['family'][1:]} holds {t1:.0f}% of the attribution."
                + abl,
                "families": fam,
                **({"ablation": ablation} if ablation else {}),
                **common,
            }
        )
        names = " and ".join(f["family"] for f in fam[:2])
        out.append(
            {
                "check": "top2_dependence",
                "label": "Top-2 dependence",
                "value": t2,
                "limit": lim["max_top2_attribution_share_pct"],
                "status": _status(t2, lim["max_top2_attribution_share_pct"]),
                "detail": f"{names[0].upper() + names[1:]} together hold {t2:.0f}%.",
                "families": fam,
                **common,
            }
        )

    # 5. leakage and time availability
    gate = bt.get("gate") or []
    late = sum(len(g.get("excluded_late_periods") or []) for g in gate)
    masked = sum(int(g.get("driver_values_not_yet_known") or 0) for g in gate)
    out.append(
        {
            "check": "leakage",
            "label": "Leakage & time availability",
            "value": len(gate) or None,
            "unit": "origins",
            "limit": None,
            "status": "pass" if gate else "not_measured",
            "basis": "At every origin the model only sees the periods and driver values known at that date.",
            "detail": (
                f"Point-in-time gate applied at {len(gate)} origins; {late} late period(s) excluded and "
                f"{masked} driver value(s) not yet known held back."
            )
            if gate
            else "No point-in-time record is stored for this version.",
        }
    )
    return out


def criterion_met(c: dict[str, Any], tier: int) -> bool:
    """Whether an acceptance criterion counts as met (PF-P1-03, M4 FF-PF-04): from tier 2 (production) a risk check that
    could not be measured does not count — it needs the evidence or a named override with a reason. N/A may pass."""
    return bool(c.get("pass")) and not (tier >= 2 and c.get("risk_status") == "not_measured")


def criteria(risk: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The acceptance criteria the risk checks add: one per check with a policy limit; a review fails it. ``pass`` is
    the measurement's own outcome and ``risk_status`` keeps not measured / N/A apart: ``criterion_met`` applies the tier."""
    out = []
    for c in risk:
        if c["check"] not in CRITERION:
            continue
        out.append(
            {
                "criterion": CRITERION[c["check"]],
                "required": c["limit"],
                "observed": c["value"],
                "pass": c["status"] != "review",
                "risk_status": c["status"],
            }
        )
    return out
