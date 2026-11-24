# FRONTIER FINANCE — STEP 01
## Data Foundation, Readiness & Legacy FP&A Deprecation Prerequisites

**Status:** REVIEW DRAFT — for owner review before implementing the next step  
**Version:** 1.0 · 12 November 2026  
**Repository baseline:** `ayoubse/Agentic-AI-over-BI`, `main` at `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`  
**Primary tenant/use case:** Qarnet Energy Group (`qarnet_energy_group`), Annual Budget FY2027, W01 / G1 Set Scope & Targets  
**Secondary regression tenant:** Cedarline Group (`cedarline_group`)  
**Existing unrelated tenants:** Azirra Basin Energy and Sahra Gulf Bank — must remain unaffected  
**Input specification:** `FRONTIER_FINANCE_DATA_INTEGRATION_MANAGEMENT_SPEC_v1.1.md`  
**Out of scope:** writing all later steps' specs, seeding new data, deleting legacy screens/code, designing final dashboards, implementing widgets or changing live databases.

> **Non-negotiable product decision:** the existing *Budgeting & FP&A experience* — its dashboard IA, Planning tabs, and FP&A-specific screens — is **deprecated and will be removed after safe cutover**. The financial computation engines, relevant data contracts, workflows, authorizations, historical artifacts and audit evidence are **not discarded**. They must be rehomed or accessed through versioned compatibility adapters. A feature is not removed merely because it lives under `modules/budgeting_fpa`.

---

# 0. Executive decision and healthy review

**Proceed with Step 01, conditional on a verified runtime inventory.** Do not seed synthetic facts yet. Existing source-shaped demo fixtures cover much of the finance model; the gaps are more likely to be **real source→ETL provenance, certification, data availability, late-period outlook, and integration** than simply missing rows. Verify, do not assume.

**What Step 01 delivers:** a read-only runtime inventory; dataset dependency map; technical ingestion POC/validation plan; certified or explicitly unready Finance Data Product contracts; a baseline-readiness result for `FY2025`, `FY2026 through Oct`, and `FY2027 target assumptions`; frozen source/metric references; and an actionable legacy deprecation graph. The next step cannot claim input readiness until every mandatory gate is evidenced.

**Healthy-review findings to act on:**

| Finding | Severity | Evidence / reasoning | Decision |
|---|---|---|---|
| Legacy module deletion breaks data and workflows | **Critical** | `auto_ontology/server/fpa/data.py` resolves `MODULE = "budgeting_fpa"`; `W01_annual_budget.yaml` carries `module_id: budgeting_fpa`; front-end pages and dashboard provider reference the same module | Deprecate UX first; migrate clients and module identifiers behind compatibility before physical deletion |
| Warehouse fixtures ≠ demonstrated source→ETL | **Critical** | `modules/budgeting_fpa/data/fixtures/generate.py` creates warehouse datasets; documented bindings read warehouse directly | Report truthfully as warehouse-seeded until a genuine source→Dagster→warehouse pipeline passes verification |
| Fiscal-year baseline can be falsely marked complete | **Critical** | Existing demo docs describe actuals Jan 2025–Oct 2026, last closed month Oct 2026 | Split `actuals_ytd`, `prior_ytd`, `full_year_outlook`, and `future_assumptions`; never silently fill Nov–Dec actuals |
| Certifying data too early creates false trust | **High** | Metadata ingestion/catalog and actual business-data movement are separate paths | Certification must require schema, reconciliation, traceability, source watermark and versioned quality checks |
| Double orchestration causes duplicate materializations | **High** | Current metadata ingestion scheduler runs at startup / 24-hour intervals; Dagster is planned or in implementation | One scheduler owner per asset; shadow mode has no second publisher; disable old schedule only after cutover |
| Hard finance controls could be bypassed by AI | **Critical** | Existing deterministic finance engines and W01 hard controls are source of truth | LLMs may explain/propose but never confer financial validity or approve/publish |
| Tenant-scoping leaks via new shared layers | **Critical** | Existing FPA `Scope` and Work permissions are tenant-bound; caches and widgets can bypass them if rebuilt casually | All storage, APIs, events, assets and evidence use tenant + scoped actor; deny by default |
| Unstructured document ingestion could fabricate strategic assumptions | **High** | Document retrieval is not equivalent to board-approved assumptions | Version, source ACL, status, page/span locator; prohibit promotion from document text to approved finance assumption without human review |
| Too broad for Step 01 | **High** | Widget Registry, UI, Agent Library, approvals are later steps | Step 01 includes only their required *data contracts*; no feature implementation or duplicated platforms |

---

# 1. Scope and user stories

## 1.1 In scope

1. Validate actual running database inventory; make discrepancies vs repository visible.
2. Trace existing data for Qarnet and Cedarline from fixtures/source systems through contract bindings to finance consumers.
3. Establish source-to-warehouse proof and integrate with the existing Dagster/data-management program, rather than duplicating it.
4. Define baseline and target-data **readiness**, including source versions, period basis and financial controls.
5. Define source/warehouse/planning/ontology ownership and immutable data product identifiers.
6. Identify the exact deprecation dependencies for old FP&A routes, screens, module ID, backend readers, tiles, tests and workflow templates.
7. Produce verified evidence and tests for the Step 01 exit gate.

## 1.2 Explicitly not in scope

- **No destructive migration**, no rename of `budgeting_fpa` module ID, no removal of existing dashboard routes or components in this step.
- No new actuals, budget versions, forecast runs, documents or people generated until the runtime inventory is reviewed.
- No new FP&A calculation logic when `modules/budgeting_fpa/engine/` already implements it.
- No Widget Library implementation; only the data dependency contract that later widgets will require.
- No new agent framework or AI approval mechanism.

## 1.3 User stories

