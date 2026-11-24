# Claude Code implementation prompt — Frontier Finance Predictive Intelligence Admin v3

> Copy everything below into Claude Code as the implementation request. Use the bundled single-file HTML as the **visual reference** and `src/app.tsx` / `src/styles.css` as the **editable interaction reference**. Do not replace the current production UI wholesale with the offline demo.

## Role and mission

You are the senior product designer, frontend architect, Python forecasting engineer, data governance engineer and QA lead for **Frontier Finance**. Implement **Predictive Intelligence Admin v3** within the existing private repository `ayoubse/Agentic-AI-over-BI`.

Your mission is to preserve the functioning prediction engine and ontology scan while radically simplifying the administrative journey: **01 Discover → 02 Configure → 03 Test & Drivers (including section 04 External Driver Discovery) → 04 Approve → 05 Publish & Place → Live & Monitor**. A vertical Quick Help lifecycle should show the underlying eight stages **Discover → Prepare → Train → Validate → Approve → Deploy → Forecast → Monitor**.

**User requirements that are mandatory:**
1. Ontology Scan MUST remain the default discovery entry point and MUST continue validating all targets against the real, permitted tenant catalog.
2. Thresholds MUST be editable from the Overview landing screen and remain consistent with Configure, Test, governance and monitoring. Include controls for forecast accuracy, signed/absolute forecast bias, overfitting, origin stability and reliance on one or two variables.
3. **AutoGluon TimeSeries** MUST be added as an *optional, conditional pre-test candidate*, not depicted as installed when unavailable. Integrate cleanly with existing baseline and model comparisons when genuinely installed and configured.
4. Test & Drivers MUST expose actual drivers, their direction/importance, full **connector → database → schema → table → column** provenance, available-at/lag, transformation and permission scope. Never show fictional lineage in production.
5. Within the Test & Drivers view, implement **04 / External Driver Discovery**: search real online open-data source catalogs, surface relevant datasets, inspect terms, and allow proposing (not automatically ingesting) a candidate driver. Show examples for EIA, World Bank Pink Sheet, ECB and NASA POWER; expand only with verified providers.
6. Business Owner is mandatory and selected from an **authorized, real user directory** with business-unit/scope matching; attach responsibility for business-purpose approval, alerts and review tasks.
7. A forecast can be placed in the central Widget Library or a concrete module/dashboard/row (e.g., `Budgeting & FP&A → Forecasting → Forecast Row`), reusing existing registered widgets and respecting viewer scopes.
8. Quick Help should show an interactive **vertical end-to-end eight-stage diagram**, the current stage, contextual help, definitions of thresholds, a plain-language next action and links to documentation.
9. The visual language must follow the HTML reference: bright editorial interface, rounded pill navigation, airy whitespace, oversized numbers, refined typography, mint/teal/purple/peach/yellow/blue cards, thin line charts and a clear right Quick Help rail. Preserve accessibility and existing product design tokens.

## Source of truth and code discovery

**Always start by reading the actual current repository and HEAD**. Check repository root `AGENTS.md`, relevant `frontend/AGENTS.md`, implementation specs and test instructions. Do not claim a feature exists or a test passed until you inspect it/run it.

