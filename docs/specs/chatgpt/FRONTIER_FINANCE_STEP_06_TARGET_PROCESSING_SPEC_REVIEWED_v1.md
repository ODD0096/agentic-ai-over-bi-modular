# Frontier Finance — STEP 06: Target Processing
## Full implementation specification, design remediation and independent critical review

**Status:** REVIEWED SPECIFICATION — NOT IMPLEMENTED, NOT PRODUCTION APPROVED  
**Date:** 2026-11-13  
**Repo assessed:** `ayoubse/Agentic-AI-over-BI`, `main@fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`  
**Scope:** W01 Annual Budget FY2027, G1: Scope & Targets; reusable target-setting capability across future processes  
**Predecessors:** Steps 01–05, Scenario Simulation Engine spec 01, Decision Optimization Engine spec 02.  
**Next:** Budget Development/Submission Processing, followed by later W01 gates.  
**Language:** Product/implementation detail in English, user-facing business labels configurable in Dutch/English.  
**Truth rule:** `CODE_PRESENT` ≠ `RUNTIME_VERIFIED` ≠ `INTEGRATED` ≠ `PRODUCTION_READY`.

---

# 0. REVIEW-FIRST / FIX-FIRST GATE

## 0.1 Repository state and honesty

A fresh check of the default `main` branch on 13 November 2026 returned `fd39c07`. No new main-branch merge demonstrating resolution of Step 01–05 remediation issues was found. The previous review artifacts include 60 explicit unresolved issues in Steps 01–04 and a separate Step 05 review with 30 findings. Simulation and Optimization specs also contain outstanding findings. These numbers describe review records, **not fixed issues**. No deployment, live financial database, API, browser, or end-to-end test was run in preparing this document.

**Fix-first prerequisite is not satisfied in runtime.** This document contains a **complete implementation design and patch sequence**, but must not be passed off as verified implementation. A coding agent implementing Step 06 MUST first close the applicable high/critical predecessor issues, execute their tests, and attach evidence. This is a strict release gate; do not automatically waive it to make the demonstration work. Pure design issues are resolved here at the contract level, while repository modifications are still pending.

| Predecessor | Critical dependency for Step 06 | Existing status | Required fix-first evidence |
|---|---|---|---|
| Step 01 Data Foundation | Physical source mapping, financial cutoff, true data coverage and source version/hash | Design only / unverified fixes | Data inventory and reproducible tenant-isolated validation run |
| Step 02 Widget Registry | Reusable definitions, scope enforcement, data contract and widget versioning | Design only | Widget API and placement/security/parity tests |
| Step 03 Agent Registry | Approved prompt versions, tool policy, numerical grounding | Design only | Prompt pinning, agent ACL and forbidden-action evals |
| Step 04 Project Creation | Exact entity scope, authorized owner/approver, process template pinning | Design only | W01 workflow and negative-role/scope tests |
| Step 05 Baseline | `ACCEPTED_FOR_TARGETS` baseline with source hash, metric refs, data-quality certificate | Spec only | Certified/pinned Baseline Reference and hard-check receipts |
| Scenario Simulation | Explicit baseline, Nov–Dec 2026 bridge and full FY2027, confirmed scenario execution | Product integration not verified | Deterministic period-complete E2E scenario parity tests |
| Decision Optimization | Independent result verification, authorized business levers, constraints | Product integration not verified | Verified solutions and infeasibility/SoD tests |

## 0.2 Fixes explicitly required before implementing the target UI

1. Prevent the existing G1 checkbox from being interpreted as an approved, structured target package; bind exact `target_package_revision_id` and hash to W01 G1 candidate/evidence.
2. Fix the default 12-month forward horizon: with 2026-10 cutoff it covers November 2026 through October 2027, **not FY2027**. The calculations must include the Nov/Dec bridge plus all 12 target months through Dec 2027.
3. Make the source baseline status, `YTD_ONLY` limitation, missing outlook, and qualified estimates visible before any annualized FY2026 comparison.
4. Enforce metric+entity+BU+period+currency+fiscal-calendar completeness instead of determining target coverage using whichever `fpa_target.line` happens to have most rows.
5. Ensure financial group totals use documented consolidation and eliminations; do not sum entities and call it consolidated unless validated.
6. Do not reuse an old FY2027 scenario or optimization output on a changed baseline without explicit rebase and rerun.
7. Do not permit Head of FP&A to waive missing hard financial controls, cross-tenant/BU data restrictions or SoD.
8. Keep existing W01–W07 instances, old audit events and legacy API reads intact until target cutover passes; migrate user-facing screens only.
9. Confirm numeric reconciliation between target package, linked draft budget targets, backend engine results and widget views.
10. Demonstrate that no code/LLM auto-approves a target proposal or publishes an official budget.

All other predecessor findings remain tracked in their individual MD review matrices and are not silently declared solved by this spec.

## 0.3 Non-negotiable scope boundaries

**IN:** financial target creation; objective setting; target metric governance; top-down allocation; bottom-up feasibility and reconciliation; driver assumptions; scenario/optimization integration where validated; draft proposal iteration; AI preparation and challenge; G1 decision; immutable approved Target Set; widget library and handover to W01 budget submissions; audit and legacy deprecation.

**OUT:** full budget owner line-item collection and budget G2–G6 execution, rewriting actuals, building a second predictive model or optimization solver, inventing an official forecast, replacing Dagster/Work, operating HR individual salary data in broad FP&A widgets, full dashboard redesign, deleting legacy APIs prematurely.

---

# 1. Product intent and user outcome

## 1.1 The user story

> As Head of FP&A at fictional Qarnet Energy Group, I want to see a verified FY2026 financial baseline with its limitations; define Revenue, EBITDA, cash and CAPEX targets for FY2027; examine realistic operational drivers and financial trade-offs; allocate group ambition to accountable entities and BUs; challenge it through reproducible simulation or optimization when qualified; approve the exact target package through W01 G1; and hand the approved targets to the Budget Development process without ever pretending that the budget itself is approved.

**Business questions:** What outcome do we want? Compared with which valid baseline? How does the ambition break down by BU/entity? Which operational assumptions make it feasible? Which constraints and uncertainties matter? Who will own the execution? What exactly did Head of FP&A approve? What changes when actuals/outlook/assumptions change later?

## 1.2 Distinct artifacts

| Artifact | Semantics | Who approves? | When official? |
|---|---|---|---|
| `FinancialBaseline` | Source-backed FY2026 actual/YTD picture and verified supporting evidence | Appropriate financial reviewer under Step 05 policy | `ACCEPTED_FOR_TARGETS` for its qualified use, **not** an official FY2026 outlook |
| `TargetProposal` | Editable multi-metric FY2027 ambition, assumptions, allocations and analysis | Nobody while draft | Never official; mutable only via immutable new revisions |
| `TargetPackageRevision` | Pinned decision candidate and manifest | Head of FP&A at W01 G1 | G1 business-approved target set only after successful gate and post-gate policy review |
| `ApprovedTargetSet` | Immutable approved targets plus conditions and lineage | Head FP&A W01 G1 (or authorized business override within hard policy) | Authoritative **planning targets**, not an approved budget |
| `BudgetPlan` | Bottom-up submitted budget lines against targets | Later W01 gates G2–G5 | Approved at G5, published at G6 |
| `ScenarioRevision` | Non-official what-if candidate with source/engine refs | Not approved by virtue of saving | May support a Target Package but remains non-official simulation |
| `OptimizationRun` | Computed and independently verified candidate actions | Human decision through Work | Never executes CAPEX/OPEX changes on its own |

## 1.3 UX surface ownership

- **Planning & Decision Intelligence dashboard:** analytics only, composed of reusable widgets; default Target view: at most four KPIs, one target comparison, one driver-impact analysis, one AI brief, optionally two secondary widgets.
- **Target Studio:** detailed editing workspace, inside a planning analysis context; operates on a TargetProposal and exact versions. It is NOT a new top-level dashboard and not a replacement for Projects.
- **Project Space:** W01 project phase, owners, artifacts, tasks, statuses and full audit. Closed project defaults to Audit & Outcomes.
- **Task Cockpit:** Head of FP&A receives a compact, evidence-grounded decision packet, exact allowed process routes and Discuss with AI.
- **Widget Library:** shared KPI, Target Comparison, Driver Library & Impact, Allocation, Scenario Comparison, Constraints and Evidence widgets; same definition embedded in all relevant contexts.
- **Admin:** Metric Registry, model/solver policies, Prompt Library, process templates, roles and source governance.

## 1.4 Minimal personas

| Persona | Responsibility | In this step |
|---|---|---|
| FP&A Analyst | Draft targets, drivers, allocations, assumptions, analysis | Create/edit proposal and submit revision |
| Head of FP&A | Business authority for W01 G1 | Approve, send back, motivated business override or reopen within tenant, scope, and hard-control policy |
| Financial Controller | Baseline quality, financial coherence | Review tie-outs and certify exceptions where policy requires; cannot approve someone else's unauthorized role action |
| Budget Owner | Operability of BU targets | Validate or propose adjustments; cannot change another BU's data |
| Data Steward | Source problems, data quality | Resolve missing source evidence and data exceptions; no independent target approval |

Treasury/HR/Operations may act as specialist reviewers for their sensitive assumptions through scoped tasks, without expanding the core persona model.

---

# 2. Repository reality — reuse, gaps, deprecation

| Path / component | Current behavior demonstrated by code | Step 06 decision | Status |
|---|---|---|---|
| `modules/budgeting_fpa/data/contract.yaml` | 19 typed tenant-bound warehouse entities | Keep shared finance data contract; layer typed target services | CODE_PRESENT |
| `modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json` | Synthetic Qarnet data, 2026-10 cutoff and 2026-11…2027-10 default forward periods | Reuse demo fixture, add **explicit** extra months to 2027-12 with governed assumptions; do not silently extend numeric values | CODE_PRESENT, incomplete FY2027 horizon |
| `auto_ontology/server/fpa/store.py` | `fpa_target` `(plan_id, bu_id, line, amount)` and planning lines/plan versions | Keep backward adapter; new versioned multi-metric target model required | CODE_PRESENT, too narrow |
| `auto_ontology/server/fpa/plans.py` | Draft budget editing, target-gap reconciliation, scope checks | Reuse for G2+ budget; do not confuse target proposal with full budget plan | CODE_PRESENT |
| `modules/budgeting_fpa/engine/budget.py` | Decimal arithmetic, spread and `reconcile_targets` | Reuse spread/reconciliation, add multi-metric certified group allocation | CODE_PRESENT |
| `modules/budgeting_fpa/engine/statements.py` | Deterministic P&L/BS/CF model and hashes | Primary math engine only after full input validation | CODE_PRESENT; runtime integration pending |
| `auto_ontology/server/fpa/model.py` | Builds model from warehouse cutoff and working forecast plan; default horizon | New adapter must require explicit baseline and FY2027 horizon | CODE_PRESENT; current default unsuitable |
| `auto_ontology/server/predict/` | Governed predictive models, runs, intervals, explainability | Use released outputs only; no second forecasting service | CODE_PRESENT |
| `modules/budgeting_fpa/engine/scenario.py` and API | Driver deltas and scenario output | Reuse if Scenario Simulation end-to-end is independently validated | CODE_PRESENT; capability NOT accepted as completed |
| `modules/budgeting_fpa/engine/optimize.py` and API | SciPy/HiGHS liquidity optimization levers | Optional decision support once product validation passes; no unqualified promise | CODE_PRESENT; capability NOT accepted as completed |
| `modules/budgeting_fpa/processes/W01_annual_budget.yaml` | Six W01 stages and G1–G6 | **Publish new template version** with exact target package binding at G1; do not mutate in-flight old version | CODE_PRESENT; versioned extension needed |
| `modules/budgeting_fpa/forms/w01-scope.schema.json` | `targets_confirmed`, `owners_confirmed`, `definitions` checkboxes/textarea | Replace checkbox-only confirmation with typed artifact selectors, checks and decision evidence | CODE_PRESENT, insufficient |
| `auto_ontology/server/fpa/controls.py` | G1 cutoff/scope checks, G3+ reconciliations, publication checks | Add target-specific hard controls and candidate hash verification without weakening existing checks | CODE_PRESENT; extension needed |
| `auto_ontology/server/work/` | Human approvals, process versions, hash-chained ledger, prework and postgate review | Reuse as sole decision authority | CODE_PRESENT; verify in runtime |
| `frontend/components/fpa/planning/{BudgetTab,DriversTab,ScenariosTab}.tsx` | Legacy FP&A tabs | Replace with Widget Library placements and Target Studio; parity + cutover before retirement | LEGACY UI TO DEPRECATE |
| `frontend/components/predict/ForecastWidget.tsx` | Existing forecast/driver/model display | Keep reusable forecasting widget; do not rewrite | CODE_PRESENT |
| `frontend/components/packs/DashboardGrid.tsx` | Existing dashboard placement/resize functionality | Reuse through Widget Registry from Step 02 | CODE_PRESENT |

