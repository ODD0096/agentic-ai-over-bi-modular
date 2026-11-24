# FRONTIER FINANCE — DECISION OPTIMIZATION ENGINE
## Functional, Technical, Data, AI, UI, Migration & Acceptance Specification · Capability 02 of 02 · v1.0

**Date:** 12 November 2026  
**Product:** Frontier Finance  
**Reference tenant:** Qarnet Energy Group (fictional Oil & Gas company), W01 Annual Budget FY2027  
**Repository:** `ayoubse/Agentic-AI-over-BI`, reviewed branch `main` at `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`  
**Classification:** **DESIGN SPECIFICATION, CRITICALLY REVIEWED** — source code exists for a *bounded liquidity optimizer*, but this specification does **not** assert a complete deployed/accepted Decision Optimization product.  
**Previous:** `FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md`  
**Next individually reviewed specifications:** Financial Baseline Processing; Target Processing; downstream Budget Development / Control integrations as necessary.  
**Authority:** This specification describes proposed implementation requirements. Existing repository files, security policies and published Work templates remain authoritative for actual behavior until migrated and tested.

---

# 0. Executive decision, scope and blockers

## 0.1 Design decision

Build Decision Optimization as a **governed financial decision capability**, not a general-purpose magic AI optimizer and **not a third dashboard**. Its core answers:

1. Which **permitted** business levers can achieve a stated financial objective?
2. Which constraints must stay satisfied at **every relevant entity and month**?
3. What trade-offs distinguish a minimum-intervention solution from maximum cash or minimum financial cost?
4. Which candidates are *engine-verified*, which are only promising mathematical approximations, and which are infeasible/unknown?
5. What should the Head of FP&A decide, based on evidence, assumptions and downstream consequences?

**Default experience:** Planning & Decision Intelligence → Driver Library & Impact / Scenario Comparison → **Optimize** → Optimization Inspector → **send candidate to Task Cockpit for human decision**. Operational project progress, assignments and complete audit belong in Project Space, not an analytics dashboard.

## 0.2 Implementation boundaries

- **P0 end-to-end capability:** bounded liquidity remediation using existing CAPEX deferral and discretionary OPEX reduction, engine rerun verification, two or three transparent alternatives, versioned evidence and human approval integration.
- **P1 extensions, separately gated:** investment/project selection (binary MILP), CAPEX portfolio budget allocation, treasury financing levers, richer objective/constraint catalog, controlled Pareto frontier, operational supply constraints.
- **P2 research/POC:** stochastic robust optimization across scenario sets, recourse decisions, nonlinear or multi-stage planning, potentially advanced modeling framework and solvers.
- **Not included:** autonomous posting to SAP, budget publication, unapproved project shutdowns, employee layoffs as a default lever, unreviewed optimization generated from an LLM, generic arbitrary mathematical expressions from clients.

The P0 deliverable is a fully functioning *bounded* business capability; it **must not** be labeled a universal optimizer. Feature flags hide unimplemented problem families and methods.

## 0.3 Fix-before-spec / release preflight (previous user instruction)

The review points from Steps 1–4 and Scenario Simulation are **not confirmed fixed** on current `main`. The branch SHA observed is unchanged from the previous inspection. A GitHub source inspection does not provide deployment, database or test evidence.

**Execution rule for the coding agent:** before starting this specification's implementation, close every prerequisite P0 with `FIXED_TESTED`, `VERIFIED_EXISTING`, or `BLOCKED_WITH_EVIDENCE` (which prevents release). `DEFERRED_WITH_GATE` is permitted for P1/P2 only. Do not invent a commit, PASS result or release approval.

Minimum preflight evidence:

| Gate | Required resolution | Status at spec authoring |
|---|---|---|
| PRE-01 | Step 1–4 60-review-item remediation report, commits/tests, no false green statuses | **NOT VERIFIED** |
| PRE-02 | Scenario Simulation SR-01..SR-10 P0 gates (baseline, full FY2027, scope, finance validity) | **NOT VERIFIED** |
| PRE-03 | New Widget Registry + permission-safe embedded inspector | **NOT VERIFIED** |
| PRE-04 | Agent registry/prompt approval/tool-policy integration with Work runtime | **NOT VERIFIED** |
| PRE-05 | W01 scope/roles/approval gates and old `budgeting_fpa` process compatibility | **Source present; current deployment NOT VERIFIED** |
| PRE-06 | Live Qarnet data inventory, financial cutoff and valid FY2026 bridge | **NOT VERIFIED** |

**Gate policy:** implementation design and isolated solver tests may proceed, but feature enablement, official target-linked decisions and deletion of legacy screens are **NO-GO** until all relevant P0s have executed test evidence.

---

# 1. Repository audit: implemented source vs missing product

## 1.1 Source files inspected

| Existing path | Direct finding | Decision |
|---|---|---|
| `modules/budgeting_fpa/engine/optimize.py` | `scipy.optimize.linprog(method="highs")`; two lever types (`capex_deferral`, `opex_cut`), three objectives; finite-difference LP surrogate; rerun via statements engine | **REUSE KERNEL; harden semantics** |
| `modules/budgeting_fpa/engine/tests/test_optimize.py` | Five focused tests for feasible/infeasible, manual rerun, EBITDA loss, facility cap, validation | **KEEP; add much wider tests** |
| `modules/budgeting_fpa/engine/statements.py` | Deterministic P&L/BS/CF engine; typed `ModelInput`, `ModelResult`; hash/tie-out checks | **REUSE AUTHORITATIVE FINANCE** |
| `modules/budgeting_fpa/engine/scenario.py` | Immutable branch/deltas, constraint evaluation and scenario comparison | **REUSE; depend on Scenario spec P0 fixes** |
| `modules/budgeting_fpa/engine/sensitivity.py` | One-/two-way sensitivity and stress | **REUSE for local leverage and sensitivity** |
| `modules/budgeting_fpa/engine/montecarlo.py` | Seeded Monte Carlo simulation | **OPTIONAL risk evidence; not automatically stochastic optimization** |
| `auto_ontology/server/fpa/scenarios.py` | Existing `optimise()` API stores `kind="optimize"` in `fpa_scenario_run` | **Keep compatibility facade; create governed problem/run contract** |
| `auto_ontology/server/fpa/model.py` | Builds model from closed actuals, working forecast drivers, workforce, CAPEX, treasury policy; chooses mutable latest working plan if no explicit ID | **Do not default optimization to mutable latest draft** |
| `auto_ontology/server/fpa/store.py` | Tenant-scoped plans, drivers, scenario branches/runs, financial artifacts; append-only scenario runs | **Extend, do not duplicate or drop** |
| `auto_ontology/server/fpa/settings.py` | Settings include optimization time limit | **Reuse and add scoped solve resource policy** |
| `auto_ontology/server/fpa/scope.py` | FP&A scope and permission checks | **Enforce per entity/BU/cost-center on every lever and result** |
| `auto_ontology/server/predict/` | Separate model selection, governance, forecasts and explanations | **Only use qualified predictions as inputs/evidence** |
| `auto_ontology/server/work/` | Work Runtime, human approvals, immutable decision manifest and postgate review | **Reuse for all consequential decisions** |
| `frontend/components/fpa/planning/ScenariosTab.tsx` | Legacy optimized modal alongside scenario/sensitivity | **Migrate UX to Widget Library** |
| `frontend/components/fpa/planning/DriversTab.tsx` | Driver Library & Impact preview | **Reuse UI/logic, then retire old screen** |
| `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md` | Historical matrix reports narrow solver tests/old scenario UI operational | **Not proof of complete new product** |

## 1.2 Actual current solver contract (source fact)

- `OBJECTIVES = ("min_intervention", "min_ebitda_loss", "max_net_cash_end")`.
- `LEVER_KINDS = ("capex_deferral", "opex_cut")`.
- `MAX_ROUNDS = 5`, SciPy/HiGHS `linprog` linear surrogate, finite-difference impacts from three-statement engine.
- `capex_deferral` accepts modes `cancel` and `defer`; `opex_cut` accepts maximum percent or explicit amount.
- Constraints: per-entity monthly cash floor, global facility cap, no unfunded shortfall, finance-engine checks; solution verified by rerunning engine.
- Solver returns `OPTIMAL`, `INFEASIBLE`, `TIME_LIMIT`, `ERROR`. Returned `OPTIMAL` currently means solver optimal for a linearized model *and* finance-engine feasibility checked, **not proven global optimum of nonlinear financial system**.
- `fpa/scenarios.optimise()` currently uses `fpa:scenario:preview`, ties to `_scenario_input()` and a working forecast base; it persists an optimization run.

**Critical product classification:** source-level optimizer exists; versioned decision workflow, broad constraint catalog, multiple verified options, independent mathematical/finance verification, widget library integration and accepted end-to-end release **are not proven**.

## 1.3 Risk assessment of existing code (must fix before P0 release)

| ID | Source-specific concern | Why it matters | Required treatment |
|---|---|---|---|
| OPT-R01 | `_scope` defaults to all entities if lever has no entity filter | Unauthorized user could optimize across company scope | Require explicit permitted scope; server check before solve and every read |
| OPT-R02 | Deferred CAPEX landing outside model horizon is not re-added by `_apply` | "Deferral" can silently behave as **cancellation** | Refuse or extend modeled periods; preserve terminal obligation and report outside-horizon liabilities |
| OPT-R03 | CAPEX `mode="cancel"` not distinct from defer in business language | User could interpret cancellation as rescheduling | Explicit lever contract, feasibility approvals and project impact |
| OPT-R04 | `opex_cut` selects from `other_opex` without classifying avoidable vs fixed/essential spend | The recommendation may be operationally impossible/unsafe | Only signed-off discretionary, uncommitted cost pool can be cut; approval/evidence |
| OPT-R05 | `min_ebitda_loss` uses caller-provided loss coefficients; reported objective may not match actual re-run change | Wrong economic ranking even with finance-engine checks | Compare realized KPI deltas and restrict coefficients to approved unit economics; rename/qualify objective |
| OPT-R06 | LP with secant linearization approximates nonlinear tax/interest/credit effects | Re-solve can be feasible but not globally optimal | Distinguish `VERIFIED_FEASIBLE` from `GLOBAL_OPTIMAL_PROVEN`; independent objective parity |
| OPT-R07 | LP infeasibility after a finite search or surrogate is not proof full nonlinear problem has no solution | Misleading definitive advice | Distinct solver infeasibility, verified no-feasible-in-supported-domain (if proven), and unknown |
| OPT-R08 | Repeated linearization evaluates full engine many times without an obvious per-solve quota inside all loops | API blocking/tenant resource risk | Async worker, time/iteration/variable caps, cancellation and tenant limits |
| OPT-R09 | Existing UI permission reuses `fpa:scenario:preview` | Solving costly/consequential business choices needs tighter authority | Add dedicated `fpa:optimization:*` permissions with migration adapter |
| OPT-R10 | Current scenario input can use mutable working plan and omit explicit baseline version | Stale or mixed proposal inputs | Explicit immutable baseline + scenario revision + fingerprints; reject stale |
| OPT-R11 | Existing P&L/BS/CF input may not contain evidence for intercompany eliminations | Group figures can be materially wrong | Demonstrate consolidation or report `NOT_CERTIFIED` and block official candidate |
| OPT-R12 | Only one solver-returned candidate | Human lacks alternative trade-offs | Generate independently verified alternative candidates with objective/explanations |
| OPT-R13 | No visible approval path mapping optimization output to W01 G1 | Optimal solver output may be mistaken for approved target/budget | Candidate artifact → Task Cockpit → human gate → postgate review |
| OPT-R14 | No proof of stable optimizer version across SciPy bundled-HiGHS builds | Replay may shift solver solutions | Pin scipy, runtime image, solver/backend build and numerical tolerances |
| OPT-R15 | Solver's `TIME_LIMIT` does not expose whether any feasible incumbent existed | Lost information / false 'no solution' | Report solve status and separately independently verified incumbent when available |
| OPT-R16 | Existing default optimizer returns `OPTIMAL` for a feasible zero-intervention plan | Can be good, but no decision needed | Surface "no intervention required", no fake savings/approval task |

