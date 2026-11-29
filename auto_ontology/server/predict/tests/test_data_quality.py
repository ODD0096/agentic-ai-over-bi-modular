"""Forecast data quality (no database): the monthly calendar, the leakage check, backtest alignment by date, pinned
official refits with sanity bounds, complete step models, one-transaction official runs and the stored feature frame."""

from __future__ import annotations

import pickle
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from auto_ontology.server.predict import dataset, engines, forecasts, store


def _frame(n: int = 36, start: str = "2022-01-01", seasonal: bool = False) -> pd.DataFrame:
    periods = pd.date_range(start, periods=n, freq="MS")
    rng = np.random.default_rng(3)
    v = 1000 + 5 * np.arange(n) + rng.normal(0, 8, n)
    if seasonal:
        v = v + 120 * np.sin(2 * np.pi * periods.month.to_numpy() / 12)
    return pd.DataFrame({"period": periods, "value": v, "available_at": [p + pd.offsets.MonthEnd(0) for p in periods],
                         "rows": 10, "days_observed": 28})


SETTINGS = {**store.DEFAULT_SETTINGS}
INFO_COL = {"availability": "column data_available_at"}


# ----------------------------------------------------------------------------------------------- 1. missing months


def test_gaps_are_refused_or_imputed_with_a_record() -> None:
    df = _frame(24).drop(index=[5, 6]).reset_index(drop=True)
    with pytest.raises(dataset.GapError) as e:
        dataset.calendar(df, "refuse")
    assert e.value.months == ["2022-06-01", "2022-07-01"]
    full, rec = dataset.calendar(df, "impute")
    assert len(full) == 24 and rec["periods"] == ["2022-06-01", "2022-07-01"] and rec["method"]
    assert full["imputed"].tolist().count(True) == 2
    # linear between the neighbours, and known only when the next real month is known
    lo, hi = df["value"].iloc[4], df["value"].iloc[5]
    assert full["value"].iloc[5] == pytest.approx(lo + (hi - lo) / 3)
    assert full["available_at"].iloc[5] == df["available_at"].iloc[5]
    q = dataset.quality(df, SETTINGS, INFO_COL)
    gap = next(c for c in q["checks"] if c["check"] == "missing_periods")
    assert gap["status"] == "warn" and gap["evidence"] == ["2022-06-01", "2022-07-01"]


def test_engines_refuse_a_series_with_gaps() -> None:
    df = _frame(36).drop(index=[10]).reset_index(drop=True)
    with pytest.raises(ValueError, match="consecutive monthly"):
        engines.backtest("naive", df, 3)
    y = pd.Series(df["value"].to_numpy(), index=df["period"])
    for eng in ("gbm_lags", "auto_ets"):
        with pytest.raises(ValueError, match="consecutive monthly"):
            engines.fit_predict(eng, y, 3)


def test_month_of_year_comes_from_the_calendar() -> None:
    # a series starting in July: the positional rule ((t+1) % 12) would call its first month January
    df = _frame(30, start="2021-07-01")
    m = engines.GbmLags().fit(pd.Series(df["value"].to_numpy(), index=df["period"]), 3)
    X, _ = m._xy(m.v, 1)
    first_t = m.L - 1
    assert X[0, -1] == pytest.approx((df["period"].iloc[first_t].month % 12) / 12)
    assert m.features()[0, -1] == pytest.approx((df["period"].iloc[-1].month % 12) / 12)
    # a model pickled before the calendar fix still predicts (positional fallback)
    old = pickle.loads(pickle.dumps(m))
    del old.months
    assert len(old.predict(3)) == 3


def test_an_official_run_refuses_gaps_in_todays_data(monkeypatch: pytest.MonkeyPatch) -> None:
    df = _frame(30).drop(index=[12]).reset_index(drop=True)
    monkeypatch.setattr(dataset, "check_target", lambda db, t: t)
    monkeypatch.setattr(dataset, "series", lambda db, t, lag=0: (df.copy(), dict(INFO_COL)))
    monkeypatch.setattr(store, "settings", lambda tid: dict(SETTINGS))
    tenant = SimpleNamespace(tenant_id="t", catalog_database="x")
    spec = {"id": 1, "config": {"target": {}}}
    with pytest.raises(HTTPException) as e:
        forecasts._fresh_dataset(tenant, spec, {"data_version": "x", "path": None})
    assert e.value.status_code == 409 and "gaps" in e.value.detail and "2023-01-01" in e.value.detail


