# M7 — Metrics, Predictive Eligibility and Scenario Output Inventory
## Repository-grounded UX/engine contract · 22 Nov 2026

**Status:** Product inventory, NOT a claim that every metric has a trained, approved, deployed model, a bound three-statement driver or an approved financial outlook. Intended for M7 Dashboard, Predictive Workspace and Target Recommendations. Companion: [M7 product spec](M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md).

## 1. What was inspected

Current `main` source:
- `modules/budgeting_fpa/metrics.yaml` — 19 YAML metric IDs, including the cockpit-only `part: cockpit` definitions marked `status: draft`.
- `auto_ontology/server/metrics/registry.py` — approved versioning, module binding, tenant override, and status.
- `auto_ontology/server/simulation/service.py` — actual canonical simulation KPI list and analysis set; **10 service KPI keys**, selected from the same frozen financial engine run.
- `auto_ontology/server/simulation/drivers.py` — `BOUND/UNBOUND` and time-profile validation.
- `auto_ontology/server/fpa/cockpit/planner.py` and `router.py` — four legacy planner output lines and metric-specific drivers.
- `frontend/components/fpaCockpit/ScenarioPanel.tsx` — different legacy Group EBITDA-model-only UI with `NOT_CONNECTED` fields.
- `auto_ontology/server/predict/{engines,forecasts,governance,insights}.py` — per-spec models and published forecasts.
- `frontend/components/packs/MetricExplorer.tsx`, `frontend/components/predict/ForecastWidget.tsx`, `DriverImpact.tsx`.
- `auto_ontology/server/targets/definitions.py` — target IDs and aggregation rules.

**Legend:** `Registry` = metric definition exists; `Simulation` = a corresponding financial output exists in canonical simulation service; `Predictive` = possible *if independently specified, trained, approved and authorized*, never implied by having the registry entry; `Target` = the current target package has a settable target. `Draft` = metric marked draft in YAML. Some names have **different definitions and data contracts**: mapping requires explicit review.

## 2. Budgeting & FP&A metric registry (19 IDs)

| Metric ID | Family | Registry / catalog interpretation | Canonical sim output | Eligible forecasting path | Target? | Readiness note |
|---|---|---|---|---|---|---|
| `revenue` | P&L flow | Actual revenue | `revenue` | Reconciled simulation; separate approved ML if present | `REV_FY` | Candidate for headline metric |
| `cost_of_sales` | P&L flow | Posted COGS | `cogs` via mapping | Three-statement | No direct target | Sign must be normalized |
| `gross_profit` | Derived flow | Revenue less COGS | Derived from revenue/cogs | Deterministic formula | No | Do not train if formula output is intended |
| `personnel_cost` | P&L flow | Staff expense | `personnel` | Three-statement/workforce inputs | No direct target | Cost sign policy |
| `opex` | P&L flow | Personnel + other Opex | `personnel` + `other_opex` | Three-statement | `OPEX_FY` (optional) | Scope and categories differ from some cockpit "operating cost" definitions |
| `ebitda` | P&L flow | Posted EBITDA definition | `ebitda` | Three-statement or separately approved ML | `EBITDA_FY` | Headline |
| `ebitda_margin` | Derived ratio | EBITDA / Revenue | `ebitda_margin_pct` | Derived from consistent totals | `EBITDA_MARGIN` read-only derived | Never sum/average margins over entities |
| `depreciation` | P&L flow | D&A | `depreciation` | Three-statement | No | Engine sign policy |
| `ebit` | Derived P&L flow | EBITDA less D&A | Derived from `ebitda` and `depreciation` | Three-statement derivation | No | Map without duplicate definition |
| `net_profit` | P&L flow | Net income | `net_profit` | Three-statement | No current settable target | Headline optional |
| `cash` | Month-end stock | Balance-sheet cash | `closing_cash` via defined mapping | Three-statement stock | `CASH_YE` | FY cash is Dec position, **not sum of months** |
| `net_debt` | Month-end stock | Debt and cash snapshot | Engine debt / facility / cash derived | Reconciled derived metric | No direct target | Must document definitions incl. facility |
| `headcount` | Month-end stock | Aggregate closed FTE | Workforce lines in underlying engine, not exposed as canonical KPI by default | Predictor if governed or workforce engine | No | Scope/series binding required |
| `operating_cost` | Cockpit draft | Cockpit operating cost view | Mapping requires review | Legacy planner/three-statement where formula-compatible | No | `status: draft` |
| `g_and_a` | Cockpit draft | G&A | `other_opex` needs explicit mapping | Simulated if bound | No | `status: draft` |
| `capex` | Cockpit draft | Cockpit CapEx actuals | `capex` | Three-statement cash flow | `CAPEX_FY` | `status: draft`; general module contract and cockpit may differ |
| `payroll` | Cockpit draft | Payroll expense | Workforce/personnel requires mapping | Workforce and predictive only if governed | No | `status: draft` |
| `fte` | Cockpit draft | Cockpit FTE snapshot | Workforce output not standard service KPI | Workforce or approved prediction | No | `status: draft`; possible overlap with `headcount` |
| `brent_price` | Cockpit draft | Monthly average Brent USD/bbl | **NOT a canonical Three-Statement output or proven bound driver** | Separate model / external driver; legacy cockpit | No | `status: draft`; aggregation/units need verification |