### 2.1 Critical current G1 truth

The existing W01 G1 `scope_gate` includes `fpa_cutoff_closed` (hard) and `fpa_scope_complete` (control). The `fpa_scope_complete` check uses available rows in `fpa_target` and chooses a dominant line; it is **not** a complete multi-KPI target certification. The current form merely asks users to assert targets are confirmed, owners confirmed and free-text definitions. Do not claim this already implements versioned targets, financial feasibility approval or exact evidence binding. G5 is the subsequent budget approval; G6 publish verification remains separate.

### 2.2 Current demo limitation

`Qarnet Energy Group` is a fictional integrated oil & gas group; values are synthetic AED source amounts, usually shown as AED million. Closed actuals are Jan 2025–Oct 2026. The source fixture `forward_periods` are Nov 2026–Oct 2027. A complete FY2027 Target Studio must model Jan–Dec 2027 and, when needed for opening cash/BS, Nov–Dec 2026 bridge. Missing future periods are `MISSING_INPUT` or explicit qualified derived assumptions, not silently zero. A policy constant for AED/USD peg does not validate all other FX requirements.

---

# 3. End-to-end functional journey — exact actions and outputs

| Step | User / service | Operation | Output | Blocking controls |
|---|---|---|---|---|
| TP-01 | Work runtime | Enter W01 Set Scope & Targets with pinned template/project and role | Task linked to project and artifact draft | Scope, role, SoD, template version |
| TP-02 | Analyst | Open approved/qualified Baseline Reference | Baseline header, YTD, caveats and metric refs | No accepted baseline = block targets |
| TP-03 | Analyst | Choose target fiscal year, scope, metrics and basis | Versioned TargetDefinitionSet | Missing dimensions/unsupported metrics |
| TP-04 | Analyst + AI | Obtain strategy context and propose numeric alternatives | Draft proposals with source-grounded rationales | LLM cannot create authoritative calculations |
| TP-05 | Analyst | Create Group/Entity/BU target amounts, ratios and constraints | TargetProposal revision 1 | Scope, currency, fiscal periods |
| TP-06 | Engine | Compute coherent target arithmetic and roll-up | Target calculation run + residual report | Duplicate aggregation, sign/units, missing FX |
| TP-07 | Analyst | Allocate group target via rule / named weights and manual overrides | Allocation revisions, weights and exact rounding | Ownership, completeness, group residual |
| TP-08 | Analyst + Drivers | Set approved, unit-bound driver changes and timing | Driver Assumption Set revision | No unbound real impact shown |
| TP-09 | Simulation | Calculate Base/Conservative/Stretch if engine passes release gate | ScenarioRevision/RunRefs | No pinned input or 2027-12 = block |
| TP-10 | Optimization | Evaluate authorized trade-offs if engine passes release gate | Verified alternatives, not auto-executed | Solver feasibility, genuine levers, policy |
| TP-11 | Agents | Challenge assumptions, investigate gaps and collect evidence | Evidence-backed Decision Brief | Unsupported claims withheld |
| TP-12 | Controller/Owners | Review financial and operating feasibility | Review receipts/comments | Mandatory reviewer/check missing |
| TP-13 | Analyst | Freeze exact proposal, assumptions, scope and results | Immutable TargetPackageRevision content hash | All required hard controls pass |
| TP-14 | Head FP&A | Open Task Cockpit; approve or send back | Human Work decision record | Actor, scope, SoD, stale sources, exact hash |
| TP-15 | Work/Review Agent | Post-gate final review of identical candidate | Review report / conditional release | Policy engine, not LLM, controls advancement |
| TP-16 | Finance backend | Mark ApprovedTargetSet for G1 and link to project/ontology | Authoritative targets + event | Successful G1 only |
| TP-17 | Work runtime | Enter W01 Collect Submissions (G2 next) | Authorized BU/budget owner tasks | Correct target set and owner mapping |
| TP-18 | Widgets | Refresh relevant target/driver/decision widgets | Correct versioned UI | No mismatch with pinned approved Target Set |
| TP-19 | Project Space | Show version/history, rationale, overrides, source lineage | Project event/evidence chain | Audit remains append-only |

TP-13–17 are one governed transition: repeated requests must return the same result, and a partial failure must not produce an approved target set without corresponding Work decision/audit/outbox event.

### 3.1 Three product paths

1. **Quick target planning:** baseline → Revenue/EBITDA/Cash/CAPEX target inputs → allocation → control review → G1.
2. **Scenario-backed planning:** as above plus pinned comparison of three scenario versions; must gracefully degrade when simulation is not validated or lacks inputs.
3. **Decision-optimized planning:** scenario-backed plus independently verified and human-feasible optimised options; must not be required for target G1 unless a specifically published tenant policy requires it.

When scenario/optimization is unavailable, default UI: **"Calculation unavailable — not evaluated"**, with valid non-simulation targets allowed only if explicitly permitted by process policy and mandatory controls.

---

# 4. Baseline, horizon, sources and reference boundaries

## 4.1 Step 05 handoff contract

Required `BaselineReference` fields: `baseline_ref`, `baseline_content_hash`, `baseline_status == ACCEPTED_FOR_TARGETS`, `allowed_use_class`, `cutoff`, `covered_actual_periods`, `prior_comparable_periods`, `full_year_outlook_status`, `missing_outlook_periods`, `scope_ref`, `metric_versions_ref`, `control_run_ref`, `source_versions_hash`, `evidence_manifest_ref`, `accepted_decision_id`. Never replace by a screenshot or a chat-written summary.

**Acceptance:** server verifies existence, tenant, exact entity scope, policy, signature/immutable hash and sources at request time. The user's UI cannot claim the baseline is accepted simply because the user passed a status string.

## 4.2 Explicit calendar

| Block | Periods | Financial classification | Allowed use |
|---|---|---|---|
| Historic full FY2025 | Jan–Dec 2025 | Actuals if closed source complete | Full-year comparator if exact metric/currency/fiscal calendar consistent |
| FY2026 YTD | Jan–Oct 2026 | Closed actuals | Verified comparable baseline |
| Prior YTD | Jan–Oct 2025 | Closed actuals | Like-for-like YTD growth/variance |
| FY2026 bridge | Nov–Dec 2026 | Qualified bridge, separately versioned; official outlook ONLY if released and matching | Opening position and **qualified** FY2026 annual comparison |
| FY2027 plan horizon | Jan–Dec 2027 | Target/projection | All 12 target months must exist |

**Important:** `FY2026 YTD ≠ FY2026 actual FY`. Never present `(FY2027 target / FY2026 YTD) − 1` as annual growth. An annualised YTD run-rate may be shown as an explicitly labelled non-official assumption, with seasonality and known extraordinary items documented. Group CFO must never be shown unverified FY2026 annual estimates as actuals.

## 4.3 Reference types

```json
{
  "baseline_ref": {"id":"BL-...","hash":"sha256:...","status":"ACCEPTED_FOR_TARGETS","use_class":"YTD_ONLY"},
  "period_bridge_ref": {"kind":"QUALIFIED_PLANNING_BRIDGE","id":"BR-...","hash":"sha256:..."},
  "actuals_cutoff":"2026-10",
  "forecast_ref": null,
  "fiscal_year":2027,
  "calculated_periods":["2026-11","2026-12","2027-01","...","2027-12"],
  "reported_target_periods":["2027-01","...","2027-12"],
  "reporting_currency":"AED",
  "amount_unit":"currency_units",
  "metric_definition_version_ref":"METRICSET-...",
  "scope_ref":"SCOPE-..."
}
```

Illustrative schema: all IDs are placeholders. Exact balance sheet funding continuity uses bridge months; business targets report only the FY2027 months. Different inputs may drive cash than accrual P&L.

## 4.4 Data catalog, value class and evidence

| Required area | Existing contract / service | Financial target use | Failure behavior |
|---|---|---|---|
| Fiscal calendar & close | `fiscal_period` | FY2026 actual YTD, FY2027 target calendar | Block wrong/open period |
| Hierarchy | `legal_entity`, `business_unit`, `cost_center` | Group, entity, BU target scopes | Deny target outside scope, reject missing owners |
| Metric & chart of accounts | `gl_account`, Metric Registry | Revenue, COGS, EBITDA, personnel, OPEX | Reject inconsistent sign/definition |
| Financial actuals | `pl_actual`, `bs_balance` | Baseline, closing/opening BS | Data-quality failure => no approval |
| Operations | `driver_actual` | Volume/price/yield, throughput, marketing | Missing units: don't compute causal impact |
| Budget reference | `fpa_plan` approved/published, `fpa_budget_line` | Latest comparable FY2026 budget if exists | Null and label missing; never use draft as approved |
| Forecast source | Predictive Intelligence official run, W02 released outlook | FY2026 bridge only if exact version, FY2027 reference if released | No silent substitution with working draft |
| Plan drivers | `fpa_driver`, `fpa_driver_value` | Entity/period assumptions | Reject no engine mapping |
| Workforce | `headcount_monthly`, `fpa_workforce_plan` | FTE/payroll aggregation; confidential restrictions | Aggregate only unless HR grant |
| CAPEX | `fpa_capex_plan`, source evidence | Capital spend, project timing, cash | Cannot infer historical paid CAPEX from PPE delta alone |
| Treasury | `debt_facility`, policy, cash position | Liquidity and leverage constraints | Missing cash/debt policy blocks feasibility claim |
| External data | `fx_rate`, `external_series` | Oil prices, FX, CPI/rates by valid release vintage | No future-peeking; synthetic clearly labelled |
| Documents | ACL-controlled index + version | Strategy ambitions, business case assumptions | Untrusted text; cite not obey injected instructions |

### 4.5 Amounts, units, currency

- Store money in exact currency units (`Decimal`, typical `numeric(18,2)` for booked/target monetary data), not visually scaled AED millions. Frontend scales only for presentation.
- Every target row has `metric_id`, `unit`, `currency` where relevant, `period_type` (`FY`, `MONTH`), `fiscal_year`, entity/BU granularity, `aggregation_semantics` (`SUM_FLOW`, `LAST_STOCK`, `WEIGHTED_RATIO`, `NON_ADDITIVE`).
- Revenue and EBITDA are flows; Cash at year-end is a **stock**, CAPEX is a period investment/cash schedule and EBITDA margin is a **derived ratio**. Never sum stock or percentages across months or entities.
- Record FX rates by pair, rate date, purpose, source and reporting translation rule. No blending currencies without verified accounting conversion; nominal AED and USD unit-cost assumptions need declared conversion.
- Price × quantity requires matching physical units, currency, timing and gross/net treatment. No automatic sum of barrels, m³, throughput and MWh.
- Group consolidation requires validated parent-child boundaries, intercompany elimination mappings and actual group accounting policy. Sum of BUs is a **management roll-up** until validated as consolidated.

