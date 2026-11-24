# Predictive Intelligence

A module on top of the ontology, the tenants' own databases and the platform's AI: it finds prediction opportunities,
tests them like a model team would, has people validate and approve them, and then publishes versioned forecasts the
business can query. It works for any organisation: everything it reads comes from that organisation's catalog and
data, and it is scoped by tenant everywhere.

The design rule: **AI may propose and prepare; it never decides that a model is fit for production.** Discovery,
training, independent validation and production use are separate steps, and the separation of duties is enforced by
the API, not by the screens.

## V3.1 upgrade handoff — forecasting is Workspace-owned, Harness is being upgraded

**Current engine source and historical implementation below remain valid only where confirmed in current code.** The planned [Harness V3.1 upgrade](architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) uses certified Company Brain reads and typed capabilities; it does **not** make the Chief of Staff the owner of Predictive runs. A new production/model forecast starts in the **Predictive Intelligence Workspace** and is saved with spec/model/dataset/run/version and quality evidence. The **FP&A Forecast / Latest Estimate** belongs to the FP&A Workspace and W02 release, consumes an explicitly pinned Predictive driver if authorized, and is a distinct approved business object.

**Priority:** [ROADMAP.md](../ROADMAP.md) — resolve the [independent Predictive P0/P1 review](reviews/2026-11-20-predictive-forecasting-engine-review.md) after the Variance foundation: prevent cross-spec model use, correct AVG vs SUM semantics, fix PIT/driver train-serve methodology, risk evidence, publication status and scope. An `official` Predictive run is not equivalent to an approved FP&A business outlook or certified Company Brain publication. User and agent access is limited by tenant, module, entity/BU and classification; CFO/Admin module visibility never bypasses approvals. All work is **planned until independently tested**.


## The pipeline