# ----------------------------------------------------------------------------------------------- 2. leakage


def test_leakage_check_is_real_and_states_its_assumptions() -> None:
    df = _frame(24)
    ok = dataset.leakage_check(df, INFO_COL, previous=df.copy())
    assert ok["status"] == "pass" and ok["assumptions"] == []
    # no availability column and no earlier snapshot: both are stated as assumptions, not passed silently
    assumed = dataset.leakage_check(df, {"availability": "period end + 0 day(s) (no availability column)"})
    assert len(assumed["assumptions"]) == 2 and "Assumptions:" in assumed["detail"]
    bad = df.copy()
    bad.loc[3, "available_at"] = bad.loc[3, "period"] - pd.Timedelta(days=2)
    r = dataset.leakage_check(bad, INFO_COL, previous=df)
    assert r["status"] == "fail" and r["evidence"]["known_before_period_start"] == ["2022-04-01"]
    future = pd.concat([df, pd.DataFrame({"period": [pd.Timestamp("2099-01-01")], "value": [1.0],
                                          "available_at": [pd.Timestamp("2099-02-01")]})], ignore_index=True)
    assert dataset.leakage_check(future, INFO_COL, previous=df)["status"] == "fail"
    restated = df.copy()
    restated.loc[7, "value"] += 50
    rr = dataset.leakage_check(restated, INFO_COL, previous=df)
    assert rr["status"] == "warn" and rr["evidence"]["restated"][0]["period"] == "2022-08-01"
    q = dataset.quality(df, SETTINGS, {"availability": "period end + 0 day(s) (no availability column)"})
    assert q["assumptions"] and next(c for c in q["checks"] if c["check"] == "leakage")["status"] == "pass"


def test_drivers_are_never_back_filled_and_carry_their_availability(monkeypatch: pytest.MonkeyPatch) -> None:
    target = _frame(24)
    drv = _frame(24).iloc[4:].drop(index=[10]).reset_index(drop=True)  # starts 4 months late, one hole
    drv["value"] = np.arange(len(drv), dtype=float) + 1
    monkeypatch.setattr(dataset, "check_target", lambda db, t: t)
    monkeypatch.setattr(dataset, "series", lambda db, t, lag=0: (drv.copy(), {}))
    out = dataset.with_drivers("x", target, [{"label": "Rigs", "table": "s.t"}])
    assert len(out) == 20 and out["period"].iloc[0] == target["period"].iloc[4]  # trimmed, not back-filled
    assert out.attrs["driver_uncovered_months"] == 4
    hole = out["period"] == pd.Timestamp("2022-11-01")
    assert bool(out.loc[hole, "drv_filled:Rigs"].iloc[0]) and out.loc[hole, "drv:Rigs"].iloc[0] == 6.0
    checks = dataset.driver_checks(out, SETTINGS)
    assert checks[0]["check"] == "driver_coverage" and checks[0]["status"] == "warn"
    # a stored frame keeps its driver columns as stored
    again = dataset.with_drivers("x", out, [{"label": "Rigs", "table": "s.t"}])
    assert again["drv:Rigs"].tolist() == out["drv:Rigs"].tolist()


def test_a_driver_value_not_known_at_the_origin_is_not_used() -> None:
    df = _frame(24)
    df["drv:Rigs"] = np.arange(24, dtype=float)
    df["drv_at:Rigs"] = df["available_at"]
    df.loc[20:, "drv_at:Rigs"] = pd.Timestamp("2030-01-01")  # published long after
    y, d, note = engines.pit_frame(df, df["available_at"].iloc[23])
    assert len(y) == 24 and d["drv:Rigs"].iloc[20:].tolist() == [19.0] * 4
    assert note["driver_values_not_yet_known"] == 4