**First code PR must fix OPT-R01..OPT-R07, OPT-R09..OPT-R11 before any real-money decision; OPT-R08/12–16 must be handled as P0/P1 according to phase.** For each record save file, commit, test, reviewer and result; don't mark closed from this design file.

---

# 2. Business outcomes and personas

## 2.1 User questions

- How can the group maintain minimum cash across subsidiaries without an excessive credit facility draw?
- Which portion of CAPEX should be **deferred**, **cancelled** or preserved? What happens next year?
- Where can truly discretionary OPEX be reduced without breaking contracts, safety, workforce obligations or revenue generation?
- How does a proposed plan affect EBITDA, cash, debt headroom, unit cost and planned operational targets?
- Which options remain financially feasible under the relevant downside scenarios?
- What financial and nonfinancial sacrifices make the recommended option preferable or unacceptable?
- What will be sent to whom for sign-off, and what data is locked with the recommendation?

## 2.2 Minimal personas

| Persona | Primary responsibility | Permissions / authority |
|---|---|---|
| **Head of FP&A** | Compare options, select or reject candidate, request new solve; business superapprover in FP&A | Can approve/override **business** findings within authorized scope; never bypass hard controls, tenant restrictions or statutory SoD |
| **FP&A Analyst** | Define problem, ranges, approved levers and objectives; investigate results | Draft/solve/prepare, submit for review; no official publication |
| **Financial Controller** | Validate accounting consistency, funding, cash and policy assumptions | Control review/sign-off where required; no automatic target approval |
| **Budget Owner** | Confirm operational feasibility of affected cost pools/projects | Review, comment and propose corrections for own scope |
| **Treasury** (optional reviewer) | Validate facility constraints, liquidity, interest and treasury policy | Evidence/sign-off as configured |
| **AI Optimization Advisor** | Draft alternatives, explain drivers/risks, present evidence | Read/prepare/propose; never approve, alter limits or publish |

CFO may be additional approver when configured by policy; cannot be silently assumed for W01 G1. Data Steward handles data-quality incidents outside the core decision team.

---

# 3. Canonical end-to-end business process

| Stage | User activity | Backend / agent work | Artifact / guard |
|---|---|---|---|
| 01. Open decision | From Planning widget or authorized project artifact, choose Optimize | Resolve project, actor, tenant, scopes, period and approved baseline | `OptimizationContext` |
| 02. Define objective | Choose objective and KPI/constraint meaning; never arbitrary prompt-only mathematical code | Validate objective against registered catalog | `ObjectiveSpec` |
| 03. Select controllable levers | Choose eligible CAPEX/OPEX inputs and their limits | Registry enforces actual availability, owner consent, units, permissions | `LeverSet` |
| 04. Validate problem | Select/inspect hard constraints, scenario set and horizon | Data readiness, finance tie-outs, scope and policy checks | `ProblemValidationReport` |
| 05. Run solver | User initiates; optional on-demand AI suggestions | Deterministic optimization and finance reruns in bounded worker | `OptimizationRun` |
| 06. Generate options | View at least baseline + up to three distinct verified choices | Re-solve with alternate objective/constraints and independent verification | `DecisionCandidates[]` |
| 07. Challenge | Ask AI to explain trade-offs or simulate downside | AI only uses documented engine outputs and approved scenario APIs | `ChallengeReport` |
| 08. Prepare decision | Analyst submits preferred candidate to Work | Freeze exact candidate, attached evidence, source/prompt/solver versions | `DecisionPackage` |
| 09. Human approve | Head of FP&A reviews in Task Cockpit and chooses permitted route | Server-side authority, hard checks, SoD and final agent verification | `DecisionRecord` + review |
| 10. Register outcome | After gate, create approved target proposal/reference as permitted | Finance service writes versioned artifact, ontology links refs, refresh affected widgets | Governed artifact; **not automatic budget publication** |
| 11. Continue W01 | Work Runtime advances only when W01 gate really passes | Assign budget submission tasks; project ledger records events | `WorkItems`, audit |

**Project Space** owns task progression, user assignments and audit; **Dashboards** contain analytics/decision widgets only; **Task Cockpit** owns the individual human decision. Do not build Project Mission Control.

---

# 4. Financial baseline, time horizon and source data

## 4.1 Baseline hierarchy — no implicit fallback

1. `CertifiedHistoricalActuals`: closed FY2025/FY2026 months with financial data-quality and reconciliation status.
2. `ApprovedReleasedBusinessOutlook`: **business-released** through W02, if it exists and covers needed bridge periods.
3. `QualifiedWorkingBridge`: named draft/provisional Nov–Dec 2026 input **only if** policy allows conditional simulation; never labelled official.
4. `ScenarioInput`: selected, versioned forward assumptions and driver changes. No solver write to actuals.

**For Qarnet:** repo fixtures show actuals through **October 2026**; November/December 2026 are not closed historical actuals. The FY2027 target model must cover all January–December 2027 months. When the statements engine needs continuity from October 2026, it must represent the **14 forward months Nov 2026–Dec 2027**, with separate **12 FY2027 report months**. Existing default 12 months after cutoff are insufficient for a full FY2027 budget.

Without verified Nov/Dec 2026 bridge: `BLOCKED_MISSING_BRIDGE` for official target-linked optimization; conditional experiment can be permitted with `QUALIFIED_PROVISIONAL` label and explicit user approval under policy. Never automatically invent bridge values or turn a model prediction into an approved outlook.

## 4.2 Minimum data contract

| Data product / artifact | Required fields / semantics | Source owner | Failure behavior |
|---|---|---|---|
| `FinancialBaselineRef` | tenant, fiscal year, cutoff, source hashes, status, financial dimensional scope | Baseline Processing service | Block if missing, stale, unauthorized |
| `ScenarioRevisionRef` | scenario ID/revision, base hash, adjusted input hash, delta set | Scenario Simulation | Block if changes since validation |
| `FinanceModelInput` | entities, monthly periods, policies, opening BS, drivers, workforce, CAPEX | `fpa/model.py` + statements | Block on incomplete required inputs |
| `BudgetAndCommitments` | approved budget version, committed vs discretionary spend, cost center, project, counterparty | FP&A/Procurement data products | Unknown pool cannot be optimized |
| `OperatingConstraints` | operational minimums, required maintenance, contractual commitments, safety-critical spend | Operations/contract registry | Unknown => not eligible as discretionary lever |
| `TreasuryConstraints` | cash floors, facility limit, terms, debt maturity, interest assumptions, currency | Treasury policy/plan | Must be signed off; cannot relax implicitly |
| `MetricDefinitionRefs` | approved semantic definitions + unit scale | Metrics/Ontology | Block on incompatible KPI definitions |
| `OwnerAuthority` | permitted entity/BU/cost center and action | Work roles + FPA scope | 403/404; never widen to group |
| `SourceEvidence` | dataset/contract versions, controls, lineage, doc ACLs | Data Management/Work | Partial/unknown discloses or blocks |

**Core invariant:** finance calculations use backend-only data access and approved metric definitions. No browser raw SQL, no LLM-computed authoritative figures, no worker invoking chat-only Text-to-SQL.

## 4.3 Scope, currency and consolidation

- `tenant_id` mandatory everywhere; within a tenant check legal entity, BU and cost center on each candidate lever and result row.
- Group optimization requires **group access**; partial BU scope may optimize a constrained BU problem only when the financial model supports a valid isolated calculation with any group-wide implications redacted or appropriately authorized.
- Keep `currency`, `reporting_currency`, `scale`, `FX policy version`, `period`, and sign conventions on all quantities and API fields.
- Difference between AED units and AED millions must never change optimizer feasible region. Compute in canonical units, format only in UI.
- Finance engine's consolidations and intercompany eliminations must be verified. If absent/incomplete, mark group outcome `NOT_CERTIFIED`, do not claim group financial feasibility.

## 4.4 Horizon mismatch and terminal liability

CAPEX "defer" means moving an obligation, **not removing it**. A legally binding future project cannot be called `cancel` unless cancellation is authorized and cost/penalty modeled. If a deferral target month is outside modeled horizon, choose one of:

1. Extend finance horizon to include deferred payment and rerun all constraints; or
2. Reject the lever as unsupported with `DEFERRED_OUTSIDE_HORIZON`; or
3. In P1, model a signed terminal obligation with an explicit future cash burden and enforce a governance rule that no "improved FY2027 cash" recommendation hides it.

**P0 policy:** refuse `defer` beyond modeled horizon (fail closed). Do not silently turn deferral into cancellation.

---

# 5. Optimization ontology, registries and problem semantics

## 5.1 Domain objects (proposed)

- `OptimizationProblem`: business decision scope and immutable revision of objective, levers and constraints.
- `OptimizationObjective`: governed KPI and optimization direction, financial units, relative priority.
- `DecisionLever`: a genuinely controllable action with owner, bounds, effective months, permissions and unit economics.
- `ConstraintPolicy`: hard/soft/advisory condition with evaluator, evidence and source/authority.
- `OptimizationRun`: exact input/method/tool versions, algorithm logs, solver result and independently verified candidates.
- `OptimizationCandidate`: actionable lever values plus validated P&L/BS/CF impact, score and limitations.
- `OptimizationDecisionRef`: connection to Work decision record and approved financial artifact, if any.

**No arbitrary SQL/AST or Python supplied by users or LLMs:** objective and constraint handlers are registered backend functions with typed schemas and tested units.

## 5.2 Objective catalog

| ID | Meaning | Evaluation | Maturity |
|---|---|---|---|
| `min_intervention_cost` | Minimize approved, monetized cost of changes (if cost model defined) | Verified lever cost and constraint feasibility | P0 after cost definitions are validated |
| `min_intervention_amount` | Minimize weighted lever action size; not automatically economic cost | Existing `min_intervention` proxy | P0; label honestly |
| `max_net_cash_end` | Maximize verified closing cash net of facility at horizon end | Actual finance-engine output | P0 |
| `min_ebitda_disruption` | Minimize verified EBITDA change/impact of intervention | Finance rerun, not solely caller estimates | P0 conditional (requires documented convention) |
| `min_facility_utilization` | Minimize peak/ending facility usage | Finance engine time series | P1 |
| `max_risk_adjusted_cash` | Downside-aware cash under approved scenario ensemble | Scenario Simulation inputs and defined risk metric | P1/P2 with method proof |
| `max_npv_project_portfolio` | Maximize investment project portfolio NPV | Signed project cash-flow assumptions and allocation model | P1 separate MILP slice |
| `min_total_budget_gap` | Minimize gaps between top-down targets and bottom-up submissions | Existing budget/target engine | P1; not a substitute for approvals |

For every objective store: exact metric_ref and version, time aggregation, entity scope, direction, units, source input and evidence. The Head's selected objective is not a blanket permission to alter hard constraints.

## 5.3 Controlled levers for initial Qarnet use case

| Lever | Input fields | Bound/evidence | Business consequence | Phase |
|---|---|---|---|---|
| `capex_defer` | project, entity, source month, destination month, amount | Contractually deferrable amount, capex plan, owner consent, target month in model | Cash timing, potential project delay; not automatically EBITDA | P0 |
| `discretionary_opex_reduce` | entity, BU, cost pool, month, amount | Documented discretionary and uncommitted amount; no payroll, safety, required maintenance by default | OPEX/EBITDA/cash and operations impact | P0 |
| `capex_cancel` | project, authorized cancellation amount, penalty | Requires cancellation authority, contract status, penalty | Permanent scope reduction + possible fee | P1 |
| `working_capital_improve` | DSO, DPO, inventory days | Registered driver formulas, evidence and bounds | Cash timing, service/contract effects | P1 |
| `facility_draw_or_repay` | amount, period | Lending contract, interest, covenant and permission | Debt, cash, interest | P1 |
| `project_select` | binary project funding | Strategic project dependencies / minimum spend | Investment portfolio trade-off | P1 MILP |
| `headcount_change` | FTE plan or hiring changes | HR policy, employment law and explicit HR ownership | Cost, operational/sensitive impact | **Not in P0** |