| ID | Persona | Story | Acceptance signal |
|---|---|---|---|
| DF-01 | Data Engineer | I can see each relevant source, schema, data volume, last refresh and transformation route | Inventory report matches live DB catalog and run records |
| DF-02 | Financial Controller | I can tell which financial figures are reconciled, period-closed and safe for FP&A use | Snapshot displays control evidence and status |
| DF-03 | FP&A Analyst | I can build an FY2026 YTD baseline without treating Nov–Dec as actuals | Distinct period categories and an honest outlook status |
| DF-04 | Head FP&A | Before I initiate targets, I know whether required finance inputs are complete and which exceptions matter | One machine-readable readiness package with actionable blockers |
| DF-05 | Data Steward | I can see missing mappings, quality failures and responsible source owner | Exceptions have business scope, impact and owner |
| DF-06 | Admin | I can inspect data movement and the dependency on legacy FP&A components without breaking existing users | Dependency map, cutover flags and rollback plan |
| DF-07 | AI Sidekick | I can retrieve data availability and request authorized analysis without inventing source provenance | Structured, evidence-based responses and no write privilege |

---

# 2. Repository evidence — current implementation

## 2.1 Existing data and engines (KEEP / EXTRACT)

| Component | Observed purpose | Step 01 disposition |
|---|---|---|
| `modules/budgeting_fpa/data/contract.yaml` | Canonical contract of **19 data entities** | **KEEP** as canonical reference; propose a neutral location later, no second divergent contract |
| `modules/budgeting_fpa/data/bindings/qarnet_energy_group.yaml` | Qarnet warehouse→contract SQL CTE mappings | **KEEP**; validate runtime execution |
| `modules/budgeting_fpa/data/bindings/cedarline_group.yaml` | Cedarline mappings | **KEEP**; regression reference |
| `modules/budgeting_fpa/data/fixtures/generate.py` | Deterministic synthetic warehouse and planning-fixture generation | **KEEP as fixture tooling**; do not mistake for source ETL |
| `modules/budgeting_fpa/data/fixtures/README.md` | Source assumptions, fact coverage, date spans and checks | **KEEP**, compare with live row counts |
| `modules/budgeting_fpa/engine/statements.py`, `budget.py`, `scenario.py`, `sensitivity.py`, `montecarlo.py`, `optimize.py`, `workforce.py` | Deterministic finance logic | **KEEP / REHOME IN LATER STEP** with existing acceptance tests |
| `auto_ontology/server/fpa/data.py` | Read-only warehouse contract reader, short cache and HR restrictions | **KEEP as compatibility adapter**; introduce version-aware data product contract later |
| `auto_ontology/server/fpa/store.py`, `plans.py`, `scenarios.py` | Versioned finance plans/scenarios in `platform_store` | **KEEP historical data and semantics**; evolve rather than reset |
| `auto_ontology/server/metrics/` | Governed metrics and source mapping | **KEEP**; no competing metric catalogue |
| `auto_ontology/ingestion_service/` | Metadata extraction, catalog, embeddings and semantic refresh | **KEEP**; distinct from finance fact ETL |
| `auto_ontology/server/work/` | Governed Work runtime, tasks, gates, audit, agent pre-work | **KEEP**; module migration must preserve event references |

## 2.2 Legacy user experience (DEPRECATE & REPLACE)

| Current implementation | Why deprecated | Replacement destination | Removal condition |
|---|---|---|---|
| `frontend/app/dashboards/planning/page.tsx` | Monolithic Planning page and tabs | Widget-first Planning & Decision Intelligence dashboard | New dashboard parity, deep links and access verified |
| `frontend/app/dashboards/budget-control/page.tsx` | Isolated Budget Control dashboard | Performance & Control → Budget Control widget collection | Matching commitments/finance figures and drilldowns |
| `frontend/app/dashboards/actuals-variance/page.tsx` | Isolated Actuals & Variance dashboard | Performance & Control → Performance/Diagnostics | Verified parity, case links and permissions |
| `frontend/app/dashboards/peer-benchmarking/page.tsx` | Legacy standalone presentation | Optional Peer widgets / specialist view | Peer review, evidence and access retained |
| `frontend/app/dashboards/page.tsx`, `frontend/app/dashboards/[id]/page.tsx`, FPA Overview pack | Overview and dynamic routes include legacy FP&A catalog references | Shared dashboard shell + Widget Library views | Dashboard deeplinks and authorized tile selection migrated |
| `frontend/components/fpa/HomeBlocks.tsx` | Legacy FP&A-specific Home insight content | Shared Home insights, drawing on registered widgets and Work | Current Home insight cards replaced without losing cases, KPI values or scoped links |
| `frontend/components/fpa/Wizard.tsx`, `WorkspacePanel.tsx`, `Workbench.tsx` | Legacy process creation / workspace / inline planning tooling | Shared Projects and Task Cockpit plus widget placements | Create/start flow, W01–W07 work links, artifact references and permissions proven |
| `frontend/app/api/fpa/[[...path]]/route.ts`, `auto_ontology/server/fpa/router.py` | Legacy API boundary used by screens and other clients | Versioned finance domain APIs + compatibility router | API consumer graph and backward-compatibility tests pass; historical views remain readable |
| `frontend/components/fpa/` (`PlanningDashboard`, `BudgetTab`, `DriversTab`, `ScenariosTab`, `ForecastTab`, `WorkforceTab`, `BudgetControl`, `ActualsVariance`, `PeerBenchmarking`, `Overview`, `DashboardFrame`) | Presentation tied to old module/dashboard IA | `frontend/components/widgets/`, shared dashboard layout and inspectors | Every capability mapped to new widget, inspector, or Project/Work surface |
| `auto_ontology/server/fpa/tiles.py` dashboard catalog and corresponding `module.yaml` presentation metadata | Legacy tile placements and dashboard list | Shared Widget Registry and placement registry | New registry returns equivalent governed results |
| `frontend/app/admin/fpa/page.tsx` | FP&A-specific settings screen may not fit new IA | Admin → Finance Settings / Widget Registry / Agents & Policies | Existing settings migrated, approvals and values unchanged |
| FP&A-specific legacy wizard/workspace rendering | Owns part of the old business UI | Shared Project Space and Task Cockpit | W01–W07 workflows and historical URLs continue to resolve |

**Do not deprecate:** `frontend/components/packs/DashboardGrid.tsx`, `CustomDashboard.tsx`, shared Analysis pop-ups, `ForecastWidget.tsx`, Work Cockpit, finance engines, metric registry, tenant-scope guards, audit history, W01–W07 process definitions. These are assets to be reused, possibly via adaptors.

**Compatibility rule:** old URLs may redirect to semantically equivalent views only after the target view supports their filters (`tenant`, `entity`, `unit`, `period`, `plan/scenario version`, `case`, `widget`) and tenant permissions; otherwise keep a read-only legacy fallback with a deprecation notice. Never redirect to an unrelated Overview.

