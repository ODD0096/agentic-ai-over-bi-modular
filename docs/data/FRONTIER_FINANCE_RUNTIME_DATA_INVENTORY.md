# Frontier Finance — runtime data inventory (Step 01)

Status: 12 Nov 2026, run `2026-11-12T18:47:15Z` on code `8b510b72`. Deliverable 1 of
[DATA_FOUNDATION_SPEC.md](DATA_FOUNDATION_SPEC.md) §7. Machine-readable:
[`evidence/step01_inventory.json`](evidence/step01_inventory.json) (one record per table, Step 01 §3.1 fields).

**How it was obtained.** `scripts/step01/run_in_docker.sh` runs `scripts/step01/check.py` on the stack's Docker
network. Every connection is opened with `default_transaction_read_only=on` and a 60 s statement timeout; row counts
are exact `count(*)`; HR position rows are never selected. The organisations and their databases are read from code
(`auto_ontology/server/tenancy.py` `SEED`), so nothing is omitted by hand. Unreachable databases: **none**.

Why a container: a local PostgreSQL on this Mac listens on `127.0.0.1:5432`, the same port the stack maps its
`postgres` to, and answers first (it has no `auto_ontology` database). Inventories run from the host would have read
the wrong server; the container reaches the stack's `postgres` by name.

---

## 1. Databases per organisation

| Organisation | Database | Role | Tables | Rows | Empty tables | In catalog | Tables with a business term | Column attributes | Semantic rows |
|---|---|---|---|---|---|---|---|---|---|
| Qarnet Energy Group | `qarnet_energy_group` | warehouse | 19 | 8,110 | 0 | 19 | 19 | 115 | 134 |
| Cedarline Group | `cedarline_group` | warehouse | 19 | 3,535 | 0 | 19 | 19 | 115 | 134 |
| Azirra Basin Energy | `demo_mena_energy_001` | warehouse | 48 | 443,813 | 0 | 48 | 48 | 251 | 341 |
| Azirra | `azirra_sap_s4hana` | source | 11 | 99,666 | 0 | 11 | 11 | 59 | 70 |
| Azirra | `azirra_scada_historian` | source | 9 | 169,780 | 0 | 9 | 9 | 42 | 51 |
| Azirra | `azirra_maximo_eam` | source | 7 | 122,276 | 0 | 7 | 7 | 35 | 42 |
| Azirra | `azirra_hse_env` | source | 5 | 10,961 | 0 | 5 | 5 | 17 | 22 |
| Azirra | `azirra_commercial` | source | 10 | 41,045 | 0 | 10 | 10 | 49 | 59 |
| Sahra Gulf Bank | `mena_ecl` | warehouse | 6 | 15,220 | 0 | 6 | 6 | 39 | 46 |

Status of every table: **LOADED** (rows present). None is **TRANSFORMED** or higher: no business table was produced by
a pipeline run (§4).

**Changed since the earlier inventory** ([`FRONTIER_FINANCE_DATA_INVENTORY.md`](FRONTIER_FINANCE_DATA_INVENTORY.md)
§6.3, same day, earlier): Qarnet and Cedarline went from 0 to 19/19 tables with a business term and 115 column
attributes each — the ontology compilation of `3f96db13` and `15c1222b` has run. The catalog `pulled` timestamps
(18:41–18:47Z) moved during this run: the ingestion service refreshed the catalog (its start-up pass; the stack was
restarted shortly before). This checker wrote nothing.

## 2. Qarnet Energy Group — per table