Relevant existing files at review time (18 Nov 2026, commit `53e02a2`):
- `docs/PREDICTIVE_INTELLIGENCE.md` — engine, governance, dataset and screen design. **Documentation contains known stale wording**; prioritize implementation and tests, then reconcile the document.
- `auto_ontology/server/predict/discovery.py` — ontology-based proposals, history screening and initial pre-tests.
- `auto_ontology/server/predict/dataset.py` — catalog checks, quality, point-in-time and driver candidate functions.
- `auto_ontology/server/predict/engines.py` — model catalog, backtests, estimators, robustness and explainability. As reviewed, AutoGluon was explicitly `available=False` / not installed.
- `auto_ontology/server/predict/pipeline.py` — experiment orchestration, quality and acceptance.
- `auto_ontology/server/predict/governance.py` — existing admin/separated modes; see actual `solo_admin` behavior before changing authorization.
- `auto_ontology/server/predict/router.py` and `insights.py` — API, sourced driver explanations, widget studio, candidate datasets and placement allowlist.
- `auto_ontology/server/predict/forecasts.py` and `store.py` — deployments, append-only runs and publication, monitoring and default settings.
- `frontend/components/predict/{ModelsView,DeployWizard,CandidateCards,WidgetStudio,ForecastWidget,DriversTab,DriverTimeline,DriverImpact,DriverXY,RunsView,RegistryView}.tsx` — existing React functionality.
- `frontend/components/fpa/planning/ForecastTab.tsx`, `auto_ontology/server/fpa/forecast.py`, and Admin Widgets/FP&A settings — module integration.
- `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md` — evidence vs partial vs proposed capabilities; use accurate labels.
- `auto_ontology/server/predict/tests/` — code-level tests, including governance.

**DO NOT** create a parallel forecast engine, duplicate forecast values, substitute mocked API responses for production, or silently weaken any approved policy. Work with a minimal, reviewable diff and explicit migrations.

## Screen-by-screen requirements

### Overview — editable threshold policy first

At the top, above normal KPI cards, place a visually concise **Forecast Quality Policy** card (simple default, Advanced expands). The direct controls:

| UI control | Existing default / proposed default | Technical source and semantics |
|---|---|---|
| Recommended history | 24 months | Existing `min_history_periods`; the hard minimum of 10 months remains enforced separately |
| Baseline improvement | 2% | Existing `min_improvement_vs_baseline`: **relative WAPE reduction**, not percentage points |
| Maximum absolute bias | 8% | Existing `max_abs_bias`; calculated on out-of-sample forecasts |
| Overfitting train-to-rolling gap | **3.0 WAPE percentage points — proposed** | New policy key `max_train_to_rolling_wape_gap_pp`; train vs out-of-sample gap, properly defined and reproducible |
| Max top-one contribution share | **55% — proposed** | New `max_top1_attribution_share_pct` among available, comparable features; `N/A` for univariate/unsupported explanations |
| Max combined top-two share | **80% — proposed** | New `max_top2_attribution_share_pct`; account for collinearity and grouped features; also report ablation stability |
| Rolling-origin WAPE stdev | **4.0 pp — proposed** | New `max_origin_wape_sd_pp` |
| Drift alert | PSI 0.25 | Existing `drift_psi_alert`; warning at 0.10 |
| Data freshness | 45 days | Existing `freshness_days` |

The proposed defaults are a **product design proposal**, not proven finance-industry universal standards. Make them policy-managed and organization-specific. Also surface existing holdout tolerance and coverage calibration in Advanced. No policy change should apply to prior approved versions retroactively without a new review. Validate every number server-side (ranges, units, tenant, role, revision, reason); version and audit updates. The demo HTML is in-memory only.

### 01 — Discover / Ontology Scan

Keep manual and AI target discovery. Show candidate cards, real histories, measured feasibility, source catalog metadata, and best pre-test score against simple rules. Show how many candidate columns, datasets and actual periods were tested, including missing periods and publication lag. An opportunity already configured or awaiting review must not appear again as a duplicate.

Add **AutoGluon availability badge** in pre-test results: `Available / Running / Passed / Below criteria / Not installed / Unsupported series / Timed out`. Never fabricate AutoGluon metrics. Keep classification appropriately labelled as not yet trainable if that remains true at current HEAD.

### 02 — Configure / Business Owner / Drivers

On one page collect name, target, entity/business unit, **required Business Owner**, business purpose, forecast horizon, risk tier, recommended policy and optional allowed driver selections. Suggest owners **only** from real authorized users and explain the suggestion. Verify owner is in the same tenant and has the appropriate business scope; keep the existing creator/owner separation unless product governance deliberately changes it. Never invent people in the live application.