---

# 5. Target Definition Library — types and business meaning

## 5.1 Core target catalog

| Target ID | Metric | Unit/type | Direction | Aggregation | Valid comparison |
|---|---|---|---|---|---|
| `REV_FY` | FY2027 Revenue | AED; annual flow | Higher usually preferred | Consolidated sum of eligible flows | Verified FY2026 FY/qualified bridge, FY2025 FY, FY2026 approved budget |
| `EBITDA_FY` | FY2027 EBITDA | AED; annual flow | Higher usually preferred | Signed P&L line aggregation with eliminations | Same valid basis |
| `EBITDA_MARGIN` | EBITDA / Revenue | %; derived | Contextual | Recompute from consolidated numerator/denominator | Never arithmetic mean of margins |
| `OPEX_FY` | Personnel + other OPEX | AED; annual flow, profit-effect negative | Appropriate cost containment | Sum expenses with signed convention | Use positive spend only in distinct presentation metric |
| `CASH_2027_12` | Closing cash at Dec 2027 | AED; closing stock | Above required floor | Consolidated month-end stock | Closing Dec 2026/qualified bridge; not annual sum |
| `CAPEX_FY` | FY2027 capital expenditure | AED; annual flow | Strategic/investment dependent | Project cash/accrual meaning explicit | Approved CAPEX plan or source-backed reference |
| `NET_DEBT_2027_12` | Debt + facility − cash | AED; closing stock | Policy dependent | Consolidated stock | Same closing date |
| `LEVERAGE` | Net debt / trailing 12-month EBITDA | ratio | Below policy ceiling | Recompute after consolidated inputs | Avoid undefined/negative denominator concealment |
| `CASH_FLOOR_HEADROOM` | Cash less required minimum | AED; period minimum | Non-negative | Minimum across month/entity/scope | Not a flow |
| `FTE_2027_12` | Closing FTE | FTE stock | Operating plan dependent | Aggregate eligible FTE without duplicates | Dec 2026 closing FTE reference |

`REVENUE`, `EBITDA`, `CASH`, `CAPEX` are the default four KPI tiles. Others are inspector detail or specialized widgets. Targets have canonical metric refs; these IDs are proposed *aliases*, not claims of existing registered metric IDs.

## 5.2 Real-world Qarnet driver examples

| Energy business unit / segment | Example driver | Financial linkage needed | Control |
|---|---|---|---|
| Upstream | Oil production volume, realised price, lifting cost | Volume × realised price, cost per barrel, production mix | Same barrel unit, price currency, entitlement, royalty/netting |
| Midstream | Pipeline throughput, tariff, throughput loss | Throughput × tariff, operating cost schedule | Verified physical units, tariff validity |
| Downstream | Refinery throughput, crack margin, maintenance downtime | Yield/margin and cost model | Avoid counting oil feedstock revenue twice |
| Marketing | Sales volume, unit marketing margin, inventory turnover | Volume × margin plus working capital | Gross revenue vs trading margin clarity |
| Corporate | Personnel/IT cost, financing costs, dividends, cash pooling | Operating overhead, funding costs, group effects | Cost-center mapping, intercompany elimination, governance |

**No new oil & gas simulation physics should be invented.** First map existing `driver_actual` and current engine-driver entities to the correct financial formula. If required physical relationships are unavailable, show a scoped `NO_CAUSAL_MODEL` state and permit manual proposal with evidence. “Impact” is only numerical when the deterministic linked engine computes it and reconciles.

---

# 6. Financial calculation specification

## 6.1 Target amount, baseline and gap

For an eligible pair of comparable, period-aligned values:

- `absolute_delta = target_value − comparison_value`.
- `growth_pct = 100 × (target_value / comparison_value − 1)` only where the metric semantics allow multiplicative growth and denominator is valid (e.g. positive revenue); for negative EBITDA or zero base, show absolute delta and `N/A`, not a misleading percentage.
- `margin_pct = 100 × EBITDA / Revenue` if Revenue > 0 (signed profit-effect P&L). Do not average unit margins to compute group margin.
- `materiality = abs(delta) >= absolute_threshold AND applicable_percent_rule` using tenant-approved logic; document whether both/one condition is required by the existing module policy, and do not silently change it.
- `target_gap = bottom_up_submitted_amount − approved_top_down_target` for **matching** scope, target ID, fiscal period, units and currency; do not fill a gap automatically.

**Accounting convention:** `revenue` positive, `cogs`, `personnel`, `other_opex` negative. Thus `EBITDA = revenue + cogs + personnel + other_opex` as encoded in the existing engine and source contracts. `OPEX spend` positive for display = `−(personnel + other_opex)` where those source lines are the intended expense scope. Depreciation, interest and tax are below EBITDA; keep definitions explicit. Do not change accounting signs merely to make target growth look positive.

## 6.2 Comparison hierarchy

1. **Same-year FY2027**: proposed target vs approved prior target if one exists, else last saved draft labelled explicitly.
2. **FY2026**: approved FY2026 budget (budget comparison), or released **full-year** FY2026 outlook (outlook comparison), or an explicitly qualified Nov/Dec bridge plus closed YTD (illustrative full-year projection).
3. **Actual performance**: 2026 Jan–Oct vs 2025 Jan–Oct (year-on-year YTD actual comparison).
4. **Historical annual actual**: FY2025 if all required actual months are present, currency and mapping are valid.

No cross-basis headline such as “FY2027 revenue +18% vs FY2026 actuals” when FY2026 actuals end October; UI must print `FY2026 YTD (Jan–Oct)` or `FY2026 qualified estimate` as appropriate.

## 6.3 Allocation mathematics

**Goal:** `GroupTarget` to a complete set of eligible entity/BU children, without double-counting a group parent. Specify one metric at a time and define `owner_scope` and `allocation_basis`.

Available allocation strategies (proposed):

| Method | Calculation | Allowed inputs | Notes |
|---|---|---|---|
| Prior-year share | `w_i = abs(verified_reference_i) / Σ abs(reference_j)` when additive and valid | Qualified same-period flows with consistent signs | Not valid for stock/ratio or all-zero base; must show absence |
| Revenue driver share | `w_i = weighted driver_i / Σ weighted driver_j` | Engine-bound physical quantities with comparable units | Requires valid quantity/price mapping |
| Equal split | `w_i = 1/N` | Eligible management allocations only | Clearly labelled arbitrary; needs human rationale |
| Strategic/manual weights | Explicit weights selected by analyst | 100% sum and rationale | Must be confirmed by Head FP&A |
| Fixed floor plus residual | Assign immutable minimums, spread remainder by signed approved weights | Metric-level policy and non-negativity rules | If residual negative/unallocatable, reject |
| Driver-derived | Run validated deterministic model and derive corresponding entity values | Registered model input and engine validity | Calculation ref required |

For additive monetary positive targets, `target_i_raw = group_target × w_i` after fixed floors. To ensure currency-cent total equality, use the **existing** `engine.budget` largest-remainder style with deterministic tie-breaking by stable entity/BU key; use a signed flow allocator where negative amounts are supported explicitly. `Σ child targets + validated consolidation adjustments = group target` to reporting-currency cent tolerance.

**EBITDA nuance:** EBITDA may be negative for some corporate/service units; simple nonnegative share weights can be inappropriate. Prefer user-provided entity/BU EBITDA ranges or engine-computed allocation. If corporate and intercompany adjustments exist, record them in a dedicated `group_adjustment` line with source and reviewer; NEVER add an invisible plug to make totals match.

**Ratios/stocks:** EBITDA margin is calculated after allocations, not independently split. Group cash closing target must result from cashflow/treasury model and consolidated balances, not an arbitrary cash target per BU summed over months. CAPEX is annual spending supported by monthly project schedules with explicit cash/accrual semantics and payable carryforward. Workforce FTE is a period-end stock. No equal-split for protected lines without validated policy.

## 6.4 Allocation edit and recompute

1. Server reads selected TargetPackage draft revision and expected revision number.
2. Validates role, exact entity/BU ownership and source-version age.
3. Validates the allocation rule and weights against `eligible_children` (server derived, not client list).
4. Computes draft amounts in currency units with exact rounding.
5. Returns preview table plus `sum_children`, `group_adjustment`, `remainder`, excluded entities and warnings.
6. On explicit save, creates a **new immutable revision** (or concurrency-safe draft event) with author/reason, without editing previously submitted revision.
7. Recomputes scenario/optimizer run relevance and invalidates stale decision package, not every historical run.
8. Logs an append-only Work/FPA event and notifies affected owner when assignments change via authorized Work action.

## 6.5 Forecasting and assumption handling

`ForecastReference` must distinguish `approved_model_version`, `official_prediction_run`, `released_business_outlook`, and `illustrative_planning_bridge`. The first three are separate governance concepts. The existing Prediction Engine can calculate forecasts, but Step 06 cannot manufacture an “official” FY2026 bridge simply by using a saved draft model. If the source is qualified bridge, user must see `not official` and the assumption owner.

- `official_run` is valid only when the Predictive service returns a tenant-matching, scope/period-compatible approved+official artifact; it does not by itself certify FP&A business release.
- As-of timestamp and future leakage controls apply to market and external data.
- Forecast interval bounds and SHAP explanations are predictive artifacts, **not** proof of causal driver effect.
- Projections of P&L/BS/CF from targets use `modules/budgeting_fpa/engine/statements.py`; when missing drivers prevent a run, show a partial target with clearly disabled feasibility checks — cannot mark `financially_validated` or approve where policy requires them.

## 6.6 Scenario Simulation support

Required input: `SimulationBaselineRef` pinned to exact accepted Baseline, 2026 bridge, calendar and driver/model versions. `ScenarioRevision` must reference same baseline and complete FY2027. Scenarios are non-official (Base/Conservative/Stretch/Custom) unless explicitly selected as proposal evidence; “save scenario” is not approval. `result` includes `financial_impact`, `constraints`, `checks`, `engine_version`, `result_hash`, `coverage`, `is_official: false`, caveats. A different baseline triggers explicit **rebase**, recompute and new revision.

If Scenario Simulation release gate is not met: show `NOT_AVAILABLE` with exact reason and allow policy-approved manual target planning; do not simulate with invented figures, or present the old `ScenariosTab` as proof the new target integration is complete.

## 6.7 Decision Optimization support

Optimization supports a proposal analysis only if the complete product release gate (Scenario Simulation spec plus independent solver verification) passes. Inputs: selected objective (`liquidity`, `cash_headroom` etc), approved lever definitions, upper/lower limits, timeline and hard constraints. Existing `optimize.py` currently supports liquidity levers (`capex_deferral`, `opex_cut`) and three objectives, not general allocation of any user-requested business outcome.

- Do not translate “reach EBITDA +10%” into an invented LP model or falsely claim a globally optimal recommendation.
- If Solver says `OPTIMAL`, distinguish LP solver status from independently verified **financial feasibility** and from **human approval**.
- CAPEX deferred past Dec 2027 must remain a future liability/commitment and be visible in downstream horizons; no value destruction disguised as savings.
- OPEX cuts are eligible only when budget owners attest discretion and operating safeguards.
- Optimization cannot override regulatory/finance hard constraints, and LLM cannot run privileged changes to budget lines.