| Step | What happens | Who | Where |
|---|---|---|---|
| 1 Discover | The model reads the ontology (tables, columns, business descriptions) and proposes forecast and classification targets with a definition, horizon, value, risk class and validation method | AI | `predict/discovery.py` |
| 2 Feasibility and pre-test | Every proposed table and column is checked against the catalog (nothing else is ever queried); the history is **measured** on the data (periods, gaps, events) against the screening rule (24 months by default, configurable; 10 hard minimum). Then every forecast target is **pre-tested**: the two baselines and AutoETS, AutoARIMA and the lag-feature model on rolling backtests (at most 6 months ahead, at most a sixth of the history), against the acceptance criteria. Status: *feasible* (a model already meets the criteria), *below criteria* (enough history, but a simple rule is as good), *below the screening rule*, *insufficient*. Every status other than feasible carries a **recommendation** written from the measurements (no model): what is missing, until when to collect, or what the business can do instead (use the simple rule, add a driver, forecast a broader total or a shorter horizon). A target already open or configured is not proposed again; up to 8 forecasts per scan, assessed in parallel | code | `discovery.py` |
| 3 Configure | A person configures a prediction (purpose, definition, business unit, business owner, horizon, tier, engines, acceptance criteria, retraining policy, residency); below the screening rule or below criteria needs a written reason; an administrator approves the specification. Default acceptance criteria (each configurable per specification): rolling WAPE at least 2% better than the best baseline, holdout WAPE at most 10% worse than the baseline's, 80% interval coverage within ±20 points, absolute bias at most 8% | admin / developer | `POST /predict/specs`, `/approve` |
| 4–5 Dataset and quality gate | Warehouse-neutral SQL (one GROUP BY on the date column) through the tenant's connector, shaped per month (stock: value at the last date; flow: sum or per-day average). Each period carries **when it was known** (an availability column such as `data_available_at`, or period end + a lag). Pandera schema, missing months, outliers, level shifts (possible definition change), late data, negative values, partial last month | pipeline | `predict/dataset.py` |
| 6 Model router | Baselines always (Naive; Seasonal naive with two years), then the candidates the history supports: AutoETS, AutoARIMA, AutoTheta (StatsForecast), a lag-feature gradient boosting model (scikit-learn, direct multi-step), and AutoGluon TimeSeries (AutoML) run by the isolated AutoML worker `workers/automl` (ADR-0002) when `AUTOML_URL` is set | pipeline | `predict/engines.py` |
| 7–9 Backtests | Rolling origins (up to six) whose forecast windows end **before** the holdout, the **point-in-time gate** at every origin (a period not yet known at the origin is excluded and reported), a holdout of the last horizon used once after selection. MAE, WAPE, bias, coverage of the 80% and 95% intervals, WAPE by step, stability across origins. ML intervals are sequential split-conformal: each origin is calibrated only on errors of earlier origins, with the finite-sample rank ⌈(n+1)·level⌉; where that rank exceeds the errors available the interval is reported as unavailable ("insufficient calibration"), never guessed | pipeline | `engines.backtest` |
| 10 Explainability and robustness | SHAP and permutation importance for the ML model; the fitted form for statistical models; sensitivity to ±5% on the last value and to a −10% shock on the last three months. Attributions are labelled as "what the model uses, not causes" | pipeline | `engines.explain`, `engines.robustness` |
| 11 Model passport | Purpose, data and quality gate, method, backtests, benchmark against every model of the experiment, acceptance criteria, explanations, robustness, limitations, monitoring plan, governance state and lineage (experiment, MLflow run, dataset) | code | `forecasts.passport` |
| 12 Validate and approve | Submit (developer) → independent validation with a ten-item checklist (validator) → business sign-off (the specification's owner) → approval (approver; two different approvers for tier 3) → production authorisation (approver, pins the version, expires) | people | `predict/governance.py` |
| 13 Forecast | Official runs only from the version in production, **refitted on the data known today** with the approved engine and parameters (a new dataset version when the data changed; a failed rebuild or quality gate refuses the run). Exploratory runs are labelled. Values with 80/95% intervals are append-only | scheduled or on demand | `forecasts.run_forecast` |
| 14 Publish | Official runs are written to the tenant's own database, `predictive.approved_forecast` (with a table comment that runs, dates and scenarios must not be added), and the database is re-ingested so the chat and dashboards can query it. Written as the organisation's own writer role (`AO_WAREHOUSE_WRITER_DSN_<DB>`, `scripts/provision_app_roles.sql`: schema `predictive` only), in one transaction; without the role the run stays unpublished and the reason is logged (roadmap spec 0.5) | code | `forecasts._publish` |
| 15 Monitor | Data freshness, drift (PSI of new periods against the last 12 training periods), performance and interval coverage on matured forecasts, model age, approval expiry, usage. An alert records a review in the audit trail; retraining is proposed, never promoted automatically | code + review | `forecasts.monitor` |

## Governance (enforced by the API)

Tiers are a product classification, not legal categories: **1 Exploratory** (never official), **2 Decision support**
(independent validation, business sign-off, one approver; approval valid 365 days), **3 Material use** (two different
approvers; 180 days).

**Fixed rule: the Forecasts page shows production forecasts only.** The Forecasts page (`/forecasts`, `GET
/api/predict/forecasts`) lists a prediction only when it is approved and runs in production: an active deployment and an
official run from it. This holds for everyone, administrators included. Experiments, exploratory runs, predictions
that never ran and their status labels belong in the model work areas (Admin → Predictions), never on the page people
use. The same holds for forecast widgets: a widget draws only the latest official run of a version in production.

**Single administrator in administrator mode (product owner decision, 10 Nov 2026).** In *Administrator approves*
mode one administrator may decide alone — also on a model or specification they built: approve, override, deploy and
roll back (`governance.solo_admin`). The approval is audited with `single_admin: true`. Tier rules still hold (tier 1
never in production; tier 3 needs two different administrators). The rules below apply in full in *Separate roles*
mode and to anyone who is not an administrator.

**Four eyes in separated mode (9 Nov 2026).** Enforced in `predict/governance.py`, not in the screens:

- The **developer** of a model version — whoever created it or started the experiment that produced it — may not
  approve, validate, sign off, override its acceptance criteria, deploy it or roll back to it. The API says why: "You
  built this model, so another person must approve it." Decisions a developer recorded before this rule never count
  towards production (the approval center ignores them).
- The person who **wrote a specification** may not approve it ("You wrote this specification, so another person must
  approve it"), and may not name themselves its business owner. A specification is approved by an administrator or an
  approver (`POST /predict/specs/{id}/approve`).
- **Nobody grants themselves a governance role** (`PUT /predict/roles`); another administrator must. Giving up your own
  role is allowed.
- **Tier rules hold in both modes**: tier 1 is never approved or authorised for production; tier 3 needs two different
  approvers (in administrator mode: two different administrators, neither the developer).
- **Changing the approval mode** needs a reason and is audited (`approval_mode_changed`, with from and to). Switching
  to administrator approval, the weaker mode, is **refused (409) while any model version is in an approval flow**
  (submitted or validated): finish or reject them first. Switching to separate roles is always allowed. (Chosen over a
  second administrator's confirmation: simpler, with no pending state to keep.)
- **Official forecast runs** (`POST /predict/specs/{id}/forecast` on the version in production) need the role
  `forecast_operator`, `approver` or administrator; exploratory runs need a model role as before. A future scheduler
  calls `forecasts.run_forecast(..., system=True)` from code only (no route passes it); such a run may only be official
  and is recorded as `system:scheduler`.

**Who approves (Settings → approval mode).** The default for every organisation is **admin**: an administrator who did
not build the version approves it, with a reason; that one decision stands for validation, sign-off and approval
(`POST /predict/models/{id}/admin-approve`), and the version is approved when the tier's number of different
administrators approved it (approvals recorded by approvers under separate roles count too). Admin mode merges roles; it never lets one person do both sides. An organisation with a
single administrator who also builds the models therefore needs a second administrator, a non-administrator model
developer, or separate roles. An administrator can switch the organisation to **separated** roles; then the rules
below apply as well.

- The developer of a version may not validate, sign off, approve or deploy it (above).
- The validator of a version may not approve it; an approver may approve a version only once.
- Only the business owner named in the specification signs off.
- An approver may not have validated the version (any validation round), and a version cannot be re-validated once
  an approval exists.
- **Administrator override of an acceptance criterion** (`POST /predict/models/{id}/override`): never by the
  version's developer; only a failing
  criterion, only before the version was ever deployed, always with a reason; recorded append-only (`pi_override`)
  and shown on the passport, the governance card and in the audit trail. It never skips validation, sign-off or
  approval.
- Approval expiry counts from the approval date (tier 2: 365 days, tier 3: 180); an expired deployment becomes
  `expired`; deploy and rollback run in one transaction with a row lock, and one active deployment per prediction is
  enforced by a unique index; a rollback re-checks the target version's approval.
- Production authorisation is refused (409) until: the specification is approved, the data quality gate did not fail,
  every acceptance criterion is met, the independent validation passed, and the sign-off and approvals of the tier
  are in. It supersedes the previous deployment (never deletes it). A rollback re-activates an earlier production
  version, with a reason.
- Every decision needs a reason; every action is in `pi_audit`. `pi_audit` and `pi_forecast_value` are append-only (a
  database trigger refuses UPDATE and DELETE), so a forecast a committee used is never rewritten.
- Roles (`model_developer`, `validator`, `approver`, `forecast_operator`) are granted per organisation by its
  administrators, never to themselves. An administrator also counts as a model developer.

## Data model (`platform_store`, every row carries `tenant_id`)

`pi_candidate`, `pi_spec`, `pi_dataset`, `pi_experiment`, `pi_model_version`, `pi_validation`, `pi_approval`,
`pi_deployment`, `pi_forecast_run`, `pi_forecast_value`, `pi_explanation`, `pi_monitoring`, `pi_audit`, `pi_role`,
`pi_setting`, and the view `approved_forecasts`. Datasets (CSV, versioned by SHA-256) and model artifacts live in the
`predict_data` volume at `/data/predict`; MLflow keeps its metadata in the Postgres database `mlflow` and its
artifacts in the `mlflow_data` volume (see MLflow below).

## Screens

Admin → **Predictive Intelligence** has two entries: **New predictions** (`/settings/predictive`: Discover, Configure,
Experiments, Approvals: everything before production) and **Governance & Monitoring**
(`/settings/predictive/governance`: Governance with only the deployed models, Monitoring, Run tracking, Widgets, People &
audit). The nav rail's **Models** (`/models`) shows all tabs. Governance, Monitoring and Approvals filter by **business
unit** (a field of the specification, set when configuring; default "Company-wide") and then by **prediction variable**
(the target measure); the filters live in the URL (`?bu=&var=`). Discover shows compact opportunity cards (what it
predicts, horizon, measured history, risk, feasibility) with a details sheet for the full proposal. The approval center
says the **next step** and who can take it (the role holders by name), and shows the reason field only to a person
with an action. Every decision asks its reason in an in-app dialog (never the browser's `prompt()`).

- **Driver analysis** (`GET /predict/insights/models/{id}/drivers?step=`): how the forecast for one month is built up,
  as a waterfall. The lag-feature model: exact SHAP values of its step model at the forecast origin, in the forecast's
  unit (they add up to the forecast). Statistical models use no inputs: their forecast is split into the history's
  level (STL trend), the season of the target month and the model's own trend and adjustment. Below it, overall
  importance (SHAP mean |value|). On the Forecasts Drivers tab, in Experiments (any model of the experiment) and in the
  passport. Labelled everywhere as what the model uses, not causes.
- **Deployment wizard** (Configure on an opportunity; `/predict/insights/wizards…`): eight steps from proposal to
  production: define, data & pre-test (the monthly history the model learns from), criteria, specification (create,
  administrator approves), experiment (live progress), choose model (criteria, overrides, drivers; submit), approvals
  (validation, sign-off, approval: each person sees only the actions of their role) and go live (authorise production,
  run the official forecast, publish a widget). The draft (step, form, chosen specification and model) is saved on
  the server after every change (`pi_wizard`, per person and candidate); the rest is read back from the objects
  themselves. Closing the window loses nothing: **Continue where you stopped** on New predictions reopens it, and the
  URL (`?wizard=`) survives a reload.
- **Drivers per month** (`GET /predict/insights/models/{id}/drivers/timeline`): for every month the model has seen and
  every forecast month, how much each input pushed the value up or down, as diverging stacked bars (SHAP values of
  the one-month-ahead model for the history and of each step model for the forecast; STL trend, season and
  remainder for statistical models). Click a forecast month for its waterfall. On the Forecasts page both views
  explain the official run itself (`?run_id=`): its own data version and the approved model refitted on it, so the
  figures equal the published forecast.
- **Training data** (`GET /predict/insights/datasets/{id}`, `/csv`): source and shaping, statistics, the series by
  role (training, rolling backtests, holdout) with outliers, the quality gate, every month with its source rows and
  when it was known, the model versions that used it, and a CSV download (audited).
- **Runs & registry** (`GET /predict/mlflow`, `GET /predict/insights/runs`, `/runs/{run_id}`): one screen for what
  MLflow keeps — the workspace in figures, the model registry as cards (which version carries `production`, who
  authorised it and when) and the runs of the organisation: filter by prediction, tick runs to compare WAPE, holdout
  WAPE, bias and coverage side by side, open a run for its metrics, parameters, tags and artifacts. Model health cards on Monitoring
  summarise the checks per prediction.
- **Governance** shows each model as a compact card (like a prediction opportunity): status, engine and developer,
  its registry version, rolling and holdout WAPE, how many acceptance criteria are met, the approval center and its
  training run (opens in Runs & registry).
- **AI label in the chat**: an answer that reads the published forecasts (`approved_forecast`) carries a quiet
  "AI forecast · approved model" label, so people see that a model, not recorded data, produced those figures.
- **Horizon limit**: a history of n months can test at most (n − min_train) / 2 months ahead (36 months → 9). The
  wizard and the specification refuse a longer horizon with that explanation; an experiment that finds it too long
  says so in plain words (no traceback on screen), and a specification without models can get a shorter horizon
  (`POST /predict/specs/{id}/horizon`, back to draft for re-approval).
- **Widgets** (`/predict/insights/widgets…`), eight kinds: headline figure, chart with bands, monthly table, compact
  trend, monthly bars with whiskers, change against the latest actual, expected range per month, next three months.
  For now they are shown on the Forecasts page only; people add forecasts to their own dashboards as tiles
  (`GET /predict/insights/forecast-tiles`). Earlier: an administrator publishes an approved forecast to people as a widget
  (headline figure with interval, chart with bands, monthly table, compact trend) for a horizon, on the chat home,
  the dashboards and/or the Forecasts page, for everyone or a role, with a live preview and a reason; withdrawing keeps
  the record. Only a prediction with an official run can be published. Table `pi_widget`.
- **Forecasts** (`/forecasts`, Analyse): the Forecast Catalog and Explorer for business users. Approved predictions only
  (the model team also sees exploratory ones, labelled). Expected value at the chosen horizon (3, 6 or 12 months, up to
  the approved horizon), the 80% interval with how often it held in backtests, the latest actual, status and who
  authorised it; a chart of history and forecast with 80/95% bands and a plain-language reading; Drivers; Model
  (backtests, acceptance criteria, production approval); Ask in chat.
- **Models** (`/models`, Settings in the nav rail; also **Admin → Predictive Intelligence**, `/settings/predictive`, for
  administrators): the Model Governance Center. Discover (Model Opportunity Cards with measured
  feasibility), Configure (specifications; the configuration drawer with advanced settings), Experiments (steps and the
  model comparison table), Governance (the approval center and model passport per version, with only the actions the
  person's role allows), Monitoring, People & audit (roles and the audit trail).

## Demo state

- Sahra Gulf Bank: *Portfolio ECL forecast* (3 months, tier 2): 17 monthly snapshots, below the screening rule, configured
  with a reason; AutoTheta beat the naive baseline (rolling WAPE 2.7% against 7.4%), validated by Rania Aziz, approved
  and authorised by Faisal Al Rashid (fictional accounts); the official run is published to `mena_ecl.predictive`.
- Azirra Basin Energy (synthetic): seeded by `dev_tools/seed_azirra_predict.py` (resets only the synthetic tenant via
  `POST /predict/demo/reset`):
  - *Produced water forecast* (Field Operations, 6 months) in production: the lag-feature model beats every baseline
    (rolling WAPE about 5% against 13%) and meets every criterion; validated by Maya Fares, signed off by Leena Haddad,
    approved and authorised by Hala Nasser; published as two widgets (chat home and Forecasts: next month; dashboards:
    the outlook).
  - *Site power forecast* (Facilities & Utilities) in production the same way (AutoARIMA, about 0.6% against 4%), published
    as a compact trend on the chat home and the dashboards.
  - The seed overrides an acceptance criterion only when nothing but interval coverage fails on too few months; with
    the current defaults no override is needed.
  - *Oil production forecast*: no model beats the naive baseline once the backtests no longer overlap the holdout
    (before the fix of 8 Nov 2026 they appeared to), so nothing is submitted. An honest result: smooth decline is hard
    to beat with last month's value.
  - *Revenue forecast* submitted but blocked (no candidate met the acceptance criteria), with an exploratory run visible
    to the model team only.
- The bank's approved ECL forecast was trained before the 8 Nov 2026 backtest fix; its stored evidence still shows the
  old (overlapping) backtest. Re-running its experiment gives AutoTheta about 2.1% against 8.6% for naive.

```bash
docker compose exec -T auto-ontology python - < dev_tools/seed_azirra_predict.py
```

Demo sign-in (local only, quick sign-in on the login page): the Azirra admin (developer), Leena Haddad (business owner),
Maya Fares (validator), Hala Nasser (approver); for the bank Rania Aziz (validator) and Faisal Al Rashid (approver).
Passwords are in `.env`, never committed.

## Technology and licences

StatsForecast (Apache 2.0), scikit-learn (BSD-3), SHAP (MIT), Pandera (MIT), MLflow 3.18 (Apache 2.0: the skinny client
in the app, the official server image plus the Postgres driver in `deploy/mlflow`), PostgreSQL. All permissive and fit for a closed-source SaaS; check the
full dependency tree before a release.

## Not built in this release (honestly)

- Classification targets (e.g. migration to stage 3, a well shut-in) are discovered and measured but not trainable yet.
- AutoGluon runs in the AutoML worker (docs/adr/ADR-0002); MLForecast is not installed; Dagster orchestration, Evidently monitoring, Feast and hierarchical
  reconciliation (HierarchicalForecast) are not used: the pipeline runs as recorded steps in the API process.
- Segment-level validation and scenario forecasts (the Scenario Explorer) are not built.
- Forecasts run on demand; no scheduler yet. Monitoring of matured forecasts starts when the first target month has
  passed and its data is loaded.
- Separate development, validation and production environments, and isolated training workers without network
  access, are deployment work still to do.

## Tests

`e2e/tests/predict.spec.ts` (the Admin split, drivers, training data, the in-app reason dialog, acceptance dropdowns
and the override, run tracking, widgets and where people see them, and the API rules below); earlier: the business owner sees the approved forecast with its interval and reading and no
exploratory one; the horizon selector; the model team sees the experiment table and a blocked authorisation with
"not met"; the developer gets no validation or authorisation buttons; in the API the developer cannot validate, the
approver cannot deploy a blocked version (409), the owner cannot start runs (403), another organisation cannot read the
forecast; no horizontal scroll at 375 px.

## Drivers, approval by an administrator, and the widget step (8 Nov 2026)

- **Drivers.** A specification can name drivers: measures from the organisation's other sources (for Azirra the
  weather service, SAP PP plant output, SAP PM maintenance orders, SAP HCM headcount, the IT change calendar). The
  wizard suggests them (`GET /predict/insights/candidates/{id}/driver-suggestions`: measures whose monthly series move
  with the target, with their correlation and an X-against-Y plot); the person ticks them. The experiment then adds
  **Gradient boosting with drivers** (`gbm_drivers`): for each step, the series' own recent changes plus how much each
  driver changes from now to the target month. A driver's future values are projected from what is known at the
  origin (the same month last year for a seasonal driver, else the last value), in the backtests and in the forecast
  alike. SHAP then shows per month how much each driver moved the forecast, and `GET …/models/{id}/drivers/xy` gives
  each driver against the target month by month (with a straight-line fit and the correlation) and what the model
  learned from it (the change in the driver against its SHAP effect). Association, not proof of cause.
- **Who approves.** Per organisation (`PUT /predict/settings/approval-mode`, People & audit): *Administrator* (an
  administrator who did not build the version approves with a reason, `POST /predict/models/{id}/admin-approve`; an
  administrator or approver who did not build it takes it live; see the four-eyes rules above) or *Separate roles* (validator, business owner, approver; never the developer).
  Azirra uses administrator approval; the bank uses separate roles.
- **Wizard, nine steps**: …, Approval, **Widget** (choose the widget and see it with the chosen model's forecast,
  `GET /predict/insights/models/{id}/widget-preview`), **Go live** (one action: authorise production, make the
  official forecast, publish the widget on the Forecasts page).
- Demo: `dev_tools/seed_azirra_drivers.py` adds *Site power forecast with drivers* (outside temperature and plant output;
  temperature explains the summer peak) without resetting anything.

## MLflow (8 Nov 2026)

A tracking server runs as the docker compose service `mlflow` (`deploy/mlflow`: the official MLflow 3.18 image plus
the Postgres driver; metadata in the database `mlflow`, artifacts in the volume `mlflow_data`). The app reaches it at
`MLFLOW_TRACKING_URI` (`http://mlflow:5000/mlflow`); it has no host port.

- **One workspace per organisation** (MLflow workspaces; the tenant id with hyphens, e.g. `demo-mena-energy-001`).
  The backend binds every MLflow call to the caller's workspace (`predict/tracking.py`, `scope`).
- **What is logged**: every training run (parameters, rolling and holdout metrics, `evidence.json`, the dataset and
  the model file, tagged with the model version id); the **registry** holds a registered model per prediction with a
  version for every model ever authorised for production, the alias `production` on the active one and the
  authorisation (who, when, reason) as tags; every **monitoring check** is a metric `monitor_<check>` on the production
  run. Deploy, rollback and expiry mirror themselves into the registry right after the decision.
- **Sync**: models trained before the server existed (or while it was down) are logged on the first visit of the
  MLflow tab or Run tracking, or with "Bring MLflow up to date" (model developer or admin, audited as `mlflow_sync`).
- **MLflow decides nothing, and has no screen of its own** (product owner, 8 Nov 2026: one unified governance screen).
  Approvals, deployments and rollbacks are made in Frontier Finance behind a named person and a reason; the registry
  is a mirror. What MLflow holds is shown in Governance & Monitoring (Runs & registry, the model cards, Monitoring);
  the server has no host port and the app does not serve MLflow's UI.
- **Our own features stay ours**: forecast widgets for people, user feedback on widgets, approvals, separation of
  duties, the model passport, People & audit and the Forecasts page are not in MLflow.
- **Tests**: `predict/tests/test_tracking.py` (workspace and experiment names); e2e `predict.spec.ts` (registry, runs,
  a model's training run, no MLflow screen).

## Forecast explanations and the Drivers tab (8 Nov 2026)

The **Drivers** tab of a forecast (Forecasts → a forecast → `Forecast | Drivers | Model`) holds three cards, all on one
stored explanation of the forecast run shown — the same run, model version and data snapshot:

1. **What drives this forecast?** — the inputs ranked by their mean absolute contribution over the forecast months,
   with their average push down and up (diverging bar), the average effect in the forecast's unit and the average
   direction; a click opens the driver's details (definition, source table and column, catalog reference, its values,
   its effect per month, its relationship with the target).
2. **How drivers change over time** — diverging stacked bars per month: the months the model has seen (its
   one-month-ahead model, faded) and the forecast months (each month's own model, out of sample) on one timeline,
   scrolled to the forecast; one colour per input, a legend that hides or shows inputs, hover for the numbers; a click
   on a forecast month explains it in card 3.
3. **Why this forecast?** — a slider over the run's forecast months (from the database; the last month by default,
   in step with card 2 and kept while switching tabs): the forecast, its change against the latest actual, the 80%
   interval and a waterfall from the baseline through each input (largest first) to the forecast, which adds up:
   baseline + contributions = forecast, stated under it. When the baseline is not the latest actual, both are shown.

**Pipeline** (`predict/explain.py`): every forecast run keeps the exact fitted model and dataset it was made with
(`pi_forecast_run.model_artifact`, `dataset_id`) and queues its explanation; a worker in the backend (an advisory lock,
up to three attempts) calculates it from that model and data and writes it in one transaction:
`pi_explanation_run` (per run and version: status queued, running, ready, failed or unavailable, method, baseline,
last actual), `pi_explanation_driver` (key, business name, kind, source table and column, catalog reference,
description, unit, projection, its history and relationship with the target), `pi_explanation_global` (mean absolute,
signed, positive and negative contribution, rank), `pi_explanation_period` (per month: history or forecast, step,
baseline, value, actual, 80% interval, reconciles) and `pi_explanation_monthly` (per month and input: contribution,
the input's value and whether it was known or projected). The organisation is `tenant_id`, as everywhere in
`pi_*`. A run's explanation is never shared with another run; a new version (POST, model team) keeps the earlier ones.
Before writing, the model must reproduce the run's stored forecast values and every forecast month must add up (to a
relative 1e-6); otherwise the explanation fails with that reason and the tab says so.

**Model-aware**: gradient boosting with drivers → SHAP (TreeExplainer, exact for trees) per step model; the
specification's drivers are *business drivers*, the series' recent changes and month of year are *own history*.
Lag-feature boosting → the same split, own history only. AutoARIMA, AutoETS, AutoTheta and the naive models → the
series' own *time-series components* (STL level, the target month's season, the model's trend and adjustment), or the
change from the last actual with less than two years of history. No business driver is ever shown for a model that has
none.

**API**: `GET /predict/insights/runs/{run_id}/explanation` (official runs: everyone in the organisation; exploratory:
the model team) and `POST` for a new version. The model-version endpoints (`/models/{id}/drivers`, `/timeline`, `/xy`)
stay for the experiment screens of the model team. Runs made before this existed are queued once at start-up (the
latest official and exploratory run per prediction); one whose model cannot reproduce its stored values is marked
failed with that reason — a new forecast run explains itself.

**Tests**: `predict/tests/test_explain.py` (every step adds up to the forecast; business drivers apart from own
history), e2e `predict-drivers.spec.ts` (the three cards, the slider, card 2 → card 3, the month kept across tabs,
statistical models without business drivers, run-scoped reading, another organisation refused).

## Forecast data quality (10 Nov 2026)

The engines read row positions as calendar months, so the data must make that true, and an official run must be what
was approved. What is enforced, and where:

- **A full monthly calendar** (`dataset.calendar`, `engines.check_monthly`). Every engine and the backtest refuse a
  series whose months are not consecutive. An **official run refuses a gap** in the data known today (409, the missing
  months named; fix them at the source or run an exploratory forecast). An **experiment** (and the discovery pre-test)
  fills a missing month by linear interpolation between its neighbours, flags it `imputed` in the stored dataset and
  records it on the dataset step; an imputed month is known only when the next real month is, and it is never scored as
  an actual in a backtest. The lag-feature models take the **month of year from the calendar** (the period's month),
  not from the row position; models pickled before this keep the old positional feature.
- **The leakage check is a real check** (`dataset.leakage_check`, inside the quality gate). Verified: no period in the
  future (fail), no period known before its month began (fail: the availability column cannot be trusted), a value known
  before its month ended (warn), values **restated** since the previous snapshot of the same target (warn: backtests at
  earlier origins then use today's values). What cannot be verified is listed under **assumptions** in the quality
  report, not passed silently: the availability rule when there is no availability column, and the absence of
  restatements when there is no earlier snapshot.
- **Drivers carry their availability and are never back-filled** (`dataset.with_drivers`, `engines.pit_frame`). Each
  driver column comes with `drv_at:` (when the value became known) and `drv_filled:` (carried forward from the last
  known value). Months before a driver's first value are left out — the frame starts where every driver is known
  (check `driver_coverage`). At each backtest origin a driver value that was not known yet is replaced by the last value
  known then. Driver checks are part of the quality gate (`driver:<label>`).
- **Backtests are matched by date.** At each origin the model trains on the periods known then, up to the first one
  that was not (later months after a late one are reported as `excluded_after_late_period`); the forecast is made from
  the last training month to the origin's targets and every row is scored against **its own target month**. The gate
  records the last training period per origin.
- **Official refits keep the approved form** (`engines.refit_checked`). AutoETS keeps its components (error, trend,
  season, damping), AutoARIMA its orders and mean/drift terms (refitted as a fixed ARIMA), AutoTheta its variant;
  only the coefficients are re-estimated. The lag-feature models keep their lag count and approved conformal
  calibration and must train a model for every horizon step. The run is **refused** (409, and a `forecast_run_refused`
  audit event) when the refitted form differs from the approved one, or when its output fails the sanity bounds: a
  NaN or infinite value, an infinite interval bound, a negative month for a target that was never negative, or a month
  above **N × the largest historical value** (`refit_max_multiple`, per prediction in its configuration or per tenant in
  the settings; default 3). The approved and refitted form, their hashes, the sanity result and the SHA-256 of the
  run's model artifact are kept on the run (`pi_forecast_run.refit`, additive column); an exploratory run records its
  form and sanity result the same way without being refused. Runs made before this have no `refit` record and read as
  before.
- **The gradient boosting models never reuse a step model.** A fit that cannot train a model for every month of the
  horizon is refused; an experiment then records the engine as not made into a version.
- **An official run is written whole or not at all.** Its fitted model is saved first; the run row (with its model,
  dataset and refit record) and every forecast value are inserted in one transaction; publishing, the explanation
  queue and the audit event follow the commit.
- **The run keeps its drivers.** The stored dataset is the full feature frame (target, `imputed`, drivers with their
  availability), so the data version hashes the drivers too and a run can be reproduced from its dataset. A stored
  frame is read as stored (its driver columns are not fetched again).

Checked read-only against the live demo data on 10 Nov 2026: none of the 18 specifications (4 in production) would
be refused for an official run; the four production versions refit with their approved form and pass the bounds.

**Tests**: `predict/tests/test_data_quality.py` (gaps refused or imputed, engines refuse gaps, calendar month of year,
official run refuses gaps; the leakage check and its assumptions, drivers never back-filled, drivers not yet known at
an origin; backtest rows on their own target months, imputed months never scored; pinned forms for ETS, ARIMA and
Theta, a changed form refused, the sanity bounds and their multiple; step models for every month; one transaction
after the artifact, no partial run after a crash; drivers in the stored frame and the data version; old datasets
still load).

## Forecast quality policy (Predictive Admin V3, slice 1 — 19 Nov 2026)

The organisation's thresholds are one **versioned policy** (`pi_policy_version`: tenant, version, policy, reason,
created_by, created_at; `predict/policy.py`). Nothing is edited in place: each save is a new version, audited as
`policy_changed` with the changed keys (from → to) and the reason. Version 0 means the product defaults.

| Key | Default | Allowed | Meaning |
|---|---|---|---|
| `min_history_periods` | 24 months | 10–120 | screening rule; the hard minimum of 10 stays separate |
| `min_improvement_vs_baseline` | 2% | 0–50% | relative WAPE reduction against the best baseline |
| `max_abs_bias` | 8% | 0.5–25% | out-of-sample bias |
| `max_train_to_rolling_wape_gap_pp` | 3.0 pp | 0.5–20 | **proposed**: rolling minus in-sample WAPE (overfitting) |
| `max_top1_attribution_share_pct` | 55% | 20–100 | **proposed**: share of the largest driver (predictive, not causal) |
| `max_top2_attribution_share_pct` | 80% | 30–100 | **proposed**: share of the two largest drivers |
| `max_origin_wape_sd_pp` | 4.0 pp | 0.5–25 | **proposed**: spread of WAPE across rolling origins |
| `holdout_tolerance`, `max_coverage_gap` | 10%, 20% | | as before (Advanced) |
| `drift_psi_warn`, `drift_psi_alert` | 0.10, 0.25 | warn < alert | monitoring |
| `freshness_days` | 45 | 1–365 | monitoring and the quality gate |

The proposed defaults are a product proposal, not an industry standard; each organisation sets its own.

- **API**: `GET /api/predict/policy` (version in force, fields with limits, last 20 versions, `can_edit`);
  `PUT /api/predict/policy` `{policy, reason, expected_version}` — administrators only (403), a reason of 8+
  characters, every key present and in range, top-1 ≤ top-2, warn < alert (422), and `expected_version` must be the
  version in force (409), so two editors never overwrite each other.
- **Where it applies**: `store.settings` reads the policy (screening, quality gate, monitoring); the discovery pre-test
  checks it; a new specification copies its acceptance keys and records `policy.policy_version`. A stricter value is
  always allowed; a looser one needs an administrator and `policy_deviation_reason`, and is recorded in the spec and the
  audit (`looser_than_policy`). A policy change never touches a specification already made.
- **Screen**: Admin → New predictions is the V3 studio: a lifecycle rail (Overview, 01 Ontology scan, 02 Configure,
  03 Test & drivers, 04 Approvals, 05 Publish & place, Live & monitor; Advanced model lab: passports, runs & MLflow,
  people & audit) and Quick Help with the eight engine stages (Discover → Prepare → Train → Validate → Approve → Deploy
  → Forecast → Monitor, each opening its screen) and guidance per screen. The policy card is on the Overview: six
  thresholds by default, the rest under *Advanced policy*, with the earlier versions. The Configure wizard starts from
  the policy and explains when a value is looser.
- **Measured**: the four proposed keys are measured by the model risk checks below (slice 2).
- **Tests**: `predict/tests/test_policy.py`; e2e `predict.spec.ts` "the quality policy is edited on the landing screen…".

## Model risk checks (Predictive Admin V3, slice 2 — 19 Nov 2026)

"Could this model mislead?" — five checks per model version (`predict/risk.py`), recorded at training in
`evidence.risk` and shown in 03 Test & drivers under the experiment's version table (a Risk column, and one card per
check for the candidate picked). Each check has its measured value, the limit from the specification (which copied the
policy), how it is measured, and a status: **within policy**, **needs review**, **not measured** (the evidence is
missing; never shown as a pass) or **N/A** (the check does not apply).

| Check | Measured as | Limit (policy key) |
|---|---|---|
| Overfitting gap | rolling one-step WAPE − the final model's in-sample one-step WAPE, in pp (same step, so it is not the horizon effect); plus holdout vs rolling and early vs late origins in the sentence | `max_train_to_rolling_wape_gap_pp` |
| Origin stability | standard deviation of WAPE across the rolling origins, in pp | `max_origin_wape_sd_pp` |
| Bias by segment | signed out-of-sample bias per horizon band (1–3, 4–6, 7–12 … months ahead) and per calendar quarter of the target month; judged only with at least 6 forecasts; no entity or demographic segments are inferred from a single series | `max_abs_bias` |
| Top-1 / top-2 dependence | share of mean absolute SHAP attribution held by the largest one / two features; N/A without exogenous features (statistical models, the lag model); for the driver model a re-backtest without its largest driver (ablation) is reported | `max_top1_attribution_share_pct`, `max_top2_attribution_share_pct` |
| Leakage & time availability | the point-in-time gate recorded at every origin (late periods excluded, driver values not yet known held back) | — |

- **Acceptance**: each check with a limit adds a criterion to the version's acceptance; a *needs review* fails it, so
  the version is only submitted with an administrator's recorded override (`governance.override`). Not measured and
  N/A do not block.
- **Features are not grouped** for dependence: grouping the series' own lags would put "own history" above 55% in
  almost every driver model and hide what the check is for. The basis says it is attribution, not causation.
- **Older versions** (trained before this slice) get their checks measured on read from the stored backtests
  (`risk_recorded: false`): the overfitting gap is then not measured and the checks are not part of their acceptance;
  the screen says so.
- **API**: `GET /api/predict/experiments/{id}/models` returns `risk` and `risk_recorded` per version.
- **Tests**: `predict/tests/test_risk.py`; e2e `predict.spec.ts` "Test & drivers shows the model risk checks…".

## Driver lineage (Predictive Admin V3, slice 3 — 19 Nov 2026)

"Where does each input come from?" — under the risk checks in 03 Test & drivers, for the candidate picked there
(`predict/lineage.py`, `GET /api/predict/models/{id}/lineage`). The header names the version, its data version and its
MLflow run; then one row per input, the target first and the drivers by their share of this version's attribution:

- **Path**: connector → database → schema → table → column, each resolved against the catalog **now**. The connector is
  the catalog database's connection type (PostgreSQL …) and its catalog id; credentials are never read. A table or
  column the catalog no longer knows is shown in red as *not found in the catalog*, never filled in.
- **Facts**: the column's catalog description; how it is used (monthly sum, average, last value or count; per day
  observed; for a driver, its change from the origin to the target month in standard deviations); when a value counts
  as known (its availability column, or the end of its month plus the specification's lag); the date column; the unit
  from the specification (*not recorded* otherwise — a column type is not a unit); the table's data owner from the
  catalog (*not recorded in the catalog* today: no demo table has one).
- **Permission**: people with a predictions role or organisation administrators see the source; anyone else sees the
  inputs by name and use only (`redacted: true`). The endpoint is tenant-scoped; another organisation's version is
  refused.
- **Tests**: `predict/tests/test_lineage.py`; e2e `predict.spec.ts` "Test & drivers shows where each input comes from…".

## Studio layout and Quick Help (Predictive Admin V3, slice 4 — 19 Nov 2026)

- **A headline per screen** (`STEP_HEAD` in `Studio.tsx`): what the person decides there, e.g. 03 Test & drivers "See
  the model. Understand its drivers.", 04 Approvals "People decide what goes live.".
- **The step ribbon follows one prediction** (owner, 19 Nov 2026: "these steps should be for the selected predictor
  only"): a Prediction picker (`?p=<spec id>`, the newest by default, kept between steps), each step done / current /
  to do from `GET /api/predict/specs/{id}/progress` (`predict/progress.py`) and one line saying what is next; steps 02–05
  list only that prediction (Publish & place starts from it). On a phone the step buttons are hidden (the rail strip
  shows them and keeps the current one in view); the picker and the "Next" line stay.
- **One dark pill, as in the reference** (owner, 19 Nov 2026: "adhere the html more, I'm seeing 2 times testing"): the
  ribbon reads "01 Discover › 02 Configure › 03 Test & Drivers › 04 Approve › 05 Publish" and is the only dark marker;
  the rail ("Workspace / Forecast lifecycle", icons) marks the screen with a light tint and a thin accent bar and folds
  the model lab into one entry at its foot, with the person's roles. The header carries the eyebrow, the prediction
  picker and the page's one action — on Test & drivers **Submit for approval** for the version that meets every
  criterion (`POST /api/predict/models/{id}/submit`), disabled with the reason otherwise. Test & drivers has no card
  header of its own: the summary comes first, the last run, the run log and Run experiment are one line under it.
- **Review of every screen against the reference** (19 Nov 2026): Overview has **Scan the ontology →** and the
  "continue" chips once (newest per prediction); Ontology scan has **Scan ontology** in the header, four readiness
  counts and "Choose what to predict." before the AutoML card, and no prediction picker; Configure is the business setup
  (`BusinessSetup.tsx`: setup, quality policy tiles with the policy version and looser values, target and drivers,
  forecast profile, one owner) with **Approve specification** / **Run experiment →**; Approvals is one decision queue
  for the prediction (`ApprovalQueue.tsx`, from the version's governance state; the approval center records the
  decisions); Publish & place has one picker; status chips for good news are green, a zero count neutral; people by
  name. The policy labels are short (`policy.FIELDS`), their definitions in Quick Help.
- **03 Test & drivers opens on the model summary** (`TestOverview.tsx`): the recommended model (a version that meets
  every criterion) or, when none does, the best candidate by rolling WAPE, marked "Criteria not met"; its rolling WAPE
  against the best baseline's; its WAPE at each backtest origin; the untouched holdout as forecast against what happened
  with the 80% interval; and four tiles — holdout WAPE, bias (with the limit), 80% coverage (with the target) and the
  months of history. `GET /api/predict/experiments/{id}/models` now also returns `per_origin` and `history`.
- **Quick Help per screen** adds *Who decides* and *What happens next*, and up to six definitions. On the Overview each
  threshold of the policy card has "What is this?", which opens its definition in Quick Help (the panel scrolls, the
  page does not; under 1100 px it opens the Help overlay).
- **Tests**: e2e `predict.spec.ts` "the studio steps have their own headline and ribbon…".

## Driver analysis: business drivers, impact, correlation (19 Nov 2026, owner request)

"I want to know the business drivers and their impact … and the correlation %." The driver analysis in 03 Test &
drivers (`DriverImpact.tsx`, `GET /api/predict/insights/models/{id}/drivers`):

- **Opens on the driver model** when the experiment has one (the picker marks it "(business drivers)"); a model without
  business drivers says so and offers "Show the driver model (vN)" (`driver_model` in the response).
- **Business drivers** above the waterfall, per driver (`business_drivers`): its impact on this month's forecast (SHAP,
  in the forecast's unit), the **correlation %** with the metric over the training months — of the levels and of the
  month-to-month changes, `null` (shown "not measurable") when either side does not vary — the number of months, its
  share of the step model's attribution across the training data, and one sentence: what the driver is expected to do
  by the target month and what that does to the forecast. A driver that stays put is explained as such (the model
  compares it with the change it usually saw). The level correlation is the same figure as the driver-against-metric
  chart (`drivers/xy`).
- **Every bar in words** ("In words", the largest three, then all): e.g. "The metric is up 29.0% on 3 months earlier;
  from how the series moved after such changes before, the model lowers the forecast by 1,509 litres/day."
- **Fixed**: the lag rows showed the feature (earlier value ÷ last value − 1), so a rise read as a fall ("−2.8%"); they
  now show the metric's own change ("up 2.9% on a month earlier"). A second `_short` in `insights.py` shadowed the
  numeric one and broke the driver model's text; the numeric helper is now `_fig`.
- **Tests**: `predict/tests/test_driver_words.py`; e2e `predict.spec.ts` "the driver analysis opens on the business drivers…".

## Placement on a dashboard row and the publish job (Predictive Admin V3, slice 5 — 19 Nov 2026)

- **Placement registry** (`predict/placement.py`, `GET /api/predict/placements`): the coarse places (Forecasts page,
  Budgeting & FP&A → Forecasting, AI Cockpit, forecast-cycle workspace …) and, for every dashboard in the organisation's
  own catalog that the person can see, **module → dashboard → Forecast row** (`dashboard:<id>/forecast-row`). A widget's
  places are checked against it; anything else is refused (422), never stored as free text.
- **The dashboard renders its Forecast row** (`DashboardForecastRow` in `ForecastWidget.tsx`, in `PackDashboard` below
  the card grid, above a module's own tools): the widgets placed there, only for a viewer who can see that dashboard and
  is in the widget's audience.
- **The authorised version's run only**: a widget shows the newest official run of the version in the active deployment;
  a superseded version's run is never shown as the current forecast (`_forecast_payload`).
- **Publish job** (`pi_publish_job`, `POST /api/predict/publish-jobs`, `GET …?spec_id=`, `POST …/{id}/retry`): authorised
  deployment → official run of exactly that version → widget published (an identical published widget is reused, its
  places merged) → placement read back as a viewer gets it, with that run. The first failed step leaves the job **needs
  attention** with the reason and a Retry; it is never shown as live. The same publication again returns the live job
  while its widget is still published. "Warehouse published" and "semantic refresh" from the specification do not exist
  here (widgets read the official run directly); the job lists them as not applicable.
- **Screen**: 05 Publish & place has "On a dashboard row" (grouped by module) next to the page places, "Publish and
  place", and the Publish jobs list with each step.
- **Tests**: `predict/tests/test_placement.py`; e2e `predict.spec.ts` "a forecast is published to a real dashboard row…".

## External driver discovery (Predictive Admin V3, slice 6 — 19 Nov 2026)

"Could public data improve this forecast?" in 03 Test & drivers, for the selected prediction (`predict/external.py`,
`ExternalDrivers.tsx`).

- **Behind a switch**: `external_discovery` in the organisation's settings, off by default; an administrator switches it
  (`PUT /api/predict/external/switch`, with a reason, audited). Off: the providers are listed, search is refused (409).
- **Allowlisted providers and their real state** (`GET /api/predict/external/providers`): NASA POWER (monthly parameter
  catalog) and ECB Data Portal (euro FX reference rates, monthly, with the latest observation) are **searched live**;
  the World Bank Pink Sheet is a published spreadsheet, so **no searchable API**; US EIA needs an API key under its terms
  of service — **not configured** without `EIA_API_KEY` (with a key: live search not built yet).
- **Privacy**: a provider's whole public catalog is read (8-second timeout, one copy kept per day) and the words are
  matched **in the platform**; nothing typed and nothing of the organisation is sent to a provider. A provider that does
  not answer is shown as timed out or in error, never as "no results".
- **Results** (`GET /api/predict/external/search?q=&category=`): name, series id, description, unit, frequency, area,
  history, latest observation, licence and access notes, the matched words and the official link. NASA's per-hour-of-day
  variants are left out (not monthly drivers).
- **Candidates** (`pi_external_candidate`; `GET/POST /api/predict/external/candidates`, `POST …/{id}/decide`): a model
  developer or administrator proposes a series with a reason. The flow from the specification is shown per candidate:
  proposed → data owner review → licence and access check (both an administrator's recorded decision, in that order) →
  connector mapping → as-of alignment → incremental backtest → approve driver → versioned retrain. The later steps are
  **not built** in this release and say so; a candidate is never fetched into or added to a model ("Not in any model").
- **Tests**: `predict/tests/test_external.py`; e2e `predict.spec.ts` "external driver discovery…".

## AutoML in the pre-test and its honest states (Predictive Admin V3, slice 7 — 19 Nov 2026)

AutoGluon TimeSeries already runs as an engine in experiments through the AutoML worker (ADR-0002: local models only,
time limit per fit, internal network, dates and values only). This slice adds:

- **One state** (`engines.automl_state`, `GET /api/predict/automl`), in order of what stops it: not configured (no
  `AUTOML_URL`) → worker not reachable → switched off (for the pre-test) → too little history (under 24 months) → ready;
  with the version, the models and the time limit the worker reports (`/health`; the time limit appears once the worker
  image is rebuilt).
- **The pre-test switch** (`automl_pretest` in the organisation's settings, `PUT /api/predict/automl/switch`, an
  administrator with a reason, audited; off by default). On: the scan's pre-test also fits AutoGluon on the **last 2
  rolling origins and the holdout** (each fit bounded by the worker), with the same point-in-time gate, baselines and
  acceptance criteria, and says that its error covers fewer months. Its result or why not — switched off, not
  reachable, too short, **time budget exceeded**, failed (with the first failure) — is in the pre-test (`automl`). The
  backtest now records why a fit failed (`failures`).
- **Driver analysis of an AutoGluon version**: "Not available for this model" (no decomposition presented as the
  model's own), with the leaderboard of the models it tried; its backtests, intervals and risk checks are measured like
  every other model's.
- **Screens**: the AutoML card on Ontology scan (state, worker, switch); on each experiment in Test & drivers one line on
  whether AutoGluon ran and, if not, why (from the router step).
- **Tests**: `predict/tests/test_automl_pretest.py` (not installed, switched off, unreachable, too short, time budget,
  point-in-time per fit, interval levels, comparison and failed acceptance); e2e `predict.spec.ts` "AutoML: its real
  state…".

## UX fixes after the screen review (19 Nov 2026)

The eleven points of `docs/verification/2026-11-19-ux-review/`, in the studio only (the model lab keeps its views):

- **Test & drivers** (`StudioTestTabs.tsx`): under the model summary and risk checks, one card with sub-tabs —
  Impact waterfall (`DriverImpact only="waterfall"`), Driver timeline, Relationships (`DriverXY`), Driver sources
  (`DriverLineage compact`: cards two across, the path on one line), Training data, 04 External datasets, Compare
  models (the version table, Status column kept). One model picker serves the driver tabs.
- **Publish & place** (`WidgetStudio` with a prediction from the header): 01 where (pages, dashboard row, audience),
  02 widget style (four styles first, the other four one click away), 03 ready to ship (checklist; the reason is asked
  on publishing); the preview inside a frame named by the place. Withdrawn widgets are folded.
- **Live & monitor** (`ProductionMonitor.tsx`): healthy forecasts out of those in production, a production register
  (owner, version, latest official run from `/api/predict/forecasts`, health from the checks, places of published
  widgets) and an action card only for a check that is not OK, assigned to the business owner.
- **Quick Help** closes (×) and reopens (?) on a desktop, remembered in the browser; on a phone the steps are an icon
  rail and Quick Help a floating button.
- **Ontology scan**: a forecast card draws the measured history of its target, `GET /api/predict/candidates/{id}/history`
  (`discovery.history`: the last 36 months of `dataset.series`, no interpolation).
- **The steps appear once** (owner, 19 Nov 2026): the ribbon above the content (`StepRibbon`, kept in `Studio.tsx`
  but no longer rendered) repeated the rail's five steps; the rail now shows the selected prediction's progress itself.
- **Quick Help explains the current screen only** (owner, 19 Nov 2026): its list of eight lifecycle stages is
  removed; the rail is the one place the steps are listed.

## No wizard: a scan result is configured in the studio (19 Nov 2026, owner)

The deployment wizard ("From proposal to production", nine steps in a pop-up) and the opportunity's Details sheet are
deleted. A scan card opens **02 Configure** (`ConfigureForm.tsx`, `?tab=configure&c=<candidate>`): business setup,
quality policy, drivers, and beside it the forecast profile and the pre-test. **Save & test model** creates the
specification, has an administrator approve it with a reason and starts the experiment (a reason to build first when
the scan found the opportunity below the screening rule or the criteria); someone who may not approve saves it for an
administrator. Dismiss, with a reason, is in Configure. The API endpoints and rules are unchanged.

## Independent Predictive Forecasting Engine review (20 November 2026)

The current independent review is in [`docs/reviews/2026-11-20-predictive-forecasting-engine-review.md`](reviews/2026-11-20-predictive-forecasting-engine-review.md). It documents code-grounded correctness/integrity findings, quantitative-model and governance risks, cross-module FP&A integration, test gaps, remediation sequence and release criteria. **Status: OPEN.** This is a **static code review**; no new runtime/database/model/E2E tests or application-code fixes were executed as part of it. Historical tests and screenshots in this specification are not evidence of closing the new findings.
