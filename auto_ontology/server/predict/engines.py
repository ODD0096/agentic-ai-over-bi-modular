"""Forecast engines, rolling-origin backtests, intervals, robustness and explanations.

Model router for a monthly series: always the baselines (Naive and, with two seasons of history, Seasonal Naive), then
the candidates that fit the history: AutoETS, AutoARIMA, AutoTheta (StatsForecast) and a lag-feature gradient boosting
model (scikit-learn, direct multi-step, conformal intervals from its own backtest errors), and AutoGluon TimeSeries
(AutoML) when the AutoML worker is reachable (AUTOML_URL; workers/automl, ADR-0002), else listed as unavailable.

Backtests: several origins (never one random split); at each origin a model only sees the periods known at that
origin (point-in-time gate); the last horizon is a holdout used once, after selection. Metrics: MAE, WAPE, bias and the
coverage of the 80% and 95% intervals.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import pickle
import warnings
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)
warnings.filterwarnings("ignore")

LEVELS = (80, 95)


@dataclass
class EngineInfo:
    id: str
    name: str
    family: str
    baseline: bool
    available: bool
    note: str = ""


def engine_catalog(n_periods: int, drivers: int = 0) -> list[EngineInfo]:
    seasonal = n_periods >= 26
    extra = ([EngineInfo("gbm_drivers", "Gradient boosting with drivers (scikit-learn)", "machine learning", False, n_periods >= 18,
                         "" if n_periods >= 18 else "Needs at least 18 periods.")] if drivers else [])
    return extra + [
        EngineInfo("naive", "Naive (last value)", "baseline", True, True),
        EngineInfo("seasonal_naive", "Seasonal naive (same month last year)", "baseline", True, seasonal,
                   "" if seasonal else "Needs two full years of history."),
        EngineInfo("auto_ets", "AutoETS (StatsForecast)", "statistical", False, True),
        EngineInfo("auto_arima", "AutoARIMA (StatsForecast)", "statistical", False, n_periods >= 14,
                   "" if n_periods >= 14 else "Needs at least 14 periods."),
        EngineInfo("auto_theta", "AutoTheta (StatsForecast)", "statistical", False, True),
        EngineInfo("gbm_lags", "Lag-feature gradient boosting (scikit-learn)", "machine learning", False, n_periods >= 18,
                   "" if n_periods >= 18 else "Needs at least 18 periods."),
        _autogluon_info(n_periods),
    ]


def _autogluon_info(n: int) -> EngineInfo:
    ok, note = automl_available()
    if ok and n < 24:
        ok, note = False, "Needs at least 24 periods."
    return EngineInfo("autogluon", "AutoGluon TimeSeries (AutoML)", "AutoML", False, ok, note)


# ----------------------------------------------------------------------------------------------- AutoML (AutoGluon)

_automl_health: dict[str, Any] = {}


def automl_available() -> tuple[bool, str]:
    """Whether the AutoML worker answers (checked at most once a minute)."""
    import os
    import time

    url = os.environ.get("AUTOML_URL", "").rstrip("/")
    if not url:
        return False, "The AutoML worker is not configured in this deployment (AUTOML_URL)."
    if _automl_health.get("url") == url and time.monotonic() - _automl_health.get("at", 0) < 60:
        return _automl_health["ok"], _automl_health["note"]
    import httpx

    info: dict[str, Any] = {}
    try:
        r = httpx.get(f"{url}/health", timeout=2)
        ok = r.status_code == 200
        note = "" if ok else "The AutoML worker does not answer."
        try:
            info = r.json() if ok else {}
        except ValueError:
            info = {}
    except httpx.HTTPError:
        ok, note = False, "The AutoML worker does not answer."
    _automl_health.update(url=url, at=time.monotonic(), ok=ok, note=note, info=info)
    return ok, note


AUTOML_MIN_PERIODS = 24
# the pre-test fits AutoGluon at this many rolling origins (and the holdout): each fit is bounded by the worker's time
# limit, so a scan never runs unbounded AutoML
AUTOML_PRETEST_ORIGINS = 2


def automl_state(n_periods: int | None = None, switch: bool | None = None) -> dict[str, Any]:
    """AutoGluon's state, in order of what stops it: not configured, worker not reachable, switched off (for the
    pre-test), too little history, else ready — with the version and the models the worker reports."""
    import os

    ok, note = automl_available()
    info = _automl_health.get("info") or {}
    base = {"version": info.get("autogluon"), "models": info.get("models") or [], "time_limit_s": info.get("time_limit_s"),
            "min_periods": AUTOML_MIN_PERIODS, "pretest_origins": AUTOML_PRETEST_ORIGINS}
    if not os.environ.get("AUTOML_URL"):
        return {**base, "state": "not_configured", "detail": note}
    if not ok:
        return {**base, "state": "unreachable", "detail": note}
    if switch is False:
        return {**base, "state": "off", "detail": "AutoML in the pre-test is switched off for your organisation."}
    if n_periods is not None and n_periods < AUTOML_MIN_PERIODS:
        return {**base, "state": "too_short",
                "detail": f"{n_periods} months of history; AutoGluon needs at least {AUTOML_MIN_PERIODS}."}
    return {**base, "state": "ready", "detail": "The AutoML worker answers."}


class AutoGluonEngine:
    """AutoGluon TimeSeries, run by the AutoML worker. Only the series' dates and values leave this service. The worker
    fits for one horizon; the forecast and the model form are kept on the object (it pickles as plain data)."""

    def __init__(self) -> None:
        self.h = 0
        self.fc: pd.DataFrame | None = None
        self.spec: dict[str, Any] = {"engine": "autogluon"}
        self.form = ""
        self.leaderboard: list[dict[str, Any]] = []

    def fit(self, y: pd.Series, h: int, pin: dict[str, Any] | None = None) -> "AutoGluonEngine":
        import os

        import httpx

        idx = check_monthly(y.index)
        body: dict[str, Any] = {"dates": [d.date().isoformat() for d in idx], "values": y.to_numpy(dtype=float).tolist(), "h": h}
        if pin:
            body["models"] = list(pin.get("models") or [])
        url = os.environ.get("AUTOML_URL", "").rstrip("/")
        if not url:
            raise ValueError("The AutoML worker is not configured in this deployment (AUTOML_URL).")
        r = httpx.post(f"{url}/fit_predict", json=body, timeout=float(os.environ.get("AUTOML_TIMEOUT", "600")))
        if r.status_code != 200:
            raise ValueError(f"The AutoML worker refused the fit ({r.status_code}): {r.text[:200]}")
        out = r.json()
        res = pd.DataFrame({"mean": out["mean"]}, index=pd.to_datetime(out["dates"]))
        for lv in LEVELS:
            res[f"lo{lv}"], res[f"hi{lv}"] = out[f"lo{lv}"], out[f"hi{lv}"]
        self.h, self.fc, self.spec = h, res, dict(out["form"])
        self.leaderboard = out.get("leaderboard", [])
        self.form = f"AutoGluon: {self.spec.get('best_model')} of {', '.join(self.spec.get('models') or [])}"
        return self

    def predict(self, h: int) -> pd.DataFrame:
        if self.fc is None or h > self.h:
            raise ValueError(f"The AutoGluon model was fitted for {self.h} month(s) ahead, not {h}.")
        return self.fc.iloc[:h].copy()


def _season(n: int) -> int:
    return 12 if n >= 26 else 1


def check_monthly(index: Any) -> pd.DatetimeIndex:
    """The index as month starts, refused unless every month between the first and the last is there exactly once: a row
    position is read as a calendar month everywhere below (dataset.calendar fills or refuses gaps first)."""
    idx = pd.DatetimeIndex(pd.to_datetime(index))
    if len(idx) == 0:
        return idx
    if not (idx == idx.to_period("M").to_timestamp()).all():
        idx = idx.to_period("M").to_timestamp()
    full = pd.date_range(idx.min(), idx.max(), freq="MS")
    if len(idx) != len(full) or not (idx == full).all():
        missing = sorted(set(full) - set(idx))
        raise ValueError(f"The series is not a consecutive monthly calendar ({len(missing)} missing month(s)"
                         + (f", first {missing[0].date().isoformat()}" if missing else ", duplicate or unordered months") + ").")
    return idx


class RefitRefused(ValueError):
    """An official refit whose model form changed from the approved one, or whose output fails the sanity bounds."""


# ----------------------------------------------------------------------------------------------- statistical


def _sf_model(engine: str, season: int, pin: dict[str, Any] | None = None):  # noqa: ANN202
    from statsforecast.models import ARIMA, AutoARIMA, AutoETS, AutoTheta, Naive, SeasonalNaive

    if pin:
        if engine == "auto_ets" and pin.get("components"):
            c = pin["components"]
            return AutoETS(season_length=season, model=c[:3], damped=c[3] == "D")
        if engine == "auto_arima" and pin.get("arma"):
            p, q, P, Q, s, d, D = pin["arma"]
            coef = set(pin.get("coef") or [])
            return ARIMA(order=(p, d, q), season_length=s, seasonal_order=(P, D, Q), include_mean="intercept" in coef,
                         include_drift="drift" in coef, alias="AutoARIMA")
        if engine == "auto_theta" and pin.get("modeltype"):
            return AutoTheta(season_length=season, model=pin["modeltype"])
    return {
        "naive": lambda: Naive(),
        "seasonal_naive": lambda: SeasonalNaive(season_length=12),
        "auto_ets": lambda: AutoETS(season_length=season),
        "auto_arima": lambda: AutoARIMA(season_length=season),
        "auto_theta": lambda: AutoTheta(season_length=season),
    }[engine]()


def _stats_spec(engine: str, season: int, mf: Any) -> dict[str, Any]:
    """The structural form of a fitted statistical model (what an official refit must keep), from statsforecast's model_."""
    spec: dict[str, Any] = {"engine": engine, "season": int(season)}
    if not isinstance(mf, dict):
        return spec
    if engine == "auto_ets" and mf.get("components") is not None:
        spec["components"] = "".join(str(x) for x in mf["components"])
    elif engine == "auto_arima" and mf.get("arma") is not None:
        spec["arma"] = [int(x) for x in mf["arma"]]
        spec["coef"] = sorted(str(k) for k in (mf.get("coef") or {}))
    elif engine == "auto_theta" and mf.get("modeltype"):
        spec["modeltype"] = str(mf["modeltype"])
    return spec


