# Frontier Finance — FP&A data readiness and gap assessment

Status: 12 Nov 2026. Question answered: does Frontier Finance hold sufficient, trustworthy data to build the
**Annual Budget FY2027 — Set Financial Targets** experience, with Qarnet Energy Group as the primary example?
Every claim refers to a repository path, a database object or a query in
[FRONTIER_FINANCE_DATA_INVENTORY.md](FRONTIER_FINANCE_DATA_INVENTORY.md) (the evidence base; its §0 explains how it was
gathered and the status labels used here).

## 1. Executive summary

**Verdict: the data supports a credible first version of FY2027 target setting for Qarnet, with five gaps that must
be closed (or shown as labelled gaps) before targets can be called evidence-based.**

What is solid:

- Qarnet has 22 closed months of clean, balanced, entity-complete actuals (FY2025 full, FY2026 Jan–Oct) for 5 legal
  entities, 21 cost centres and 21 GL accounts, plus operational drivers (production, Brent, gas, refining, marketing
  volumes and margins), headcount, positions, commitments, debt and FX — all generated deterministically and
  FK-constrained (inventory §2).
- The FP&A store already holds an approved FY2026 budget (708 lines, frozen hash), a draft FY2027 budget with
  **five top-down EBITDA targets and five bottom-up submissions**, a 12-month driver-based working forecast
  (2026-11 … 2027-10), workforce and capex plans and Upside/Downside scenarios (inventory §2.3).
- The machinery around target setting exists in code: W01 annual-budget template with six role-based gates, a
  target-vs-submission reconciliation that shows gaps and never plugs them (`modules/budgeting_fpa/engine/budget.py:326-420`),
  hard controls (balance sheet balances, cash ties, totals match, publish hash matches —
  `auto_ontology/server/fpa/controls.py:405-430`), an approval freeze by content hash and publication only while the
  hash still matches (`auto_ontology/server/fpa/plans.py:319-340`), and a hash-chained audit ledger
  (`auto_ontology/server/work/store.py:245-320`). The live Qarnet FY2027 process has passed three gates (inventory §2.3).

What is missing or weak (the five gaps that matter for target setting):

1. **Only two years of history** (no FY2023/FY2024 actuals, only one historical budget — FY2026). Trends and budget
   accuracy rest on 22 months.
2. **No released FY2026 outlook and no full-year FY2027 baseline**: an outlook is a forecast plan published at gate
   G4 of the forecast cycle W02 (`server/fpa/controls.py:521-528`), but every Qarnet forecast plan is still a draft;
   and the working forecast ends 2027-10 (Nov–Dec 2027 missing).
3. **Targets are one EBITDA figure per business unit**: no revenue, OPEX, CAPEX or cash targets, and no
   Conservative / Base / Stretch target variants (no such concept in `server/fpa/` or `modules/budgeting_fpa/`; the
   only hit for "stretch" is a payment-terms scenario reason, `generate.py:1328`).
4. **No governed financial definitions or ontology for the FP&A organisations**: `budgeting_fpa` has no
   `metrics.yaml`, and Qarnet and Cedarline have **0 business terms, 0 column attributes and 0 semantic-layer rows**
   (inventory §6.3) — the chat agent cannot answer reliably about their data.
5. **No real source layer**: no SAP tables, no ETL, no row-level ingestion timestamps; cash flow, CAPEX and
   dividends are not stored as facts (they are derivable or implicit only).

## 2. Top findings

