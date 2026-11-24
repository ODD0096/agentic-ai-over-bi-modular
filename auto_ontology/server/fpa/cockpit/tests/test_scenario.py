"""Scenario Planning arithmetic without a database: a driver model fitted by the existing engine on a synthetic
series, then the baseline and the what-if as the scenario endpoint computes them."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from auto_ontology.server.fpa.cockpit import forecasting, scenario
from auto_ontology.server.predict import engines

H = 2


@pytest.fixture(scope="module")
def model():  # noqa: ANN201
    rng = np.random.default_rng(3)
    idx = pd.date_range("2024-01-01", "2026-10-01", freq="MS")
    brent = 80 + np.cumsum(rng.normal(0, 2, len(idx)))
    gas = 3 + rng.normal(0, 0.3, len(idx))
    y = pd.Series(1000 + 6 * brent + 40 * gas + rng.normal(0, 5, len(idx)), index=idx)
    drivers = pd.DataFrame({"drv:Brent": brent, "drv:Gas price": gas})
    m, _ = engines.fit_predict("gbm_drivers", y, H, drivers)
    return m


@pytest.fixture()
def ctx() -> dict:
    closed = [f"2026-{m:02d}-01" for m in range(1, 11)]
    actual = {m: 1500.0 + i for i, m in enumerate(closed)}
    plan = {m: 1490.0 for m in [*closed, "2026-11-01", "2026-12-01"]}
    return {
        "year": 2026,
        "closed_months": closed,
        "open_months": ["2026-11-01", "2026-12-01"],
        "actual": actual,
        "budget": plan,
        "le": {k: v + 5 for k, v in plan.items()},
        "le_prev": {k: v - 5 for k, v in plan.items()},
        "versions": {},
    }


def test_baseline_fy_is_actual_plus_model(model, ctx) -> None:  # noqa: ANN001
    out = scenario.evaluate(model, ctx)
    act = sum(ctx["actual"].values())
    model_open = sum(scenario.predict_open(model, H))
    t = out["totals"]
    assert t["actual_to_date"] == pytest.approx(act)
    assert t["model_open_months"] == pytest.approx(model_open)
    assert t["fy_working"] == pytest.approx(act + model_open)
    assert t["fy_baseline"] == pytest.approx(t["fy_working"])
    assert t["vs_budget"] == pytest.approx(t["fy_working"] - 1490.0 * 12)
    assert t["vs_prior_le"] == pytest.approx(t["fy_working"] - 1485.0 * 12)
    assert out["rows"][-1]["working"] == pytest.approx(t["fy_working"])


def test_unchanged_drivers_equal_baseline(model, ctx) -> None:  # noqa: ANN001
    base = scenario.evaluate(model, ctx)
    last = {s["label"]: s["last"] for s in scenario.driver_stats(model)}
    same = scenario.evaluate(model, ctx, last)
    assert same["totals"]["fy_working"] == pytest.approx(base["totals"]["fy_working"])
    assert same["totals"]["vs_baseline"] == pytest.approx(0.0)
    assert [r["working"] for r in same["rows"]] == pytest.approx(
        [r["working"] for r in base["rows"]]
    )


def test_baseline_with_flat_drivers_is_the_models_own_step_forecast(model) -> None:  # noqa: ANN001
    # drivers held at their last value add no driver change: the step models see zero driver features
    v, t = model.v, len(model.v) - 1
    lags = [(v[t - i] / v[t]) - 1 for i in range(1, model.L)] + [model._moy(t)]  # noqa: SLF001
    x = np.array([lags + [0.0] * len(model.names)])
    want = [v[t] * (1 + float(model._step_model(k).predict(x)[0])) for k in (1, 2)]  # noqa: SLF001
    assert scenario.predict_open(model, H) == pytest.approx(want)


def test_moving_a_driver_changes_the_open_months_only(model, ctx) -> None:  # noqa: ANN001
    s = next(s for s in scenario.driver_stats(model) if s["label"] == "Brent")
    out = scenario.evaluate(model, ctx, {"Brent": s["min"]})
    assert out["rows"][0]["vs_baseline"] == pytest.approx(0.0)  # actuals do not move
    assert out["totals"]["vs_baseline"] == pytest.approx(out["rows"][1]["vs_baseline"])


def test_price_cases_are_actual_plus_model_at_each_brent(model) -> None:  # noqa: ANN001
    cases = forecasting.price_cases(model, 15000.0, H)
    assert [c["case_label"] for c in cases] == [
        "Low · P10",
        "Base · latest",
        "High · P90",
    ]
    base = next(c for c in cases if c["case_label"] == "Base · latest")
    assert base["vs_base_usd_m"] == pytest.approx(0.0)
    assert base["ebitda_fy_usd_m"] == pytest.approx(
        15000.0 + sum(scenario.predict_open(model, H))
    )


def test_presets_are_the_extreme_p10_last_p90_combinations(model, ctx) -> None:  # noqa: ANN001
    pre = scenario.presets(model, H)
    stats = {s["label"]: s for s in scenario.driver_stats(model)}
    for case in ("Best case", "Worst case"):
        assert all(
            v in (stats[k]["p10"], stats[k]["last"], stats[k]["p90"])
            for k, v in pre[case].items()
        )
    assert pre["Baseline"] == {k: s["last"] for k, s in stats.items()}
    t = scenario.evaluate(model, ctx)["totals"]
    assert t["fy_best"] >= t["fy_baseline"] >= t["fy_worst"]


def test_promotion_rule() -> None:
    res = {
        "gbm_drivers": {"rolling": {"wape": 0.05}},
        "naive": {"rolling": {"wape": 0.01}},
        "gbm_lags": {"rolling": {"wape": 0.02}},
        "auto_arima": {"rolling": {"wape": 0.03}},
    }
    assert (
        forecasting.promoted_engine({"prediction": "Group EBITDA", "drivers": [1]}, res)
        == "gbm_drivers"
    )
    assert (
        forecasting.promoted_engine(
            {"prediction": "Upstream production", "drivers": [1]}, res
        )
        == "gbm_lags"
    )
    assert (
        forecasting.promoted_engine(
            {"prediction": "Refining & Marketing EBITDA", "drivers": [1]}, res
        )
        == "auto_arima"
    )
    assert (
        forecasting.promoted_engine({"prediction": "Other", "drivers": []}, res)
        == "naive"
    )


def test_a_what_if_runs_on_the_deployed_driver_model(
    model, tmp_path, monkeypatch
) -> None:  # noqa: ANN001
    """With an approved, deployed Group EBITDA driver model, the what-if loads its official run's artifact and says so."""
    from datetime import date, datetime, timezone

    from auto_ontology.server.fpa.cockpit import router

    path = tmp_path / "run-7.pkl"
    engines.save(model, str(path))
    mv = {
        "id": 42,
        "version_label": "v1.1",
        "engine": "gbm_drivers",
        "name": "Group EBITDA with drivers",
        "metrics": {"rolling": {"wape": 0.02, "n": 36}},
        "artifact_path": None,
        "model_artifact": str(path),
        "run_id": 7,
        "prediction_as_of": date(2026, 10, 1),
        "run_at": datetime(2026, 11, 20, tzinfo=timezone.utc),
        "last_period": date(2026, 9, 1),
        "created_at": datetime(2026, 11, 19, tzinfo=timezone.utc),
        "config": {
            "horizon_months": 12,
            "drivers": [
                {
                    "label": "Brent",
                    "table": "fpa_series.market_driver_monthly",
                    "measure_column": "brent_usd_bbl",
                }
            ],
        },
    }
    monkeypatch.setattr(router, "governed_version", lambda _t: mv)
    router._cache.clear()  # noqa: SLF001
    loaded, meta = router._model("t-test")  # noqa: SLF001
    assert (
        meta["governed"] is True
        and meta["model_version_id"] == 42
        and meta["official_run_id"] == 7
    )
    assert meta["last_month"] == "2026-10-01" and meta["backtest"][
        "wape_pct"
    ] == pytest.approx(2.0)
    assert meta["drivers"][0]["unit"] == forecasting.unit_of("brent_usd_bbl")
    assert scenario.predict_open(loaded, H) == pytest.approx(
        scenario.predict_open(model, H)
    )