class StatsEngine:
    def __init__(self, engine: str) -> None:
        self.engine = engine
        self.fitted = None
        self.form = ""
        self.spec: dict[str, Any] = {}

    def fit(self, y: pd.Series, season: int | None = None, pin: dict[str, Any] | None = None) -> "StatsEngine":
        """Fit on a consecutive monthly series. With `pin` (the approved form) the model form is fixed and only its
        coefficients are re-estimated: ETS keeps its components, ARIMA its orders and mean/drift terms, Theta its variant."""
        from statsforecast import StatsForecast

        idx = check_monthly(y.index)
        df = pd.DataFrame({"unique_id": "s", "ds": idx, "y": y.to_numpy(dtype=float)})
        self.season = int(season) if season else _season(len(y))
        self.sf = StatsForecast(models=[_sf_model(self.engine, self.season, pin)], freq="MS", n_jobs=1)
        self.sf.fit(df)
        self.last = df["ds"].max()
        mf = None
        try:
            m = self.sf.fitted_[0][0]
            mf = getattr(m, "model_", None)
            if isinstance(mf, dict):
                self.form = str(mf.get("method") or mf.get("arma") or mf.get("modeltype") or "")
        except Exception:  # noqa: BLE001
            self.form = ""
        self.spec = _stats_spec(self.engine, self.season, mf)
        return self

    def predict(self, h: int) -> pd.DataFrame:
        out = self.sf.predict(h=h, level=list(LEVELS))
        col = [c for c in out.columns if c not in ("unique_id", "ds") and "-lo-" not in c and "-hi-" not in c][0]
        res = pd.DataFrame({"mean": out[col].to_numpy()}, index=pd.to_datetime(out["ds"]))
        for lv in LEVELS:
            lo, hi = f"{col}-lo-{lv}", f"{col}-hi-{lv}"
            res[f"lo{lv}"] = out[lo].to_numpy() if lo in out else np.nan
            res[f"hi{lv}"] = out[hi].to_numpy() if hi in out else np.nan
        return res


# ----------------------------------------------------------------------------------------------- lag-feature ML