| # | Finding | Evidence | Status |
|---|---|---|---|
| 1 | Qarnet actuals FY2025 (12/12) and FY2026 Jan–Oct (10/10) complete for all 5 entities; no nulls, no duplicate keys, BS balances 110/110 | inventory §2.5 | IMPLEMENTED & VERIFIED |
| 2 | No history before Jan 2025 anywhere for Qarnet/Cedarline (generator `PERIODS` 2025-01…2027-12, `generate.py:43`) | inventory §2 | PARTIAL |
| 3 | FY2027 draft: 5 EBITDA targets (sum 29,870 m AED), 5 submissions (one returned), **0 budget lines** | `fpa_target`, `fpa_submission`, `fpa_budget_line` | IMPLEMENTED & VERIFIED (data PARTIAL) |
| 4 | Working forecast covers 2026-11 … 2027-10 only; no forecast released as outlook (all forecast plans draft) | `fpa_plan`, `fpa_driver_value`; release at `controls.py:521-528` | PARTIAL |
| 5 | No Conservative/Base/Stretch target variants; scenarios are Base/Upside/Downside on the forecast, not on targets | code search; `fpa_scenario` | MISSING |
| 6 | Qarnet/Cedarline have catalog but no ontology terms or semantic layer; 44 failed semantic compilations 9–12 Nov | `auto_ontology` §6.3 | MISSING |
| 7 | No `metrics.yaml` for `budgeting_fpa`; EBITDA, revenue etc. defined in engine code, not in the governed registry | `modules/*/metrics.yaml`; `server/fpa/variance.py:21` | MISSING |
| 8 | Ledger is a one-sided P&L feed plus BS snapshots; cash flow, CAPEX and dividends are not facts; P&L↔equity gaps are dividend-like round amounts with no dividend table | inventory §2.5 | PARTIAL |
| 9 | Consolidation eliminations defined in the plan fixture are never applied (`server/fpa/model.py:135` passes `eliminations=[]`); no intercompany P&L elimination | code | PARTIAL |
| 10 | Budget drivers (`budget_drivers`, 96 rows per tenant in the plan fixture) are never seeded, so variance has no price/volume/mix split (`server/fpa/variance.py:158-159`) | code + fixture | PARTIAL |

Further observations: the FY2026 "approved" budget carries the seed date (2026-11-11) as `approved_at`, not a
historical approval; `fpa_artifact_snapshot` is empty (nothing published yet); `org_admin_audit` holds 44 rows of
test residue (`test_caps_*` tenants); `amount_scale` (millions / thousands) is a display hint — amounts are stored in
currency units by contract (`modules/budgeting_fpa/data/contract.yaml:6`), so there is no scale defect.

## 3. Capability readiness (Qarnet; Cedarline is structurally identical)

| # | Capability | Required datasets | Available | Missing / issues | Status |
|---|---|---|---|---|---|
| 1 | Financial target setting | actuals ≥3 years, outlook, drivers, target versions, scenarios, approvals | 22 months actuals; drivers; EBITDA targets per BU; reconciliation `budget.py:326`; W01 G1 | history <3 years; no outlook; EBITDA-only targets; no target variants | **PARTIAL** |
| 2 | Annual budgeting | budget lines by entity × BU × CC × account × month; submissions; versions | FY2026 approved (708 lines); FY2027 draft plan + submissions | Qarnet FY2027 has 0 lines (Cedarline 144) | **PARTIAL** |
| 3 | Budget consolidation | entity budgets, intercompany, eliminations, FX | 5 entities, single currency (AED), cash-pool mechanism (`engine/statements.py:324-333`) | elimination rules not applied (`model.py:135`); no IC P&L; no FX translation needed today | **PARTIAL** |
| 4 | Budget control & commitments | budget codes, PR/PO/GR/invoice, transfers | all present, 2026 only; availability formula `server/fpa/control.py:1-10`; transfers via W03 | commitments only for 2026 | IMPLEMENTED & VERIFIED (data) |
| 5 | Actual vs budget variance | actuals + approved budget, same grain; materiality | FY2026 Jan–Oct both available; variance cases (`variance.py:61-89`) | 4 lines only (revenue, cogs, personnel, other_opex, `variance.py:21`); no price/volume/mix | **PARTIAL** |
| 6 | Forecasting | driver forecast; statistical forecast | driver-based working forecast 12 months; Predictive Intelligence path (`server/fpa/forecast.py:1-49`) | no official statistical forecast run for Qarnet/Cedarline (empty state); horizon ends 2027-10 | **PARTIAL** |
| 7 | Scenario planning | base + deltas, constraints | Upside/Downside saved; sensitivity, Monte Carlo, optimisation in engine (`engine/scenario.py`, `montecarlo.py`, `optimize.py`) | runs exist only as previews (2 for Qarnet) | IMPLEMENTED & VERIFIED (data), engine NOT VERIFIED here |
| 8 | Workforce planning | headcount, positions, cost per FTE, plan | 462 headcount rows, 3,464 positions, 252 plan rows; roll-forward `server/fpa/workforce.py:24-52` | positions HR-restricted (by design) | IMPLEMENTED & VERIFIED (data) |
| 9 | CAPEX planning | capex actuals, project plan, depreciation | capex plan 60 rows (5 sustaining lines, one per entity); depreciation actuals | capex actuals not a fact (only implicit in PPE movement, `generate.py:361-392`); no project-level capex for Qarnet besides "sustaining"; W05 Refinery turnaround has no capex lines of its own | **PARTIAL** |
| 10 | Three-statement planning | P&L, BS, cash flow actuals + drivers | P&L and BS actuals; engine derives cash flow (`engine/statements.py`) with checks `bs_balances`, `cash_ties` (:1104) | no actual cash-flow statement; no dividend facts | **PARTIAL** |