# ----------------------------------------------------------------------------------------------- 3. backtest by date


def test_backtest_scores_forecasts_against_their_own_target_months() -> None:
    df = _frame(36)
    df["value"] = np.arange(36, dtype=float) * 10 + 100  # each month has a distinct value
    df.loc[20, "available_at"] = df["period"].iloc[25] + pd.offsets.MonthEnd(0)  # month 20 arrives late
    bt = engines.backtest("naive", df, 3)
    o = 24  # the first rolling origin (36 months, horizon 3); month 20 is not known there yet
    origin = df["period"].iloc[o].date().isoformat()
    rows = [r for r in bt["rows"] if r["origin"] == origin]
    assert rows, "the origin after the late month is backtested"
    for r in rows:
        k = r["step"]
        assert r["target"] == df["period"].iloc[o + k].date().isoformat()
        assert r["actual"] == df["value"].iloc[o + k]
        # naive from the last period known at the origin (month 19), not from a later row position
        assert r["forecast"] == df["value"].iloc[19]
    gate = next(g for g in bt["gate"] if g["origin"] == origin)
    assert gate["last_training_period"] == df["period"].iloc[19].date().isoformat()
    assert df["period"].iloc[21].date().isoformat() in gate["excluded_after_late_period"]


def test_imputed_months_are_never_scored_as_actuals() -> None:
    df, _ = dataset.calendar(_frame(36).drop(index=[30]).reset_index(drop=True), "impute")
    bt = engines.backtest("naive", df, 3)
    imputed = df.loc[df["imputed"], "period"].dt.date.astype(str).tolist()
    assert imputed and all(r["target"] not in imputed for r in bt["rows"] + bt["holdout"]["rows"])


# ----------------------------------------------------------------------------------------------- 4. pinned official refits


def _y(df: pd.DataFrame) -> pd.Series:
    return pd.Series(df["value"].to_numpy(dtype=float), index=df["period"])


@pytest.mark.parametrize("engine", ["auto_ets", "auto_arima", "auto_theta"])
def test_an_official_refit_keeps_the_approved_form(engine: str) -> None:
    trained = _frame(40, seasonal=True)
    pinned, _ = engines.fit_predict(engine, _y(trained), 6)
    approved = engines.model_form(engine, pinned)
    # newer data that would make the automatic search choose differently: a flat, noisy series
    rng = np.random.default_rng(11)
    newer = _frame(44)
    newer["value"] = 1500 + rng.normal(0, 40, 44)
    m, fc, rec = engines.refit_checked(engine, _y(newer), 6, pinned, {"season_length": 12})
    assert engines.model_form(engine, m) == approved and rec["form_hash"] == rec["approved_form_hash"]
    assert rec["form_changes"] == [] and rec["sanity_problems"] == [] and len(fc) == 6
    # a pickle from before forms were recorded: the approved form is read back from the fitted statsforecast model
    old = pickle.loads(pickle.dumps(pinned))
    old.spec = {}
    assert engines.model_form(engine, old) == approved


def test_an_official_refit_with_another_form_is_refused() -> None:
    df = _frame(40)
    pinned, _ = engines.fit_predict("gbm_lags", _y(df), 3)
    pinned.L = pinned.L + 1  # the approved version used another lag count than the refit will
    approved = engines.model_form("gbm_lags", pinned)
    m = engines.refit("gbm_lags", _y(df), 3, pinned)
    assert engines._same_form("gbm_lags", approved, engines.model_form("gbm_lags", m), 3) == []
    other = {**approved, "lags": approved["lags"] + 2}
    assert engines._same_form("gbm_lags", other, engines.model_form("gbm_lags", m), 3)
    drv = pd.DataFrame({"drv:Rigs": np.linspace(1, 2, 40)})
    pd_, _ = engines.fit_predict("gbm_drivers", _y(df), 3, drv)
    with pytest.raises(engines.RefitRefused, match="drivers"):
        engines.refit_checked("gbm_drivers", _y(df), 3, pd_, None, pd.DataFrame({"drv:Wells": np.linspace(1, 2, 40)}))