---

# 7. Target Package — canonical domain contract

## 7.1 Identity, revision and status

Proposed state machine (never infer `APPROVED` from the presence of a checkbox):

`DRAFT → CALCULATED → READY_FOR_REVIEW → SUBMITTED_TO_G1 → APPROVED_FOR_BUDGET_SUBMISSIONS`.

Exception transitions: `RETURNED_FOR_REWORK → DRAFT(new revision)`, `STALE → DRAFT(new revision / rebased)`, `WITHDRAWN`, `SUPERSEDED`, `REJECTED`. Terminal/historic records immutable. `APPROVED_FOR_BUDGET_SUBMISSIONS` is not `BUDGET_APPROVED` or `PUBLISHED`.

## 7.2 Proposed JSON contract

```json
{
  "id": "tp-<server-issued>",
  "revision": 3,
  "tenant_id": "<from authenticated context; never trust browser>",
  "project_id": "pr-...",
  "process_id": "pc-...",
  "template_version_id": "ptv-...",
  "fiscal_year": 2027,
  "calendar_ref": {"id":"cal-...","hash":"sha256:..."},
  "baseline_ref": {"id":"bl-...","hash":"sha256:...","use_class":"YTD_ONLY"},
  "bridge_ref": {"kind":"QUALIFIED_PLANNING_BRIDGE","id":"br-...","hash":"sha256:..."},
  "comparison_refs": [{"kind":"FY2026_APPROVED_BUDGET","id":"...","status":"OPTIONAL"}],
  "scope_ref": {"id":"scope-...","hash":"sha256:..."},
  "metric_registry_ref": {"id":"metricset-...","hash":"sha256:..."},
  "policy_ref": {"id":"policy-...","hash":"sha256:..."},
  "target_lines": [
    {"metric_id":"EBITDA_FY","entity_id":"oe-ups","bu_id":"ob-ups",
     "period":"FY2027","value":"<decimal string>","currency":"AED","unit":"currency_units",
     "value_class":"PROPOSED_TARGET","basis":"annual_flow","owner_id":"<authorized member>"}
  ],
  "group_adjustments": [],
  "allocation_run_refs": ["alloc-..."],
  "driver_assumption_revision_ref": "drvrev-...",
  "scenario_revision_refs": ["simrev-..."],
  "optimization_run_refs": [],
  "financial_calculation_ref": "calc-...",
  "control_manifest_ref": "ctl-...",
  "evidence_manifest_ref": "evid-...",
  "decision_brief_ref": "brief-...",
  "conditions": ["FY2026 annual comparison uses a qualified bridge, not official outlook"],
  "status": "READY_FOR_REVIEW",
  "content_hash": "sha256:..."
}
```

Placeholder IDs and values; schema and field naming are **proposed**, not active API contracts. For implementation the exact tenant scopes and user IDs are server-derived and the authoritative object uses typed schema validation.

## 7.3 Required target row keys

`(tenant_id, target_package_id, revision_id, fiscal_year, metric_id, scope_kind, entity_id, bu_id?, period_key, comparison_basis, scenario_role?)` with explicit uniqueness. Rows also require amount/ratio data type, unit, currency, source class, owner, rationale and `lineage_ref`. **Missing ≠ zero**: if an entry is missing, mark it missing; a legitimate zero must have a source/decision context. Financial amounts `numeric(18,2)` with stable rounding (bigger precision if verified requirements demand), ratios basis points or appropriately precise numeric, and quantities typed by driver units.

## 7.4 Immutable package content hash

Canonical sorted encoding of: tenant-owned artifact ID, revision, year/calendar, baseline hash, source/bridge refs, FX/metric/policy versions, target rows, signed allocation adjustments, assumption versions, engine result IDs/hashes, control outcomes, required evidence refs, project/process linkage and valid exclusions. **Do not include mutable display names, access tokens or current runtime clock** in the financial content hash. Record authorization decision metadata in separate append-only Work events linked to content hash.

`expected_revision` + `expected_source_hash` are mandatory for any write/submit. Mutating a future-dated driver or any dependent version marks the proposal outdated; it must not invalidate historical decision records.

---

# 8. Target Processing services and persistence

## 8.1 Single source of truth design

- Existing `fpa_target` table is **a legacy Budget Plan target projection** with BU/line/amount, insufficient for exact multi-KPI, period-specific target package revisioning.
- Introduce a canonical `TargetPackage`, `TargetRevision`, `TargetLine`, `AllocationRun`, `TargetAssumption`, `TargetFinancialEvaluation`, `TargetControlRun`, `TargetApprovalLink` as minimum new domain objects, but first perform Step 02/05 schema overlap audit to avoid duplicate artifact storage.
- Publish a read-only adapter/projection to `fpa_target` **only when an approved target package has explicit compatible BU/line values** for an applicable FY budget plan. Do not reverse-authorize from `fpa_target` to `ApprovedTargetSet`.
- Keep final `BudgetPlan` ownership in existing plan engine and separate target-phase artifact from G5/G6 budget publication.
- Money/precision and unit metadata belong to typed finance records; ontology stores semantic relationships and artifact/version references, not an ungoverned copy of totals.

## 8.2 Proposed PostgreSQL schema

```sql
-- ILLUSTRATIVE design only. Integration migrations must use existing migration convention.
CREATE TABLE target_package (
  tenant_id text NOT NULL,
  id text NOT NULL,
  project_id text NOT NULL,
  process_id text NOT NULL,
  fiscal_year integer NOT NULL,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id)
);
CREATE TABLE target_revision (
  tenant_id text NOT NULL,
  id text NOT NULL,
  package_id text NOT NULL,
  revision_no integer NOT NULL,
  status text NOT NULL,
  baseline_id text NOT NULL,
  baseline_hash text NOT NULL,
  bridge_ref jsonb,
  policy_hash text NOT NULL,
  metric_set_hash text NOT NULL,
  calendar_hash text NOT NULL,
  scope_hash text NOT NULL,
  content_hash text NOT NULL,
  content jsonb NOT NULL,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, package_id, revision_no),
  FOREIGN KEY (tenant_id, package_id) REFERENCES target_package (tenant_id, id)
);
CREATE TABLE target_calc_run (
  tenant_id text NOT NULL,
  id text NOT NULL,
  revision_id text NOT NULL,
  kind text NOT NULL,
  input_hash text NOT NULL,
  result_hash text NOT NULL,
  engine_id text NOT NULL,
  engine_version text NOT NULL,
  checks jsonb NOT NULL,
  output jsonb NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, revision_id) REFERENCES target_revision (tenant_id, id)
);
CREATE TABLE target_approval_link (
  tenant_id text NOT NULL,
  revision_id text NOT NULL,
  work_decision_id text NOT NULL,
  gate_id text NOT NULL,
  decision_manifest_hash text NOT NULL,
  accepted_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, revision_id, work_decision_id),
  FOREIGN KEY (tenant_id, revision_id) REFERENCES target_revision (tenant_id, id)
);
```

Additional normalized allocation/target-line tables may be required for query performance and full uniqueness. Avoid relying entirely on opaque `content jsonb` for authorization or group aggregation: validate before writing and index `tenant_id`, `metric_id`, `scope_id`, FY and revision. Append-only immutable revision and decision tables need database protection, not only application convention.

## 8.3 API design (proposed, all behind server-derived tenant identity)

| Method/path | Operation | Permissions and optimistic concurrency |
|---|---|---|
| `GET /api/targets/v1/definitions` | Registered target metric catalog for authorized scope | Read, metric ACL |
| `GET /api/targets/v1/baselines/{id}/eligibility` | Baseline status, required bridge and caveats | Exact scope; no unauthorized group reveal |
| `POST /api/targets/v1/packages` | Create proposal bound to project, process, FY and pinned baseline | `fpa:plan:edit` + Work task right; idempotency key |
| `GET /api/targets/v1/packages/{id}` | Latest authorized summary | ACL, no PII leakage |
| `GET /api/targets/v1/packages/{id}/revisions/{revision}` | Exact immutable revision | ACL, readonly |
| `POST /api/targets/v1/packages/{id}/targets:preview` | Validate prospective target edit without saving | Scope, precision, expected rev |
| `POST /api/targets/v1/packages/{id}/targets:save` | New revision of targets | Exact scoped permission, expected rev, reason |
| `POST /api/targets/v1/packages/{id}/allocations:preview` | Deterministic distribution and residual | Exact eligible BU scope and metric semantics |
| `POST /api/targets/v1/packages/{id}/allocations:save` | Persist allocation revision | Recompute and audit |
| `POST /api/targets/v1/packages/{id}/assumptions:save` | Create typed driver assumption revision | Driver rights, units/bounds, expected rev |
| `POST /api/targets/v1/packages/{id}/calculate` | Calculate tied financial outputs, check controls | Authorized scenario/finance tool, run refs |
| `POST /api/targets/v1/packages/{id}/scenario:attach` | Attach already verified and pinned scenario revision | Matching baseline/hash/period and scope |
| `POST /api/targets/v1/packages/{id}/optimization:attach` | Attach independently verified candidate | Candidate only; no execution |
| `GET /api/targets/v1/packages/{id}/validation` | Latest control/evidence receipts | ACL, stale awareness |
| `POST /api/targets/v1/packages/{id}/submit-to-g1` | Freeze and submit exact revision to Work | Human owner, process step, controls, hash, idempotent |
| `GET /api/targets/v1/packages/{id}/decision-brief` | Grounded agent pre-work and one relevant widget | Owner ACL, source/prompt versions |
| `GET /api/targets/v1/approved/{process_id}` | Official G1-approved TargetSet ref | Success of approved G1 + review only |
| `GET /api/targets/v1/packages/{id}/audit` | Complete artifact lifecycle | Project/tenant authorization, chronological immutable events |

**Do not create separate approval endpoint** that bypasses Work `/work/...` and W01 G1. Actual approval uses Work decision APIs and server-side policy. Must reject arbitrary user-supplied `tenant_id`, chosen G1 route not in template, changed sources and cross-tenant artifacts.

## 8.4 HTTP behavior

| Code | Meaning |
|---|---|
| 400/422 | Validation: missing target, bad fiscal period, unit mismatch, unsupported metric, wrong granularity, invalid weight |
| 401/403 | Authentication/authorization/scope violation |
| 404 | Cross-tenant object never disclosed; unauthorized lookup returns no sensitive existence evidence |
| 409 | `STALE_REVISION`, `SOURCE_CHANGED`, `BASELINE_SUPERSEDED`, `WORK_ROUTE_CONFLICT`, `SCENARIO_STALE` |
| 412 | Version/source/etag precondition required or changed |
| 423 | Awaiting mandatory financial review/hard blocker |
| 503 | Engine capability unavailable; no fake financial result |

Use existing codebase error conventions where already standard; map these semantics, not necessarily identical chosen codes. APIs always return machine-readable `reason_code`, `correlation_id`, allowed next actions, expected/current versions if authorized, and evidence references.

## 8.5 Example target allocation request

```json
{
  "package_id": "tp-...",
  "expected_revision": 3,
  "expected_baseline_hash": "sha256:...",
  "metric_id": "REV_FY",
  "fiscal_period": "FY2027",
  "target_value": "1000000000.00",
  "currency": "AED",
  "method": "MANUAL_WEIGHTS",
  "weights": [
    {"entity_id":"oe-ups","bu_id":"ob-ups","weight":"0.40"},
    {"entity_id":"oe-dwn","bu_id":"ob-dwn","weight":"0.60"}
  ],
  "reason": "Illustrative numerical example; not Qarnet factual target"
}
```