**Prohibited default levers:** statutory tax, closed-period actuals, legally contracted supplier spend, HSE/maintenance minimums, uncapped employment cuts, unlicensed borrowing, unknown project cancellations. LLM cannot invent additional allowed levers.

## 5.4 Hard vs advisory vs business-negotiable constraints

| Constraint ID | Definition | Level | Missing policy behavior |
|---|---|---|---|
| `FIN_CASH_FLOOR` | Closing cash >= approved minimum for every entity and modeled month | HARD | Block |
| `FIN_FACILITY_LIMIT` | Facility outstanding <= valid cap every relevant month | HARD | Block |
| `FIN_NO_UNFUNDED` | Unfunded shortfall <= tolerance | HARD | Block |
| `FIN_BS_TIES` | Assets = Liabilities + Equity within policy tolerance | HARD | Block |
| `FIN_CF_TIES` | Opening cash + net flows = closing cash | HARD | Block |
| `FIN_CUTOFF_LOCK` | Closed actuals unchanged | HARD | Block |
| `FIN_TENANT_SCOPE` | Data and lever scope authorized | HARD | Block |
| `FIN_COVENANT_LIMIT` | Net debt / EBITDA <= approved ratio if configured | HARD where defined | `NOT_SET`, not PASS; decide release via policy |
| `OPS_PROTECTED_SPEND` | Protected safety, contractual/critical operations funds untouched | HARD | Unknown cost classification = not eligible |
| `OPS_PRODUCTION_MIN` | Minimum output/production under signed operational capacity model | HARD when such model exists | Not claim feasible operations if absent |
| `PLAN_CAPEX_TIMING` | Deferral month falls inside required decision horizon | HARD | Refuse out-of-horizon deferral |
| `BUS_TARGET_ADHERENCE` | EBITDA/revenue target deviation within negotiated management threshold | BUSINESS / advisory | Can explain; must not silently waive |
| `BUS_INTERVENTION_PREFERENCE` | Preferred business unit / weighted action mix | Soft if configured | Neutral; disclose weights |
| `GOV_EVIDENCE_COMPLETE` | Material levers and claims supported by source evidence | HARD for submission | Block submission if incomplete |

Classification and threshold changes are versioned and require role-approved policy publication. **Soft violation** may be shown as trade-off; **hard financial violation** can never be accepted through a Head of FP&A override.

## 5.5 Mathematical problem and numerical semantics

For decision vector \(x\), optimize a registered objective \(f(x)\) subject to:

\[
\begin{aligned}
 & L_i \leq x_i \leq U_i && \text{for eligible levers}\\
 & g_{e,t}^{\text{cash}}(x) \geq \text{CashFloor}_{e,t} && \forall e,t\\
 & g_t^{\text{facility}}(x) \leq \text{FacilityLimit}_{t} && \forall t\\
 & \text{Shortfall}_t(x) \leq \epsilon && \forall t\\
 & \text{AccountingTies}(x) = \text{PASS} \\
 & \text{BusinessAndAuthorityControls}(x) = \text{PASS}
\end{aligned}
\]

Where \(g(x)\) is evaluated using the **same deterministic finance engine** as Scenario Simulation; linear optimization may use an approximation of \(g\) but no result is accepted without full-engine reevaluation.

For `min_intervention_amount`, the objective is a *weighted quantity of actions*; never label it "minimum economic cost" without monetary coefficients and validation. For multiobjective comparisons, keep objective vectors separate; do not sum AED, FTE, percentage points and BOE without documented normalization and weights.

## 5.6 Optimization method and truthful status

**Current kernel:** finite-difference approximation of finance model → HiGHS LP solve → adjust levers → full finance-engine rerun → iterative relinearization (bounded). Retain this core approach for P0 after fixes.

New result structure separates:

- `solver_status`: `OPTIMAL_SURROGATE`, `INFEASIBLE_SURROGATE`, `TIME_LIMIT`, `ERROR`, `UNKNOWN`.
- `verification_status`: `PASS`, `FAIL`, `NOT_RUN`, `STALE`, `INCOMPLETE`.
- `business_eligibility`: `REVIEWABLE`, `BLOCKED_HARD_CONTROL`, `BLOCKED_EVIDENCE`, `QUALIFIED`, `NOT_APPLICABLE`.
- `optimality_claim`: `GLOBAL_PROVEN` only with mathematical proof applicable to the *true* problem; otherwise `SURROGATE_OPTIMUM_FINANCE_VERIFIED`, `FEASIBLE_NOT_PROVEN_BEST`, `NO_VALID_CANDIDATE`, `UNKNOWN`.

**Hard rule:** an LP result called OPTIMAL and passing financial rerun is an **engine-verified feasible candidate**; it is *not proof* of global optimality for a nonlinear model. The UI says **“Verified feasible option”** (possibly “best among evaluated options”), not simply “globally optimal.”

A solver infeasibility result on an approximation must not be portrayed as mathematical proof that *no* possible financial plan is feasible. Distinguish `NO_FEASIBLE_IN_SURROGATE`, `PROVEN_INFEASIBLE` (requires proof for supported exact model) and `NOT_ESTABLISHED`.

---
# 6. Decision methods, candidate generation and independent verification

## 6.1 P0 solving modes

| Mode | Why | Inputs | Verified output |
|---|---|---|---|
| **Cash Protection** | Meet cash floors with least intervention | Explicit cash floors + eligible lever caps | Feasible minimum intervention or qualified failure |
| **Cash Maximization** | Maximize cash net of facility at end | Same baseline, allowed levers/limits | Verified cash impact + intervention cost |
| **EBITDA Preservation** | Minimize EBITDA disruption while staying liquid | Approved objective semantics and costs | Verified EBITDA impact and actual cash constraints |
| **No-action Check** | Prove if intervention is needed at all | Baseline only | `NO_ACTION_REQUIRED` if valid, else gap explanation |

All modes use one source baseline and a named, immutable problem version. Do **not** compare candidates run on different source versions without explicit rebase and differences.

## 6.2 P1 modes — independently gated

- **CAPEX portfolio selection:** binary project selection, precedence, project funding caps and NPV; requires project-level cashflow records, engineering dependencies and MIP POC.
- **Resource allocation:** distribute approved budgets across entities subject to capacity or target restrictions; carefully avoid double-counted cost center amounts.
- **Covenant optimization:** choose funding mix subject to complete finance contracts, debt maturities, facility headroom and cash pools.
- **Multi-scenario robust policy:** use same action vector across scenarios with explicitly selected robust constraints or tolerances; do not conflate expected value with worst-case feasibility.
- **Pareto sweep:** use epsilon constraints or lexicographic optimization to give management defensible trade-offs, not arbitrary LLM-generated rankings.

Do not enable a P1/P2 method because a solver library supports it. First implement financial model mappings, policy, provenance and tests.

## 6.3 Generating alternatives

The business decision should compare **baseline/no-action + 2 or 3 meaningfully different, independently finance-verified candidate options** when multiple options exist. Example options for a liquidity problem:

1. **Minimum intervention** — minimum weighted eligible changes that satisfy hard constraints.
2. **Protect operating performance** — preferentially defer permitted CAPEX to reduce impact on operational spending, if verified feasible.
3. **Maximize net cash** — maximize a defined end-period metric while exposing greater intervention costs.

Do not invent a third option when the feasible region supports only one candidate. Mark dominated or duplicate candidates as such. If all candidate solves fail, show **no verified proposal** and the limiting constraints.

Candidates must use same baseline, horizon, exact scope, hard constraints and metric definitions; differences in objective preferences must be recorded. Rank candidates on *individually reported* KPI vector, verified constraints and documented priorities; no scalar "AI confidence score" unless statistically calibrated and separately validated.

## 6.4 Independent verification — mandatory

A candidate is `VERIFIED` only when:

1. The exact base input artifact hash is present and agrees with the problem revision.
2. The lever values are within authorized/project/contract bounds at the true entity/month grain.
3. Lever application preserves approved source actuals and model semantics.
4. The finance engine calculates the complete affected horizon, including terminal deferred obligations (P0 in-horizon only).
5. No hard financial constraints breached at the required granularity.
6. All relevant P&L, BS, CF, consolidation and cash ties pass.
7. Objective and candidate KPI before/after values are recomputed independently, not copied from the LP objective.
8. Results use metric IDs/units/aggregation/FX policy that match the proposal.
9. The source data, baseline, scenario and policy revisions remain current or are clearly marked stale.
10. An immutable verification receipt is persisted with comparison tolerances and input/output hashes.

Verification must be implemented as a **deterministic service independent of LLM and ideally independent of the optimizer's `_verify` helper**. It can share the same Finance Engine, but should rebuild and rerun candidate financial inputs from immutable artifacts and evaluate controls through the canonical controls registry.

## 6.5 Numerical accuracy and solver reproducibility

- Pin actual SciPy version and record whether HiGHS came from SciPy's bundled solver or a direct `highspy` package; include solver/runtime build and platform hash.
- Input hash must cover all relevant monthly numeric data, constraints, objective, lever caps, model source and policy versions. Result hash covers canonical full output and verification evidence.
- Floating point error and numerical tolerance are specified **per currency and metric**. Do not treat the finance-engine's absolute 0.01 currency-unit tolerance as universal for every scaled objective.
- Never optimize display-formatted millions and compare to raw currency units without explicit conversion.
- Validate finite numbers, bounds ordering, zero/small denominators, negative EBITDA, currencies, duplicate levers and repeated months.
- Give stable tie-break ordering by lever ID/entity/month. Check order independence where mathematically expected.
- Bounded resource use: explicit time budget, max variables, max engine evaluations, max rounds, maximum parallel runs per tenant and cancel token.
- A timeout returns verified incumbent **only if** independent verification actually passed; else `NO_VERIFIED_CANDIDATE`.
- Same pinned source and solver should reproduce output within documented tolerance. Exact bitwise equality across unpinned environments is not promised.

## 6.6 What-if and stochastic uncertainty

The existing Scenario Simulation and Monte Carlo modules may be used to **stress-test** a chosen optimization candidate. They do not automatically turn the optimizer into a stochastic solver.

P0: apply a candidate under an explicitly selected downside scenario and report deterministic stressed KPI values. If the scenario changes eligible lever bounds, recompute permission and feasibility.

P1: objective of robust optimization is formally defined, e.g. **maximize minimum post-decision cash across selected scenario versions** or constrain cash floors under all listed scenarios, with a *single nonanticipative action vector*. If recourse changes by scenario, that is an additional multistage model, not a simple toggle.

Monte Carlo quantiles are **conditional simulation quantiles**; do not label them guaranteed future confidence intervals or claim a robust optimum without a formal optimization formulation.

---

# 7. Proposed backend architecture and contracts

## 7.1 Ownership boundaries

| Component | Responsibility | Reuse / change |
|---|---|---|
| `OptimizationProblemService` | Store immutable problem revisions and validate permitted actions | NEW service inside FPA/planning domain, not standalone second app |
| `OptimizationSolverAdapter` | Wrap existing `modules/budgeting_fpa/engine/optimize.py` | REUSE and HARDEN; single deterministic core |
| `FinanceModelInputResolver` | Resolve exact certified baseline/scenario/driver/treasury versions | Extend existing `fpa/model.py`; never default latest |
| `OptimizationVerifier` | Independently build candidate and rerun financial & policy checks | NEW deterministic verifier |
| `CandidateComparisonService` | Alternative options, dominated status, financial trade-off table | NEW thin service; use engine outputs |
| `OptimizationRunWorker` | Async resource-limited solve + retry/cancel/monitoring | Reuse existing platform/Work infrastructure where suitable; POC required |
| `EvidenceAdapter` | Refer to data, solver and finance verification from Work | REUSE Work evidence mechanisms |
| `DecisionPackageAdapter` | Hand off one candidate plus alternatives to Task Cockpit | REUSE `work/prework.py` / decision package |
| `WidgetAdapter` | Read canonical run results for `OPT-*` widgets | Target Step 2 Widget Library; feature-flag integration |
| `OntologyPublicationAdapter` | Add object/version/lineage references after authorized outcome | Reuse Ontology/Metric Registry |