def test_sanity_bounds_refuse_nan_sign_flips_and_explosions() -> None:
    hist = pd.Series([100.0, 120.0, 110.0])
    idx = pd.date_range("2025-01-01", periods=2, freq="MS")

    def fc(*means: float) -> pd.DataFrame:
        return pd.DataFrame({"mean": means, "lo80": 0.0, "hi80": 1.0, "lo95": 0.0, "hi95": 1.0}, index=idx)

    assert engines.sanity(fc(105, 130), hist, 3) == []
    assert "NaN" in engines.sanity(fc(np.nan, 130), hist, 3)[0]
    assert "never negative" in engines.sanity(fc(-5, 130), hist, 3)[0]
    assert "3×" in engines.sanity(fc(105, 400), hist, 3)[0]
    assert engines.sanity(fc(105, 400), hist, 4) == []  # the multiple is configurable
    assert engines.sanity(fc(-5, 10), pd.Series([-1.0, 5.0]), 3) == []  # a target that was negative may be forecast negative
    assert forecasts.max_multiple({"refit_max_multiple": 5}, {"refit_max_multiple": 4}) == 5.0
    assert forecasts.max_multiple({}, {"refit_max_multiple": 4}) == 4.0
    assert forecasts.max_multiple({}, {}) == forecasts.DEFAULT_MAX_MULTIPLE


def test_a_refit_that_breaks_the_bounds_is_refused() -> None:
    df = _frame(36)
    pinned, _ = engines.fit_predict("naive", _y(df), 3)
    with pytest.raises(engines.RefitRefused, match="sanity"):
        engines.refit_checked("naive", _y(df), 3, pinned, None, None, max_multiple=0.5)


# ----------------------------------------------------------------------------------------------- 5. complete step models


def test_gbm_refuses_a_horizon_it_has_no_step_model_for() -> None:
    df = _frame(18)
    with pytest.raises(ValueError, match="horizon is 12"):
        engines.fit_predict("gbm_lags", _y(df), 12)
    drv = pd.DataFrame({"drv:Rigs": np.linspace(1, 2, 18)})
    with pytest.raises(ValueError, match="horizon is 12"):
        engines.fit_predict("gbm_drivers", _y(df), 12, drv)
    m, _ = engines.fit_predict("gbm_lags", _y(df), 3)
    assert len(m.models) == 3
    with pytest.raises(ValueError, match="No step model"):
        m.predict(4)
    pinned, _ = engines.fit_predict("gbm_lags", _y(_frame(36)), 3)
    with pytest.raises(engines.RefitRefused, match="refitting failed"):
        engines.refit_checked("gbm_lags", _y(df), 12, pinned)


# ----------------------------------------------------------------------------------------------- 6 and 7. the run itself