Show every suggested driver with description, unit, availability and source column. Preserve a direct link to the data catalog. Threshold settings initially come from the Overview organization's policy; local deviations require reason, permissions and versioning. No need for the finance user to pick algorithms in Simple Mode.

### 03 — Test, Model Diagnostics and Driver Analysis

Use existing `engines`, `pipeline`, `DriversTab`, waterfall, timeline, relationships, and model passport. Add a compact risk dashboard:

- Rolling WAPE vs baseline, untouched holdout WAPE, by-horizon error and forecast bias (direction + magnitude).
- **Overfitting**: in-sample versus rolling out-of-sample WAPE gap; performance spread by origin; holdout deterioration; early/late-period performance. Unavailable train scores remain `Not measured`, never `Pass`.
- **Forecast bias by segment**: where technically possible report over-/under-forecast by entity, business unit, period/season and materiality, with support counts. Do not infer social/demographic fairness where those attributes are absent.
- **Top 1 / Top 2 dependence**: normalized mean absolute model-attribution share (prefer grouped feature families when correlated), ablation/drop-one or drop-two re-backtests and instability; mark SHAP as predictive attribution, not causal business sensitivity. For univariate/statistical models show `N/A — no exogenous features`.
- Validation leakage: strict as-of timestamps, publication lag, source revisions/vintages, future covariates and gap handling at *each* rolling origin.
- Driver register: target + each discovered driver: `connector_id`, `database`, `schema`, `table`, `column`, `semantic_metric_id`, data owner, unit, source frequency, aggregation, transformation, data quality, availability timestamp, model run id, permission scope, selected/not selected and incremental gain. Redact source details where the viewer lacks permission.
- Every result must be tied to a persisted `dataset_version`, model version and run id. No made-up explanations, charts, thresholds or pass labels.

#### Add AutoGluon TimeSeries pre-test to the real pipeline

Use the official `autogluon.timeseries.TimeSeriesPredictor` only after **explicit dependency/availability detection**. It remains an optional plugin/engine and must not break the standard prediction pipeline or container image if not installed. Evaluate packaging, memory/CPU quotas and relevant open-source licensing before enabling.

Proposed pre-test design:
1. For eligible monthly series, create a `TimeSeriesDataFrame` with correct `item_id`, `timestamp` and `target`; use a bounded `TimeSeriesPredictor(prediction_length=h, freq='MS', quantile_levels=[0.05,0.10,0.5,0.9,0.95])` or repository-compatible conventions. **Check the installed library's versioned API**; do not blindly paste this example.
2. Start with `presets='medium_quality'` or a similarly bounded preset and a configured resource/time budget; do not run unbounded AutoML on every ontology scan.
3. Run rolling-origin validation with the **same data availability gate**, target horizon, splitting rules, model performance metrics, untouched final holdout and comparators as other methods. Prevent internal AutoGluon validation windows from leaking into the platform's held-out test.
4. Separate pre-test from production training and promotion; record available engine families, best model, resources, failure reason and reproducibility. Use MLflow and the existing model passport for genuine results.
5. Known future covariates may be used only when future values are genuinely available at forecast origin; other external drivers must be lagged/projected appropriately and verified. If unsupported, omit with a visible reason.
6. AutoGluon explains what it actually supports; if model-specific driver contributions cannot be measured faithfully, display `Not available for this model` and still show non-causal performance/robustness evidence.
7. Keep all original baseline and safety gates and preserve existing model authorization/rollback paths.
8. Add focused tests for not installed, disabled, quota timeout, too-short history, point-in-time leakage, interval schema, model candidate comparison and failed acceptance.

The existing pre-test runs the baselines, AutoETS, AutoARIMA and lag-feature model. Do not report AutoGluon as already integrated or trained until the above succeeds.

#### 04 / External Driver Discovery (SUBVIEW INSIDE STEP 03)

Provide a source search UI with query, categories, source preview, dataset/series name, provider, URL, history range, latest observation, update frequency, vintage/availability, unit, geography, terms/license, attribution, matching concept, candidate value and access requirements. Use the existing data/ontology connectivity framework; implement server-side connector discovery with allowlisted providers, bounded requests, caching, timeouts, error reporting and tenant scope.

