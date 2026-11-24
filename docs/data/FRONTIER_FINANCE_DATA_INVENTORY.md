# Frontier Finance — complete data inventory

Status: 12 Nov 2026. Evidence-based inventory of every dataset in the repository and in the local Docker stack.
Companion document: [FRONTIER_FINANCE_FPA_DATA_READINESS.md](FRONTIER_FINANCE_FPA_DATA_READINESS.md).

## 0. How this was established

| Source of evidence | What was done |
|---|---|
| Repository code | Read on branch `feat/p1-trustworthy-analyst` (contains `main`, incl. Budgeting & FP&A up to `f443ac47`). Paths below are repository-relative. |
| Live databases | Read-only SQL on the running `postgres` container (`BEGIN READ ONLY … ROLLBACK`, 60 s timeout), 12 Nov 2026. Every row count below is an exact `count(*)`. The live FP&A data was created by the newer `feat/budgeting-fpa` checkout; the generator and store code are the same files. |
| Not done | No generator, ingestion, migration or test was run for this inventory; nothing was written to any database. |

Status labels (used in both documents):

| Label | Meaning |
|---|---|
| **IMPLEMENTED & VERIFIED** | confirmed in the running environment (rows queried, or the running store shows the effect) |
| **IMPLEMENTED, NOT VERIFIED** | code exists; its runtime effect was not confirmed here |
| **PARTIAL** | incomplete implementation or data |
| **MISSING** | required capability or data not found |
| **NOT APPLICABLE** | not relevant to this organisation |

Kinds of data (distinguished throughout):

| Kind | Where | Example |
|---|---|---|
| **Defined in code** | Python/YAML in the repository | `SEED` tenants in `auto_ontology/server/tenancy.py`; contract `modules/budgeting_fpa/data/contract.yaml` |
| **Generated fixture** | files produced by a generator and committed | `modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json` |
| **Loaded database records** | rows in the running Postgres | `qarnet_energy_group.erp_gl.journal_line` (1,298 rows) |
| **Ontology-accessible** | catalog / terms / semantic layer in the `auto_ontology` store, reachable by the chat agents | `vdb.semantic_layer` rows per database |

All four organisations are fictional and all data is synthetic. The single exception is the peer benchmarking data
(real SEC filings of US-listed companies, shown only as *Peer A, B …*; §6.4).

---

## 1. The databases in one view

One Postgres 17 + pgvector container (`postgres`, `docker-compose.yml`) holds all databases.

| Database | Role | Organisation | Created by | Status |
|---|---|---|---|---|
| `qarnet_energy_group` | ERP-style warehouse (19 tables) | Qarnet Energy Group | `modules/budgeting_fpa/data/fixtures/generate.py --load` | IMPLEMENTED & VERIFIED |
| `cedarline_group` | ERP-style warehouse (19 tables) | Cedarline Group | same generator | IMPLEMENTED & VERIFIED |
| `demo_mena_energy_001` | warehouse, 20 schemas, 48 tables | Azirra Basin Energy | `dev_tools/gen_azirra_energy.py` | IMPLEMENTED & VERIFIED |
| `azirra_sap_s4hana`, `azirra_scada_historian`, `azirra_maximo_eam`, `azirra_hse_env`, `azirra_commercial` | "source systems" — copies of warehouse schemas | Azirra | `scripts/split-azirra-sources.sh` (pg_dump **from** the warehouse) | IMPLEMENTED & VERIFIED |
| `mena_ecl` | loan book and ECL snapshots | Sahra Gulf Bank | `dev_tools/gen_mena_ecl.py`, `dev_tools/extend_mena_ecl.py` | IMPLEMENTED & VERIFIED |
| `ecl_narrator` | application store (insights, pages, legacy agent tasks) | Sahra Gulf Bank + app | application at run time | IMPLEMENTED & VERIFIED |
| `platform_store` | organisations, FP&A store (`fpa_*`), Work platform, predictions | all | `auto_ontology/server/tenancy.py`, `server/fpa/store.py`, `server/work/store.py`, `predict/store.py` | IMPLEMENTED & VERIFIED |
| `auto_ontology` | catalog, ontology, semantic layer, embeddings, metric registry, RAG index | all | Alembic (`alembic/versions/`), ingestion service | IMPLEMENTED & VERIFIED |
| `mlflow` | MLflow tracking store | predictions | `mlflow` container | not inventoried |
| `p1_suite`, `p1_metrics_*` | throw-away test copies | — | test runs | NOT APPLICABLE (not product data) |

