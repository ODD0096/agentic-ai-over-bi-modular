"""FF-PF-08 (PF-P1-01): a driver model trains on the future driver values it could have projected at each origin."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from auto_ontology.server.predict import engines


def _data(n: int = 48) -> tuple[pd.Series, pd.DataFrame]:
    idx = pd.date_range("2022-01-01", periods=n, freq="MS")
    season = np.sin(2 * np.pi * np.arange(n) / 12)
    drv = 50 + 8 * season + np.arange(n) * 0.1
    y = 100 + 3 * season + np.arange(n) * 0.2
    return pd.Series(y, index=idx), pd.DataFrame({"drv:price": drv})


def test_a_later_driver_shock_never_changes_a_training_feature() -> None:
    y, d = _data()
    m = engines.GbmDrivers().fit(y, 3, drivers=d)
    shocked = m.D.copy()
    shocked[31:] += 500
    X, _ = m._xyd(m.v, m.D, 3)
    Xs, _ = m._xyd(m.v, shocked, 3)
    last_unshocked = 30 - (m.L - 1)  # the sample whose origin is month 30 knows nothing of month 31
    assert np.array_equal(X[: last_unshocked + 1], Xs[: last_unshocked + 1])


def test_training_and_live_build_the_same_features() -> None:
    y, d = _data()
    m = engines.GbmDrivers().fit(y, 6, drivers=d)
    t = 40
    for k in (1, 6):
        X, _ = m._xyd(m.v, m.D, k)
        live = copy.copy(m)
        live.v, live.D = m.v[: t + 1], m.D[: t + 1]
        live.proj = [m._projection(live.D[:, j]) for j in range(live.D.shape[1])]
        assert np.allclose(X[t - (m.L - 1)], live.features_for(k)[0])


def test_a_version_trained_before_keeps_its_features_through_a_refit() -> None:
    y, d = _data()
    old = engines.GbmDrivers().fit(y.iloc[:-1], 3, drivers=d.iloc[:-1], feature_mode="realized")
    del old.feature_mode  # as in a pickle from before this change
    assert "driver_features" not in engines.model_form("gbm_drivers", old)
    again = engines.refit("gbm_drivers", y, 3, old, drivers=d)
    assert again.feature_mode == "realized"
    assert "driver_features" not in engines.model_form("gbm_drivers", again)


def test_a_new_version_records_how_its_driver_features_are_built() -> None:
    y, d = _data()
    m, _ = engines.fit_predict("gbm_drivers", y, 3, d)
    form = engines.model_form("gbm_drivers", m)
    assert form["driver_features"] == "projected"
    assert engines.model_form("gbm_drivers", engines.refit("gbm_drivers", y, 3, m, drivers=d))["driver_features"] == "projected"


def test_a_driver_published_after_the_origin_is_not_used_at_that_origin() -> None:
    y, d = _data()
    n = len(y)
    origin = list(range(n))
    late = [[i + 2] for i in range(n)]  # each driver value becomes known two months after its period
    d.attrs["availability"] = {"origin": origin, "drivers": late}
    m = engines.GbmDrivers().fit(y, 3, drivers=d)
    changed = m.D.copy()
    changed[39:41] += 500  # months 39 and 40 are not yet known at origin 40
    X, _ = m._xyd(m.v, m.D, 1)
    Xc, _ = m._xyd(m.v, changed, 1)
    i = 40 - (m.L - 1)
    assert np.array_equal(X[i], Xc[i])
    assert m._known_at(m.D, 40)[-1, 0] == m.D[38, 0]  # the last value known then, as the live forecast does


def test_pit_frame_carries_the_publication_dates_into_the_model() -> None:
    idx = pd.date_range("2022-01-01", periods=30, freq="MS")
    frame = pd.DataFrame({"period": idx, "value": np.arange(30.0) + 50, "available_at": idx + pd.Timedelta(days=35),
                          "drv:p": np.arange(30.0), "drv_at:p": idx + pd.Timedelta(days=95)})
    _, drv, _ = engines.pit_frame(frame, idx[-1] + pd.Timedelta(days=200))
    m = engines.GbmDrivers().fit(pd.Series(frame["value"].to_numpy(), index=idx), 2, drivers=drv)
    assert m._known_at(m.D, 20)[-1, 0] == 18.0
    assert m.feature_evidence()["availability"] == "known at each origin"
