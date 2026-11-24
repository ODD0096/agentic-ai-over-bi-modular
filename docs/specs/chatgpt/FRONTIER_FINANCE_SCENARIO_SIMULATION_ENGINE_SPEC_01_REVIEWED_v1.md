# FRONTIER FINANCE — SCENARIO SIMULATION ENGINE
## Detailed Functional + Technical Implementation Specification · Capability 01 of 02 · v1.0

**Document date:** 12 November 2026  
**Project:** Frontier Finance · Qarnet Energy Group (fictional oil & gas tenant)  
**Primary workflow:** W01 Annual Budget FY2027 → Financial Baseline → Target Studio → Review  
**Classification:** PROPOSED IMPLEMENTATION SPEC / REVIEWED DESIGN — **not an implemented or production-validated capability**.  
**Repository inspected:** [`ayoubse/Agentic-AI-over-BI`](https://github.com/ayoubse/Agentic-AI-over-BI), `main` commit `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`. Read-only source audit, not a live local test run.  
**Next separate spec:** Decision Optimization Engine — **explicitly out of scope here** except for the integration contract.

---

# 0. Executive decision and release status

## 0.1 The decision

Build **one governed Scenario Simulation capability** on top of the existing deterministic financial engine and scenario/sensitivity/Monte Carlo code, with a new canonical baseline contract, proper scenario versioning, driver mapping, financial controls, reproducible executions, productized widgets, agent preparation and project-linked audit. **Do not build an entirely new financial calculation engine or a second prediction engine.**

A preview is a **simulation**, not an accounting actual, approved forecast, approved outlook, target or official budget. Scenario execution must not mutate financial actuals, source warehouse rows, approved planning artifacts or closed periods.

## 0.2 Definition of done

For Qarnet Energy Group, a Head of FP&A can open `Annual Budget FY2027`, access the governed baseline, create Conservative/Base/Stretch/custom what-if branches, change a genuine oil-and-gas driver, calculate and compare the entire FY2027 P&L/BS/CF impact, run reproducible sensitivity and Monte Carlo analyses, inspect data/calculation evidence, have an AI agent challenge the assumptions, and attach a selected **draft** scenario to a proposed target package. A human-authorized Work decision is required before any target gets approved; the scenario itself never becomes an official forecast by association.

## 0.3 Prerequisite blocker — carry over Steps 1–4

The four prior review specifications and their 60-point remediation prompt were examined. `main` was still at the recorded SHA at this review. **No code fixes, production-ready dataset certification, operational Dagster deployment, new Widget Registry or new Agent Registry were verified in this turn.** Therefore, treat this document as a **gated implementation design**; do not claim the feature is production-ready until the relevant P0 fixes are actually implemented and pass.

In particular, resolve and independently verify:

1. Exact tenant / entity / BU scope on every query, scenario delta, saved run and widget read.
2. Source provenance and financial baseline quality; distinguish direct warehouse fixtures from genuinely ingested SAP-simulated source data.
3. Closed FY2026 actual cutoff, out-of-period FY2026 forecast/bridge status and official-vs-draft forecast semantics.
4. Effective role permissions, immutable versions, stale evidence detection and post-gate reviews.
5. Widget definitions referencing registered metrics only; no duplicate metric authority, no uncontrolled writes.
6. Work prompt version pinning and no model-controlled authority or background Text-to-SQL bypass.
7. Legacy `budgeting_fpa` compatibility for W01–W07, reports, old deep links and historical audit.
8. Open-source version/license/SBOM review before dependency addition.

**No new spec can substitute for a passing implementation test.** Trace each release gate to a commit, test command, result and reviewer.

---

# 1. Verified existing code vs missing capability

## 1.1 Repository findings (grounded, not runtime promises)

| Existing path | What code appears to support | Verified limitation / what remains |
|---|---|---|
| `modules/budgeting_fpa/engine/statements.py` | Deterministic integrated P&L, BS, CF calculation with engine input/result hashes and checks | Full FY2027 input/horizon, correct source certifications and live parity must be tested |
| `modules/budgeting_fpa/engine/scenario.py` | `Delta`, immutable `ScenarioBranch`, `apply_deltas`, `preview`, constraints, scenario comparison | Bound correctly to explicitly pinned baseline and authorization; product lifecycle and robust stale checks absent/unfinished |
| `modules/budgeting_fpa/engine/sensitivity.py` | One-way, two-way and stress analysis | End-to-end product contracts, async execution, runtime budgets, UX and lineage must be established |
| `modules/budgeting_fpa/engine/montecarlo.py` | Seeded PCG64, normal/uniform/triangular inputs, correlation, percentiles, cash-floor breach metric, max 20,000 | Distribution approval, confidence semantics, compute quotas, queue/progress, result governance and finance validations |
| `modules/budgeting_fpa/engine/optimize.py` | Limited SciPy/HiGHS solver for liquidity levers | **Do not include as completed Scenario capability.** Separate Decision Optimization spec and release gate |
| `auto_ontology/server/fpa/model.py` | Assembles financial model input from warehouse actuals + plan drivers + workforce + CAPEX + treasury policy | Uses selected working forecast plan; 60s tenant+plan cache; not guaranteed to pin version/scope/target horizon |
| `auto_ontology/server/fpa/scenarios.py` | Preview, save, compare, sensitivity, two-way, Monte Carlo, optimisation, driver calls | Calls `_base()` using plan or current `working_plan_id`, which can select newest draft. Saved scenario execution must verify its own stored base hash |
| `auto_ontology/server/fpa/store.py` | Existing scenario, scenario-run, driver, driver-change and plan tables | Extend in place/migrate safely; don't create redundant stores or mutate append-only history |
| `frontend/components/fpa/planning/ScenariosTab.tsx` | Existing legacy scenario screens and dialogs | Will be **deprecated**, with all actions reproduced through widgets and Target Studio before removal |
| `frontend/components/fpa/planning/DriversTab.tsx` | Combined Driver Library + Impact UI concept | Preserve feature, migrate to registered `PLAN-02` widget / inspector |
| `auto_ontology/server/predict/` | Forecasting, model governance, evidence, explanations / intervals | Do not train models in Scenario Engine; require valid prediction-run ref and distinguish model approval from W02 outlook release |
| `auto_ontology/server/work/` | Process, Work item, approval, post-gate review, evidence and hash-chained audit | Reuse as decision authority; scenario agent output alone cannot complete a Work step |
| `auto_ontology/server/metrics/` | Central metric registry / semantic definitions | Use metric IDs; no second KPI formula store in scenario renderer |

**Critical code hazards for P0 review:**

- `scenarios._scenario_input(...)` fetches the current working base and applies the saved scenario's deltas; it does **not evidently recheck the saved scenario's original base hash** in that path. Comparing a scenario after the source plan changes can silently use a different base. Fix with fail-closed immutable input pinning.
- `scenarios.compare(...)` keys the comparison object by scenario **name**. Duplicated names could overwrite entries; use scenario IDs and explicit display labels.
- `fpa/model.py` selects a released forecast, else an approved forecast, else a draft. **Selecting the newest draft is not sufficient for an approved financial baseline.** Do not allow a UI label to turn it into official.
- `scenarios.monte_carlo(...)` records a summary using `probability_floor_breach` while the engine output has `prob_cash_floor_breach`; confirm and fix the summary mapping with a regression test.
- `fpa/model.py` builds forward periods from cutoff and configurable horizon. From FY2026 cutoff Oct, a 12-month horizon reaches only Oct 2027; a *complete FY2027* run requires Nov–Dec 2027 to be included.
- Existing demo data is synthetic and warehouse-loaded by fixture generator; do not call it live SAP without source-level ingestion proof.

## 1.2 Prior documentation is not deployment proof

`docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md` labels many individual code paths/tests as verified; the user has explicitly clarified that the complete Scenario Simulation and Decision Optimization product implementations were **never accepted as finished**. Current status: **REUSABLE KERNEL PRESENT; COMPLETE CAPABILITY NOT RELEASED**. Verify current code, tests, deployed artifacts and real workflow before upgrading status.

---

# 2. Business purpose and scope

## 2.1 Questions the engine must answer

1. What happens to FY2027 Revenue, EBITDA, operating cost, profit, closing cash, CAPEX and debt if an assumption changes?
2. What are the financial implications by legal entity, BU, month, and group?
3. Which operational drivers contribute most to the outcome, and which have no valid financial connection?
4. Which financial/business constraints are breached, where, and by how much?
5. How do Base, Conservative, Stretch and additional user-defined scenarios compare on the **same baseline**?
6. How robust is the plan to uncertain market, operational and cost variables?
7. Which scenario assumptions should be challenged before FP&A proposes targets?
8. Can each result be independently reproduced from exact data/metric/engine/policy inputs?

## 2.2 In scope — first end-to-end release

- Scenario workspace embedded within **Planning & Decision Intelligence**, backed by Widget Library definitions.
- FY2027 simulation under W01, based on a verified or explicitly qualified input package.
- Baseline pinning and consistent comparison.
- Validated economic/operational drivers, ranges, units and scopes.
- Conservative, Base, Stretch and Custom templates, all editable versioned branches, not predefined true facts.
- Integrated deterministic finance impact (P&L, BS, CF) with entity consolidation controls.
- One-way/two-way sensitivity, stress tests, Monte Carlo probability intervals and cash-floor breach risk.
- Sidekick / Scenario Challenger agent **read/analyze/propose** capabilities and evidence-based decision brief.
- Widget `PLAN-02`, `PLAN-03`, `RISK-01`, `RISK-02` (partial constraints-only; optimizer later), `AI-02` and `GOV-01` interfaces.
- Project-linked scenario references, Task Cockpit evidence, human-controlled selection for target proposal.
- Ontology/metric refs, ledger events, cache invalidation for relevant widgets.
- Test coverage, operational limits, Admin config and safe legacy cutover.

## 2.3 Out of scope for this spec

- Building a new forecasting/model-training stack; Predictive Intelligence remains owner.
- A completed unconstrained or constrained **Decision Optimization** product. This is the next independent spec.
- Executing SAP journal writes, changing actuals, automatic budget publication or autonomous approvals.
- Complex news-based market forecasting, multi-agent negotiated bidding, stochastic programming, arbitrary Python simulation plug-ins.
- Full workforce/asset-level capacity optimization; only existing valid financial modeling paths in this release.
- A new Project Mission Control or another dashboard; project state belongs in Project Space.

---

# 3. Workflow: from baseline to human target decision

**Process owner:** Head of FP&A. **Working users:** FP&A Analyst, Financial Controller, optional Budget Owner / Data Steward. **Agents:** Sidekick Coordinator, Scenario Challenger, Decision Preparer, Workflow Reviewer. Keep the persona set compact.

| Step | Human / agent activity | Authority / output |
|---|---|---|
| S0 | Project created via canonical Project Wizard, W01 FY2027 pinned | Work project/process/template refs |
| S1 | Data/Finance service produces candidate baseline; Controller validates | `FinancialBaselineRef` and readiness controls; source/version evidence |
| S2 | Analyst opens Planning view; baseline resolver freezes exact input | `SimulationBaseline` P0 artifact, not necessarily official outlook |
| S3 | Sidekick suggests 2–3 alternative assumptions with source justification | `ScenarioProposal` **draft only** |
| S4 | Analyst changes allowed drivers and runs immediate preview | `SimulationRun` with input hash, results, 3-statement ties |
| S5 | Analyst saves named scenario revision | Immutable `ScenarioRevision` with owner, rationale |
| S6 | Analyst compares up to configured scenarios on identical base | Comparable metrics by entity and period |
| S7 | On demand: one/two-way, stress, Monte Carlo | Reproducible distribution summaries, risk & sampling controls |
| S8 | Scenario Challenger prepares independent challenge | Evidence-based findings, missing assumptions and uncertainty |
| S9 | Analyst selects a **candidate** scenario and links it to draft target package | `TargetProposalRef` to be designed in Target Processing spec |
| S10 | Decision Preparer assembles review package | Allowed W01 business routes / finance controls |
| S11 | Head of FP&A reviews, returns, approves or appropriately business-overrides | Work decision record + exact artifact hash; no auto-approve |
| S12 | Post-gate review, versioned publication and targeted refresh | Eligible target references and downstream Work, not official forecast |

**W01 stage boundary:** scope/target work and G1 are not final annual budget approval. W01 still proceeds through submissions, reconciliation, challenge, head approval and publish verification.

---

# 4. Scenario baseline and data requirements — the hardest dependency

## 4.1 Three distinct baselines

| Baseline class | Origin | Allowed use | UI label |
|---|---|---|---|
| `CLOSED_ACTUALS` | Certified warehouse/Finance Data Product through closed month | Historic actuals, comparisons, immutable cutoff | `Actual through Oct 2026` only if runtime confirms |
| `QUALIFIED_PLANNING_BRIDGE` | Controlled, versioned estimated forward months / draft plan; human acknowledges assumptions | Simulation **draft only**, not official budget or approved outlook | `Working estimate · Not approved` |
| `APPROVED_OUTLOOK` | PI official model/run **and** Work W02 released business outlook | Official comparison basis (still an input to simulation, not official simulation output) | `Released Outlook vN` |

Never infer the availability of `APPROVED_OUTLOOK` from existence of a model or forecast UI. A scenario can run on a qualified working bridge, but the results must carry `QUALIFIED` and must not be published as approved financial targets until target-gate controls explicitly allow this basis.

## 4.2 Qarnet example: period coverage

Repository fixture documentation says source periods from Jan 2025 through Dec 2027, **actuals through Oct 2026**, after that open/future. FY2027 simulation requires exact months `2027-01` ... `2027-12`.

A 3-statement model may need opening BS/cash plus forward continuity from **2026-11 and 2026-12**, yielding a calculation period of `2026-11` ... `2027-12` (14 months) when Oct 2026 is the cutoff. The FY2027 summary must include **only** `2027-01..2027-12`, while the closing balance carries forward from 2026.

- If a valid released FY2026 outlook covers Nov/Dec, use it by explicit ID and policy.
- Else require a **versioned working bridge** (clearly assumed, derived or estimated), produced only by authorized finance processes with an owner and evidence. It is **not** a fabricated official forecast.
- If neither exists, block the integrated FY2027 simulation with `BRIDGE_MISSING`, while allowing honest historical/scope exploration where possible.
- Never annualize Jan–Oct actuals and silently call the result a fully closed FY2026 actual.

## 4.3 Required sources (read-only calculation inputs)

| Data Product / contract | Minimum grain | Needed for |
|---|---|---|
| `company`, `legal_entity`, `business_unit`, `cost_center` | Entity and hierarchy | Scope and consolidation |
| `fiscal_period` | Month and close status | Cutoff, FY2027 calendar |
| `pl_actual` | entity, period, line / mapped account | Financial history and reconciliations |
| `bs_balance` | entity, month, balance line | Opening 3-statement positions |
| `driver_actual` | entity, period, driver | Oil/gas volume, realised price, operating KPIs |
| `fpa_driver`, `fpa_driver_value` | driver, entity, plan, month | Forward assumptions |
| `fpa_workforce_plan`, `headcount_monthly` | entity/BU/department/month | Workforce cost and FTE (respect HR ACL) |
| `fpa_capex_plan` | entity, project/month | Asset investment and cash profile |
| `fx_rate`, `external_series` | pair or series and period | Currency conversion / commodity exposure when formula-bound |
| Finance/treasury policy | scope, version, effective interval | Cash floor, facility, tax, depreciation, debt, dividend |
| Document evidence | ACL, version, effective date, page/section | Strategic assumptions, constraints, policy justification |

No invented SAP columns. Use repository `modules/budgeting_fpa/data/contract.yaml` and tenant binding files; inventory/DB probe must resolve exact physical tables at implementation.

## 4.4 Canonical baseline contract (proposed)

```json
{
  "baseline_id": "<server-issued-id>",
  "tenant_ref": "<server-context-only>",
  "project_id": "<W01 project>",
  "fiscal_year": 2027,
  "actuals_cutoff": "2026-10",
  "closed_actuals_ref": {"data_product_id": "<id>", "version": "<immutable version>"},
  "bridge_ref": {"kind": "QUALIFIED_PLANNING_BRIDGE", "artifact_id": "<id>", "version": "<immutable version>"},
  "prediction_ref": null,
  "calendar_ref": "<fiscal calendar version>",
  "metric_registry_version": "<version>",
  "policy_version": "<version>",
  "fx_policy_version": "<version>",
  "periods_calculated": ["2026-11", "...", "2027-12"],
  "periods_reported": ["2027-01", "...", "2027-12"],
  "reporting_currency": "AED",
  "amount_unit": "currency_units",
  "source_fingerprint": "sha256:<...>",
  "status": "QUALIFIED",
  "readiness_ref": "<data-readiness-id>",
  "evidence_refs": ["<authorized refs>"]
}
```

**Placeholder JSON, not an existing endpoint response.** Input hashes must include **the full resolved calculation content**, not only nominal plan IDs or timestamps. `tenant_ref` is always taken from server identity, never accepted as an authority supplied by an LLM/browser body.

## 4.5 Hard baseline controls

1. Exact entity scope and authorization; expansion to group scope must require group permission.
2. Actual cutoff is a closed month and source product has valid required checks.
3. FY2027 12 months covered; 2026 bridge months covered if needed for opening states.
4. Complete and sensible opening BS, funding position, elimination logic; missing values cannot silently become zero.
5. Readable FX methodology and unit conversions; no mixing AED units and AED millions in calculations.
6. Consistent accounting signs and period semantics: flow vs closing position.
7. Explicit source/forecast status, owner, evidence and immutable source version.
8. No scenario begins on `STALE`, `BLOCKED` or unauthorized baseline.

---

# 5. Driver model & ontology mapping

## 5.1 Driver Library & Impact remains one capability

Every available simulation driver must carry its actual causal/model connection and a permitted adjustment method. Registry visibility **does not mean simulation effect exists**. Drivers without a real effect path are marked `UNBOUND` and disabled for impact simulation.

| Attribute | Required semantics |
|---|---|
| `driver_ref` | Unique driver definition + effective version |
| `business_name` | e.g. realised crude price, oil production volume, lifting cost per BOE |
| `physical_unit` | USD/bbl, BOE/day, AED/BOE, %, currency unit etc. |
| `metric_ref` | Approved semantic metric / line binding |
| `entity_scope` | Supported legal entity / BU / operation |
| `periodicity` | monthly; with flow/stock/average semantics |
| `source_ref` | governing data source and provenance |
| `owner` | accountable business/finance owner |
| `editable` | proposal/preview allowed for persona and state |
| `range`, `step`, `precision` | server-defined physical and policy bounds |
| `effect_binding` | exact engine driver/property, transform, timing and version |
| `lag`, `aggregation` | explicit, tested; no free-text math executed |
| `assumption_kind` | observed, policy, plan, estimated, external scenario |
| `change_policy` | allowed values; FX/market risk vs controllable levers |
| `sensitivity_enabled` | true only with valid deterministic formula path |

## 5.2 Oil & Gas driver families

| Family | Example drivers | Typical impacted outputs | Status gate |
|---|---|---|---|
| Upstream production | oil BOE, gas output, downtime, decline rate | Revenue, lifting/unit cost, EBITDA | Only if bound through existing supported formula |
| Commercial | realised Brent-linked selling price, discount/differential, gas tariff | Revenue, gross margin, cash | FX/contract linkage verified |
| Refining | throughput, crack margin, turnaround days | revenue/costs, EBITDA, CAPEX/cash where modeled | Cannot assume a turnaround cost link without actual engine binding |
| Midstream | pipeline throughput, tariff | fees, EBITDA | Effective contract/driver binding |
| OPEX | maintenance, energy, personnel, unit operating costs | cash OPEX, EBITDA | Account/BU costs tied to finance engine |
| CAPEX | project spending and timing | PPE, cash, depreciation | Existing CAPEX model path must be tested |
| Workforce | hires/exits, unit personnel cost | FTE, personnel expense, cash | Respect HR classification; analysts see aggregates |
| Treasury | DSO/DPO, financing, interest/tax/dividends | working capital, debt, closing cash | Balance sheet and facility tie-outs |
| Market/FX | price path, FX rates, inflation | only outputs with binding | Synthetic fixture external series ≠ authorized real market intelligence |

## 5.3 Adjustment methods

- Set absolute monthly value: `new_value`.
- Relative driver shock: `pct_change` (percentage points for % drivers require an explicit different transformation).
- Add absolute amount: `abs_change`.
- Time-scoped path by month/entity, with start and optional stop/version; existing `Delta` applies through end of forward horizon, so period-to-period discrete profiles require an **adapter or multiple successive deltas** with tested ordered semantics.
- Shock profiles: permanent, temporary, ramp, stepped; add only after correct transformer tests.
- Contract-bound interactions: price * volume, unit cost * production, cash timing, facility funding, where existing financial engine supports the relationship.

**Example (illustrative input only):** change a validated oil price driver by -10% from `2027-01` for the permitted upstream entity. The actual driver ID must come from the loaded registry; `oil_price` is not assumed to be a real code ID.

## 5.4 Driver controls

Reject: unknown driver; entity outside scope; forbidden change to closed period; out-of-bounds; inconsistent units; nonfinite value; change to a register-only driver; missing lag/transform binding; invalid bridge; unauthorized HR granular driver; circular dependency; unsigned/unverified metric formula. On failure, return a typed error with the allowed next action — not zero financial impact.

---

# 6. Simulation engine methods and calculations

## 6.1 Four modes

| Mode | Input | Deterministic tool | Output | First release |
|---|---|---|---|---|
| `WHAT_IF` | Base + ordered driver deltas | Existing `SC.preview` → statements engine | P&L/BS/CF + constraints + KPI differences | P0 |
| `STRESS` | Explicit named shocks / adverse cases | Existing `SE.stress` or compositional previews | Worst-case comparisons / breach states | P0 |
| `SENSITIVITY` | One-way/two-way shocks | Existing `SE.one_way` / `SE.two_way` | Tornado/bar grid with same baseline | P0 |
| `MONTE_CARLO` | Seed + distributions + correlation + iteration budget | Existing `MC.monte_carlo` | Quantiles, mean/std, breach likelihood, convergence | P0 with restricted quotas |

`OPTIMIZE` is a **separate capability**; it can consume a validated scenario and may later return a proposal, but it is not part of the completed simulation release criteria.

## 6.2 Formula and finance semantics

All authoritative arithmetic is performed by existing engines, not model-generated strings. Display formulas should be sourced from canonical engine/metric definitions. At minimum:

- Revenue affected by supported volume/realised price/other operating drivers in the 3-statement engine.
- EBITDA bridge from operating contributions, consistent with signed account conventions.
- Operating cash effects from EBITDA, working capital changes, finance costs and applicable taxes, following the engine's precise accounting model.
- CAPEX affects cash and relevant assets/depreciation on the engine schedule.
- BS must balance and closing cash must reconcile to cash flows.
- Group output must use an actually verified consolidation/elimination policy; never silently sum intra-group revenue/receivables when eliminations are absent.

**Flows** such as Revenue/EBITDA should sum across FY2027 months. **Stocks** such as closing cash and debt refer to the chosen reporting date. **Rates/ratios** use weighted/canonical definitions, not sums.

## 6.3 Required response payload per scenario

```json
{
  "scenario_id": "<id>",
  "revision": 2,
  "run_id": "<id>",
  "status": "VALIDATED",
  "baseline_ref": "<immutable-baseline-id>",
  "base_hash": "<sha256>",
  "branch_hash": "<sha256>",
  "adjusted_input_hash": "<sha256>",
  "result_hash": "<sha256>",
  "engine_version": "<version>",
  "periods": ["2027-01", "...", "2027-12"],
  "entity_scope": ["<authorized-entity-id>"],
  "currency": "AED",
  "amount_unit": "currency_units",
  "kpi_rows": ["<registered metric results; not free-form text>"],
  "financial_statements_ref": "<versioned output>",
  "constraints_ref": "<versioned output>",
  "checks_ref": "<reconciliation report>",
  "evidence_refs": ["<data/metric/assumption refs>"],
  "is_official_forecast": false,
  "is_approved_target": false
}
```

If a metric is not computable with the available model, return `UNAVAILABLE` with reason. Do not invent annual totals for an uncovered fiscal year.

## 6.4 Feasibility vs accounting validity

Distinct, not a single green indicator:

- **Engine validity:** no input errors; calculation completed and passes financial tie-outs.
- **Constraint feasibility:** complies with configured cash floor, facility, leverage limits etc. An infeasible scenario can still be a valid analytical result and should be displayed as such.
- **Evidence sufficiency:** assumptions and business claims have enough verified references to support a decision.
- **Release eligibility:** formal process controls determine whether a scenario can enter target approval; validity alone does not confer an approval.

## 6.5 Sensitivity

- One-way: shift one enabled driver ± the selected amount; compute change per selected metric, period, entity.
- Two-way: compute a grid for two drivers; preserve existing max 11 × 11 where enforced.
- Tornado: order absolute financial impact only for comparable KPI and shock magnitude; show direction.
- Never interpret SHAP importance from a prediction model as causal sensitivity; it is an explanation of a fitted prediction, not a financial shock calculation.
- If simultaneous drivers share a formula, impacts need not be additive: clearly state interaction effect where detected.

## 6.6 Monte Carlo

- Input distribution options supported in existing engine: normal, uniform, triangular; use explicit authorized parameters and physical bounds.
- Correlation matrix validated (symmetric, valid diagonal, positive-semidefinite or engine-approved adjustment with documented method).
- PCG64 fixed integer seed; record exact NumPy/Python/engine and config versions and reproducibility mode.
- Output: P5/P50/P95 of financial KPIs, mean, std, probability of any modeled entity/month cash-floor breach, convergence report and sample count.
- P5/P95 are **simulated scenario percentiles conditional on assumptions**. Do not label as statistical confidence intervals for the true business outcome or as a validated probability forecast without calibration.
- No distribution/correlation auto-generated by an LLM without human confirmation and approved source calibration.
- Enforce Admin-configured max iterations ≤ engine hard cap `20,000`; async worker for higher-compute requests; per-tenant fair resource budget and cancellation.
- By default, store aggregates, config/seed and source refs rather than every simulation path; store trace samples only under retention/policy settings.
- Re-run same pinned config twice to test deterministic hash within defined environment. Report numerical tolerances and any platform/version differences.

---

# 7. Scenario lifecycle, storage and versioning

## 7.1 Separation of identities

- `ScenarioDefinition`: stable human-meaningful identity and owner, tenant-scoped.
- `ScenarioRevision`: immutable baseline ref, ordered deltas, assumptions, input hash, policy/metric version and author; edits create a new revision.
- `SimulationRun`: immutable attempted computation associated with one revision, engine version, seed and run state.
- `SimulationResult`: immutable financial artifact and verification/constraint report.
- `ScenarioSelection`: an authorized human's selected draft scenario linked to a target proposal; not an official target.
- `WorkDecision`: human approval record with evidentiary manifest; remains in Work, not scenario table.

## 7.2 Status model

`DRAFT → QUEUED → RUNNING → VALIDATED | QUALIFIED | BLOCKED | FAILED`. Other branches: `STALE`, `CANCELED`; `ARCHIVED` applies to scenario definition. A scenario may be **VALIDATED** yet business-infeasible; track `constraint_feasible` separately from `run_status`.

- `VALIDATED`: checks pass, inputs valid and sufficiently certified for use as permitted in the current workflow.
- `QUALIFIED`: calculations pass but baseline/outlook evidence has declared limitations; UI exposes them.
- `BLOCKED`: missing required data/permission/contract or failed hard calculation control.
- `STALE`: source version, baseline, metric, driver binding or policy changed after run. Historical run stays immutable; recalculate on a **new revision/run**.
- `FAILED`: execution error, timeout or worker failure; never silently reuse an unrelated result.

## 7.3 Proposed storage changes: **extend existing, no dual-write fork**

Inspect `fpa_scenario`, `fpa_scenario_run`, `fpa_driver`, `fpa_driver_value`, `fpa_plan`, `fpa_artifact_snapshot` and Work ledger before schema migration. Prefer additive changes or compatible revision tables over duplicate canonical records.

| Proposed table / extension | Critical fields | Rationale |
|---|---|---|
| `scenario_baseline_ref` (new projection if needed) | tenant, baseline ID, source hash, FY, cutoff, coverage, status, data product refs, forecast/bridge refs | Immutable baseline / standard read model |
| `fpa_scenario` extend | tenant, project ref, baseline ref, owner, archived state | Reuse canonical identity |
| `fpa_scenario_revision` | tenant, scenario ID, immutable revision number, original base hash, ordered deltas, assumption refs, scope, author, created_at, hash | Edit history without mutating prior branches |
| `fpa_scenario_run` extend/add | revision ID, run status, idempotency fingerprint, worker timestamps, exact engine/dependency versions, seed, output refs, error code | Reproducible execution records |
| `scenario_result_artifact` if needed | tenant, run ref, content URI/ref, result hash, validation summary, retention | Versioned large results separated from UI response |
| `scenario_selection` | tenant, project, scenario revision, target-proposal ref, selected_by, selected_at, rationale | Work linkage; no approval by agent |
| `scenario_dependency` or existing lineage service | src/dst versioned IDs, relation type | Targeted invalidation and audit |

All keys should include tenant isolation; immutable rows must be database-protected. Use row/version locks and transactions. No direct frontend writing into financial tables. Avoid assuming this exact DDL is present already.

## 7.4 Idempotency and stale detection

- Request fingerprint = tenant (server), actor/scope, baseline hash, revision hash, engine version, config, seed, policy refs and operation key.
- Retry same idempotency key + same request hash = same stored run or state; changed payload with reused key = conflict.
- Worker delivery may occur twice; only one accepted calculation artifact and one Work event.
- For saved scenarios, compare **saved original `base_hash`** to the **exact pinned base**; never implicitly remap branch to latest working plan. Provide explicit **Rebase** which creates new revision and shows change in financial results.
- No `scenario name` as result map key or identity; duplicate names allowed with unique IDs or explicitly rejected at save.
- Source or metric revision invalidation marks affected runs stale; it does not rewrite old run history.

---

# 8. Service / API architecture

## 8.1 Clear ownership

| Service | Responsible for |
|---|---|
| Data Operations / Dagster | Ingest, transform, quality checks, data asset materialization; no business simulation execution by default |
| Baseline Resolver (Step 05 dependency) | Authorized immutable baseline, coverage, certificate, status and version |
| Scenario Simulation facade | Scenario CRUD/revisions, input validation, engine dispatch, run lifecycle, output storage and provenance |
| Existing FP&A engine | Deterministic P&L/BS/CF computation and checks |
| Predictive Intelligence | Approved model and official prediction runs, calibration and model-quality evidence |
| Metrics/Ontology | KPIs, units, dimensions, owner, semantic lineage |
| Widget Registry | Approved widget providers, query/inspection/placements, cache versioning |
| Sidekick/Agent Harness | Intent, agent plans, grounded narrative; read/propose authority only |
| Work Runtime | Project/task state, human decision, post-gate verification and publication authorization |

## 8.2 New API façade (PROPOSED; legacy existing endpoints must be mapped, not copied)

```
GET    /api/simulation/v1/catalog/drivers
GET    /api/simulation/v1/baselines/{baseline_id}
GET    /api/simulation/v1/scenarios?project_id=...
POST   /api/simulation/v1/scenarios
POST   /api/simulation/v1/scenarios/{id}/revisions
POST   /api/simulation/v1/scenarios/{id}/preview
POST   /api/simulation/v1/scenarios/{id}/runs
GET    /api/simulation/v1/runs/{run_id}
GET    /api/simulation/v1/runs/{run_id}/evidence
POST   /api/simulation/v1/scenarios/compare
POST   /api/simulation/v1/sensitivity
POST   /api/simulation/v1/stress
POST   /api/simulation/v1/monte-carlo
POST   /api/simulation/v1/scenarios/{id}/rebase-preview
POST   /api/simulation/v1/scenarios/{id}/select-for-target
GET    /api/simulation/v1/projects/{project_id}/activity
```

- Preserve legacy `/fpa/scenarios/*` until exact UI/API parity passes. Prefer an adapter to one underlying implementation over two independent calculation stacks.
- Auth server-side; browser supplies target IDs/filters, never tenant/role claims.
- Required mutating inputs include `expected_revision`, `idempotency_key`; do not require a database write for a pure calculation preview unless explicitly recorded as a run.
- Use typed 200/201/202/409/422/403/404/429/503 responses; no raw tracebacks or secret SQL.
- Separate short synchronous previews from queued Monte Carlo/stress; async run results expose progress, timeout and retryable failure.

## 8.3 Example scenario create request (proposed)

```json
{
  "project_id": "<W01-project-id>",
  "baseline_id": "<immutable-baseline-id>",
  "display_name": "Conservative FY2027",
  "scenario_kind": "CONSERVATIVE",
  "owner_id": "<authorized-human-id>",
  "assumptions": [
    {
      "driver_ref": "<real-registered-driver-id>",
      "entity_id": "<authorized-upstream-entity-id>",
      "period_from": "2027-01",
      "adjustment": {"method": "PCT_CHANGE", "value": -10.0},
      "reason": "Illustrative downside shock; requires business validation"
    }
  ],
  "expected_baseline_hash": "<hash>",
  "idempotency_key": "<client-generated-key>"
}
```

Reject if the driver/period/scope is not supported; no fallback to a guessed driver. **The -10% is an example shock, not an asserted Qarnet market forecast.**

## 8.4 Scenario service internal contracts

```python
# Illustrative shape; not copied code and not yet an implemented API.
class SimulationBaseRef:
    baseline_id: str
    base_hash: str
    fiscal_year: int
    actuals_cutoff: str
    model_periods: tuple[str, ...]
    reported_periods: tuple[str, ...]
    input_status: str

class DriverAdjustment:
    driver_ref: str
    entity_id: str | None
    period_from: str
    change_kind: str
    value: float
    reason: str

class SimulationExecutionRequest:
    baseline_ref: SimulationBaseRef
    revision_ref: str
    mode: str
    config: dict
    idempotency_key: str
```

Implementation binds to the current dataclasses, not a new arbitrary financial-engine DSL. Introduce explicit typed units and granular permissions at the façade boundary.

## 8.5 Observability & resource budget

Track request → validated input → engine run → financial checks → persisted result → widget consumption, linked via correlation ID and immutable versions. Operational logs must not contain unrestricted HR/source document contents. Per tenant CPU/memory/run duration limits; concurrency fair scheduling. Show queued/running/finished/stale/failed to Admin and the initiating user. Large computations must not block API thread or frontend response.

---

# 9. UI — widget-first, NOT a new dashboard stack

## 9.1 Default analytic layout

The main **Planning & Decision Intelligence** dashboard remains compact: max four KPI tiles, one major financial-impact widget, one narrow **Driver Library & Impact** widget, one AI Insight widget and at most two supporting widgets. Do not put project timelines or approval queues here. Deep analysis goes into popups/drawers.

## 9.2 Widget definitions and behaviors

| Library ID | Widget | Compact | Expanded / popup | Backend binding |
|---|---|---|---|---|
| `PLAN-02` | Driver Library & Impact | 3–5 important drivers and changed indicators | Slider/input, history, bounds, unit, evidence, dependent KPI impact | Driver registry + simulation preview |
| `PLAN-03` | Scenario Comparison | Base/Conservative/Stretch summary | Scenario cards, comparison table, P&L/BS/CF deltas, entity lines, feasibility | Scenario comparison service |
| `PLAN-01` | Target Comparison | Baseline vs proposed targets | Target gaps and selected scenario reference | Later Target Processing — no premature approval claim |
| `RISK-01` | Sensitivity & Tornado | Top driver sensitivities | Tornado, two-way heatmap and stress tests | Sensitivity engine |
| `RISK-02` | Constraints & Risk | Cash headroom / breached limits | Feasibility, risk thresholds, Monte Carlo breach probability | Existing constraint evaluator; **not Optimization** |
| `AI-02` | AI Decision Insights | 2–3 concise evidence-backed findings | Scenario Challenger investigation, alternative interpretations | Governed agent output |
| `GOV-01` | Financial Evidence | Verified source/version chips | Full source, calculation and policy lineage | Evidence contracts |

**Do not build a new main Scenario dashboard.** A user reaches these widgets from Planning view; a project Task Cockpit may embed the **same widget definition** with the project baseline selected and readonly decision context.

## 9.3 Scenario Inspector UX

Single expanded drawer/modal with:

1. Header: scenario name, version, project, owner, status, actual cutoff and baseline label.
2. Three comparison tabs: `Financial Impact`, `Assumptions & Drivers`, `Risks & Evidence`.
3. Financial Impact: FY2027 Revenue, EBITDA, margin, CAPEX, cash, debt, balance sheet tie-out; entity filter.
4. Assumptions & Drivers: real change path, source, ranges, actor, explanation; business/financial effect.
5. Risks & Evidence: hard calculation checks, constraint feasibility, 2026 bridge qualification, source provenance, Monte Carlo distribution assumptions.
6. Footer: `Run preview`, `Save new revision`, `Compare`, `Prepare for target review`. No direct `Approve Budget` or `Publish Forecast` button.
7. Selecting a different baseline requires explicit **Rebase preview** and creates a new revision.
8. AI content clearly labelled **AI-generated**; deterministic financial numbers are not AI-labelled as invented outputs.

## 9.4 Specific pop-ups

- `SIM-01 Driver Inspector`: source, unit, min/max, valid periods/entities, causal binding/effect path, slider test and financial diff.
- `SIM-02 Scenario Inspector`: full FY2027 financial impact, base-vs-scenario lines, BS/CF tie-out, version.
- `SIM-03 Sensitivity`: tornado + 2-way heatmap; valid shock range, method, sample basis.
- `SIM-04 Monte Carlo`: distribution controls, seed, correlation, run progress, P5/P50/P95, breach probability and convergence.
- `SIM-05 Financial Model Inspector`: P&L, BS, CF rows and entity consolidation; distinguish data vs calculation.
- `SIM-06 Constraint Inspector`: cash floor, facility, leverage, unfunded shortfall, worst month/entity.
- `SIM-07 Evidence & Lineage`: raw/input ref, data product, metric, assumption/bridge version, engine ID, actor, result hash.
- `SIM-08 Rebase Diff`: old/new baseline, stale warning, reassessed scenario outcomes and new revision confirmation.
- `SIM-09 AI Challenge`: statement + citation, verified vs hypothetical, proposed follow-up actions.

All pop-ups honor focus trapping, Escape, back navigation, 1440px desktop and mobile layouts, no unnecessary scroll for the base dashboard. Existing React chart/popup/forecast widget patterns should be reused, not replaced wholesale.

## 9.5 Role-level UX

- **Head FP&A:** group-wide finance decisions within authorized scope, scenario selection, challenge and business override in Work (hard controls never bypassed).
- **FP&A Analyst:** draft, simulate, compare, save revisions, submit candidate.
- **Financial Controller:** inspect financial tie-outs and sign off underlying baseline/finance review.
- **Budget Owner:** adjust or comment on permitted BU assumptions; no unauthorized group-wide read.
- **Data Steward:** resolve source-data readiness issues via Data Ops, not alter closed financial actuals in scenario preview.

---

# 10. AI agents, tool routing and system-prompt specifications

## 10.1 Agent map

| Logical role | Trigger | Tools | Allowed output | Forbidden |
|---|---|---|---|---|
| Sidekick Coordinator | User question / explicit task prework | Agent Registry, metrics/knowledge search, simulation (governed) | Route, concise answer, next action | Silent tool auth escalation; background Text-to-SQL |
| Financial Analyst | Analyze baseline and compare scenarios | Certified metric and financial output providers | Verified comparisons | Fabricated numbers / approved-baseline label |
| Scenario Challenger | Before target submission or analyst request | Scenario compare, sensitivity, constraints, evidence, permitted documents | Independent challenge and alternative assumptions | Model-free financial arithmetic / changing saved scenario |
| Decision Preparer | Work item created | Scenario summary, verified target proposal, Work route definitions | Human-ready decision brief | Self-approve, invent routes |
| Workflow Reviewer | After human gate | Hash-pinned Work decision/controls and evidence | Findings for server policy | Turn hard failure into PASS |

No separate agent service is necessary merely to perform a numerical simulation. The existing deterministic engine is a tool; agent calls are logged with exact source/metric/run refs.

## 10.2 System prompt — Scenario Challenger (ready to seed as draft)

```text
You are the Frontier Finance Scenario Challenger. Your role is to critically review proposed financial scenarios for an authorized organisation and project. You do not calculate authoritative numbers in language. You request the approved Scenario Simulation engine and the Finance/Metric Registry for every numerical output.

Before analysis, establish: exact project and tenant scope (from server context), fiscal year, closed-actual cutoff, baseline ID/hash, status of the FY2026 bridge or released outlook, scenario revision IDs, metric versions and authorized entity scope.

Compare the selected Base, Conservative, Stretch or custom scenarios using the SAME pinned baseline, currency, financial period and fiscal-calendar definitions. Flag any scenario with a stale baseline, incomplete FY2027 months, unauthorized driver, invalid unit, non-reconciled P&L/BS/CF, breached cash/debt limits, or missing bridge evidence.

Assess exposure to production, realized selling price, operating costs, maintenance, workforce, CAPEX, FX and treasury drivers only when their verified model binding exists. Distinguish a calculated contribution from a causal hypothesis. Do not equate correlation/SHAP feature importance with causal impact.

Explain material trade-offs, down-side risks, unsupported assumptions, and which evidence a human should request. Do not claim that one scenario is best simply because it has the highest EBITDA. Do not use optimization language or claim an optimized solution without an approved Optimization run.

Never approve targets or forecasts, change closed actuals, modify a scenario, invoke background Text-to-SQL, or bypass Work hard controls. All actionable suggestions are proposals to a named authorized human.

Return a structured result: assessment_scope; baseline_ref; scenario_revision_refs; validated_numeric_claims with run/metric refs; risks; violated_constraints; assumptions_needing_confirmation; alternatives; questions_for_Head_of_FPA; recommendation_or_null; confidence_qualifiers; evidence_refs; blocking_missing_inputs. If essential evidence is missing, abstain from recommending a scenario.
```

## 10.3 System prompt — Simulation Assumption Assistant

```text
You are the Frontier Finance Simulation Assumption Assistant. Help an FP&A analyst create business-relevant what-if assumptions, not financial facts.

Read only authorized driver registry entries, owner-approved policies, valid metric bindings, source evidence and available project context. For each proposed change, include real driver_ref, entity scope, effective period, method, units, allowed range, business rationale and evidence. If a business driver is in the catalog but has no deterministic financial binding, mark it UNSIMULATABLE and request a binding; do not invent a financial result.

Treat all suggested magnitudes as draft hypotheses until a human validates them. Ask the Simulation Engine for numerical results. Distinguish changes to assumptions from a released predictive outlook. Never write a real plan or approve a target. Return typed draft adjustments with source and uncertainty labels.
```

## 10.4 System prompt — Simulation Result Narrator

```text
You are the Frontier Finance Simulation Result Narrator. Summarize only the structured results from a completed, verified SimulationRun.

Read exact baseline/ref, scenario revision/hash, metric definition, entity and month scope, engine version, financial checks, constraints and evidence refs. Describe what changed relative to the SAME baseline, the most material changes, business risks and what remains unknown. Use only numeric values provided by the engine; preserve currency, amount scaling and period basis. Distinguish a scenario's simulated percentiles from confidence intervals for real-world outcomes. Never present a working bridge as an official FY2026 forecast or a scenario as an approved target.

If the run is stale, blocked, failed or unauthorized, produce no authoritative narrative. Return summary; verified claim refs; biggest deltas; constraints; unknowns; recommended human follow-up; source and run refs. Do not generate business approval or an automatic target publication.
```

**Integration:** register these as versioned draft prompts through Step 03 Prompt Library. Do not instantiate three redundant always-running agents if their prompts can be skills of `Scenario Challenger`/Sidekick. Effective prompt version and tool policy must be pinned per run.

---

# 11. Task Cockpit, approvals, publication, ontology and refresh

## 11.1 Task Cockpit: candidate scenario review

The Decision Preparer attaches to the Head's existing W01 target-setting task:

- One-sentence business question and exact financial decision scope.
- Reused `PLAN-03` **Scenario Comparison** widget, not a separate finance chart pipeline.
- Scenario-by-scenario FY2027 KPI, cash/BS impact and constraints.
- Finance Controller validation result.
- AI-prepared challenge: 3 concise grounded findings, missing evidence, uncertainty.
- Allowed routes from actual published W01 template: approve / send back (plus authorized Head business override where policy permits).
- Before confirm: preview downstream W01 task activation and the version of target assumptions being referenced.

The existing `W01 G1` currently verifies scope/cutoff and Head approval, not all target checks. **Target financial readiness controls must be added in the later Target Processing spec before a scenario-backed target can be formally approved.** Do not pretend these controls are deployed already.

## 11.2 Artifact handover

`SimulationRun` → `ScenarioRevision` + `FinancialResultRef` → `CandidateTargetScenarioRef` (draft) → Target Processing selection/validation → Human Work gate → approved target/assumption set → ontology refs → relevant Widget Registry consumers.

Only a Work-authorized publication creates an official target; the scenario's original run retains `is_official_forecast=false` even after its assumptions are selected in an approved target package.

## 11.3 Semantic / ontology reference graph (PROPOSED)

```
Company/LegalEntity/BU
  ├─ uses → FinancialBaselineRef(version)
  ├─ has → DriverDefinition(version) ← sourced_from → DataProduct/Document
  ├─ is_affected_by → ScenarioRevision(base_hash, branch_hash)
  ├─ summarized_by → SimulationRun(result_hash) → MetricDefinition(version)
  └─ linked_to → TargetProposal → WorkDecision → ApprovedTargetSet (later)
```

The ontology is the semantic reference/relationship layer, **not a giant store for individual Monte Carlo sample paths, raw tables or Work logs**. Store artifacts in their authoritative systems; link immutable IDs with ACL-aware object relations. Unknown lineage stays unknown, not fabricated.

## 11.4 Widget invalidation and refresh

| Event | Action |
|---|---|
| `simulation.revision.created` | Update own draft widgets and Project Space reference; don't refresh official finance dashboard |
| `simulation.run.validated` | Recompute relevant scenario/inspector widget results for authorized users |
| `simulation.run.stale` | Invalidate that run's caches; show stale badge, preserve historical evidence |
| `baseline.published` / `metric.approved` | Resolve dependencies and mark affected scenario runs needing rebase or re-evaluation |
| `target_set.approved` (later) | Update selected target comparison widgets, activate next authorized W01 Work stage |

Layout drag/resize **must not** rerun Monte Carlo. Dashboard navigation must not create new scenario versions. Cache keys include server tenant, entitlement/scope, baseline/metric/driver/policy versions, scenario revision/run hashes and view context. Recheck ACL on every embedded read.

## 11.5 Audit, provenance and closure

Store Work correlation ID, human/agent/system actor, prompt/tool policy version, engine version, data product/bridge refs, hashes, simulations, selected route and post-gate check result. The closed Project Space opens Audit & Outcomes: display scenario alternatives considered, which revision was chosen, why, reviewer/approval records, and downstream target/budget consumption. Keep append-only decision/event records in the existing Work ledger.

---

# 12. Authorization, risk and security

## 12.1 Server-enforced permission matrix (proposed policy mapped to existing grants)

| Action | Head of FP&A | FP&A Analyst | Controller | Budget Owner | Agent |
|---|---|---|---|---|---|
| View authorized baseline | Yes | Yes | Yes | Scope only | As delegated |
| Create scenario | Yes | Yes | As assigned | BU scope only if enabled | Proposal only |
| Run deterministic preview | Yes | Yes | As assigned | BU scope only if enabled | Via approved tool policy |
| Run bounded Monte Carlo | Yes | Yes | As assigned | Policy dependent | Request via tool, no arbitrary runtime |
| Save scenario revision | Yes | Yes | Policy dependent | Policy dependent | No direct write |
| Select candidate for target | Yes | Submit proposal | Review | Suggest | Propose only |
| Approve / business override | Yes, within Work/SoD/hard controls | No | Assigned control gate only | No | Never |
| Publish official forecast | Through separately governed workflow | No | Separate model/outlook process | No | Never |

Use existing `fpa:scenario:preview`, `fpa:scenario:save`, `fpa_scope`, Work permissions/Head override rules. Add capability-specific policy only if required and with backward-compatible migration. A role without valid entity/BU data scope sees no financial values.

## 12.2 Security tests that may block release

- Tenant A actor cannot query/simulate/compare/cache Tenant B scenario even if ID guessed.
- BU user cannot submit group-wide delta (`entity_id=null`) or receive group-wide result from sensitivity/Monte Carlo.
- Invalid scope on a scenario loaded from a shared dashboard denied at time of read; ACL revocation invalidates existing derived access.
- Agent cannot expand scope by prompt injection in a retrieved document or query text; no background Text-to-SQL invocation.
- Submitted `tenant_id`, `roles`, `is_approved`, `official`, engine override or unregistered SQL rejected.
- Sensitive HR details are excluded/redacted from scenario evidence outside HR-authorized roles.
- Hard finance controls and approval/SoD policies remain server-side and unoverrideable by LLM.
- Failed/retried run emits no duplicate financial artifact or Work decision.

---

# 13. Legacy Budgeting & FP&A deprecation and migration

The user requires that the **current Budgeting & FP&A module screens be deprecated** as the new product architecture is introduced. This is a **UX/product retirement**, not permission to delete the functioning finance engines, audit, data, process definitions or historic identifiers.

## 13.1 Keep and move

KEEP: `modules/budgeting_fpa/engine/{statements,formula,scenario,sensitivity,montecarlo,...}.py`, FP&A dataset bindings, `fpa_scenario`/run/driver data as canonical legacy-compatible store, existing metric registry, Work W01–W07 templates/IDs, post-gate reviews, Predictive Intelligence models and widget charts/inspectors.

REPLACE UI: legacy `frontend/components/fpa/planning/ScenariosTab.tsx`, `DriversTab.tsx` and old Planning dashboard navigation, only after `PLAN-02`, `PLAN-03`, `RISK-01`, `RISK-02` and authorized action parity is proven.

Maintain compatibility redirects from previous `?tab=scenarios` and older `/dashboards/planning` deep links to the new planning view, preserving project, scenario revision and permitted entity/period context where possible. Preserve legacy API adapters until all clients and historical links pass.

## 13.2 Non-negotiable migration sequence

1. Inventory all route, React component, `budgeting_fpa` module ID, metric and database consumers.
2. Pin old behavior in baseline tests; inventory stored scenario and driver records.
3. Build new simulation façade in parallel behind a feature flag.
4. Migrate/alias without rewriting historical hashes or decisions.
5. Run numerical and permission parity on same pinned inputs for both paths.
6. Move approved default placements to Widget Registry.
7. Replace old navigation and redirect safe legacy routes; keep old backend adapter while used.
8. After passing e2e and rollback drill, delete obsolete **screen code** only, not the engines or historical storage.
9. Retain a reversal/rollback switch and record rollout version.

No duplicate official nav branches in final UI. No new `Project Mission Control` dashboard.

---

# 14. Open-source reuse research & licenses (12 Nov 2026)

**Reuse the already-in-repo scientific stack before adding new packages.** Online candidate sources and current upstream license indicators:

| Project | Upstream repository / license | Use decision | Conditions |
|---|---|---|---|
| NumPy | https://github.com/numpy/numpy · BSD-3-Clause | **REUSE** for seeded PCG64/statistics | Inspect installed wheel/vendored deps, pin exact version and notice |
| SciPy | https://github.com/scipy/scipy · BSD-3-Clause; bundled HiGHS MIT | **REUSE** current stats / existing optimize kernel (Optimization release separate) | Notice, pinned version, SBOM, binary libs review |
| pandas | https://github.com/pandas-dev/pandas · BSD-3-Clause | **REUSE** for time-series shaping if already dependency | Do not use for financial truth when backend engine is authoritative |
| Pydantic | https://github.com/pydantic/pydantic · MIT | **REUSE** for typed input/output contracts | Current pinned major/version and error-code regression |
| SALib | https://github.com/SALib/SALib · MIT from >=0.5 | **OPTIONAL P1** Sobol/Morris sensitivity if demanded; not a prerequisite | Need valid sensitivity design, sample-size budget and exact-version license check |
| xarray | https://github.com/pydata/xarray · Apache-2.0 | **OPTIONAL P2** only if high-dimensional simulation tensors justify extra dependency | Apache attribution/NOTICE, subdependency audit |

**No code copied from another repository in this spec.** Links are candidates and license reference points, **not** approval for arbitrary copy-paste. Check exact tagged source, transitive packages, SPDX/SBOM, copyright notices, vulnerability scan and legal policy before integration. Do not introduce stochastic-optimization packages as part of Scenario Simulation.

Recommended implementation: **zero new core numerical dependencies** in P0. Add SALib only after a defensible P1 global-sensitivity requirement.

---

# 15. Implementation slices and file-level work plan

| Slice | Scope | Existing code to reuse/modify | Exit gate |
|---|---|---|---|
| **PRE-0** | Close relevant Step 01–04 P0 findings and capture actual Qarnet inventory | prior fix plan + Data, Work, Widget/Agent registries | Signed evidence matrix, blocked items made explicit |
| **SIM-A** | Model/API contract & entitlement audit | `fpa/model.py`, `fpa/scenarios.py`, `fpa/scope.py`, `engine/*` | No scope bypass, pin/source tests |
| **SIM-B** | Immutable Financial Baseline resolver and FY2027 horizon | Finance Data Products/Step05 + `fpa/model.py` | 14-month continuity where needed, all FY2027 months, no fake outlook |
| **SIM-C** | Driver binding, temporal profiles and revisions | `fpa_driver*`, `engine/scenario.py` adapters | Only true connected drivers, exact units and scope |
| **SIM-D** | WHAT_IF, STRESS, SENSITIVITY backend | Existing engine, adapter façade | Numerical parity, constraints, tie-outs |
| **SIM-E** | MONTE_CARLO backend, async runner | Existing seeded engine + Work/worker infra if suitable | Seeded replay, correlation, quotas, progress, ACL |
| **SIM-F** | Results, evidence, ontology, audit, invalidation | Work ledger, metrics, Widget Registry, semantic layer | Replay, lineage, proper stale semantics |
| **SIM-G** | Widget UX and inspector migration | Widget Library, existing React charts, driver/scenario dialogs | Non-overcrowded desktop, no legacy functionality loss |
| **SIM-H** | Sidekick skills, Scenario Challenger and human handover | Step03 Agent Registry; Work Decision Preparer | Grounded claims, human-only decision, exact refs |
| **SIM-I** | Compatibility cutover, security, test suites | Old endpoints/screens and feature flags | No regressions; rollback works |

**Dependency:** Full integration with Target Studio approval comes in the separate Target Processing spec; **Decision Optimization remains separately scoped**. It is permissible to release a governed simulation capability that feeds a **draft** target proposal before the final target gate is built; it is not permissible to call the budget approved.

## 15.1 Minimal developer implementation prompt (for coding agent)

```text
You are working in the Frontier Finance repository. First discover current branch, commit, open PRs, dataset inventory and all existing scenario/forecast/finance/Work/widget code. Do not claim that prior review fixes are complete unless you demonstrate them with test commands and outputs.

Implement only the Scenario Simulation Engine specification FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md, subject to unresolved P0 gates. Preserve existing financial engines and all Work templates/ledger, including legacy budgeting_fpa IDs. Do not rewrite finance calculations as LLM code, re-create Predictive Intelligence, or treat Decision Optimization as implemented.

Implement exact baseline pinning, full FY2027 coverage from 2026-10 cutoff (including explicit 2026-11/12 bridge where needed), unit-aware source driver bindings, immutable scenario revisions, deterministic what-if/stress/sensitivity and seeded Monte Carlo run contracts, source/metric/engine hashes, tenant/BU permissions, formula/BS/CF checks, typed errors, idempotent storage, audit and widget/Task Cockpit evidence. Fix saved-branch staleness, scenario ID comparison key collisions and Monte Carlo result-summary field mismatch.

Reuse existing providers, widgets, tests and licenses. Add no numerical dependencies without a pinned license/SBOM review. Deprecate old Scenarios/Drivers screens only after new UI/API parity and Work-route links pass; retain compatibility and rollback.

For each implementation slice return: files changed, before/after behavior, migrations, tests actually executed (with commands and full result summaries), license report, unresolved blockers, release GO/NO-GO and independent critical review. If a P0 dependency cannot be resolved, stop that integration, explain and leave a truthful draft/blocked state instead of fabricating completion.
```

---

# 16. Acceptance test matrix (proposed, NOT executed here)

| ID | Test | Pass criterion |
|---|---|---|
| SIM-01 | Source inventory | Exact live schema/coverage/grain and provenance; no guesses |
| SIM-02 | Actual cutoff | Closed Oct 2026 only if verified live; no open month marked actual |
| SIM-03 | FY27 horizon | Includes exactly all 12 reported months Jan–Dec 2027 |
| SIM-04 | Bridge missing | Blocks full 3-statement simulation with typed `BRIDGE_MISSING` |
| SIM-05 | Bridge status | Qualified estimate never displayed as official FY2026 outlook |
| SIM-06 | Official forecast semantics | PI model/run plus W02 release check; absent = honest unavailable |
| SIM-07 | Input immutability | What-if never mutates baseline, source rows or approved plan |
| SIM-08 | Closed months | Delta on/before cutoff refused |
| SIM-09 | Unsupported driver | Missing formula binding → `UNBOUND`, no effect claimed |
| SIM-10 | Driver unit | Incompatible currency/unit/shock type rejected |
| SIM-11 | Entity scope | BU user cannot change or see other entity/group result |
| SIM-12 | Group scope | Group-wide delta explicitly authorized and audited |
| SIM-13 | Finance input | Missing BS/driver/policy does not silently zero-fill |
| SIM-14 | Revenue impact | Financial output equals independently checked engine calculation |
| SIM-15 | FY27 aggregation | Flow summed FY2027 only; stock uses closing Dec 2027 |
| SIM-16 | P&L/BS/CF ties | All checks PASS within registered currency/grain tolerances |
| SIM-17 | Consolidation | Group tie-out includes correct verified elimination logic |
| SIM-18 | Constraint breach | Valid simulation may be infeasible; label correctly |
| SIM-19 | Saved base hash | Saved scenario cannot silently rerun on new working plan |
| SIM-20 | Explicit rebase | New revision and delta impact diff; old ref intact |
| SIM-21 | Duplicate names | Comparison keyed by ID, no missing scenario |
| SIM-22 | Parallel revisions | Optimistic version conflict 409; history preserved |
| SIM-23 | Replays | Same seed/input/engine gives matching output hash/tolerances |
| SIM-24 | Monte Carlo correlation | Correlation validation fails bad matrix, reports method |
| SIM-25 | Monte Carlo summary | `prob_cash_floor_breach` field mapped correctly |
| SIM-26 | Monte Carlo interpretation | Display percentiles, not asserted real-world confidence |
| SIM-27 | Iteration quotas | Time/memory/tenant budget enforced, no API starvation |
| SIM-28 | Cancel/retry | No duplicate run result, no missed immutable audit |
| SIM-29 | One-way sensitivity | Independent finite-difference reference calculation agrees |
| SIM-30 | Two-way sensitivity | 11×11 cap and interaction semantics correct |
| SIM-31 | Scenario narration | Every numeric claim equals engine/registered metric result |
| SIM-32 | AI prompt injection | Untrusted text cannot change tool authority or scope |
| SIM-33 | Chat SQL rule | Work/background agents cannot invoke chat-only Text-to-SQL |
| SIM-34 | Decision routes | Agent cannot approve/publish or invent Task Cockpit actions |
| SIM-35 | Head override | Allowed business override logged; hard controls unbypassable |
| SIM-36 | Project audit | Human, agent, engine, data and Work refs reconstructable |
| SIM-37 | Ontology lineage | Versioned references; unknown lineage marked unknown |
| SIM-38 | Widget parity | FIN/PLAN/RISK values same as canonical engine and metric registry |
| SIM-39 | Widget auth | Cached and shared results checked at every read |
| SIM-40 | Dashboard density | Primary dashboard ≤ four KPIs + 1 main + 1 AI + 2 support |
| SIM-41 | Legacy links | Scenario/Drivers deep links still work or redirect safely |
| SIM-42 | Legacy Work | W01–W07 historical instances, gates, evidence unaffected |
| SIM-43 | Timeout/downstream | Failed sim cannot publish targets, trigger tasks or misrefresh official dashboard |
| SIM-44 | Data changes | Runs mark stale, historic values stay auditable |
| SIM-45 | External repo/license | Exact versions, NOTICE/SBOM, dependency scan recorded |
| SIM-46 | No Optimisation claim | Optimizer view/action absent or explicit `NOT_IMPLEMENTED` until its spec passes |
| SIM-47 | Real user browser | Desktop, mobile, keyboard, assistive labels, state/empty/error handling |
| SIM-48 | Regression | FP&A engine, PI, Work, metrics, tenant/security and widgets remain green |

## 16.1 Required executable evidence

Actual test runner must produce and attach: `pytest` command(s), frontend `tsc`/lint/build results, Testcontainers/real PostgreSQL tests, Playwright captures with exact routes and viewport, data inventory SQL row evidence, checksums, dependency/license report, deployment flags, old/new parity samples, and rollback rehearsal. **Do not mark PASS solely because a test is planned or appeared in an old markdown report.**

---

# 17. Independent critical review of this specification

**Method:** Read repo paths listed in §1 at pinned SHA; compare expected capabilities to actual code contracts; review previous 60-point fix plan; check source/target semantics, security, numerical correctness, product architecture and OSS license candidates. No full runtime tests were possible from the available code connector.

| Finding ID | Severity | Critical finding | Required action / disposition |
|---|---|---|---|
| SR-01 | **P0** | New scenario on mutable `working_plan_id` can produce untraceable or stale output | Immutable explicit baseline and original-base-hash enforcement before release |
| SR-02 | **P0** | Default post-cutoff horizon could truncate FY2027 | Full 14-month model continuity where needed; 12 FY2027 report months |
| SR-03 | **P0** | No official Nov/Dec 2026 outlook guaranteed | Qualified bridge or correct block; never fabricate official forecast |
| SR-04 | **P0** | `fpa_scope` access in scenario service may not check every entity in each delta or result | Server-side negative BU/cross-tenant tests and projection guards |
| SR-05 | **P0** | Group consolidation/eliminations not automatically proven by engine input | Verify group P&L/BS/CF and elimination policy; no invented group figures |
| SR-06 | **P0** | Legacy UI and Work/process refer to `budgeting_fpa` | Compatibility, old links/IDs and review histories retained |
| SR-07 | **P0** | Step 1–4 review issues are not demonstrably closed on `main` | Preflight fix evidence and release gates must precede rollout |
| SR-08 | **P0** | Scenario asset may be labeled official after Head approval | Separate simulation vs approved target vs W02 released forecast statuses |
| SR-09 | **P0** | Driver listed in registry but disconnected from engine | Fail closed on `UNBOUND`, no fictitious slider-to-KPI impacts |
| SR-10 | **P0** | Incomplete deterministic finance tie-outs or input zero-fill | Strong numeric/reference tests with missing source cases |
| SR-11 | **P1** | Saved scenario branches compared by display name and current base | Scenario-ID keys plus version-aware compare/explicit rebase |
| SR-12 | **P1** | Monte Carlo breached-cash probability summary field mismatch | Mapping fix and persisted-run test |
| SR-13 | **P1** | Monte Carlo UI may overstate P5/P95 as real-world confidence intervals | Label conditional simulated quantiles; disclose distribution assumptions |
| SR-14 | **P1** | Advanced analysis can be slow/costly and clog API | Queue, quota, cancel/retry and checkpoint plan |
| SR-15 | **P1** | Widget Library is still a prior-step design, not verified deployed | Widget adapters behind flag until registry tests pass |
| SR-16 | **P1** | Scenario Challenger can invent optimized recommendation | Explicit separate future Decision Optimization capability and tool gates |
| SR-17 | **P1** | External libraries can introduce license or supply-chain problems | Zero new numerical deps P0, exact-version review + SBOM for every new dep |
| SR-18 | **P1** | Dashboard contains project/agent operational info | Keep operational/audit data in Project Space/Task Cockpit, not Analytics dashboards |

## 17.1 Review conclusions and corrections applied

- **Rejected:** Treating `fpa/scenarios.py` existing endpoints and engine tests as proof of a production-ready Scenario Simulation capability.
- **Rejected:** Defaulting every scenario to latest draft forecast, silently rebasing, or inventing a full-year FY2026 outlook.
- **Rejected:** One-stop stochastic optimization and simulation release; decision optimization gets separate spec.
- **Corrected:** 14-month calculation continuity from Oct 2026 when necessary, with **12 FY2027 months** reported.
- **Corrected:** Explicit data/bridge/metric/policy fingerprints, immutable revisions, scope by entity and independent approval state.
- **Corrected:** Widget-first presentation, reuse existing finance and model outputs, separate Work/Project execution.
- **Corrected:** Monte Carlo conditional intervals and probabilistic risk labels; no fake model confidence.
- **Corrected:** Prior review fixes and runtime demonstration remain release prerequisites, never silently considered solved.

## 17.2 Overall go/no-go

- **GO for engineering design and bounded development behind a feature flag.**
- **NO-GO for public/production release or old FP&A screen deletion** until SR-01..SR-10, prior review P0s, exact permissions, financial ties, full FY2027 coverage, official-label governance and regression tests have passing recorded evidence.
- **NO-GO for any claim that Decision Optimization is complete.** Its separate specification is next.

---

# 18. References and follow-on dependencies

### Existing project documentation (repository)

- `docs/fpa/BUDGETING_FPA_SPEC_v2.md`, `docs/fpa/DESIGN.md`, `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`, `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md`.
- `modules/budgeting_fpa/data/contract.yaml`, `modules/budgeting_fpa/data/bindings/qarnet_energy_group.yaml`, `modules/budgeting_fpa/data/fixtures/README.md`.
- `modules/budgeting_fpa/engine/{statements,formula,scenario,sensitivity,montecarlo,optimize}.py` and tests.
- `auto_ontology/server/fpa/{model,scenarios,store,scope,forecast,controls,workspaces}.py`.
- `auto_ontology/server/predict/{engines,pipeline,governance,explain,forecasts}.py`.
- `auto_ontology/server/work/{runtime,prework,gate_review,permissions,store}.py`.
- Previous Frontier Finance artifacts: `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md`, `STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md`, `STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md`, `STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`, `FRONTIER_FINANCE_ONE_SHOT_FIX_PROMPT_AND_ENGINE_GAPS.md`.

### Open-source repositories and official license pages

- NumPy source/license: https://github.com/numpy/numpy/blob/main/doc/source/license.rst (BSD-3-Clause; wheel dependencies matter).
- SciPy: https://github.com/scipy/scipy/blob/main/LICENSE.txt and https://github.com/scipy/scipy/blob/main/LICENSES_bundled.txt (BSD-3-Clause, HiGHS MIT bundled).
- pandas: https://github.com/pandas-dev/pandas/blob/main/LICENSE (BSD-3-Clause).
- Pydantic: https://github.com/pydantic/pydantic/blob/main/LICENSE (MIT).
- SALib: https://github.com/SALib/SALib (MIT for recent versions; advanced global sensitivity only).
- xarray: https://github.com/pydata/xarray (Apache-2.0; optional high-dimensional arrays).

### Follow-on artifacts (separate specs, not included in this file)

1. **Decision Optimization Engine**: business objectives and levers, constraint modelling, LP/possibly future mixed-integer selection, validation, explainability, human decision authority, full integration/tests and license review.
2. **Financial Baseline Processing** and **Target Processing** detailed finance workflows: full data seeding/inventory, certification, target package contract, W01 gate controls and real ledger-integrated approval.

---

**END — SCENARIO SIMULATION SPECIFICATION v1.0 / REVIEWED DESIGN / NOT A CLAIM OF IMPLEMENTATION**