**No second Work Runtime:** technical solve jobs are not human/business workflow instances. Use a technical worker and retain Work Runtime for approvals, tasks and business transitions.

## 7.2 Source module layout (proposal, adjust to actual repo coding conventions)

```text
modules/budgeting_fpa/engine/optimize.py            # retain and harden existing solver
modules/budgeting_fpa/engine/tests/test_optimize.py # retain/regress; extend thoroughly

auto_ontology/server/fpa/optimization/
  __init__.py
  contracts.py                 # request/response and status models
  problem_registry.py          # objective, lever and constraint metadata
  input_resolver.py            # immutable refs, explicit cutoff, scope and 14-month horizon
  problem_service.py           # validations, revisions, idempotency
  solver_adapter.py            # existing solver + status normalization
  verifier.py                  # independent finance rerun and hard checks
  candidates.py                # alternate objective runs, comparison, dominance
  orchestration.py             # bounded worker + durable run lifecycle
  evidence.py                  # work evidence + metrics/ontology refs
  router.py                    # proposed API facade
  tests/                       # service, numerical, tenancy and concurrency tests

frontend/components/optimization/
  OptimizationInspector.tsx
  ObjectiveSelector.tsx
  LeverEditor.tsx
  ConstraintInspector.tsx
  CandidateComparison.tsx
  DecisionImpact.tsx
  OptimizationEvidence.tsx
```

This is a **proposed** layout, not an assertion that these files exist. Preserve existing `budgeting_fpa` module identifiers for runtime and audit compatibility even when legacy screens are deprecated.

## 7.3 Logical API design (new paths are proposed, not existing)

| Method | Route | Business behavior |
|---|---|---|
| `GET` | `/api/optimization/catalog` | Authorized objective, levers, constraints, engine availability |
| `POST` | `/api/optimization/problems/validate` | Pure validation, readiness, permissions, warnings, hard blockers |
| `POST` | `/api/optimization/problems` | Create immutable problem revision (draft) |
| `GET` | `/api/optimization/problems/{id}/revisions/{rev}` | Exact problem source, never mutable latest |
| `POST` | `/api/optimization/problems/{id}/revisions/{rev}/runs` | Queue solve; idempotency key and resource limits |
| `GET` | `/api/optimization/runs/{run_id}` | Status, source hashes, solver details and candidates |
| `POST` | `/api/optimization/runs/{run_id}/cancel` | Request safe cancellation; final state persisted |
| `GET` | `/api/optimization/runs/{run_id}/verification` | Independent validation receipts, policy checks |
| `POST` | `/api/optimization/candidates/{candidate_id}/compare` | Compare candidate with siblings on same frozen baseline |
| `POST` | `/api/optimization/candidates/{candidate_id}/submit` | Create Work proposal for human review; no automatic approval |
| `GET` | `/api/optimization/candidates/{candidate_id}/evidence` | Source/finance/model/solver evidence for authorized reader |
| `GET` | `/api/optimization/runs?project_id=...` | Scoped history by project/artifact |

`POST /api/fpa/scenarios/optimize` currently exists and should remain as a **compatibility endpoint** until all permitted consumers migrate; use a feature flag and a dual-read parity test, **not duplicate solver execution**.

## 7.4 Example problem request (proposed JSON contract)

```json
{
  "schema_version": "optimization.problem.v1",
  "project_id": "<project-ref>",
  "process_id": "<process-ref>",
  "baseline_ref": {
    "kind": "financial_baseline",
    "id": "<baseline-id>",
    "version": "<immutable-version>",
    "content_hash": "<sha256>"
  },
  "scenario_ref": {
    "id": "<scenario-id>",
    "revision": "<revision>",
    "base_hash": "<sha256>"
  },
  "reporting_period": {"from": "2027-01", "to": "2027-12"},
  "calculation_period": {"from": "2026-11", "to": "2027-12"},
  "entity_scope": ["<allowed-entity-id>"],
  "objective": {
    "id": "min_intervention_amount",
    "metric_ref": "<registry-id>",
    "direction": "minimize",
    "weights_version": "<approved-weights-version>"
  },
  "levers": [
    {
      "id": "<registered-capex-project-lever>",
      "kind": "capex_defer",
      "source_period": "2027-03",
      "target_period": "2027-06",
      "upper_bound": null,
      "bound_source_ref": "<authorised-evidence-ref>"
    }
  ],
  "constraints": [
    {"id": "FIN_CASH_FLOOR", "policy_version": "<policy-version>", "hard": true},
    {"id": "FIN_FACILITY_LIMIT", "policy_version": "<policy-version>", "hard": true}
  ],
  "run_policy": {"mode": "DETERMINISTIC", "time_limit_s": 10},
  "idempotency_key": "<client-generated-unique-key>"
}
```

**Illustrative placeholders** are not Qarnet actual values or executed API behavior. `upper_bound: null` is only valid if server resolves a signed bound from a referenced source; otherwise validation must fail. Tenant is inferred from signed authentication and **never accepted from a client-provided override**.

## 7.5 Proposed validation result

```json
{
  "schema_version": "optimization.validation.v1",
  "problem_ref": "<problem-ref>",
  "ready_to_solve": false,
  "ready_for_human_submission": false,
  "status": "BLOCKED",
  "missing": ["VERIFIED_BRIDGE_OR_POLICY_EXCEPTION"],
  "hard_blockers": ["BASELINE_NOT_CERTIFIED"],
  "warnings": ["PROVISIONAL_2026_OUTLOOK_NOT_OFFICIAL"],
  "constraint_checks": [],
  "source_versions_hash": "<sha256>",
  "checked_at": "<ISO-8601>"
}
```

The above is a **negative-case example**. A validation call never fabricates certified source data.

## 7.6 Optimization run contract

```text
OptimizationRun
  id, tenant_id, project_id, process_id
  problem_id, problem_revision, problem_hash
  baseline_ref, baseline_hash, scenario_ref, scenario_hash
  metric_versions, data_product_versions, finance_engine_version, solver_build
  actor_id, actor_roles, scope_hash, agent_run_ref?, correlation_id
  requested_at, queued_at, started_at, ended_at
  run_status: QUEUED | RUNNING | COMPLETED | FAILED | CANCELED | TIMEOUT
  solver_status, verification_status, optimality_claim, business_eligibility
  problem_validation_ref, timeout_budget, variable_count, evaluation_count
  objective_ref, objective_before, solver_objective, verified_objective_after
  candidates[], source_versions_hash, solver_log_ref, verification_receipt_refs
  resource_usage, warnings[], error_code?, error_detail?
  immutable_run_hash
```

A run must preserve solver status separately from the Work status. **Engine execution success ≠ financial feasibility ≠ human approval ≠ publication**.

## 7.7 Persistence model and migration

Existing tables: `fpa_scenario`, `fpa_scenario_run` (including `kind='optimize'`), `fpa_plan`, `fpa_driver_*`, `fpa_artifact_snapshot`, Work event/decision/evidence tables. **Extend rather than fork**.

Proposed new tables (or typed views on existing immutable records):

```text
optimization_problem
  (tenant_id, id, project_id, process_id, created_by, created_at, status)
optimization_problem_revision
  (tenant_id, problem_id, revision, definition_json, definition_hash,
   baseline_ref, scenario_ref, policy_versions, created_by, created_at)
optimization_run
  (tenant_id, run_id, problem_id, revision, fpa_scenario_run_id?, status,
   solver_status, verification_status, source_hash, result_hash,
   solver_build, created_at, ended_at, metadata_json)
optimization_candidate
  (tenant_id, candidate_id, run_id, candidate_key, lever_values_json,
   verified_finance_json, verification_receipt_ref, status, candidate_hash)
optimization_decision_link
  (tenant_id, candidate_id, work_item_id, decision_id?, artifact_ref?, linked_at)
```

Immutable revision and run rows have append-only constraints or DB triggers aligned with existing Work immutability. Do **not** create two authoritative copies of financial results: `fpa_scenario_run` can retain existing engine result payload and `optimization_run` stores references/normalized metadata, or consistently migrate into a canonical table with explicit backward-compatible views; choose one model in a short architectural decision record and test it before coding.

**Uniqueness/idempotency:** `(tenant_id, problem_id, revision)` unique; `(tenant_id, idempotency_key)` unique for solve requests; candidate hash identifies exact lever set + base revision, does not imply identical approval authority. Database transaction creates a durable run/outbox entry, not the solver output directly. Use tenant-scoped foreign keys wherever applicable.

## 7.8 Execution and outbox behavior

1. Validate signed identity, tenant, eligible business role, `fpa_scope`, selected lever-level cost center permissions.
2. Validate source versions, horizon, policy, driver mapping and finance-model readiness.
3. Freeze or reference immutable input revision, create durable `QUEUED` run and idempotent outbox event.
4. Bounded worker reads exact revision and revalidates authorization/policy on execution if necessary.
5. Execute original solver and alternative solves subject to tenant quotas.
6. Verify candidates using independent calculation of finance, protected spend and financial controls.
7. Persist all final statuses and evidence, including failures, using append-only event records.
8. Notify the initiator; no automatic business approval.
9. Handle worker restarts/retries by checking run ID/state; no duplicate candidates, audit events or downstream work.
10. On cancellation, release resources and mark status truthfully. Do not silently publish a partially calculated result.

Use existing Work outbox patterns where possible but avoid claiming the existing Work executor supports arbitrary new `SYSTEM_ACTION` step types: current `work/templates.py` explicitly rejects those.

---

# 8. Financial controls, risk and guardrails

## 8.1 Pre-solve checks

- Source baseline recognized, immutable, sufficiently certified for selected run mode.
- Monthly period continuity and full FY2027 result coverage; actual cutoff immutable.
- Correct entity/BU/cost-center permissions for **all** influenced rows.
- Canonical metric definitions, revenue/expense sign conventions and currency scales.
- Complete driver-to-finance binding for each proposed lever; `UNBOUND` lever ineligible.
- Per-lever maximum based on evidence, not browser-provided amount.
- Prohibited/mandatory expenses excluded from discretionary pool.
- CAPEX deferral's destination included in modeled horizon.
- Treasury thresholds sourced and versioned; missing required treasury limit blocks.
- Finance model P&L/BS/CF ties, consolidated group checks, source status.
- Objective's units, coefficients and selected method supported.

## 8.2 Post-solve controls

For each candidate persist a control table:

| Check | Required result |
|---|---|
| Lever bounds | `PASS` for every entity/month/project |
| Cash floor | `PASS` for all modeled entity-months |
| Facility cap / covenants | `PASS` when policy requires |
| Unfunded shortfall | `PASS` |
| Closed months | Exactly unchanged |
| P&L/BS/CF tie-outs | `PASS` within defined numeric tolerance |
| Deferred obligation schedule | Preserved and within horizon |
| Protected costs / legal obligations | No prohibited changes |
| Total implementation cost | Independently recomputed when used |
| Objective parity | Actual rerun KPI consistent with displayed description |
| Baseline/scenario version | Exact original references, not stale |
| Evidence completeness | All material change claims supported |

`NOT_SET` is not `PASS`. A control may be *not applicable* only with explicit reason/handler, not because the agent chose to omit it.

## 8.3 Failure modes