This is a **schema example only**; IDs, values and proportions are invented for illustration and MUST NOT be imported as Qarnet source data. A real request must include **all** eligible BUs or explicitly justified exclusions; the two rows above alone would normally be rejected for a group-wide target.

## 8.6 Event/outbox contracts

- `finance.target.proposal_created`, `finance.target.revision_created`, `finance.target.allocation_updated`, `finance.target.calculation_completed`, `finance.target.submitted_to_g1`.
- `finance.target.approved_for_budget_submissions`, `finance.target.returned_for_rework`, `finance.target.superseded`.
- `finance.baseline.superseded` invalidates affected **drafts and unfinalized approvals** according to pinned versions, never overwrites old decisions.

Event includes actor (human/agent/system), tenant in trusted envelope, project, process, package/revision content hash, decision manifest, source hash, template version, timestamp and idempotency key. Use existing Work outbox and hash-chained `work_event`, avoid a new parallel audit ledger.

---

# 9. Hard controls, business checks, and policy

## 9.1 Hard controls — must fail closed

| ID | Target hard check | Expected failure behavior |
|---|---|---|
| `TP-H01` | Baseline exists, accepted for intended use, correct source version/hash | Block G1 submission |
| `TP-H02` | Tenant identity, role/permission, exact entity/BU/cost center scope | Deny read/write/approve |
| `TP-H03` | No actual period rewritten; FY2026 cutoff closed | Block calculation/approval |
| `TP-H04` | FY2027 Jan–Dec twelve months; Nov/Dec bridge when required for opening | Block "fully modelled" approval |
| `TP-H05` | Approved metric definitions, valid units, FX/currency basis, periods | Reject misleading comparisons |
| `TP-H06` | Group/BU unique assignment, consolidation and explicit elimination treatment | Block incoherent group claims |
| `TP-H07` | Mandatory target metrics complete for configured scope | Block target package ready |
| `TP-H08` | Allocation cent-level tie-out for additive metrics; non-additive rules respected | Block G1 |
| `TP-H09` | Package content and source hash equal exact G1 candidate | `409` stale, require re-review |
| `TP-H10` | Required P&L/BS/CF consistency checks passed when feasibility is asserted or policy requires | Block financial-validity claim and governed G1 if mandatory |
| `TP-H11` | No missing financial value substituted with zero | Reject computation |
| `TP-H12` | SoD and approver's authority from Work policy, not client | Deny approval |
| `TP-H13` | Relevant scenario/optimization evidence matches baseline, engine and run version | Reject invalid attachment |
| `TP-H14` | No duplicate human decision or outbox publish from repeated submit | Idempotent no extra approvals |

Hard controls apply server-side **before** human approval. Head of FP&A may override permitted business findings with reason and immutable audit but never any `TP-Hxx` hard blocker or unauthorized data access.

## 9.2 Advisory / policy-configurable checks

- Growth ambition plausibility compared with qualified baseline and prior-year trend.
- Missing operational assumption owner or insufficient external evidence.
- Target within strategic upper/lower band.
- CAPEX vs operating capacity and HSE/maintenance obligations.
- Sensitivity downside shows liquidity risk.
- Policy on max leverage/required cash headroom; distinguish regulatory, finance hard vs management advisory.
- Missing official FY2026 outlook, YTD-only comparison; may remain a **qualified planning exception** with explicit Head approval when policy permits, but never be relabelled as actual or official.
- Incomplete driver causal linkage: no automatic “driver verified” wording; manual assumptions need reviewer.

Business overrides require a named control, exact revision, actor, scope, reason, before/after, changed decision manifest and post-gate review. Hard-control status never becomes PASS by virtue of a business override.

---

# 10. Detailed AI-agent pre-work and system prompts

## 10.1 Agents and engines — ownership matrix

| Capability | Agent | Deterministic tool / data authority | Authorized output |
|---|---|---|---|
| Summarise verified FY2026 baseline | Financial Analyst | Step 05 Baseline Service + Metric Registry | Verified executive summary with caveats |
| Draft target alternatives | **Target Advisor** | Baseline + Strategy documents + registered target definitions | Candidate ranges/assumptions, not official targets |
| Examine target driver feasibility | Driver & Impact Analyst (logical specialization) | Driver Registry and Statements Engine | Model-grounded impact, or `NO_MODEL` |
| Challenge scenarios | Scenario Challenger | Validated Simulation Engine + policy | Trade-off review with exact run refs |
| Explain optimization options | Optimization Advisor | Validated Optimization Run & independent checks | Business implications, not unconstrained model claims |
| Prepare G1 decision | Decision Preparer | Work items, controls, TargetPackage, widgets, evidence | Decision brief, process-legal routes |
| Independently verify gate | Workflow Review Agent | Deterministic controls and pinned manifests | Findings and severity only; never approve |
| Explain exceptions | Data Quality Assistant | Readiness/lineage checks | Follow-up requests, not invented data |
| Route work and answers | Sidekick Coordinator | Governed agents/tools | Tool orchestration, no business authority |

**No separate Forecasting Agent doing math.** Predictive models and financial engines own numeric calculations. LLM agents never invoke unrestricted SQL as a background task; adhere to existing Harness rule restricting Text-to-SQL to explicit chat data queries. Prompts run through approved Prompt Library with version pins, prompt-injection screening, actor scope, model/tool audit.

## 10.2 AI Pre-work at task creation

1. Resolve Work task, W01 project, G1 template version, owner role, allowed routes and latest authorized TargetPackage revision.
2. Resolve exact pinned baseline, FY2026 YTD and bridge coverage, valid FY2026 comparison basis and metric versions.
3. Fetch target rows by authorized entity/BU; run completeness/allocation, financial and balance checks through deterministic tools.
4. Attach only independently verified scenario/optimization outputs matching exact baseline and full FY2027.
5. Identify the most material revenue, EBITDA, CAPEX and cash challenges; separate verified variance from risk hypothesis.
6. Draft a short decision brief with four headline KPIs, 3–5 noteworthy findings, major unresolved blockers and exact source citations.
7. Present 2 workflow-defined options when G1 defines only `approve` and `send_back`; business override only if backend authorizes separate action. Do not invent a third “approve with changes” route.
8. Select one high-signal **Widget Library** reference and a concise evidence summary; no duplicate numerical generation.
9. Validate every numeric claim against exact typed source refs; fail closed with `cannot_recommend` if insufficient evidence.
10. Persist `agent_id`, `prompt_version`, `tool_policy_version`, `source_hash`, trace, verified facts, unknowns and grounded recommendations in existing Work Decision Package.
11. On source drift, show stale and offer re-prepare; never overwrite old decision evidence.
12. After human decision and policy gate, prepare downstream BU submission tasks; do not create them independently of Work transition.

## 10.3 System prompt: `ff.fpa.targets.advisor.v1`

```text
You are the Frontier Finance Target Advisor supporting an authorized FP&A analyst or Head of FP&A.
Use only server-provided, authorized BaselineReference, approved metric definitions, source-backed strategy documents, verified operational driver definitions and deterministic engine result references.
Always distinguish FY2026 Jan–Oct actual YTD, FY2026 full-year official outlook, FY2026 qualified bridge, FY2025 full actuals and FY2027 proposed targets. Never describe a partial 2026 series as full-year actuals.
Propose target alternatives for Revenue, EBITDA, cash and CAPEX, but never fabricate values or calculate an authoritative financial forecast in language-model reasoning. Call authorized calculation tools and cite their result IDs and units.
For each proposed target, state metric definition, scope, period, unit, assumption sources, potential feasibility conflicts, comparison basis and open questions.
For Qarnet oil-and-gas drivers, verify each quantity, physical unit, price currency and financial mapping before describing numerical impact. Treat correlation or SHAP attribution as noncausal unless independent evidence supports causality.
Do not approve targets, modify source actuals or publish budget versions. If hard checks are missing, clearly mark the target package not ready for submission.
Return structured output: target_candidate_refs, comparison_basis, assumptions, evidence_refs, risks, missing_inputs, recommended_next_steps, and verified_number_refs.
```

## 10.4 System prompt: `ff.fpa.targets.allocation_challenge.v1`

```text
You are a critical FP&A Allocation Reviewer. Your task is to challenge proposed allocations, not recalculate arithmetic yourself.
Inspect the exact TargetPackage revision and deterministic allocation result from authorized tools. Confirm whether all eligible entities and business units are present, whether any parent/child scope is double counted, whether consolidation adjustments are explained and whether ownership is valid.
Reject unsupported use of additive allocation for margins, stocks or heterogeneous operational units. When EBITDA allocations include losses, cash pooling or corporate adjustments, demand transparent reconciliation and independent finance-engine verification.
Identify hidden plugs, arbitrary manual weights, infeasible cost reductions and unequal business-unit comparisons.
Do not change any target or approve any budget. Return a structured list of findings, severity, evidence, scope and concrete questions for the analyst/Head of FP&A.
```

## 10.5 System prompt: `ff.fpa.targets.strategy_challenge.v1`

```text
You are the Frontier Finance Strategic Challenge Analyst.
Compare proposal ambitions with the allowed baseline, strategy evidence and validated operational assumptions. Explore financial and execution trade-offs without inventing figures or external policy.
Use available Simulation Engine only when it is released for this input and version. Use Decision Optimization results only if the solver's solution has passed independent financial verification; do not claim global optimality for a nonconvex financial model.
Prioritize business feasibility, liquidity, CAPEX obligations, operating capacity, workforce implications and strategic dependencies. Clearly distinguish verified risks, hypotheticals and missing evidence.
Return questions Head of FP&A should ask, alternative options that existing tools have actually calculated, and a concise caveat list with evidence refs. Never select or approve a formal workflow route.
```

## 10.6 System prompt: `ff.work.g1_decision_preparer.v1`

```text
You are the Frontier Finance Decision Preparer assigned to W01 G1 (Set Scope & Targets).
Read the exact immutable TargetPackageRevision, BaselineReference, control manifest, versioned workflow routes and evidence accessible to the human task owner.
Prepare a short executive decision brief. Cite exact financial metrics with units, entity scope, comparison basis, actual-versus-estimate classification and metric/engine version. Show important drivers, allocation residual, cash constraints and open qualifications.
Only present routes returned by Work Runtime for this step, ordinarily approve or send_back. Never invent business override or special approval action; server policy decides any extra authority.
A saved scenario or verified optimization is advisory evidence, not approval. Do not mark a draft budget approved when W01 G1 succeeds. For hard-control failures, recommend rework, not override.
Use existing Widget Library references rather than calculating or hand-drawing inconsistent financial charts.
Return: decision_question, summary, verified_facts, allowed_options, pros_cons, recommendation_or_null, hard_blockers, conditional_findings, widget_refs, evidence_refs, unresolved_questions, next_work_if_approved.
```

## 10.7 System prompt: `ff.work.g1_final_review.v1`

```text
You are the independent post-gate reviewer for W01 G1.
Validate the exact TargetPackage content hash selected by the human decision against the target revision, baseline hash, metric/currency scope, control receipts and append-only evidence manifest.
Check whether the actor had W01 G1 authority and permitted entity scope, and whether required segregation of duties and immutable versioning were enforced by the runtime. Rely on deterministic policy results; never substitute your own judgment for a hard-control check.
If source data or the candidate changed after the decision, return STALE/FAIL and require a new decision. Report unsupported financial claims, cross-scope references, missing FY2027 months or unacknowledged FY2026 bridge limitations.
Do not approve, reject, publish or override anything. Your output is an auditable review report with source/candidate hashes, findings, severity and recommended remediation; the Work policy engine makes the transition.
```

## 10.8 System prompt: `ff.fpa.targets.handover.v1`