---

# 3. Business data inventory and authority

## 3.1 Mandatory runtime inventory — no inferred row counts

Inspect physical databases and services, not only fixtures, for **Qarnet**, **Cedarline**, **Azirra** and **Sahra**. For each discovered asset record:

`tenant_id`, `source_system`, `source_connection_id`, `database`, `schema`, `object`, `object_kind`, `entity_mapping`, `primary_key`, `grain`, `row_count`, `min_period`, `max_period`, `last_modified`, `last_ingested`, `last_closed_period`, `run_ref`, `source_version`, `pipeline_version`, `quality_status`, `ontology_ref`, `classification`, `owner`, `consumer`, and **verification status**.

Statuses:
- **CODE_ONLY** — defined but no proof of live data.
- **LOADED** — live database query confirmed.
- **TRANSFORMED** — source→target run with verifiable lineage.
- **QUALITY_PASSED** — deterministic required checks passed.
- **CERTIFIED** — required release/policy controls passed for a published snapshot.
- **MISSING / NOT_VERIFIED / BLOCKED** — explicit, never silently rewritten as ready.

Report snapshot timestamp and tenant scoping of each inspection. Do not export row-level restricted HR or sensitive document text.

## 3.2 Canonical finance data products to inspect

**The warehouse contract already names 19 entities:**

1. `company`
2. `legal_entity`
3. `business_unit`
4. `cost_center`
5. `gl_account`
6. `fiscal_period`
7. `pl_actual`
8. `bs_balance`
9. `driver_actual`
10. `budget_code`
11. `pr_line`
12. `po_line`
13. `goods_receipt`
14. `ap_invoice`
15. `headcount_monthly`
16. `position` **(HR restricted)**
17. `debt_facility`
18. `fx_rate`
19. `external_series`

The contract uses fiscal periods `YYYY-MM`, P&L profit-effect signs (income positive, cost negative), and balance-sheet lines positive on their normal side. Source journal amounts are debit-positive/credit-negative; the Qarnet binding maps to profit-effect signs. Currency/scale and rounding must not be improvised by widgets or LLMs.

**Data ownership:**

| Data class | Authoritative owner | Mutability |
|---|---|---|
| Source ERP/operational transactions | Source system | Source-governed; Frontier read-only |
| Raw / Silver / curated actuals | Tenant warehouse + signed source batch | New snapshots / controlled restatements |
| Finance data product certification | Frontier Data Products registry | Versioned release records |
| Approved KPI definitions | Shared metric registry | Versioned approvals |
| Plans, budgets, target sets, scenario branches | `platform_store` FP&A planning records | Draft mutable per policy; approved versions immutable |
| Human decision and project history | Work audit ledger | Append-only |
| Metadata, lineage and semantic object relations | Auto-Ontology and lineage registry | Versioned references, not duplicated GL facts |
| Agent investigation and decision package | Work/agent evidence store | Versioned, scoped; not authoritative figures |

## 3.3 Qarnet financial source mapping — verify live

| Business input | Documented physical source | Canonical contract | Validation |
|---|---|---|---|
| Company, entities, business units, cost centers, GL master | `erp_master` | `company`, `legal_entity`, `business_unit`, `cost_center`, `gl_account` | Parent hierarchy, codes, owner scope, duplicates |
| Journal transactions | `erp_gl.journal_line` | `pl_actual` | Source record keys, posting period, sign conversion, sums |
| Monthly balances | `erp_gl.balance_snapshot` | `bs_balance` | Assets = Liabilities + Equity per entity/month |
| Operational actual drivers | `ops.driver_actual` | `driver_actual` | Grain, unit and volume-price mapping |
| Procurement / invoices | `erp_proc.*`, `erp_ap.invoice` | `pr_line`, `po_line`, `goods_receipt`, `ap_invoice` | Partial receipts, reversals, no double-counting |
| HR aggregates | `hr_core.headcount_monthly` | `headcount_monthly` | Opening + hires − exits + transfers = closing |
| Treasury and FX | `treasury.*` | `debt_facility`, `fx_rate` | Date/vintage, rates, debt limits and repayments |
| Market / external context | `market.external_series` | `external_series` | Effective period **and** published-on date |
| Planning history and targets | `platform_store.fpa_*` | **NOT a source warehouse entity** | Tenant, plan/version, approval and status |

These are mappings documented in the repo; they are not proof that a live source system independently produced them. At audit time, record the exact physical tables actually present.

---

# 4. The baseline-to-target data-readiness contract (critical)

This is the **precise input readiness** for the later *Analyze Performance* and *Define Financial Targets* specs. The actual business processing algorithms and UI are deliberately deferred to their dedicated later steps, but their inputs must be fixed now.

## 4.1 Time and source-version rules

- Today: 12 November 2026 (Dubai). The synthetic data documentation states that actuals cover **Jan 2025–Oct 2026**, with **October 2026 the latest closed fiscal month**.
- `FY2025 actual full year`: the documented fixture date span **includes all months of 2025**; full-year completeness, quality and availability in the live database still require explicit verification.
- `FY2026 YTD actual`: Jan–Oct 2026 where closed and reconciled; never show Nov/Dec as actuals.
- `FY2026 full-year outlook`: requires FY2026 YTD plus Nov/Dec estimates from an identified, versioned outlook. An approved predictive model is not automatically an approved finance outlook.
- `FY2027 assumptions/targets`: planning facts, not accounting actuals; must carry period, scope, status, owner, basis and source.
- Every reading of a date-sensitive external variable must respect both `period` and `published_on` (no look-ahead leakage).

## 4.2 Required baseline package fields

Define a versioned and immutable-after-review `FinancialBaselineRef` (proposed contract; **not yet asserted as a database table**) containing:

```yaml
baseline_id: <assigned_by_backend>
tenant_id: qarnet_energy_group
project_id: <W01_project_ref>
fiscal_year: 2026
actuals_cutoff: '2026-10'
financial_scope:
  entity_ids: <authorized_selected_ids>
  consolidation_basis: <configured_basis>
currency: AED
amount_scale: millions # display only; canonical storage in currency units
actuals_product_ref: <certified_snapshot_id>
prior_period_product_ref: <eligible_2025_snapshot_id_or_missing>
budget_reference: <approved_budget_version_or_missing>
outlook_reference: <approved_outlook_ref_or_missing>
metric_definition_versions: <all_metric_version_refs>
source_vintages: <ERP_ops_external_snapshot_refs>
quality_report_ref: <DQ_and_reconciliation_result>
limitations: <explicit_missing_periods_or_metrics>
review_status: pending # separate from data quality certification
content_hash: <deterministic_hash>
```

**Do not present `baseline_id`, published snapshot, or approval as already implemented.** A backend job resolves this schema only from trusted data and records its processing version and assessment date.

## 4.3 Mandatory baseline data matrix

| Input | Minimum requirement | Blocker when missing? |
|---|---|---|
| Legal-entity hierarchy and fiscal calendar | Exact tenant/period/parent and closed cutoff | **YES** |
| Ledger P&L actuals | Revenue, COGS, personnel, other OPEX, depreciation, interest and tax as defined | **YES** for verified P&L baseline |
| Balance sheet | Every closed entity/month balances within existing engine tolerance | **YES** for BS/CF baseline |
| FY2026 YTD comparisons | Approved FY2026 budget/version or explicit no-budget state | No data invention; comparison view disabled if absent |
| FY2025 comparable YTD | Exact same scope, period and accounting basis | Qualified state if unavailable |
| EBITDA metric | Approved formula over supported canonical statement lines | **YES** for any EBITDA claim |
| Operational drivers | Qarnet volume, price, opex and relevant production drivers with units | Required for specific diagnostics; do not block unrelated actuals |
| Cashflow/treasury | BS and policy reconciliations, cashfloor where used | **YES** for cash claims or cash-impact targets |
| Source→target provenance | Source records, transformations, checks, run or explicit `warehouse_seeded` flag | **YES** to mark ETL-proven |
| Approved FY2026 full-year outlook | Nov/Dec valid estimate and human-approved outlook status, when required by planning policy | **YES** for full-year outlook claim; YTD-only analysis still allowed |
| Strategic guidance documents | Version, permission, citation and status of approval | No, but no strategic guideline claim without it |

**Readiness statuses:** `READY`, `READY_WITH_DISCLOSED_LIMITATIONS`, `BLOCKED`, `NOT_VERIFIED`; these are proposed response statuses and must map to existing controls rather than duplicate them.

## 4.4 Target-setting input readiness (for future step)

A later Target Studio may consume only correctly versioned:

- `FinancialBaselineRef` with its closed-actual cutoff and applicable limitations.
- A target-planning version and `TargetLine` records keyed by metric, entity/unit, fiscal period and owner.
- `DriverAssumption` with unit, period, source, bound, owner, scenario linkage and whether it has a true finance-engine relationship.
- Company strategy/board guidelines with status (`draft` / `approved` / `superseded`) and verifiable source locator.
- Relevant budget history, existing approved targets, production/capacity plans, price assumptions, staffing, CAPEX and treasury constraints.
- Approved forecast/outlook version **only when actually available**; otherwise explicit gap and controlled estimation workflow.
- Deterministic financial engine version, input hash, output hash, model/run references, and constraints results.

At a minimum, distinguish the following financial concepts: **actual, budget, forecast, scenario, proposed target, approved target**. They are never interchangeable even when values happen to match.

## 4.5 Required data-support outputs for future Screen 07 / Screen 08

| Consumer | Required data product(s) | Evidence fields to carry |
|---|---|---|
| Screen 07 — KPI Strip | P&L actuals, approved budget, metric registry | Cutoff, metric version, scope, sign/currency |
| Screen 07 — Financial Trend | Monthly actuals, comparable prior YTD, eligible outlook | Closed/open boundary, data status, series vintage |
| Screen 07 — Variance Bridge | Actuals, budgets, driver actuals, decomposition method | Method/formula, contributing entities, residual |
| Screen 07 — Diagnostics | Above plus operations and source documents | Verified contribution vs hypothesis, evidence refs |
| Screen 07 — Data Confidence | Quality reports and certification | Failed checks, mapped inputs, limitations |
| Screen 08 — Target Comparison | Reviewed baseline, proposed targets, historical budgets | Same metric/scope/period or explicit conversion |
| Screen 08 — Driver Library & Impact | Versioned drivers + deterministic engine links | Unit, bounds, effective period, engine results |
| Screen 08 — Scenario Comparison | Scenario branches, engine results and constraints | Input/output hash, feasibility, status `simulation` |
| Screen 08 — Financial Impact | Statement engine results, cashfloor | P&L/BS/CF tie-out and model version |

**Do not build these widgets in Step 01.** Their contract becomes an acceptance input for Widget Registry, baseline processing and target processing later.

---

# 5. Source → Dagster → Data Product processing

## 5.1 Three separate ingestion paths

1. **Business-data ETL:** source transaction/file snapshots → raw → standardized → curated finance, with deterministically recorded source keys and change semantics.
2. **Metadata/catalog ingestion:** `auto_ontology/ingestion_service/ingest.py` introspects catalog and embeddings; it **does not by itself copy financial facts**.
3. **Document/knowledge ingestion:** file version, ACL, parser result and text evidence; never promote document values to booked financial actuals.

## 5.2 Proposed Qarnet asset graph

```text
source.qarnet.erp_gl.journal_line     [external / observed]
     ↓ extract (source watermark, batch ID, checksum)
raw.qarnet.gl_journal_batch
     ↓ map + normalize (posting date, entity, sign, reversal, source keys)
silver.qarnet.gl_standardized
     ↓ materialize canonical contract
candidate.qarnet.pl_actual
     ↓ asset checks: contract, uniqueness, period, source-to-target, GL tie-out
published.qarnet.finance_actuals_snapshot
     ↓ publish event with product version + lineage
metadata.catalog_refresh / ontology.bindings_revalidation
     ↓ eligible read-only consumers
Financial Baseline resolver → Widget Registry / Analysis Agent
```

**This is a target asset graph, not a claim of implemented pipeline assets.** Initially execute as a limited POC on the existing Qarnet synthetic data. If Dagster integration is being built concurrently, inspect and attach to that work rather than starting a second orchestration service.

## 5.3 Scheduling and idempotency

