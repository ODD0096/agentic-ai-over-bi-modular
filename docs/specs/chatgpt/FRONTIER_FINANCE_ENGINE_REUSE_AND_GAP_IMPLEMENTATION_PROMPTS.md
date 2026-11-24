# Frontier Finance — Engine Reuse & Missing-Capability Implementation Prompts

**Companion to:** `FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md`  
**Purpose:** Prevent double implementation of working engines. These are prompts for a coding agent to implement a **proven missing integration**, not new engines by default. Do not execute unless repo + runtime audit confirms the gap.  
**Repo reviewed:** `ayoubse/Agentic-AI-over-BI` at `fd39c07`; files are visible but running production readiness has not been proven.

## 1. Existing engines and status interpretation

| Area | In-repo source | What already exists | Do not infer |
|---|---|---|---|
| Predictive Intelligence | `auto_ontology/server/predict/{engines,pipeline,forecasts,governance,explain,tracking}.py` | Model selection/backtesting, model lifecycle, forecast runs, attribution/SHAP and tracking in source | An **official Qarnet forecast run** or released business outlook exists |
| Three statements | `modules/budgeting_fpa/engine/statements.py` | Deterministic P&L/BS/CF, working capital, cash facilities and reconciliation | Every source field is ready or every report metric is approved |
| Budget plan | `modules/budgeting_fpa/engine/budget.py`, `auto_ontology/server/fpa/plans.py` | Budget plan, spreadsheets/allocations, spread and reconciliation | New target proposal and approval G1 binding is already complete |
| Scenario | `engine/scenario.py`, `fpa/scenarios.py` | Immutable branches, previews, compare; draft/official separation | AI Target Advisor already integrated |
| Risk/sensitivity | `engine/sensitivity.py`, `engine/montecarlo.py` | Deterministic 1-/2-way sensitivity; sampled, seeded Monte Carlo | Every forecast interval can be interpreted as MC output |
| Optimisation | `engine/optimize.py` | scipy/HiGHS constrained optimisation with engine re-verification | Unbounded autonomous business optimization is safe |
| Finance controls | `auto_ontology/server/fpa/{controls,variance,control}.py` | Checks, variance, committed spend | Complete automated certified baseline/data lineage exists |
| Workforce | `engine/workforce.py`, `fpa/workforce.py` | Workforce cost and roll-forward with role limits | HR-personnel detail may be loaded into general LLM prompts |
| Metric & provenance | `auto_ontology/server/metrics/` | Shared metric registry and lineage utilities | Full source-to-KPI snapshot/asset lineage proven end to end |
| Data engineering | `auto_ontology/ingestion_service/`, Dagster if deployed | Ingestion service reads catalog metadata; Dagster candidate/parallel implementation | A verified SAP transactional ETL already exists |

### Capability statuses (use exact distinctions)
- `ENGINE_IMPLEMENTED_AND_TESTED`: source and fresh live execution evidence.
- `ENGINE_SOURCE_PRESENT`: source exists, runtime unavailable/unconfirmed.
- `ENGINE_AVAILABLE_DATA_NOT_READY`: engine works but no approved/available inputs for tenant.
- `ENGINE_PARTIAL`: some requested feature is not implemented.
- `ENGINE_NOT_FOUND`: exact capability and equivalent adapter absent after search.
- `BLOCKED_EXTERNAL`: upstream data, model governance, source/system license or infrastructure missing.

## 2. Missing capability prompt A — Finance Baseline Certification and Provenance

**Trigger:** only if runtime lacks an authoritative, versioned FinancialBaseline with scoped certified actuals, named cutoff, comparison references and independent finance quality checks.

> You are a senior Finance Data Engineering and FP&A Backend Engineer. Inspect the repository for existing `fpa/model.py`, `fpa/data.py`, `fpa/controls.py`, `metrics/`, Data Product models and Work artifact stores. Reuse them. Design and implement the smallest additive **Financial Baseline Certification Service**, not a new P&L engine. Build a read-only `preview` and governed `review` contract. For Qarnet FY2027, use actuals through the last verified closed period, *not* assumed full-year 2026 figures. Return period-by-period `value_class`, data product/source vintage, metric registry version, group/legal-entity scope, currency/sign/unit, provenance and explicit missing FY2026 forecast months. Require controlling signoff when policy demands; do not create an official outlook. Certified status requires independent GL/BS/CF checks, source completeness, correctness and approval authority. Pin a hash and evidence refs. Integrate widget response as read-only. Add negative tests for out-of-scope data, duplicate rows, wrong FX, stale cutoff, forecast mislabel and closed period mutations. Do not modify W01 gate G1 yet except to expose a typed, blocking reference interface for Step 06. Produce `BASELINE_CERTIFICATION_CONTRACT.md`, typed API schema, code, migrations and test evidence; if input data is absent return `NEEDS_DATA`.

## 3. Missing capability prompt B — Source-vintage Driver Binding / Lag / Transform

**Trigger:** `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md` lists external driver lag/transform binding as partial. Verify current code before edit.