Organisations registered in `platform_store` (`tenant` table, verified): `cedarline_group`, `demo_mena_energy_001`
(Azirra), `qarnet_energy_group`, `sahra_gulf_bank`. Their definitions (catalog database, currency, modules, profile) are
code: `auto_ontology/server/tenancy.py` (`SEED`, Qarnet at lines 129-147).

---

## 2. Qarnet Energy Group (primary FP&A example)

**Definition (code)** — `auto_ontology/server/tenancy.py:129-147`: catalog database `qarnet_energy_group`, reporting
currency AED, module `budgeting_fpa`, profile `entity_type=commercial, sector=oil_gas_upstream, fiscal_year_start=1`,
`synthetic=True`.

**Generator** — `modules/budgeting_fpa/data/fixtures/generate.py` (Qarnet section lines 1388-1917): deterministic
(`SEED = 20261112`, line 41; `FIXTURE_VERSION = "fpa-fixture-1"`, line 40), cutoff `2026-10` (line 42), calendar
2025-01 … 2027-12 (line 43), opening balances December 2024 (line 729, 1443). Source-system label
`QARNET_ERP (synthetic)`.

### 2.1 Masters (loaded, verified)

| Object | Count | Detail |
|---|---|---|
| Company (`erp_master.company`) | 1 | `QEG`, reporting currency AED, `amount_scale = millions` (display hint only — amounts are stored in currency units, `contract.yaml:6`), FY starts month 1, labelled "SYNTHETIC DEMO DATA" |
| Legal entities (`erp_master.legal_entity`) | 5 | `oe-cor` Corporate (parent), `oe-ups` Upstream, `oe-mid` Midstream, `oe-dwn` Downstream, `oe-mkt` Marketing (segment Downstream); all AED, all AE |
| Business units (`erp_master.business_unit`) | 5 | one per legal entity (`ob-cor`, `ob-ups`, `ob-mid`, `ob-dwn`, `ob-mkt`) |
| Cost centres (`erp_master.cost_center`) | 21 | 5+5+5+3+3 (generator line 1421-1427) |
| GL accounts (`erp_master.gl_account`) | 21 | 6-digit codes; 7 P&L (`revenue, cogs, personnel, other_opex, depreciation, interest, tax`) + 14 BS (`cash, ar, inventory, ppe, other_assets×2, ap, accrued_payroll, debt, facility, other_liabilities×2, equity×2`) |
| Budget codes (`erp_master.budget_code`) | 21 | cost centre × account |
| Fiscal periods (`erp_master.fiscal_period`) | 36 | 2025-01…2026-10 closed (C, 22), 2026-11 open (O), 2026-12…2027-12 future (F); last close `2026-11-05 17:00 UTC` |

### 2.2 Facts (loaded, verified)

| Table | Grain | Rows | Coverage | Notes |
|---|---|---|---|---|
| `erp_gl.journal_line` | period × entity × BU × cost centre × account (monthly totals, not documents) | 1,298 | 2025-01 … 2026-10 | P&L accounts only, one-sided (see §2.5) |
| `erp_gl.balance_snapshot` | period × entity × account | 1,540 | 2025-01 … 2026-10 | BS accounts only; month-end closing balance |
| `ops.driver_actual` | period × entity × driver | 792 | 2025-01 … 2026-10 | production volumes, prices, Brent, gas, refining, marketing, DSO/DIO/DPO |
| `hr_core.headcount_monthly` | period × entity × BU × department | 462 | 2025-01 … 2026-10 | FTE closing 3,422 in 2026-10 |
| `hr_core.position` | position | 3,464 | start dates 2006-01 … 2027-06 | 3,434 filled, 17 open, 11 approved vacancies, 2 frozen; HR-restricted (`server/fpa/data.py:27`) |
| `erp_proc.purchase_requisition` | PR line | 100 | 2026-01-01 … 2026-10-05 | 98 converted, 1 open, 1 cancelled |
| `erp_proc.purchase_order` | PO line | 98 | 2026-01-03 … 2026-10-07 | 85 closed, 11 open, 1 partial, 1 received |
| `erp_proc.goods_receipt` | GR document | 89 | 2026-01-14 … 2026-10-18 | 1 reversal |
| `erp_ap.invoice` | invoice | 89 | 2026-01-20 … 2026-10-25 | 88 posted, 1 reversed |
| `treasury.debt_facility` | facility | 2 | as of 2026-10-31 | term loan (limit 13.5 bn AED, drawn 12.4 bn, 5.25 %, matures 2034-12-31), revolver (2.5 bn, undrawn, 2028-09-30) |
| `treasury.fx_rate` | date × pair | 22 | 2025-01-31 … 2026-10-31 | USD→AED (peg 3.6725, generator line 1389) |
| `market.external_series` | series × period | 44 | 2025-01 … 2026-10, published to 2026-11-10 | `BRENT_SYN` (USD/bbl), `CPI_AE_SYN` |