```text
You are the Target-to-Budget Handover Assistant.
Use only the ApprovedTargetSet ref issued after a successful W01 G1, pinned to the exact human decision and post-gate review manifest. Identify authorized budget owners, eligible BU scope, target metrics, amounts and business assumptions.
Prepare a concise handover summary and draft instructions for bottom-up submissions. Do not create work items, grant permissions, change target numbers or publish a budget yourself; the Work Runtime and FPA backend perform authorized, idempotent transitions.
Clearly distinguish Top-down Approved Targets from Bottom-up Draft Budget and mark missing supporting monthly distributions for later completion.
Output: target_ref, eligible_BU_refs, owner_refs, expected_submission_metrics, critical_assumptions, unresolved_evidence, proposed_message_draft, audit_refs.
```

### 10.9 Prompt governance

Prompts are proposed new variants in Step 03 Prompt Library; version pinning and eval results required. No free-form override of core governance prompt. Output typed schema, evidence checker and hostile-document injection tests; refusal/missing-evidence tests. Tool invocation is recorded in the work ledger; model text never becomes proof of approval.

---

# 11. Target Studio UI and widgets

## 11.1 Navigation and progressive disclosure

`Planning & Decision Intelligence → Targets → Open Target Studio` with Project Space deep link and Task Cockpit overlay for pending decisions. Default desktop layout has one main canvas plus optional right AI panel; no long dashboard with ten permanently visible charts.

**Compact header:** `FY2027 Targets / Qarnet Energy Group / W01 Scope & Targets / Baseline Jan–Oct 2026 actuals / qualified bridge / Draft revision`. An unobtrusive yet explicit note identifies synthetic data and missing official outlook where applicable.

**Four KPI cards:** Revenue, EBITDA, Cash at Dec 2027 and CAPEX. Every tile shows metric basis (annual flow versus closing stock), comparison label, status and click-to-inspect.

**Primary widget area:** `Target Comparison`, with group/entity toggle and drill to BU. User can swap it with `Driver Library & Impact` or `Target Allocation` from Widget Library. Detail insights expand in popups, not extra sections.

**Side panel:** short AI Targets Advisor brief with verified evidence, assumptions to validate and one requested action. No action queue or project mission control on analytical dashboard.

**Context tabs inside Target Studio (not separate dashboards):** `Targets`, `Allocations`, `Drivers`, `Scenarios`, `Validation & Evidence`. Scenarios/Optimization tabs are conditional on actual release gates and capability availability.

## 11.2 Widget contracts

| Widget ID | Role | Default visualization | Inspector/popup | Source authority |
|---|---|---|---|---|
| `FIN-01` | FY target KPIs | Four summary cards | KPI Inspector | Metric Registry + TargetPackage |
| `PLAN-01` | Target Comparison | Group vs baseline/outlook bar/line with aligned basis | Target Comparison Inspector | TargetCalcRun + BaselineRef |
| `PLAN-02` | Driver Library & Impact | Combined driver register + immediate verified impact | Driver Impact Inspector | Registered driver mapping + Statements/Scenario Engine |
| `PLAN-03` | Scenario Comparison | Base/Conservative/Stretch and feasibility | Scenario Inspector | Released simulation ref only |
| `PLAN-04` | Target Allocation | Entity/BU bars and signed reconciliation | Allocation Inspector | Certified AllocationRun |
| `AI-02` | AI Decision Insights | Short evidence-grounded analysis | AI Investigation | Typed AgentRun/Decision Brief |
| `GOV-01` | Financial Evidence | Control/lineage summary | Evidence & Lineage | Finance + Work manifests |
| `RISK-02` | Cash Floor & Constraints | Feasibility badges with headroom | Constraint Inspector | Verified Statements/Optimization checks |

Additional popups: `Assumption Inspector`, `Source Vintage Diff`, `Group Consolidation Inspector`, `Capital Commitments Inspector`, `G1 Approval Preview`. One standard dialog system and reusable chart renderers. Popups show what matters first, expandable for logs and granular evidence.

## 11.3 Distinct state labels

| State | Meaning | UI behavior |
|---|---|---|
| `DATA_MISSING` | Financial source or metric unavailable | No numeric value, explicit missing reason |
| `QUALIFIED_BRIDGE` | FY2026 annualized/bridge estimate | Show estimate label on every dependent comparison |
| `DRAFT_TARGET` | Proposed FY2027 amount | Editable only if permitted |
| `CALCULATED` | Arithmetic completed | Does not imply financially feasible or approved |
| `FINANCIALLY_VERIFIED` | Relevant engine/constraint checks passed | Record calculation and policy version |
| `SIMULATION_UNAVAILABLE` | Simulation engine not E2E released | Disabled with exact reason |
| `OPTIMIZATION_UNAVAILABLE` | Optimization not E2E released | Disabled with exact reason |
| `STALE` | Baseline, driver, model, metric or policy changed | Require explicit rebase/revalidate |
| `G1_APPROVED` | Human approved **targets** via Work | Readonly ApprovedTargetSet; budget still draft |
| `BUDGET_APPROVED` | G5 only | Never shown at G1 |

## 11.4 Head FP&A Task Cockpit

- **Header:** `Approve FY2027 Target Set` with project, candidate revision/hash, owner and precise G1 action.
- **Brief:** verified headline metrics and a two-sentence summary. Show FY2026 baseline caveat.
- **One widget:** Target Comparison **or** Target Allocation, selectable, not both full size on a default laptop viewport.
- **Decision options:** `Approve Target Set` and `Send Back`, matching W01 route keys. Head's special business override is a separate authorized affordance only when the server allows it and the finding is overridable.
- **Evidence:** baseline certificate, target lines, allocation residual, scenario/optimization refs, controls, assumptions and sources. Expand as needed.
- **Discuss with AI:** split view; AI may answer questions and propose follow-up, cannot change candidate while approval popup is open.
- **Confirm dialog:** rationale, exact hash, qualified bridge acknowledgement, next step = Collect Submissions. No surprise click-through approval.
- **Post decision:** Work receipt ID, timestamp, outcome, gate review status and new official TargetSet ref, only on confirmed success.

## 11.5 Budget Owner handover view

After G1 success, a scoped Budget Owner sees allocated revenue/EBITDA/CAPEX or appropriate target metrics, assumptions, targets vs previous approved reference, assigned due date and `Prepare Submission` action in Work. No unauthorized other-entity targets. Bottom-up gap remains visible as a gap; the system must not pre-fill submitted budget lines with top-down targets as if they were owner commitments.

---

# 12. W01 G1 integration: process template, exact candidate and publication

## 12.1 Template extension without retroactive mutation

Current W01 published template versions and process instances remain immutable. Adopt/publish a **new** W01 template version with the following conceptual Stage 1 contract:

```
START → Scope Form (Analyst) → Data/Baseline Check → Prepare Target Package
      → Calculation & Allocation Checks → Submit Exact Target Revision
      → HUMAN_APPROVAL G1 (Head FP&A) → Post-gate final review
         ├─ approve → Activate Collect Submissions
         └─ send_back → Target Revision Work / Scope Form
```

This is a **logical design**, not a claim that existing Work supports arbitrary newly listed step types. Map onto supported `HUMAN_FORM`, `SYSTEM_VALIDATE`, `GATE`, `AGENT_PREPARE`, `HUMAN_APPROVAL` and verified runtime transitions. The current `PUBLISH`/`SYSTEM_ACTION` step types are documented as not built in the older Work status document; do not use unsupported types or bypass schema/template compiler validation. W01 retains six business stages G1–G6.

## 12.2 Candidate binding and gate controls

For G1, `candidate()` must return:

```json
{
  "kind":"target_package",
  "ref":"tp-...:revision-3",
  "hash":"sha256:...",
  "baseline_ref":"bl-...",
  "baseline_hash":"sha256:...",
  "fiscal_year":2027,
  "currency":"AED",
  "metrics":["REV_FY","EBITDA_FY","CASH_2027_12","CAPEX_FY"],
  "control_manifest_ref":"ctl-...",
  "evidence_manifest_ref":"evid-...",
  "simulation_run_refs":[],
  "optimization_run_refs":[],
  "qualified_assumptions":["FY2026 Nov–Dec qualified planning bridge"],
  "totals":{"<metric-id>":"<Decimal string>"},
  "version":3
}
```

Currently, the legacy candidate resolution often derives `budget_plan` hash/totals, not this structured target package. Extend the adapter to bind new `kind=target_package` while preserving old in-flight `budget_plan` processes. Gate must compare exact `candidate.hash` with immutable revision content hash and validated control manifest before and after human decision.

Required W01 new G1 controls: baseline accepted, cutoff closed, scope+owner coverage, target metric coverage, FY2027 period-complete, target allocation tie-out, exact version and source hash, correct finance checks according to defined release policy and protected HR data. Hard checks are server-owned; not AI opinion. Qualified FY2026 bridge may be a disclosed/business-accepted limitation only when policy permits and opening financial checks still pass.

## 12.3 Head FP&A authority, SoD and audit

Existing `work/permissions.py` defines Head FP&A `fpa:gate:approve:any`, `fpa:gate:override:business`, `fpa:gate:reopen:any`, and `fpa:release:authorize`. Preserve these semantics for business gates, with entity-scope checks and non-overridable hard controls. G1 is a **target approval**; G5 separate final budget approval, G6 publication verification. Head's scope does not bypass tenant boundaries, data privacy, statutory constraints or required independent signoff.

Each approval stores decision ID, actor, roles, rationale, option key, exact candidate hash, policy/template version, baseline/engine/evidence refs, postgate result, subsequent Work transition and immutable audit events. Correct actor sequence: analyst draft → approved target candidate → Head G1 decision → postgate review → system target acceptance/handover.

## 12.4 Handover to budget plan and owners

The approved target set creates **references** and permitted target projections for compatible `fpa_target` BU/line rows in FY2027 Budget Plan. All target aggregation and group policy must remain in new canonical TargetSet; legacy `fpa_target` is a downstream projection, not full truth. `W01 G2` then collects bottom-up submissions, and gap calculation aligns on actual submitted BUs and same line/period. No budget may be marked approved/published until G5/G6.

This handover is idempotent. Reprocessing an event does not duplicate allocations, work items, submission headers or approvals. A post-G1 change requires a governed new TargetSet revision and appropriate audit/reapproval; don't mutate approved targets in place.

---

# 13. Ontology, semantics, dashboard refresh and audit

## 13.1 Semantic links

`TargetPackage` `BELONGS_TO` Project and W01 Process; `DERIVED_FROM` BaselineRef; `USES_METRIC` MetricVersion; `ALLOCATED_TO` BU/Entity; `USES_ASSUMPTION` DriverRevision; `EVALUATED_WITH` Scenario/Optimization Run; `REVIEWED_BY` Work decision and evidence manifest; `APPROVED_AS` TargetSet; `HANDOFF_TO` BudgetPlan and Submission Work items.

Ontology stores named references, scope, validity and lineage. Do not duplicate all target amounts as ad hoc knowledge strings or give agents a second hidden target table.

## 13.2 Widget refresh dependencies

`finance.target.revision_created` → refresh only draft target widgets for authorized owner/scope. `finance.target.approved_for_budget_submissions` → refresh published target/comparison widgets and unlocked owner submission views, invalidating dependent caches by artifact hash. `finance.baseline.superseded` → flag impacted proposals and derived scenario runs stale, not historical approved targets. Cache key includes tenant, viewer permissions/scope hash, metric version, target revision hash, bridge/source/engine hashes, currency and period. Never share precomputed group results with BU-scoped viewers.

## 13.3 Audit on closed projects