### 2.1 Canonical Simulation Service KPI keys (10)

`revenue`, `ebitda`, `ebitda_margin_pct`, `net_profit`, `capex`, `cfo`, `closing_cash`, `debt`, `facility`, `min_closing_cash`.

`cfo`, `debt`, `facility` and `min_closing_cash` can be shown on M7 even though the general module registry has no exact one-to-one metric definition: they are **engine outputs**, whose display and semantics must be registered/mapped before the user can choose them as generic metrics.

**Free Cash Flow (FCF)** should be explicitly defined, e.g. `CFO – cash CapEx`, with signed cash-flow convention; it is **not** among the ten `KPI_DEFS` above. Treat FCF as a derived M7 metric requiring formula registration and reconciliation, not an already-proven existing selectable canonical KPI.

### 2.2 Legacy planner versus canonical Simulation Service

The cockpit planner exposes four `LINES`: **Net revenue, Operating costs, EBITDA and Operating cash flow**, with per-metric impact drivers (`Brent`, `Crack spread`, `Gas price`, `Upstream production`, `Cost inflation`, `Rig services index`, `Receivable days`). Its contract is a **separate, legacy formula/planning route**; do not advertise its Brent output as canonical `simulation/service.py` Three-Statement capability until both model inputs and reconcilement are proved.

The React `ScenarioPanel.tsx` is more limited: it uses a Group EBITDA driver-model `/api/fpa-cockpit/scenario` route, with fields marked `NOT_CONNECTED`. Its visual appearance must not be used as evidence that four lines or 19 registry metrics are predicted in that specific screen.

## 3. Selectable metric families for new M7 (proposed UX)

| UI group | User-friendly metric options | Calculation badge | Availability rule |
|---|---|---|---|
| **Financial performance** | Revenue; EBITDA; EBITDA margin; Net profit; Opex; Gross profit; EBIT | `SIMULATION` / `DERIVED` / `OFFICIAL_OUTLOOK` | Engine line and metric definition mapped to scope/period |
| **Liquidity & capital** | Operating cash flow; FCF; Closing cash; Lowest monthly cash; CapEx; Term debt; Facility drawn; Net debt | `SIMULATION` / `DERIVED` | Balance and cash-flow ties; FCF/Net debt have reviewed formulas |
| **Operating metrics** | Upstream production; throughput; lifting cost; workforce FTE; receivable days | `PREDICTIVE_FORECAST` / `ASSUMPTION` / `UNAVAILABLE` | Actual source and user permissions; model spec and status explicit |
| **Market & external** | Brent price; natural gas; crack spread; FX; inflation | `MODEL_FORECAST` / `DRIVER` | Source/licence/PIT availability; do not promise public API integration |
| **FY+1 target metrics** | Revenue; EBITDA; Opex; CapEx; Dec closing cash; derived margin | `TARGET_PROPOSAL` / `APPROVED_TARGET` | Target definitions and current G1 authority; not a released budget |