Qarnet P&L actuals by fiscal year (sum of `-amount_dc` in `erp_gl.journal_line`, AED millions, verified):

| Line | FY2025 (12 months) | FY2026 Jan–Oct (10 months) |
|---|---|---|
| revenue | 107,565.5 | 84,836.4 |
| cogs | −64,459.9 | −51,397.1 |
| other_opex | −4,967.6 | −4,312.9 |
| personnel | −1,587.9 | −1,394.7 |
| depreciation | −8,220.0 | −6,850.0 |
| interest | −715.9 | −554.5 |
| tax | −2,728.5 | −2,054.2 |

EBITDA is not stored; it is derived as revenue + cogs + other_opex + personnel (FY2025: 36,550.1; FY2026 Jan–Oct:
27,731.7, both derivations of the rows above). Balance sheet at 2026-10 (group, AED m): cash 11,423.8, PPE 117,428.6,
term debt 12,400.0, facility 0.

Operational drivers (`ops.driver_actual`, verified; 22 months each):

| Driver | Unit | Entities |
|---|---|---|
| `brent` | USD/bbl | 3 |
| `ups_prod`, `ups_disc`, `ups_lift` | kbbl/d, USD/bbl, USD/bbl | 1 (upstream) |
| `gas_vol`, `gas_tariff`, `gas_proc` | mmscf/d, AED/mscf | 1 (midstream) |
| `ref_thr`, `ref_crack` | kbbl/d, USD/bbl | 1 (downstream) |
| `mkt_vol`, `mkt_margin` | kbbl/d, USD/bbl | 1 (marketing) |
| `volume`, `price` | bbl/month, mscf/month; AED/bbl, AED/mscf | 3 + 1 |
| `dso_days`, `dio_days`, `dpo_days` | days | 5 |

### 2.3 Plans, targets, scenarios and approvals (`platform_store`, loaded, verified)

| Object | Rows / state | Coverage |
|---|---|---|
| `fpa_plan` `plan-fy2026-approved` | budget, **approved**, frozen hash present; `approved_at` = 2026-11-11 (the seed date, not a historical approval date) | FY2026 |
| `fpa_budget_line` of FY2026 budget | 708 lines, 12 months 2026-01…12, 5 entities, 7 P&L accounts | FY2026 |
| `fpa_plan` `plan-fy2027-draft` | budget, **draft**, not frozen | FY2027 |
| `fpa_budget_line` of FY2027 draft | **0 lines** | — |
| `fpa_target` (FY2027 draft) | 5 rows, line `ebitda`, one per BU: ups 26,800 m, mid 2,050 m, dwn 1,500 m, mkt 520 m, cor −1,000 m (sum 29,870 m) | FY2027 |
| `fpa_submission` (FY2027 draft) | 5: ups 25,900 m submitted, mid 2,010 m submitted, mkt 540 m submitted, dwn 1,180 m **returned**, cor in progress | FY2027 |
| `fpa_plan` `plan-forecast-working` + `plan-00004…06` | forecast drafts (rolling forecast R5 and forecast-cycle derivatives) | 2026-11 … 2027-10 |
| `fpa_driver` / `fpa_driver_value` | 55 drivers; 660 values on the working forecast | 2026-11 … 2027-10 |
| `fpa_workforce_plan` | 252 rows per forecast plan | 2026-11 … 2027-10 |
| `fpa_capex_plan` | 60 rows per forecast plan, total 5,426.3 m | 2026-11 … 2027-10 |
| `fpa_scenario` | `sc-00001` Upside, `sc-00002` Downside on the working forecast (saved); 2 preview runs | — |
| `fpa_variance_case` | 1 open material case (2026-09) | FY2026 |
| `fpa_workspace` | 6: W01 FY2027 budget, W02 R5 rolling forecast, W02 ×2 forecast cycle, W05 Refinery turnaround 2027, W04 monthly reporting | — |
| `fpa_artifact_snapshot` | 0 (nothing published) | — |
| `fpa_settings_version` | 1 version | — |
| Work `process_instance` | 6 running; FY2027 budget `pc-00006`: scope gate, collect gate passed; calculate gate passed on its 3rd iteration; now at `challenge` (waiting) | — |

