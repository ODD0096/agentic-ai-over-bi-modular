# Qarnet · W01 Annual Budget FY2027 — baseline and target input contract (Step 01)

Status: 12 Nov 2026, on code `8b510b72`. Deliverable 4 of [DATA_FOUNDATION_SPEC.md](DATA_FOUNDATION_SPEC.md) §7.
It fixes **what** the later steps *Analyze Performance* (05) and *Define Financial Targets* (06) may consume, and
where each input lives today. It builds no baseline, endpoint or widget. Every "today" value is in
[`evidence/step01_readiness_qarnet_energy_group.json`](evidence/step01_readiness_qarnet_energy_group.json).

Process: `modules/budgeting_fpa/processes/W01_annual_budget.yaml` (`fpa_w01_annual_budget`), step `scope` (FP&A
Analyst, form `forms/w01-scope.schema.json`) → gate **G1 · Cycle scope ready** (Head of FP&A; controls
`fpa_cutoff_closed` (hard), `fpa_scope_complete`; post-gate review by agent `workflow_review`).

---

## 1. Period classes — never interchangeable

| Class | Definition | Today (Qarnet) |
|---|---|---|
| **actual** | `pl_actual` / `bs_balance` rows in a **closed** fiscal period (`fiscal_period.status = closed`) | 2025-01 … 2026-10 |
| **FY2026 YTD** | actuals 2026-01 … cutoff | 10 months, cutoff 2026-10 |
| **FY2025 comparable YTD** | the same months a year earlier, same entities, binding and sign convention | 2025-01 … 2025-10 |
| **budget** | an `fpa_plan` of kind `budget`, status `approved`/`published`, `frozen_hash` set | FY2026 `plan-fy2026-approved` (708 lines) |
| **forecast** | an `fpa_plan` of kind `forecast`; *official* only when approved/published | 4 drafts — none official |
| **outlook** | an `fpa_plan` of kind `outlook` approved/published, covering the open months of the year | **none** |
| **scenario** | an `fpa_scenario` branch or run — always a simulation | Upside, Downside (saved) |
| **proposed target** | `fpa_target` on a draft plan | 5 EBITDA targets on `plan-fy2027-draft` |
| **approved target** | `fpa_target` on an approved plan | none |

Nov–Dec 2026 are **never** actuals. A full-year FY2026 figure exists only as YTD + a released outlook.

## 2. `FinancialBaselineRef` — the input the baseline step must produce

Proposed contract (Step 01 §4.2); **not a table, not implemented**. Each field names its source today.

| Field | Source today | Available? |
|---|---|---|
| `tenant_id` | session tenant | yes |
| `project_id` | Work `process_instance` of W01 FY2027 | yes (running) |
| `fiscal_year`, `actuals_cutoff` | `fiscal_period` max closed → `2026-10` | yes |
| `financial_scope.entity_ids` | `legal_entity` within the actor's `fpa_scope` | yes (5 entities) |
| `currency`, `amount_scale` | `company.reporting_currency` AED, `amount_scale` millions (display only) | yes |
| `actuals_product_ref` | candidate `finance.actuals`, content hash `sha256:2465a3a4…` | **candidate only** — BLOCKED on DQ-18, not certified |
| `prior_period_product_ref` | same product, months 2025-01…10 | candidate only |
| `budget_reference` | `plan-fy2026-approved` + its `frozen_hash` | yes — approval date is the seed date |
| `outlook_reference` | — | **missing** (B-2) |
| `metric_definition_versions` | registry: 13 FP&A metrics, version 1 each | yes |
| `source_vintages` | `fiscal_period.closed_at` 2026-11-05 17:00Z; `external_series.published_on` ≤ 2026-11-10 | partial — no source-batch ids (no ETL) |
| `quality_report_ref` | `step01_readiness_qarnet_energy_group.json` (checker `step01-check-1`) | yes (file, not a stored run) |
| `limitations` | warehouse-seeded; no outlook; no freshness SLA | yes |
| `review_status` | separate from quality: `pending` until the Financial Controller reviews | not started |
| `content_hash` | deterministic over the fields above | to be computed by Step 05 |

**Rule:** the baseline resolver may only be fed by the backend from trusted rows; an LLM may explain it, never fill a
field. Absent inputs stay absent and are listed under `limitations`.

## 3. Baseline data matrix — status today