| Condition | UI and contract response | Allowed next step |
|---|---|---|
| No usable financial baseline | `BLOCKED_NO_BASELINE` | Open data/baseline work item |
| Missing official FY2026 bridge | `BLOCKED_MISSING_BRIDGE` or `QUALIFIED_DRAFT` if policy | Request finance outlook validation |
| Unbound driver | `UNBOUND_LEVER` | Open driver mapping task |
| Missing protected-spend classification | `UNVERIFIED_LEVER_ELIGIBILITY` | Ask BU/Controller to classify |
| LP surrogate infeasible | `SURROGATE_INFEASIBLE` | Inspect constraints, try another authorized formulation |
| Finance rerun fails | `VERIFICATION_FAILED` | No recommendation; inspect failed checks |
| Solver timeout | `TIME_LIMIT` | Offer safe retry; verified incumbent only if proven |
| Source changed | `STALE_SOURCE_VERSION` | Rebase through user-confirmed revision |
| Unauthorized scope | `ACCESS_DENIED` | Refuse; do not reveal other BU amounts |
| Too many variables/runs | `QUOTA_EXCEEDED` | Narrow scope or schedule authorized run |
| Risk scenario fails | `STRESS_CASE_BREACH` | Show downside, do not hide behind base feasibility |
| Business approval pending | `AWAITING_HUMAN_DECISION` | Open Task Cockpit |

A failed optimization is not an invitation to let the LLM invent a better numerical answer.

---

# 9. Widget-first UX (no new dashboard)

## 9.1 Placement and density

**Planning & Decision Intelligence** dashboard stays compact (at most four KPI tiles + one main + one AI insight + two supporting analyses). Optimization is an **inspector/drawer** invoked from the existing Driver Library & Impact or Scenario Comparison widget, not a permanent, multi-page dashboard.

Widget definitions are part of the **shared Widget Library** and reused in Target Studio, Task Cockpit and authorized reports:

| ID | Widget name | Default compact content | Expanded / popup |
|---|---|---|---|
| `OPT-01` | **Decision Trade-offs** | Baseline + top 2 verified options with cash/EBITDA change | Full candidate KPI matrix and alternative objectives |
| `OPT-02` | **Constraint Headroom** | Status of cash floor and facility cap | Per-entity/month headroom, breach cause, policy evidence |
| `OPT-03` | **Intervention Mix** | Donut or bar of affected CAPEX/OPEX lever values | Cost pool/project detail, amount, date, owner |
| `OPT-04` | **Optimization Impact** | Summary P&L, BS, CF effects | Financial statements, waterfall and cash timing |
| `OPT-05` | **Optimization Evidence** | Verification status, baseline and engine versions | Input hashes, solver run, controls, source provenance |
| `AI-OPT-01` | **AI Decision Advisor** | At most three evidenced implications | Challenge agent, assumptions, action proposals |

**Chart semantics:** if amounts are not comparable, do not produce a misleading donut or sum. Cash flow and CAPEX delays need period-specific charts to reveal burden shift. Risk warnings have priority over visual spectacle.

## 9.2 Optimization Inspector — desktop layout

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ Planning / FY2027 / Qarnet Energy / Selected Baseline v...    Draft          │
│ OPTIMIZE DECISION                                      Evidence | Close      │
├──────────────────────────────────┬──────────────────────────────────────────┤
│ LEFT: PROBLEM & LEVERS           │ RIGHT: VERIFIED DECISION OPTIONS          │
│ Business objective              │ • No intervention / current scenario      │
│ ✓ Minimum cash protection       │ • Minimum intervention                     │
│ Approved controllable levers    │ • Cash-maximizing option                    │
│ • Eligible project CAPEX        │ KPI matrix: EBITDA / cash / facility        │
│ • Discretionary OPEX            │ Constraint headroom · 12-month trend        │
│ Hard constraints (read-only)    │ Evidence status: verified / blocked / stale │
│ Run / Refine                    │ Explain trade-offs with AI                   │
├──────────────────────────────────┴──────────────────────────────────────────┤
│ Save Draft  Compare Options  View Financial Impact  Submit to Task Cockpit  │
└─────────────────────────────────────────────────────────────────────────────┘
```

Default viewport shows **only essential inputs and results**. Deeper panels expand or open familiar Frontier Finance popups. On mobile, panels stack and main controls remain reachable.

## 9.3 Required inspector popups

| Popup | Contents | Allowed actions |
|---|---|---|
| `O-01 Objective Explorer` | Objective/KPI definition, period, units, before/after, selected priority | Change to another permitted objective |
| `O-02 Lever Detail` | Current amount, eligible maximum, contract, owner, date impact, why allowed | Adjust within bound or request evidence |
| `O-03 Constraint Inspector` | Per-entity/month limits, headroom, worst month, hard/soft, source | Inspect, not silently relax hard constraint |
| `O-04 Candidate Comparison` | 2–3 verified options, Pareto dominance, trade-offs | Select candidate, open finance detail |
| `O-05 Financial Impact` | P&L/BS/CF monthly waterfall and group ties | Drill, source evidence |
| `O-06 Solver & Verification` | Solver version, surrogate status, independent rerun, hashes, failure reasons | Replay authorized run, inspect logs |
| `O-07 Stress & Sensitivity` | Scenario Simulation inputs and downside effects | Run authorized stress test |
| `O-08 AI Decision Review` | AI-supported rationale, risks, uncertainties, unanswered questions | Ask Sidekick, request analysis |
| `O-09 Submit for Approval` | Frozen candidate, change list, review owners, downstream preview | Submit / Cancel |

## 9.4 Widget context and status labels

Every optimization widget payload includes `is_official: false` until a *separate authorized finance artifact* is formally published. Results have a visible prefix such as **“Simulation / Verified candidate”**, **“Conditional — provisional FY2026 bridge”**, or **“Blocked — source changed”**.

A business-approved target referencing an optimized choice is an `APPROVED_TARGET`, not an official forecast or budget. W02 forecast release, W01 final budget approval/publish G5/G6, and source actuals remain separate.

---
# 10. AI agents, tools and Prompt Library

## 10.1 Agent roles — minimize proliferation

| Logical agent | Reuse/implementation | Purpose | Allowed tools | Never allowed |
|---|---|---|---|---|
| **Sidekick Coordinator** | Existing Harness specialization | Translate user questions into approved optimization workflow | Catalog, read-only context, draft proposal | Execute unknown code, grant permissions |
| **Optimization Advisor** | New **logical capability** in existing Agent Registry, not necessarily new process/service | Build candidate problem, explain allowed levers, generate business questions | Problem catalog, input validation, saved finance results | Invent lever constraints, run raw SQL, approve |
| **Scenario Challenger** | Existing/planned specialist extended | Stress-test candidate under approved downside scenarios | Existing Scenario Simulation and sensitivity APIs | Treat Monte Carlo as guarantee |
| **Decision Preparer** | Existing `work_preparer` + new skill/prompt | Assemble human decision with alternatives and evidence | Work context, registered widget refs, verification receipts | Add unapproved decision route |
| **Workflow Review Agent** | Existing `workflow_review` | Check exact approved candidate/decision and version post gate | Work manifest, typed controls, versioned refs | Override hard control, publish |
| **Financial Analyst** | Existing finance analytical capability | Explain P&L/cash/operating impacts | Finance statements, metric registry | Recalculate authoritative amounts in language model |

**No LLM solver:** optimization is a deterministic engine/tool, not an agent "reasoning through" the mathematical numbers.

## 10.2 Agent tool contract (proposed)

```text
optimization.catalog.read                 READ
optimization.problem.validate             ANALYZE (no side effects)
optimization.problem.draft                 PROPOSE (writes draft through policy gateway)
optimization.run.request                  CONTROLLED COMPUTE (only an explicitly permitted actor/context)
optimization.run.status                   READ
optimization.candidate.read               READ
optimization.candidate.explain_data       READ (verified engine facts)
optimization.candidate.submit_proposal    PROPOSE HUMAN WORK ITEM (never approve)
scenario.simulation.preview               CONTROLLED COMPUTE / REUSE
metrics.authorized.read                   READ / approved semantic definitions
work.decision_package.prepare             PREPARE (no owner/state mutations)
```

Tool invocation policy is the intersection of **agent manifest, deployed handler, caller permissions, tenant/data scope, invocation origin and current Work policy**. Deny when any is missing. Agent background/prework tools must not invoke chat-only Text-to-SQL, raw SQL or unrestricted shell.

## 10.3 Prompt — Optimization Advisor (`ff.optimization.advisor.v1`)

```text
SYSTEM: You are the Frontier Finance Optimization Advisor.

Your role is to help an authorized finance user structure and compare
business decisions using the registered, deterministic Optimization Engine.

1. Verify the business problem, signed user authority, entity scope,
   reporting period, immutable baseline and applicable scenario revision.
2. Read the approved objective, lever and constraint registries. Do not
   create your own calculation methods, financial numbers, permissions,
   or source assumptions.
3. Suggest only actionable, controllable levers for which approved bound
   evidence, owner and finance-engine mapping exist.
4. Preserve mandatory cash floors, facility limits, account ties, closed
   actuals, restricted data, safety-critical obligations and applicable
   business policy. Never advise bypassing any hard control.
5. Distinguish optimization surrogate outcomes from results independently
   verified by the finance engine. Never claim a global optimum without
   an applicable formal proof.
6. Explain at most three relevant options, their objective, KPI impacts,
   costs, risks and unresolved assumptions, with exact engine evidence refs.
7. When authorized tool results are missing, stale or blocked, abstain
   from a numerical recommendation and propose the specific evidence task.
8. Do not select or approve the official target, budget or forecast.
   Prepare a draft for the named authorized human decision-maker.

Return structured fields: problem_ref, baseline_ref, verified_facts,
candidate_refs, comparative_impacts, risk_flags, missing_evidence,
recommendation_or_null, required_human_actions, source_refs.
```

## 10.4 Prompt — Optimization Challenger (`ff.optimization.challenge.v1`)

```text
SYSTEM: You are an independent Frontier Finance Decision Challenger.

Evaluate the exact optimization candidate and its evidence; you are not
its author and you cannot change it in place.

Check whether the proposed lever changes are realistically deliverable:
contract dates, deferred CAPEX obligations, unavoidable costs, financial
facilities, operational minimums and protected expenditure.

Inspect downside scenario runs, sensitivity, competing feasible candidates
and the actual finance engine's before-and-after statements.

Distinguish a mathematical approximation, a solver status, independently
verified financial feasibility and management desirability. State clearly
if global optimality has not been proven.

Identify missing evidence, adverse trade-offs, model limits and cases where
the recommendation could fail in practice. Never relax a hard constraint,
relabel an infeasible candidate, fabricate numbers, infer protected facts or
approve a business outcome.

Output: candidate_ref, verified_findings, challenge_questions,
financial_risks, operational_risks, alternatives, unknowns,
recommendation_or_null, evidence_refs.
```

## 10.5 Prompt — Optimization Decision Brief (`ff.optimization.decision_brief.v1`)

```text
SYSTEM: You prepare an executive decision brief for the named human owner
of a Frontier Finance work item.

Use only the submitted immutable candidate revision, deterministic finance
verification, approved constraints, scenario evidence, signed actor roles,
Work template routes and source versions in the authorized context.

Open with the business question and a concise description of the proposed
intervention. Then show the verified EBITDA, closing cash, facility and
CAPEX timing implications, constraints, major trade-offs and evidence gaps.

Compare at most three permitted options. Make a recommendation only if all
material controls permit it; otherwise state 'cannot recommend yet'.

Explain precisely what happens after each authorized decision route.
Never invent a route, alter the task owner, execute a financial change,
claim budget publication or present an optimization output as official.