## 4. Deep dive — Annual Budget FY2027: Set Financial Targets (Qarnet)

Roles come from W01 (`modules/budgeting_fpa/processes/W01_annual_budget.yaml`): `head_fpa` (G1 scope & top-down
targets, G5 final approval, excludes submitters), BU budget owners (G2 submissions), `financial_controller`
(G3 consistency), business review (G4), `fpa_publisher` (G6 publish verification). After every gate the
`workflow_review` agent reviews the frozen candidate (`auto_ontology/server/work/gate_review.py:162`); its
authority is read/propose only (`server/fpa/settings.py:126`).

### 4.1 Analyze performance

| User story | Data inputs | Source tables | Processing logic | Agent / engine | Human role | Outputs | Gaps |
|---|---|---|---|---|---|---|---|
| See FY2025 and FY2026 actuals by entity and line | P&L, BS per month | `erp_gl.journal_line`, `erp_gl.balance_snapshot` via binding `pl_actual`, `bs_balance` (`contract.yaml:76,89`) | sum by FY, entity, line | `server/fpa/data.py` reads; dashboards | Head of FP&A, analyst | actual tables, EBITDA derivation | none for 2025–26; **no FY2023/24** |
| See the latest FY2026 outlook | Jan–Oct actuals + Nov–Dec forecast | actuals above + `fpa_driver_value` on `plan-forecast-working` | engine run of working forecast, combined with actuals; the dashboards show the released outlook, else the newest draft labelled Draft (`server/fpa/model.py:28`) | `engine/statements.py` | Head of FP&A releases (W02 G4) | FY2026 estimate | **no released outlook** for Qarnet (all forecast plans draft) |
| Revenue, EBITDA, OPEX, CAPEX, cash trends | P&L lines, BS cash, PPE | as above | EBITDA = revenue + cogs + other_opex + personnel (derived); CAPEX ≈ ΔPPE + depreciation (derived) | engine | analyst | trend view | CAPEX and cash flow **not stored facts**; EBITDA not a governed metric (no `metrics.yaml`) |
| Operational drivers behind performance | production, prices, Brent, throughput, margins | `ops.driver_actual` (792 rows), `market.external_series` | volume × price bridges (`generate.py:1539`) | engine | analyst | driver diagnostics | drivers start 2025-01 only |
| Diagnose variances of FY2026 | actual vs approved budget | `pl_actual` + `fpa_budget_line` (`plan-fy2026-approved`) | materiality → `fpa_variance_case` (`variance.py:61-89`) | variance service; `work_preparer` agent prepares packages (`work/prework.py:35`) | controller, analyst | variance cases (1 open for Qarnet) | 4 P&L lines only; no price/volume/mix (budget drivers not seeded) |
| Ask questions in chat about Qarnet data | catalog, ontology, metrics | `auto_ontology` | text-to-SQL in the user's own data turn | chat agent via gateway | any seat | grounded answer | **0 terms / semantic rows for Qarnet**; vocabulary from registry has no FP&A metrics |

### 4.2 Define targets

| User story | Data inputs | Source tables | Processing logic | Agent / engine | Human role | Outputs | Gaps |
|---|---|---|---|---|---|---|---|
| Set top-down targets per BU | prior actuals, outlook, policies | actuals; `fpa_settings_version` (materiality 25 m, ND/EBITDA 2.5, cash floor 6 bn, tax 9 %) | target per BU × line | `server/fpa/plans.py` | Head of FP&A (G1) | `fpa_target` (5 EBITDA rows) | **EBITDA only**; no revenue/OPEX/CAPEX/cash targets |
| Compare with historical budgets | past budgets vs actuals | `fpa_budget_line` | budget accuracy | — | Head of FP&A | accuracy view | **one** historical budget (FY2026), seeded, no FY2025 budget |
| Base targets on production and pricing drivers | forward drivers | `fpa_driver` (55), `fpa_driver_value` (660, 2026-11…2027-10) | driver × price → revenue → EBITDA | `engine/statements.py` | analyst | driver-based baseline | horizon ends 2027-10 (**Nov–Dec 2027 missing**); FY2027 budget drivers absent |
| Conservative / Base / Stretch target scenarios | base + deltas | `fpa_scenario` (Upside, Downside) | scenario deltas, constraint check (`engine/scenario.py`) | engine | Head of FP&A | scenario comparison | **no Conservative/Stretch target variants**; scenarios hang on the forecast, not on targets |
| Check feasibility and consistency | targets vs submissions; cash floor; leverage | `fpa_target`, `fpa_submission`, engine output | `reconcile_targets` (gap shown, never plugged); controls `fpa_targets_reconciled`, `fpa_bs_balances`, `fpa_cash_ties` | engine + `server/fpa/controls.py` | controller (G3) | reconciliation, control results | Qarnet FY2027 has **no budget lines** to reconcile at line level (submissions only) |
| AI recommendations with evidence | facts, controls | prepared facts (not SQL) | agent proposes, grounding check | `work_preparer`, `workflow_review` (wired); `finance_review` (declared, **wiring UNCONFIRMED**) | Head of FP&A decides | decision package, review findings | no target-recommendation agent or prompt as such |

