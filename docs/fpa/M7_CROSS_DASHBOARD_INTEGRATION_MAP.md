# Frontier Finance — M7 capabilities across ALL Budgeting & FP&A dashboards
## Approved product direction and implementation mapping · 22 November 2026

**Status:** PRODUCT / UX INTEGRATION DESIGN, NOT DEPLOYED. **Do not create a second FP&A cockpit.** This map updates the earlier M7-specific five-screen proposal: those five views are **experiences within the existing Budgeting & FP&A dashboards**, not five additional global dashboards.

**Grounded in:** `modules/budgeting_fpa/module.yaml`, `modules/budgeting_fpa/dashboards/fpa-*.yaml`, `frontend/components/fpaCockpit/boards.tsx`, `frontend/components/fpa/planning/PlanningDashboard.tsx`. The module declares **12 dashboard IDs**: four provider-driven FP&A dashboards plus eight cockpit-part dashboards. Tenant/Admin feature toggles and bindings determine what is shown. Preserve these IDs and owner-specified dashboard structures, existing KPI widgets and popups unless deliberately versioned.

Product spec: [M7 decision and multi-metric contract](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md) · [Metric inventory](../scenario/M7_METRIC_FORECAST_INVENTORY.md) · [GTM](../product/M7_GTM_DECK_OUTLINE.md).

## 1. Decision: existing dashboards own the new M7 experiences

| Existing dashboard (route / ID) | Existing content grounded in repo | M7 enhancements — **proposed** | No duplication rule |
|---|---|---|---|
| **Executive Overview** — `fpa-executive` | FY forecast vs budget, monthly EBITDA, three-statement summary, risks, entity variances, ops | Compact *decision signals*: selected latest downside, approved forecast gap, liquidity floor alert, FY+1 report draft/readiness indicator. Click-through to original analyses. | Not another detailed Scenario Studio |
| **Performance & Variance** — `fpa-performance` | Variance tree, budget-to-actual waterfall, anomalies, variance commentary, EBITDA driver analysis | `Explain Drivers` contextual drilldowns and realized-vs-assumed driver gap, link to Scenario Planning for a material variance. | Variance engine owns **actual-vs-budget**; M7 owns hypothetical changes |
| **Forecast & Outlook** — `fpa-forecast` | Forecast by metric, Metric Explorer, model candidates, accuracy/backtests, lineages, Brent sensitivity, model health | **Primary home for Multi-Metric Forecasting:** searchable metric picker, synced actual/model/outlook timelines, approvals/intervals, per-metric SHAP and model quality, side-by-side metrics. *Use in Scenario* passes approved forecast driver reference, not a new ML engine. | Do **not** add separate global “Metrics & Forecasting” dashboard |
| **Scenario Planning** — `fpa-scenarios` | What-if scenario planner, market drivers, group EBITDA bridge | **Primary M7 home:** selected metric(s), baseline/scenario, temporal assumptions, Scenario Evaluation `Compare/Optimize/Risk`, reusable Explain Drivers, **Monitoring & Outcomes** detailed view, **Annual Target Recommendation Report** composer as contextual view / tab / fullscreen modal. | Do **not** add separate global Comparison, Risk, Monitoring or Target dashboards |
| **Budget Control** — `fpa-budget-control` | Budget burn-down, AFE register, project progress, commitments, requests, contingency | Use verified scenario CapEx/working-capital impacts for **draft** mitigation suggestions and potential budget change request; no automatic change to approved budget. | Budget approvals stay in their existing process |
| **Peer Comparison** (cockpit file named `fpa-statements`) | Revenue-to-net-income Sankey, peer heatmap, income statement vs budget/prior/forecast | Benchmark ranges as **context** when assessing ambitious FY+1 targets; show source, licence, dates and normalization; never treat a peer number as automatically calibrated forecasting input. | Keep existing user-facing `Peer Comparison` title; do not rename to Statements |
| **Cycle & Process Control** — `fpa-cycle` | Active cycles, approval bottlenecks, overdue steps, plan versions | Show **status only** of WS6 reviews and `pp_targets_fy` target handoff, with deep links to Work. | This is a dashboard, not the task execution Workspace |
| **Data & Configuration** — `fpa-data` | Integration health, load status, mappings, freshness | Metric eligibility and driver binding readiness: certified metric vs draft, predictor readiness, `BOUND/UNBOUND`, model scope and source freshness. | Admin owns actual configuration changes |
| **Planning** — `planning`, tabs Budget / Forecast / Scenarios / Workforce / Drivers | Connected planning / forecasting / scenario views and workforce/driver data | Make Scenario Planning's selected scenarios and FY+1 recommended targets available **in context**; *Prepare Target Package* handoff. | Avoid duplicate calculations across planning and cockpit |
| **Budget Control** — `budget_control` | Ledger provider-driven budget control | Read-only links to financially verified mitigation impact and budget change process, authorized by existing roles. | No second optimization solver |
| **Actuals & Variance** — `actuals_variance` | Provider-driven budget/actual variance | Explain Drivers and *Reassess scenario* from actual unexpected movement. | Reuse existing variance calculations |
| **Peer Benchmarking** — `peer_benchmarking` | Reviewed peer metrics, benchmarking context | Optional selected benchmark context in FY+1 Target Recommendation evidence. | Peer data is not an approved target or causal proof |