The plan fixture these rows came from: `modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json` (generated
fixture), seeded by `auto_ontology/server/fpa/seed.py:95-192`; the workspaces were walked through their real gates by
`scripts/fpa_demo_setup.py:203-263`.

### 2.4 Documents and unstructured data

| Data | Where | Status |
|---|---|---|
| Synthetic document corpus (policies, memos) per tenant | schema `harness_rag` in `auto_ontology` (155 `ingest_event` rows overall), manifests in `docs/harness/03-synthetic-corpus.md` | IMPLEMENTED, NOT VERIFIED for Qarnet specifically (per-tenant split not queried) |
| Work evidence, decision packages | `platform_store` (`decision_package` 51, `decision_record` 20, `gate_review` 15 across tenants) | IMPLEMENTED & VERIFIED (counts across all tenants) |
| Peer filings (SEC XBRL facts) | `fpa_peer_*`: 5 real + 4 synthetic peers for Qarnet; facts FY2020…2025 (971 real, 420 synthetic) | IMPLEMENTED & VERIFIED |

### 2.5 Data-quality checks run on Qarnet (verified)

| Check | Result | SQL (abridged) |
|---|---|---|
| Nulls in key columns (journal, balance, drivers, headcount) | 0 | `count(*) filter (where le_id is null) …` |
| Duplicate natural keys (journal `journal_id,line_no`; balance `period,le,acct`) | 0 | `group by … having count(*)>1` |
| Period completeness per entity | 22/22 months journal and balance, all 5 entities | `count(distinct period_key) … group by le_id` |
| Balance sheet balances (Σ closing per period × entity = 0) | 110/110 pass | `sum(closing_dc) group by period_key, le_id` |
| Journal double-entry (Σ per journal = 0) | 0/110 — **by design**: the ledger is a P&L feed, one-sided; BS movements are not journalised | `sum(amount_dc) group by journal_id` |
| P&L result = retained-earnings movement | equal in 13 of 21 comparable months (2025-02 … 2026-10); the 8 differences are round amounts (−6,000 m at seven quarter-ends, −2,000 m in 2026-04) consistent with dividends; **no dividend table exists to prove it** | §D19 in the appendix SQL |
| Cash movement explained by journal | NOT VERIFIABLE from source (cash has no journal lines, no cash-flow table) | §D12 |
| Commitment chain integrity | 0 POs without PR; 0 invoices whose journal id is missing from the GL | §D16 |
| Currency consistency | all entities AED; 14 BS accounts per entity | §D13 |
| Freshness | last period close 2026-11-05; market series published to 2026-11-10; catalog pulled 2026-11-12 16:27 | §D14 |

---

## 3. Cedarline Group

**Definition (code)** — `tenancy.py` (`cedarline_group`): EUR, module `budgeting_fpa`, profile
`entity_type=commercial, sector=distribution_logistics`. Same generator, Cedarline section lines 599-1360.
The binding files `modules/budgeting_fpa/data/bindings/cedarline_group.yaml` and `qarnet_energy_group.yaml` are
identical after their header: both warehouses have the same physical schema.

