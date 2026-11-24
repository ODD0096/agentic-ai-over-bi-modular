# Frontier Finance — M7 Scenario & Decision Intelligence
## Product, UX, engine-integration and release contract · 22 November 2026

**Status: APPROVED PRODUCT DIRECTION / IMPLEMENTATION PROPOSAL — NOT RELEASED.** This document captures the product decisions made 22 November 2026. It does **not** claim the new integrated M7 dashboard, multi-metric simulation, target recommendation algorithm or GTM story has been deployed, tested or approved for material financial use.

**Source of truth:** current code in `ayoubse/Agentic-AI-over-BI`; implementation contract `docs/scenario/SCENARIO_ENGINE_CONTRACT.md`, Predictive `docs/functional/PREDICTIVE_FORECASTING_ENGINE.md`, Three-Statement `docs/functional/FINANCIAL_FORECASTING_ENGINE.md`, Target Processing `auto_ontology/server/targets/`, and root `ROADMAP.md`. Detailed metric evidence: [M7 metric inventory](M7_METRIC_FORECAST_INVENTORY.md). Commercial story: [GTM deck outline](../product/M7_GTM_DECK_OUTLINE.md).

## 1. The decision

M7 is **not** a new forecasting engine or another Workspace. It is a coherent finance decision surface that reuses the governed Predictive, Simulation, Optimization, Metric Registry, Target Processing, Work and reporting services.

**Customer outcome:** Forecast multiple financial and operating metrics; simulate changing assumptions on a time axis; compare plausible choices; explain their effects; optimize with hard constraints; stress-test confidence; monitor realized outcomes; and prepare a **versioned Annual Target Recommendation Report for FY+1** (Conservative / Recommended / Stretch) with an evidence-backed handoff to the existing financial target process.

**Critical separation:**
- **Dashboard:** self-directed analysis and reports; no mandatory process sequence.
- **WS6 — Scenario & Decision Support:** named tasks, evidence checks, review, and CFO gate before sharing a decision brief. It **does not** approve the annual target set or official budget.
- **Annual target process `pp_targets_fy`:** existing accepted-baseline / define-targets / Head of FP&A G1 approval, which yields `APPROVED_FOR_BUDGET_SUBMISSIONS`, **not an approved budget**.
- **AI Sidekick:** an optional cross-screen advisor; can propose actions through governed capabilities but may not fabricate metrics, approve a model/target, override controls, or write official financial artifacts.

## 2. Information architecture — INTEGRATE WITH ALL EXISTING Budgeting & FP&A dashboards

**Important clarification (22 Nov 2026):** The five M7 experiences below are **not five new root-level dashboards.** They are distributed within the existing `budgeting_fpa` module's **12 declared dashboard IDs**, retaining the existing cockpit and provider views, feature toggles, Popups and Work ownership. See the canonical [cross-dashboard integration map](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md).

| M7 experience | **Existing** home in the Budgeting & FP&A dashboard module | UX goal |
|---|---|---|
| Scenario overview / builder | **Scenario Planning (`fpa-scenarios`)** | Pinned baseline, selected metrics, driver/time profile, scenario run, risk, next action |
| Multi-Metric Forecasting | **Forecast & Outlook (`fpa-forecast`)** and Planning → Forecast | Reuse existing Metric Explorer, forecast model candidates, accuracy, and official-vs-draft classifications |
| Scenario Evaluation | **Scenario Planning (`fpa-scenarios`)**, within Compare / Optimize / Risk views | Do not create separate global screens for each mode |
| Monitoring & Outcomes | **Scenario Planning contextual full view**, linked to Executive and Cycle; Forecast & Outlook keeps forecast-model monitoring | Preserve the approved compact Monitoring & Outcomes visual reference |
| FY+1 Target Recommendations | **Scenario Planning report view**, handoff to Planning / existing Target Processing service | Prepare evidence-backed Conservative, Recommended and Stretch FY+1 proposals; no automatic budget approval |

