"""Forecast explanations: the attribution of every forecast month adds up exactly to the forecast (no database)."""

import numpy as np
import pandas as pd

from auto_ontology.server.predict import engines, explain


def _series(n: int = 48) -> tuple[pd.Series, pd.DataFrame]:
    rng = np.random.default_rng(7)
    idx = pd.date_range("2022-01-01", periods=n, freq="MS")
    temp = 25 + 8 * np.sin(np.arange(n) / 12 * 2 * np.pi) + rng.normal(0, 0.5, n)
    y = 1000 + 12 * temp + np.arange(n) * 3 + rng.normal(0, 5, n)
    return pd.Series(y, index=idx), pd.DataFrame({"drv:Outside temperature": temp})


def test_shap_of_each_step_model_adds_up_to_the_forecast():
    import shap

    y, drv = _series()
    model, fc = engines.fit_predict("gbm_drivers", y, 6, drv)
    last = float(y.iloc[-1])
    for k in range(1, 7):
        x = model.features_for(k)
        ex = shap.TreeExplainer(model.models[min(k, len(model.models)) - 1])
        sv = np.asarray(ex.shap_values(x))[0]
        baseline = last * (1 + float(np.ravel(ex.expected_value)[0]))
        total = baseline + float(np.sum(sv)) * last
        assert abs(total - float(fc["mean"].iloc[k - 1])) <= explain.TOL * max(1.0, abs(total))


def test_business_drivers_are_named_apart_from_the_series_own_history():
    y, drv = _series()
    model, _ = engines.fit_predict("gbm_drivers", y, 3, drv)
    names = [n.replace(" (change to the target month)", "") for n in model.feature_names()]
    assert "Outside temperature" in names and "Outside temperature" in model.names
    assert all(n not in model.names for n in names if n.startswith("change vs") or n == "month of year")


def test_month_ends_line_up_with_stored_target_dates():
    assert str(explain._me(pd.Timestamp("2026-11-01")).date()) == "2026-11-30"
