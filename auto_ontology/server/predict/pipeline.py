"""The experiment pipeline: dataset → quality gate → model router → backtests → robustness and explanations →
model versions with evidence → MLflow lineage. Runs in the background; every step is recorded on the experiment.

Nothing here approves, deploys or promotes anything: a finished experiment leaves candidate model versions that a
person must submit, validate and approve (governance.py). A better score never goes live by itself.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from auto_ontology.server import tenancy

from . import dataset, engines, policy, risk, store, tracking
from .forecasts import target_hash

logger = logging.getLogger(__name__)
MLRUNS = Path(os.environ.get("PREDICT_DATA_DIR", "/data/predict")) / "mlruns"


def _step(exp_id: int, name: str, status: str, detail: str, data: dict | None = None) -> None:
    store.q("UPDATE pi_experiment SET steps = steps || %s::jsonb WHERE id=%s",
            (store.j([{"step": name, "status": status, "detail": detail, "at": datetime.now(timezone.utc).isoformat(),
                       **({"data": data} if data else {})}]), exp_id))


# Default acceptance criteria (a specification can set its own): beat the best simple baseline a little, stay close to
# it on the holdout, keep the 80% interval honest and the average error small.
DEFAULT_ACCEPTANCE = {"min_improvement_vs_baseline": 0.02, "holdout_tolerance": 0.10, "max_coverage_gap": policy.MAX_COVERAGE_GAP, "max_abs_bias": 0.08}


def acceptance(spec_cfg: dict[str, Any], ev: dict[str, Any], best_baseline: dict[str, Any] | None) -> dict[str, Any]:
    """The acceptance criteria fixed in the specification, checked against this version's evidence."""
    a = {**DEFAULT_ACCEPTANCE, **(spec_cfg.get("acceptance") or {})}
    imp = float(a["min_improvement_vs_baseline"])
    tol = float(a["holdout_tolerance"])
    # new evaluations never allow more than ±10 points, also for a specification stored with a wider tolerance
    cov_gap = min(float(a["max_coverage_gap"]), policy.MAX_COVERAGE_GAP)
    max_bias = float(a["max_abs_bias"])
    roll, hold = ev["backtest"]["rolling"], ev["backtest"]["holdout"]
    crit = []
    if best_baseline:
        b_roll, b_hold = best_baseline["rolling"].get("wape"), best_baseline["holdout"].get("wape")
        crit.append({"criterion": f"Rolling WAPE at least {imp:.0%} better than the best baseline", "required": b_roll * (1 - imp) if b_roll is not None else None,
                     "observed": roll.get("wape"), "pass": roll.get("wape") is not None and b_roll is not None and roll["wape"] <= b_roll * (1 - imp)})
        if tol > 0:
            crit.append({"criterion": f"Holdout WAPE at most {tol:.0%} worse than the best baseline's", "required": b_hold * (1 + tol) if b_hold is not None else None,
                         "observed": hold.get("wape"), "pass": hold.get("wape") is not None and b_hold is not None and hold["wape"] <= b_hold * (1 + tol)})
        else:
            crit.append({"criterion": "Holdout WAPE no worse than the best baseline's", "required": b_hold, "observed": hold.get("wape"),
                         "pass": hold.get("wape") is not None and b_hold is not None and hold["wape"] <= b_hold})
    c80 = roll.get("coverage80")
    crit.append({"criterion": f"80% interval covers 80% ± {cov_gap:.0%} of outcomes", "required": 0.8, "observed": c80,
                 "pass": c80 is not None and round(abs(c80 - 0.8), 9) <= cov_gap})
    crit.append({"criterion": f"Absolute bias at most {max_bias:.0%}", "required": max_bias, "observed": roll.get("bias"),
                 "pass": roll.get("bias") is not None and abs(roll["bias"]) <= max_bias})
    # the interval levels this prediction relies on need backtest support (PF-P1-02): thin or unavailable is not met, so
    # production needs more history or a named override with a reason; 80% by default, a material use can add 95%
    if int(spec_cfg.get("approval_tier", 2)) >= 2 and "backtest_rows" in ev and spec_cfg.get("horizon_months"):
        sup = engines.interval_support(ev["backtest_rows"], int(spec_cfg["horizon_months"]))
        for lv in spec_cfg.get("required_interval_levels") or [80]:
            s = sup[str(lv)]
            crit.append({"criterion": f"{lv}% interval backtested on at least {s['min_origins']} origins per forecast month",
                         "required": s["min_origins"], "observed": s["origins_per_month"], "pass": s["status"] == "supported"})
    # the model risk checks (risk.py): a check outside the policy fails its criterion
    crit += risk.criteria(ev.get("risk") or [])
    tier = int(spec_cfg.get("approval_tier", 2))
    return {"criteria": crit, "all_pass": all(risk.criterion_met(c, tier) for c in crit)}


