# Predictive Forecasting Engine — functional description

**Module:** Predictive Intelligence · **Where you see it:** the Predictive Workspace (prediction studio), forecast widgets
on dashboards, the forecast inputs of the FP&A forecast · **Owner:** the model owner of each prediction

## 1. What it is for

The Predictive Forecasting Engine answers: *what will a business driver be in the coming months, and how much can we
trust that?* — production, prices, throughput, volumes. It produces **model forecasts** with ranges, under a governed
model lifecycle. A model forecast is an input: the official financial outlook is made by the Financial Forecasting
Engine and released in the W02 forecast cycle.

## 2. The data it uses

| Data | Notes |
|---|---|
| **Prediction specification** | what is predicted: the source table and measure, how daily data becomes a month (sum, average or count; a flow or a month-end stock; per day), the unit, the horizon, the risk tier |
| **History** | the measure from the organisation's warehouse, by month |
| **Availability** | when each month became known (a publication column, or month end + a lag) |
| **Drivers** (optional) | other series that move the target, with when each value became known |

## 3. What it calculates

**From daily data to a month:** a *flow* is summed or averaged as the specification says; a *stock* takes the month-end
value; *per day* divides by the days observed. A month cut short is left out. Agreed: a monthly average is the average
over the days (time-weighted).

**Models.** Always the baselines (Naive and, with two seasons of history, Seasonal Naive), then the candidates that fit
the history: AutoETS, AutoARIMA, AutoTheta, a gradient-boosting model on lags (and on drivers), and AutoGluon when it is
available.