| Object | Count / coverage (verified) |
|---|---|
| Company | `CDL`, EUR, `amount_scale = thousands` (display hint) |
| Legal entities | 4: `cdl-hq` (parent, NL), `cdl-dis` (NL), `cdl-ret` (BE), `cdl-svc` (NL), all EUR |
| Business units / cost centres / GL accounts / budget codes | 5 / 9 / 28 (14 P&L: 5 cogs, 4 other_opex …; 14 BS) / 12 |
| `erp_gl.journal_line` | 638 rows, 2025-01 … 2026-10 |
| `erp_gl.balance_snapshot` | 1,232 rows, 2025-01 … 2026-10 |
| `ops.driver_actual` | 462 rows: volume, price per entity, DSO/DIO/DPO, `diesel_price` |
| `hr_core.headcount_monthly` / `position` | 132 / 619 |
| PR / PO / GR / invoice | 61 / 58 / 74 / 74, all 2026-01 … 2026-10; deliberate exceptions (duplicate invoice, GR reversal, invoice without PO, over-invoice; generator lines 1029-1110) |
| `treasury.debt_facility` | term loan 40 m EUR (drawn 37.07 m), revolver 2.5 m |
| `market.external_series` | 66 rows (EUR/USD, CPI, EURIBOR, diesel) |
| FP&A store | FY2026 approved budget (348 lines, 14 accounts), FY2027 draft (144 lines, 4 revenue targets, 5 submissions: 3 submitted, 1 in progress, 1 not started), working forecast + 4 derivatives (456 driver values, 84 workforce, 61 capex rows = 5.57 m), Upside/Downside scenarios, 4 open variance cases, 1 requested transfer, 10 workspaces |
| Checks | same as §2.5: no nulls, no duplicates, 22/22 months, BS balances 88/88, P&L = equity movement except 2025-05 and 2026-05 (−1.0 m each, dividend-like) |

---

## 4. Azirra Basin Energy

**Definition** — `tenancy.py` (`demo_mena_energy_001`), modules `executive, operations, commercial, supply_chain, hse`
(`modules/<id>/`). Generator `dev_tools/gen_azirra_energy.py` (seed 42173, `DEMO_VERSION = "abe-2026.10-v1"`,
lines 53-56), writing DataFrames straight into the warehouse (lines 1043, 1070).

| Schema group | Main tables (rows, coverage — verified) |
|---|---|
| `well_ops` | `production_daily` 66,773 (2023-11 … 2026-10), `well` 72, `field` 6, `division` 2, `basin` 3, `zone` 4 |
| `petro_scada` | `sensor_reading` 78,816; `gas_throughput_daily` 2,192 (2023-11 … 2026-10) |
| `erp_finance` | `commercial_invoice` 662, `revenue_allocation_monthly` 432, `operating_cost_monthly` 1,512, `procurement_order` 2,880, `supplier` 20, `fx_rate` 144 (2023-11 … 2026-10) |
| `sap_pp`, `sap_pm`, `sap_hcm` | `plant_output_daily` 3,652, `maintenance_order` 33,572, `headcount_monthly` 480 (2021-11 … 2026-10) |
| `eam_maint` | `maintenance_work_order` 3,453, `downtime_event` 621, `equipment` 37, `facility` 12 |
| `crm_contracts`, `logistics_tms` | `contract` 19, `counterparty` 35, `gas_nomination_daily` 10,956, `cargo` 302, `pipeline_transfer` 4,384, `storage_inventory_daily` 2,192 |
| `hse_portal`, `env_reporting` | `safety_event` 1,321, `worked_hours` 288, `flaring_daily` 8,768, `emission_estimate` 576 |
| `market_context`, `weather_service`, `utilities`, `fleet_ops`, `it_service`, `ops_supply`, `hr_workforce` | benchmark prices 1,096, macro 145, weather 21,912, power 21,912, fuel 5,478, service tickets 112,617, spare parts 55,832, timesheets 480 |
| `demo_meta` | `dataset_version` 1 (generated 2026-11-08), `metric_definition` 26, `policy_target` 7, `source_system` 19 (static descriptive text, generator lines 930-948), `person` 8 |
| `predictive` | `approved_forecast` 24 rows (published 2026-11-08) |

**What Azirra does not have**: no general ledger, no balance sheet, no budget or plan tables, no legal-entity /
cost-centre / GL-account master. Its finance data is invoices, revenue allocations and operating costs by division.
The five `azirra_*` "source" databases are copies of warehouse schemas made **after** generation
(`scripts/split-azirra-sources.sh:37`, `pg_dump -n <schemas> demo_mena_energy_001 | psql -d azirra_*`; run order
`scripts/start-demo.sh:116` then `:122`). They exist so the Data page can show source systems (`tenancy.py:52-53`).

---

## 5. Sahra Gulf Bank

