"""Model risk checks (risk.py): measured on real backtests, never a pass on missing evidence."""

from __future__ import annotations

import numpy as np
import pandas as pd

from auto_ontology.server.predict import engines, pipeline, risk


def _frame(n: int = 48, drivers: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(3)
    idx = pd.date_range("2021-01-01", periods=n, freq="MS")
    x = 50 + np.cumsum(rng.normal(0, 1, n))
    y = (
        100
        + np.arange(n)
        + 8 * np.sin(np.arange(n) / 12 * 2 * np.pi)
        + (0.8 * x if drivers else 0)
        + rng.normal(0, 1.5, n)
    )
    df = pd.DataFrame(
        {"period": idx, "value": y, "available_at": idx + pd.offsets.MonthEnd(1)}
    )
    if drivers:
        df["drv:Brent price"] = x
        df["drv_at:Brent price"] = idx + pd.offsets.MonthEnd(1)
    return df


def _evidence(engine: str, df: pd.DataFrame, h: int = 6) -> tuple[dict, dict | None]:
    bt = engines.backtest(engine, df, h)
    y, drv, _ = engines.pit_frame(df, pd.Timestamp("2100-01-01"))
    model, _ = engines.fit_predict(engine, y, h, drv)
    ev = {
        "backtest": {k: v for k, v in bt.items() if k != "rows"},
        "backtest_rows": bt["rows"],
        "explanation": engines.explain(engine, model, y),
    }
    return ev, risk.in_sample(engine, model, y)


def _by(checks: list[dict]) -> dict[str, dict]:
    return {c["check"]: c for c in checks}


def test_statistical_model_measures_overfit_and_has_no_driver_dependence() -> None:
    ev, ins = _evidence("auto_ets", _frame())
    assert ins is not None and 0 <= ins["wape"] < 0.2
    c = _by(risk.checks("auto_ets", ev, {}, 6, ins))
    assert (
        c["overfitting"]["status"] in ("pass", "review")
        and c["overfitting"]["value"] is not None
    )
    assert c["origin_stability"]["value"] is not None
    assert (
        c["top1_dependence"]["status"] == "na"
        and c["top2_dependence"]["status"] == "na"
    )
    assert "no exogenous features" in c["top1_dependence"]["detail"]
    assert c["leakage"]["status"] == "pass"


def test_missing_in_sample_is_not_measured_never_pass() -> None:
    ev, _ = _evidence("seasonal_naive", _frame())
    c = _by(risk.checks("seasonal_naive", ev, {}, 6, None))
    assert (
        c["overfitting"]["status"] == "not_measured"
        and c["overfitting"]["value"] is None
    )
    crit = {k["criterion"]: k for k in risk.criteria(list(c.values()))}
    assert crit[risk.CRITERION["overfitting"]]["risk_status"] == "not_measured"


def test_driver_model_reports_family_shares_and_the_limit_decides() -> None:
    df = _frame(drivers=True)
    ev, ins = _evidence("gbm_drivers", df)
    fam = risk.families(ev["explanation"]["features"])
    assert {f["family"] for f in fam} >= {"month of year", "Brent price"}
    assert [f["family"] for f in fam if f["driver"]] == ["Brent price"]
    assert abs(sum(f["share"] for f in fam) - 1) < 1e-9
    strict = _by(
        risk.checks(
            "gbm_drivers",
            ev,
            {
                "max_top1_attribution_share_pct": 10,
                "max_top2_attribution_share_pct": 20,
            },
            6,
            ins,
        )
    )
    assert (
        strict["top1_dependence"]["status"] == "review"
        and strict["top2_dependence"]["status"] == "review"
    )
    loose = _by(
        risk.checks(
            "gbm_drivers",
            ev,
            {
                "max_top1_attribution_share_pct": 100,
                "max_top2_attribution_share_pct": 100,
            },
            6,
            ins,
        )
    )
    assert loose["top1_dependence"]["status"] == "pass"
    assert loose["top2_dependence"]["value"] >= loose["top1_dependence"]["value"]


def test_ablation_rebacktests_without_the_driver() -> None:
    df = _frame(drivers=True)
    abl = risk.ablation(df, 6, "Brent price", 0.05)
    assert abl is not None and abl["engine"] == "gbm_lags" and abl["wape"] is not None
    assert risk.ablation(df, 6, "Not a driver", 0.05) is None


def test_segment_bias_flags_a_biased_quarter_with_support() -> None:
    rows = [
        {
            "step": 1 + i % 3,
            "target": f"2024-{m:02d}-01",
            "actual": 100.0,
            "forecast": 130.0 if m <= 3 else 100.0,
        }
        for i, m in enumerate([1, 2, 3] * 3 + [4, 5, 6, 7, 8, 9, 10, 11, 12] * 2)
    ]
    ev = {
        "backtest": {"rolling": {}, "holdout": {}, "per_origin": [], "gate": []},
        "backtest_rows": rows,
        "explanation": {},
    }
    c = _by(risk.checks("auto_ets", ev, {"max_abs_bias": 0.08}, 3))
    seg = c["segment_bias"]
    assert (
        seg["status"] == "review"
        and "Q1" in seg["detail"]
        and "over-forecast" in seg["detail"]
    )
    assert any(
        s["segment"] == "Q1 target months" and s["n"] == 9 for s in seg["segments"]
    )


def test_a_review_fails_its_acceptance_criterion() -> None:
    ev, ins = _evidence("auto_ets", _frame())
    ev["risk"] = risk.checks("auto_ets", ev, {"max_origin_wape_sd_pp": 0.0}, 6, ins)
    acc = pipeline.acceptance({}, ev, None)
    row = next(
        c
        for c in acc["criteria"]
        if c["criterion"] == risk.CRITERION["origin_stability"]
    )
    assert row["pass"] is False and acc["all_pass"] is False