- Each logical dataset has precisely one `schedule_owner` (`dagster` or the legacy scheduler); document migration before switching.
- Source extract uses stable source record keys and an observed or explicitly generated source vintage.
- A run holds `tenant_id`, `asset_key`, `run_id`, `source_batch_id`, `source_version`, `data_product_version`, `input_hash`, `code_version`, `started_at`, `completed_at`, `status`, counts and quality references.
- Every materialization is retryable via idempotent key or append-only versioning. Duplicate event delivery does not publish twice.
- Backfills create new versions and lineage, not destructive restatements of already used baselines.
- Pipeline quality failures block certification and downstream `ready` states; they do not silently erase the last good version.

## 5.4 Finance-specific transformations

- Account mapping to canonical `revenue`, `cogs`, `personnel`, `other_opex`, `depreciation`, `interest`, `tax`.
- Correct debit/credit→profit-effect conversion according to contract.
- Company-code, BU, cost center and account referential integrity; no default to an invented entity.
- Fiscal calendar, closed/open/future period status; closed periods immutable except controlled restatement.
- Currency conversion only with defined rate policy, effective period and source rate vintage.
- Real-world source records include reversals and corrections; every reversed record stays traceable.
- Operational drivers need stable units (e.g. BOE, bbl, AED/BOE), with conversion method versioned.

## 5.5 Source simulation decision gate

Before implementation, answer using runtime evidence:

- Are source databases or source schemas independently seeded? Or are they copied *from* the warehouse?
- Is `erp_gl.journal_line` actually extracted through a running Dagster pipeline?
- Does a source-row change produce a predictable new raw/silver/curated version?
- Can the same source vintage be replayed without new financial rows?
- Is the ontology/catalog binding refreshed after successful data product publication?

If not, mark **ETL_NOT_VERIFIED**. For the demo, the smallest honest POC is one journal feed plus one operational driver feed; further connectors can follow once the data inventory identifies actual gaps.

---

# 6. Data quality and deterministic acceptance controls

**These are financial correctness checks, not AI assertions.** Reuse `modules/budgeting_fpa/engine/`, existing `auto_ontology/server/fpa/controls.py`, `modules/budgeting_fpa/data/contract.yaml`, and W01/Work gates where applicable.

| ID | Control | Expected behavior |
|---|---|---|
| DQ-01 | Contract shape and required columns | Missing field/type → fail data product candidate |
| DQ-02 | Unique grain and source record IDs | Duplicate source identity/grain → quarantine or fail |
| DQ-03 | Referential integrity | All entity/BU/CC/account references resolve within tenant |
| DQ-04 | Fiscal-period status | Closed periods match cutoff and no future actuals |
| DQ-05 | Sign and scale | GL debit/credit transforms to P&L profit-effect sign exactly |
| DQ-06 | Source→target reconciliation | Source totals and target sums tie at documented grain; any excluded rows explained |
| DQ-07 | P&L tie-out | Canonical line totals and derived metrics match engine definitions |
| DQ-08 | Balance sheet equality | Per entity/month assets = liabilities + equity within engine tolerance |
| DQ-09 | Cash roll-forward | Opening + net flows = closing cash, at relevant group/entity scope |
| DQ-10 | Workforce FTE | Closing = opening + hires − exits + transfers and next-month opening |
| DQ-11 | PR/PO/GR/AP double count | Commitments not counted twice, reversals and partial receipts handled |
| DQ-12 | FX and external vintage | Missing rate or future-published value cannot be used as historical fact |
| DQ-13 | Cross-entity consolidation | Intercompany/eliminations rules and aggregation are reproducible |
| DQ-14 | Source freshness and check version | Candidate expires/qualifies according to configured SLA |
| DQ-15 | HR/data classification | Restricted positions never leak into a general Finance data product |
| DQ-16 | Approved metric definition | No use of draft/conflicting metric version as an official KPI |
| DQ-17 | Plan/forecast separation | Draft scenario / exploratory model cannot be labelled official outlook |
| DQ-18 | Audit lineage | Product snapshot stores source, run, code and check refs |

**Tolerance:** preserve the existing documented tie-out tolerance for the engine (0.01 canonical currency units per line where applicable). Do not apply one universal percentage to all controls; other thresholds must be sourced from an approved policy/version.

**Failure routing:** technical extraction fault → Data Engineer; mapping/ownership/completeness → Data Steward; finance reconciliation disagreement → Financial Controller; business data exception resolution or target limitation → Head FP&A can approve only permitted *business/advisory* outcomes. **No Head override on DQ-08/DQ-09/hard integrity or security.**

---

# 7. Data product, ontology and event contracts

## 7.1 Proposed data product manifest

```yaml
product_id: finance.actuals
version: <immutable_product_version>
tenant_id: qarnet_energy_group
business_scope: <entity_and_period_scope>
period_range: ['2025-01', '2026-10'] # example pending live verification
cutoff_period: '2026-10'
source_vintages: [<source_batch_refs>]
physical_snapshot_ref: <warehouse_snapshot_or_materialization_ref>
canonical_contract_ref: <versioned_finance_contract>
metric_registry_refs: [<approved_metric_versions>]
transform_refs: [<git_sha_and_run_id>]
quality_report_ref: <deterministic_quality_run>
certification_state: candidate # candidate / certified / rejected / retired
owner: <verified_data_product_owner>
published_at: null
```

**Do not invent snapshot IDs.** Database implementation could reuse existing store and metadata tables; investigate before adding new tables. A version points to a physical dataset or reproducible query plus pinned input snapshots; it is not a JSON copy of all finance rows.

## 7.2 Ontology publication is metadata/object registration, not source-bookkeeping writeback

After certification:

1. Register or update business references: `LegalEntity`, `BusinessUnit`, `FinancialPeriod`, `GLAccount`, `FinancialActual`, `DataProductVersion` and their relationships, using existing semantic/model conventions.
2. Map approved metric definitions to the certified finance product and inherited reader scope.
3. Attach product version, effective period, source lineage and quality report refs.
4. Invalidate affected semantic caches only after success; preserve prior versions for audit replay.
5. Do not add all GL rows or documents into the ontology graph unless its existing model genuinely requires that grain.

The existing `auto_ontology/server/metrics/lineage.py` provides a limited source-table/column mapping via CTE parsing; **do not call that full end-to-end record lineage**. Dagster run/asset lineage and financial binding lineage are separate and need joinable reference keys.