| Database.table | Rows (verified) | Coverage | Meaning |
|---|---|---|---|
| `mena_ecl.public.ecl_snapshot` | 13,600 | 2025-07-31 … 2026-11-30 (month-ends) | ECL per account and month (stage, PD, LGD, EAD, ECL) |
| `mena_ecl.public.account` | 800 | maturities 2027 … 2054 | loan accounts |
| `mena_ecl.public.customer` / `product` / `region` | 800 / 8 / 9 | — | masters |
| `mena_ecl.predictive.approved_forecast` | 3 | targets 2026-12 … 2027-02 | approved forecast values |
| `ecl_narrator.*` | 44 tables; e.g. `insight` 51, `agent_task` 18, `page` 16, `translation` 1,677 | 2026-11-06 … 12 | application store, not a source |

Generators: `dev_tools/gen_mena_ecl.py` (`random.seed(42)`, tables at lines 109-117), extended by
`dev_tools/extend_mena_ecl.py`. No GL, budget or FP&A data: **NOT APPLICABLE** to the FP&A assessment (module
`credit_risk` only).

---

## 6. Platform stores

### 6.1 `platform_store` — FP&A store (code: `auto_ontology/server/fpa/store.py`)

All primary keys start with `tenant_id` (store.py:9). Append-only by trigger (store.py:28-29, 191-197):
`fpa_settings_version`, `fpa_module_state`, `fpa_driver_change`, `fpa_scenario_run`, `fpa_artifact_snapshot`,
`fpa_peer_review`, `fpa_peer_snapshot`.

| Table | Key | Business meaning |
|---|---|---|
| `fpa_plan` | tenant, id | a budget / forecast / outlook version; status draft → submitted → approved → published → superseded; `frozen_hash`, approver, publisher |
| `fpa_budget_line` | tenant, plan, entity, BU, cost centre, account, period | budget amount per month |
| `fpa_target` | tenant, plan, BU, line | top-down target (single figure) |
| `fpa_submission` | tenant, plan, BU | bottom-up submission state and amount |
| `fpa_driver`, `fpa_driver_value`, `fpa_driver_change` | — | driver register, values per plan/period, append-only change log with reason |
| `fpa_workforce_plan`, `fpa_capex_plan` | — | hires/exits/costs; capex per project and period |
| `fpa_scenario`, `fpa_scenario_run` | — | scenario branches (base/upside/downside/custom) and runs (preview, sensitivity, two-way, Monte Carlo, optimise, stress) with input/result hashes |
| `fpa_transfer` | — | budget transfers (requested … applied) |
| `fpa_variance_case` | — | material variance cases and their explanation state |
| `fpa_workspace`, `fpa_artifact_snapshot` | — | planning workspaces per template; frozen/published artifacts |
| `fpa_settings_version`, `fpa_module_state`, `fpa_scope` | — | policies (materiality, cash floor, tax …), module switch, data scope per person |
| `fpa_peer_company`, `fpa_peer_fact`, `fpa_peer_basket`, `fpa_peer_review`, `fpa_peer_snapshot` | — | peer benchmarking |

FP&A rows exist only for `qarnet_energy_group` and `cedarline_group` (verified).

### 6.2 `platform_store` — Work platform (code: `auto_ontology/server/work/store.py`)

`process_template`, `process_template_version`, `process_instance`, `process_step_instance`, `work_item`,
`gate_review`, `gate_resolution`, `decision_package`, `decision_record`, `evidence_reference`, `work_event`
(hash-chained ledger, `prev_hash`/`hash`, lines 245-253, 417-418; update/delete refused by trigger, lines 318-320).
Verified totals across tenants: `work_event` 691, `decision_package` 51, `decision_record` 20, `gate_review` 15,
`pi_audit` 707, `org_admin_audit` 253 (of which 44 rows carry `test_caps_*` tenant ids: test residue in the live store).

### 6.3 `auto_ontology` — catalog, ontology, semantic layer (code: `auto_ontology/dal/schema.py`)

| Database | Catalog tables / columns | Tables with a business term | Column attributes | Semantic-layer rows | Pulled |
|---|---|---|---|---|---|
| `demo_mena_energy_001` | 48 / 309 | 48 | 251 | 341 | 2026-11-12 16:27 |
| `mena_ecl` | 6 / 44 | 6 | 39 | 46 | 2026-11-12 16:27 |
| `azirra_*` (5) | 42 / 257 | 42 | 202 | 244 | 2026-11-12 16:26-27 |
| `cedarline_group` | 19 / 146 | **0** | **0** | **0** | 2026-11-12 16:27 |
| `qarnet_energy_group` | 19 / 146 | **0** | **0** | **0** | 2026-11-12 16:27 |