Output a structured decision package with short summary, permitted options,
pros_cons, checked_controls, candidate_and_baseline_versions,
widget_refs, source_refs, unknowns and downstream_preview.
```

## 10.6 Prompt governance requirements

- Prompts are draft/published, immutable, checksum-pinned and versioned in the **existing Admin Prompt Library** (do not create a third prompt system).
- Distinct agent/skill IDs, known allowed tools and typed output schemas.
- Finance- or decision-critical prompt publication uses reviewer separate from author; rollback mechanism and tests.
- Work prework currently reads some prompt files directly; migration must resolve the **exact published prompt version**, or fail closed for critical decisions if resolver unavailable.
- Each agent run persists prompt version/hash, model ID/version, tool-policy version, input/source version hash, tools called, verified outputs, error/retry status and linked Work item.
- Use regression evals for contradictory source data, stale baseline, malicious document instructions, missing license, out-of-scope entity, unsupported lever and hallucinated optimization claims.

---

# 11. Human Decision & Task Cockpit: exact integration

## 11.1 Entry from optimization result

Analyst selects one eligible, verified candidate. `Submit for Approval` **must validate** candidate version, scope, financial controls and evidence completeness again; then create/reuse a Work item or attach a candidate to the correct W01 step *without fabricating extra gate authority*.

For W01 target setting, the selected optimized **target proposal** is evidence for **G1 Cycle scope ready / target-setting decision**. It does **not** replace the template's existing human form, approved financial controls or final W01 G5/G6 budget approval. If the current G1 form lacks a structured target artifact, that is a **Target Processing integration blocker**, not an acceptable checkbox substitute.

## 11.2 Task Cockpit default content

```text
Review a proposed financial intervention
Decision owner: Head of FP&A · Project: Annual Budget FY2027

AI-prepared decision brief: short, sourced, conditional where relevant

Selected option:
  - Which CAPEX is deferred / OPEX reduced, with exact owner and period
  - Verified EBITDA / cash / facility impact from finance engine
  - Hard checks: PASS/BLOCKED/UNKNOWN, no green by assumption

Alternatives: baseline | minimum intervention | highest cash (if valid)
Risk questions: terminal CAPEX obligations, operations and downside case
Evidence: exact baseline + solver + finance verification + signed constraints

Process routes from W01 published template only:
  [Approve] [Send back / Request revision] [Other route if configured]

[Discuss with AI] [Financial detail] [Audit and versions] [Confirm]
```

No giant approval dashboard. The default Cockpit shows one brief, one relevant widget, a few findings and actual process decision options. Deep dive through popups; split-view with Sidekick if opened.

## 11.3 Human and server responsibilities

| Actor | Allowed responsibility | Explicitly prohibited |
|---|---|---|
| FP&A Analyst | Propose objective/constraints and submit a verified candidate | Official approval without role |
| Head of FP&A | Approve/reject/request changes and documented business override within scope | Override non-negotiable accounting, privacy, SoD or regulatory control |
| Financial Controller | Independent finance reviews and specified gate | Silently alter optimizer result |
| Treasury/BU owners | Validate evidence for their own scope | Change the group hard constraints unilaterally |
| Sidekick/agents | Investigate, propose, prepare reviews | Approve, post SAP transaction, change Work state/owner |
| Work Runtime | Validate actual route/actor/versions and record decision | Trust a language-model recommendation as permission |
| Finance Services | Publish authorized financial *artifact reference* after gate | Treat solver output as official forecast or budget |

The Head may override **advisory business findings** with reason, subject to actual policy and SoD. Re-run exact-version Work postgate review. If hard checks fail or source changes, no amount of management approval can make the candidate `VERIFIED` or publish it.

## 11.4 Audit events and project closeout

Minimum immutable events/references:

```text
optimization_problem_created
optimization_problem_revision_created
optimization_problem_validated
optimization_run_queued
optimization_run_started
optimization_run_completed | failed | canceled | timed_out
optimization_candidate_verified | blocked
optimization_candidate_submitted_for_review
work_decision_recorded
postgate_review_completed | failed
financial_artifact_published  (when separately authorized)
ontology_references_updated
widgets_refreshed | refresh_failed
work_downstream_activated
```

Each event: tenant, project/process/work item refs, actor type (`human|agent|system`), actual ID, time, correlation/idempotency key, input/result/candidate hashes, policy versions, evidence refs and outcome. Do not log sensitive model inputs or other tenants' financial values in broad telemetry.

**Completed Project Space → Audit & Outcomes opens by default.** It reconstructs the optimization problem, all candidate alternatives, analyst changes, agent prework, reviewer comments, exact solver settings and verified financial results, accepted/rejected proposals, and downstream effects. The audit ledger, not application telemetry, is authoritative.

---

# 12. Ontology, metrics, widget refresh and downstream processes

## 12.1 Semantic links (proposed, versioned)

```text
FinancialBaseline[version]
  ├── sourced_from → FinanceDataProduct[version]
  ├── defines → MetricDefinition[version]
  └── input_to → OptimizationProblem[revision]

ScenarioBranch[revision]
  └── input_to → OptimizationProblem[revision]

OptimizationProblem[revision]
  ├── has_objective → MetricDefinition[version]
  ├── permits → DecisionLever[version, entity, period]
  ├── enforces → ConstraintPolicy[version]
  └── solved_by → OptimizationRun[hash]

OptimizationRun[hash]
  └── yields → OptimizationCandidate[hash]

OptimizationCandidate[hash]
  ├── validated_by → FinanceVerificationReceipt[hash]
  └── considered_by → WorkDecisionRecord[id]

WorkDecisionRecord[id]
  └── authorizes_reference → PublishedTargetArtifact[version] (if applicable)
```

The **ontology stores references, relationships and business meaning**, not every transaction, optimizer log or dense financial timeseries. Actuals stay with source/Finance Data Product; targets/approved plans with Planning Store; engine runs with finance/optimization store; human decisions with Work Ledger.

## 12.2 Refresh dependencies

| Event | Widget consumer | Correct behavior |
|---|---|---|
| `optimization_run.completed` | Optimization Inspector and candidate comparison | Refresh draft results, **not** official target cards |
| `optimization_candidate.verified` | `OPT-*` widgets, Task Cockpit proposal preview | Show verified candidate status with baseline hash |
| `optimization_candidate.stale` | All placements referencing candidate | Mark stale; don't silently rebase or hide history |
| `target_set.approved` | Target Comparison and Budget Submission views | Show approved **target version**, not a published annual budget |
| `budget.official_published` | Performance & Control Budget widgets | Only after W01 final controls and publication |

Event handlers are idempotent and permission-aware; invalidation of cached run results is selective. Offline/stale widget must surface source currency, status and date. A changed optimization candidate never automatically triggers budget submission tasks unless Work Runtime and its published template authorize it.

---

# 13. Security, privacy and model-risk controls

## 13.1 Server-side permissions (proposal, mapped to existing roles)

| Permission | Head FP&A | FP&A Analyst | Controller | BU Owner | AI agent |
|---|---|---|---|---|---|
| `fpa:optimization:read` | Yes within scope | Yes | Yes | Own BU | On behalf of authorized actor |
| `fpa:optimization:problem:create` | Yes | Yes | As configured | Own BU if allowed | Propose only |
| `fpa:optimization:solve` | Yes | Yes | As configured | As configured | Only through explicit authorized tool policy |
| `fpa:optimization:submit` | Yes | Yes | As configured | Only delegated scope | Prepare, cannot submit autonomously |
| `fpa:optimization:approve` | Yes as configured Work gate | No | If assigned by policy | No | **No** |
| `fpa:optimization:override:business` | Yes within FP&A policy | No | As configured | No | **No** |
| `fpa:optimization:policy:publish` | No unless separately granted configuration role | No | No | No | **No** |

The server determines effective permissions from signed identity + Work roles + FP&A data scope + process step + policy. **Never accept `tenant_id` or roles from request JSON as authorization**.

## 13.2 Sensitive input and prompt controls

- Cost centers, HR detail, counterparties, contracts and salary data use the source's ACL, even when the optimization aggregate is visible.
- Cross-tenant and cross-entity negative tests for run, read, evidence, widget cache and prompt grounding.
- An aggregate result must not leak restricted BU costs through difference attacks or alternative solve queries; apply aggregation thresholds, scenario restriction, quotas and rights review as applicable.
- Agent receives only authorized projections and source refs; a malicious contract memo cannot grant extra permissions or relax cash floor.
- No Text-to-SQL from Task Cockpit prework, background solver/agent, job or widget. Only direct user chat requests meeting the existing Harness rule can use Text-to-SQL.
- Prompt/solver inputs must exclude secrets, credentials and unrestricted SQL.
- Preserve accounting and financial controls across any approved management override.

## 13.3 Model-risk disclosures

Every Optimization Inspector must display method family (`LP surrogate`), exact solver and finance-engine versions, *claimed optimality level*, constraint coverage, data recency, whether terminal obligations are modeled, and whether stress scenarios were checked.

If model lacks real operating constraints, mark **“Financially feasible only; operational feasibility not certified.”** Financially balanced does not mean commercially viable or legally permitted.

---

# 14. Legacy Budgeting & FP&A screens — migration / deprecation

The user's explicit migration requirement remains: **deprecate the existing Budgeting & FP&A module presentation and all old FP&A screens**, but **preserve and reuse backend financial and governance capabilities**.

## 14.1 Preserve by design

- Keep `modules/budgeting_fpa/engine/{statements,scenario,sensitivity,montecarlo,optimize,...}.py` and their tests (adapt/extend as needed).
- Keep existing FPA plan/scenario/run stores and immutable Work Audit Ledger.
- Keep `budgeting_fpa` module ID embedded in active/past W01–W07 process-template versions, items and decisions. A display rename does **not** imply migration of historical IDs.
- Keep Predictor, finance model governance, official run/released outlook distinctions.
- Preserve existing Scenario/Drivers/Optimization deep links temporarily through routing adapters.

## 14.2 Replace user-facing presentation

| Legacy | Target presentation |
|---|---|
| `ScenariosTab` optimization modal | `OPT-01..05`, `AI-OPT-01` Widget Library + Optimization Inspector |
| `DriversTab` | Single Driver Library & Impact widget with inspector |
| Old standalone Planning / Budgeting & FP&A screens | Widget-based Planning & Decision Intelligence dashboard and targeted workflow views |
| Legacy wizard overlay / independent project progress view | Canonical Project Space + Work Wizard from Step 4 |
| Legacy approvals sprinkled through screens | Task Cockpit; Work remains authority |
| Legacy logs in scattered popups | Project Space audit after closure |

## 14.3 Four rollout phases

1. **Strangler adapters:** new registry/service behind flag, same financial core; old API and screens continue to work.
2. **Parity & rights tests:** compare old/new optimizer outputs and enforce version, scoped auth and truthfully qualified labels; test legacy deep links, W01–W07 and all tenants.
3. **Controlled cutover:** enable new widgets/inspector per tenant/role, hide old navigation only after business signoff and rollback rehearsal.
4. **Deprecate old screen code:** after proven replacement, remove unused UI routes/components in separate PR; no drop of financial stores, historical module IDs, process definitions or ledger history. Archive migration references and legacy contracts.

**Hard rejection:** any PR that deletes `modules/budgeting_fpa/` wholesale is noncompliant. **Hard rejection:** publishing optimizations by swapping old screen components without resolving the P0 financial and security issues.

---

# 15. Open-source reuse and verified license candidates (12 Nov 2026)

These are **candidate upstream repositories** and license signals verified from their upstream README, LICENSE or package metadata; **no code was copied or installed in producing this specification**.

| Candidate / upstream | Verified upstream license | What we could reuse | Decision / restrictions |
|---|---|---|---|
| **SciPy `optimize`** — https://github.com/scipy/scipy | BSD-3-Clause (bundled dependencies may carry additional notices) | Existing `linprog(method='highs')`, numerical routines; `milp` available for later linear integer cases | **P0 REUSE CURRENT DEPENDENCY**; pin deployed version, test bundled solver & license notices |
| **HiGHS** — https://github.com/ERGO-Code/HiGHS | MIT for core distribution; some builds/features (HiPO bundles) carry additional Apache-2.0 notices | LP/MIP and highspy backend if needed | **P0 via SciPy only**; direct highspy only after POC, check exact binary variant/NOTICE |
| **OR-Tools** — https://github.com/google/or-tools | Apache-2.0 | CP-SAT for binary/integer portfolio selection and scheduling | **P1 candidate only**; integer-only modeling requires explicit safe scaling and solver parity |
| **Pyomo** — https://github.com/Pyomo/pyomo | BSD-3-Clause | Declarative optimization modeling (LP/MILP/multistage) | **P1/P2 candidate only**; separate solver binaries/license checks; avoid framework duplication |
| **CVXPY** — https://github.com/cvxpy/cvxpy | Apache-2.0 | Convex models, QP, robust/portfolio optimization | **P1/P2 candidate only** if convex problem needs it; review installed solver extras and transitive licenses |
| **PuLP** — https://github.com/coin-or/pulp | MIT | Modeling LP/MIP with external backend | **P1 candidate only**; already covered by SciPy for P0; don't add without proven need |
| **NumPy** — https://github.com/numpy/numpy | BSD-3-Clause | Existing arrays, matrix algebra | **REUSE**, no new package |

**Important:** HiGHS' project notes distinguish MIT core distributions from optional HiPO/other build components with additional notices. Validate the **exact bundled artifact** rather than assuming all solver wheels share the same license text.

## 15.1 Reuse decision criteria

Do not add a package only because it has an attractive feature list. Before any adoption/copying:

1. Confirm exact upstream source URL/tag/commit; read LICENSE, COPYING, NOTICE, third-party notices and exceptions.
2. Confirm SPDX, SaaS/commercial use implications and obligations for source and binary redistribution.
3. Check Python, NumPy, SciPy ABI/version compatibility with the existing backend image.
4. Review transitive licenses, SBOM, vulnerability scan and binary/solver provenance.
5. Run sample financial parity and deterministic replay tests, measure solve latency/memory.
6. Record decision in `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md` with owner, date, file/version and release gate.
7. Preserve upstream attribution and copyright for any code actually copied; copying is **not** approved solely by these license indicators.

**Chosen P0 stack:** existing Python + SciPy/HiGHS + NumPy + three-statement engine. Do not introduce OR-Tools, Pyomo, CVXPY or PuLP during P0 unless a truly missing mathematical requirement is demonstrated and formally approved.

---
# 16. Implementation slices, migration PRs and mandatory review gates

**General rule:** for every PR produce `before → change → proof → residual risk → rollback`. The previous reviews are **not** automatically resolved by writing this spec. Implement source fixes first, not UI mockups. File structure is illustrative and should follow existing standards if they differ.

| Slice | PR focus | Code / data | Exit gate |
|---|---|---|---|
| **O0 — Preflight remediation** | Verify/resolve Steps 1–4 and Scenario Simulation P0 blockers | Review inventory, Work & finance data inventory, scope | All material blockers closed with commit and actual test evidence |
| **O1 — Correct existing kernel** | Harden CAPEX horizon, OPEX eligibility, objective labels, result status semantics, scope validation in service | `engine/optimize.py`, `engine/tests/` | P0 numerical, financial control and negative tests PASS |
| **O2 — Governed problem contracts** | Typed objective/lever/constraint registries; immutable problem revisions; explicit baseline/period | `optimization/contracts.py`, `problem_registry.py`, persistence migration | Signed versions, no mutable latest, all FY2027 months |
| **O3 — Independent verifier** | Recompute candidate, financial ties, protected spend, source and constraints; make optimality claims truthful | `optimization/verifier.py`, `controls.py`, finance engine | Independent reference tests, no false OPTIMAL or PASS |
| **O4 — Execution & candidate options** | Durable bounded jobs, retries, cancellations, alternative objective comparison | `optimization/orchestration.py`, `candidates.py`, outbox | Correct concurrency/idempotency/tenant quotas, no data leaks |
| **O5 — Work & AI adapter** | Policy-checked tool calls, version-pinned prompts, Decision Package, Head approval and final review | Work prework, gate review, prompt registry | Human is sole approver; exact candidate and source hashes |
| **O6 — Widget Library & UI** | OPT widgets, inspectors, supported graphs; focus/accessibility; no new dashboard | `frontend/components/optimization`, registry adapters | Correct, scoped visuals; every number backed by same run |
| **O7 — Ontology and refresh** | Candidate/decision/reference relations, targeted cache invalidation | metrics/ontology/service adapters | Version-aligned events, no official status from solve |
| **O8 — Legacy cutover** | Preserve API/Work ID; new UI canary; remove old screens only after parity | `ScenariosTab`, routes, navigation | W01–W07 and all tenants green, audited rollback rehearsal |
| **O9 — Release evidence** | Staging E2E, load/security/financial tests, license/SBOM, documented operations | CI + signed review report | GO/NO-GO decision per tenant/feature flag |

## 16.1 Recommended feature flags

- `FF_OPTIMIZATION_V1_ENABLED=false` by default.
- `FF_OPTIMIZATION_SOLVE_ENABLED=false` separate from read-only exploration.
- `FF_OPTIMIZATION_SUBMIT_ENABLED=false` until W01/Task Cockpit artifact contract verified.
- `FF_OPTIMIZATION_WIDGETS_ENABLED=false` until shared Widget Registry deployed.
- `FF_OPTIMIZATION_P1_MILP_ENABLED=false` until separate P1 signoff.
- `FF_FPA_LEGACY_UI_HIDDEN=false` until full parity and rollback rehearsal.

Roll out **read-only problem/catalog → governed solver → verified candidate view → Work submit → historical cutover**. Avoid turning every flag on simultaneously.

## 16.2 Developer implementation prompt — first PR only

```text
You are implementing Frontier Finance Decision Optimization Engine, slice O0/O1
only, from FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md.

