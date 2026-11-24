"""The AutoML worker: AutoGluon TimeSeries behind one internal endpoint (ADR-0002).

It receives a monthly series (dates and values only: no identifiers, no credentials), fits AutoGluon with local models
only (no pretrained weights are downloaded, so it runs offline) and returns the mean and the 80% / 95% quantile bounds
for the horizon, plus the model form an official refit must keep. It holds no state between calls and has no network
route out (docker-compose: internal network, read-only filesystem, scratch in /tmp only)."""

from __future__ import annotations

import os
import shutil
import tempfile
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Frontier AutoML worker")

# Local, CPU-friendly models only: statistical baselines and the tabular (LightGBM) learners. No Chronos/TimesFM:
# those download pretrained weights, which an air-gapped deployment cannot do.
MODELS = ("SeasonalNaive", "ETS", "Theta", "DirectTabular", "RecursiveTabular")
QUANTILES = (0.025, 0.1, 0.5, 0.9, 0.975)  # lo95, lo80, median, hi80, hi95
SEED = 7
MAX_POINTS = 600
TIME_LIMIT = int(os.environ.get("AUTOML_TIME_LIMIT", "60"))


class FitIn(BaseModel):
    dates: list[str] = Field(min_length=12, max_length=MAX_POINTS)
    values: list[float] = Field(min_length=12, max_length=MAX_POINTS)
    h: int = Field(ge=1, le=36)
    # an official refit: train exactly these models again (the approved form), nothing else
    models: list[str] | None = None


def _hyperparameters(models: list[str] | None) -> dict[str, dict]:
    chosen = list(models) if models else list(MODELS)
    unknown = [m for m in chosen if m not in MODELS]
    if unknown:
        raise HTTPException(422, f"Unknown or disallowed models: {unknown}")
    return {m: {} for m in chosen}


@app.get("/health")
def health() -> dict[str, Any]:
    import autogluon.timeseries as agts

    return {"ok": True, "autogluon": agts.__version__, "models": list(MODELS), "time_limit_s": TIME_LIMIT}


@app.post("/fit_predict")
def fit_predict(body: FitIn) -> dict[str, Any]:
    from autogluon.timeseries import TimeSeriesDataFrame, TimeSeriesPredictor

    if len(body.dates) != len(body.values):
        raise HTTPException(422, "dates and values differ in length")
    ds = pd.to_datetime(body.dates)
    if not ds.is_monotonic_increasing or ds.has_duplicates:
        raise HTTPException(422, "dates must be increasing and unique")
    df = pd.DataFrame({"item_id": "s", "timestamp": ds, "target": body.values})
    tsdf = TimeSeriesDataFrame.from_data_frame(
        df, id_column="item_id", timestamp_column="timestamp"
    )
    work = tempfile.mkdtemp(prefix="ag-", dir="/tmp" if os.path.isdir("/tmp") else None)
    try:
        p = TimeSeriesPredictor(
            prediction_length=body.h,
            freq="MS",
            target="target",
            path=work,
            quantile_levels=list(QUANTILES),
            eval_metric="WQL",
            verbosity=0,
        )
        p.fit(
            tsdf,
            hyperparameters=_hyperparameters(body.models),
            time_limit=TIME_LIMIT,
            random_seed=SEED,
            enable_ensemble=True,
        )
        fc = p.predict(tsdf, random_seed=SEED).loc["s"]
        board = p.leaderboard(silent=True)
        trained = sorted(m for m in board["model"] if m in MODELS)
        best = p.model_best
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {
        "dates": [d.date().isoformat() for d in fc.index],
        "mean": fc["mean"].tolist(),
        "lo80": fc["0.1"].tolist(),
        "hi80": fc["0.9"].tolist(),
        "lo95": fc["0.025"].tolist(),
        "hi95": fc["0.975"].tolist(),
        "form": {"engine": "autogluon", "best_model": best, "models": trained},
        "leaderboard": [
            {"model": r["model"], "score_val": float(r["score_val"])}
            for _, r in board.iterrows()
        ],
    }