No table or column in any catalog carries a description. Semantic compilation history: 300 succeeded, 44 failed
(2026-11-09 … 11-12), 108 without a status. Terms: 98 (none certified). Metric registry tables `metric`,
`metric_version` (Alembic `5d2f8a1c7e40`, on this branch) — definitions shipped in `modules/{executive,operations,
commercial,supply_chain,hse,credit_risk}/metrics.yaml`; **no `metrics.yaml` for `budgeting_fpa`**.

### 6.4 Peer benchmarking

`modules/budgeting_fpa/peers/` — fixtures `fixtures/sec_real/*.json` (real SEC XBRL companyfacts, FY2020-2025, shown
only under letters, `peers/anonymise.py`) and `synthetic_peers.json`. Loaded per tenant into `fpa_peer_*` (verified
counts in §2.4). Not a source for target setting by itself.

---

## 7. Data pipeline — what is implemented

```
Generator (Python, deterministic) ──writes──▶ warehouse DB ──(Azirra only) pg_dump copy──▶ azirra_* "source" DBs
        │                                          │
        │                                          ├─ ingestion service: metadata + embeddings ──▶ auto_ontology (catalog, terms, semantic layer)
        │                                          ├─ bindings (contract CTEs) ──▶ FP&A server reads (read-only) ──▶ FP&A engine ──▶ fpa_* store, screens
        │                                          └─ chat text-to-SQL (only in the user's own data question) ──▶ grounded answer
        └─ plan fixture JSON ──seed.py──▶ platform_store.fpa_* (budgets, targets, drivers, scenarios)
```

| Stage | Implementation | Status |
|---|---|---|
| Source systems | none real. Azirra: schemas named after SAP modules (`sap_pp`, `sap_pm`, `sap_hcm`) inside the generated warehouse; the five source DBs are copies. Qarnet/Cedarline: ERP-style schemas (`erp_master`, `erp_gl`, `erp_proc`, `erp_ap` …), SAP-flavoured column names (`po_item`, `gr_doc`, `amount_dc`), no SAP tables (no BKPF/BSEG/ACDOCA/EKKO) | SAP simulation: **PARTIAL** (naming only) |
| ETL / ELT | none: warehouses are generated directly | **MISSING** |
| Warehouse | generated, keyed, FK-constrained (Qarnet/Cedarline: 30 FKs, generator lines 189-220) | IMPLEMENTED & VERIFIED |
| Finance data products | contract `modules/budgeting_fpa/data/contract.yaml` (19 entities) + bindings → `server/fpa/data.py`; engine `modules/budgeting_fpa/engine/` | IMPLEMENTED & VERIFIED (rows read by the running app; plans exist) |
| Ingestion | `auto_ontology/ingestion_service/ingest.py:82-160`: catalog extract, optional PII tagging, embeddings; startup + every 24 h (`data_scheduler.py`) and `POST /ingest` | IMPLEMENTED & VERIFIED (catalog pulled 2026-11-12) |
| Ontology / semantic layer | `auto_ontology/semantic/pipeline.py` (LLM, table by table) → `term`, `column_attribute`, `vdb.semantic_layer` | IMPLEMENTED & VERIFIED for Azirra and the bank; **MISSING** for Qarnet and Cedarline (0 terms) |
| Financial definitions | metric registry (`server/metrics/registry.py`, versioned, approval with segregation of duties `metrics/store.py:247`) | IMPLEMENTED for six modules; **MISSING** for `budgeting_fpa` (definitions live in engine code, `engine/statements.py`, `server/fpa/variance.py:21`) |
| Reconciliation | (a) generator SQL checks `generate.py:2235-2360` (`--check`, test `modules/budgeting_fpa/tests/test_data_contract.py:273`); (b) engine checks `bs_balances`, `cash_ties` (`engine/statements.py:1104`); (c) hard gate controls `server/fpa/controls.py:405-430` | IMPLEMENTED, NOT VERIFIED here (not re-run); live BS balance re-checked in §2.5 |
| Lineage / versions | catalog version (`packs/tenantdb.py:110-114`), DB snapshot per SQL read (`harness/sql_guard.py:243-277`), evidence and package hashes, hash-chained `work_event`, binding→column lineage (`server/metrics/lineage.py`), generator row hashes, `fiscal_period.closed_ts`, `external_series.published_on` | PARTIAL: no row-level `ingested_at`, no source-to-warehouse lineage (no ETL) |
| Agent access | `data.sql_read` only inside the user's own chat data turn (`harness/gateway.py:333-354`, `harness/capabilities.py:124-133`), read-only allow-list, 500 rows, 20 s; FP&A reads through bindings in READ ONLY transactions (`packs/tenantdb.py:69-90`); read-only DB roles `ro_qarnet_energy_group`, `ro_cedarline_group` (`scripts/fpa_readonly_roles.sh`); agents have read/propose tools only (`modules/budgeting_fpa/agents/*.yaml`); grounding check `server/grounding.py` | IMPLEMENTED, NOT VERIFIED here (tests not re-run) |