## 7.3 Event contract (proposed)

`finance_data_product.certified` payload: `event_id`, `tenant_id`, `product_id`, `product_version`, `cutoff`, `scope`, `quality_report_ref`, `source_vintages`, `correlation_id`, `published_at`, `idempotency_key`. Never include secrets or sensitive row data.

Consumer obligations: idempotent read, scope validation, version-pinned fetch, state transitions not inferred from event text. A published data product updates the *available data for analysis*; it does not autonomously approve targets, launch W01 or update ERP actuals.

---

# 8. Unstructured data readiness — do not seed yet

**Potential baseline/target input documents:** board strategy, annual operating plan, investment prioritization, budget guidelines, management commentary, pricing contracts, budget policy, relevant market source reports.

At inventory time collect metadata only: `document_id`, `tenant_id`, source, path or external locator, document type, latest version, effective date, publication date, approval status, owner, ACL, classification, index status, parser coverage, passage locators, source hash, retention. Do not expose confidential content or infer approval from document title.

**Document ingestion readiness:** source permission → binary/version hash → malware/format check → parse/chunk/index → preserve passage references and ACL → human-confirmed business classification → evidence retrieval. A document-derived number becomes a *proposed assumption with provenance*, never a GL actual or approved financial target by model output alone.

If and only if the runtime inventory finds insufficient strategy evidence for a meaningful demo, create synthetic documents in a separate later seeding plan. Mark synthetic status unambiguously, link their dates and facts to the structured fixture, and test retrieval against expected facts. Avoid simulating actual executives' signatures or confidential real-company documents.

---

# 9. Roles, AI agents and authority in Step 01

| Actor | Duties now | Write/approval boundary |
|---|---|---|
| Data Engineer | Inspect sources, own Dagster assets, run ETL, repair technical failures | Cannot approve financial targets or forge source data |
| Data Steward | Validate mappings, source classifications and quality exceptions | Can propose/validate mapping; no posted-GL correction by AI |
| Financial Controller | Review GL/BS/CF tie-outs and qualification of financial baseline | Finance review control only; independent hard checks remain |
| Head FP&A | Own business readiness and decide whether to proceed with qualified non-hard limitations | Can override *business/advisory* FP&A gates within scope, never hard integrity, tenant isolation or mandatory SoD |
| Platform/Organisation Admin | Configure source rights, module phase-out and operational policies | Administration does not imply financial approval |
| Finance/Diagnostic LLM agent | Interpret quality reports and explain missing data | `read/analyze/propose` only |
| Data Quality Assistant LLM agent | Group exceptions, suggest mapping/repair task and evidence requests | Cannot perform unapproved source mutation or certify |
| Sidekick Coordinator | Answer data-readiness questions, call registered read/analysis tools | Cannot bypass Work engine or tools policy |
| Dagster jobs / rule engines | Extract, transform, check and materialize | Machine execution only, no human business authorization |

**Minimal agents this step:** reuse current Sidekick/analysis + a scoped Data Quality Assistant if missing. Do **not** build the Target Advisor, Decision Preparer and Widget Composer yet. Their future tool inputs must be reserved in the data contract. System prompts belong to the later Prompt Library step; current required restrictions are data evidence, no invented values, tenant ACLs and draft ≠ approved.

---

# 10. Required backend contract; implementation details not yet decided

The exact URLs below are design proposals, not verified live endpoints. Reuse existing FastAPI conventions, backend scope services, metric registry and work contracts.

| Proposed capability | Input | Output |
|---|---|---|
| `list_data_assets` | tenant/scope and optional source | Scoped live/source inventory with status |
| `get_data_readiness` | tenant, process `W01`, FY, cutoff | machine-readable readiness + blockers + evidence refs |
| `get_finance_data_product` | tenant, product ID/version, scope | versioned metadata + authorized data access contract |
| `get_quality_run` | tenant, product/cutoff/version | pass/fail/qualified checks with deterministic values |
| `request_refresh` | authorized actor, asset/period, idempotency key | Dagster run ref; no claim of synchronous success |
| `get_lineage` | authorized product/widget ref | supported source→transform→product path with gaps explicit |
| `create_baseline_candidate` | W01 project, certified product refs | candidate manifest with calculation/quality evidence |

`create_baseline_candidate` is reserved for later Analyze Baseline processing; in Step 01, only define its dependency contract. Avoid a second canonical finance read API that bypasses `auto_ontology/server/fpa/data.py`/tenant DB scope until migrated.

**Consistency:** `tenant_id`, `actor_id`, `correlation_id`, `request_id`, `idempotency_key`, `scope`, `source_versions`, `artifact_version` and `authorization_decision` attached where applicable. A tenant-specific cache key must include the authorized scope and all versions that affect its output.

---

# 11. Legacy deprecation migration plan (all steps; only prepare in Step 01)

## 11.1 States

`ACTIVE_LEGACY` → `DEPRECATED_VISIBLE` → `SHADOW_REPLACEMENT` → `NEW_DEFAULT` → `LEGACY_READ_ONLY` → `RETIRED`.

Use feature flags and migration metrics, not calendar-only deletion. Legacy views remain accessible for audit-sensitive links until they resolve accurately in the replacement. Keep the current module ID as an adapter until every Work template, plan store, module registry, API client, home card, widget, shared dashboard and historical artifact reference has a tested successor.

## 11.2 Explicit cutover gates

| Gate | Must be proven before physical deletion |
|---|---|
| L-01 | New data product readers preserve tenant/BU/HR scopes |
| L-02 | All W01–W07 templates load and historical process instances can open |
| L-03 | Existing `fpa_*` plan/target/scenario/decision records are readable and version hashes remain valid |
| L-04 | No standard navigation or home deep link depends on deleted routes |
| L-05 | Every old KPI/visual has mapped new widget or documented purposeful retirement |
| L-06 | New approved budget, actuals, forecast and scenario values reconcile to the old engine using same input/version |
| L-07 | Existing forecast widget, predictions and reviews retain their governance status |
| L-08 | Role, HR, tenant, document ACL and separation-of-duties tests pass |
| L-09 | Old links resolve to replacement preserving scope/period/version; no silent redirect to overview |
| L-10 | Audit replay/export can reconstruct all old and new decisions |
| L-11 | Rollback tested without duplicate pipeline schedules or damaging state |
| L-12 | Product owner signs off the explicit capability parity/deprecation list |