### 4.3 Review and approve

| User story | Data inputs | Source tables | Processing logic | Agent / engine | Human role | Outputs | Gaps |
|---|---|---|---|---|---|---|---|
| Versioned targets | plan versions | `fpa_plan` (`version`, `frozen_hash`, `base_plan_id`) | status draft → approved → published | `server/fpa/plans.py` | Head of FP&A | versions | targets are not versioned separately from the plan (no per-target history table) |
| Evidence and financial checks attached | controls, evidence refs | `evidence_reference`, `decision_package`, gate candidate | hard controls must pass at G5 | `server/fpa/controls.py`, `workflow_review` | controller, Head of FP&A | control results, review findings | none in code; live Qarnet process at `challenge` (not yet at G5) |
| Human approvals and roles | role grants, scopes | `fpa_scope`, Work roles | G5 excludes submitters; separated duties | Work runtime | Head of FP&A, publisher | `decision_record`, `gate_resolution` (4 for Qarnet) | none |
| Audit trail and publication controls | events, snapshots | `work_event` (hash-chained, append-only), `fpa_artifact_snapshot` | G6 publishes only if hash unchanged (409 otherwise) | `plans.freeze` (`plans.py:319-340`) | publisher | published artifact | nothing published yet (0 snapshots) — NOT VERIFIED end to end in the live data |

## 5. Data-quality findings

| Check | Qarnet | Cedarline | Status |
|---|---|---|---|
| Row counts / date coverage | 2025-01 … 2026-10 for all facts; commitments 2026 only | same | IMPLEMENTED & VERIFIED |
| Missing values (key columns) | 0 | 0 | VERIFIED |
| Duplicates (natural keys) | 0 | 0 | VERIFIED |
| Period completeness per entity | 22/22 | 22/22 | VERIFIED |
| GL-to-P&L | P&L is read directly from the journal (one source), so no independent trial balance to reconcile; journal is one-sided by design | same | PARTIAL (structurally not reconcilable) |
| Balance-sheet balance | 110/110 periods × entities | 88/88 | VERIFIED |
| P&L ↔ equity | 13 of 21 months equal; 8 dividend-like gaps | 2 dividend-like gaps | PARTIAL (dividends not recorded) |
| Cash-flow reconciliation | no cash-flow facts | same | NOT VERIFIED (SQL in inventory §8) |
| Actual vs budget availability | FY2026 Jan–Oct | same | VERIFIED |
| Consistency across entities | one currency, same 14 BS accounts per entity | same | VERIFIED |
| Freshness | close 2026-11-05; market to 2026-11-10; catalog 2026-11-12 | same | VERIFIED |
| Source-to-ontology mapping | catalog yes, terms 0, semantic 0 | same | MISSING |

The generator's own reconciliation checks (`generate.py:2235-2360`, incl. `cash_explained_by_cfo_cfi_cff`,
`personnel_gl_eq_hr`, `intercompany_nets_to_zero`) run on in-memory data and in
`modules/budgeting_fpa/tests/test_data_contract.py:273`; they were not re-run for this assessment (IMPLEMENTED, NOT
VERIFIED here).

## 6. Gaps in SAP simulation, ETL and ontology

