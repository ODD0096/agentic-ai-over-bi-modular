# Predictive Forecasting Engine — independent code review & improvement backlog

| Field | Value |
|---|---|
| Review date | **20 November 2026** |
| Repository | [ayoubse/Agentic-AI-over-BI](https://github.com/ayoubse/Agentic-AI-over-BI) |
| Reviewed code baseline | [`fb1ec6613116ad9d38abe7238ef74b35ccf582df`](https://github.com/ayoubse/Agentic-AI-over-BI/commit/fb1ec6613116ad9d38abe7238ef74b35ccf582df) (`main`, before writing this report) |
| Status | **OPEN — independent static review; findings and fixes proposed, not implemented** |
| Evidence | GitHub source inspection, existing test-source inspection, independent arithmetic checks; external method references |
| Not performed | **No repository unit tests, integration tests, database/API calls, model training, benchmarks, or browser/E2E tests executed** |
| Scope | Predictive Intelligence: source datasets, temporal leakage, model selection, backtesting, calibration, risk checks, approvals, forecast-run creation, warehouse publication, monitoring, FP&A consumption, and AI integration |
| Related review | [Variance Engine review](2026-11-20T1655Z-variance-engine-review.md) |
| Target architecture | [Agent & AI Capability Architecture](../architecture/AGENT_CAPABILITY_ARCHITECTURE.md) |

> **Evidence definitions.** `CONFIRMED IN CODE` means the cited implementation contains the behavior and any numerical consequence follows from its operations. It does **not** mean a particular financial misstatement has been observed in production. `CONDITIONAL` means a flaw requires particular input values, settings, permissions, or circumstances. `INDEPENDENT ARITHMETIC CHECK` is a small external calculation of the same arithmetic, not execution of the Python module. `PROPOSED` means no fix has been implemented. Existing test files demonstrate intended coverage but were **not run** for this review.

## 1. Executive assessment

**Assessment: a substantial engine foundation exists, but the entire pipeline should not yet be treated as independently validated for material financial decision-making.**

The code contains more governance and quantitative work than a typical proof of concept: ontology/catalog-driven targets, historical monthly datasets, data-quality checks, point-in-time backtests, Naive/Seasonal Naive/AutoETS/AutoARIMA/AutoTheta/gradient-boosting candidates, optional AutoGluon, model-risk metrics, MLflow lineage, multi-role approvals, production deployment, pinned official refits, immutable forecast value rows, post-run explanations, monitoring and FP&A widget integration. These are **implemented capabilities**, not merely architecture diagrams.

However, the review finds **2 P0 code-level correctness/integrity defects, 8 P1 concerns, and 3 P2 hardening/testing items**, not confirmed live financial incidents. Two P0s require strong remediation before reliance on forecast accuracy and provenance: the engine can accept a model version from a different specification within the same tenant for an exploratory run, and daily `avg` source values can be added together to produce a materially incorrect monthly target. The P1s concern training/serving feature parity, uncertainty evidence, governance thresholds, publication consistency, calendar time cutoffs, monitoring and scoped FP&A consumption.

**Recommended decision:** protect and retain the current architecture, prohibit new production claims based only on the existing PASS statuses, close the two P0s, then execute targeted quantified model and integration tests. There is no justification for rebuilding the predictive stack or making an LLM calculate forecasts.

### Findings summary

| ID | Priority | Finding | Evidence classification | Exit gate |
|---|---|---|---|---|
| PF-P0-01 | **P0** | User-supplied model version is not checked against requested spec before creating an exploratory run | Confirmed in code; conditional request | Reject cross-spec IDs before any load/write |
| PF-P0-02 | **P0** | Daily `avg` source values can be **summed** across a month instead of averaged | Confirmed in code + independent arithmetic; conditional aggregation setting | Correct monthly aggregation; independently verify target semantics |
| PF-P1-01 | P1 | Driver GBM trains on **realized future driver values** but serves projected future drivers | Confirmed train/serve feature mismatch | Backtest with historically available driver forecasts/features |
| PF-P1-02 | P1 | GBM 95% conformal interval is unavailable under current six-origin calibration budget; 80% coverage uses little evidence | Confirmed and acknowledged by existing test | Calibrated interval policy and minimum support per horizon |
| PF-P1-03 | P1 | Missing model-risk measurements may satisfy acceptance criteria | Confirmed policy behavior | Tier-based evidence minimums and explicit not-measured gate |
| PF-P1-04 | P1 | An `official` run is committed before warehouse publication; publication failure is logged and swallowed | Confirmed; conditional writer failure | Separate official/run/published lifecycle and retry |
| PF-P1-05 | P1 | Rolling-origin `known_at` uses availability of the origin observation, not a frozen business decision cutoff | Confirmed temporal methodology; conditional lag effect | Explicit calendar as-of contract; no post-cutoff information |
| PF-P1-06 | P1 | Interval monitoring can report `ok` for undefined/NaN coverage | Confirmed in code; conditional absent intervals | Report `not_measured` with sample-size gate |
| PF-P1-07 | P1 | FP&A forecast tab does not apply the received entity/BU `Scope` to run selection | Confirmed omission; authorization impact conditional | Scope policy and tenant/entity/BU isolation tests |
| PF-P1-08 | P1 | Validated `entity_column`/`segment_column` do not define a filtering or grouping contract for `dataset.series` | Confirmed implementation limit; impact conditional | Explicit group-vs-entity target contract |
| PF-P2-01 | P2 | Training experiments use daemon threads without a visible durable recovery mechanism in the inspected path | Confirmed launch pattern; restart impact conditional | Durable work queue and recovery/idempotency test |
| PF-P2-02 | P2 | Model artifacts use pickle; run-time loading does not verify the approved artifact's hash before deserialization | Confirmed in code; risk conditional on file integrity | Trusted artifact store, hash check, restrictive read permissions |
| PF-P2-03 | P2 | Regression tests cover many individual functions but not the above cross-spec/target-aggregation/cross-surface cases | Confirmed gaps in reviewed tests; not a full suite audit | New golden cases and end-to-end parity suite |

Severity note: P0 reflects potential wrong financial values or falsely attributed forecast artifacts, **not evidence of a production incident**. A source-only inspection cannot establish current deployed prevalence.

## 2. Actual implementation, step by step

### 2.1 Entry points and source inventory

| Layer | Actual entry point(s) | Role |
|---|---|---|
| Configure & approve specification | [`auto_ontology/server/predict/router.py`](../../auto_ontology/server/predict/router.py) | Tenant API; model spec, roles, experiment start, deployments and forecast run |
| Data & point-in-time quality | [`predict/dataset.py`](../../auto_ontology/server/predict/dataset.py) | Source aggregation, calendar normalization, observed/assumed availability, driver joining, quality and snapshot |
| Experiments | [`predict/pipeline.py`](../../auto_ontology/server/predict/pipeline.py) | Quality → router → backtests → fitting → evidence → artifacts → model-version registry |
| Model algorithms | [`predict/engines.py`](../../auto_ontology/server/predict/engines.py) | StatsForecast, GBM, AutoGluon worker, rolling-origin tests, prediction intervals, refit |
| Model risk | [`predict/risk.py`](../../auto_ontology/server/predict/risk.py) | Overfitting, stability, segmented bias, driver dependence, point-in-time record |
| Governance | [`predict/governance.py`](../../auto_ontology/server/predict/governance.py) | Roles, submission, independent validation, business sign-off, production authorisation, rollback |
| Production forecast runs | [`predict/forecasts.py`](../../auto_ontology/server/predict/forecasts.py) | Refit, official/exploratory flag, append-only values, publish into tenant warehouse, monitoring |
| Storage | [`predict/store.py`](../../auto_ontology/server/predict/store.py) | `pi_*` tables and `approved_forecasts` view; tenant IDs, audit, append-only forecast values |
| MLflow | [`predict/tracking.py`](../../auto_ontology/server/predict/tracking.py) | Model/training run metadata and tenant-specific workspaces |
| Run explanations | [`predict/explain.py`](../../auto_ontology/server/predict/explain.py) | Run-specific explainability; checks explanatory reproduction against stored forecast values |
| Forecast widget delivery | [`predict/insights.py`](../../auto_ontology/server/predict/insights.py), [`predict/approved.py`](../../auto_ontology/server/predict/approved.py) | Official forecast views and chart/widget payloads |
| FP&A integration | [`auto_ontology/server/fpa/forecast.py`](../../auto_ontology/server/fpa/forecast.py) | Official predictive runs and distinct FP&A outlook-release status |
| Agent-facing read | [`auto_ontology/harness/sidekick/tools.py`](../../auto_ontology/harness/sidekick/tools.py) | Governed `forecast.read`; no reforecast hidden in read |

### 2.2 Existing pipeline

```mermaid
flowchart TD
    SRC["Tenant-owned warehouse + ontology/catalog"]
    CFG["User-reviewed prediction specification"]
    SRC --> DS["Read monthly target + drivers"]
    CFG --> DS
    DS --> Q["Data-quality / availability checks"]
    Q --> SNAP["Store feature frame, version and evidence"]
    SNAP --> ROUTE["Model catalogue / selection"]
    ROUTE --> BT["Rolling-origin backtests + holdout"]
    BT --> FIT["Fit candidates + robustness + risk"]
    FIT --> REG["Model versions + MLflow + evidence"]
    REG --> GOV["Human validation, approvals, deployment"]
    GOV --> RUN["Official run: rebuild data + pinned refit"]
    RUN --> PV["Immutable pi_forecast_run / pi_forecast_value"]
    PV --> EX["Run explanation and audit"]
    PV --> PUB["Optional warehouse publication"]
    PV --> FPA["FP&A Forecast tab + widgets"]
    PUB --> CHAT["Warehouse/semantic queries for chat and dashboards"]
```

**Existing ownership:** Predictive Intelligence owns training, backtests, official model versions, and forecast runs. FP&A reads official predictions but owns financial plan/outlook versions and W02 release separately. A model approval, an official predictive run, warehouse publication and a released financial outlook are four different states. This is a **positive design feature**; the missing part is consistent enforcement and presentation of these states.

### 2.3 Source and artifact lineage

- **Tenant warehouse:** source target/driver series and relevant columns, via catalog-validated identifiers.
- **`pi_spec`:** prediction definition, horizon, model candidates, driver/availability and acceptance configuration.
- **`pi_dataset`:** CSV feature frame at `/data/predict/<tenant>/datasets/spec<id>-<hash>.csv`; quality and assumptions.
- **`pi_experiment` / `pi_model_version`:** individual experiment outcomes, model params, metrics, data version, evidence and persisted model artifact.
- **MLflow:** training lineage and registry mirror; artifact references do not replace database governance.
- **`pi_deployment`:** approved production version and approval expiry.
- **`pi_forecast_run` / `pi_forecast_value`:** run, official flag, pinned version/dataset/refit, append-only forecast rows.
- **`predictive.approved_forecast`:** a separate warehouse copy for business SQL consumption, created using an organization-specific writer identity where configured.
- **FP&A `fpa_plan`:** distinct financial planning/outlook record; predictive model results do not automatically publish a business outlook.

### 2.4 Existing safeguards worth preserving

- Forecast experiments do not automatically deploy the best-scoring model (`pipeline.py`, experiment outcomes).
- The model approval and deployment flow enforces roles and separation of duties, with a documented *single-administrator exception*; the latter is a conscious governance trade-off to review for material production uses (`governance.py`, lines 1–110 and 375–405).
- Model forms are pinned during official refits; changes and numerical sanity failures can refuse a run (`engines.py`, lines 506–588).
- Official run rows and value rows are inserted together transactionally after the artifact is written (`forecasts.py`, lines 184–217).
- Historical forecast values are append-only by database trigger (`store.py`, lines 87–115).
- Explainability checks whether the run-specific model reproduces the values already stored, and distinguishes predictive attribution from causality (`explain.py`, lines 216–247).
- Real existing unit tests are present in `predict/tests/test_units.py`, `test_data_quality.py`, `test_risk.py`, `test_four_eyes.py`, and others. Their existence is not a claim they passed during this review.

## 3. P0 — financial correctness and provenance

### PF-P0-01 — A model version from another specification can be used in an exploratory run

**Source:** [`predict/forecasts.py` lines 129–161](../../auto_ontology/server/predict/forecasts.py); [`predict/router.py` lines 546–555](../../auto_ontology/server/predict/router.py); [`predict/store.py` lines 31–88](../../auto_ontology/server/predict/store.py).

**Evidence (`CONFIRMED IN CODE`, exploitation `CONDITIONAL`):** the API accepts `model_version_id`. `run_forecast` resolves `spec` by `spec_id` and `mv` by `(mv_id, tenant_id)` but does **not** require `mv["spec_id"] == spec_id`. If the requested model is not the active deployment of the requested spec, the code follows the authorized *exploratory* branch; later it stores the requested `spec_id` and the supplied (possibly unrelated) `model_version_id` together, and uses the requested spec for horizon/unit but the other model for forecast values. The FKs link IDs but do not impose same-spec consistency. The existing `test_four_eyes.py` test for exploratory runs explicitly changes an alternative model to the **same** spec and therefore does not test this negative case.

**Illustrative reproduction:** create two specifications A and B in the same tenant, each with a model version and different target units. As a permitted developer, call `POST /predict/specs/A/forecast` with B's `model_version_id`. The expected result is a 422/409 refusal *before loading any artifact*. The source code currently has no such guard; executing this request against the application has **not** been done here.

**Business impact:** an output may be labelled as prediction A even though its model and source data belong to B. This can misstate units, business purpose, scenario interpretation, or forecast history; downstream exploratory reports may show a superficially valid but incorrect forecast.

**Proposed fix:** check model `tenant_id`, `spec_id`, approved horizon/target compatibility, stored dataset ownership and the reference model form **before** permissions, artifact loading, or persistence. Add a database/invariant check where possible and audit rejection. Do not silently reinterpret a cross-spec version as exploration.

**Regression:** two distinct target specifications and units within one tenant, cross-spec model ID, denied status and zero artifacts/rows; same-spec exploratory run still works.

**Status:** OPEN, implementation not changed. **Confidence: High.**

### PF-P0-02 — `aggregation="avg"` can produce a monthly SUM of daily averages

**Source:** [`predict/dataset.py` lines 104–157](../../auto_ontology/server/predict/dataset.py), particularly the SQL measure expression and monthly aggregation (`g["v"].sum()`); [`predict/router.py` lines 122–133](../../auto_ontology/server/predict/router.py).

**Evidence (`CONFIRMED IN CODE`, impact `CONDITIONAL`; `INDEPENDENT ARITHMETIC CHECK`):** when the target sets `aggregation="avg"`, SQL computes `avg(measure)` for each distinct date. For `semantics != stock` and `per_day == false`, `series()` **adds** those daily averages over the month. The API supports `avg` and `per_day` as separate settings. There is no mandatory rule that choosing average automatically selects a monthly average of daily data.

**Minimal arithmetic case:** daily values 10 and 20 → SQL produces 10 and 20 for the two dates → Python monthly `sum` produces **30**, while the simple monthly average is **15**. This is an independent check of the source formula, not execution of `dataset.series()` against a database. Some financial measures legitimately require summation; that does **not** justify summing a target explicitly configured as an average.

**Business impact:** wrong historical targets, wrong forecast model fits, wrong validation scores, wrong published predicted values when such a configuration is used. This is especially relevant to oil/gas price and rate indicators.

**Proposed fix:** define explicit target semantics and measures: `sum of flows`, `weighted average`, `time-weighted average`, `end-of-period stock`, `daily rate normalized to period`, and `count`. Validate permitted combinations. Preserve daily aggregation count/weights where required; never average averages blindly when daily observation counts vary. Define exposure/production-day weights for physical rates.

**Regression:** daily data for multiple days with unequal row counts, both `avg/per_day` combinations, stock semantics, monthly-grain sources, missing days, leap-year/partial periods; independently calculate expected monthly values.

**Status:** OPEN. **Confidence: High.**

## 4. P1 — model methodology, evidence, governance, and integration

### PF-P1-01 — Future driver feature mismatch between training and live prediction

**Source:** [`predict/engines.py` lines 380–464](../../auto_ontology/server/predict/engines.py), particularly `GbmDrivers._xyd` and `features_for`; [`predict/dataset.py` lines 418–449](../../auto_ontology/server/predict/dataset.py).

**Evidence (`CONFIRMED IN CODE`; impact `CONDITIONAL`):** model training examples use `(D[t+k] - D[t]) / self.sd`, where `D[t+k]` is the **historically realized** target-month driver. Inference instead constructs `D[t+k]` by projecting from the driver's history at the forecast origin (`_project`, same month last year or last value). This creates train/serve feature skew: the model learns on future driver realizations that would not have been available at those historical prediction times. This is distinct from directly using future *holdout target* values. Rolling validation does not automatically prove the feature-generation method is realistic for each historical training sample.

**Impact:** overstated reliance on exogenous drivers, unstable sensitivities and SHAP explanations, weak generalization when projected future oil prices/volumes differ from observed historical movements.

**Fix:** build **origin-specific, historically feasible future-driver projections** for every training sample and backtest origin; retain driver availability timestamps and projection/version evidence. Evaluate against the current implementation and the `gbm_lags` baseline. Do not claim historical future drivers were known at the forecast date.

**Test:** synthetic driver with an abrupt unanticipated future shock, verify training features at origin t never depend on D[t+k] unless that value was truly available at t; golden parity test between training feature constructor and live feature constructor.

**Confidence: High on method mismatch; business impact to quantify.**

### PF-P1-02 — GBM 95% intervals cannot be calibrated with only six origins; 80% coverage evidence is thin

**Source:** [`predict/engines.py` lines 600–669, 701–804](../../auto_ontology/server/predict/engines.py); [`predict/tests/test_units.py` lines 71–100](../../auto_ontology/server/predict/tests/test_units.py).

**Evidence (`CONFIRMED IN CODE`):** `origins(..., max_origins=6)` produces at most six calibration residuals per horizon step. The finite-sample conformal rank is `ceil((n+1)*level)`: for `n=6`, `ceil(7×0.95)=7`, beyond the six residuals, so the **95% bound is `None`**. The repository test explicitly acknowledges that 95% needs 19 residuals and is unavailable; this is **not an unacknowledged numeric bug**. However, the product exposes 80% and 95% forecast interval concepts without a policy that guarantees adequate calibration evidence at the chosen confidence level. For rolling 80% coverage, only the later origins have non-null bounds, so the measured support may be small.

**Impact:** decision makers may expect 95% ranges that are necessarily unavailable for GBM; 80% coverage may pass an acceptance threshold on very few valid intervals.

**Fix:** choose explicitly between increasing non-overlapping calibration origins where history permits, using a separately validated time-series interval methodology, or clearly declaring the required confidence level **unavailable and not approvable for material uses**. Enforce minimum `coverage80_n`, `coverage95_n` and per-horizon support. Do not substitute an invented interval or call nominal 95% guaranteed.

**Test:** short and long histories, h=1/3/6/12, exact calibration counts, null handling and administrative display; ensure required confidence-level policy blocks/requires documented exception.

**Confidence: High.**

### PF-P1-03 — Missing measurements are represented as non-passing statuses but can still pass the production acceptance criteria

**Source:** [`predict/risk.py` lines 192–220 and 398–414](../../auto_ontology/server/predict/risk.py); [`predict/pipeline.py` lines 39–65](../../auto_ontology/server/predict/pipeline.py); [`predict/governance.py` lines 225–282](../../auto_ontology/server/predict/governance.py).

**Evidence (`CONFIRMED IN CODE`):** risk checks correctly label unavailable evidence as `not_measured`, rather than claiming `pass`. But `risk.criteria()` sets its acceptance flag to `c["status"] != "review"`, so `not_measured` and `na` both satisfy the criterion. The acceptance gate does not require a measurement for those checks. Additionally, the leakage check in `risk.checks()` is labelled `pass` whenever a backtest gate record exists; this verifies that gating was recorded, not that all availability assumptions, revisions or origin cutoffs were demonstrably trustworthy.

**Impact:** a materially important model can satisfy the acceptance criteria even when the data are insufficient to establish relevant stability, bias, in-sample gap or causal limits. The reason and data can be visible, but the governance gate is weak.

**Fix:** distinguish `PASS`, `FAIL`, `NOT_MEASURED`, `NOT_APPLICABLE` in policy; require measured evidence for tier-2/3 criteria where applicable, with explicit admin review/override and documented sample-size minimums. `NOT_APPLICABLE` may be acceptable when justified. Report missing data-availability evidence as assumptions, not mathematical proof of no leakage.

**Test:** a candidate with no measurable origin-stability/segment-bias/coverage; assert deployment blocked or explicit exception; no false `pass` for a recorded but empty gate.

**Confidence: High.**

### PF-P1-04 — Official run and successful warehouse publication are not atomic or equivalent

**Source:** [`predict/forecasts.py` lines 184–220 and 248–286](../../auto_ontology/server/predict/forecasts.py); [`predict/store.py` lines 108–124](../../auto_ontology/server/predict/store.py); [`auto_ontology/server/fpa/forecast.py` lines 20–35](../../auto_ontology/server/fpa/forecast.py).

**Evidence (`CONFIRMED IN CODE`, warehouse failure `CONDITIONAL`):** the run is committed to the platform store with `official=true`, then `_publish()` tries to copy rows into `predictive.approved_forecast`. Exceptions are caught, warning logged, and the official run remains in the store with `published_to` unset. The `approved_forecasts` view and FP&A `official_runs()` can read the official run even when the warehouse publication failed. This appears to be **intentional failure-tolerant behavior**, but the resulting states need explicit representation and retry guarantees.

**Impact:** FP&A may display the latest official run while warehouse-backed chat and dashboards still see an older version. The comment says retry on the next run; that is not the same as a durable retry of the missed run.

**Fix:** separate `model_approved`, `run_official`, `warehouse_published`, `semantic_refresh_complete`, `business_outlook_released`. Add durable outbox/retry with idempotent published row tracking. Surface lag and verification in the UI; no claim that warehouse-consumers are current until verified.

**Test:** missing writer role, network failure after platform-store commit, partial/complete idempotent warehouse insert, resume after restart, two consumer surfaces observing the same run ID.

**Confidence: High.**

### PF-P1-05 — Backtesting uses origin-period availability rather than a fixed business forecast cutoff

**Source:** [`predict/engines.py` lines 701–763](../../auto_ontology/server/predict/engines.py); [`predict/dataset.py` lines 209–322](../../auto_ontology/server/predict/dataset.py).

**Evidence (`CONFIRMED IN CODE`, bias impact `CONDITIONAL`):** for origin period `o`, `backtest()` chooses `known_at = df["available_at"].iloc[o]`. If the period is released well after its month-end, the backtest's information cutoff can occur in the **next target month**. That may be a legitimate *release-date forecast*, but then the nominal calendar lead-time and the business decision timestamp need to be documented and applied consistently. Presently the origin is labelled with the **period**, and the horizon uses subsequent calendar months. The quality gate records assumptions if availability is estimated.

**Impact:** comparisons across targets with different publication lags are not necessarily matched to the same real decision date; this can give misleading point-in-time or horizon claims.

**Fix:** specify the business as-of clock (e.g. close+N days or a fixed date), compute actual and driver availability against that instant, and define target horizon relative to the actual forecast issuance date. Reject or exclude unavailable origin values; retain complete vintage evidence where supported.

**Test:** target with 30-day/45-day publication delay, availability after the next month begins, revised target values, delayed drivers, cross-year and partial-period cutoffs; verify zero post-cutoff inputs.

**Confidence: High on cutoff behavior; impact unmeasured.**

### PF-P1-06 — Monitoring can label undefined interval coverage as `ok`

**Source:** [`predict/forecasts.py` lines 429–487](../../auto_ontology/server/predict/forecasts.py).

**Evidence (`CONFIRMED IN CODE`, conditional no usable 80% intervals):** monitoring calculates `cov = float(np.mean([... if lower_80 is not None]))`. When there are matured forecasts but none has a usable 80% lower bound, `np.mean([])` returns NaN (typically with a runtime warning), and the comparison `abs(cov-0.8) > 0.2` is false. The monitoring status therefore becomes `ok` instead of `not_measured`. The expression also does not independently ensure upper bounds are present.

**Impact:** a model-health dashboard can show a positive interval-coverage status without any measurable interval coverage.

**Fix:** count valid (lower and upper present and finite) intervals; use explicit `not_measured`/`insufficient_support` when zero or below minimum sample size. Report by horizon and as-of vintage.

**Test:** 0, 1 and many usable intervals; missing lower or upper bound, NaN, overlapping target dates and delayed actuals. Never report `ok` for an undefined metric.

**Confidence: High.**

### PF-P1-07 — FP&A's forecast view accepts but does not use the caller's entity/BU scope

**Source:** [`auto_ontology/server/fpa/router.py` lines 25–61](../../auto_ontology/server/fpa/router.py); [`auto_ontology/server/fpa/forecast.py` lines 20–35 and 76–90](../../auto_ontology/server/fpa/forecast.py).

**Evidence (`CONFIRMED IN CODE`, access impact `CONDITIONAL`):** FP&A API obtains a scoped `sc.Scope` after validating a module permission. `forecast_tab(tenant_id, s)` does not inspect `s` and asks for the tenant's entire official-run list, returning model names, versions, quality and widget payloads. Predictive run values currently use entity_type=`total`/entity_id=`all`; this is not proof of an unauthorized per-entity data exposure. Whether tenant-wide forecasts are authorized for every FP&A reader depends on explicit product policy.

**Impact:** if a user is entitled only to an entity or business unit, displaying tenant-wide forecasts may reveal company-level aggregates or names outside their intended scope.

**Fix:** document whether Predictive Intelligence forecasts are tenant-wide public finance objects or scoped artifacts; enforce that rule at every read. Carry a scoped `forecast_scope`/metric definition and deny or redact if no valid intersection. Do not rely on a passed but unused scope object.

**Test:** two entities, two business units, limited FP&A role, official group/BU forecasts; compare API, widget, and chat permissions.

**Confidence: High on code omission; actual permission issue unverified.**

### PF-P1-08 — Catalog-valid entity/segment columns are not used in monthly source aggregation

**Source:** [`predict/dataset.py` lines 65–86 and 104–145](../../auto_ontology/server/predict/dataset.py).

**Evidence (`CONFIRMED IN CODE`, business impact `CONDITIONAL`):** `check_target()` validates `entity_column` and `segment_column` if supplied. But `series()` queries the entire selected table, groups by date, and aggregates it without a filter or group by these columns. If the intended target is company total, that may be correct. If the intended prediction is for a specific segment/entity, validation of its column **does not** give scoped extraction.

**Impact:** a spec may silently use all entities when a user believes it refers to one business unit, field, asset or region.

**Fix:** require an explicit target grain (`group`, `entity`, `BU`, `asset`, etc.), entity selector and aggregation policy, validated against the semantic layer and permissions. Where scope is all-company, label it. Reject ambiguous targets.

**Test:** oil and gas mock dataset with two entities and different field volumes; verify target selection, units, aggregation and display definition exactly match.

**Confidence: High on implementation; impacted configured specs unknown.**

## 5. P2 — reliability and maintainability

### PF-P2-01 — Daemon-thread experiment execution requires recovery proof

**Source:** [`predict/pipeline.py` lines 210–217](../../auto_ontology/server/predict/pipeline.py); [`predict/router.py` lines 390–400](../../auto_ontology/server/predict/router.py).

`pipeline.start` inserts a queued experiment and starts `threading.Thread(..., daemon=True)` in the application process. Process termination can interrupt execution between database status updates and artifact persistence. No durable worker/recovery behavior was established in this inspection path; **this is not a claim that no other supervisor exists**.

**Proposal:** use a durable queue/worker or implement explicit restart reconciliation for queued/running experiments with idempotent step persistence, bounded retries and cancellation. **Test:** restart process at each stage and prove a recoverable or accurately failed state.

### PF-P2-02 — Model artifact trust and integrity must be stronger than a file path

**Source:** [`predict/engines.py` lines 854–863](../../auto_ontology/server/predict/engines.py); [`predict/forecasts.py` lines 151–183](../../auto_ontology/server/predict/forecasts.py).

The engine uses pickle for trusted model artifacts and calls `engines.load(mv["artifact_path"])` before any verification of the approved artifact's content hash. Pickle is unsafe to deserialize if artifact bytes can be modified by an untrusted party. This is a **defense-in-depth risk**, not evidence that an attacker controls this path.

**Proposal:** enforce a restricted and immutable artifact store, content-hash verification **before** loading, and correct ownership/permissions per tenant. Consider a safer format where feasible and supported by model libraries. **Test:** tamper with an approved artifact and assert refusal prior to deserialization.

### PF-P2-03 — Missing cross-contract and statistical acceptance cases

**Source:** existing [`predict/tests/`](../../auto_ontology/server/predict/tests) including `test_units.py`, `test_data_quality.py`, `test_risk.py`, `test_four_eyes.py` and `test_forecast_writer_role.py`.

The code includes significant testing of rolling-origin ordering, conformity rank, transactional run creation, refit sanity and independent approval decisions. However, the reviewed tests do not establish negative cross-spec forecast binding, exact monthly average aggregation for multiple daily rows, the train/serve future-driver mismatch, minimum calibration sample sizes in deployment policy, lack-of-interval monitoring behavior, scoped FP&A access, or end-to-end platform/warehouse parity. A full test-suite coverage scan was not executed.

**Proposal:** add these as independent golden tests and regression suites. **Test evidence:** test names, exact commands and actual outcomes must be recorded when executed.

## 6. Quantitative validation strategy

The engine deserves an empirical review on a controlled, immutable dataset bundle rather than a prompt-based assessment. Build at least the following datasets:

| Dataset | Purpose |
|---|---|
| Synthetic deterministic trend + seasonality (36–120 months) | Baseline/seasonality, date alignment, long-horizon errors |
| Two-source daily average and weighted average | Independent target aggregation truth |
| Exogenous oil price with unexpected future regime shock | Detect historical-realized vs projected-driver train/serve skew |
| Restated GL or oil-production history with two as-of vintages | Point-in-time data-vintage integrity |
| Missing months, partial current month, 45-day data delay | Calendar, availability and horizon correctness |
| Zero, negative, outlier-heavy and near-zero targets | WAPE denominators, sanity bounds and uncertainty behavior |
| Short histories with h=1/3/6/12 | Missing interval support and minimum evidence controls |
| Two specs (different targets and units), one tenant | Cross-spec model binding rejection |
| Two tenants and restricted FP&A entities | Isolation, scoped access, leakage prevention |
| Warehouse writer outage, process termination, duplicate retry | Publication, resilience and business-version consistency |

**Quantitative criteria to measure (not assumed passed):**

- Forecast WAPE/MAE/bias versus Naive and Seasonal Naive, on a final untouched holdout.
- Backtest scores by origin and horizon with no holdout overlap.
- Prediction interval empirical coverage **and support n**, per horizon, including null coverage when insufficient.
- Model ranking robustness to recent restatements, driver projection errors, and hyperparameter/model candidate search.
- Forecast run replay from pinned model and dataset snapshot, with identical output.
- No cross-spec, cross-tenant, or outside-scope artifacts.
- Published warehouse record count, version and values consistent with platform-store records.
- Measured p50/p95 runtime, memory and forecast model/worker costs.
- Alerts for unavailable evidence, stale models, failed publication and incomplete 95% uncertainty.

### What was and was not experimentally checked in this review

- The current quantile implementation requires 19 calibration residuals for a 95% rank: `ceil((19+1)*0.95)=19`, while for six it asks for rank `ceil((6+1)*0.95)=7`, which is greater than six. **Independent arithmetic check only.**
- The two-day average example computes `10+20=30` versus `(10+20)/2=15`. **Independent arithmetic check only.**
- No `pytest`/database/model training happened: this environment cannot clone or execute the repository through the connected GitHub code-access interface.

## 7. Integration with Frontier Finance

### 7.1 Forecast and FP&A source of truth

Keep the existing separation:

1. **Predictive specification and validated model version.**
2. **Predictive forecast run:** exploratory or official, with as-of and data/model versions.
3. **Warehouse publication:** a separate materialization state, independently retryable.
4. **FP&A planning version/outlook:** a separate Work release and approval state.

A user asking “What is the latest official forecast?” should read the applicable existing official run or published FP&A outlook **according to the requested financial object**. It should not automatically trigger an experiment, model fit, or new business version. The Chief of Staff's `forecast.read` should stay a bounded read capability.

A user explicitly requesting a new model forecast should go through a separately authorized **RUN_FORECAST** capability with clear status, rate/cost controls and governance. The agent may explain the run; it does not calculate or approve the numeric output.

### 7.2 Dashboard, agent and reporting parity

A single forecast reference should include:

```json
{
  "tenant_id": "<tenant>",
  "spec_id": "<spec>",
  "model_version_id": "<model-version>",
  "forecast_run_id": "<run>",
  "data_version": "<data-hash>",
  "as_of": "<timestamp>",
  "status": "official_run | warehouse_published | outlook_released",
  "scope": "<authorized-entity-or-group>",
  "target_metric_id": "<metric>",
  "unit": "<unit>",
  "interval_evidence": {"level": 80, "coverage_n": "<integer-or-null>"},
  "evidence_refs": ["<trace-or-model-passport-ref>"]
}
```

This JSON is a **proposed contract example**. It is not a current API response. `status` may need multiple distinct typed fields rather than a single mutually exclusive label.

Consumers to compare: Predictive Forecast Explorer, `predict/insights.py` widgets, FP&A Forecast tab, Finance Cockpit, approved-forecast warehouse views, and Chief of Staff. Every surface must use the same definition/version/horizon or clearly disclose the difference.

### 7.3 Agent architecture implications

- **DIRECT:** read existing official predictive results and their model passports.
- **AI_FUNCTION:** summarize validated results, explain limitations and attribution (not causal claims).
- **WORKFLOW:** request review, revalidation, approval or an FP&A forecast cycle.
- **AGENT:** investigate model drift or unusual forecast errors across multiple sources if a simple diagnostic is insufficient.
- None of these modes is allowed to silently overwrite historical actuals, publish forecasts, or bypass human gates.

The proposed Agent Workspace Execution Tree should show actual capabilities and model operations, with evidence and status, rather than pretend every read needs a specialist LLM subagent.

## 8. Testing evidence and open coverage gaps

The repository has tests for model algorithms, PIT snapshots, leakage assumptions, conformal rank, forecast transactionality, governance and warehouse writer permissions. Examples:

- `auto_ontology/server/predict/tests/test_units.py` — rolling origins, acceptance, conformal rank, interval missingness.
- `auto_ontology/server/predict/tests/test_data_quality.py` — calendar, late data, known-at masking, gap handling, official refit, persisted artifacts, transaction consistency.
- `auto_ontology/server/predict/tests/test_risk.py` — risk metrics, missing measurements, driver attribution families, ablation.
- `auto_ontology/server/predict/tests/test_four_eyes.py` — model roles, approvals, tier-3, admin-mode exception, official-run permissions.
- `auto_ontology/server/predict/tests/test_forecast_writer_role.py` — writer-role permissions and all-or-none warehouse inserts.

**Validation status:** existing coverage inspected in source; **tests not executed**. Earlier documentation/screen evidence is not a fresh verification run.

Suggested commands to run in the actual developer environment:

```bash
uv run pytest auto_ontology/server/predict/tests -q
uv run pytest auto_ontology/server/fpa -q
uv run pytest auto_ontology/harness/tests -q
```

Exact integration tests, database services, and third-party worker requirements must be checked against the repository's current test configuration; these commands are **instructions**, not successful-run evidence.

Add focused regression tests first:
`test_cross_spec_model_version_refused`,
`test_monthly_average_from_daily_rows`,
`test_driver_features_are_origin_feasible`,
`test_required_interval_support_blocks_material_model`,
`test_monitoring_no_intervals_not_measured`,
`test_forecast_publication_retry_and_parity`,
`test_fpa_forecast_entity_scope`.

## 9. Target architecture — proposal, not implemented

### 9.1 Preserve

Retain Predictive Intelligence and its current ownership of algorithms, model registry, experiment pipeline, model-risk controls, approval workflow, run artifacts and official forecast data. Retain the FP&A financial-planning engine as a separate business forecast system. Retain MLflow, existing warehouse credentials strategy, and user-facing forecasting widgets.

### 9.2 Improve

- Create a **Forecast Target Contract** containing target metric ID, entity/BU scope, monthly granularity, aggregation mathematics, calendar, unit, observation weights, as-of lag, and vintage policy.
- Make the model-version/specification ownership invariant an explicit precondition for forecast execution, backed by metadata and test coverage.
- Separate forecast run state from distribution state: recorded, official, warehouse-published, semantic-refreshed, FP&A-released.
- Implement origin-feasible exogenous driver projections and quality tests against naive benchmarks.
- Introduce a **Model Evidence Gate** with sample sizes and confidence-level availability by horizon and tier. Missing material evidence must be labelled and reviewed, not silently treated as passing.
- Implement a durable experiment/publish queue; event-driven status transitions with retries and idempotency.
- Carry typed forecast context into the Capability Gateway, dashboards and agent workspace.

No new agent framework, duplicate ML engine or second metric definition is required.

## 10. Priority implementation plan

| Sequence | Deliverable | Dependencies | Exit criteria |
|---|---|---|---|
| **R0** | Freeze baseline and create controlled synthetic fixtures | Current main + dataset test harness | Expected results documented and hashed |
| **R1** | Fix cross-spec model binding and monthly average semantics | `router.py`, `forecasts.py`, `dataset.py` | Negative tests and golden numerical tests pass |
| **R2** | Align training/serving driver features and as-of cutoff | `dataset.py`, `engines.py`, `pipeline.py` | No future-realized features at historical origins; model performance re-measured |
| **R3** | Tighten calibration and measured evidence requirements | `engines.py`, `risk.py`, `pipeline.py`, `governance.py` | Explicit support n and required-confidence rules for tier 2/3 |
| **R4** | Improve publish lifecycle and monitoring | `forecasts.py`, warehouse writer, dashboards | Failed publication retried; no false `ok` on missing intervals |
| **R5** | Verify entity/BU scope + cross-module parity | `fpa/forecast.py`, `insights.py`, `approved.py`, gateway | Same version and figures in FP&A, widgets, warehouse and chat |
| **R6** | Reliability and full E2E review | Pipeline worker, artifact store, observability | Restart/retry and tenant tests; documented p50/p95 runtime; reviewed release |

**Parallel treatment:** retain the existing independent Variance Engine P0 backlog. Forecast changes must not bypass or overwrite that review's unresolved comparator/scope issues.

## 11. Acceptance and exit criteria

The review cannot be marked **CLOSED** until:

1. Both P0 issues have verified regression tests and code fixes.
2. Refit, run, stored values and published warehouse rows are reproducible from pinned version/snapshot and match within stated numerical tolerances.
3. Source aggregation is mathematically correct across relevant financial and physical metric types, including weighted rates and entity scopes.
4. No future information enters a training feature or a backtest before its defined as-of cutoff.
5. Benchmarks compare multiple models on a genuinely untouched and sufficiently supported holdout.
6. 80%/95% interval claims are backed by available and measured calibration at each required horizon; where unavailable, the system clearly says so and applies correct governance.
7. Tier-2/3 deployment decisions distinguish evidence measured, missing, and not applicable, with explicit overrides.
8. Forecast publication has visible state and recoverable failures; stale warehouse data cannot silently masquerade as the latest official run.
9. FP&A, dashboard, warehouse and Chief of Staff agree on forecast ID, scope, version and values.
10. Auth tests demonstrate no cross-tenant, cross-spec, or unauthorized entity/BU disclosures.
11. Existing model, governance, ledger/FP&A and harness regression suites pass in the actual environment, with commands and results recorded.
12. Incident/recovery scenarios (worker restart, writer outage, retries) are exercised and audited.

**No exit condition is claimed achieved in this review.**

## 12. Remaining uncertainties and next review

**Unverified through source inspection alone:**

- Which demo/production specifications currently choose `aggregation=avg` with daily data and without `per_day`.
- Whether cross-spec model IDs have ever been submitted to the forecast endpoint.
- Actual business impact or frequency of the GBM driver feature mismatch.
- Deployment policy for required interval levels and acceptable calibration evidence.
- Whether separate infrastructure provides a durable experiment supervisor/reconciliation process.
- Whether FPA access policy intentionally exposes all tenant-wide predictive forecasts to users with limited data scope.
- Which artifacts have passed past real database/worker/E2E checks (historical test sources are not a fresh run).

**Recommended next engine to review:** Financial Planning & Three-Statement Engine (`modules/budgeting_fpa/engine/statements.py`, `auto_ontology/server/fpa/model.py`, `plans.py`, `data.py`). It connects approved financial plans with predictions and underpins Scenario Simulation and Decision Optimization. After that, review Simulation (`modules/budgeting_fpa/engine/scenario.py`, `sensitivity.py`, `montecarlo.py`, `auto_ontology/server/simulation/service.py`) and Optimization.

## 13. External best-practice references

The following are methodology references, **not evidence that Frontier Finance currently meets them**:

1. [scikit-learn — Common pitfalls and recommended practices](https://scikit-learn.org/stable/common_pitfalls): training/serving consistency, appropriate evaluation and avoidance of leakage.
2. [Wang & Hyndman — Online conformal inference for multi-step time series forecasting](https://robjhyndman.com/publications/cpts.html) (updated November 2026): limitations and dependencies in multi-horizon interval calibration and the importance of feedback timing.
3. [The R Journal — Conformal Prediction Tools in R (2026)](https://rjournal.github.io/articles/RJ-2026-024/): time-series nonexchangeability means ordinary conformal interval guarantees do not automatically carry over.

## 14. Review control

| Item | Status |
|---|---|
| Source review completed | **YES** — specified files inspected at recorded Git commit |
| Independent arithmetic checks | **YES** — sum vs mean, six-origin quantile availability |
| New repository tests executed | **NO** |
| Database/live API exercised | **NO** |
| Fixes implemented | **NO** |
| Existing app code modified | **NO** |
| Overall review | **OPEN** |
| Required follow-up | Implement P0 fixes, reproduce P1 findings, execute regressions, assess production configuration |

**Independent reviewer conclusion:** the product already has meaningful quantitative and governance infrastructure. The next step is not more agent sophistication. It is correcting the two integrity problems, proving point-in-time training and calibration quality, and making every forecast version's official, published and FP&A-release states unambiguous.

---

## 15. Second-pass review — Chief of Staff, Capability Gateway and agent integration (20 November 2026)

**Scope of second pass.** Re-opened the current `main` code for `harness/sidekick/agent.py`, `team.py`, `crew.py`, `tools.py`, `capabilities.py`, `figure_check.py`, `trace.py`, `harness/gateway.py`, `harness/capabilities.py`, `predict/approved.py`, `predict/forecasts.py`, `predict/insights.py`, `fpa/forecast.py`, `fpa/cockpit/router.py`, `modules/budgeting_fpa/module.yaml`, plus existing agent and predictive tests. **Static inspection only.** No new application code or test executions. The engine findings **PF-P0-01 / PF-P0-02 remain confirmed at the code level** in the re-read source; this second pass does not mark them fixed.

### 15.1 End-to-end current agent path

```mermaid
flowchart TD
    Q["Signed-in user asks Chief of Staff"]
    C["Sidekick opens Gateway chat turn"]
    L["Lead Deep Agent selects a tool / optional specialist"]
    GW["Gateway.invoke: tenant, turn, admin switch, read policy, input, budget, concurrency, tracing"]
    FR["forecast.read → predict.approved.latest/card → platform-store approved_forecasts"]
    WF["scenario.preview → fpa.cockpit.router.what_if → driver model + audit"]
    SQL["data.sql_read → guarded warehouse SQL, only in user's data chat turn"]
    TEAM["Conditional specialist Deep Agent, including planning_forecasting or scenario_planning"]
    V["Figure check / optional answer judge / final response"]
    Q --> C --> L --> GW
    L --> TEAM --> GW
    GW --> FR --> V
    GW --> WF --> V
    GW --> SQL --> V
```

The **forecast read** path does **not** fit or refresh a predictive model. The **what-if** path invokes an FP&A cockpit driver model, **not** `predict/forecasts.run_forecast` or the `fpa/scenarios.py` plan-based scenario engine. In the inspected Sidekick tool registry there is **no typed capability** for new predictive forecast runs, retraining, full model-passport review, scored backtest comparison, monitoring review, or business-outlook publication. This is not evidence that those backend functions are absent: the Predictive Intelligence API implements many of them.

### 15.2 New integration findings

| ID | Priority | Finding | Classification | Proposed gate |
|---|---|---|---|---|
| **AG-P1-01** | P1 | Agent, Predictive widget and FP&A tab apply **different latest/active-model selection rules** | Confirmed in code; divergence conditional on deployment transition | One shared forecast resolver; all surfaces return same pinned run and explicit stale/current state |
| **AG-P1-02** | P1 | `forecast.read` uses tenant-wide approved forecasts with **no object-level/FP&A-scope check in its handler** | Confirmed omission; access impact conditional on product policy | Define and enforce per-object scope & access policy, or formally declare company-wide forecasts public to this role |
| **AG-P1-03** | P1 | Numeric answer verification is **value-membership**, not full source/metric/version binding, and a failed correction may still return the draft | Confirmed in code; misleading final answer conditional | Typed evidence assertions and fail-safe display status; check the final revised answer |
| **AG-P1-04** | P1 | Agent forecasting functionality is limited to `forecast.read` and FP&A Cockpit `scenario.preview`, not typed quality/compare/run capabilities | Confirmed API and tool gap | Governed typed read / compare / quality / run actions with distinct side effects |
| **AG-P1-05** | P1 | Agent's what-if uses the Cockpit driver model without a required pinned forecast-run/baseline ID in the tool contract | Confirmed code contract; stale/scope impact conditional | Explicit baseline/version/scope and separate plan-based vs cockpit simulation capabilities |
| **AG-P2-01** | P2 | `forecast.read` list/card output lacks a standardized data-version, warehouse-publication and FP&A-outlook release contract | Confirmed output shape | Uniform typed forecast artifact reference and freshness policy |
| **AG-P2-02** | P2 | The existing team routing can still invoke autonomous specialist runs for common variance/forecast work where deterministic tools would suffice | Confirmed routing prompt / tools; performance impact conditional | Evaluate DIRECT → AI_FUNCTION → AGENT routing on real tasks |
| **AG-P2-03** | P2 | Agent Tree / traces primarily present specialist tasks and generic tool steps, not yet a version-aware end-to-end financial Execution Tree | Confirmed current UI and tool step detail gaps | Render real tool/engine nodes with run IDs, snapshots, status and evidence |

**Counting:** The original **13 engine findings** remain separate. This addendum contributes **5 P1 and 3 P2 integration findings**. Do not interpret the combined list as 21 reproduced production incidents.

### AG-P1-01 — Different selections can disagree during model turnover

**Evidence:** [`predict/approved.py` lines 20–32](../../auto_ontology/server/predict/approved.py) gets the most recent `official` run from the platform-store `approved_forecasts` view; [`predict/store.py` lines 107–124](../../auto_ontology/server/predict/store.py) joins an official run to **its deployment record** without requiring that deployment still be `active`. [`predict/insights.py` lines 604–616](../../auto_ontology/server/predict/insights.py) instead filters to the **currently active deployed model** when one exists. [`fpa/forecast.py` lines 20–30, 76–90](../../auto_ontology/server/fpa/forecast.py) selects the latest official run without the current-active-version condition and independently obtains the widget payload. Deployment actively supersedes previous deployments in [`predict/governance.py` lines 386–417](../../auto_ontology/server/predict/governance.py).

**Conditional sequence:** model A has official run 101. Model B is deployed as active but has **not yet** produced an official run. The Chief of Staff's `forecast.read` can still return run 101 as an approved forecast, FP&A `official_runs()` may list 101, whereas the Predictive widget `_forecast_payload()` returns no run for B and the FP&A row may have a `null` widget. Under expiry/no active deployment the widget can select an old run but label it not in production while agent `forecast.read` still speaks of an approved forecast. This is **reproducible from selector semantics** but not executed in a database during this review.

**Business risk:** “latest official”, “current production”, “latest available approved” and “released outlook” are conflated across surfaces; model rollout may show old numbers or blanks without a shared reason.

**Fix:** centralize a `ForecastResolver(tenant, metric, scope, as_of, selection_policy)` that returns an immutable run identity plus independent `run_official`, `model_current`, `warehouse_published`, `outlook_released` and `stale` flags. Define a coherent policy for *no run yet for newly deployed model*, including an explicit fallback marked stale rather than hiding version differences. Integrate all three consumers with the same resolver.

**Regression:** create A/run101, deploy B without run, add B/run102, expire B, roll back to A; compare Chief of Staff, API forecast payload and FP&A tab at each transition; assert same pinned run/reference or an explicit difference reason. **Status: OPEN. Confidence: High.**

### AG-P1-02 — Forecast-read access and scoped artifacts need a formal contract

**Evidence:** [`harness/sidekick/capabilities.py` lines 53–77](../../auto_ontology/harness/sidekick/capabilities.py) calls `predict.approved.card/latest` with `ctx.tenant_id` only. [`harness/gateway.py` lines 405–470](../../auto_ontology/harness/gateway.py) enforces authenticated context, per-tenant admin switches, authority/read rules, input validation and execution bounds, but the `forecast.read` handler does not check `ctx.user_id`, predictive-role membership or FP&A entity/BU scope. [`harness/sidekick/tools.py` lines 149–166](../../auto_ontology/harness/sidekick/tools.py) adds agent data-object restrictions to `query_data` specifically, not to `read_forecast`. [`fpa/forecast.py` lines 76–90](../../auto_ontology/server/fpa/forecast.py) also ignores the passed `s: Scope`.

**Important nuance:** this is **not evidence of cross-tenant access**. Tenant isolation is explicitly applied. The policy might intentionally make all officially approved company-level forecasts available to all authorized chat users. If so it must be stated, reviewed and tested. The Gateway's module/admin checks do not automatically prove per-object authorization.

**Fix:** document roles and classification of published forecasts. Apply object/metric/entitlement scopes at the capability boundary or restrict its catalog to genuinely shared forecasts. Do not use general SQL privileges as a substitute for `forecast.read` permissions.

**Regression:** user without FP&A access, user with BU-only access, tenant admin, forecasting operator, ordinary employee, and second tenant; test list/card, direct Gateway invocation, chat and widget parity. **Status: OPEN. Confidence: High on omission; exploitability unverified.**

### AG-P1-03 — Figure verification does not prove semantic or version fidelity

**Evidence:** [`harness/sidekick/figure_check.py` lines 19–104 and 109–216](../../auto_ontology/harness/sidekick/figure_check.py) collects numeric values from any result in a run, adds possible sums and derived arithmetic, then verifies whether answer numerals match. It does **not** require a `forecast_run_id`, period, comparator, data version, metric ID and scope to bind each statement to its specific source row. Therefore a number from another period or KPI may match the wrong assertion. In [`harness/sidekick/agent.py` lines 461–510](../../auto_ontology/harness/sidekick/agent.py), the answer precheck requests one correction; if correction fails, the original flagged draft is returned, and if it succeeds, the revised answer is not passed through a second hard semantic verification before return. A post-run figure check is attached as metadata rather than unconditionally blocking display.

**Positive controls:** the code already checks number presence, simple arithmetic, run evidence and a short multi-agent judge. This is a meaningful safeguard, **but not a finance reconciliation engine**.

**Fix:** for material forecast claims introduce structured numeric assertions `{metric_id, run_id, data_version, period, entity, unit, comparator, value, evidence_ref}`; verify tuple values against the exact read result. Check the *final* answer after any correction. When verification cannot complete, present a plainly labelled unverified draft or omit unsupported figures; do not silently promote it to verified.

**Regression:** put two equal numeric values in different periods/metrics/forecast versions; verify swapped-source claims are rejected despite numeric equality; test correction failure, correction introducing a new number, partial team answer and missing evidence. **Status: OPEN. Confidence: High on limits.**

### AG-P1-04 — Chief of Staff cannot directly orchestrate the full Predictive lifecycle

**Evidence:** [`harness/sidekick/tools.py` lines 181–201 and 304–322](../../auto_ontology/harness/sidekick/tools.py) exposes `read_forecast` and `what_if`, not the Predictive Intelligence `run_forecast` or full passport/backtest/monitoring functions. [`harness/sidekick/team.py` lines 88–107, 185–229](../../auto_ontology/harness/sidekick/team.py) describes Noura and module agents with only read/what-if/SQL tools. Yet [`predict/router.py` lines 472–555](../../auto_ontology/server/predict/router.py) has governed endpoints for backtest, validation, deployment and new runs, and [`predict/forecasts.py` lines 129–217](../../auto_ontology/server/predict/forecasts.py) executes governed prediction runs.

**Impact:** for “How accurate is our latest forecast?” the agent may need to reconstruct quality information through generic SQL; for “Run a new prediction” it cannot use a corresponding governed tool, and may conflate a Cockpit what-if with a new predictive forecast. The lack of a sidekick write-capability is also **currently a safety protection**: new official runs and releases must not be introduced by adding a tool without proper approval and side-effect rules.

**Fix:** add read-only `forecast.resolve`, `forecast.quality`, `forecast.compare`, `forecast.model_passport`, `forecast.monitoring` first. Introduce `forecast.run` only through a separate controlled proposal/action boundary with explicit actor permission, run category, model version, as-of, target, idempotency, audit and any relevant human gate. No implicit RUN on READ. **Status: OPEN, design gap.**

### AG-P1-05 — Agent what-if is a different simulation path, without a pinned user-selected baseline

**Evidence:** [`harness/sidekick/capabilities.py` lines 81–128](../../auto_ontology/harness/sidekick/capabilities.py) specifies only `drivers` in `ScenarioIn`; it resolves the live Cockpit baseline via `cockpit.baseline(ctx.tenant)` and then calls `cockpit.what_if(ctx.tenant, ctx.user_id, drivers)`. [`fpa/cockpit/router.py` lines 248–301](../../auto_ontology/server/fpa/cockpit/router.py) uses a fitted driver-model baseline, validates actual driver labels and historical ranges, and **audits** the simulation; no business plan is modified. This is separate from [`fpa/scenarios.py`](../../auto_ontology/server/fpa/scenarios.py) and the plan-based three-statement scenario engine.

**Impact:** when a user asks “What if Brent = 65 compared with our published outlook?”, the current tool does not take a `baseline_plan_id`, `baseline_hash`, fiscal-year period or scope in its input contract. A Cockpit driver-model preview may be useful but cannot be assumed identical to the plan-based scenario or a new predictive forecast.

**Fix:** provide separately named `cockpit.driver_what_if.preview` and `fpa.scenario.preview` capabilities and explicit metadata (baseline kind/version, as-of, driver units, entity scope, financial engine and output type). If a requested driver is not supported by the model, refuse it rather than invent its impact. The current Cockpit `UNKNOWN_DRIVER` / `OUT_OF_RANGE` guards and audit must be preserved.

**Regression:** select published plan A and draft plan B, same driver; ensure explicit baselines produce distinct reproducible results or an actionable unsupported-status; test unknown drivers and audit outage. **Status: OPEN, design/integration gap.**

### AG-P2-01 — Forecast read lacks full version and release metadata

**Evidence:** [`predict/approved.py` lines 20–32 and 79–111](../../auto_ontology/server/predict/approved.py) returns a `run_id`, model version, as-of date, approver, and next/last predicted value for a `card`; its list and card do not carry every necessary `data_version`, `published_to`, release state, current deployment status, metric semantics and scope field. [`harness/sidekick/capabilities.py` lines 53–77](../../auto_ontology/harness/sidekick/capabilities.py) exposes that shape with only an evidence ref `forecast_run:<id>`.

**Fix:** define a shared typed output with `forecast_run_id`, `model_version_id`, `spec_id`, `target_metric_id`, `data_version`, `as_of`, `horizon`, `unit`, `scope`, `model_current`, `warehouse_published`, `outlook_released`, and interval-support evidence; keep compact text rendering in the UI as a view of that typed result.

### AG-P2-02 — Delegation can be overused and is not an engine replacement

**Evidence:** [`harness/sidekick/agent.py` lines 27–60](../../auto_ontology/harness/sidekick/agent.py) instructs the Chief of Staff to use `variance_commentary` for every “why variance” task, and the multi-agent route for combined what-if/variance/forecast questions. [`harness/sidekick/team.py` lines 88–133](../../auto_ontology/harness/sidekick/team.py) gives those members mostly SQL, forecast-read and Cockpit what-if tools, **not** dedicated typed variance and forecasting engines. [`harness/sidekick/crew.py` lines 185–270](../../auto_ontology/harness/sidekick/crew.py) evaluates whether a team is worthwhile but does not solve that typed-capability gap.

**Impact:** extra model latency and a risk that financial decomposition is reconstructed ad hoc from SQL rather than a verified finance engine. **Conditional:** the team agent may correctly read and reconcile data; no defective response was reproduced here.

**Fix:** route direct engine reads/calculations first, use AI functions for bounded commentary, and delegate only genuinely open-ended investigations. Preserve the agent team feature for tasks where evals demonstrate improved quality. Compare cost, latency, reconciliation and answer quality on at least 100 representative tasks.

### AG-P2-03 — Current Agent Tree is not yet a versioned financial Execution Tree

**Evidence:** [`frontend/components/chatPage/AgentWorkspace.tsx`](../../frontend/components/chatPage/AgentWorkspace.tsx), [`harness/sidekick/tools.py` lines 102–136 and 329–338](../../auto_ontology/harness/sidekick/tools.py), [`harness/sidekick/trace.py`](../../auto_ontology/harness/sidekick/trace.py). Capability calls carry execution/trace IDs and statuses, but the chat UI mainly shows team nodes and tool steps; generic tool-step details for `forecast.read` and `scenario.preview` do not consistently include versions, baselines or finance checks.

**Fix:** preserve the existing visual tree and show the real execution types (direct capability, AI function, workflow, autonomous investigator, verification). Each node should link to a typed source artifact, current/stale state and authorization scope. Never display an imaginary separate agent/model run for an ordinary read.

### 15.3 Controls already working in the architecture — do not regress

- Gateway policy checks, strict Pydantic input, per-tenant org switches, execution bounds, concurrency and event recording are present (`harness/gateway.py`, lines 228–566).
- SQL is only callable during an authorized user chat turn classified as a data question, through catalog allow-list, read-only warehouse connection and row/time/cost limits (`harness/capabilities.py`, `harness/sql_guard.py`, `harness/sidekick/tools.py`).
- Sidekick's read-forecast tool cannot directly train/publish a model or release a business outlook; this separation is a useful governance boundary.
- Cockpit what-if validates driver names and ranges and fails if the audit record cannot be written (`fpa/cockpit/router.py`, lines 248–301).
- Special agents have restricted toolsets, runtime budgets, a limited delegation policy and timeout/partial-answer statuses (`sidekick/team.py`, `crew.py`).
- Existing tests cover read-only forecast calls, scenario bounds, allowed agents, permission-related module switches, figure presence and correction on the original draft. Reviewed tests are **not newly executed**, and none replaces a full cross-surface financial verification suite.

### 15.4 Cross-surface regression matrix — REQUIRED

| Scenario | Agent forecast read | Predictive widget | FP&A Forecast tab | Expected invariant |
|---|---|---|---|---|
| A is active with latest official run 101 | A/101 | A/101 | A/101 | Same values, scope, versions |
| Deploy B, **before B first official run** | Explicit A/101 stale or no current run | Same explicit selection policy | Same policy | No hidden A vs null mismatch |
| B gets run 102 | B/102 | B/102 | B/102 | Same run, as-of and intervals |
| B approval expires | Explicit expired/current status | Same | Same | No stale forecast called current |
| Warehouse publication of 102 fails | Platform-store run 102, state unpublished | Same state | Same state | No silent warehouse/chat split |
| BU-only user requests group forecast | Allowed only by explicit object-access policy | Same | Same | All three enforce policy |
| User asks for an FP&A plan scenario | Not the Cockpit what-if by default | N/A | Plan preview | Correct explicit baseline and result type |
| Unsupported driver / no audit service | Refused/failed | N/A | Refused/failed | No invented impact |
| Correct figure from unrelated month | Mark unsupported without matching period/run | N/A | N/A | No numeric-only false grounding |

### 15.5 Proposed acceptance additions

The original exit criteria (section 11) remain in force. In addition, this review cannot close until:
1. One resolver produces consistent forecast selection and statuses across all user interfaces.
2. The intended visibility of tenant-wide approved forecasts is documented and enforced for chat/direct Gateway access, including restricted BU users.
3. Numeric AI assertions are checked against exact metric, period, version, unit and source—not just by number presence—and any corrected final answer is rechecked.
4. Chief of Staff has clearly separated governed read/quality/compare capabilities; new model runs, if exposed at all, require their own controlled action contract.
5. What-if output is identified as a Cockpit simulation or an FP&A plan scenario, with explicit baseline references and no implicit predictive rerun.
6. Agent Tree and traces represent real tool execution and source lineage, without inventing model agents or completed stages.
7. These tests have actually run against suitable synthetic fixtures, with commands, observed results, and Git commit recorded.

## 16. Second-pass control record

| Item | Second-pass result |
|---|---|
| Original 13 engine findings | **Re-reviewed; P0 source behavior unchanged; full 13 not experimentally reproduced** |
| Newly logged findings | **8 integration findings (5 P1, 3 P2)** |
| Tested source control | `main` as seen through the connected GitHub application during review |
| New code changes | **NONE** |
| Documentation update | **This addendum only** |
| Runtime, DB, E2E, ML model tests | **NOT EXECUTED** |
| Report status | **OPEN** |
| Immediate next work | Cross-spec/aggregation P0 fixes; shared forecast resolver and scope tests; agent figure grounding; PIT driver validation |

## FF-V-00 reproduction evidence (22 Nov 2026, base `3e7f3038`, fixture 1.5.0) — findings stay OPEN

`auto_ontology/server/predict/tests/test_ff_v00_goldens.py`, Halvard fixture (`dev_tools/fixtures/ff_v00/`). Evidence:
[FF-V-00 verification](../verification/2026-11-22-ff-v00-baseline/README.md).

| ID | FF-V-00 result | Observed vs independent golden |
|---|---|---|
| PF-P0-02 | **REPRODUCED** (real SQL on PostgreSQL, `dataset.series`) | spec `avg` Brent: Jan 470.0, Feb 840.0 vs 15.1613 (470/31), 30.0; the review's own case 10 and 20: 30.0 vs 15.0 |
| PF-P1-03 | **REPRODUCED** (pure `risk.checks` / `risk.criteria`) | with empty evidence three criteria (overfitting, origin stability, bias) are `not_measured` and still `pass` |
| PF-P0-01 | **REPRODUCED on a real predictive store** | `test_ff_v00_store_integration.py`: run 1 stored for spec 1 with the model version of spec 2, artifact loaded, values labelled USD/bbl; also with a stubbed store; the HTTP route itself not exercised |
| PF-P1-05 | NOT RUN | the cutoff is applied only inside backtest origins; FF-V-00 checks the availability metadata (`available_at` per month) on real SQL, PASS |