## 11.3 Suggested target packages (not yet created)

- `finance_core` or equivalent neutral domain package: existing finance calculation engines and data contract **after dependency audit**.
- `fpa_processes`: W01–W07 process template definitions and artifacts, or continue to use the same module ID as a compatibility alias; **do not change id before full migration**.
- `widgets`: shared Widget Registry, renderers and configured widget placements.
- `analytics`: Performance & Control and Planning & Decision Intelligence surfaces backed by widgets.
- `work`: shared Project Space, Task Cockpit and audit ledger **unchanged as the canonical process platform**.

Avoid choosing package names as evidence that architectural migration already happened.

---

# 12. Deliverables — Step 01 only

Create the following proposed files in the repository **only after review**:

1. `docs/data/FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md` — live evidence for all demo tenants, source-to-target verification, date/row count coverage and missing elements.
2. `docs/data/FINANCE_DATA_PRODUCTS_READINESS.md` — data product candidates, quality controls, source versions, blocking issues and source/ontology links.
3. `docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md` — exact old route/component/API/module consumers with replacement and cutover criterion.
4. `docs/data/QARNET_W01_BASELINE_TARGET_INPUT_CONTRACT.md` — versioned mapping of actuals, budget, outlook, drivers and documents to the future baseline and target processes.
5. `docs/data/QARNET_SOURCE_TO_ETL_POC_RESULTS.md` — Dagster/ETL proof if running; otherwise explicitly `NOT_EXECUTED` with commands and gaps.

The present document is a design spec; it does not claim any of these files has already been created in GitHub.

---

# 13. Implementation checklist and acceptance tests

## 13.1 Execution order

**A — Inventory and mapping:** read-only database inspection; compare with fixture documentation; produce source/warehouse/plan/ontology matrix. Do not mutate.

**B — Financial readiness:** evaluate 19 contract entities, period cutoff, source IDs, metric versions, CTE bindings, P&L/BS/CF reconciliation, budget-version availability, approved outlook status, document evidence.

**C — Dagster integration check:** inspect existing deployment and avoid duplicate POC; if needed define minimal GL/driver run + idempotent asset checks, source→target proof.

**D — Candidate Data Products:** implement or adapt versioned snapshot/quality manifest with explicit statuses, conditioned on current registry design; certify only after required deterministic checks.

**E — Ontology and dependent consumers:** demonstrate catalog/metric reference with product version and source scope. Existing dashboards may remain the read-only parity reference for later migration.

**F — Legacy dependency audit:** tag affected screens and APIs deprecated in design, list call sites and deep links, create cutover gates and rollback. No deletion now.

**G — Verification:** run code/DB tests and review actual evidence; block next step on critical failures.

## 13.2 Acceptance test matrix

| AC | Test scenario | Pass condition |
|---|---|---|
| DF-AC01 | Runtime schema inventory | Every tenant database listed; missing access explicit, never omitted |
| DF-AC02 | Contract binding validation | All 19 entities resolve per supported tenant; no silent shape correction |
| DF-AC03 | Fiscal boundary | Jan–Oct 2026 actuals distinguished from Nov–Dec; cutoff matches closed periods |
| DF-AC04 | Reconciliation | P&L/BS/CF relevant deterministic checks and statuses stored per version |
| DF-AC05 | Scenario isolation | Draft scenario cannot appear as approved forecast or posted actual |
| DF-AC06 | Source provenance | Either real run/records prove ETL or status correctly says warehouse-seeded |
| DF-AC07 | Idempotent replay | Same input vintage produces no duplicate financial rows/publication |
| DF-AC08 | Schema/period failure | Invalid input cannot produce certified product |
| DF-AC09 | Source staleness | Older certified snapshot remains reproducible and visibly stale |
| DF-AC10 | Cross-tenant read | Other tenant and unauthorized entity denied for data and metadata |
| DF-AC11 | HR protected fields | Position-level salary not surfaced in generic finance products or logs |
| DF-AC12 | Source-to-contract signs | Source journal debit/credit transformation reconciles to canonical P&L |
| DF-AC13 | Metric governance | Draft/conflicting metric cannot silently certify an official KPI |
| DF-AC14 | External data vintage | Future-published market data cannot leak into historical baseline |
| DF-AC15 | Planstore preservation | Existing `fpa_*` objects unchanged during readiness assessment |
| DF-AC16 | W01 G1 preservation | Existing cutoff/scope hard checks are still enforced |
| DF-AC17 | No premature deprecation | Old screens, module ID and deep links still function until successor verified |
| DF-AC18 | No scheduler collision | One active schedule owner per asset; no duplicate ETL publication |
| DF-AC19 | Readiness endpoint | Scope/version aware, valid status, blockers and evidence |
| DF-AC20 | Baseline future compatibility | Can pin certified actuals/metric refs and clearly mark absent FY2026 outlook |
| DF-AC21 | Documentation review | Each factual claim cites a file, runtime query or recorded run; unverified claims labelled |

**Verification tools:** existing deterministic `modules/budgeting_fpa/engine/tests`, FP&A API and scope tests, Work gate tests, Dagster asset checks after POC, read-only SQL checks against both demo warehouses; no assertion of current passing state without executing. Add negative tests for access and data freshness.

## 13.3 Exit gate: Step 01 → next step

Step 01 is **complete** only if:

- [ ] Live runtime inventory was obtained or unavailable access is explicitly documented; critical input readiness cannot be certified while not verified.
- [ ] Qarnet FY2026 YTD, FY2025 comparable periods and FY2026 outlook are individually marked as verified/qualified/missing.
- [ ] Source→warehouse lineage is *demonstrated* or clearly marked not verified (with POC required before representing it as ETL).
- [ ] Required finance tie-outs, source keys and contract scopes pass or show known blockers.
- [ ] Immutable product/version and ontology/reference mechanism is specified and minimally tested.
- [ ] Existing FP&A module and routes have a complete dependency/deprecation map; nothing prematurely deleted.
- [ ] Owners agree to all P0 exceptions or those issues block target-setting work.
- [ ] Project owner explicitly accepts the review findings before the next implementation spec.