**Other existing dashboards remain part of this product:** Executive Overview, Performance & Variance, Budget Control, Peer Comparison, Cycle & Process Control, Data & Configuration, and the additional provider-led Planning / Budget Control / Actuals & Variance / Peer Benchmarking dashboards. Their roles, key features, integration opportunities and nonduplication rules are detailed in the cross-dashboard map.

**Driver Impact is NOT a global navigation screen.** B/Explain Drivers remains a reusable KPI / model forecast / variance / scenario / target bridge drilldown, using supported SHAP, waterfall and lineage widgets. The Driver Library continues to be available for configuration and selection.

**Visual direction:** preserve existing cockpit layouts and the approved Monitoring & Outcomes reference (compact clear KPIs, watchlist, actionable alert, outcome follow-through). Do not replace all existing Budgeting & FP&A dashboards with an isolated new M7 cockpit.

## 3. Canonical product features (A–G)

| ID | Feature | Surface / behavior | Value |
|---|---|---|---|
| A | **Scenario Comparison** | Evaluation Studio / Compare; same basis/scope/currency/time; 3–6 options depending on engine capacity | Transparent financial and operational trade-offs |
| B | **Driver Impact / Explain Drivers** | Cross-screen drilldown, *not* main navigation | Explanation of a prediction (association / SHAP) or a simulated change (engine formula path / delta); label each correctly |
| C | **Goal-Based Optimization** | Evaluation Studio / Optimize; objective, decision levers, constraints and solver result | Verified feasible alternatives with an explicit no-feasible-solution state |
| D | **Risk & Confidence** | Evaluation Studio / Risk; deterministic stress, sensitivity and calibrated intervals where supported | Risk of missing goal / liquidity and assumptions requiring challenge |
| E | **Decision Brief & Approval** | Existing WS6; dashboard produces a draft package, WS6 owns tasks and CFO gate | Reviewable, auditable human decision |
| F | **AI Scenario Challenger** | AI Sidekick contextual overlay and report assistant | Questions uncertain assumptions, invokes governed reads/analysis; no numerical fabrication |
| G | **Monitoring, Outcomes & FY+1 Target Recommendations** | Monitoring screen + Target Recommendations screen | Measures decision outcomes and prepares next-year target report |

**New cross-cutting requirement:** Multi-Metric Forecasting & Simulation, shared across A–G. Do **not** confuse a selection of multiple outputs from one deterministic financial run with one ML model jointly predicting multiple independent series. A metric can be (1) model-forecasted, (2) formula / three-statement simulated, (3) derived from other metrics, or (4) not yet available. The UI must expose this classification.

## 4. Metrics and forecasting — explicit user stories

- **US-M7-01 CFO:** I can choose many metrics (e.g., Revenue, EBITDA, FCF, Closing Cash, CapEx, production, Brent, FTE) for the **same selected baseline and scenario** without re-entering assumptions.
- **US-M7-02 FP&A analyst:** I can forecast each eligible metric with a governed, versioned model forecast and inspect its backtest, source, approval, horizon and confidence evidence.
- **US-M7-03 Controller:** A scenario recalculates **all affected P&L, balance-sheet and cash-flow outputs consistently** from a single pinned Three-Statement Engine run; it must not independently tweak closing cash or add yearly stocks.
- **US-M7-04 Analyst:** I can select entity, business unit (where supported by permission/grain), fiscal year, month, metric, comparator (approved baseline, budget, prior scenario) and units; unavailable or incompatible views are refused, not guessed.
- **US-M7-05 CFO:** In the metric card, *Explain Drivers* differentiates **model feature attribution** (SHAP/correlation, **not causal**) and **scenario engine attribution** (deterministic driver-to-statement path).
- **US-M7-06 Head of FP&A:** I can choose a monthly temporary/ramp/permanent/stepped driver profile; closed actual periods never change.
- **US-M7-07 CFO:** I can compare results under cash floors, borrowing limits and nonfinancial safety constraints. No feasible solution is an acceptable answer.
- **US-M7-08 Head of FP&A:** I can assemble a versioned FY+1 target recommendation (Conservative / Recommended / Stretch), with traceable differences from the approved outlook and visible policy/evidence gaps.
- **US-M7-09 Target owner:** I can **attach selected scenario and optimization references to the existing target package**, where humans complete and approve the target process; no auto-approval.
- **US-M7-10 CFO:** I can generate a readable executive report and, where supported, export the same validated numbers, versions, sources and caveats to PPTX / Excel; do not claim an M7-specific export exists until wired and tested.