class FakeStore:
    """platform_store for run_forecast: transactions are buffered and only become visible on a clean commit."""

    def __init__(self, tmp_path: Any, frame: pd.DataFrame, mv: dict[str, Any], fail_value_at: int | None = None) -> None:
        self.runs: list[dict[str, Any]] = []
        self.values: list[tuple] = []
        self.audit: list[dict[str, Any]] = []
        self.events: list[str] = []
        self.fail_value_at = fail_value_at
        self.tmp = tmp_path
        ds_path = tmp_path / "train.csv"
        frame.to_csv(ds_path, index=False)
        self.ds = {"id": 1, "data_version": "trained", "path": str(ds_path), "last_period": "2024-12-01"}
        self.mv = mv
        self.spec = {"id": 1, "tenant_id": "t", "config": {"horizon_months": 3, "approval_tier": 2, "target": {"unit": "bbl"},
                                                           "drivers": [{"label": "Rigs", "table": "s.t"}]}}

    def q(self, sql: str, args: tuple | list = (), one: bool = False) -> Any:
        s = " ".join(sql.split())
        if s.startswith("SELECT * FROM pi_spec"):
            return self.spec
        if s.startswith("SELECT * FROM pi_model_version"):
            return {"spec_id": 1, **self.mv}  # a version of this specification (FF-PF-01 checks it)
        if s.startswith("SELECT spec_id FROM pi_dataset"):
            return {"spec_id": 1}
        if s.startswith("SELECT id FROM pi_forecast_run WHERE tenant_id=%s AND official AND publication_status"):
            return []  # no earlier run waiting for publication (FF-PF-05's retry)
        if s.startswith("SELECT * FROM pi_dataset WHERE id"):
            return self.ds
        if "nextval" in s:
            return {"id": 41}
        if s.startswith("SELECT * FROM pi_dataset WHERE tenant_id"):
            return None
        if s.startswith("INSERT INTO pi_dataset"):
            return {"id": 2, "data_version": args[2], "path": args[6]}
        raise AssertionError(f"unexpected query outside the transaction: {s[:80]}")

    @contextmanager
    def tx(self):  # noqa: ANN201
        runs, values, fake = [], [], self

        class Cur:
            last: Any = None

            def execute(self, sql: str, args: tuple = ()) -> None:
                s = " ".join(sql.split())
                if s.startswith("INSERT INTO pi_forecast_run"):
                    fake.events.append("insert_run")
                    cols = ["id", "tenant_id", "spec_id", "model_version_id", "deployment_id", "prediction_as_of", "data_version",
                            "official", "created_by", "model_artifact", "dataset_id", "refit"]
                    runs.append(dict(zip(cols, args)))
                    self.last = runs[-1]
                elif s.startswith("INSERT INTO pi_forecast_value"):
                    if fake.fail_value_at is not None and len(values) == fake.fail_value_at:
                        raise RuntimeError("connection lost")
                    values.append(args)
                elif s.startswith("ALTER TABLE"):
                    pass
                else:
                    raise AssertionError(s[:80])

            def fetchone(self) -> Any:
                return self.last

        yield Cur()
        self.runs += runs  # committed only when the block ended without an exception
        self.values += values


@pytest.fixture
def run_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Any):  # noqa: ANN201
    def make(fail_value_at: int | None = None, drivers_now: float = 0.0) -> FakeStore:
        trained = _frame(36)
        trained["drv:Rigs"] = np.linspace(10, 20, 36)
        pinned, _ = engines.fit_predict("gbm_drivers", _y(trained), 3, trained[["drv:Rigs"]])
        art = tmp_path / "model.pkl"
        sha = engines.save(pinned, str(art))
        mv = {"id": 7, "engine": "gbm_drivers", "version_label": "v1.1", "artifact_path": str(art), "params": {},
              "artifact_sha256": sha,
              "evidence": {"dataset_id": 1}}
        fs = FakeStore(tmp_path, trained, mv, fail_value_at)
        today = _frame(37)
        monkeypatch.setattr(dataset, "DATA_ROOT", tmp_path)
        monkeypatch.setattr(dataset, "check_target", lambda db, t: t)
        drv = today[["period", "value", "available_at"]].copy()
        drv["value"] = np.linspace(10, 20, 37) + drivers_now
        monkeypatch.setattr(dataset, "series", lambda db, t, lag=0: (
            (drv.copy(), {}) if t.get("label") == "Rigs" else (today.copy(), dict(INFO_COL))))
        monkeypatch.setattr(store, "q", fs.q)
        monkeypatch.setattr(store, "tx", fs.tx)
        monkeypatch.setattr(store, "settings", lambda tid: dict(SETTINGS))
        monkeypatch.setattr(store, "audit", lambda tid, actor, action, *a, **k: fs.audit.append({"action": action, "detail": a[-1]}))
        monkeypatch.setattr(forecasts.governance, "expire_deployments", lambda tid: None)
        monkeypatch.setattr(forecasts.governance, "need", lambda *a, **k: None)
        monkeypatch.setattr(forecasts, "active_deployment", lambda tid, sid: {"id": 3, "model_version_id": 7, "expires_at": "2999-01-01"})
        monkeypatch.setattr(forecasts, "_publish", lambda tenant, rid: fs.events.append("publish"))
        from auto_ontology.server.predict import explain

        monkeypatch.setattr(explain, "ensure", lambda: None)
        monkeypatch.setattr(explain, "enqueue", lambda tid, rid: fs.events.append("enqueue"))
        real_save = engines.save

        def save(model: Any, path: str) -> str:
            fs.events.append("artifact")
            return real_save(model, path)

        monkeypatch.setattr(engines, "save", save)
        return fs

    return make