**Feature toggles and data contracts matter:** Some dashboards are cockpit SQL (`part: cockpit`) and others provider-driven (`part: ledger`); the UI cannot assume a shared dataset, metric granularity or authorization merely because both render in one module.

## 2. A–G capability ownership (not a process sequence)

| Feature | Primary home | Secondary surfaces | Contextual action |
|---|---|---|---|
| **A — Scenario Comparison** | Scenario Planning | Executive Overview, Planning | Compare current scenario with baseline/alternatives |
| **B — Explain Drivers** | **Reusable popup/drilldown — no main nav** | Forecast & Outlook; Scenario Planning; Performance & Variance; Optimization; Target Report | Explain model attribution *or* financial-engine sensitivity (label correctly) |
| **C — Goal-Based Optimization** | Scenario Planning / Evaluation → Optimize | Budget Control (draft mitigation summary), Target Report | Search only within hard constraints; verify solution |
| **D — Risk & Confidence** | Scenario Planning / Evaluation → Risk | Forecast & Outlook (model intervals), Executive alert | Separate statistical forecast intervals from deterministic stress risk |
| **E — Decision Brief & Approval** | **WS6 Workspace** | Scenario Planning draft handoff; Cycle & Process status | Prepare package; human CFO gate; never official forecast release |
| **F — AI Scenario Challenger** | **AI Sidekick across all dashboards** | Scenario, Forecast, Variance and Target context | Challenge assumptions and prepare governed analyses |
| **G — Monitoring & Outcomes + FY+1 Target Recommendations** | Scenario Planning contextual full view/report; Forecast & Outlook shows model monitor | Executive overview; Cycle; Planning Target Studio | Monitor performance, generate FY+1 draft, attach target package |

## 3. Navigational model — example

```text
Budgeting & FP&A module (same existing dashboard switcher)
 ├─ Executive Overview ............................. aggregate decisions, jump to context
 ├─ Performance & Variance ........................ actual anomalies → Explain Drivers
 ├─ Forecast & Outlook ............................ SELECT MULTIPLE METRICS + forecast models
 ├─ Scenario Planning ............................. what-if / Evaluation / Monitoring / FY+1 report
 │   ├─ Main (scenario overview + metrics selection)
 │   ├─ Evaluation: Compare | Optimize | Risk
 │   ├─ Monitoring & Outcomes (preserve approved visual reference)
 │   └─ Target Recommendation (draft report composer)
 ├─ Budget Control ................................ source of constraint / mitigation context
 ├─ Peer Comparison ............................... context for target ambition
 ├─ Cycle & Process Control ....................... Work process status only
 ├─ Data & Configuration ......................... metric/source/binding readiness
 └─ Existing provider-led planning, control, actuals & peers .... same artifacts, linked
Across EVERY view: Explain Drivers pop-up, financial evidence inspector, contextual AI Sidekick.
Separate: WS6 tasks/review + FY target package process (Head of FP&A G1).
```

