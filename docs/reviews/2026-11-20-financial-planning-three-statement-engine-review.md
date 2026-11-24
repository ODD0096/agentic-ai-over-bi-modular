# Financial Planning & Three-Statement Engine — Independent Architecture and Code Review

| Field | Value |
|---|---|
| Date | **20 November 2026** |
| Status | **OPEN — static review; no fixes implemented** |
| Repository | [Frontier Finance](https://github.com/ayoubse/Agentic-AI-over-BI) |
| Code baseline | [`416229d2b44995bb2aab18167091c52b0384bf0f`](https://github.com/ayoubse/Agentic-AI-over-BI/commit/416229d2b44995bb2aab18167091c52b0384bf0f) — `main` at start of review |
| Primary scope | `modules/budgeting_fpa/engine/statements.py`, `auto_ontology/server/fpa/model.py`, `data.py`, `plans.py`, `scenarios.py`, `controls.py`, `scope.py`, `overview.py`, `tiles.py`, `router.py`; Work W02 and Sidekick integrations |
| Prior reviews | [Variance Engine](2026-11-20T1655Z-variance-engine-review.md), [Predictive Forecasting Engine](2026-11-20-predictive-forecasting-engine-review.md) |
| Verification level | GitHub source inspection and test-source inspection, independent arithmetic reasoning. **No repository tests, integration tests, database operations, Docker or browser runs were executed.** |
| Changes | **Documentation only**; no application source code changed |

> **Evidence classification:** `CONFIRMED IN CODE` indicates that the described code path exists; it does not demonstrate that a customer experienced an incorrect financial result. `CONDITIONAL` denotes a particular dataset, role, configuration or deployment state is necessary to trigger the problem. `NOT VERIFIED` means actual runtime/business impact remains unmeasured. `PROPOSED` identifies a remediation, not a delivered change. Previous `VERIFIED_RUNNING` test reports are historical evidence, not fresh tests run during this review.

## 1. Executive assessment

The integrated planning engine is real and more developed than a calculation mockup. It computes forward P&L, balance sheet, cash flow, workforce, financing and group aggregations; rejects incomplete required forward drivers, protects closed periods, computes explicit shortages instead of funding plugs, supports typed policies and hashes, handles group cash pooling and explicit elimination rules, and checks balances, cash movements and FTE roll-forwards. The FP&A platform also implements scope-aware routes, plan drafts, scenarios and Work gates.

**The largest problems are at the boundary of source data, plan versioning and consumer access**, rather than in the headline three-statement accounting identities. A balanced model can still be financially wrong if required balance-sheet rows are missing, intercompany balances are not eliminated, inputs are not normalized to one currency, or a supposedly released financial plan is recalculated from newer policies/actuals without pinning its original snapshot.

A separate **P0 visibility defect** is present in the planning overview: a limited FP&A user can receive group-level plan metrics despite receiving only a BU/entity scope. Its actual unauthorized-data impact depends on the user's business entitlements and accessible data, but the source omission is confirmed.

**Assessment:** maintain the existing engine; close access and financial integrity P0s and provide independent golden tests. Do not expose the three-statement engine as an unrestricted autonomous-agent tool.

### Finding summary

| ID | Severity | Finding | Source confidence / impact condition |
|---|---|---|---|
| **TS-P0-01** | P0 | Scoped users can see group plan KPIs in the FP&A overview; scenario views also return tenant-wide group summaries without filtering | Confirmed; unauthorized exposure conditional on role/scope |
| **TS-P0-02** | P0 | Missing month-end opening balance-sheet lines are silently materialized as zero | Confirmed; incorrect output conditional on omitted but economically nonzero lines |
| **TS-P0-03** | P0 | Production plan adapter always passes `eliminations=[]` despite engine supporting explicit eliminations | Confirmed; consolidated overstatement conditional on material intercompany activity |
| **TS-P0-04** | P0 | Released FP&A forecast can be recomputed from mutable current actuals/settings rather than the approved as-of input snapshot | Confirmed architectural path; observed post-release drift not yet reproduced |
| **TS-P1-01** | P1 | Multiple functional currencies and FX translation are not explicitly validated or applied in the input adapter | Confirmed missing guard; impact conditional on source binding FX normalization |
| **TS-P1-02** | P1 | Workforce average unit cost and rates are weighted by *cutoff* department FTE, even in future periods with new hires/exits | Confirmed aggregation method; cost distortion conditional |
| **TS-P1-03** | P1 | Model result cache is keyed by `(tenant, plan_id)`, **not by source/input hash**; data cache has a different TTL | Confirmed; stale output conditional on updates and invalidation |
| **TS-P1-04** | P1 | No universal per-line/per-period closed-actual completeness gate at model-read time | Confirmed gap; impact conditional on missing actuals |
| **TS-P1-05** | P1 | Engine `result.ok` is not a hard delivery gate in every forecast/dashboard read | Confirmed; failed financial control can accompany visible KPIs |
| **TS-P1-06** | P1 | W02's official predictive-run check is tenant-wide, not explicitly linked to the released plan's model/spec/run/horizon | Confirmed contract weakness; wrong evidence conditional |
| **TS-P1-07** | P1 | Chief of Staff has no typed three-statement calculation/financial-plan read capability; `forecast.read` and `what_if` route elsewhere | Confirmed tool gap, not an existing data write vulnerability |
| **TS-P1-08** | P1 | Working plan selection prefers any published forecast by creation time, without explicit fiscal year, forecast effective-as-of or user-selected version | Confirmed; stale/inapplicable version conditional |
| **TS-P2-01** | P2 | Cross-engine, multi-entity, mixed-currency and scope-adversarial regression evidence is insufficient | Coverage gap in inspected tests |
| **TS-P2-02** | P2 | Formula and input precision need an explicit independent reconciliation budget by scale/currency | Design hardening; not proof of a numeric error |
| **TS-P2-03** | P2 | No unified versioned three-statement result contract is available to Chief of Staff / Execution Tree | Proposed architectural integration |

**Count: 4 P0, 8 P1, 3 P2 = 15 findings.** Priority is based on potential severity, not evidence of production incidents.

## 2. What currently runs?

```mermaid
flowchart TD
  ERP["Tenant source: GL, BS, fiscal periods, headcount, FX, legal entities"]
  MAP["FP&A ledger data binding → fpa/data.py"]
  PLAN["fpa_plan + fpa_driver_value + fpa_workforce_plan + fpa_capex_plan"]
  SETTINGS["Versioned admin policy: treasury + workforce"]
  BUILD["fpa/model.build_input()"]
  ENGINE["statements.run(ModelInput)"]
  CHECK["bs_balances · cash_ties · fte_rollforward · no_closed_period_change"]
  OUT["ModelResult: entity and group statements + KPI + hashes"]
  API["FP&A Forecast API / Dashboard Overview / Tiles"]
  SC["fpa/scenarios → scenario engine"]
  WORK["W02 human gates → published outlook"]
  ERP --> MAP --> BUILD
  PLAN --> BUILD
  SETTINGS --> BUILD
  BUILD --> ENGINE --> CHECK --> OUT
  OUT --> API
  OUT --> SC
  OUT --> WORK
```

**Key distinction:** this three-statement engine is **not** the Predictive Intelligence forecasting engine. It is not the FP&A Cockpit's separate SQL/driver-based what-if model. It turns actuals and planned assumptions into projected statements. The user-facing product can access all three families, but must not conflate their baselines or provenance.

### 2.1 Core financial method

Source: [`statements.py`](../../modules/budgeting_fpa/engine/statements.py), lines 1–165 and 716–1164.

- **Revenue:** volume × price, or an explicit revenue driver.
- **COGS:** revenue × COGS percentage.
- **Personnel:** monthly average FTE × cost per FTE, benefits and accrued bonus.
- **Working capital:** AR = revenue × DSO/month days; inventory = COGS × DIO/month days; AP = purchases × DPO/month days. Collections and payments follow balance changes.
- **Other expenses:** driver × compounding inflation index.
- **Depreciation:** `(opening PPE + capex/2) × annual depreciation / 12`.
- **Interest:** opening debt/facility balances × annual interest rate / 12.
- **Tax:** positive PBT × tax rate, without tax-loss carryforwards or deferred tax.
- **Cash flow:** signed operating, investing and financing flows; no artificial cash plug.
- **Facility:** shared group limit; draw/repayment in entity order after optional cash pooling.
- **Balance sheet:** rolls cash, working capital, PPE, debt, facility, accrued payroll and equity from opening balances.
- **Group:** sum entities, then explicit balanced elimination rules; margins recomputed from group totals.

Simplifications such as no loss-carryforward, monthly immediate tax payment, constant other assets/liabilities and the configured group-facility priority are disclosed in the code; they should be evaluated for the intended oil-and-gas customer rather than automatically treated as coding defects.

### 2.2 Existing controls to preserve

- `_validate_entity` rejects a non-balancing supplied opening BS and required missing forward inputs (`statements.py`, lines 721–815).
- `_checks` independently produces `bs_balances`, `cash_ties`, `fte_rollforward`, `no_closed_period_change` (`statements.py`, lines 1070–1125).
- `scenario.preview` hashes the current baseline and rejects a mismatched supplied `base_result` (`scenario.py`, lines 402–449).
- Plan editing checks draft status, scope, cutoff and version, and uses database transactions (`fpa/plans.py`, lines 204–256).
- W02 workflow has staged data cutoff, model review, scenario ties, release and monitoring with hard financial controls and post-gate review (`processes/W02_forecast_cycle.yaml`).
- Some dashboard paths correctly withhold group statements when the reader does not have group scope (`fpa/tiles.py`, lines 317–324). Do **not** regress this control when fixing the independent overview path.
- Tests exist for entity/group ties, cash pooling, simulated financing, elimination rules, immutability and W02 workflow. Existence is not a fresh passing test.

## 3. P0 details

### TS-P0-01 — Scope leak in planning overview and group-level scenarios

**Evidence (`CONFIRMED IN CODE`, impact `CONDITIONAL`):**

1. [`fpa/router.py` lines 60–70](../../auto_ontology/server/fpa/router.py) allows `GET /fpa/overview` when the user has `fpa:read` and a nonempty scope.
2. [`fpa/overview.py` lines 19–75](../../auto_ontology/server/fpa/overview.py) includes `budget_owner` among the `planning` audience; `allowed()` requires a role and **any** nonempty scope, not group access. `_planning()` calls `model.kpis(res)` **without** selecting an authorized entity, returning full-group Revenue, EBITDA and Cash series in the overview tile.
3. [`fpa/scope.py` lines 25–75](../../auto_ontology/server/fpa/scope.py) distinguishes `all`, `entities`, `bus`, `cost_centers` and permits restricted BU-only grants.
4. [`fpa/tiles.py` lines 317–324](../../auto_ontology/server/fpa/tiles.py), by contrast, suppresses direct group forecast tiles for `not s.all` — a good pattern.
5. [`fpa/scenarios.py` lines 104–123, 265–288](../../auto_ontology/server/fpa/scenarios.py) receives a `Scope` but does not filter group base KPIs, scenario summaries or comparison data by it. The ordinary Planning tile path calls this method for scoped users.

**Reproduction plan:** create two entities with different revenue; assign a `budget_owner` with only BU Retail. Request `GET /fpa/overview`, then Planning tiles and relevant scenario list. Compare returned `revenue_fy`, `ebitda_fy`, closing-cash and scenario summaries against group/BU values. Only authorized views should be returned. No such test was executed here.

**Business impact:** restricted users can potentially see consolidated forecast totals or other business-unit scenarios outside their authorized data scope.

**Fix:** use one financial read policy across overview, tiles, forecast API and scenario list. Group KPIs require `s.all` (or an explicit approved aggregate entitlement); entity totals require full entity scope; BU-only users receive only separately computed BU facts when supported, otherwise `not_available`. Filter saved scenario metadata by a defined access/scope policy. Never calculate the group result and merely label it “your scope.”

**Acceptance:** negative cross-BU, entity, cost centre and group tests for every surface (including chat and cached insight), with no group numbers in scoped responses. **Status: OPEN; confidence High on omission, runtime exploitation untested.**

### TS-P0-02 — Missing BS lines zero-filled before engine validation

**Evidence (`CONFIRMED IN CODE`, conditional omitted lines):** [`fpa/model.py` lines 75–131](../../auto_ontology/server/fpa/model.py) builds `opening={k: opening.get(entity_id, {}).get(k, 0.0) for k in S.BS_LINES}`. [`statements.py` lines 721–739](../../modules/budgeting_fpa/engine/statements.py) correctly requires every `BS_LINES` key — but because the adapter always inserts each key, the engine cannot distinguish a genuine reported zero from an unprovided source line. The BS tie-out can still pass when both an asset and liability line are missing (or the omitted amounts offset).

**Independent arithmetic illustration, not a repository test:** actual opening AR=100 and AP=100, with all other balances balanced; if both rows are missing in warehouse mapping, the adapter inserts AR=0 and AP=0, preserving `assets == liabilities + equity` even though the opening AR and AP are wrong. Forecast cash collections and supplier payments can then be wrong even while checks pass.

**Fix:** enforce *source coverage* before value defaulting. Distinguish `observed_zero` (actual source row or certified zero), `not_applicable`, and `missing`. Count expected BS accounts/line mappings by entity and period; require a certified zero source or explicit allowed-empty rule. Reject missing cutoff balances and reconcile independently against GL/BS totals.

**Acceptance:** negative tests for one missing line, symmetric missing AR and AP, missing account mappings, missing entity balance sheet and genuine certified zero. No forecast read should label results verified with unproven opening. **Status: OPEN; confidence High.**

### TS-P0-03 — Explicit intercompany elimination rules are never loaded in the production adapter

**Evidence (`CONFIRMED IN CODE`, material error `CONDITIONAL`):** the engine supports `ModelInput.eliminations` and validates balancing by P&L, BS and CF section ([`statements.py` lines 604–690, 1010–1069](../../modules/budgeting_fpa/engine/statements.py)). Test fixtures explicitly exercise a paired intercompany sales/cost/AR/AP/cash-flow elimination ([`engine/tests/test_statements.py` lines 242–266](../../modules/budgeting_fpa/engine/tests/test_statements.py)). But the normal platform adapter [`fpa/model.py` lines 120–135](../../auto_ontology/server/fpa/model.py) **always supplies `eliminations=[]`**. No explicit alternate elimination source or certification of `zero intercompany` was found on this model-read path.

**Independent arithmetic illustration:** subsidiary A sells 100 of goods to subsidiary B; group external revenue must exclude the 100 internal sale. A plain entity sum includes it. A balanced BS check can still pass because consolidation and accounting identity are different requirements.

**Fix:** source intercompany transactions and balanced elimination policies from a governed contract, with entity, counterparty, period, source ledger and currency. Generate/validate elimination rules, hash their exact versions and separately verify gross-to-net group tie-out. If a tenant truly has no intercompany activity, record and check that as a declared control rather than assuming empty.

**Acceptance:** golden group P&L/BS/CF cases with internal sale, loan, dividend, cash pool and unequal entities; reconciliation to independently approved consolidated totals. **Status: OPEN; confidence High.**

### TS-P0-04 — Published forecast is not an immutable financial input snapshot

**Evidence (`CONFIRMED IN CODE`; actual released-run drift `CONDITIONAL`):** [`fpa/model.py` lines 27–35](../../auto_ontology/server/fpa/model.py) picks the latest published forecast first. [`build_input()` lines 55–136](../../auto_ontology/server/fpa/model.py) constructs the input from the *current* closed-actuals cutoff and warehouse facts, *current* mutable driver/workforce/CapEx rows and *current* Admin treasury/workforce policy. `model.run()` caches the computed result only 60 seconds by `(tenant, plan_id)`, then builds inputs again (lines 138–151). [`fpa/controls.py` lines 519–541](../../auto_ontology/server/fpa/controls.py) publishes W02 at G4 by changing plan status, without creating a persisted immutable input/result snapshot in that branch. W02 gate candidate uses a current engine input hash, but the published plan's later reads do not retrieve an immutable pinned input.

**Illustrative reproduction:** release forecast plan F when October is the cutoff and treasury tax rate is X. Later change Admin tax rate or close November; fetch *the same published plan F* after cache expiry. Its engine inputs can change, and its official forward output may change or fail due to missing new horizon drivers. This behavior is implied by code; no live W02 release/after-change E2E was run.

**Business impact:** an approved/published outlook may not remain reconstructible by the exact historical data and policy version that the Head of FP&A approved. Audit, version comparison, committee reports and agents can inadvertently reference a reinterpreted version.

**Fix:** on formal release, persist an immutable snapshot referencing exact cutoff, BS/PL source as-of and vintage, driver/workforce/CapEx inputs, elimination rules, treasury settings version, model engine version, input hash, output hash, checks and actor/review. Present a working/current calculation separately from the released version. New actuals should produce a new working outlook, **not mutate the old released business artifact**.

**Acceptance:** release → change policy or close actuals → previously released values and hashes unchanged; new working plan changes under a new identity; revision and re-approval auditable. **Status: OPEN; confidence High on recompute path.**

## 4. P1 details

### TS-P1-01 — Reporting currency / functional currency mismatch not explicitly governed

**Evidence:** [`data/contract.yaml` and `docs/fpa/DESIGN.md` §3](../../modules/budgeting_fpa/data/contract.yaml) define both company reporting currency and entity functional currency, and source PL/BS row `currency`. The adapter [`fpa/model.py` lines 68–136](../../auto_ontology/server/fpa/model.py) discards row currency and adds amounts across entities directly. It does not consult `fx_rate`, `General.fx_translation_policy` or verify all amounts are already normalized.

**Nuance:** `company.reporting_currency` documentation also says amounts may already be stored in one reporting currency. If bindings guarantee and prove normalization, direct sum is valid. The source contract is not explicit enough to independently establish this across tenants.

**Fix:** require an input contract declaring source/target currency, applied spot/average/closing rates, FX vintage, monetary balance translation versus PL average rates, CTA/equity treatment and rate source. If inputs are already translated, require a data quality/FX certification and enforce it. **Status: OPEN; impact conditional.**

### TS-P1-02 — Workforce unit-cost weights remain anchored to cutoff staffing

**Evidence:** [`fpa/model.py` lines 90–117](../../auto_ontology/server/fpa/model.py) gets department `closing_fte` at the cutoff, then uses `max(fte_cut, 1e-9)` as the weight for every future workforce-plan month. Changes in hires/exits, transfers or departments do not change this weight. The engine itself computes monthly average entity FTE × one aggregated average monthly cost, so new departments with zero opening FTE can contribute almost no influence to the cost average.

**Independent illustration:** Department A has 10 existing FTE costing 1,000 per month. Department B opens with zero FTE, plans 10 new hires at 2,000 each. The cost-per-FTE weighted average is approximately 1,000 instead of reflecting B's new workforce; the entity-level personnel projection can be materially understated.

**Fix:** project department-level FTE and monthly average FTE first, then derive entity total salary, benefits and bonus costs from the projected department weights; use them to feed the three-statement model. Define start-date and partial-month treatment and reconcile all department costs. **Status: OPEN; impact conditional.**

### TS-P1-03 — Cache is not input-version aware

**Evidence:** [`fpa/model.py` lines 138–151](../../auto_ontology/server/fpa/model.py) caches by `(tenant_id, plan_id)` for 60 seconds; no source hash is checked before returning the cached result, despite the docstring saying cached “by input hash.” [`fpa/data.py` lines 23–25 and 75–95](../../auto_ontology/server/fpa/data.py) independently caches source entities for 120 seconds. A few editing routes call `model.clear(tenant)` (notably workforce and driver changes); this does not guarantee immediate refresh for a newly closed period, external warehouse changes, a treasury policy update or every upstream status transition.

**Fix:** key all cache entries by explicit `{plan_content_hash, actuals_snapshot_id, cutoff, settings_version, elimination_hash, engine_version}`. Invalidate with source-change events; expose the snapshot/version alongside results. **Status: OPEN; stale output conditional.**

### TS-P1-04 — Closed actuals coverage has no mandatory per-source completeness contract on every read

**Evidence:** [`fpa/model.py` lines 55–83](../../auto_ontology/server/fpa/model.py) selects up to 12 globally closed periods and aggregates whatever PL/BS rows exist. The engine's `no_closed_period_change` check verifies that supplied actuals were returned unchanged, **not** that expected historical rows are complete. [`fpa/controls.py` lines 80–97](../../auto_ontology/server/fpa/controls.py) has a Work actuals-completeness check for the cutoff, but it requires only at least one PL row per entity plus a balancing BS and is not a universal prerequisite to every dashboard/model read.

**Fix:** introduce a source completeness certificate by period/entity/account with GL control totals, status of late/revised postings, actuals cutoffs and missing/true-zero distinctions. Separate `historical_truth_preserved` from `historical_source_complete`. **Status: OPEN.**

### TS-P1-05 — Some consumer paths display KPIs when engine controls fail

**Evidence:** [`fpa/model.py` lines 138–169](../../auto_ontology/server/fpa/model.py) returns `ModelResult` regardless of `res.ok`; `fpa/router.py` lines 161–185 returns KPIs/statement rows and attaches checks, without refusal on `res.ok == False`. [`fpa/overview.py` lines 61–75](../../auto_ontology/server/fpa/overview.py) exposes KPI values and a label `Engine check failed` when invalid. Formal W02 gates do enforce named controls, so this is a **read/presentation** discrepancy, not proof that failed results can pass a gate.

**Fix:** standardize response statuses `VERIFIED`, `INCOMPLETE`, `FAILED_CONTROL`, `STALE`, `EXPLORATORY`. Material KPI tiles must not present a failed-control number without strong visual restriction and evidence. Agent reads should not call a failed result authoritative. **Status: OPEN.**

### TS-P1-06 — W02 forecast governance does not tie the official predictive run to its specific business outlook

**Evidence:** [`fpa/controls.py` lines 195–205](../../auto_ontology/server/fpa/controls.py) uses `forecast.official_runs(tenant_id)` and passes the check if *any* official predictive run exists, taking the first run. [`processes/W02_forecast_cycle.yaml`](../../modules/budgeting_fpa/processes/W02_forecast_cycle.yaml) requires this as model-policy control at G2; it is not a positive proof of which model/spec/run was used to prepare the current plan.

**Fix:** store and validate an explicit linkage: `business_plan_id → predictive_spec_id → model_version_id → forecast_run_id → data_asof → target/driver mapping → relevant period/organization scope`. If a financial outlook is manually built without a predictive run, require a different authorized policy rather than accepting an unrelated run. **Status: OPEN, cross-system control weakness.**

### TS-P1-07 — The Chief of Staff is not using the three-statement calculation path as a typed capability

**Evidence:** [`harness/sidekick/tools.py` lines 181–201 and 304–323](../../auto_ontology/harness/sidekick/tools.py) exposes `read_forecast` (Predictive Intelligence official forecast), `what_if` (FP&A Cockpit driver-model preview), and generic guarded warehouse SQL. [`harness/sidekick/capabilities.py` lines 53–127](../../auto_ontology/harness/sidekick/capabilities.py) registers `forecast.read` and `scenario.preview`; neither invokes `fpa/model.run()` or `fpa/scenarios.preview()` with a pinned plan. The Chief of Staff and Noura can describe planning work but have no typed way to read or recompute the integrated FP&A statements.

**Fix:** expose read-only `fpa.plan.resolve`, `fpa.statements.read`, `fpa.kpis.read`, `fpa.checks.read` and `fpa.scenario.preview` contracts. All must check user/entity scope and pinned input/result hashes. Plan save/release requires separate Work-gated action contracts, never an AI-only method. This is a **capability integration gap**, not evidence that the financial engine is missing. **Status: OPEN.**

### TS-P1-08 — `working_plan_id` can select an inapplicable old published forecast

**Evidence:** [`fpa/model.py` lines 27–35](../../auto_ontology/server/fpa/model.py) selects the first most-recently-created `kind='forecast'` plan by status priority `published`, then `approved`, then `draft`, with no fiscal-year, as-of, effective-period or scope parameter. Consequently a published plan of an older fiscal year may outrank a current draft if both exist. This can be intentional if the purpose is “last released outlook”, but the UI also calls it **working forecast** and the engine re-reads latest actuals.

**Fix:** define separate `latest_released_outlook`, `working_plan`, `active_cycle_plan`, and `version_by_id` resolvers, each with period/scope/as-of policy. Display status and selection reason. **Status: OPEN.**

## 5. Agent and UI perspective

| User action | Current observed code path | Intended governed behavior |
|---|---|---|
| Open group Forecast dashboard | `/fpa/planning/forecast` → `model.run` for applicable plan; group scope required | Return pinned, verified, version-labeled forward statements |
| Open Planning dashboard | `fpa/tiles.py` → `model.run` only if `s.all` | Keep this group-visibility restriction |
| Open FP&A Overview | `fpa/overview.py` → group `model.kpis` regardless of partial scope | Fix; do not leak group totals in a scoped preview |
| Ask Chief of Staff “latest forecast” | `forecast.read` → Predictive approved runs | Distinguish predictive run from FP&A released outlook |
| Ask for EBITDA what-if | `scenario.preview` → FP&A Cockpit driver model | Do not label it plan-based three-statement scenario unless routed there |
| Change FP&A scenario sliders | `fpa/scenarios.preview` → plan-based three-statement engine | Pin baseline/version, preserve closed actuals, return controls |
| Release forecast via Work | W02 G4 → `fpa/controls.on_passed` | Persist fully immutable plan calculation snapshot + independent signoff |

**Design decision:** dashboards and workbenches may access finance capabilities directly. The Chief of Staff orchestrates read/quality/compare/investigate as needed. Deterministic engines own mathematics; LLMs may draft explanations but cannot create official values.

The proposed Execution Tree should show an actual **FP&A Statement Read** or **Scenario Preview** node with `input_hash`, model version, cutoff, owner scope and check status. Do not show a fictitious autonomous agent if a direct engine call was made.

### Engine response contract — proposed, not implemented

```json
{
  "plan_id": "<id>",
  "plan_status": "draft | approved | published",
  "scope": "<tenant/entity/business-unit>",
  "cutoff": "<YYYY-MM>",
  "horizon": ["<YYYY-MM>", "<YYYY-MM>"],
  "source_snapshot_ref": "<immutable-asof-ref>",
  "settings_version": "<version-id>",
  "elimination_set_ref": "<version-id-or-certified-none>",
  "engine_version": "<version>",
  "input_hash": "<sha256>",
  "result_hash": "<sha256>",
  "checks": [{"control_id": "bs_balances", "status": "PASS | FAIL"}],
  "verification_status": "VERIFIED | INCOMPLETE | FAILED_CONTROL | STALE",
  "outputs": {"pl": {}, "balance_sheet": {}, "cash_flow": {}},
  "evidence_refs": []
}
```

Do not introduce a second general-purpose finance engine to satisfy this contract.

## 6. Independent test plan

The existing `engine/tests/test_statements.py` covers core math including `FIN-03`, `FIN-05`, cash pools, explicit elimination input, determinism and missing forward drivers. `modules/budgeting_fpa/tests/test_fpa_platform.py` exercises tenant warehouse/store/Work integration; some tests use stand-in final agent review. `test_finance_checks_negative.py` creates throwaway databases and deliberately corrupts reconciliations, but requires PostgreSQL. These tests were **read, not run**.

Add the following regression tests and record actual outputs:

| Test ID | Fixture and expected assertion |
|---|---|
| TS-T01 | Two legal entities with different group totals; BU-only role gets no group KPI from `GET /fpa/overview` or scenario cards |
| TS-T02 | BS cutoff omits AR and AP symmetrically; adapter refuses both as missing even if balance equation still ties |
| TS-T03 | Zero AR/AP with certified source rows is accepted; `missing` is not conflated with `0` |
| TS-T04 | Two entities with intercompany revenue, AR/AP, financing and dividend transactions; group P&L/BS/CF tie to an independently computed consolidation |
| TS-T05 | Mixed USD/EUR entity ledger with known average/closing FX rates; group aggregation is converted and labeled correctly or rejected as unsupported |
| TS-T06 | New department with zero cutoff FTE hires a high-cost team; costs follow monthly projected workforce rather than cutoff weights |
| TS-T07 | W02 release of plan F; change tax/treasury policy and close a new month; released values/hash never change |
| TS-T08 | Modify driver or source after model cache warm-up; return a new version/snapshot or mark response stale, never silently use old values |
| TS-T09 | Remove one historical actual line/period; source completeness gate fails even when `no_closed_period_change` passes |
| TS-T10 | Inject FTE/cash/balance failure; read API, Overview and Chief of Staff mark outputs failed/unavailable; release gate blocks |
| TS-T11 | W02 G2 given unrelated official predictive run for another KPI/period; reject its use as proof for the planning version |
| TS-T12 | Chief of Staff asked for P&L/BS/CF forecast; invokes exact scoped plan calculation contract, not a generic SQL reconstruction or Cockpit what-if |
| TS-T13 | Budget/workforce/CapEx scenario output stable across read/preview/save, engine hash and Work gating |
| TS-T14 | Partial and full tenant data bindings (`ledger` only, `cockpit` only, both) show correct readiness and no cross-part mix |

**Suggested commands to execute in the developer environment (not run during this review):**

```bash
pytest modules/budgeting_fpa/engine/tests/test_statements.py -q
pytest modules/budgeting_fpa/engine/tests/test_scenario.py -q
pytest modules/budgeting_fpa/tests/test_fpa_platform.py -q
pytest modules/budgeting_fpa/tests/test_finance_checks_negative.py -q
pytest auto_ontology/harness/tests/test_sidekick_reads.py -q
```

Run database tests only against disposable tenant databases and documented local services. Record executed command, pass/fail/skip numbers, finance expected values, trace IDs and source commit. Do not represent prior 2026 verification reports as fresh runs.

## 7. Implementation plan and gates

| Stage | Priority | Scope | Exit criterion |
|---|---|---|---|
| R0 | P0 | Freeze tested code, build adversarial two-entity fixture + true source/FX/elimination ledgers | Independent expected statement values documented |
| R1 | P0 | Fix Group/BU overview and scenario read authorization | All limited-role API tests refuse extra-scope data |
| R2 | P0 | Source BS completeness and missing-vs-zero contract | Tests TS-T02/T03/T09 pass; no false balanced opening |
| R3 | P0 | Intercompany elimination source/version and certified no-intercompany path | Group reconciliation to independent external statement |
| R4 | P0 | Immutable W02 released forecast source/result snapshot | Release-after-update is reproducible and unchanged |
| R5 | P1 | FX rules, workforce costing, active plan resolver and cache versioning | Multi-currency/monthly staffing and stale tests pass |
| R6 | P1 | Consumer gate, related Predictive-run evidence and typed agent tools | Same hashes, status and numbers in API, widgets, Work and chat |
| R7 | P2 | E2E performance, parallel tenants, observability, full regression | Documented executed proofs and readiness decision |

**Dependencies:** continue the [Variance review](2026-11-20T1655Z-variance-engine-review.md) P0 corrections and the [Predictive Forecasting review](2026-11-20-predictive-forecasting-engine-review.md) forecast resolver/quality gates in parallel. Do not let a new unverified agent explanation mask incomplete financial calculations.

## 8. Exit criteria

The review stays **OPEN** until the following are actually demonstrated:

1. Every financial data read enforces tenant/role/aggregate and entity/BU scopes.
2. Every opening balance-sheet line has a source or a certified true zero; a balanced equation alone is insufficient.
3. Consolidation eliminates applicable intercompany activity and explains all residuals independently.
4. Multi-currency inputs are normalized to a declared reporting currency with source/date/policy evidence, or refused.
5. A published forecast is an immutable, reproducible business artifact with versioned cutoff, inputs, policies and validated results.
6. Workforce costs match projected department-level staffing and rates.
7. Actuals completeness, engine tie-outs and business requirements are separately verified, not collapsed into one “PASS.”
8. Preview, report and Chief of Staff return the same pinned financial result under the same scope and plan/version.
9. Stale or failed results are visibly not eligible for official publication.
10. New tests run successfully on an appropriate environment and the outcomes, including failures/skips, are documented.

**Reviewer verdict: OPEN.** The financial calculation core should be retained and improved; the adapter and cross-surface governance boundaries need priority remediation. No application source was changed for this review.

## FF-V-00 reproduction evidence (22 Nov 2026, base `3e7f3038`, fixture 1.5.0) — findings stay OPEN

`modules/budgeting_fpa/tests/test_ff_v00_goldens.py`: the plan adapter (`fpa/model.py`, `fpa/overview.py`) with its
warehouse/store reads stubbed from the Halvard fixture — characterisation of the adapter logic, **not** database
integration evidence. The engine goldens (G08 statements, G09 eliminations in the engine, G10 hashes) PASS. Evidence:
[FF-V-00 verification](../verification/2026-11-22-ff-v00-baseline/README.md).

| ID | FF-V-00 result | Observed vs independent golden |
|---|---|---|
| TS-P0-01 | **REPRODUCED on the real FP&A store** | Cedarline: a Retail-only budget owner sees the group's 111,967,463.57 revenue and 10,905,614.41 EBITDA; Halvard (stubbed): 'Revenue, next 12 months' 400.0, 'EBITDA, next 12 months' 100.0 |
| TS-P0-02 | **REPRODUCED on the real FP&A store** | Cedarline warehouse with one entity's AR/AP rows withheld: loaded as 0.0, no refusal; Halvard (stubbed): HDN AR/AP 0.0 / 0.0 (economically 40 / 40) |
| TS-P0-03 | **REPRODUCED (stubbed only)** | group revenue 400.0 vs 375.0 net of the 25 intercompany sale; Cedarline has no intercompany sale (its cash pool is eliminated through the pool policy) |
| TS-P0-04 | **REPRODUCED on the real FP&A store** | released through W02's G4 callback; after a settings change the released plan reads tax 0.30 instead of 0.25 (control: unchanged rebuild has an equal hash); stubbed: December closing after the release moves the cutoff |
| TS-P1-01 | **REPRODUCED** | closed-month actuals HUP 300 USD + HDN 100 EUR: group 400.0 vs 408.0 under the stated policy (P&L at the actual average rate 1.08) |
| FF-V-00-N1 (new) | **FOUND** | the engine accepts an AR/AP elimination of 30 when the counterparty owes 25 (`validate_elimination` checks only that the rule balances); not in the 20 Nov review |