---

## 8. Appendix — the SQL used (read-only)

All checks ran as `SET statement_timeout='60s'; BEGIN READ ONLY; …; ROLLBACK;` through
`docker exec -i postgres psql -d <database>`.

```sql
-- D4 actual months per fiscal year
select 'journal', substr(period_key,1,4), count(distinct period_key), count(*) from erp_gl.journal_line group by 2
union all select 'balance', substr(period_key,1,4), count(distinct period_key), count(*) from erp_gl.balance_snapshot group by 2;
-- D6 nulls / D7 duplicates
select count(*) filter (where le_id is null), count(*) filter (where acct_id is null), count(*) filter (where amount_dc is null) from erp_gl.journal_line;
select count(*) from (select journal_id, line_no from erp_gl.journal_line group by 1,2 having count(*) > 1) x;
-- D8 period completeness per entity
select le_id, count(distinct period_key) from erp_gl.journal_line group by 1;
-- D9 journal balance
select count(*) filter (where s <> 0) from (select journal_id, sum(amount_dc) s from erp_gl.journal_line group by 1) x;
-- D11 balance sheet balances
select count(*) filter (where abs(s) > 0.01) from (select period_key, le_id, sum(closing_dc) s from erp_gl.balance_snapshot group by 1,2) x;
-- D16 commitments
select count(*) from erp_proc.purchase_order where pr_no is null;
select count(*) from erp_ap.invoice i where gl_journal_id is not null
  and not exists (select 1 from erp_gl.journal_line j where j.journal_id = i.gl_journal_id);
-- D19 P&L result vs retained-earnings movement (group)
with pl as (select period_key, -sum(amount_dc) ni from erp_gl.journal_line j join erp_master.gl_account g using (acct_id) where g.stmt='PL' group by 1),
     re as (select period_key, sum(closing_dc) re from erp_gl.balance_snapshot b join erp_master.gl_account g using (acct_id) where g.fpa_line='equity' group by 1)
select period_key, round(ni,2), round(-(re - lag(re) over (order by period_key)),2) from pl join re using (period_key) order by 1;
-- P&L by fiscal year and line
select substr(j.period_key,1,4), g.fpa_line, round(sum(-j.amount_dc)/1e6,1) from erp_gl.journal_line j join erp_master.gl_account g using (acct_id) group by 1,2;
-- platform_store: plans, lines, targets, submissions
select tenant_id, id, kind, fiscal_year, status, frozen_hash is not null from fpa_plan;
select tenant_id, plan_id, count(*), min(period), max(period) from fpa_budget_line group by 1,2;
select tenant_id, plan_id, bu_id, line, amount from fpa_target;
select tenant_id, plan_id, bu_id, state, submitted_amount from fpa_submission;
-- auto_ontology: ontology coverage per database
select d.name, count(distinct tt.table_id), count(distinct ca.id) from catalog_database d
  join catalog_schema s on s.database_id = d.id join catalog_table t on t.schema_id = s.id
  left join table__term tt on tt.table_id = t.id left join column_attribute ca on ca.table_id = t.id group by 1;
```

**NOT VERIFIED (SQL to run when the data exists):**

```sql
-- cash-flow reconciliation: needs a cash-flow or cash-journal source; today cash has no journal lines
select le_id, period_key, closing_dc - lag(closing_dc) over (partition by le_id order by period_key) as cash_movement
from erp_gl.balance_snapshot b join erp_master.gl_account g using (acct_id) where g.fpa_line = 'cash';
-- compare with Σ(CFO + CFI + CFF) per entity and month once such a table exists
-- dividend explanation of equity gaps: needs a dividend / equity-movement table
-- harness_rag ingestion timestamps per tenant (the column name was not established)
select * from harness_rag.ingest_event limit 1;
```