def run(exp_id: int) -> None:
    exp = store.q("SELECT * FROM pi_experiment WHERE id=%s", (exp_id,), one=True)
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s", (exp["spec_id"],), one=True)
    tenant_id = exp["tenant_id"]
    tenant = next(t for t in tenancy.all_tenants() if t.tenant_id == tenant_id)
    cfg = spec["config"]
    settings = store.settings(tenant_id)
    h = int(cfg["horizon_months"])
    # claim it (FF-PF-17): one process runs an experiment, and keeps saying so while it does
    if not store.q("UPDATE pi_experiment SET status='running', runner=%s, heartbeat_at=now() WHERE id=%s "
                   "AND status='queued' RETURNING id", (RUNNER, exp_id), one=True):
        return
    alive = threading.Event()
    threading.Thread(target=_heartbeat, args=(exp_id, alive), daemon=True).start()
    try:
        # 1. point-in-time feature frame and quality gate: the target on a full monthly calendar (a missing month is
        # filled by interpolation and recorded), then the drivers with their availability (never back-filled); the
        # stored frame — target and drivers — is what the data version hashes, so a run can be reproduced from it
        lag = int(cfg.get("availability_lag_days", 0))
        target = dataset.check_target(tenant.catalog_database, cfg["target"])
        df, info = dataset.series(tenant.catalog_database, target, lag)
        prev = store.q("SELECT path FROM pi_dataset WHERE tenant_id=%s AND spec_id=%s ORDER BY id DESC LIMIT 1",
                       (tenant_id, spec["id"]), one=True)
        try:
            previous = dataset.load_dataset(prev["path"]) if prev else None
        except Exception:  # noqa: BLE001 — without a readable earlier snapshot the restatement check is an assumption
            previous = None
        qual = dataset.quality(df, settings, info, previous=previous)
        df, imputation = dataset.calendar(df, "impute") if len(df) else (df, {"policy": "impute", "periods": []})
        if imputation["periods"]:
            info = {**info, "imputation": imputation}
        drivers_cfg = cfg.get("drivers") or []
        if drivers_cfg:
            df = dataset.with_drivers(tenant.catalog_database, df, drivers_cfg, lag)
            qual = dataset.add_checks(qual, dataset.driver_checks(df, settings))
        version, path = dataset.store_dataset(tenant_id, spec["id"], df)
        ds = store.q("""INSERT INTO pi_dataset (tenant_id, spec_id, data_version, rows, first_period, last_period, path, quality, quality_status)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                     (tenant_id, spec["id"], version, len(df), df["period"].min().date() if len(df) else None,
                      df["period"].max().date() if len(df) else None, path, store.j({**qual, "source": info}), qual["status"]), one=True)
        store.q("UPDATE pi_experiment SET dataset_id=%s WHERE id=%s", (ds["id"], exp_id))
        _step(exp_id, "dataset", qual["status"], f"{len(df)} months of history; data quality {qual['status']}."
              + (f" {len(imputation['periods'])} missing month(s) filled by interpolation and flagged; they are never scored "
                 "as actuals." if imputation["periods"] else ""),
              {"data_version": version, "checks": [{k: c[k] for k in ("check", "status", "detail")} for c in qual["checks"]],
               "imputed_periods": imputation["periods"], "assumptions": qual.get("assumptions", [])})
        if qual["status"] == "fail" and not cfg.get("override_reason"):
            raise RuntimeError("The data quality gate failed; see the dataset checks.")
        hmax = engines.max_horizon(len(df))
        if h > hmax:
            raise RuntimeError(f"With {len(df)} months of history the longest horizon that can be tested is {hmax} months; "
                               f"this prediction asks for {h}. Shorten the horizon and run it again.")
        # 2. model router
        if drivers_cfg:
            _step(exp_id, "drivers", "pass", "Drivers: " + ", ".join(dataset.driver_label(d) for d in drivers_cfg)
                  + ". At each origin only driver values known then are used; their future values are projected from them.")
        cat = engines.engine_catalog(len(df), len(drivers_cfg))
        wanted = set(cfg.get("engines") or [e.id for e in cat]) | ({"gbm_drivers"} if drivers_cfg else set())
        chosen = [e for e in cat if e.available and (e.baseline or e.id in wanted)]
        _step(exp_id, "router", "pass", f"Monthly forecasting, horizon {h}; {len(chosen)} engines: "
              + ", ".join(e.name for e in chosen) + ".",
              {"engines": [{"id": e.id, "name": e.name, "available": e.available, "note": e.note, "chosen": e in chosen} for e in cat]})
        # 3. backtests, all on one decision clock that the version keeps
        clock = engines.backtest_clock(df, h, cfg.get("forecast_cutoff_days"), measured=bool(target.get("availability_column")))
        results: dict[str, dict[str, Any]] = {}
        for e in chosen:
            bt = engines.backtest(e.id, df, h, clock=clock)
            if not bt["rolling"]:
                _step(exp_id, f"backtest:{e.id}", "warn", f"{e.name}: no usable origins.")
                continue
            results[e.id] = bt
            r = bt["rolling"]
            _step(exp_id, f"backtest:{e.id}", "pass", f"{e.name}: rolling WAPE {r['wape']:.1%} over {len(bt['per_origin'])} origins, "
                  f"holdout WAPE {bt['holdout'].get('wape', float('nan')):.1%}.")
        if not results:
            raise RuntimeError("No engine produced a backtest.")
        baselines = {k: v for k, v in results.items() if next(e for e in cat if e.id == k).baseline}
        best_base_id = min(baselines, key=lambda k: baselines[k]["rolling"]["wape"]) if baselines else None
        best_base = baselines.get(best_base_id) if best_base_id else None
        # 4. models: fit on the whole series, robustness, explanation, acceptance; MLflow lineage
        store.q("UPDATE pi_experiment SET mlflow_experiment=%s WHERE id=%s", (tracking.experiment_name(tenant_id, spec), exp_id))
        y, drv, _ = engines.pit_frame(df, pd.Timestamp.now(tz="UTC").tz_localize(None), clock["days"])
        n_exp = store.q("SELECT count(*) AS n FROM pi_experiment WHERE spec_id=%s AND id<=%s", (spec["id"], exp_id), one=True)["n"]
        art_dir = dataset.DATA_ROOT / tenant_id / "models"
        art_dir.mkdir(parents=True, exist_ok=True)
        made = []
        for k, (eid, bt) in enumerate(sorted(results.items(), key=lambda kv: kv[1]["rolling"]["wape"]), start=1):
            info_e = next(e for e in cat if e.id == eid)
            try:
                model, _ = engines.fit_predict(eid, y, h, drv)
            except Exception as exc:  # noqa: BLE001 — e.g. too little history for a step model at every horizon month
                _step(exp_id, f"model:{eid}", "warn", f"{info_e.name}: not recorded as a version ({exc}).")
                continue
            if eid in ("gbm_lags", "gbm_drivers"):
                # the final model's intervals are calibrated on every rolling error; None where the rank exceeds n
                model.resid_q = {int(s): {int(lv): (tuple(v) if v else None) for lv, v in q.items()} for s, q in bt["conformal"].items()}
            model.forecast_clock = clock
            rob = engines.robustness(eid, y, h, drv) if not info_e.baseline else {}
            expl = engines.explain(eid, model, y)
            ev = {"backtest": {k2: v for k2, v in bt.items() if k2 != "rows"}, "backtest_rows": bt["rows"], "robustness": rob,
                  "explanation": expl, "baseline_reference": best_base_id, "data_version": version, "dataset_id": ds["id"],
                  # the target this version was trained for (FF-PF-03): a run refuses it once the target changed
                  "target_hash": target_hash(cfg),
                  "calibration_n": bt.get("calibration_n") or None, "interval_note": bt.get("interval_note"),
                  **({"driver_features": model.feature_evidence()} if eid == "gbm_drivers" else {})}
            # model risk: overfitting, origin stability, bias by segment, driver dependence, leakage (risk.py)
            ins = risk.in_sample(eid, model, y)
            abl = None
            if eid == "gbm_drivers":
                drv_fam = [f for f in risk.families(expl.get("features") or []) if f["driver"]]
                if drv_fam:
                    abl = risk.ablation(df, h, drv_fam[0]["family"], bt["rolling"].get("wape"), clock)
            ev["in_sample"] = ins
            ev["risk"] = risk.checks(eid, ev, {**DEFAULT_ACCEPTANCE, **(cfg.get("acceptance") or {})}, h, ins, abl)
            acc = acceptance(cfg, ev, best_base) if not info_e.baseline else {"criteria": [], "all_pass": False, "note": "Baseline: reference only."}
            ev["acceptance"] = acc
            _, run_id = tracking.log_training_run(
                tenant_id, spec, exp_id, run_name=info_e.name, engine=eid, baseline=info_e.baseline, data_version=version,
                params={"engine": eid, "horizon": h, "periods": len(df), "form": str(expl.get("form", ""))[:240]},
                backtest=bt, evidence=ev, dataset_path=path, created_by=exp["started_by"])
            mv = store.q("""INSERT INTO pi_model_version (tenant_id, spec_id, experiment_id, version_label, engine, is_baseline, params,
                                                          metrics, evidence, mlflow_run_id, created_by)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                         (tenant_id, spec["id"], exp_id, f"v{n_exp}.{k}", eid, info_e.baseline,
                          store.j({"form": expl.get("form"), "horizon": h, "season_length": 12 if len(y) >= 26 else 1,
                                   "model_form": engines.model_form(eid, model)}),
                          store.j({"rolling": bt["rolling"], "holdout": {k2: v for k2, v in bt["holdout"].items() if k2 != "rows"},
                                   "stability_wape_sd": bt["stability_wape_sd"]}),
                          store.j(ev), run_id, exp["started_by"]), one=True)
            ap = str(art_dir / f"model-{mv['id']}.pkl")
            sha = engines.save(model, ap)
            store.q("UPDATE pi_model_version SET artifact_path=%s, artifact_sha256=%s WHERE id=%s", (ap, sha, mv["id"]))
            tracking.attach_model(tenant_id, run_id, mv["id"], ap)
            for f in expl.get("features", []):
                store.q("INSERT INTO pi_explanation (tenant_id, model_version_id, feature, importance, method, note) VALUES (%s,%s,%s,%s,%s,%s)",
                        (tenant_id, mv["id"], f["feature"], f["importance"], expl["method"], expl["note"]))
            made.append({"id": mv["id"], "engine": eid, "baseline": info_e.baseline, "wape": bt["rolling"]["wape"], "accept": acc["all_pass"]})
        rec = next((m for m in made if not m["baseline"] and m["accept"]), None)
        _step(exp_id, "models", "pass", f"{len(made)} model versions recorded"
              + (f"; recommended for validation: {rec['engine']} (meets every acceptance criterion)." if rec
                 else "; no candidate meets every acceptance criterion yet."), {"models": made, "recommended": rec["id"] if rec else None})
        store.q("UPDATE pi_experiment SET status='done', finished_at=now() WHERE id=%s", (exp_id,))
        store.audit(tenant_id, exp["started_by"], "experiment_finished", "experiment", exp_id, {"models": len(made)})
    except Exception as exc:  # noqa: BLE001
        logger.exception("experiment %s failed", exp_id)
        _step(exp_id, "error", "fail", str(exc)[:500])
        logger.error("Experiment %s failed:\n%s", exp_id, traceback.format_exc())
        # people see a plain sentence; the traceback stays in the service log
        store.q("UPDATE pi_experiment SET status='failed', finished_at=now(), error=%s WHERE id=%s", (str(exc)[:1000], exp_id))
        store.audit(tenant_id, exp["started_by"], "experiment_failed", "experiment", exp_id, {"error": str(exc)[:300]})
    finally:
        alive.set()


