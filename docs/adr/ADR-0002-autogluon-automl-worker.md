# ADR-0002 — AutoGluon TimeSeries as the AutoML engine, in its own worker

**Date:** 18 Nov 2026 · **Status:** accepted (product owner asked for AutoGluon, 18 Nov 2026) · **Outline:** §8.2, §10.3 (`python_ml`), §12.3, Appendix A §I

## Context
The prediction engine (`auto_ontology/server/predict/engines.py`) already listed an `autogluon` slot as "not installed".
AutoGluon TimeSeries 1.6.3 (Apache-2.0, released 18 Sep 2026) cannot be installed into the API's environment: it caps
`coreforecast<0.0.17`, which forces `statsforecast<2.1.1`, while the API pins `statsforecast>=2.1.1`. Downgrading
StatsForecast would risk changing the fitted form of approved statistical forecasts, whose official refits are refused
when the form changes (`refit_checked`). It also pulls torch, Lightning and GluonTS (about 150 packages).

## Decision
- AutoGluon runs in **`workers/automl/`**: its own locked environment (`uv.lock`), its own image, one endpoint
  `POST /fit_predict` (dates + values in; mean, 80 % and 95 % quantile bounds and the model form out) and `GET /health`.
- **Local models only**: SeasonalNaive, ETS, Theta, DirectTabular, RecursiveTabular, plus AutoGluon's weighted ensemble.
  No Chronos/TimesFM, which download pretrained weights, so it runs air-gapped. CPU torch on Linux.
- Fixed seed (7), fixed quantile levels, a time limit per fit (`AUTOML_TIME_LIMIT`, default 60 s).
- **Isolation** (the outline's `python_ml` sandbox class): internal Docker network reachable only from the backend (no
  route out), read-only root filesystem, `/tmp` tmpfs scratch removed after every fit, uid 10001, all capabilities
  dropped, `no-new-privileges`, CPU/memory/pids limits. It receives no identifiers and no credentials.
- In the API, `AutoGluonEngine` is a client; the engine is available only when `AUTOML_URL` answers and the series has
  24+ periods. Backtests, the point-in-time gate, sanity bounds, four-eyes approval and publication are unchanged:
  AutoGluon is one more candidate, it does not publish anything.
- **Official refit**: the approved form is `{best_model, models}`; a refit trains exactly those models and is refused if
  the best model changes (fail-closed, like the other engines).

## Rejected
- Installing AutoGluon in the API environment (dependency conflict above; image size).
- Downgrading StatsForecast (risk to approved forecasts' forms).
- FLAML / other AutoML libraries: the product owner chose AutoGluon.

## Consequences and rollback
- The image is large (torch). The worker is optional: without `AUTOML_URL` the engine shows as unavailable and nothing
  else changes. Rollback: remove the `automl` service and `AUTOML_URL`.
- Observed (18 Nov 2026): Theta did not train in any run (the form lists only the models that trained); on a
  noise-free series ETS fits exactly and the 80 %/95 % bands collapse onto the mean. Both are reported, not hidden.
- Not yet done: MLflow logging of the worker's leaderboard, a Helm template for the worker, GPU profile.