def test_an_official_run_is_written_in_one_transaction_after_its_artifact(run_env: Any) -> None:
    fs = run_env()
    tenant = SimpleNamespace(tenant_id="t", catalog_database="x")
    run = forecasts.run_forecast(tenant, "operator", 1)
    assert fs.events[:2] == ["artifact", "insert_run"] and fs.events[-1] == "publish"
    assert len(fs.runs) == 1 and len(fs.values) == 3 and run["id"] == 41
    rec = __import__("json").loads(fs.runs[0]["refit"])
    assert rec["form_hash"] == rec["approved_form_hash"] and len(rec["artifact_sha256"]) == 64
    assert rec["approved_form"]["drivers"] == ["Rigs"] and rec["refit_form"]["steps"] == 3


def test_a_crash_while_writing_values_leaves_no_partial_run(run_env: Any) -> None:
    fs = run_env(fail_value_at=1)
    tenant = SimpleNamespace(tenant_id="t", catalog_database="x")
    with pytest.raises(RuntimeError, match="connection lost"):
        forecasts.run_forecast(tenant, "operator", 1)
    assert fs.runs == [] and fs.values == [] and "publish" not in fs.events and "enqueue" not in fs.events


def test_the_run_keeps_its_drivers_and_they_are_in_the_data_version(run_env: Any) -> None:
    tenant = SimpleNamespace(tenant_id="t", catalog_database="x")
    fs = run_env()
    forecasts.run_forecast(tenant, "operator", 1)
    stored = dataset.load_dataset(next(p for p in (fs.tmp / "t" / "datasets").iterdir()))
    assert {"drv:Rigs", "drv_at:Rigs", "drv_filled:Rigs", "imputed"} <= set(stored.columns)
    first = fs.runs[0]["data_version"]
    fs2 = run_env(drivers_now=1.0)  # the same target, other driver values
    forecasts.run_forecast(tenant, "operator", 1)
    assert fs2.runs[0]["data_version"] != first


def test_old_datasets_without_the_new_columns_still_load(tmp_path: Any) -> None:
    p = tmp_path / "old.csv"
    _frame(12)[["period", "value", "available_at", "rows", "days_observed"]].to_csv(p, index=False)
    df = dataset.load_dataset(str(p))
    assert len(df) == 12 and "imputed" not in df.columns
    q = dataset.quality(df, SETTINGS, {})
    assert q["status"] in ("pass", "warn")


def test_a_monthly_table_keeps_its_last_month(monkeypatch: Any) -> None:
    """A table with one row per month dated on the 1st holds whole months: its last month is not cut as partial, while a
    daily flow that stops early in its last month still is."""
    monthly = [{"d": f"2026-{m:02d}-01", "v": 100.0 + m, "n": 1} for m in range(1, 11)]
    target = {"date_column": "period_month", "measure_column": "v", "aggregation": "sum", "table": "s.t",
              "semantics": "flow", "per_day": False}
    monkeypatch.setattr(dataset.tenantdb, "query", lambda db, sql: monthly)
    df, info = dataset.series("db", target)
    assert str(df["period"].iloc[-1].date()) == "2026-10-01" and "dropped_partial_period" not in info
    daily = [{"d": f"2026-09-{d:02d}", "v": 1.0, "n": 1} for d in range(1, 31)] + [{"d": "2026-10-02", "v": 1.0, "n": 1}]
    monkeypatch.setattr(dataset.tenantdb, "query", lambda db, sql: daily)
    df, info = dataset.series("db", target)
    assert str(df["period"].iloc[-1].date()) == "2026-09-01" and info["dropped_partial_period"] == "2026-10"