### 4.1 Metric families

`Predictive Intelligence` can potentially model a separately defined time series (with proper monthly aggregation, adequate history, governance and the correct tenant/model scope). The FP&A `Three-Statement Engine` can calculate **linked financial outputs** in one run. See [metric inventory](M7_METRIC_FORECAST_INVENTORY.md) for verified existing names and all integration gaps.

| Family | Illustrative selectable metrics | Appropriate computation | Main guards |
|---|---|---|---|
| Market and exogenous | Brent USD/bbl, gas USD/MMBtu, crack spread, FX, cost inflation | Governed per-series model forecast, market driver inputs, or user shock | Model approval, temporal availability, licence, units |
| Operations | Production kboe/d, refining throughput, lifting cost, workforce/FTE, receivable days | Approved forecast if trained; otherwise eligible forward input or scenario assumption | Entity/BU grain, binding, no pseudo-impact |
| P&L | Revenue, cost of sales, Opex, EBITDA, margin, net profit | One deterministic scenario/three-statement result; independent predictive view only if explicitly approved and labelled | Definition, accounting signs, margin from totals |
| Cash / capital | CFO, FCF (CFO − CapEx; derived where explicit contract exists), CapEx, closing/minimum cash, debt, facility | Reconciled forecast model and policy; stocks are month-end snapshots | No yearly stock sums; cash flow reconciliation; treasury constraints |
| Targets | FY+1 Revenue, EBITDA, Opex, CapEx, year-end cash, derived EBITDA margin | Existing target catalog and target-calculation service, with proposed options computed upstream | Accepted baseline, missing≠zero, reviewed allocations, G1 |

**Metric display contract:** `metric_id`, label, unit, time-basis (flow/stock/ratio/rate), aggregation, fiscal/calendar period, scope/grain, `value_class` (PREDICTIVE_FORECAST / SIMULATION / OUTLOOK / TARGET_PROPOSAL / UNAVAILABLE), version/as-of/status, available comparisons, source, quality, lineage, run_id, and no unsupported confidence bands.

## 5. Technical orchestration (planned M7 integration, not a new engine)

1. **Resolve eligibility:** current tenant/user/entity scope and selected `metric_id` via `auto_ontology/server/metrics/registry.py`; map to Predictor spec/model/forecast, deterministic statement line, target definition or UNAVAILABLE with reason. M7 must not infer binding from a label.
2. **Resolve snapshot:** pinned and authorized approved baseline, accounting actuals cutoff, fiscal/calendar period, FX/consolidation policy; verify coverage. Historical actuals remain immutable.
3. **Prediction reads:** fetch **separate versioned forecast runs per metric** where official, approved and eligible. Never infer an approved FP&A outlook merely because the Predictive model was approved. Present model forecast and official financial outlook separately.
4. **Driver compilation:** validate units, `BOUND/UNBOUND`, entity mapping, constraints and temporal profiles PERMANENT / TEMPORARY / RAMP / STEPPED in `simulation/drivers.py`. An unbound Brent/production/lifting-cost field cannot be presented as a computed three-statement effect. Model-only driver scenarios must identify their distinct computational method.
5. **One simulation run:** `simulation/service.py` invokes frozen Three-Statement model and produces consistent month-by-month outputs. Selected metrics are **views of the same run**. Max compare in current service: 6. Do not silently replace missing KPIs by zero.
6. **Compare / Optimize / Risk:** reuse `simulation/service.py`, `optimization/service.py` and existing sensitivity/Monte Carlo capabilities; check constraints with the verifier. Keep model confidence intervals separate from scenario stress distributions.
7. **Explain:** model attribution from Predictive `DriverImpact.tsx`, `insights.py`; simulated delta from engine dependencies and trace. Show source, run version and whether explanation is causal or associational.
8. **Monitor:** compare approved assumptions and decision milestones with actuals when available; send explicit task/action requests to Work, rather than claiming background monitoring from a mock widget.
9. **Recommend FY+1:** use accepted baseline + pinned scenarios + risk/optimization evidence to compute Conservative/Recommended/Stretch **draft** recommendations using a **new deterministic target-recommendation policy** (not yet found as a complete generator). Label basis, assumptions, costs, constraints and provenance. Hand off to `/api/targets/v1/packages/{id}/scenario:attach`, `optimization:attach` and target authoring/review. `pp_targets_fy` still governs target approval.
10. **Report/export:** build M7-specific versioned management narrative using available reporting primitives; do not pretend the existing generic PPTX export automatically implements the full recommendation report.