**Classification is per returned value, not per displayed KPI name**: Revenue may have an exploratory predictor series, approved predictor output, an official FP&A latest estimate, a deterministic simulation, and a draft FY+1 target. They are not interchangeable.

## 4. Multi-metric interactive behavior

1. Search or browse Metric Library (show metadata, eligibility and provenance).
2. Multi-select any eligible metrics; pin up to **4 headline tiles** on Overview. Keep any number of compatible metrics in a scrollable list or compare panel; cap heavy renderers.
3. Select fiscal/calendar horizon, entity/BU scope and source/comparator.
4. For a scenario, resolve **one simulation run** and retrieve the chosen metric outputs from that version; do **not** independently invent model predictions for linked statement lines.
5. For approved model forecasts, retrieve individually pinned model/spec/run references and their frequency/horizon; align date axes and units for presentation only. Never imply financial reconciliation of independent ML runs.
6. A metric click opens **Explain Drivers**. Model forecast attribution is *model importance*, not causation; scenario impact is *formula-based*, provided driver is bound.
7. Include a **Model / Simulation / Official Outlook / Draft Target / Unavailable** badge and an explanation of why some months, entity scopes or intervals are not available.
8. The selected metric set and scenario revision follow the user to Compare, Optimize, Risk and the FY+1 recommendation report. Workspace access is an explicit handoff, not a mandatory path.

## 5. Target recommendation matrix

Existing `auto_ontology/server/targets/definitions.py`:
- `REV_FY`, `EBITDA_FY`, `OPEX_FY`, `CAPEX_FY` are settable annual **flow** target definitions; Opex is optional.
- `CASH_YE` is a settable **Dec closing stock** (no yearly summation or BU allocation).
- `EBITDA_MARGIN` is a **derived, non-settable weighted ratio**.
- Header four targets: `REV_FY`, `EBITDA_FY`, `CASH_YE`, `CAPEX_FY`.

For `Conservative / Recommended / Stretch`, create a **new proposal policy**, audit evidence and calculation contract. This is **not** the existing `targets/calc.py` behavior, which validates and compares submitted package values, not a full automatic target optimizer.

The proposed **Annual Target Recommendation Report** should use:
`FY current approved outlook → indexed driver changes → allowed operating/capital measures → FY+1 recommended target`, plus cash floor, business scope, versioned assumptions, sensitivity and adverse scenario. Draft only. Attach to the existing `pp_targets_fy` review; no automatic approved target, official forecast or budget.

## 6. Current safety and engineering blockers

| Risk | Evidence from current code/docs | Must happen before verified M7 |
|---|---|---|
| Cross-spec model version / wrong unit | `docs/reviews/2026-11-20-predictive-forecasting-engine-review.md` PF-P0-01 | Reject and test mismatched spec/model |
| Wrong monthly AVG | Review PF-P0-02; known avg aggregation concern | Fix weighted avg / calendar and backtest |
| Driver train/serve mismatch | Review PF-P1-01 | Point-in-time forecasted driver methodology |
| Source/BU-scope / intercompany / frozen release | `docs/functional/FINANCIAL_FORECASTING_ENGINE.md` P0 | Fix scope, openings, eliminations, immutable released inputs |
| Canonical unbound market drivers | `auto_ontology/server/simulation/drivers.py` | Implement + test actual impact binding, else refuse |
| Mislabelled forecast / scenario / target | Distinct services and authorization paths | Enforce labels and role tests |
| Uncalibrated confidence | Predictive reviews / insufficient origins | Show interval unavailable rather than invented bands |
| Unverified FY+1 proposal | No complete deterministic 3-way recommendation policy identified | Implement new policy and objective proof with a test report |

**Implementation status:** Existing service code and many UI widgets confirmed by source inspection; this inventory **did not** run model training, SQL migrations or live end-to-end integration. Do not use it as a PASS report.