| Area | Today | Gap |
|---|---|---|
| SAP simulation | ERP-style schemas with SAP-flavoured column names (Qarnet/Cedarline); SAP-module schema names in the Azirra warehouse; no SAP tables, no document-level postings | no BKPF/BSEG/ACDOCA-like document ledger; no company-code / profit-centre / controlling-area model; no extract metadata |
| Source independence | Azirra "source" DBs are copies of the warehouse (`scripts/split-azirra-sources.sh:37`); Qarnet/Cedarline have no source DBs | sources are not upstream of anything |
| ETL / ELT | none (generators write warehouses directly) | no load jobs, no `ingested_at`, no load audit, no source-to-warehouse lineage |
| Ontology | built by LLM for Azirra and the bank; nothing for Qarnet/Cedarline (0 terms) and 44 failed compilations | the FP&A organisations are not ontology-accessible |
| Financial definitions | metric registry with approval for six modules | no FP&A metrics (EBITDA, OPEX, CAPEX, FCF, net debt …) in the registry |

## 7. Recommendations

**P0 — before building the target-setting experience**

1. Run (and fix if needed) the semantic compilation for `qarnet_energy_group` and `cedarline_group`, then confirm
   terms and semantic-layer rows exist (inventory §6.3 query). No new data.
2. Add `modules/budgeting_fpa/metrics.yaml` defining revenue, EBITDA, OPEX, CAPEX (ΔPPE + depreciation, stated as a
   derivation), operating cash flow and net debt over the existing contract, so targets, dashboards and chat share
   one approved definition. No new data.
3. Extend the working forecast horizon to 2027-12 (drivers, workforce, capex for Nov–Dec 2027) so a full FY2027
   baseline exists. **New synthetic data (small).**
4. Release a Qarnet outlook through the existing forecast cycle (W02 G4, `server/fpa/controls.py:521-528`) so the
   FY2026 outlook (Jan–Oct actuals + Nov–Dec forecast) is a published, hash-traceable version. Uses existing data and
   the existing process.

**P1 — to make targets evidence-based**

5. Add target lines beyond EBITDA (revenue, OPEX, CAPEX, operating cash flow) and Conservative / Base / Stretch
   target variants (a target-version concept or scenario-linked targets). Model change + small fixture.
6. Seed the existing `budget_drivers` (96 rows per tenant, already in the plan fixture) so variance and target
   bridges get price/volume/mix. No new data.
7. Apply the fixture's elimination rules in the engine (`server/fpa/model.py:135`). No new data.
8. Record dividends (and the resulting equity movements) as facts so P&L↔equity reconciles in every month. **New
   synthetic data (tiny: ~10 rows per tenant).**
9. Give Qarnet FY2027 draft budget lines (Cedarline has 144) so line-level reconciliation of submissions can be shown,
   or label the empty state.

**P2 — depth and realism**

10. Extend actuals history back to FY2023 (and an FY2025 budget) for three-year trends and budget accuracy. **New
    synthetic data (largest item).**
11. Store actual cash-flow and CAPEX facts (or a document-level ledger with cash journals) so cash reconciliation is
    checkable from source.
12. A thin source/ETL layer (SAP-like extract tables → warehouse with load timestamps and lineage), if the SAP story is
    to be demonstrated rather than labelled.
13. Remove the `test_caps_*` residue from the live `org_admin_audit` (owner decision; append-only tables may refuse).

## 8. Reuse without modification

- All Qarnet and Cedarline warehouse tables (19 each) for FY2025–FY2026 actuals, drivers, HR, commitments, treasury,
  market series.
- The FY2026 approved budgets, FY2027 targets and submissions, working forecasts, workforce and capex plans,
  Upside/Downside scenarios, settings and scopes in `platform_store`.
- The W01 template, controls, engine (statements, scenarios, sensitivity, Monte Carlo, optimisation, target
  reconciliation), the Work ledger and evidence model, the grounding check, the read-only access path.
- The peer benchmarking facts (FY2020–2025, anonymised) as external context.

## 9. Additional synthetic data that is genuinely necessary

Only after the P0/P1 items above that need no data:

| Data | Why | Size (estimate from current grain) |
|---|---|---|
| Forward drivers / workforce / capex for 2026-11 … 2027-12 extension (Nov–Dec 2027) | full FY2027 baseline | 2 months × current per-month rows (Qarnet ~110 driver values, ~42 workforce, ~10 capex) |
| Dividend / equity-movement facts | close the P&L↔equity reconciliation | ~8 rows Qarnet, ~2 Cedarline |
| FY2027 budget lines for Qarnet (if not entered through the UI) | line-level submission reconciliation | ~700 rows (same grain as FY2026) |
| FY2023–FY2024 actuals and an FY2025 budget (P2) | three-year trends, budget accuracy | ~24 months × current monthly grain |

Everything else the target-setting experience needs already exists in the repository or the running stores.