def test_without_a_deployed_driver_model_the_demo_model_is_labelled(
    model, tmp_path, monkeypatch
) -> None:  # noqa: ANN001
    import json

    from auto_ontology.server.fpa.cockpit import router

    path = tmp_path / "demo.pkl"
    engines.save(model, str(path))
    path.with_suffix(".json").write_text(
        json.dumps(
            {
                "prediction": "Group EBITDA",
                "engine": "gbm_drivers",
                "run_at": "2026-11-20T06:30:00+00:00",
                "last_month": "2026-10-01",
                "note": "demo",
            }
        )
    )
    monkeypatch.setattr(router, "governed_version", lambda _t: None)
    monkeypatch.setattr(forecasting, "artifact_path", lambda _t: path)
    monkeypatch.setattr(forecasting, "meta_path", lambda _t: path.with_suffix(".json"))
    router._cache.clear()  # noqa: SLF001
    _, meta = router._model("t-test")  # noqa: SLF001
    assert meta["governed"] is False and meta["note"] == router.DEMO_NOTE


def _planner_out(months: list[str], delta: float, metric: str = "EBITDA") -> dict:
    chart = [
        {"x": "2026-10-01", "series": s, "value": 1500.0}
        for s in ("Working forecast", "Baseline")
    ]
    for m in months:
        chart += [
            {"x": m, "series": "Baseline", "value": 1500.0},
            {"x": m, "series": "Working forecast", "value": 1500.0 + delta},
        ]
    return {"metric": metric, "scope_segments": [], "scope_regions": [], "chart": chart}