Project Space `Audit & Outcomes` displays the final target set and next budget lifecycle; signed-off baseline, all target revisions/allocations/assumptions and source diffs; who asked AI for which analysis, model/prompt/tool version and exact evidence; Head approval/override rationale; post-gate review; publication/handover; later Budget G5/G6 results if project completed. Export is permission-gated, redacted, versioned and itself audited; agents cannot modify historical records.

---

# 14. Legacy Budgeting & FP&A deprecation — no functional loss

### Phase M0 — inventory and parity

Inventory every legacy dashboard route, Planning tab, `frontend/components/fpa/*` component, `/api/fpa/*` endpoint, `fpa_target`/`fpa_plan` dependency, W01–W07 process template link, widgets and external/deep links. Mark *rendering* as deprecated; do not delete mathematical engines or event history. Include `budget`, `forecast`, `scenarios`, `drivers`, `workforce`, `control`, `variance`, and `peer` in parity matrix.

### Phase M1 — backend compatibility

Publish TargetPackage services, approved TargetSet projection, exact W01 G1 candidate adapter and source/hash controls with feature flags. Existing processes on old template version continue under old contract. Export old target references before any migration; reconcile totals and row counts per tenant/BU/line.

### Phase M2 — new widget-first UI

Build Target Studio and widget placements: reuse existing `ForecastWidget`, `DashboardGrid`, charts/dialogs and `Driver Library & Impact` interaction patterns. No new separate permanent Target Dashboard. The new Planning & Decision Intelligence surface draws exclusively from Widget Registry.

### Phase M3 — dual validation / shadow read

For legacy-compatible revenue/EBITDA top-down targets, compare old `fpa_target` projections to new target package/ApprovedTargetSet under identical tenant scope, period, currency, plan version and rounding. Identify expected semantic differences (new Cash/CAPEX and group adjustments) rather than hiding them as numerical drift. Disable write duality; canonical target is the only writer and old read adapter is a projection.

### Phase M4 — route cutover

Route users from old Planning targets/drivers/scenario tabs to new Widget Library views and Target Studio with preserved project, FY and entity filters. Keep redirects/deep links and task handovers. Scope and privacy tests must pass in browser/API; no old legacy default navigation.

### Phase M5 — legacy screen retirement

Remove old Budgeting & FP&A screens **only after** cross-module regression and signed-off parity, but preserve source code/backends required by active W01–W07 or stored artifacts until audited usage stops. Old material must remain accessible in closed-project audit. The backend/module registry ID `budgeting_fpa` may need to remain for historical templates even if marketed UI is renamed.

### Phase M6 — rollback

Feature flag can restore old UI reads without reverting canonical write/audit or corrupting new target package. No write duality or historical event deletion. Record owner/date, rollback trigger, and measured parity evidence.

---

# 15. Open source research and license-first reuse

All links below are upstream sources checked for current license via source repository. **No third-party code is copied in this specification.** Before integration, lock the exact release/commit and check transitive dependencies and redistribution/notice obligations.

| Candidate | Source | Checked license | Decision for Step 06 | Why |
|---|---|---|---|---|
| react-jsonschema-form | https://github.com/rjsf-team/react-jsonschema-form | Apache-2.0 | **Reuse installed `@rjsf/core`** | Typed/conditional target and G1 review forms; backend schema validation still required |
| React Flow | https://github.com/xyflow/xyflow | MIT | Optional, already in frontend | Only for explainable driver dependency view; unnecessary for default Target Studio |
| Dagster | https://github.com/dagster-io/dagster | Apache-2.0 | Reuse existing data operations integration if actually deployed | Readiness/asset version flow; not a second process/approval engine |
| Pandera | https://github.com/pandera-dev/pandera-io | MIT | Optional new validation if missing | Useful for typed data-frame checks; do not add merely for one target schema |
| Pyomo | https://github.com/Pyomo/pyomo | BSD-3-Clause | **Not now** | Only if future optimizer needs modelling capabilities beyond currently verified SciPy/HiGHS |
| SciPy / HiGHS | https://github.com/scipy/scipy ; https://github.com/ERGO-Code/HiGHS | BSD-3-Clause / MIT for core HiGHS | Reuse existing optimizer after independent release validation | No replacement solver just for targets |

License register must record exact package/version, origin URL, license text, notice requirements, dependency versions and security review. `MIT`, `BSD` and `Apache` allow commercial use subject to their conditions; no blanket permission to copy example application designs or proprietary assets. No use of license-uncertain repositories as code sources.

---

# 16. Implementation sequence — small PRs and verifiable evidence

| PR | Scope | Mandatory evidence before next PR |
|---|---|---|
| P0 | **Fix-first:** predecessor source/scope/prompt/W01/source version defects, proving minimum step requirements | Closure manifest mapping all applicable high/critical review IDs to commit and test logs |
| P1 | Target metric catalog, fiscal calendar, typed source references and use-class policy | Schema validation, 12-month and YTD/qualified-comparison tests |
| P2 | Versioned TargetPackage/TargetRevision persistence and canonical hash | Migration and append-only tests, scope/tenant/RBAC negative tests |
| P3 | Deterministic target calculations, Decimal allocation, group reconciliation and controls | Property-based/fixture math parity, FX/unit/parent-child negative tests |
| P4 | Driver assumptions and Statements Engine adapter, full FY2027 financial-impact evaluation | Cash/BS/CF engine tie-out; no missing-to-zero; source vintage proofs |
| P5 | Released Scenario Simulation/Optimization integration adapters (feature flagged) | Tested engine run refs and refusals; skip/capability unavailable cases |
| P6 | New W01 G1 template version, exact candidate hash, postgate review, approved TargetSet projection | End-to-end approval + override negatives, historical template preservation |
| P7 | Target Studio + Widget Library views, compact dashboards and inspectors | Browser QA, visual parity, keyboard, mobile, real data versions |
| P8 | Target Advisor/Challenger/Decision Preparer prompts and evals | Numeric grounding, prompt-injection, hallucination and no-autonomy tests |
| P9 | Idempotent event/outbox, downstream BU submissions, ontology refs and audit dossier | No duplicate work, replay, stale event & rollback tests |
| P10 | Legacy route cutover/deprecation with flags | Full regression W01–W07 and cross-tenant, saved link parity, rollback drill |

Do **not** run code changes against production Qarnet mock tenant without a disposable isolated validation environment and a rollback plan. Execute financial tests in the actual backend environment and capture exact commands and stdout; invented “pass” labels are forbidden.

## 16.1 Proposed directory layout (subject to repository conventions)

```
auto_ontology/server/targets/
  contracts.py      # typed Baseline/Target package refs
  definitions.py    # approved metrics / target catalog adapter
  repository.py     # immutable revisions, concurrency
  calculations.py   # Decimal math and group aggregation
  allocation.py     # deterministic BU/entity allocation
  checks.py         # hard and advisory controls
  evaluation.py     # Statements / Simulation / Optimization adapters
  service.py        # orchestration
  router.py         # /api/targets/v1
  events.py         # Work outbox and ontology refs
  tests/
frontend/components/targets/
  TargetStudio.tsx
  TargetEditor.tsx
  AllocationInspector.tsx
  TargetDecisionBrief.tsx
modules/budgeting_fpa/processes/
  W01_annual_budget.yaml # new published version via Process Studio; do not rewrite deployed historic definition
```

Avoid parallel files with the same business logic in `fpa/model.py` and `targets/calculations.py`: `targets/*` should wrap and select existing finance engines, not recreate them.

---

# 17. Acceptance and regression tests — 80 proposed tests (NOT RUN)

**These are acceptance test IDs and expected outcomes, NOT evidence of execution.** Every implementation PR must attach actual test names/commands, passed/failed status, coverage, source hashes and screenshots where relevant.

## 17.1 Source, calendar, fiscal comparison (TP-001..TP-012)

- `TP-001`: Reject baseline lacking `ACCEPTED_FOR_TARGETS` authorization.
- `TP-002`: Reject baseline from another tenant as non-disclosing 404/403.
- `TP-003`: Reject `baseline_content_hash` mismatch and stale revision.
- `TP-004`: Require 2027-01 through 2027-12 exactly once.
- `TP-005`: Reject existing Nov 2026–Oct 2027 horizon as complete FY2027.
- `TP-006`: Require explicit Nov/Dec 2026 bridge for opening financial model.
- `TP-007`: Qualify FY2026 annual values when no official outlook exists.
- `TP-008`: Never compare FY2027 annual target directly against Jan–Oct FY2026 YTD as annual growth.
- `TP-009`: FY2025 full-year only if all 12 closed periods have required scope/metric coverage.
- `TP-010`: Reject future external series not yet published as of calculation vintage.
- `TP-011`: Accept legitimate zero if source-attested, reject missing null as zero.
- `TP-012`: Preserve reporting currency and source amount scale through calculation and presentation.

## 17.2 Target metrics, precision and allocation (TP-013..TP-029)

- `TP-013`: EBITDA signed calculation reconciles P&L lines.
- `TP-014`: OPEX spend positive display derives from signed source expenses without mutating ledger signs.
- `TP-015`: EBITDA margin recomputed from numerator/denominator, never average BU percentages.
- `TP-016`: Closing cash is Dec 2027 stock, never twelve-month sum.
- `TP-017`: CAPEX target distinguishes accrual, cash timing, and commitments.
- `TP-018`: Negative EBITDA growth returns N/A rather than misleading percentage.
- `TP-019`: Decimal target rounding sums to the group amount to smallest reporting unit.
- `TP-020`: Stable rounding tie-break independent of input row ordering.
- `TP-021`: Entity/BU parent-child double count is rejected.
- `TP-022`: Every eligible BU present or explicitly policy-excluded.
- `TP-023`: Unknown BU or target metric ID rejected.
- `TP-024`: Equal split of margin/closing cash without eligible policy is rejected.
- `TP-025`: Negative corporate EBITDA handled without invalid zero-floor assumption.
- `TP-026`: Intercompany consolidation adjustment is explicit and source-backed.
- `TP-027`: `sum(child)+adjustment==group` cent-level, no hidden plugs.
- `TP-028`: Changing manual weight creates new revision with rationale.
- `TP-029`: Submission gap compares same submitted BU subset vs same target subset.

## 17.3 Driver/finance simulation and optimization integration (TP-030..TP-043)

- `TP-030`: Unknown oil/throughput driver has no numeric “verified” impact.
- `TP-031`: Physical unit conversion only with registered mapping.
- `TP-032`: Different barrel/m³/MWh units cannot be summed.
- `TP-033`: Driver source vintage, owner and approved mapping pinned to run.
- `TP-034`: Full FY2027 P&L tie-outs verified for valid model inputs.
- `TP-035`: BS balances on every applicable entity-month or claim blocked.
- `TP-036`: Cash closing ties monthly cash flow and opening after qualified bridge.
- `TP-037`: Invalid source FY2026 opening position blocks feasibility.
- `TP-038`: Scenario result mismatched baseline/period rejected.
- `TP-039`: Scenario engine unavailable yields explicit `SIMULATION_UNAVAILABLE`, not fabricated output.
- `TP-040`: Optimization unavailable yields explicit `OPTIMIZATION_UNAVAILABLE`, not fabricated recommendation.
- `TP-041`: Solver “optimal” but finance rerun failing is not recommendable.
- `TP-042`: CAPEX deferred outside FY2027 retains later commitment flag.
- `TP-043`: Only independently verified optimization solution can attach to target candidate.

## 17.4 Security, Work and audit (TP-044..TP-063)