class GbmLags:
    """Direct multi-step: one small gradient boosting model per step, on relative changes of the last L values and the
    calendar month of the origin. Every step 1..h has its own trained model, or the fit is refused."""

    def __init__(self) -> None:
        self.models: list[Any] = []
        self.L = 6
        self.resid_q: dict[int, dict[int, tuple[float, float]]] = {}
        self.form = ""
        self.months: np.ndarray | None = None

    def _moy(self, t: int) -> float:
        """Month of year of position t from the calendar (models pickled before the calendar fix: positional)."""
        months = getattr(self, "months", None)
        if months is not None and 0 <= t < len(months):
            return (int(months[t]) % 12) / 12.0
        return ((t + 1) % 12) / 12.0

    def _xy(self, v: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        X, Y = [], []
        for t in range(self.L - 1, len(v) - k):
            base = v[t] if v[t] != 0 else 1e-9
            X.append([(v[t - i] / base) - 1 for i in range(1, self.L)] + [self._moy(t)])
            Y.append(v[t + k] / base - 1)
        return np.array(X), np.array(Y)

    def _calendar(self, y: pd.Series) -> None:
        idx = check_monthly(y.index)
        self.months = idx.month.to_numpy()
        self.last = idx.max()

    def fit(self, y: pd.Series, h: int = 12, L: int | None = None) -> "GbmLags":
        from sklearn.ensemble import GradientBoostingRegressor

        v = y.to_numpy(dtype=float)
        self._calendar(y)
        self.L = int(L) if L else max(3, min(6, len(v) // 4))
        self.v = v
        self.models = []
        for k in range(1, h + 1):
            X, Y = self._xy(v, k)
            if len(Y) < 4:
                raise ValueError(f"Too little history for the lag-feature model: {len(v)} months train step models up to "
                                 f"{k - 1} month(s) ahead, the horizon is {h}.")
            m = GradientBoostingRegressor(n_estimators=120, max_depth=2, learning_rate=0.05, subsample=0.9, random_state=7)
            m.fit(X, Y)
            self.models.append(m)
        self.form = f"{len(self.models)} step models on {self.L - 1} lagged changes + month of year"
        return self

    def _step_model(self, k: int) -> Any:
        if k > len(self.models) or k < 1:
            raise ValueError(f"No step model was trained for {k} month(s) ahead ({len(self.models)} trained).")
        return self.models[k - 1]

    def features(self) -> np.ndarray:
        v = self.v
        t = len(v) - 1
        base = v[t] if v[t] != 0 else 1e-9
        return np.array([[(v[t - i] / base) - 1 for i in range(1, self.L)] + [self._moy(t)]])

    def feature_names(self) -> list[str]:
        return [f"change vs {i} month{'s' if i > 1 else ''} earlier" for i in range(1, self.L)] + ["month of year"]

    def predict(self, h: int) -> pd.DataFrame:
        x = self.features()
        base = self.v[-1]
        idx = pd.date_range(self.last + pd.offsets.MonthBegin(1), periods=h, freq="MS")
        means = [base * (1 + float(self._step_model(k).predict(x)[0])) for k in range(1, h + 1)]
        res = pd.DataFrame({"mean": means}, index=idx)
        for lv in LEVELS:
            lo, hi = [], []
            for k in range(1, h + 1):
                q = self.resid_q.get(k) or self.resid_q.get(max(self.resid_q) if self.resid_q else 0) or {}
                a, b = q.get(lv) or (math.nan, math.nan)  # None: too few calibration errors for this level
                lo.append(res["mean"].iloc[k - 1] + a)
                hi.append(res["mean"].iloc[k - 1] + b)
            res[f"lo{lv}"] = lo
            res[f"hi{lv}"] = hi
        return res


class GbmDrivers(GbmLags):
    """The lag-feature model plus drivers: for each step k, besides the series' own recent changes, how much each driver
    is expected to change from now to the target month (in the driver's standard deviations). Future driver values are
    projected from what is known at the origin: the same month last year for a seasonal driver, else the last value.
    SHAP then shows, per month, how much each driver moved the forecast."""

    def __init__(self) -> None:
        super().__init__()
        self.names: list[str] = []
        self.D = np.zeros((0, 0))
        self.sd = np.ones(0)
        self.proj: list[str] = []
        self.feature_mode = "projected"
        self.availability: dict[str, Any] | None = None

    @staticmethod
    def _projection(col: np.ndarray) -> str:
        if len(col) < 25:
            return "last value"
        x = col - col.mean()
        c1 = float(np.corrcoef(x[1:], x[:-1])[0, 1]) if np.std(x) else 0
        c12 = float(np.corrcoef(x[12:], x[:-12])[0, 1]) if np.std(x) else 0
        return "same month last year" if c12 > max(0.3, c1 * 0.9) else "last value"

    def _project(self, D: np.ndarray, t: int, k: int, proj: list[str] | None = None) -> np.ndarray:
        out = []
        for j, how in enumerate(self.proj if proj is None else proj):
            if how == "same month last year" and t + k - 12 >= 0:
                out.append(D[t + k - 12, j])
            else:
                out.append(D[t, j])
        return np.array(out)

    def _known_at(self, D: np.ndarray, t: int) -> np.ndarray:
        """The driver history as known at origin t: a value published later is replaced by the last one known then."""
        H = D[: t + 1].astype(float).copy()
        known = getattr(self, "availability", None)
        if known and len(known["origin"]) == len(D):
            H[np.asarray(known["drivers"])[: t + 1] > known["origin"][t]] = np.nan
            H = pd.DataFrame(H).ffill().to_numpy()
        return H

    def _target_driver(self, D: np.ndarray, t: int, k: int) -> tuple[np.ndarray, np.ndarray]:
        """(driver at the origin, driver for month t+k) of a sample. A new version (FF-PF-08) builds both from what was known
        at t, the way a live forecast does; a version trained before keeps the realised values it was approved with."""
        if getattr(self, "feature_mode", "realized") != "projected":
            return D[t], D[t + k]
        H = self._known_at(D, t)
        proj = [self._projection(H[~np.isnan(H[:, j]), j]) for j in range(H.shape[1])]
        Dx = np.vstack([H, np.full((k, H.shape[1]), np.nan)])
        for kk in range(1, k + 1):
            Dx[t + kk] = self._project(Dx, t, kk, proj)
        return H[t], Dx[t + k]

    def feature_evidence(self) -> dict[str, Any]:
        """How this version built its future driver values, per driver: the method per origin, counted."""
        if getattr(self, "feature_mode", "realized") != "projected":
            return {"builder": "realized_v0"}
        methods: list[dict[str, int]] = [{} for _ in self.names]
        for t in range(self.L - 1, len(self.v)):
            H = self._known_at(self.D, t)
            for j, m in enumerate(methods):
                how = self._projection(H[~np.isnan(H[:, j]), j])
                m[how] = m.get(how, 0) + 1
        return {"builder": "origin_projection_v1", "availability": "known at each origin" if getattr(self, "availability", None)
                else "no publication dates: month order", "drivers": dict(zip(self.names, methods))}

    def _xyd(self, v: np.ndarray, D: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        X, Y = [], []
        for t in range(self.L - 1, len(v) - k):
            base = v[t] if v[t] != 0 else 1e-9
            lags = [(v[t - i] / base) - 1 for i in range(1, self.L)] + [self._moy(t)]
            now, then = self._target_driver(D, t, k)
            # a driver with no value known yet at this origin has no expected change
            X.append(lags + list(np.nan_to_num((then - now) / self.sd)))
            Y.append(v[t + k] / base - 1)
        return np.array(X), np.array(Y)

    def fit(self, y: pd.Series, h: int = 12, L: int | None = None, drivers: pd.DataFrame | None = None,  # type: ignore[override]
            feature_mode: str = "projected") -> "GbmDrivers":
        from sklearn.ensemble import GradientBoostingRegressor

        self.feature_mode = feature_mode
        self.availability = drivers.attrs.get("availability") if drivers is not None else None
        if drivers is None or drivers.empty:
            raise ValueError("The driver model needs at least one driver.")
        v = y.to_numpy(dtype=float)
        self._calendar(y)
        if len(drivers) != len(v):
            raise ValueError("The drivers do not cover the same months as the series.")
        self.L = L or max(3, min(6, len(v) // 4))
        self.v = v
        self.names = [c[4:] for c in drivers.columns]
        self.D = drivers.to_numpy(dtype=float)
        if np.isnan(self.D).any():
            raise ValueError("A driver has no known value for some training months (drivers are never back-filled).")
        self.sd = np.where(self.D.std(axis=0) > 0, self.D.std(axis=0), 1.0)
        self.proj = [self._projection(self.D[:, j]) for j in range(self.D.shape[1])]
        self.models = []
        for k in range(1, h + 1):
            X, Y = self._xyd(v, self.D, k)
            if len(Y) < 4:
                raise ValueError(f"Too little history for the driver model: {len(v)} months train step models up to "
                                 f"{k - 1} month(s) ahead, the horizon is {h}.")
            m = GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.9, random_state=7)
            m.fit(X, Y)
            self.models.append(m)
        self.form = f"{len(self.models)} step models on {self.L - 1} lagged changes, month of year and {len(self.names)} driver(s)"
        return self

    def features_for(self, k: int) -> np.ndarray:
        v, t = self.v, len(self.v) - 1
        base = v[t] if v[t] != 0 else 1e-9
        lags = [(v[t - i] / base) - 1 for i in range(1, self.L)] + [self._moy(t)]
        # the future driver values are projections from what is known now (extend D for the projection)
        Dx = np.vstack([self.D, np.full((k, self.D.shape[1]), np.nan)])
        for kk in range(1, k + 1):
            Dx[t + kk] = self._project(Dx, t, kk)
        return np.array([lags + list((Dx[t + k] - Dx[t]) / self.sd)])

    def features(self) -> np.ndarray:
        return self.features_for(1)

    def feature_names(self) -> list[str]:
        return super().feature_names() + [f"{nm} (change to the target month)" for nm in self.names]

    def projected(self, h: int) -> dict[str, list[float]]:
        t = len(self.v) - 1
        Dx = np.vstack([self.D, np.full((h, self.D.shape[1]), np.nan)])
        for kk in range(1, h + 1):
            Dx[t + kk] = self._project(Dx, t, kk)
        return {nm: [float(x) for x in Dx[t + 1:, j]] for j, nm in enumerate(self.names)}

    def predict(self, h: int) -> pd.DataFrame:
        base = self.v[-1]
        idx = pd.date_range(self.last + pd.offsets.MonthBegin(1), periods=h, freq="MS")
        means = [base * (1 + float(self._step_model(k).predict(self.features_for(k))[0])) for k in range(1, h + 1)]
        res = pd.DataFrame({"mean": means}, index=idx)
        for lv in LEVELS:
            lo, hi = [], []
            for k in range(1, h + 1):
                q = self.resid_q.get(k) or self.resid_q.get(max(self.resid_q) if self.resid_q else 0) or {}
                a, b = (q.get(lv) or (math.nan, math.nan)) if isinstance(q, dict) else (math.nan, math.nan)
                lo.append(res["mean"].iloc[k - 1] + a)
                hi.append(res["mean"].iloc[k - 1] + b)
            res[f"lo{lv}"] = lo
            res[f"hi{lv}"] = hi
        return res


def make(engine: str) -> Any:
    if engine == "autogluon":
        return AutoGluonEngine()
    return GbmLags() if engine == "gbm_lags" else GbmDrivers() if engine == "gbm_drivers" else StatsEngine(engine)


def fit_predict(engine: str, y: pd.Series, h: int, drivers: pd.DataFrame | None = None,
                driver_features: str = "projected") -> tuple[Any, pd.DataFrame]:
    m = make(engine)
    if engine == "gbm_drivers":
        m.fit(y, h, drivers=drivers, feature_mode=driver_features)
    elif engine in ("gbm_lags", "autogluon"):
        m.fit(y, h)
    else:
        m.fit(y)
    return m, m.predict(h)


def model_form(engine: str, model: Any) -> dict[str, Any]:
    """The structural form of a fitted model: what an official refit must keep. Works on models pickled before forms were
    recorded (the statistical form is read back from statsforecast's fitted model)."""
    if engine in ("gbm_lags", "gbm_drivers"):
        f: dict[str, Any] = {"engine": engine, "lags": int(getattr(model, "L", 0)), "steps": len(getattr(model, "models", []) or [])}
        if engine == "gbm_drivers":
            f["drivers"] = list(getattr(model, "names", []) or [])
            if getattr(model, "feature_mode", "realized") == "projected":  # absent on versions trained before FF-PF-08
                f["driver_features"] = "projected"
        return f
    spec = dict(getattr(model, "spec", None) or {})
    if not spec or len(spec) <= 2:
        try:
            spec = _stats_spec(engine, int(getattr(model, "season", 1) or 1), model.sf.fitted_[0][0].model_)
        except Exception:  # noqa: BLE001
            spec = spec or {"engine": engine, "season": int(getattr(model, "season", 1) or 1)}
    return spec


def form_hash(form: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(form, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _same_form(engine: str, approved: dict[str, Any], refit_: dict[str, Any], h: int) -> list[str]:
    diffs = []
    if engine in ("gbm_lags", "gbm_drivers"):
        if approved.get("lags") != refit_.get("lags"):
            diffs.append(f"lags {approved.get('lags')} → {refit_.get('lags')}")
        if refit_.get("steps") != h:
            diffs.append(f"{refit_.get('steps')} step models for a horizon of {h}")
        if engine == "gbm_drivers" and approved.get("drivers") != refit_.get("drivers"):
            diffs.append(f"drivers {approved.get('drivers')} → {refit_.get('drivers')}")
        if engine == "gbm_drivers" and approved.get("driver_features") != refit_.get("driver_features"):
            diffs.append("the way future driver values are built changed")
        return diffs
    for k in sorted(set(approved) | set(refit_)):
        if k != "engine" and approved.get(k) != refit_.get(k):
            diffs.append(f"{k} {approved.get(k)} → {refit_.get(k)}")
    return diffs


def sanity(fc: pd.DataFrame, history: pd.Series, max_multiple: float) -> list[str]:
    """Sanity bounds for a forecast's output: every mean is a finite number, no bound is infinite, a target that was
    never negative is not forecast negative, and no mean exceeds max_multiple × the largest |value| in the history."""
    problems = []
    mean = fc["mean"].to_numpy(dtype=float)
    if not np.isfinite(mean).all():
        problems.append(f"{int((~np.isfinite(mean)).sum())} forecast month(s) have no finite value (NaN or infinite)")
    for c in [c for c in fc.columns if c != "mean"]:
        if np.isinf(fc[c].to_numpy(dtype=float)).any():
            problems.append(f"an infinite interval bound ({c})")
    hv = history.to_numpy(dtype=float)
    finite = mean[np.isfinite(mean)]
    if len(hv) and (hv >= 0).all() and (finite < 0).any():
        problems.append(f"{int((finite < 0).sum())} negative forecast month(s) for a target that was never negative")
    peak = float(np.max(np.abs(hv))) if len(hv) else 0.0
    if peak > 0 and len(finite) and float(np.max(np.abs(finite))) > max_multiple * peak:
        problems.append(f"a forecast of {float(np.max(np.abs(finite))):,.4g} exceeds {max_multiple:g}× the historical maximum "
                        f"({peak:,.4g})")
    return problems


def refit(engine: str, y: pd.Series, h: int, pinned: Any, params: dict[str, Any] | None = None,
          drivers: pd.DataFrame | None = None) -> Any:
    """Refit with the approved form, keeping the version's tested decision clock (none on versions before FF-PF-09)."""
    m = _refit_form(engine, y, h, pinned, params, drivers)
    m.forecast_clock = getattr(pinned, "forecast_clock", None)
    return m


def _refit_form(engine: str, y: pd.Series, h: int, pinned: Any, params: dict[str, Any] | None = None,
                drivers: pd.DataFrame | None = None) -> Any:
    """Refit a pinned engine on a newer series with the form of the approved version: a statistical model keeps its season
    length and its structure (ETS components, ARIMA orders, Theta variant) and re-estimates its coefficients only; the
    lag-feature models keep their lag count, need a model for every step, and reuse the approved conformal calibration."""
    params = params or {}
    if engine == "gbm_drivers":
        mode = "projected" if pinned is None else getattr(pinned, "feature_mode", "realized")
        m = GbmDrivers().fit(y, h, L=getattr(pinned, "L", None), drivers=drivers, feature_mode=mode)
        m.resid_q = dict(getattr(pinned, "resid_q", {}) or {})
        return m
    if engine == "autogluon":
        return AutoGluonEngine().fit(y, h, pin=model_form(engine, pinned) if pinned is not None else None)
    if engine == "gbm_lags":
        m = GbmLags().fit(y, h, L=getattr(pinned, "L", None))
        m.resid_q = dict(getattr(pinned, "resid_q", {}) or {})
        return m
    season = params.get("season_length") or getattr(pinned, "season", None)
    pin = model_form(engine, pinned) if pinned is not None else None
    return StatsEngine(engine).fit(y, season=season, pin=pin)


def refit_checked(engine: str, y: pd.Series, h: int, pinned: Any, params: dict[str, Any] | None = None,
                  drivers: pd.DataFrame | None = None, max_multiple: float = 3.0) -> tuple[Any, pd.DataFrame, dict[str, Any]]:
    """The official refit: refit with the pinned form, then refuse (RefitRefused) when the refitted form differs from the
    approved one or its output fails the sanity bounds. Returns the model, its forecast and the record kept on the run."""
    approved = model_form(engine, pinned) if pinned is not None else {"engine": engine}
    try:
        m = refit(engine, y, h, pinned, params, drivers)
        fc = m.predict(h)
    except RefitRefused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RefitRefused(f"refitting failed ({exc})") from exc
    got = model_form(engine, m)
    record = {"engine": engine, "approved_form": approved, "refit_form": got, "approved_form_hash": form_hash(approved),
              "form_hash": form_hash(got), "max_multiple": max_multiple, "periods": len(y),
              "last_period": pd.Timestamp(pd.to_datetime(y.index).max()).date().isoformat()}
    diffs = _same_form(engine, approved, got, h)
    problems = sanity(fc, y, max_multiple)
    record["form_changes"], record["sanity_problems"] = diffs, problems
    if diffs:
        raise RefitRefused("the refitted model form differs from the approved one: " + "; ".join(diffs))
    if problems:
        raise RefitRefused("the refitted forecast fails the sanity bounds: " + "; ".join(problems))
    return m, fc, record


# ----------------------------------------------------------------------------------------------- backtests


def max_horizon(n: int) -> int:
    """The longest horizon a history of n months can be tested on: rolling origins need min_train months before them
    and two horizons after them (their own targets, then the holdout)."""
    min_train = max(8, min(24, n // 2))
    return max(0, (n - min_train) // 2)


def origins(n: int, h: int, max_origins: int = 6) -> tuple[list[int], int]:
    """Rolling origin indexes (last training position) before the holdout, and the holdout origin.

    The holdout's targets are the last h periods (indexes holdout+1 .. n-1). A rolling origin o forecasts o+1 .. o+h, so
    the last rolling origin is holdout - h: no rolling target ever falls inside the holdout window."""
    holdout = n - h - 1
    min_train = max(8, min(24, n // 2))
    last = holdout - h
    first = max(min_train - 1, last - max_origins + 1)
    return list(range(first, last + 1)), holdout


def _bound(x: Any) -> float | None:
    """An interval bound, or None when there is none (no calibration, or a NaN from the engine)."""
    if x is None:
        return None
    x = float(x)
    return None if math.isnan(x) else x


def _metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    a = np.array([r["actual"] for r in rows], dtype=float)
    f = np.array([r["forecast"] for r in rows], dtype=float)
    e = f - a
    out = {"n": len(rows), "mae": float(np.mean(np.abs(e))), "wape": float(np.sum(np.abs(e)) / max(np.sum(np.abs(a)), 1e-9)),
           "bias": float(np.sum(e) / max(np.sum(np.abs(a)), 1e-9))}
    for lv in LEVELS:
        # coverage only over the rows that have an interval at this level
        inside = [lo <= r["actual"] <= hi for r in rows
                  for lo, hi in [(_bound(r.get(f"lo{lv}")), _bound(r.get(f"hi{lv}")))] if lo is not None and hi is not None]
        out[f"coverage{lv}"] = float(np.mean(inside)) if inside else None
        out[f"coverage{lv}_n"] = len(inside)
    return out


MIN_INTERVAL_ORIGINS = 4  # backtest origins per forecast month an interval needs before it is called supported (a proposal)


def interval_support(rows: list[dict[str, Any]], h: int) -> dict[str, dict[str, Any]]:
    """How much backtest evidence stands behind each interval level (PF-P1-02, M4 FF-PF-06). Points of one origin are not
    independent, so the measure is the weakest forecast month's number of origins with a complete interval:
    ``unavailable`` (none), ``thin`` (fewer than ``MIN_INTERVAL_ORIGINS``) or ``supported``."""
    out: dict[str, dict[str, Any]] = {}
    for lv in LEVELS:
        usable = [r for r in rows if _bound(r.get(f"lo{lv}")) is not None and _bound(r.get(f"hi{lv}")) is not None]
        per_step = [len({r["origin"] for r in usable if r["step"] == k}) for k in range(1, h + 1)]
        least = min(per_step) if per_step else 0
        inside = [_bound(r[f"lo{lv}"]) <= r["actual"] <= _bound(r[f"hi{lv}"]) for r in usable]
        out[str(lv)] = {"status": "unavailable" if not usable or not least else "thin" if least < MIN_INTERVAL_ORIGINS
                        else "supported", "origins_per_month": least, "points": len(usable),
                        "min_origins": MIN_INTERVAL_ORIGINS, "coverage": float(np.mean(inside)) if inside else None}
    return out


def conformal_quantile(abs_residuals: list[float], lv: int) -> float | None:
    """Split-conformal radius with the finite-sample rank: the ceil((n+1)*lv/100)-th smallest |residual|.

    None when that rank exceeds n: there are too few calibration errors for an interval at this level."""
    n = len(abs_residuals)
    rank = math.ceil((n + 1) * lv / 100)
    if n == 0 or rank > n:
        return None
    return float(sorted(abs(float(r)) for r in abs_residuals)[rank - 1])


def _conformal(cal: dict[int, list[float]], h: int) -> tuple[dict[int, dict[int, tuple[float, float] | None]], dict[int, int]]:
    """Per step: the symmetric interval offsets at each level from the calibration residuals, and their count."""
    q: dict[int, dict[int, tuple[float, float] | None]] = {}
    n: dict[int, int] = {}
    for k in range(1, h + 1):
        res = cal.get(k, [])
        n[k] = len(res)
        q[k] = {}
        for lv in LEVELS:
            r = conformal_quantile(res, lv)
            q[k][lv] = None if r is None else (-r, r)
    return q, n


def _apply_conformal(rows: list[dict[str, Any]], q: dict[int, dict[int, tuple[float, float] | None]], n: dict[int, int]) -> None:
    for r in rows:
        qq = q.get(r["step"], {})
        r["calibration_n"] = n.get(r["step"], 0)
        for lv in LEVELS:
            off = qq.get(lv)
            r[f"lo{lv}"], r[f"hi{lv}"] = (r["forecast"] + off[0], r["forecast"] + off[1]) if off else (None, None)


def forecast_cutoff(frame: pd.DataFrame, configured: int | None = None, measured: bool = True) -> dict[str, Any]:
    """The business clock of a forecast (PF-P1-05): an origin month is decided a fixed number of days after its month end.
    The specification can set the days; otherwise the typical (median) delay of `frame`, so a month that came out unusually
    late stays unknown at its origin. `measured` says the delays are real publication dates rather than a configured lag;
    without any delay, month end is an assumption and is called one."""
    if configured is not None:
        return {"days": int(configured), "basis": "configured"}
    real = frame[~frame["imputed"].astype(bool)] if "imputed" in frame.columns else frame
    delay = pd.to_datetime(real["available_at"]) - (pd.to_datetime(real["period"]) + pd.offsets.MonthEnd(0))
    days = max(0, math.ceil(delay.median() / pd.Timedelta(days=1))) if len(delay) else 0
    return {"days": days, "basis": "assumed month end" if not days else "measured publication delay" if measured else "configured lag"}


def backtest_clock(df: pd.DataFrame, h: int, configured: int | None = None, max_origins: int = 6, measured: bool = True) -> dict[str, Any]:
    """The clock of a backtest, from the months up to its first rolling origin only: later delays never decide it."""
    df = df.sort_values("period").reset_index(drop=True)
    orig, _ = origins(len(df), h, max_origins)
    window = df.iloc[: orig[0] + 1] if orig else df
    end = pd.Timestamp(window["period"].iloc[-1]).date().isoformat() if len(window) else None
    return {**forecast_cutoff(window, configured, measured), "window_end": end}


def decided_frame(df: pd.DataFrame, clock: dict[str, Any], now: Any) -> tuple[pd.DataFrame, dict[str, Any], Any]:
    """A live forecast on its version's tested clock: the latest origin decided by `now`, and only the months known then
    (up to the first late one, as in the backtest). Returns the frame, the record for the run and the decision moment."""
    df = df.sort_values("period").reset_index(drop=True)
    ends = pd.to_datetime(df["period"]) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=int(clock["days"]))
    decided = np.flatnonzero((ends <= pd.Timestamp(now)).to_numpy())
    if not len(decided):
        return df.iloc[:0], {**clock, "origin": None}, now
    o = int(decided[-1])
    known_at = ends.iloc[o]
    late = (pd.to_datetime(df["available_at"].iloc[: o + 1]) > known_at).to_numpy()
    cut = int(np.argmax(late)) if late.any() else o + 1
    return df.iloc[:cut], {**clock, "origin": pd.Timestamp(df["period"].iloc[o]).date().isoformat(), "known_at": str(known_at)[:19],
                           "lead_months": o + 1 - cut}, known_at


def pit_frame(frame: pd.DataFrame, known_at: Any, cutoff_days: int | None = None) -> tuple[pd.Series, pd.DataFrame | None, dict[str, Any]]:
    """The training series and drivers as known at `known_at`: a driver value that became known later is replaced by the
    last value known then (its availability, `drv_at:`), and the first months where some driver has no known value are
    left out (never back-filled). Returns y, the drivers (None without drivers) and what was done."""
    frame = frame.reset_index(drop=True)
    dcols = [c for c in frame.columns if c.startswith("drv:")]
    note: dict[str, Any] = {}
    if not dcols:
        return pd.Series(frame["value"].to_numpy(dtype=float), index=pd.to_datetime(frame["period"])), None, note
    D = frame[dcols].astype(float).copy()
    ka = pd.Timestamp(known_at)
    masked = 0
    for c in dcols:
        at = f"drv_at:{c[4:]}"
        if at in frame.columns:
            unknown = pd.to_datetime(frame[at]) > ka
            masked += int((unknown & D[c].notna()).sum())
            D.loc[unknown, c] = np.nan
            D[c] = D[c].ffill()
    complete = D.notna().all(axis=1).to_numpy()
    start = int(np.argmax(complete)) if complete.any() else len(frame)
    if masked:
        note["driver_values_not_yet_known"] = masked
    if start:
        note["months_without_every_driver"] = start
    keep = slice(start, len(frame))
    y = pd.Series(frame["value"].to_numpy(dtype=float)[keep], index=pd.DatetimeIndex(pd.to_datetime(frame["period"]))[keep])
    kept = D.iloc[keep].reset_index(drop=True)
    # when each kept month and driver value became known, so a training sample uses only what was known at its origin
    if "available_at" in frame.columns:
        def ns(c: str) -> np.ndarray:
            return pd.to_datetime(frame[c]).to_numpy("datetime64[ns]").astype("int64")[keep]

        # a version without a pinned clock keeps each month's own availability
        decided = ns("available_at") if cutoff_days is None else (pd.to_datetime(frame["period"]) + pd.offsets.MonthEnd(0) + pd.Timedelta(
            days=cutoff_days)).to_numpy("datetime64[ns]").astype("int64")[keep]
        kept.attrs["availability"] = {"origin": decided.tolist(), "drivers": np.column_stack(
            [ns(f"drv_at:{c[4:]}") if f"drv_at:{c[4:]}" in frame.columns else np.full(len(kept), np.iinfo("int64").min) for c in dcols]).tolist()}
    return y, kept, note


def backtest(engine: str, df: pd.DataFrame, h: int, log: Callable[[str], None] | None = None,
             max_origins: int = 6, clock: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rolling-origin backtest with the point-in-time gate, then the holdout.

    The frame must be a consecutive monthly calendar (dataset.calendar). At each origin the model trains on the periods
    known then, up to the first one that was not (a later known month after a late one would leave a hole); its forecast
    is matched to the target months by date, so a training series that ends before the origin is scored against the right
    months. Imputed months are never scored as actuals."""
    df = df.sort_values("period").reset_index(drop=True)
    periods = check_monthly(df["period"])
    df["period"] = periods
    n = len(df)
    orig, hold = origins(n, h, max_origins)
    imputed = df["imputed"].astype(bool).to_numpy() if "imputed" in df.columns else np.zeros(n, dtype=bool)
    actual_at = dict(zip(periods, df["value"].astype(float)))
    cutoff = clock or backtest_clock(df, h, max_origins=max_origins)
    per_origin, rows_all, gate, holdout_rows = [], [], [], []
    failures: list[str] = []
    # residuals per rolling origin, in time order: [(origin, {step: actual - forecast})]
    residuals: list[tuple[str, dict[int, float]]] = []
    for o in orig + [hold]:
        known_at = periods[o] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=cutoff["days"])
        upto = df.iloc[: o + 1]
        late = (upto["available_at"] > known_at).to_numpy()
        cut = int(np.argmax(late)) if late.any() else o + 1
        train = upto.iloc[:cut]
        after_gap = [p.date().isoformat() for p, lt in zip(upto["period"].iloc[cut:], late[cut:]) if not lt]
        y, drv, note = pit_frame(train, known_at, cutoff["days"])
        gate.append({"origin": periods[o].date().isoformat(), "known_at": str(known_at)[:19],
                     "excluded_late_periods": [p.date().isoformat() for p in upto["period"][late]],
                     **({"excluded_after_late_period": after_gap} if after_gap else {}),
                     "last_training_period": y.index.max().date().isoformat() if len(y) else None, **note})
        # a rolling origin never forecasts into the holdout window
        steps = min(h, n - 1 - o) if o == hold else min(h, hold - o)
        if steps <= 0 or len(y) < 6:
            continue
        targets = periods[o + 1: o + 1 + steps]
        lead = (periods[o].year - y.index.max().year) * 12 + periods[o].month - y.index.max().month
        try:
            _, fc = fit_predict(engine, y, steps + lead, drv)
        except Exception as exc:  # noqa: BLE001
            logger.info("engine %s failed at origin %s: %s", engine, o, exc)
            failures.append(f"{periods[o].date().isoformat()}: {type(exc).__name__}: {str(exc)[:160]}")
            continue
        fc.index = pd.to_datetime(fc.index)
        rows = []
        for k, tgt in enumerate(targets, start=1):
            if imputed[o + k] or tgt not in fc.index:
                continue
            r = {"origin": periods[o].date().isoformat(), "target": tgt.date().isoformat(),
                 "step": k, "actual": float(actual_at[tgt]), "forecast": float(fc.at[tgt, "mean"])}
            for lv in LEVELS:
                r[f"lo{lv}"] = _bound(fc.at[tgt, f"lo{lv}"])
                r[f"hi{lv}"] = _bound(fc.at[tgt, f"hi{lv}"])
            rows.append(r)
        if not rows:
            continue
        if o == hold:
            holdout_rows = rows
        else:
            residuals.append((rows[0]["origin"], {r["step"]: r["actual"] - r["forecast"] for r in rows}))
            per_origin.append({"origin": rows[0]["origin"], **_metrics(rows)})
            rows_all += rows
    q: dict[int, dict[int, tuple[float, float] | None]] = {}
    cal_n: dict[int, int] = {}
    interval_note = None
    if engine in ("gbm_lags", "gbm_drivers"):
        # Sequential split conformal: the intervals of rolling origin i are calibrated only on the errors of the origins
        # strictly before it (never on its own errors); the holdout, and the final model, use every rolling error.
        for i, (origin, _) in enumerate(residuals):
            cal: dict[int, list[float]] = {}
            for _, res in residuals[:i]:
                for k, e in res.items():
                    cal.setdefault(k, []).append(e)
            qi, ni = _conformal(cal, h)
            _apply_conformal([r for r in rows_all if r["origin"] == origin], qi, ni)
        cal_all: dict[int, list[float]] = {}
        for _, res in residuals:
            for k, e in res.items():
                cal_all.setdefault(k, []).append(e)
        q, cal_n = _conformal(cal_all, h)
        _apply_conformal(holdout_rows, q, cal_n)
        per_origin = [{"origin": o, **_metrics([r for r in rows_all if r["origin"] == o])} for o, _ in residuals]
        if any(r[f"lo{lv}"] is None for r in rows_all + holdout_rows for lv in LEVELS) or any(
                v is None for qq in q.values() for v in qq.values()):
            interval_note = "insufficient calibration"
    wapes = [p["wape"] for p in per_origin if p.get("wape") is not None]
    by_step = {k: _metrics([r for r in rows_all if r["step"] == k]).get("wape") for k in range(1, h + 1)}
    return {
        "engine": engine,
        "rolling": _metrics(rows_all),
        "per_origin": per_origin,
        "by_step_wape": by_step,
        "stability_wape_sd": float(np.std(wapes)) if len(wapes) > 1 else None,
        "holdout": {**_metrics(holdout_rows), "rows": holdout_rows},
        "rows": rows_all,
        "gate": gate,
        "cutoff": cutoff,
        "conformal": {str(k): {str(lv): v for lv, v in qq.items()} for k, qq in q.items()},
        "calibration_n": {str(k): v for k, v in cal_n.items()},
        "interval_note": interval_note,
        "failures": failures,
    }


# ----------------------------------------------------------------------------------------------- robustness, explanation


def robustness(engine: str, y: pd.Series, h: int, drivers: pd.DataFrame | None = None) -> dict[str, Any]:
    """How much the forecast moves when the last observation moves ±5%, and after a −10% shock on the last 3 periods."""
    _, base = fit_predict(engine, y, h, drivers)
    out: dict[str, Any] = {}
    for name, f in (("last_plus_5pct", lambda v: np.r_[v[:-1], v[-1] * 1.05]), ("last_minus_5pct", lambda v: np.r_[v[:-1], v[-1] * 0.95]),
                    ("shock_minus_10pct_last3", lambda v: np.r_[v[:-3], v[-3:] * 0.9])):
        yy = pd.Series(f(y.to_numpy(dtype=float)), index=y.index)
        try:
            _, fc = fit_predict(engine, yy, h, drivers)
            out[name] = float((fc["mean"].mean() - base["mean"].mean()) / max(abs(base["mean"].mean()), 1e-9))
        except Exception:  # noqa: BLE001
            out[name] = None
    return out


def explain(engine: str, model: Any, y: pd.Series) -> dict[str, Any]:
    note = "Attributions show what the model uses, not what causes the outcome."
    if engine == "autogluon":
        return {"method": "AutoGluon leaderboard", "form": getattr(model, "form", ""), "features": [],
                "leaderboard": getattr(model, "leaderboard", []),
                "note": "The leaderboard ranks the candidate models on AutoGluon's own validation window. " + note}
    if engine not in ("gbm_lags", "gbm_drivers"):
        return {"method": "model form", "form": getattr(model, "form", ""), "features": [],
                "note": "A statistical model explains itself through its fitted level, trend and season; it uses no "
                        "other features. " + note}
    from sklearn.inspection import permutation_importance

    X, Y = model._xyd(model.v, model.D, 1) if engine == "gbm_drivers" else model._xy(model.v, 1)
    feats = model.feature_names()
    try:
        pi = permutation_importance(model.models[0], X, Y, n_repeats=20, random_state=7)
        perm = [{"feature": f, "importance": float(v)} for f, v in zip(feats, pi.importances_mean)]
    except Exception:  # noqa: BLE001
        perm = []
    shap_rows = []
    try:
        import shap

        ex = shap.TreeExplainer(model.models[0])
        sv = ex.shap_values(X)
        shap_rows = [{"feature": f, "importance": float(np.mean(np.abs(sv[:, i])))} for i, f in enumerate(feats)]
    except Exception as exc:  # noqa: BLE001
        logger.info("SHAP not available for this model: %s", exc)
    return {"method": "SHAP (mean |value|) and permutation importance" if shap_rows else "permutation importance",
            "form": model.form, "features": sorted(shap_rows or perm, key=lambda r: -r["importance"]),
            "permutation": sorted(perm, key=lambda r: -r["importance"]), "note": note}


class ArtifactIntegrityError(RuntimeError):
    """A model file whose bytes are not the ones recorded when it was written: never deserialized (PF-P2-02)."""


def save(model: Any, path: str) -> str:
    """Write the model and return the SHA-256 of the bytes written, to be recorded with the version or run."""
    data = pickle.dumps(model)
    with open(path, "wb") as f:
        f.write(data)
    return hashlib.sha256(data).hexdigest()


def load(path: str, sha256: str | None = None) -> Any:
    """Read a model file. With ``sha256`` the bytes are checked BEFORE unpickling, and a mismatch is refused."""
    with open(path, "rb") as f:
        data = f.read()
    if sha256 is not None and hashlib.sha256(data).hexdigest() != sha256:
        raise ArtifactIntegrityError(f"The model file {path} is not the one recorded when it was written: refused "
                                     "before loading.")
    return pickle.loads(data)  # noqa: S301 — our own artifacts, written by this service, checked above when recorded