### 5.1 Core objects / IDs (illustrative extension)

```text
M7AnalysisContext:
  tenant_id, permissions, entity_scope, fiscal_year, months,
  actuals_cutoff, approved_baseline_ref, baseline_hash,
  scenario_id, scenario_revision, calculation_run_id,
  selected_metric_ids[], selected_predictive_run_refs[],
  comparator_refs[], display_currency, source_status

M7MetricResult:
  metric_id, value_class, source_engine, unit, time_basis, grain,
  monthly_values[], scenario_delta[], comparison_ref,
  model_version, forecast_run_id, simulation_run_id, lineage,
  data_quality, confidence_status, unavailable_reason

M7TargetRecommendation:
  target_fy, accepted_baseline_ref, scenario_revision_refs[],
  optimization_run_refs[], policies, reviewer, recommendation_version,
  proposals_by_metric[Conservative, Recommended, Stretch],
  target_bridges[], constraints[], source_evidence[], warnings[],
  export_artifact_ref, target_package_ref?, status=DRAFT
```

These are **target contracts**, not names of already-deployed API entities.

## 6. UX behavior and widget reuse

- Scenario Planning / main scenario overview: scenario selector with version, driver chips and timing; 4 configurable high-signal KPIs; one main chart; *Edit Assumptions*, *Explain KPI*, *Compare*. If some KPIs cannot be calculated, show **Unavailable** + reason, not a made-up number.
- Forecast & Outlook / existing Metric Explorer: search/select multiple metrics; pin 2–4 to the headline; synced timeline; optional small multiples; metric rows identify prediction vs simulation vs financial outlook; clicking opens existing Metric Explorer and ForecastWidget patterns (model comparison, trend, backtests, SHAP, lineage).
- Scenario Planning / Evaluation contextual view: retain approved **Compare | Optimize | Risk**; allow a selected metric for x/y/frontier; scenario matrix uses consistent version/scope; Explain Difference reuses B; Optimize passes selected target and hard constraints; Risk shows stress and interval caveats.
- Scenario Planning / Monitoring & Outcomes contextual view: retain approved screenshot visual language; real monitoring integration needs versioned observation, deviation rules and Work event.
- Scenario Planning / FY+1 Target Recommendation contextual report: single compact FY+1 comparison table; KPI-target bridge; one evidence/readiness block; *Generate draft report*, *Prepare for target review*.
- AI Sidekick: proactive but non-blocking and available from every view. Any numerically material claim is grounded in engine/tool outputs.

## 7. Release gates, open correctness risks and prohibited claims