**Public primary sources verified as discovery candidates (Nov 2026):**

| Provider | Example driver families | Official source |
|---|---|---|
| US EIA Open Data | Brent/WTI prices, natural gas, product prices, production and stocks | https://www.eia.gov/opendata/ |
| World Bank Pink Sheet | Monthly oil, gas, metals and broader commodity prices | https://www.worldbank.org/en/research/commodity-markets |
| ECB Data Portal | FX reference rates and macroeconomic time series | https://data.ecb.europa.eu/help/api/data |
| NASA POWER | Weather / meteorological drivers | https://power.larc.nasa.gov/docs/services/api/temporal/daily/ |

**Licensing discipline:** World Bank datasets are typically CC BY 4.0 unless otherwise labelled, with attribution and third-party carve-outs. EIA is offered through an API subject to a Terms of Service agreement, including attribution and access terms; it is not an unrestricted generic copyright license. Verify ECB and NASA dataset-specific conditions rather than making blanket promises. A portal being public does not prove suitability, permission for bulk redistribution or validity of every series.

**Flow:** `Search → Inspect evidence → Propose candidate → Data owner review → Licence/access check → Connector mapping → Historical as-of alignment → Incremental backtest → Approve external driver → Versioned retrain / approval`. A candidate must NEVER enter a live model simply because a user pressed Add. Keep the original model in production while a challenger is tested. Do not transmit private tenant tables or financial numbers to a public search provider.

Static reference behavior: local search filters a curated, sourced list and the Web Search link opens a public search engine. It is **not** a live metadata search, ingestion, license check or tested feature relationship. Replace with a real backend only when implemented.

### 04 — Approvals (main wizard step)

Reuse the existing spec approval, validation, business-owner sign-off and approver APIs. Make next steps obvious, assign them to actual role holders and record reasons. Tier 3 continues to require two distinct approving administrators/approvers as applicable. Note the real current `solo_admin` behavior: Administrator Mode may approve self-built versions; Separate Roles Mode enforces four eyes. Do not describe the modes inaccurately. For finance-material predictions, consider a **proposed business sign-off policy** that remains visible even if technical administrator approval is consolidated; document such a policy change separately, do not silently implement it.

Any model blocked by a hard data/quality, leakage or unauthorized-source gate must be rejected from deployment. Threshold overrides require authorization, exact exception, reason, immutable audit and (when applicable) re-validation. A pleasant UI must never override API security.

### 05 — Publish & Place

Existing `WidgetStudio` supports eight forecast widget shapes and coarse placement destinations. Extend it to register a **specific module + dashboard ID + row/slot ID + widget instance** while preserving current deployments and widgets. Validate destination against a registry of actual authorized modules and their configured slots; do not hardcode free-text row placement. Keep role, BU, entity and HR privacy scopes.

Production process should be a *durable orchestrated job* with distinct statuses, idempotency, step recovery, exact official version and run checking:
`Approved → Authorized deployment → Official forecast run → Warehouse published → Semantic refresh → Widget published → Dashboard placement verified`. A partial failure must show `Needs attention` and an explicit retry/compensation path, never `Live` falsely. Read back the exact authorized deployment and latest corresponding official run; do not surface a superseded version's old run as the current forecast.

**Financial separation:** an approved prediction/model ≠ an official forecast run ≠ a published FP&A **business outlook**. The latter remains governed by its own FP&A forecast-cycle business gate W02/G4.

### Live & Monitor

Continue using existing freshness, PSI drift, actual-vs-forecast WAPE and interval coverage, model age, approval expiry and usage signals. Add new overfit/driver concentration monitoring where evidence exists and rules justify revalidation. Route actionable alerts to Business Owner and relevant model team, schedule monitoring with auditable system identities, propose challenger/retrain only, never auto-promote. Include source availability failures and external license expiry/revocation.