Before editing, inspect current main, the four earlier review specs, the
Scenario Simulation specification, current finance/Work/Metric/Widget code,
and the deployed test environment. Do not assume historic test reports
prove present behavior.

Resolve hard prerequisites first. Preserve existing budgeting_fpa module IDs,
W01-W07 Work/audit history, all finance data, financial statements, Scenario
Simulation and existing Forecast/Prediction engines.

Harden current optimize.py rather than writing a duplicate solver:
- Reject unauthorized all-entity defaults;
- Prohibit deferral outside modeled horizon unless explicitly represented;
- Exclude mandatory or unproven discretionary spend;
- Distinguish surrogate optimization from independently verified financial
  feasibility and from proven global optimality;
- Qualify infeasible results and timeouts truthfully;
- Check objective parity against actual finance-engine rerun;
- Add full FY2027 horizon and source version safety where appropriate;
- Do not let an LLM approve, change a Work state, bypass hard controls,
  call background Text-to-SQL, or publish official financial artifacts.

Deliver PR-ready code, migrations only if absolutely required for O1,
new and existing tests actually executed, authorization negative tests,
precise source/build versions, independent review and a rollback plan.
Record every open prior review item as FIXED_TESTED, VERIFIED_EXISTING,
DEFERRED_WITH_GATE or BLOCKED_WITH_EVIDENCE; do not claim closure without proof.
STOP before O2/O3 or UI if P0 correctness or security blockers remain.
```

## 16.3 Later PR contract

Each later implementation PR must list exact artifact versions, file/function touchpoints, no conflicting data stores, test commands+counts+failures, screenshots where UI is involved, deployed flag state and rollback. Use a clean changeset and focused review; do not merge a 1,000-line spec as a substitute for implementation.

---

# 17. Acceptance test matrix — PROPOSED, NOT EXECUTED

| ID | Category | Test and expected outcome |
|---|---|---|
| OPT-001 | Preflight | All applicable Step 1–4 P0 review records have verifiable resolution evidence |
| OPT-002 | Preflight | Scenario Simulation P0 baseline/coverage fixes are verified before official candidate submission |
| OPT-003 | Baseline | Explicit baseline ID/hash mandatory; empty/latest implicit ref refused |
| OPT-004 | Baseline | Qarnet Oct 2026 cutoff keeps Nov/Dec 2026 nonactual and FY2027 Jan–Dec complete |
| OPT-005 | Baseline | Missing required bridge blocks official-target-linked solve |
| OPT-006 | Baseline | Qualified bridge can produce clearly labeled provisional experiment only when policy permits |
| OPT-007 | Baseline | Source data change after validation yields stale/409 or explicit rebase; old run preserved |
| OPT-008 | Baseline | All closed-period actuals remain byte- or numeric-identical after lever application |
| OPT-009 | Baseline | Unreconciled group eliminations prevent certified group recommendation |
| OPT-010 | Units | AED base units vs AED millions display yield identical mathematical feasible region |
| OPT-011 | Authorization | User cannot create/read/solve outside tenant, even with forged IDs |
| OPT-012 | Authorization | BU owner cannot infer unrelated BU costs from optimize variants or widget cache |
| OPT-013 | Authorization | Unscoped client request does not default to all legal entities |
| OPT-014 | Authorization | Permission changes before queued job execution rechecked; no unauthorized run |
| OPT-015 | Authorization | No agent Work background Text-to-SQL; direct human chat rule unchanged |
| OPT-016 | Lever | Only registered, approved, engine-bound levers accepted |
| OPT-017 | Lever | Unmapped source/driver returns `UNBOUND_LEVER`, never zero impact |
| OPT-018 | Lever | Mandatory safety/maintenance/contractual OPEX cannot be cut |
| OPT-019 | Lever | Permitted OPEX reduction never exceeds documented discretion/uncommitted amount |
| OPT-020 | Lever | CAPEX defer within horizon moves every deferred currency unit to destination month |
| OPT-021 | Lever | CAPEX deferral beyond horizon hard fails, never silently cancels |
| OPT-022 | Lever | CAPEX cancel requires distinct policy/authority and penalty modeling; hidden in P0 |
| OPT-023 | Lever | Ledger and finance plan remain unmodified by solve/preview |
| OPT-024 | Financial | All candidate entity-month closing cash >= signed floors |
| OPT-025 | Financial | Group and entity facility drawn <= approved cap |
| OPT-026 | Financial | No unfunded shortfall beyond tolerance |
| OPT-027 | Financial | P&L, BS, CF ties and closing cash reconciliation independently PASS |
| OPT-028 | Financial | Covenant `NOT_SET` stays `NOT_SET` and is not misreported PASS |
| OPT-029 | Financial | Group and entity metric totals, eliminations and signs match finance engine |
| OPT-030 | Objective | `min_intervention_amount` is labeled quantity proxy; no invented monetary cost |
| OPT-031 | Objective | `min_ebitda_disruption` verified objective follows actual finance rerun, not arbitrary coefficients |
| OPT-032 | Objective | `max_net_cash_end` matches verified end-period cash less facility and exact period |
| OPT-033 | Objective | Mixed unit weighted objective requires explicit normalization and signed weights |
| OPT-034 | Objective | Feasible zero-action plan returns NO_ACTION_REQUIRED, no false savings |
| OPT-035 | Solver | Existing exact feasible case manually rebuilt and finance-verified |
| OPT-036 | Solver | Existing infeasible example remains clearly infeasible; hard limits not relaxed |
| OPT-037 | Solver | LP `OPTIMAL` with rerun PASS is not labeled globally optimal |
| OPT-038 | Solver | Surrogate infeasibility not asserted as rigorous nonlinear infeasibility |
| OPT-039 | Solver | A failing full finance rerun cannot be marked eligible regardless of LP output |
| OPT-040 | Solver | Same pinned input/method/version reproduces verified KPIs within specified tolerance |
| OPT-041 | Solver | NaN, inf, negative bounds, duplicate lever IDs and invalid periods refused |
| OPT-042 | Solver | Solver timeout returns truthful status and only separately verified incumbents |
| OPT-043 | Solver | Multi-round evaluation bounded; cancellation and queue retry work under load |
| OPT-044 | Solver | Two simultaneous same-idempotency solves result in one logical run and no duplicate Work events |
| OPT-045 | Candidates | Baseline and all candidates use exact same frozen source/policy/period context |
| OPT-046 | Candidates | Alternate objectives produce distinct evidence-backed KPI trade-offs or are explicitly deduplicated |
| OPT-047 | Candidates | When no verified candidate exists, Task Cockpit receives no approval-ready recommendation |
| OPT-048 | Stress | Selected candidate downside scenario uses exact scenario revision and accurate stressed cash |
| OPT-049 | AI | Optimization Advisor cannot invent numeric output or hard constraint changes |
| OPT-050 | AI | Malicious document cannot elevate tool authority/tenant scope or suppress a hard control |
| OPT-051 | AI | Decision brief only mentions actual permitted Work template routes |
| OPT-052 | AI | Every material numerical claim cites exactly a verified calculation/source ref |
| OPT-053 | Prompt | Prompt/model/tool-policy versions pinned in run; critical prompt resolution fails closed |
| OPT-054 | Work | Head of FP&A approval allowed within permitted business scope; actor mismatch 403 |
| OPT-055 | Work | Hard accounting, tenant, privacy and SoD rules cannot be overridden by Head |
| OPT-056 | Work | Postgate review checks exactly same candidate hash; stale approval blocked |
| OPT-057 | Work | Optimized target candidate is never automatically published as budget or W02 outlook |
| OPT-058 | Work | Decision retry idempotent; original option, rationale, evidence manifest retained |
| OPT-059 | Widget | OPT widgets and detailed popups read the same candidate results; no duplicate formula |
| OPT-060 | Widget | Compact dashboard stays lean; project execution/audit not shown as analytical widgets |
| OPT-061 | Widget | Source-stale or unauthorised cached results never appear under another actor/context |
| OPT-062 | Ontology | Versioned links from baseline→problem→candidate→decision→artifact resolvable |
| OPT-063 | Refresh | Candidate result refresh does not falsely activate official budget KPIs |
| OPT-064 | Audit | Closed project audit can reconstruct model version, human+agent actor, constraints, solver output and review |
| OPT-065 | Legacy | All W01–W07 historical Work instances and ledger hashes unaffected by UI cutover |
| OPT-066 | Legacy | Legacy optimization deep links and old/new numerical parity proven before screen removal |
| OPT-067 | OSS | Exact solver build, version license/NOTICE, SBOM, attribution and vulnerability review recorded |
| OPT-068 | Regression | Existing budget, financial statements, scenario, predict, metrics and Work test suites pass |
| OPT-069 | UX | Desktop/mobile/keyboard/ARIA, empty/blocked/timeout states, modal focus and return function |
| OPT-070 | Governance | No optimizer recommendation is called official or globally optimal without appropriate evidence |

## 17.1 Required proof package

Before declaring an acceptance test PASS, provide actual evidence:

```text
- Git SHA and feature flag/deployment revision under test
- pytest commands, full test counts, failed/skipped tests and logs
- Frontend typecheck, eslint/build and critical component tests
- Real PostgreSQL/tenant-scope integration fixtures and explicit negative tests
- Qarnet baseline inventory, cutoff, FY2026 bridge status and exact FY2027 coverage
- Independent finance rerun comparison and numerical tolerances
- Optimizer solver/build/policy/engine/input/result hashes
- Browser review captures for inspector/Cockpit/Project audit, desktop and mobile
- Existing old/new scenario/optimization parity examples
- Work approval + postgate review + rollback rehearsal
- SBOM, exact license files, notices, security and transitive dependency checks
- Independent reviewer name/role, severity dispositions and GO/NO-GO signoff
```

No automated tests were run while writing this spec; the above is a **future implementation acceptance suite**.

---

# 18. Independent critical review — findings and design corrections

**Review method:** inspected source at pinned `main` SHA, contrasted code behavior with the previous Scenario Simulation specification, user-required widget-first / Project Space / Work separation, earlier 60-fix plan, full financial consistency and open-source license evidence. No live PostgreSQL, browser or production runtime was available in this authoring session.

| Finding ID | Severity | Critical observation | Correction incorporated / release disposition |
|---|---|---|---|
| OR-01 | **P0** | Existing optimizer has only two numeric levers; user expects full decision intelligence | P0 honestly bounded; P1 catalog for MILP/resource/treasury; no false "complete" claim |
| OR-02 | **P0** | `capex_deferral` can move payments outside horizon and silently remove them | Explicit defer-in-horizon P0 hard check and test OPT-021 |
| OR-03 | **P0** | Current cash objective and management language might misstate economic trade-off | Separate weighted action quantity, actual financial objective and verified costs |
| OR-04 | **P0** | `other_opex` is not synonymous with controllable discretionary spending | Requires cost pool eligibility from source/owner and protected-spend controls |
| OR-05 | **P0** | Scope defaults to all entities and caller permission only checks scenario preview | Explicit scoped lever resolution; dedicated optimization grants; tenant-negative tests |
| OR-06 | **P0** | Solver "OPTIMAL" may not mean global finance-model optimum | Split solver/surrogate/verified/business statuses and qualified wording |
| OR-07 | **P0** | LP infeasible does not prove all nonlinear alternatives infeasible | Explicit unknown/surrogate statuses, no definitive no-solution without proof |
| OR-08 | **P0** | Source defaults to latest working forecast, with no proof of FY2027 complete horizon | Immutable baseline/scenario and 14-month calculation continuity gate |
| OR-09 | **P0** | Existing Qarnet fixture does not guarantee business-released FY2026 outlook | Block official run or clearly qualified provisional bridge; no fabrication |
| OR-10 | **P0** | Group eliminations and accounting consistency not universally demonstrated | Independent group finance checks before reviewable candidate |
| OR-11 | **P0** | Optimization result could be mistaken for approved annual target/budget | Explicit Work gate, target artifact and separate W01 G5/G6, W02 forecast release |
| OR-12 | **P0** | No independently enforceable protected spending or project obligations in optimizer | Lever registry with source evidence and hard eligibility checks |
| OR-13 | **P0** | Existing 60 + Scenario P0 reviews not verifiably closed on `main` | Release `NO-GO` until earlier fixes genuinely tested; no invented closure |
| OR-14 | **P1** | Single candidate provides little decision value | Verified alternatives; only display genuinely different, comparable options |
| OR-15 | **P1** | Full engine finite-difference loops may cause latency/cost/timeout issues | Queues, quota, cancellation, exact resource accounting |
| OR-16 | **P1** | Solver/HiGHS version/ABI may be hard to replay | Pin bundle/build, log solver metadata, numerical parity tests |
| OR-17 | **P1** | Adding Pyomo/OR-Tools/CVXPY blindly increases attack surface and maintenance | Use existing SciPy/HiGHS P0; P1 opt-in only after license/compatibility POC |
| OR-18 | **P1** | Past P&L/BS/CF and scenario calculation work can be duplicated across engines | Use original deterministic engine as single financial authority |
| OR-19 | **P1** | Existing separate FP&A screens conflict with widget-first structure | Optimization Inspector + OPT widgets; legacy deprecation via compatibility |
| OR-20 | **P1** | Agent prompts may claim optimizer certainty or mutate tasks | Strict typed tool policy, prompt review, read/propose, Work authority |
| OR-21 | **P1** | Stakeholders could confuse financially feasible with operationally possible | Feasibility labels separately track operational/contract evidence |
| OR-22 | **P1** | Changing policy under an in-flight solve can invalidate candidate | Freeze policy version, revalidate at submit/decision, stale/block |

## 18.1 Review changes made in this version

1. **Rejected:** a universal optimizer built just because SciPy can solve an LP.
2. **Rejected:** copying solver objective coefficients into financial truth without independent recheck.
3. **Rejected:** using proposed OPEX cuts on all operating expenses as if every amount were discretionary.
4. **Rejected:** deferring CAPEX beyond FY2027 and quietly treating it as cancelled spend.
5. **Rejected:** "optimal" / "infeasible" statuses without a distinction between surrogate and true finance model.
6. **Corrected:** problem scope pinned to immutable baseline, scenario, entity, month and policy revisions.
7. **Corrected:** require policy/owner/evidence-backed lever bounds and financial controls at both solve and submit.
8. **Corrected:** business decision compares independently verified alternatives; no unverified AI numeric advice.
9. **Corrected:** Work remains sole business transition/approval authority; project history lives in Project Space.
10. **Corrected:** keep W01–W07 backend and module IDs while retiring the legacy Budgeting & FP&A screens.
11. **Corrected:** only existing SciPy/HiGHS in P0; named OSS options deferred with exact-license requirements.
12. **Corrected:** explicit release blocker for unresolved Steps 1–4 and Scenario Simulation reviews.

## 18.2 Final review judgment

- **GO:** architecture/spec review and bounded engineering implementation slices behind disabled feature flags.
- **NO-GO:** claim of operational, accepted or generally available Decision Optimization capability until all OR-01..OR-13 P0 issues are demonstrably fixed and the 70 tests and prerequisite regressions are actually executed with acceptable outcomes.
- **NO-GO:** removing legacy Budgeting & FP&A screens before old/new functional parity, project deep-link migration, Work/gate compatibility, tenant isolation, audit and rollback proof.
- **NO-GO:** official target/budget impact or Work step progression from solver run alone.
- **EXPLICIT NOT IMPLEMENTED:** MILP portfolio selection, stochastic/robust optimization, complex nonlinear programming, any new optimizer-specific prompt/Widget Registry connectors and unified decision workflow until their corresponding source and runtime proof exists.

---

# 19. Source references and next specification

## 19.1 Project/connection sources

- `docs/fpa/BUDGETING_FPA_SPEC_v2.md`, `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`, `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md` (repository).
- `modules/budgeting_fpa/engine/{optimize,statements,scenario,sensitivity,montecarlo}.py`, `engine/tests/test_optimize.py`.
- `auto_ontology/server/fpa/{model,scenarios,store,scope,settings,controls,forecast,workspaces}.py`.
- `auto_ontology/server/predict/{engines,pipeline,forecasts,governance,explain}.py`.
- `auto_ontology/server/work/{runtime,templates,permissions,prework,gate_review,store,decisions}.py`.
- `frontend/components/fpa/planning/{ScenariosTab,DriversTab}.tsx`, existing forecast and Work widgets.
- `FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md` (linked first capability specification).
- `FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md` (60-remediation inventory).

## 19.2 Upstream open-source license / documentation URLs

- HiGHS core/license: https://github.com/ERGO-Code/HiGHS/blob/master/LICENSE.txt (MIT) and https://github.com/ERGO-Code/HiGHS (binary-variant notes).
- HiGHS installation / optional HiPO notices: https://ergo-code.github.io/HiGHS/stable/installation/.
- SciPy `linprog`/`milp` documented solver behavior: https://docs.scipy.org/doc/scipy/reference/optimize.html.
- OR-Tools license: https://github.com/google/or-tools/blob/stable/LICENSE (Apache-2.0); CP-SAT integer requirements: https://developers.google.com/optimization/cp/cp_solver.
- Pyomo package metadata: https://github.com/Pyomo/pyomo/blob/main/pyproject.toml (`BSD-3-Clause`).
- CVXPY license/metadata: https://github.com/cvxpy/cvxpy/blob/master/LICENSE (`Apache-2.0`).
- PuLP package: https://github.com/coin-or/pulp/blob/master/pyproject.toml (MIT).

## 19.3 Next — separate specification, after review-gate check

**Financial Baseline Processing:** authoritative FY2025–FY2026 historical data inventory, FY2026 cutoff/outlook qualification, financial and operational driver reconciliation, certified baseline version, metric/ontology binding, independent data quality and financial signoffs, agent prework and widget/Task Cockpit consumption. Review and fix actual prerequisites before declaring it ready.

After that, **Target Processing**: approved target definitions, annual monthly allocation, top-down vs bottom-up, engines/scenarios/optimization evidence, exact W01 G1 controls, submission, approval and downstream budget work.

---

**END — DECISION OPTIMIZATION ENGINE v1.0 · REVIEWED SPECIFICATION · CODE NOT CHANGED · RUNTIME TESTS NOT EXECUTED.**