**The original UI screenshot for Monitoring & Outcomes remains the quality reference:** restrained finance styling, a watchlist, actionable alert, KPI strip, outcome follow-through; do not build a dense seven-feature mega-dashboard.

## 4. Three concrete inter-screen user stories

**Story D-01 (CFO):** From Executive Overview, notice Closing Cash below target → open the pinned scenario in **Scenario Planning** → Compare vs baseline → Optimize measures → inspect driver attribution → prepare a **draft** WS6 decision. Same baseline and revision, no duplicate calculation.

**Story D-02 (FP&A):** From **Forecast & Outlook**, select Brent, production, Revenue, EBITDA and FCF as a working metric set → distinguish approved individual model forecasts from a multi-output Three-Statement simulation → pin a model version as *proposed driver input* when eligible → open Scenario Planning with that selected metric set. If driver unbound, show explicit blocked integration, not fake impact.

**Story D-03 (Head FP&A):** From **Scenario Planning**, open Monitoring & Outcomes → inspect deviation → generate FY+1 Conservative/Recommended/Stretch report using versioned cases → attach scenario and optimization evidence to target package → the existing `pp_targets_fy` process owns target approval. Cycle & Process Control only displays status.

## 5. Existing widgets/components to preserve

- `frontend/components/fpaCockpit/{CockpitDashboard,boards,Popup,ScenarioPanel}.tsx`
- `frontend/components/packs/MetricExplorer.tsx`, `frontend/components/predict/{ForecastWidget,DriverImpact,ForecastChart,ModelChain}.tsx`
- `frontend/components/simulation/SimulationPanel.tsx`, `frontend/components/optimization/OptimizationPanel.tsx`
- `frontend/components/fpa/planning/{PlanningDashboard,ForecastTab,ScenariosTab,DriversTab}.tsx`
- Existing chart types: line, waterfall, Sankey, heatmap, dumbbell, small multiples, tables, etc.
- Reuse the same `metric_id`, baseline ref, `scenario_id/revision`, engine run and scope in all supported views.

## 6. Acceptance criteria — cross-dashboard consistency

- Same metric and pinned source yield the same value regardless of dashboard; different classes are always named (actual/official outlook/model forecast/simulation/target draft).
- Dataset, metric, entity/BU, FX and time basis are explicit; unsupported scopes are denied rather than approximated.
- Existing `fpa-executive`, `fpa-forecast`, `fpa-scenarios`, `fpa-performance`, Budget Control and Peer Comparison layout and UX are preserved until user acceptance.
- Forecast metric picker supports multiple selection; the selected set follows eligible Scenario Planning analyses.
- One simulation run supports all selected financial outputs; no second ML engine or per-dashboard finance arithmetic.
- Explain Drivers is accessible by KPI/variance/scenario delta **in context**, never a mandatory page.
- Monitoring/report are available as contextual views within Scenario Planning; dashboard navigation remains uncluttered.
- No M7 scenario changes approved actuals, latest estimate, budget, permissions or human review gates.
- Every existing feature toggle and both `ledger` and `cockpit` contract parts continue to work for all configured tenants.
- No design update is claimed deployed without actual code, API, database and browser tests.

## 7. Engineering status and traceability

This is a source-grounded **dashboard integration proposal**. It is not a modification of dashboard YAML, API wiring or production UI. The canonical engine P0/P1 backlog remains in `ROADMAP.md` and each independent engine review. Do not change the current user-facing dashboard titles or routes as a side effect of documenting M7.