### Quick Help

The right rail visualizes all eight engine stages, each clickable to the corresponding business step. Current context is highlighted and explanatory. On each screen show 1–3 critical definitions, plain-English user action, responsibility and what happens next. E.g. `Max top-two dependence` means what proportion of predictive contribution comes from the two largest features, not a causal sensitivity. Tooltips in editable thresholds link to these contextual explanations. Responsive behavior: help collapses into an overlay at tablet widths and is accessible via a clearly labeled Help control.

## Technical implementation rules

1. First present a verified **existing / partial / proposed** implementation matrix based on inspected code and tests.
2. Preserve existing modules, routes, contracts, file layout, and data scopes. Migrate safely without discarding model versions or audit history.
3. Add new features behind a clearly named feature flag, particularly AutoGluon and external connector discovery, with accurate `Not configured / Not installed / No access` states.
4. Use typed configuration and policy migrations; no writable freeform dashboard placement without registry lookup.
5. Model run, source lineage, dataset and forecast data must remain tenant-scoped and auditable. Avoid private data in arbitrary third-party web queries.
6. All charts are React components, reusable with existing `ForecastWidget`, driver components and platform tiles where possible. Do not use screenshot images as production charts.
7. Apply correct accessible labels, keyboard navigation, focus management, high-contrast text, responsive widths (1600/1366/1024/768/390) and reduced motion.
8. Distinguish non-causal SHAP attribution from causal scenario analysis, measured validation from estimates, and dataset catalog results from approved drivers.
9. Include unit + integration + E2E tests for policies, owner assignment, AutoGluon optionality, model risk gates, source catalog, legal/lineage review, approvals, production integrity and dashboard row placement.
10. Never claim to have verified actual web datasets, models or live data unless you have fetched them successfully and recorded their provenance. Static prototype values are clearly labelled synthetic.

## Acceptance tests

- Ontology scan discovers only allowed real tables and columns; non-existent targets are rejected with clear messaging.
- Policy saved from Overview persists and affects Configure, the actual pipeline, model risk checks and model approval; prohibited/self-service relaxations are rejected by API.
- Selected owner is real, tenant/BU/scope-authorized, cannot violate the current separation rule, and receives the appropriate review tasks.
- AutoGluon not installed produces a truthful disabled state and cannot pass a model gate; when installed it genuinely runs bounded, leakage-safe pre-tests and is compared fairly.
- Overfit, systematic bias, top-one/top-two dependence, leakage and origin stability checks each display actual metrics, thresholds, provenance, `PASS / REVIEW / N/A` and reasons.
- Drivers show verified database, schema, table and column lineage; disallowed sources remain hidden; model explanation uses the correct run and data version.
- External source search is backed by real provider metadata with official URLs and licensing checks; proposing a source never automatically ingests it or upgrades a production model.
- Every required approval is role-checked and audited; material-use two-person approval cannot be bypassed.
- Publish to an existing dashboard row renders the existing ForecastWidget in the correct module with correct tenant/BU scope and exact active version; a failed publish never claims success.
- Quick Help vertical journey is accurate, keyboard accessible and responsive.
- All relevant existing Predictive Intelligence and FP&A tests still pass; produce screenshots at required widths, an actual running checklist, and a list of any incomplete portions without claiming production readiness.

## Output required from Claude

1. Updated production React components and existing Python APIs (not a separate demonstration app).
2. Policy schema/API + migrations, AutoGluon conditional integration, source-discovery service, driver lineage and placement configuration where required.
3. Real automated tests and reproducible commands/results.
4. Updated `docs/PREDICTIVE_INTELLIGENCE.md`, functionality/architecture documentation and validation notes.
5. A short documented known-gap list: `implemented`, `partial`, `not implemented`, `blocked` with concrete evidence.
6. Comparison screenshots against the supplied reference and an explanation of intentional differences.

**The provided HTML is a visual and interaction reference, not a source of real finance figures or authorized API behavior.**