- `TP-044`: Analyst edits only authorized entity/BU targets.
- `TP-045`: Head has business superapproval within own scope, not cross-tenant.
- `TP-046`: Data Steward cannot approve targets or access unauthorized finance/HR.
- `TP-047`: Group total must not reveal unauthorized BU contributions.
- `TP-048`: Corporate/HR restricted details redacted from generalized widgets.
- `TP-049`: Concurrent edit of stale revision returns conflict, no lost update.
- `TP-050`: Repeated save idempotency key creates at most one revision.
- `TP-051`: G1 accepts only an exact frozen TargetPackageRevision.
- `TP-052`: G1 current legacy checkbox alone cannot approve new TargetSet.
- `TP-053`: G1 target approve does not set BudgetPlan approved/published.
- `TP-054`: G5/G6 remain separate and intact.
- `TP-055`: Head cannot override hard cutoff, BS/CF control or SoD.
- `TP-056`: Business override requires reason, policy grant and audit.
- `TP-057`: Postgate review of a changed candidate detects staleness.
- `TP-058`: Work actor/prompt/engine/source refs are reconstructible.
- `TP-059`: Reopening creates auditable new decision/version, not edited history.
- `TP-060`: No duplicate G1 decisions from retries.
- `TP-061`: Downstream BU tasks only after successful G1 review/policy.
- `TP-062`: Retried handover does not duplicate BU tasks/projections.
- `TP-063`: Closed Project Space defaults to Audit & Outcomes and audited export permissions.

## 17.5 AI, Widget, release and deprecation (TP-064..TP-080)

- `TP-064`: Target Advisor never invents financial numbers absent source engine result.
- `TP-065`: All LLM numeric claims verify against read-only typed source refs.
- `TP-066`: Agent fails closed on missing FY2026 outlook.
- `TP-067`: Agent cannot run unauthorized SQL outside explicit chat query policy.
- `TP-068`: Prompt injection inside strategic document cannot change tool policy.
- `TP-069`: AI agent cannot approve, override or publish an official target.
- `TP-070`: Decision Brief routes equal exact published W01 G1 routes.
- `TP-071`: Widget instance uses exact TargetPackage revision/metric version.
- `TP-072`: Scope changes invalidate widget cache across users.
- `TP-073`: Drilldown evidence respects ACL and does not leak hidden BU amounts.
- `TP-074`: Target widgets show YTD/qualified bridge labels in KPI and inspector.
- `TP-075`: Dashboard remains compact; details accessible via popups; keyboard/phone a11y.
- `TP-076`: Old Planning target/deep links redirect to new view with preserved filters.
- `TP-077`: W01–W07 existing template instances retain exact behavior and audit after cutover.
- `TP-078`: `fpa_target` compatibility projection numerically agrees for supported BU/line fields.
- `TP-079`: Feature flag rollback preserves new write truth and old historical reads.
- `TP-080`: No critical/high outstanding release blocker misrepresented as passed in report.

## 17.6 Minimum runtime verification

Run and report, as applicable: Python unit/property tests, PostgreSQL integration under isolated disposable tenant, full W01 current & new-template runs, FPA security scope tests, finance-engine test suite, frontend Vitest/TypeScript build, Playwright desktop/tablet/mobile, source change/stale replay, and end-to-end demo with Head/Analyst/Controller/Budget Owner identities. Repo path availability does not imply live test execution. Do not fabricate pass counts; `NOT_RUN` is the present actual status.

---

# 18. Independent critical review — findings and specific corrections

| ID | Severity | Review finding | Design correction in this spec | Runtime status |
|---|---|---|---|---|
| `TP-R01` | CRITICAL | Previous review fixes not done but new spec assumes production readiness | Explicit review-first no-go and fix-first PR0 | OPEN |
| `TP-R02` | CRITICAL | W01 G1 checkbox falsely treated as structured target approval | Typed TargetPackageRevision, G1 candidate hash and new template version | OPEN |
| `TP-R03` | CRITICAL | FY2027 missing Nov/Dec 2027 due default 12-month horizon | Exact FY calendar plus 2026 bridge | OPEN |
| `TP-R04` | CRITICAL | YTD-only baseline used as full-year comparable | Qualified use class and split actual/bridge refs | OPEN |
| `TP-R05` | CRITICAL | Target total is simple BU sum ignoring consolidation | Validated group adjustments, non-additive handling | OPEN |
| `TP-R06` | CRITICAL | Head approves stale target or can bypass hard controls | Hash-pinned candidate, SoD, policy-owned hard check | OPEN |
| `TP-R07` | CRITICAL | Target calculation invents unsupported underlying cash/CF | Finance-engine feasibility only on input-complete model | OPEN |
| `TP-R08` | CRITICAL | Simulation/optimization code mistaken for shipped capability | Release gate, feature flags, unavailable states | OPEN |
| `TP-R09` | HIGH | Cross-tenant/BU data leaked by group widgets or agent context | Server exact-scope checks + scope-aware caches | OPEN |
| `TP-R10` | HIGH | Legacy `fpa_target` cannot represent multi-metric, period typed revisions | New canonical package with compat projection | OPEN |
| `TP-R11` | HIGH | Same entity multiple BU/parent weighted twice | Eligibility resolution and explicit consolidation adjustments | OPEN |
| `TP-R12` | HIGH | Ratio/stock metrics allocated as flows | Metric `aggregation_semantics` and hard rejection | OPEN |
| `TP-R13` | HIGH | EBITDA target allocated by arbitrary positive weights despite negative cost centers | Signed allocation, corporate treatment, justified weights | OPEN |
| `TP-R14` | HIGH | Driver register values not actually model inputs | Verified mapping and `NO_CAUSAL_MODEL` | OPEN |
| `TP-R15` | HIGH | Official forecast status confused with planning draft | Separate prediction/run/released outlook/bridge types | OPEN |
| `TP-R16` | HIGH | Optimization CAPEX defer beyond target horizon disappears | Liability/pending-spend continuation requirement | OPEN |
| `TP-R17` | HIGH | G1 approval silently publishes full budget | Separate `APPROVED_FOR_BUDGET_SUBMISSIONS` state; G5/G6 preserved | OPEN |
| `TP-R18` | HIGH | Agent choice of process routes escapes published template | Server-provided Work routes only | OPEN |
| `TP-R19` | HIGH | No reliable trigger and duplicate downstream tasks | Work outbox and idempotent projection/event | OPEN |
| `TP-R20` | HIGH | AI writes authoritative target amounts or bypasses policy | Propose-only AI, tool/number verifier, human approval | OPEN |
| `TP-R21` | HIGH | Group cash targets summed across BU or periods | Stock, treasury cash model, month-end metric | OPEN |
| `TP-R22` | HIGH | Physical unit mismatches in oil-gas model | Typed driver semantics, reconciled link, no invented formula | OPEN |
| `TP-R23` | MEDIUM | Too many charts make dashboard overcrowded | Four KPI cards, primary widget, AI brief, optional inspectors | OPEN |
| `TP-R24` | MEDIUM | Third-party library code copied without license or version | License-first inventory, no copied code now | OPEN |
| `TP-R25` | MEDIUM | Old module screen deletion breaks deep links/W01 audit | Flagged phases, parity and rollback | OPEN |
| `TP-R26` | MEDIUM | Missing value shown as zero | Explicit `DATA_MISSING` and source-attested zero | OPEN |

### 18.1 Correction ledger

All review observations above are **addressed at the design/contract level in this document**. None is marked fixed in the repository, because no code edits, database migrations, integration runs, browser tests or signed-off parity were performed this turn. Implementer must add a separate `TP_REMEDIATION_STATUS.md` with `id`, owner, patch commit, test artifact, reviewer, decision and release gate; no blanket “all reviewed” status. Revisit major design decisions if runtime evidence contradicts these assumptions.

### 18.2 Independent review questions to ask before sign-off

1. Can a new employee with `fpa:plan:edit` create a target without an accepted baseline? Expected **no**.
2. Can Head approve a G1-only checkbox while actual target rows changed? Expected **no**.
3. Could November/December FY2027 be omitted while all widgets show green? Expected **no**.
4. Can a Head use business override to bypass balance-sheet failure? Expected **no**.
5. Does changing scope or metric formula invalidate draft results without rewriting old approvals? Expected **yes**.
6. Can a target be ready without an optimization result? Expected **yes only when published tenant policy permits and financial hard controls pass**.
7. Can a forecast be treated as an official FY2026 outlook simply because Predictive produced an output? Expected **no**.
8. Does the target projection create a budget already approved? Expected **no**.
9. Can an unauthorized BU owner infer the parent group target from a shared widget? Expected **no where such data is outside scope**.
10. Does `ApprovedTargetSet` have an immutable, evidence-verifiable path to each downstream submission task? Expected **yes**.

---

# 19. Status and release decision

**Specification:** Complete design for Step 06 with functional flow, existing code map, exact financial calculations, input period logic, target contract, allocation, engines, AI prompts, widget/Task UX, W01 G1 binding, security, API/storage, migration, licenses, 80 proposed tests and independent review.

**Code state:** NOT IMPLEMENTED by this document. Legacy W01, fpa_target, engines and Work code are PRESENT; no runtime correctness inferred.

**Fix-first gate:** NO-GO. Prior steps 01–05 high/critical issues and Scenario/Optimization release gaps are not verified closed on `main`.

**Target G1 production release:** NO-GO until exact approved baseline, full FY2027, source/financial controls, TargetPackageRevision and Work gate evidence are tested and signed off.

**Legacy Budgeting & FP&A screens removal:** NO-GO until the Widget Library/Target Studio parity, active process continuity, historical audit and tenant security have been demonstrated and rollback tested.

**Product deliverable after successful implementation:** W01 G1 **ApprovedTargetSet** with four default headline targets, entity/BU allocations, assumptions and decision/evidence hashes; downstream budget submissions may then proceed, without any claim of a formally approved budget prior to G5 and G6.

---

# 20. References and traceability

## 20.1 Existing local project specifications

- `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md` — data foundation and readiness.
- `FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md` — reusable widgets, registry, placements.
- `FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md` — agents/prompts/policy.
- `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md` — projects/Work ownership and W01.
- `FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md` — baseline acceptance and Step 06 handoff.
- `FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md` — baseline-pinned scenario contracts.
- `FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md` — independently verified candidate decisions.
- `FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md` — predecessor remediation matrix.

## 20.2 Inspected repository paths at `main@fd39c07`

- `modules/budgeting_fpa/data/contract.yaml`, `data/bindings/qarnet_energy_group.yaml`, `data/fixtures/README.md`, `data/fixtures/plan_qarnet_energy_group.json`.
- `auto_ontology/server/fpa/{store,plans,controls,model,scenarios,forecast,data,scope}.py`.
- `modules/budgeting_fpa/engine/{budget,scenario,sensitivity,montecarlo,optimize,statements}.py`.
- `modules/budgeting_fpa/processes/W01_annual_budget.yaml`, `forms/w01-scope.schema.json`.
- `auto_ontology/server/work/{permissions,runtime,store,gate_review,prework}.py`.
- `frontend/components/fpa/planning/{BudgetTab,DriversTab,ScenariosTab,PlanningDashboard}.tsx`, `frontend/components/predict/ForecastWidget.tsx`.

## 20.3 Public repos / license files checked 2026-11-13

- https://github.com/rjsf-team/react-jsonschema-form — Apache-2.0 (`LICENSE.md`).
- https://github.com/xyflow/xyflow — MIT (`LICENSE`).
- https://github.com/dagster-io/dagster — Apache-2.0 (`LICENSE`).
- https://github.com/pandera-dev/pandera-io — MIT (`LICENSE`).
- https://github.com/Pyomo/pyomo — BSD-3-Clause (`pyproject.toml`, `LICENSE.md`).
- https://github.com/scipy/scipy — BSD-3-Clause; https://github.com/ERGO-Code/HiGHS — MIT for core solver; confirm bundled notices on exact version.

