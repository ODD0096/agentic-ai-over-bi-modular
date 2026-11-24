# Repo engine capability map (master fix prompt, deliverable 2)

Status: 12 Nov 2026, branch `feat/pp-w01`. Statuses use the engine-reuse prompt's exact words. "Tested" means the suite
was **run** on this branch today; "data" means the live stack, read-only.

| Capability | Source (public API) | Tests run here | Live data for Qarnet | Status |
|---|---|---|---|---|
| Three statements (P&L, BS, CF, working capital, facilities, hashes) | `modules/budgeting_fpa/engine/statements.py` (`check_period`, `kpi_value`, `input_hash`, `result_hash`, …) via `auto_ontology/server/fpa/model.py` (`build_input`, `run`, `kpis`, `statements`) | `engine/tests/test_statements.py` 17 tests — pass | contract entities all readable, DQ-01…13 PASS (`docs/data/FINANCE_DATA_PRODUCTS_READINESS.md`) | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Budget, spread, targets reconciliation, commitments, variance bridge | `engine/budget.py` (`spread`, `reconcile_targets`, `availability`, `match_commitments`, `variance_bridge`, `materiality`); `fpa/plans.py`, `fpa/variance.py`, `fpa/control.py` | `test_budget.py` 27 — pass | FY2026 approved budget 708 lines; FY2027 draft **0 lines** | `ENGINE_IMPLEMENTED_AND_TESTED`; FY2027 budget `ENGINE_AVAILABLE_DATA_NOT_READY` |
| Typed formulas and units | `engine/formula.py` (`parse_unit`, `compile_model`, `evaluate`) | `test_formula.py` 9 — pass | — | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Scenarios (immutable branches, preview vs save, compare, constraints) | `engine/scenario.py` (`preview`, `compare`, `evaluate_constraints`); `fpa/scenarios.py` (`preview`, `save`, `compare`, `driver_register`, `driver_test`, `driver_record`) | `test_scenario.py` 7 — pass | Upside/Downside saved on the working forecast (draft) | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Sensitivity (1-/2-way, stress) | `engine/sensitivity.py` | `test_sensitivity.py` 3 — pass | — | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Monte Carlo (seeded, correlated) | `engine/montecarlo.py` | `test_montecarlo.py` 7 — pass | — | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Constrained optimisation (scipy/HiGHS, engine re-check) | `engine/optimize.py` | `test_optimize.py` 6 — pass | — | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Workforce roll-forward, HR privacy | `engine/workforce.py`; `fpa/workforce.py` | `test_workforce.py` 4 — pass; DQ-10/10b live PASS | 462 headcount rows | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Hard finance controls (gates) | `fpa/controls.py` `CHECKS` (cutoff closed, BS balances, cash ties, closed periods, FTE, publish hash, HR privacy …) | covered by `modules/budgeting_fpa/tests` (run in the closing gate) | — | `ENGINE_SOURCE_PRESENT` until that run |
| Predictive Intelligence (backtests, governance, intervals, SHAP, tracking) | `auto_ontology/server/predict/{engines,pipeline,forecasts,governance,explain,tracking}.py` | `predict/tests` 62 — pass | **Qarnet: 0 model versions, 0 runs** (`fpa/forecast.readiness` → `NO_MODEL`) | engine `ENGINE_IMPLEMENTED_AND_TESTED`; Qarnet `ENGINE_AVAILABLE_DATA_NOT_READY` |
| Official forecast / outlook readiness | **new**: `fpa/forecast.py` `readiness`, `classify_readiness`; `GET /api/fpa/forecast/readiness` | `tests/test_fpa_forecast_readiness.py` 6 — pass | Qarnet `NO_MODEL`, Cedarline `NO_MODEL`, Azirra and Sahra `OFFICIAL_RUN_NOT_RELEASED` | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Metric registry | `auto_ontology/server/metrics/` + `modules/budgeting_fpa/metrics.yaml` (13 metrics) | DQ-16 live PASS (0 conflicts) | version 1 only, 0 stored versions | `ENGINE_IMPLEMENTED_AND_TESTED` |
| Work runtime, gates, ledger, post-gate review | `auto_ontology/server/work/` | run in the closing gate | 14 FP&A templates, 58 FP&A work items live | see execution report |
| Harness (identity, gateway, chat-only SQL) | `auto_ontology/harness/` | run in the closing gate | — | see execution report |
| Data orchestration (Dagster) | none | — | no Dagster dependency, service or run table (`docs/data/QARNET_SOURCE_TO_ETL_POC_RESULTS.md`) | `ENGINE_NOT_FOUND` (business ETL); metadata ingestion present |

Commands (branch `feat/pp-w01`):

```bash
uv run pytest modules/budgeting_fpa/engine/tests -q          # 105 passed
uv run pytest auto_ontology/server/predict/tests -q           # 62 passed
uv run pytest auto_ontology/server/tests/test_fpa_forecast_readiness.py -q   # 6 passed
```

No engine was rewritten or duplicated. The only additions are the read-only readiness function and its route.