| Table | Rows | Period column | From | To | Contract entity |
|---|---|---|---|---|---|
| `erp_master.company` | 1 | — | — | — | `company` |
| `erp_master.legal_entity` | 5 | — | — | — | `legal_entity` |
| `erp_master.business_unit` | 5 | — | — | — | `business_unit` |
| `erp_master.cost_center` | 21 | — | — | — | `cost_center` |
| `erp_master.gl_account` | 21 | — | — | — | `gl_account` |
| `erp_master.fiscal_period` | 36 | `period_key` | 2025-01 | 2027-12 | `fiscal_period` |
| `erp_master.budget_code` | 21 | — | — | — | `budget_code` |
| `erp_gl.journal_line` | 1,298 | `period_key` | 2025-01 | 2026-10 | `pl_actual` |
| `erp_gl.balance_snapshot` | 1,540 | `period_key` | 2025-01 | 2026-10 | `bs_balance` |
| `ops.driver_actual` | 792 | `period_key` | 2025-01 | 2026-10 | `driver_actual` |
| `hr_core.headcount_monthly` | 462 | `period_key` | 2025-01 | 2026-10 | `headcount_monthly` |
| `hr_core.position` | 3,464 | — | — | — | `position` (HR-restricted; counted, not read) |
| `erp_proc.purchase_requisition` | 100 | — | — | — | `pr_line` |
| `erp_proc.purchase_order` | 98 | — | — | — | `po_line` |
| `erp_proc.goods_receipt` | 89 | — | — | — | `goods_receipt` |
| `erp_ap.invoice` | 89 | — | — | — | `ap_invoice` |
| `treasury.debt_facility` | 2 | — | — | — | `debt_facility` |
| `treasury.fx_rate` | 22 | `rate_date` | 2025-01-31 | 2026-10-31 | `fx_rate` |
| `market.external_series` | 44 | `period_key` | 2025-01 | 2026-10 | `external_series` |

Cedarline has the same 19 tables (same binding shape); its counts are in the evidence JSON and its checks in
[FINANCE_DATA_PRODUCTS_READINESS.md](FINANCE_DATA_PRODUCTS_READINESS.md).

## 3. Stores beside the warehouses

| Store | What | Evidence |
|---|---|---|
| `platform_store.fpa_*` | plans, budgets, targets, drivers, scenarios for Qarnet and Cedarline only | readiness JSON `plans`; 0 artifact snapshots for either organisation |
| `platform_store` Work | `process_template` 14 rows and `work_item` 58 rows carry module id `budgeting_fpa` | read-only count, 12 Nov 2026 (dependency map §3) |
| `auto_ontology` metric registry | 13 FP&A metrics in force per FP&A organisation (version 1 shipped in `modules/budgeting_fpa/metrics.yaml`); **0 stored versions** in `metric_version` for any organisation | DQ-16 |
| `auto_ontology` RAG (`harness_rag.document`) | Azirra 22 documents (21 active), Sahra 17 (16 active); **Qarnet 0, Cedarline 0** | `rag_documents` |

## 4. Provenance — the §5.5 decision gate

| Question (Step 01 §5.5) | Answer | Evidence |
|---|---|---|
| Are source stores independently seeded, or copied from the warehouse? | Qarnet/Cedarline: **no separate source store** — the generator writes the warehouse (`generate.py --load`). Azirra: the five `azirra_*` databases are `pg_dump` copies **of** the warehouse (`scripts/split-azirra-sources.sh`) | `etl_gate` |
| Is `erp_gl.journal_line` extracted by a running pipeline? | **No.** No Dagster, dbt, dlt or OpenLineage dependency, no orchestrator service, no pipeline-run, materialisation, source-snapshot or ingest-batch table in any database (the only `runs` table is MLflow's) | `etl_gate` |
| Do business tables carry `ingested_at` / `source_batch_id` / `source_vintage`? | **No** table in any database | `etl_gate.run_or_ingest_tables` |
| Does a source-row change produce a new raw/silver/curated version? | Not applicable — there are no layers | — |
| Is the catalog refreshed after a product is published? | No product is published; the catalog refreshes on the metadata schedule (start-up + 24 h) | inventory §1 |

**Provenance tier of every business table: `warehouse-seeded`.** Status **ETL_NOT_VERIFIED**. Details and the POC
plan: [QARNET_SOURCE_TO_ETL_POC_RESULTS.md](QARNET_SOURCE_TO_ETL_POC_RESULTS.md).

## 5. Fields that stay empty, on purpose

`source_connection_id` of an extract, `last_ingested`, `run_ref`, `pipeline_version`, `source_version` and `owner`
are `null` in every record: no extraction run and no data-ownership register exist. They are not filled with a
plausible value (Step 01 §3.1).

## 6. Reproduce

```bash
scripts/step01/run_in_docker.sh            # writes docs/data/evidence/step01_*.json, prints the summary
```