---

# 14. Independent critical review of this specification

**Review posture:** findings are reviewed as a design and against repository file evidence, not an independently executed runtime audit. These are **not live test results**.

## 14.1 What is strong

1. Preserves financial engines, W01–W07 workflow semantics, audit records and tenant bindings despite replacing the legacy experience.
2. Separates SQL metadata ingestion from genuine finance data ETL and document indexing.
3. Clearly distinguishes actuals, budgets, forecasts, scenario previews and targets.
4. Uses versioned financial source/metric references as the basis for future widgets and AI pre-work.
5. Avoids premature UI work, data seeding or duplicate Dagster orchestration before the inventory.

## 14.2 Critical open issues / owner decisions

| Item | Problem | Recommended action | Decision needed now? |
|---|---|---|---|
| R-01 | Runtime data inventory not supplied yet | Run read-only inventory and report source/row/date coverage | **Yes before data certification** |
| R-02 | Dagster may be implemented concurrently in another branch/local working tree | Reuse existing job/service; prevent a second scheduler | **Yes before ETL changes** |
| R-03 | Existing fixture generator may be warehouse-first, not source-first | Verify and implement minimal honest source→ETL proof if necessary | **Yes before ETL claim** |
| R-04 | Full-year 2026 outlook not automatically official | Demand versioned owner-approved outlook or explicitly design a qualified YTD baseline | **Yes before target recommendations requiring FY outlook** |
| R-05 | New widget and ontology APIs unspecified | Reserve minimal contracts; decide in later Widget Registry and Finance Processing steps | No |
| R-06 | Removing old `module_id` breaks old W01 references | Keep adapter and staged cutover until dependency mapping/tests complete | **Yes — default keep** |
| R-07 | Suggested snapshots may duplicate existing FPA store fields | Inspect `platform_store` tables and metadata model before adding tables | **Yes before schema migration** |
| R-08 | Some financial controls have special tolerance/grain | Reuse existing engine thresholds, do not invent global threshold | **Yes before certification** |
| R-09 | Document ingestion is part of broader Data Management implementation | Integrate once; don't add second FP&A-specific RAG ingestion | No |
| R-10 | Source-to-target proof may take longer than desired demo | Use explicit provenance tiers; never imply ERP-origin where warehouse seeded | Product owner chooses demo disclosure |

## 14.3 Improvements required before production implementation

- Generate an executable dependency manifest (imports, API routes, Work module_id refs, menus, deep links and data tables) rather than manually relying on the deprecation list above.
- Confirm tenant-specific row counts, cutoff dates and completeness with read-only SQL in a running environment.
- Verify the exact roles and current `fpa_scope` state, rather than assuming all demo users are authorized.
- Establish which existing finance metrics are approved and whether conflict reports are clean.
- Test the physical data publication and lineage contract with **one** source asset and two retries before scaling.
- Preserve audit manifests, privacy and source-access controls in old and new Project Space views.

## 14.4 Verdict

**CONDITIONALLY ACCEPTABLE AS A STEP-01 DESIGN DRAFT — NOT IMPLEMENTATION-READY.** The scope and controls are sound, but runtime inventory, source→Dagster proof, snapshot certification and the exact dependency graph remain unverified. These must be confirmed before labeling data products as certified and before physical deprecation of the old FP&A module.

---

# 15. Preview of later specs — names only (NOT authored here)

- **Step 02 — Widget Registry, Widget Library & Layout Contract.** Reuse old tiles and forecast widgets; replace old dashboard IA.
- **Step 03 — Agent Registry, Prompt Library, Tools, Skills & Evaluations.** Use existing `finance_review`, `work_preparer`, `workflow_review` and Sidekick.
- **Step 04 — Project Creation, Roles, Assignment & Agent Work Orchestration.** Reuse Work runtime and W01.
- **Step 05 — Analyze Performance: full baseline backend, source evidence, diagnostics and widgets.** Detailed calculation, period comparisons, anomalies, review and baseline snapshot.
- **Step 06 — Define Financial Targets: target line model, driver library/impact, scenario engine, constraints and agent recommendations.** Detailed mathematical and user interactions.
- **Step 07 — Task Cockpit: target decision, Head FP&A override, approvals and post-gate review.** Existing formal W01 G1 preserved.
- **Step 08 — New Widget-First Dashboards and Inspector UX.** No Project Mission Control.
- **Step 09 — Semantic Publication, Incremental Widget Refresh and Downstream FP&A Work.** Exact versions and event consumers.
- **Step 10 — Completed Project Audit, Decommission Legacy Screens and End-to-End Tests.** Full audit replay, governed redirects, physical retire only after cutover gates.

**Sequential delivery rule:** each step receives one spec, a critical review, updated test evidence, explicit signoff and only then the next step. No bundled implementation specs for Steps 02–10 in this document.

---

# Appendix: inspected repository sources

- [`docs/fpa/DESIGN.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/fpa/DESIGN.md)
- [`docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md)
- [`modules/budgeting_fpa/data/contract.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/budgeting_fpa/data/contract.yaml)
- [`modules/budgeting_fpa/data/fixtures/README.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/budgeting_fpa/data/fixtures/README.md)
- [`modules/budgeting_fpa/data/bindings/qarnet_energy_group.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/budgeting_fpa/data/bindings/qarnet_energy_group.yaml)
- [`modules/budgeting_fpa/processes/W01_annual_budget.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/budgeting_fpa/processes/W01_annual_budget.yaml)
- [`auto_ontology/server/fpa/data.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/fpa/data.py)
- [`auto_ontology/server/fpa/controls.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/fpa/controls.py)
- [`auto_ontology/server/work/`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/auto_ontology/server/work)
- [`auto_ontology/ingestion_service/`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/auto_ontology/ingestion_service)
- [`frontend/components/fpa/`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/frontend/components/fpa)
- [`frontend/components/packs/DashboardGrid.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/packs/DashboardGrid.tsx)
- [`frontend/components/predict/ForecastWidget.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/ForecastWidget.tsx)
- [`modules/budgeting_fpa/module.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/budgeting_fpa/module.yaml)

**Evidence standard:** filenames and code structure are verified against the cited repository commit; live service/DB availability, current runtime permissions, Dagster execution, actual dates and row counts are not independently checked unless specifically stated.