def test_the_model_check_compares_the_same_driver_moves_over_the_same_months(
    model,
) -> None:  # noqa: ANN001
    meta = {
        "last_month": "2026-10-01",
        "horizon": H,
        "engine": "gbm_drivers",
        "governed": True,
    }
    last = {s["label"]: s["last"] for s in scenario.driver_stats(model)}
    planner_latest = {"Brent": 80.0, "Rig services index": 100.0}
    out = scenario.model_check(
        model,
        meta,
        _planner_out(["2026-11-01", "2026-12-01", "2027-01-01"], 10.0),
        planner_latest,
        {"Brent": 90.0, "Rig services index": 110.0},
    )
    assert (
        out["available"]
        and out["months"] == ["2026-11-01", "2026-12-01"]
        and out["n_months"] == 2
    )
    assert out["formula_change"] == pytest.approx(20.0)
    moved = scenario.predict_open(model, H, {"Brent": last["Brent"] + 10.0})
    flat = scenario.predict_open(model, H)
    assert out["model_change"] == pytest.approx(sum(moved) - sum(flat))
    assert out["model_baseline"] == pytest.approx(sum(flat)) and out[
        "formula_baseline"
    ] == pytest.approx(3000.0)
    assert out["not_in_model"] == ["Rig services index"] and out["held"] == [
        "Gas price"
    ]


def test_the_model_check_is_offered_for_group_ebitda_only(model) -> None:  # noqa: ANN001
    meta = {"last_month": "2026-10-01", "horizon": H}
    out = scenario.model_check(
        model, meta, _planner_out(["2026-11-01"], 0.0, "Net revenue"), {}, {}
    )
    assert out["available"] is False and "whole group" in out["why"]
    late = scenario.model_check(model, meta, _planner_out(["2028-01-01"], 0.0), {}, {})
    assert late["available"] is False and "outside" in late["why"]
