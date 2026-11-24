# Source catalog — nine independent synthetic sources (NEG-DEMO)

Registry: `config/sources.yaml` (paths relative to the tenant runtime root). Contracts: `config/data_contracts/SRC-*.yaml`
(grain, primary key, dedup semantics, not-null columns, measures with currency/unit, effective dates, mappings).
Every source keys business objects with its **own native codes**; `mdm/map_<kind>.csv` maps
(source_id, native_code) → master ID explicitly. Nothing is joined on a label.

| Source | System (fictional) | Format | Native keys (examples) | Cadence / freshness SLA | Incremental + revised batch |
|---|---|---|---|---|---|
| SRC-ERP | SAP-like finance ERP | SQLite `erp.sqlite` (t001, ska1, csks, cepc, mara, lfa1, kna1, fiscal_periods, bkpf, bseg, tb_balances, period_status, close_versions, close_reconciliations, plan_versions, plan_lines, plan_targets, plan_submissions, budget_transfers, variance_comments) | company code `1200`, account `510100`, cost centre `0012000100`, vendor `0000400003`, WBS `W-26-0036-01`, material `M-100001` | daily postings + close (WD6) / 30 h | entries of D-1 after 06:00; **revised**: a November IC line's cost centre corrected (same key, newer `changed_at`) |
| SRC-PROC | Procurement | SQLite `proc.sqlite` (suppliers, purch_orgs, requisitions, purchase_orders, po_lines, goods_receipts, vendor_invoices, project_allocations, commitment_snapshot) | supplier `S-10007`, org `PUR-AE-OF`, cost object `PUR-AE-OF/OPS` | daily / 30 h | new snapshot; **revised**: an open Q4 blanket PO line amended +8% |
| SRC-HR | HR monthly drops | `drops/<YYYY-MM>/v<k>/` positions.parquet + headcount/movements/payroll_actual/payroll_plan CSV + manifest.json | position `HRP-100003`, org `ORG-AEOF`, cost centre `ORG-AEOF-OPS` | monthly, WD3 / 45 days | **revised**: `2026-09/v2` corrects one cost centre's payroll (v1 was 3% low) |
| SRC-PROD | Production historian | Parquet `<table>/<YYYY-MM>/part-*.parquet` (field_daily, nonop_daily, well_daily, meter_readings, well_downtime, facility_daily, downtime_events, nominations, production_plan) | field tag `UAEB`, well `UA-EB-001`, meter `MTR-UAEB-001` | daily D-1 05:30 / 54 h | `part-0002-incr` (D-1); **revised**: `part-0003-rev` meter readings v2 for three frozen telemetry days |
| SRC-CAPEX | Project / AFE system | SQLite `capex.sqlite` (projects, afes, wbs_elements, afe_changes, phasing, forecast_spend, cost_actuals, commitments, eac_versions, milestones, carryover_rules/candidates/allocations) | AFE `AFE-26-0036`, project `P-26-0036`, company `C003` | daily / 54 h | new commitment snapshot + EAC version; **revised**: an approved change order entered late (back-dated decision) |
| SRC-JV | Operator packages | `packages/<OPR>/<YYYY-MM>/v<k>/` jib.xlsx, operator_budget.xlsx, CSVs (jv_master, wi_schedule, cash_calls, partner_invoice, production_allocation, disputes) + manifest.json | JV `QJV-ALPHA`, partner `PTR-NERAVA-Q`, cost code `OPX-100` | monthly, operator day 4 / 45 days | **revised**: October package v2 with a revised 2027 operator budget (+2%) |
| SRC-MKT | Market data feed | JSON `daily/<YYYY-MM>/mkt_<YYYY-MM>_v<k>.json`, `decks/<deck>_v<k>.json` | series `BRT_DTD`, `FX_EURUSD`, grade `ALPHA-BLEND`, deck `PD27-BASE` | daily snapshot / 96 h; decks ≤ 120 days | November v2 adds D-1; **revised**: October v2 with a CPI revision. A newer snapshot of a month **replaces** the older one entirely |
| SRC-COMM | Commercial & refinery | SQLite `comm.sqlite` (counterparties, contracts, liftings, sales_invoices, crude_receipts, stock_daily, refinery_daily, refinery_yields, turnarounds) | counterparty `C-10011`, seller `CO-1200`, terminal `TERM-UAEB`, product `CRD`/`MOGAS` | daily / 54 h | D-1 stock/refinery rows; **revised**: November lifting outturn confirmed |
| SRC-DOC | Document store | directory `store/<type>/<doc>_v<k>.md` + SQLite `doc_meta.sqlite` (documents with sha256, document_links) | doc `DOC-AFE-AFE-26-0036`, links by business reference | on event / 90 days | **revised**: budget assumption register 2027 v2 (new version, new checksum, v1 kept) |

## Extraction and raw layer

`pipeline/extract.py`: one batch per source run under `raw/<SRC>/<SRC>-B####/` — one Parquet per contracted
table plus `manifest.json` (source_id, batch_id, seq, mode full|incremental, status, extracted_at = simulated clock,
ingested_at = wall clock, effective_period, schema_version, per-table checksums, batch checksum, row counts,
high-water mark per table, files read with sha256). Manifests are written last (rename from `.tmp`), interrupted
batches are removed on the next run (resumable), batches are never rewritten (verified by checksum in validation).
SQLite sources extract by per-table `changed_at` watermark; file sources by new (path, sha256). No change → no batch.
`--full` re-extracts complete snapshots (the canonical layer then reads the last full batch and later incrementals,
which also captures deletions). `--downtime SRC` records a `source_unavailable` batch (warning DQ-SRC-DOWN).

## Owners and personas

Owners are reference personas (sources.yaml `owner`): ERP/PROC/JV — Financial Controller; HR/MKT — FP&A Manager;
PROD/CAPEX/COMM — BU Head; DOC — Internal Audit.

## Inspect

`python -m data_demo.nerava.cli inspect --source SRC-ERP --table bseg --limit 10` prints the contract's grain, key,
dedup and measures plus rows from the native store (SQLite) or the latest file (Parquet/CSV/XLSX/JSON).