| Input | Minimum requirement | Blocker if missing | Today |
|---|---|---|---|
| Entity hierarchy, fiscal calendar | tenant, period, parent, closed cutoff | yes | **met** (DQ-03, DQ-04) |
| Ledger P&L actuals, 7 lines | revenue, cogs, personnel, other_opex, depreciation, interest, tax | yes | **met** (DQ-05…07) |
| Balance sheet | every closed entity-month balances | yes for BS/CF | **met** (DQ-08) |
| FY2026 budget comparison | approved version or explicit no-budget state | no (comparison disabled if absent) | **met**, with the seed-date caveat |
| FY2025 comparable YTD | same scope and basis | qualified if absent | **met** |
| EBITDA | approved formula over canonical lines | yes for any EBITDA claim | **met** — `ebitda` metric v1 (`metrics.yaml`, = gross profit + personnel + other opex) |
| Operational drivers | volume, price, opex drivers with units | for diagnostics only | **met** — 792 rows, units on every driver |
| Cash / treasury | BS + cash roll-forward, cash floor where used | yes for cash claims | **met (indirect)** — DQ-09; facilities in `debt_facility` |
| Source → target provenance | run or explicit `warehouse_seeded` flag | yes to mark ETL-proven | **flagged `warehouse-seeded`** |
| FY2026 full-year outlook | released outlook covering Nov–Dec | yes for a full-year claim; YTD analysis allowed | **missing** |
| Strategic guidance documents | version, permission, citation, approval status | no, but no guideline claim without it | **missing** (0 Qarnet documents) |

**Result for G1:** Analyze Performance can run on FY2026 YTD vs FY2025 comparable YTD and vs the FY2026 budget, with
the disclosed limitation. Any FY2026 full-year statement, and any FY2027 target recommendation that needs a full-year
base, is **blocked** until O-4 is decided.

## 4. Target-setting inputs (for Step 06)

| Input | Store | Today |
|---|---|---|
| `FinancialBaselineRef` | Step 05 output | not built |
| Target plan version | `fpa_plan` `plan-fy2027-draft` (draft) | exists |
| `TargetLine` (metric × entity/BU × period × owner) | `fpa_target` (plan, BU, line, amount) | 5 rows, line `ebitda`, one per BU, a full-year amount: **no period column**; `set_by`/`set_at` record who set it, not an accountable owner — gap for Step 06 |
| `DriverAssumption` (unit, period, bound, owner, scenario, engine link) | `fpa_driver` (`unit`, `owner_role`, `min_value`, `max_value`, `source`, `status`) + `fpa_driver_value` + `fpa_driver_change` | 55 drivers, 660 values on each forecast draft; unit, bounds and owner role exist; scenario linkage via `fpa_scenario` |
| Strategy / board guidelines with status and locator | `harness_rag` | **none for Qarnet** |
| Budget history, approved targets | `fpa_plan`, `fpa_budget_line` | FY2026 approved; no earlier years |
| Production / capacity, price, staffing, CAPEX, treasury | `driver_actual`, `fpa_workforce_plan` (252 rows/plan), `fpa_capex_plan` (60 rows/plan), `debt_facility` | present on forecast drafts |
| Approved forecast / outlook | `fpa_plan` kind `outlook` / released forecast | **none** — explicit gap, no estimation by AI |
| Engine version, input/output hashes | `fpa_scenario_run` (input/result hashes) | present for scenario runs |
| Bottom-up submissions | `fpa_submission` | 3 submitted, 1 returned, 1 in progress; **0 FY2027 budget lines** |

## 5. Consumers of the future Screen 07 / Screen 08 (contract only)

| Consumer | Products | Must carry |
|---|---|---|
| KPI strip | `finance.actuals`, FY2026 budget, registry | cutoff, metric version, scope, sign, currency |
| Financial trend | actuals, comparable YTD, outlook *if released* | closed/open boundary, data status, vintage |
| Variance bridge | actuals, budget, `production_drivers` | method, contributing entities, residual |
| Diagnostics | the above + operations + documents | verified vs hypothesis, evidence refs |
| Data confidence | readiness JSON | failed checks, limitations |
| Target comparison | baseline, proposed targets, budget history | same metric/scope/period or stated conversion |
| Driver library & impact | drivers + engine links | unit, bounds, period, engine result |
| Scenario comparison | `fpa_scenario_run` | input/output hash, feasibility, status `simulation` |
| Financial impact | engine statements, cash floor | P&L/BS/CF tie-out, model version |

## 6. G1 preservation

G1's hard control stays `fpa_cutoff_closed` and its other control `fpa_scope_complete`
(`W01_annual_budget.yaml`); Step 01 changes neither. The readiness result (§3) is an **input** a Head of FP&A sees at
G1; it does not pass or fail the gate, and no agent may approve it.