**Known from current repository reviews (not independently retested for this document):**
- Predictive P0: cross-spec model version can be used on an exploratory run; monthly `avg` may be summed incorrectly.
- Predictive P1: train/serve driver parity, interval calibration and scope/monitoring concerns.
- Three-statement P0: insufficient scoped reads, missing opening balances handled as zero, incomplete intercompany elimination, released outlook recalculated from changing inputs.
- Simulation: Brent / production / lifting-cost drivers can be `UNBOUND` in the canonical engine. The legacy cockpit's separate Brent model is **not proof** of a canonical three-statement mapping.
- Target Processing: proposed target amounts and allocations can be governed, but target figures are not automatically fully three-statement validated; target service discloses qualifications.
- Exports: generic reports and chat PPTX exist; a dedicated M7 target recommendation deck / Excel workbook needs explicit implementation and tests.

**Acceptance checklist:**
1. Multiple selected KPI outputs from one scenario match individual engine statement lines exactly, at month/entity/group grain.
2. Historical month freeze, scenario revision pinning and official-vs-draft labels cannot be bypassed through UI or AI.
3. Forecast model values use the correct aggregation, unit, specification, model version, temporal availability and access scope.
4. Unbound driver and unavailable metric return **blocked / unavailable**, not successful zero impact.
5. Group consolidation, FX, intercompany, cash ties and min month cash pass independent fixtures; no false annualization of month-end stocks.
6. Optimizer does not mark infeasible proposals as recommended; no unsupported P10/P90 or uncertainty claims.
7. Target report ties every KPI suggestion to a named baseline, scenario, metric definition, risk check and transparent recommendation policy.
8. WS6 CFO approval and `pp_targets_fy` Head of FP&A G1 are distinct human authority paths; no auto-publish.
9. Drilldown/Export reads are within permission/scope, and render the exact pinned version and caveats.
10. Visual acceptance at 1600×900: no information overload; M7 contextual experiences work within the existing Budgeting & FP&A dashboards; Driver Impact is contextual, not standalone.

## 8. Implementation sequence (proposal; not a completed milestone)

**M7-0** Fix dependent P0 financial/forecast defects and define the metric eligibility matrix.  
**M7-1** Build typed M7 analysis context, multi-metric picker **inside existing Forecast & Outlook**, consistent comparison and cross-dashboard selection. Preserve all Budgeting & FP&A dashboards.  
**M7-2** Wire Predictor → driver eligibility → Scenario Simulation and reused Driver Impact widgets; refuse UNBOUND.  
**M7-3** Connect existing Compare/Optimization/Risk UIs, constraints and evidence.  
**M7-4** Connect monitoring/outcomes to versioned actuals and Work action creation.  
**M7-5** Create deterministic FY+1 target recommendation policy, versioned report, export and attach to Target Processing with human review.  
**M7-6** End-to-end testing for accounting, security, governance, UX and versioned evidence; promote only passing functions.

## 9. Go-to-market claim policy

**Safe now:** "Frontier Finance is building an integrated, governed scenario-to-target experience on top of existing predictive, simulation, optimization and target processing capabilities."  
**Unsafe until e2e verified:** "Automatically predicts all financial metrics", "Certified Brent-driven three-statement simulations", "AI autonomously approves targets", "Guaranteed confidence intervals", "Live continuous monitoring", "Fully automatic board-ready reports".

## 10. Repository anchors

- `frontend/components/packs/MetricExplorer.tsx`, `frontend/components/predict/ForecastWidget.tsx`, `frontend/components/predict/DriverImpact.tsx`
- `frontend/components/fpaCockpit/ScenarioPanel.tsx`, `auto_ontology/server/fpa/cockpit/planner.py`
- `auto_ontology/server/predict/{engines,forecasts,insights,governance}.py`
- `auto_ontology/server/simulation/{service,drivers,router}.py`; `auto_ontology/server/optimization/service.py`
- `modules/budgeting_fpa/engine/statements.py`; `modules/budgeting_fpa/metrics.yaml`
- `auto_ontology/server/targets/{service,definitions,agent}.py`, `modules/budgeting_fpa/processes/PP_targets_fy.yaml`
- `auto_ontology/server/packs/reports.py`, `auto_ontology/server/chat/export_deck.py`