# ----------------------------------------------------------------------------------------------- recovery (PF-P2-01)

RUNNER = f"{socket.gethostname()}:{os.getpid()}"
HEARTBEAT_S = 30
STALE = "5 minutes"  # no heartbeat for this long: the process running it is gone
INTERRUPTED = ("Interrupted: the service running this experiment stopped (a restart or a crash) before it finished. "
               "Nothing it had not finished is used; start the experiment again.")


def _heartbeat(exp_id: int, done: threading.Event) -> None:
    while not done.wait(HEARTBEAT_S):
        try:
            store.q("UPDATE pi_experiment SET heartbeat_at=now() WHERE id=%s AND status='running' RETURNING id", (exp_id,))
        except Exception:  # noqa: BLE001 — a missed beat is retried on the next one
            logger.debug("heartbeat of experiment %s failed", exp_id, exc_info=True)


def recover() -> dict[str, int]:
    """Experiments a stopped process left (any process sharing this store): a running one without a heartbeat for
    ``STALE`` is marked failed, said plainly and audited; a queued one nobody claimed for a minute is started here.
    Model versions an interrupted experiment already recorded stay as they are (each was written whole)."""
    gone = store.q(f"""UPDATE pi_experiment SET status='failed', finished_at=now(), error=%s
                        WHERE status='running' AND coalesce(heartbeat_at, started_at) < now() - interval '{STALE}'
                        RETURNING id, tenant_id, started_by""", (INTERRUPTED,))
    for e in gone:
        _step(e["id"], "error", "fail", INTERRUPTED)
        store.audit(e["tenant_id"], "system", "experiment_interrupted", "experiment", e["id"], {"by": e["started_by"]})
    waiting = store.q("SELECT id FROM pi_experiment WHERE status='queued' AND started_at < now() - interval '1 minute'")
    for e in waiting:
        threading.Thread(target=run, args=(e["id"],), daemon=True).start()
    return {"interrupted": len(gone), "restarted": len(waiting)}


_stop = threading.Event()


def _loop() -> None:
    while not _stop.wait(60):
        try:
            recover()
        except Exception:  # noqa: BLE001 — tried again in a minute
            logger.warning("experiment recovery failed", exc_info=True)


def start_worker() -> None:
    """At start-up at once (what a stopped process left), then every minute."""
    _stop.clear()
    try:
        store.ensure()
        recover()
    except Exception:  # noqa: BLE001
        logger.warning("experiment recovery at start-up failed", exc_info=True)
    threading.Thread(target=_loop, daemon=True, name="predict-experiment-recovery").start()


def stop_worker() -> None:
    _stop.set()


def start(tenant_id: str, spec_id: int, actor: str, reason: str | None = None, status: str = "queued") -> dict[str, Any]:
    exp = store.q("INSERT INTO pi_experiment (tenant_id, spec_id, status, started_by, reason) VALUES (%s,%s,%s,%s,%s) RETURNING *",
                  (tenant_id, spec_id, status, actor, reason), one=True)
    store.audit(tenant_id, actor, "experiment_started" if status == "queued" else "experiment_proposed", "experiment", exp["id"], {"reason": reason})
    if status == "queued":
        threading.Thread(target=run, args=(exp["id"],), daemon=True).start()
    return exp