**Backtests.** Several origins (never one random split); at each origin a model sees only the months known then; the
last horizon is kept as a holdout. Measures: MAE, WAPE, bias and the coverage of the 80 % and 95 % ranges (ranges from
the model's own backtest errors).

**Model risk checks.** Overfitting gap, stability across origins, bias per segment, dependence on the one or two
largest features, and the leakage gate.

## 4. Governance

- **A refused run is audited**, and a model version trained for an earlier target or horizon of its prediction is
  refused.

- **A model runs only under its own prediction:** a forecast run with a model version of another prediction (another
  target, unit or grain), or one trained on another prediction's data, is refused before the model is loaded, run or
  anything is written.

- **Lifecycle:** a developer builds a version; a validator validates it; an approver approves it into production;
  separation of duties (nobody approves their own model; higher tiers need two approvers).
- **Official run:** from the version in production, by a forecast operator, approver or administrator (or the
  scheduler); it is refitted on today's data and checked before it is stored.
- **Exploratory run:** any version, by a model role; never official.
- Forecast values are append-only: a forecast a committee used is never rewritten.
- Official runs are published to the warehouse (`predictive.approved_forecast`) for the dashboards and FP&A.

## 5. What you see

The model comparison (baselines and candidates with their backtest measures), the version in production and its
approvals, the forecast with its 80 % / 95 % range, the risk checks, explanations (which drivers moved the forecast),
and monitoring against actuals as months close.

## 6. Agreed definitions (owner, 22 November 2026)

| Topic | Definition |
|---|---|
| Monthly average | time-weighted average over the days observed; a month cut short is not a month |
| Point in time | a forecast uses only what was known at its date; a driver published later is replaced by the last value known then |

## 7. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| The one driver model in production (Site power, demo) was trained on drivers' actual future values | it can look better in testing than in use | its next retraining and approval (new versions are fixed, FF-PF-08) |
| Models approved before 23 November 2026 may hold their 80% range outside ±10 points; boosting models have no 95% range | do not use a range marked too narrow for headroom decisions | their next retraining and approval; more test history |
| Publication to the warehouse needs the organisation's writer role; without it official runs stay *failed* (shown, retried) | dashboards read the last published forecasts | configuration per organisation |
| Physical rates are not weighted by production days | a month with a shutdown weighs like any other | data contract (a production-day source) |
| Forecast tiles in saved dashboards and the Predictive module's own screens do not yet check the FP&A scope | someone with a narrower FP&A scope and access there can still read a company forecast | owner decision on who reads company forecasts, then a next step |

## 8. Release notes

### M4 FF-PF-11 — Company forecasts follow the FP&A scope · 23 November 2026 · *in review*
- **Who sees a forecast in FP&A:** official forecasts cover the whole organisation, so only people with a whole-organisation FP&A scope read them. Someone limited to an entity, business unit or cost centre gets a plain message instead of model names, versions or figures.
- **Where:** the Forecast tab, forecast readiness, the model passport, the FP&A Home card, both forecast widgets and their picker, and the evidence for prepared work.
- **Today:** nobody's screen changes. Corvane's 7 FP&A users all have a whole-organisation scope; the 7 limited users at Cedarline and Qarnet are in organisations with the FP&A module off and no official forecast.
- **Limitations:** forecast tiles in saved dashboards and the Predictive module's own screens are not covered yet. A forecast selected for one entity is also closed to that entity's users, because a selected value is not yet linked to the FP&A hierarchy.

### M4 FF-PF-10 — A forecast says what it covers · 23 November 2026 · *released*
- **The model passport** now shows what a forecast covers. If it carries a business unit but reads the whole table, it says the
  unit is only a label.
- **A new prediction can be limited** to one entity or segment through the API. That value filters its source, its history
  check and its data chain; an unknown value is refused. Its drivers stay company-wide, and the passport says so.
- **Still open:** the configuration screen has no picker, so a prediction made there with a business unit still reads the whole
  table and only the passport says so. Whether a unit must require a filter is an owner decision.
- **Existing predictions are unchanged.**
- **Measured:** all 9 Corvane production models read a table with one series. Three demo models are labelled with a unit but
  sum everything: Site power (12 facilities, 2 models) and Produced water (6 fields).

### M4 FF-PF-09 — One decision date per forecast · 23 November 2026 · *released*
- **New model versions** are tested and run as if decided a fixed number of days after month end. A target or driver month
  published after that date is not used. The days come from the specification (API), else from the typical delay of the
  months before the first test run. The rule is fixed when the version is trained and shown in its passport.
- **Versions already trained keep their current behaviour**, also when refitted.
- **Measured:** see `docs/verification/2026-11-23-ff-pf09-forecast-cutoff/`. Site power with drivers was not re-run.
- **Limitations:** 12 of the 13 production models, including all Corvane models, have no publication date in their data and
  assume a month is known on its last day, which is optimistic for closed financials. A real close calendar per organisation is
  an owner decision. The store keeps one current value per month, so a later correction of a past month cannot be replayed as
  it was known then.

### M4 FF-PF-08 — Driver models train the way they forecast · 23 November 2026 · *released*
- **New driver models** learn from the driver values that could have been projected at each past moment, using only what was
  published by then and the same calculation as the live forecast. Each version records how it built them.
- **Driver screens** of a new version show the value the model used, labelled as projected.
- **Models in production are unchanged**, also when refitted, until a new version is trained and approved by a named person.
- **Measured on one re-run with today's driver data (rolling test / holdout error):** Site power 1.23% / 1.00% with the old
  training, 1.08% / 1.30% with the new, 1.00% / 1.26% without drivers. Fleet diesel 7.04% / 14.87%, 7.56% / 15.52%, 7.77% / 15.40%.
  These differ from the figures stored on the model page; see `docs/verification/2026-11-23-ff-pf08-train-serve-parity/`.
- **What this means:** with honest inputs these two driver models do not clearly beat the same model without drivers. Corvane
  has no driver model in production.

### M4 FF-PF-06 — How far you can trust a forecast range · 23 November 2026 · *released*
- **The model page states the evidence behind each range**, outcome first, e.g. Corvane Operating costs: *"80% range is too
  narrow: held 62.5% of outcomes. Tested on 2 test runs per forecast month; 4 required. Do not rely on it for headroom
  decisions."* A 95% range that cannot be calibrated says *not available*; none is invented.
- **New production approvals** need the 80% range tested on at least 4 runs per forecast month (a proposed minimum), or a
  named override with a reason. A material prediction can also require 95%. Models already in production are unchanged.
- **Measured:** Corvane's 3 gradient-boosting production models have 2 test runs per month and no 95% range; its ARIMA/ETS
  models have 6, but most of their 80% ranges held only 65-72%.
- **Owner decision, 23 November 2026:** new approvals need the 80% range to hold 70-90% (±10 points), also for specifications
  stored with a wider tolerance. Models already in production and their recorded evidence are unchanged.

### M4 FF-PF-04 — Not measured is not a pass · 23 November 2026 · *released* (PR #36)
- **Acceptance:** for a production prediction (tier 2 or 3), a risk check that could not be measured no longer counts as
  met. It needs the evidence, or an administrator's named override with a reason. No model now in production is affected.
- **Monitoring:** drift, performance and interval coverage say **Not measured** when there is nothing to measure, and
  such a model is no longer "healthy" (Sahra's ECL forecast: before *Healthy, 6 OK*; now *Watch, 4 OK, 2 not measured*).
  Interval coverage counts only complete intervals and is judged from 6 matured forecasts (a proposed minimum).
- **Correction:** the M4 measurement said Corvane's 9 production models had no validation. They were approved in
  administrator mode, where one recorded approval by someone who did not build the model stands for validation.
- Still open: Corvane has no monitoring run yet; the leakage check records that a time gate ran, not proof of no leakage.

### M4 FF-PF-05 — Publication you can see · 23 November 2026 · *released* (PR #35)
- **Found:** none of Corvane's 17 official forecast runs had ever reached the organisation's warehouse — the
  publication failed every time (the writer role is not configured) and the error was only written to a log. The
  dashboards and the Chief of Staff kept reading the forecasts loaded on 4 September, while the model screen said the
  dashboards read the new run.
- **Now:** every official run has a publication state — *published* (with when), *pending*, or *failed* with the
  reason and the attempt — shown in the model's lineage ("Not published to the organisation's warehouse … Dashboards,
  AI insights and the Chief of Staff do not read this run until it is published"); "Where it is used" names the
  dashboards only for a published run. Failed publications are retried with every new official run, and a forecast
  operator, approver or administrator can retry them at once; every attempt is in the audit trail.
- **Still needed (configuration):** Corvane's warehouse writer role (`AO_WAREHOUSE_WRITER_DSN_CORVANE_ENERGY_GROUP`,
  `scripts/provision_app_roles.sql`). Until it is set, Corvane's runs stay *failed* with that reason.

### M3 FF-PF-03 — Finishing M3 as the review asked · 23 November 2026 · *released* (PR #34)
- **What a monthly target is, stated and checked.** A prediction's target is one of: a month's total (sum), a daily rate
  (total ÷ days), a time-weighted average (each day once: prices, rates), an **observation-weighted average** (new:
  every reading counts), a count, or a month-end value (a stock; also the number of rows in a month-end snapshot).
  Settings without one meaning — a stock per day, an observation-weighted average per day or of a stock — are refused
  when the prediction is saved. Every existing prediction of every organisation passes (checked 23 November 2026).
- **A refused run is recorded** in the audit trail (who, which prediction, which model version, why).
- **A model knows what it was trained for:** a new model version stores a fingerprint of its prediction's target and
  horizon; once the target or horizon is changed, running that older version is refused ("train a new version").
- Not done (needs data): weighting physical rates by production days — the sources record no production days.

### M3 FF-PF-02 — Monthly averages that are averages · 22 November 2026 · *released* (PR #33)
- **Fixed:** a prediction whose target is an average (a price, a rate) summed its daily averages over the month: a
  monthly Brent of **470** instead of **15.16** USD/bbl (January 2026, test data), and 10 and 20 gave 30 instead of 15.
  The history, the model and the forecast of such a prediction were wrong by roughly the number of days. Now a monthly
  average is the average over the days observed; a day with several readings counts once; missing days do not count
  as zero; a leap February has 29 days; a month cut short is left out. Sums, per-day rates and month-end stocks are
  unchanged. **No stored prediction was affected:** in the data checked on 23 November 2026 no organisation has an
  average target outside the per-day route (Corvane's three averages are per day, which was already right); the fix
  makes the route safe before anyone uses it. Likewise, FF-PF-01's mismatch never occurred in a stored run.

### M3 FF-PF-01 — A model runs only under its own prediction · 22 November 2026 · *released* (PR #32)
- **Fixed:** an exploratory run could use a model version of another prediction — e.g. the Brent price prediction
  (USD/bbl) run with a production model (kbbl), storing kbbl values labelled USD/bbl. Now such a run is refused with
  *"Model version … belongs to another specification"* before any model is loaded or anything is written. Running a
  version under its own prediction is unchanged.

### M0 FF-V-00 — Independent test baseline · 22 November 2026 · *released*
- Nothing changed on screen. Hand-calculated expected results now check the monthly aggregation (sum, average, per
  day, month-end stock, partial months), point-in-time availability and model risk automatically.
- Proven with exact figures: a cross-prediction model run (stored under the wrong prediction with the wrong unit) and
  the summed average (470 vs 15.16; the roadmap's own example 10 and 20 gives 30 instead of 15). Both stay open for M3.
- Agreed definitions recorded (§6).

## 9. M7 Dashboard integration (product direction · 22 Nov 2026)

**No engine or release-status change is implied.** Multi-Metric Forecasting belongs in the **existing Forecast & Outlook** dashboard, reusing `MetricExplorer`, forecast widgets, model run passports, backtests, driver impact and governance. The user can select multiple **separately versioned** model forecasts; a set of selected metrics is not a joint multivariate ML model, nor does it automatically reconcile a Three-Statement outlook. Any approved predictor driver proposed to Scenario Planning must pass point-in-time, tenant/entity, version, quality and **BOUND** checks. `Explain Drivers` is a contextual popup across Forecast & Outlook, Performance & Variance, Scenario Planning and the FY+1 Target Report; SHAP is model attribution, **not causality**.

Documentation: [Cross-dashboard M7 map](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md) · [M7 Metrics Inventory](../scenario/M7_METRIC_FORECAST_INVENTORY.md) · [M7 Product Contract](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md). The open PF-P0/P1 corrective actions remain required before financial release claims.