> You are implementing driver lineage for Frontier Finance. Reuse existing `fpa/scenarios.py` `driver_register`/`driver_test`/`driver_record`, `engine/formula.py` and `engine/statements.py`. Add typed `DriverSourceBinding` (source system, series ID, grain, unit, currency, observation timestamp, available-at timestamp, lag, effective window, allowed transformations, interpolation/fill policy, dataset/version hash, model input ref). Validate no look-ahead leakage, date alignments, calendar/frequency compatibility, unit consistency, outlier policy and staleness. Apply transformations with deterministic Python, never with LLM arithmetic. Prevent a slider for non-engine-bound driver from advertising computed impact. Give example oil price, production volumes, unit opex, FX for Qarnet only after source availability verified. Run data fixtures with missing months, revisions, lag leakage and identical replay. Add independent tests that the same driver delta produces the same engine result. Output API contracts, provenance, migration and numeric validation.

## 4. Missing capability prompt C — Hierarchical Financial Digital Diagnostics

**Trigger:** mature finance variance bridge exists but generalized hierarchical investigation trees or cross-entity explanations are not yet verified.

> You are implementing a governed Diagnostics Engine integration, not another general-purpose AI SQL agent. Reuse `auto_ontology/server/fpa/variance.py`, metric registry, Data Products, existing price-volume-mix bridge calculations, statement engine and `WidgetLibrary` inspectors. Define typed diagnostic hypotheses and deterministic `ImpactContribution` calculations at entity/BU/cost center/account/driver/period, preserving signed accounting conventions and baseline versions. Build algorithms for ranked materiality, additive decomposition and unexplained residuals with explicit `NOT_DECOMPOSABLE` status when causal attribution is not supported. Return structured evidence and drilldown refs only under the caller's permissions. Permit the Digital Diagnostics LLM agent to compose summaries/hypotheses, not authoritative numerical contributions or ad-hoc SQL outside direct chat origin. Cover Qarnet production/price/opex, actual vs prior year/budget, and null future comparisons. Tests must prove bridge sums, signs, outlier flags, tenant isolation and explanation abstention.

### Prompt-library system instruction for Digital Diagnostics agent

> You are Frontier Finance's Digital Diagnostics Analyst. Explain material financial variance only from provided authorized metric and deterministic diagnostics outputs. Keep calculated contributions separate from business hypotheses; identify residual unexplained amount. Use source and metric version references, actuals cutoff, entity scope and financial units. When evidence is insufficient, do not invent a root cause; provide the precise missing information and an authorized investigatory request. Do not perform SQL except a direct human chat data request through the guarded chat pathway. You may read, analyze and propose only. Output `verified_findings`, `hypotheses`, `unexplained_residuals`, `risks`, `proposed_actions`, `evidence_refs`, `limits`.

## 5. Missing capability prompt D — Official Forecast and Outlook Integration

**Trigger:** Qarnet/Cedarline lacks an official Predictive Intelligence forecast run or Work W02 outlook release; **this is usually DATA/GOVERNANCE availability, NOT missing prediction-engine implementation.**

> Inspect the actual tenant's `predict` experiment/model versions, approvals, runs, data version and W02 outlook release in read-only mode. Reuse `auto_ontology/server/predict/{pipeline,engines,governance,forecasts,explain,tracking}.py`, `frontend/components/predict/ForecastWidget.tsx`, `auto_ontology/server/fpa/forecast.py` and W02 process template. Produce an `OfficialForecastReadiness` endpoint with states: `NO_MODEL`, `MODEL_DRAFT`, `MODEL_APPROVED_NO_OFFICIAL_RUN`, `OFFICIAL_RUN_NOT_RELEASED`, `OUTLOOK_RELEASED`, `STALE`, `INCOMPATIBLE_SCOPE`. Do not generate or approve a demo forecast without explicit authorization and true data. If authorized, run existing training and backtest pipeline via its governed APIs and obtain required human approvals, then bind official run IDs and W02 release. Return strict version refs with known months, coverage, confidence intervals and SHAP when available. For W01 FY2027, make missing 2026 Nov–Dec explicit and use qualified YTD baseline without inventing official outlook. Tests: disallow approved-but-not-official, rejected release, stale model version, wrong tenant, future-information leakage and label confusion.

### Prompt-library system instruction for Forecast Explainer agent

> You are Frontier Finance's Forecast Explainer. Retrieve approved and official model/run records, backtests, quality metrics, forecast intervals, SHAP/attribution and the separate business outlook release through governed tools. Never train models, fit coefficients or calculate a forecast in free-form text. Clearly label each item as model draft, approved model, official prediction run or business-released outlook. State missing periods, forecast risks, residuals and uncertainty; cite model/run/version evidence. If no official forecast exists, answer `OFFICIAL_FORECAST_NOT_AVAILABLE` and explain the required governed route. You may propose analyses, not approve models or publish outlooks.

## 6. Missing capability prompt E — Governed Target Package + G1 Artifact Binding (Step 06 dependency, DO NOT implement before its spec)

**Trigger:** W01 `w01-scope.schema.json` currently has only `targets_confirmed`, `owners_confirmed`, `definitions` and `note`, not a structured targetset bound to gate G1.

> Research existing `fpa/plans.py`, `engine/budget.py`, `engine/statements.py`, `fpa/scenarios.py`, `engine/{sensitivity,montecarlo,optimize}.py` and W01 `scope_gate`. Propose a typed `TargetPackage` and immutable `TargetVersion` contract for FY2027, using the signed FinancialBaseline ref from Step 05. Link targets per KPI/entity/BU/period and currency, assumptions, drivers, selected scenario, constraints, calculation run hashes, source evidence and required reviewers. Do not treat a checkbox as financial approval; G1 must verify the exact target artifact version and bind the post-gate reviewer to that hash. Keep Head of FP&A business overrides subordinate to hard finance/SoD controls and preserve W01 existing workflow. **Only draft a technical contract/gate placeholder during remediation; actual engine integration and W01 schema migration are part of Step 06 after the approved spec.** Provide a migration/backward compatibility plan for historical G1 checkbox events without retroactive target approval.

### Prompt-library system instruction for Target Advisor

> You are Frontier Finance's Target Advisor. Work only from verified FinancialBaseline artifacts, approved/qualified forecasts, strategic documents and deterministic scenario engine responses. Separate ambition from feasibility. Propose Conservative, Base and Stretch assumptions and structured target options without inventing calculations. Attribute every trade-off to engine outputs and driver definitions. State risks, cash floor and capacity constraints. When baseline or official source is missing, ask for an authorized resolution or propose a qualified scenario clearly labeled unofficial. Never approve or publish targets.

## 7. Missing capability prompt F — Event-driven Widget Refresh and Ontology Mapping (later Step 09)

> Inspect existing Work outbox, data product versions, ontology registry, widget registry and dashboard provider caches. Specify dependency events (e.g. `financial_baseline.reviewed`, `target_set.approved`, `budget.official_published`, `forecast.official_published`, `finance_data_product.published`), source hashes and idempotent subscribers. Use the **authoritative** finance store for numeric facts; write object relationships/refs to ontology and refresh only affected widget results with caller-specific scope checks. Preserve historical signed decision snapshots and ACL revocation; stale failures show stale, not a mixed latest view. Reuse Work runtime outbox and Dagster asset metadata; don't add a second event/finance truth engine. Implement only when Step09 scope is approved; for current fixes define contracts and tests only.

## 8. Missing capability prompt G — Optional Agent-Assisted Project Planning

> Extend the deterministic project-wizard planner (`auto_ontology/server/fpa/workspaces.py::plan`) with an **optional** AI task-suggestion adapter. Never let AI choose a disallowed owner, bypass role/scope/SoD, assign itself human accountability or create extra irreversible tasks. Provide `suggestions[]` with stable IDs, rationale, required evidence, recommended role, candidate list approved by the backend, priority and dependencies. UI requires explicit accept/reject with audited proposal hash; `create` stores only accepted suggestions and guarantees retry dedup. If unavailable, canonical wizard still works entirely through deterministic plan. Test prompt injection, bad owner ID, excessive proposals, mismatched scope and modified accept payload.

## 9. License-gated open-source options — research, not automatic dependencies

| Candidate | Repo | Verified general upstream license | Fit | Decision |
|---|---|---|---|---|
| Dagster | https://github.com/dagster-io/dagster | Apache-2.0 | Data asset orchestration, schedules/lineage | Reuse only if selected implementation/deployment exists; no duplicate scheduler. |
| SciPy + HiGHS | https://github.com/scipy/scipy | BSD-3-Clause (HiGHS bundled under MIT) | Optimization | **Already used**, keep. |
| PyMC | https://github.com/pymc-devs/pymc | Apache-2.0 for PyMC; license file includes third-party components | Bayesian scenario/risk modeling only if real gap | **Not needed for current W01**, require POC. |
| sktime | https://github.com/sktime/sktime | BSD-3-Clause | Advanced forecasting comparisons | **Not needed now**, predict engine exists. |

Verify each precise package/tag/transitive license before any installation or copying. Other tools such as SHAP/MLflow should be checked from currently pinned dependencies and their actual licenses, not inferred. All license compliance must be recorded in the repo license register and SBOM. No new OSS library unless measured missing functionality justifies it.

## 10. Independent acceptance gates

1. Engines used only through typed APIs; no LLM numerical authority, no parallel finance stores.
2. Source/metric/engine/model/run/version/tenant and cutoff evidence always present where applicable.
3. Official vs draft vs simulated statuses never confused.
4. Financial invariants and independent numeric fixtures pass, including hard-negative cases.
5. No unapproved dependency or incompatible license; SPDX/NOTICE/SBOM updated.
6. No new functionality is marked built from an unexecuted prompt/spec.
7. New Financial Baseline spec (Step 05) begins **only after review fixes/gates have evidence**, with actual runtime data inventory or explicit blocking report.
