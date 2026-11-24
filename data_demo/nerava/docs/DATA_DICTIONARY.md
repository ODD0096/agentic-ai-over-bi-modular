# Data dictionary - NEG-DEMO canonical layer (SYNTHETIC)

Generated from the DuckDB warehouse of a tiny-profile run (`warehouse.duckdb`). Row counts are the tiny profile
(seed 20261113, as-of 2026-11-13). Source-native schemas are in `config/data_contracts/SRC-*.yaml`; mapping tables
`mdm.map_<kind>` (source_id, native_code -> master_id) are the only bridge between native codes and master IDs.

Conventions: amounts are signed (debit +, credit -) in `fact_gl_line`/`fact_plan`; `*_usd` is group currency; `*_func` the
entity's functional currency; `*_txn` the transaction currency (`txn_ccy`/`plan_ccy`). Volumes carry a unit column.
`raw.<src>_<table>` are views over the immutable raw Parquet batches with the contract's dedup applied.

## canon

| Table | Rows (tiny) | Purpose | Columns |
|---|---|---|---|
| canon.bridge_document_link | 219 | one link from a document version to a source record (source_id, ref_type, ref) | doc_id, version, source_id, ref_type, ref |
| canon.bridge_gl_document | 417 | GL line <-> document version, resolved via document references (xblnr, assignment) and via WBS -> AFE | entity_id, doc_no, fiscal_year, line_no, doc_id, version, ref_type, ref |
| canon.dim_account | 58 | group chart of accounts (master id NEG-GA-xxxxxx), ERP account, BS/PL, management line, EBITDA flag | ebitda, erp, id, kind, mgmt_line, name |
| canon.dim_afe | 40 | AFE with master/native ids, type, expensed flag, baseline (USD), approval, status, entity, asset, WBS | afe_id, afe_native, project_no, afe_type, expensed, ccy, baseline_amount, approved_on, approver_persona, status, start_period, end_period, jv_ref, title, entity_id, asset_id, wbs_native, wbs_id |
| canon.dim_asset | 8 | fields, gas plant, pipeline, refinery (operated flag, operator, grade, segment) | entity, grade, id, kind, name, operated, operator, prod_code, segment |
| canon.dim_asset_interest | 9 | effective-dated working interest per asset and holder (separate from entity ownership) | asset, from, holder, share, to |
| canon.dim_business_unit | 8 | business units | id, name |
| canon.dim_cost_centre | 50 | cost centres with ERP/HR/PROC native codes | entity, erp, fn, hr, id, name, owner_persona, proc |
| canon.dim_country | 5 | countries | currency, id, name |
| canon.dim_currency | 6 | currencies with peg information | decimals, id, name, pegged_to, peg_units_per_usd |
| canon.dim_customer | 43 | customers incl. intercompany customers (IC-NEG-xxx) | comm, country, erp, ic_entity, id, kind, name |
| canon.dim_entity | 16 | 16 legal entities: country, functional currency (+ rationale when USD), segment, BU, native codes per source | bu, capex, ccy, country, erp, hr, entity_id, name, proc, role, segment, fx_rationale |
| canon.dim_entity_ownership | 16 | effective-dated equity ownership between entities (minority holders named, fictional) | entity, from, owner, share, to, minority_holder |
| canon.dim_fiscal_period | 72 | calendar-month fiscal periods with close status, close/accept timestamps and close version | period_id, fiscal_year, fiscal_month, start_date, end_date, status, closed_at, accepted_at, accepted_by_persona, close_version |
| canon.dim_hierarchy | 31 | group -> segment -> region -> entity management hierarchy | level, name, node, parent |
| canon.dim_jv | 2 | non-operated JVs | field, id, name, neg_entity, operator, operator_name, opex_usd_per_boe |
| canon.dim_jv_partner_interest | 5 | effective-dated partner WI per JV (fictional partners) | from, jv, name, partner, share, to |
| canon.dim_kpi | 15 | metric catalog (config/metrics.yaml) as data | id, name, description, formula_ref, grain, aggregation, sign, unit, owner, segment, lineage |
| canon.dim_mgmt_line | 24 | management P&L lines: sign, EBITDA flag, bridge category | bridge, ebitda, id, name, order, sign |
| canon.dim_persona | 8 | 8 reference personas (no login) | entity, id, name |
| canon.dim_position | 2986 | latest HR snapshot per position (no personal identifiers) | position_native, cost_centre_id, entity_id, grade, job_family, fte, status, persona_role, snapshot_date |
| canon.dim_price_deck | 11 | price deck versions (status, effective date, as-of, is_current) | deck_id, version, scenario, status, purpose, approved_at, approved_by_persona, effective_from, as_of, published_at, is_current, batch_id |
| canon.dim_product | 8 | products with unit and BOE factor | boe_factor, id, name, unit |
| canon.dim_profit_centre | 24 | profit centres (one per field/facility + general per entity) | asset, entity, erp, id, name |
| canon.dim_scenario | 3 | scenario definitions for fixture B | id, name, deck_id, plan_version, capex_deferral_rule |
| canon.dim_segment | 4 | 4 reporting segments | id, name |
| canon.dim_supplier | 116 | suppliers with PROC and ERP native ids | category, ccy, country, erp, id, name, proc |
| canon.dim_unit | 10 | units of measure | dimension, id, name |
| canon.dim_unit_conversion | 4 | unit conversions (MSCF->BOE, MSCF->MMBTU, ...) | basis, factor, from, to |
| canon.dim_well | 10 | wells of operated fields with meter tag | cum0, field, id, meter, native, spud_year, weight |
| canon.fact_afe_actual | 187 | AFE actual per WBS and period (ERP cost collection; OPENING = before the horizon) | afe_id, wbs_id, period_id, amount_usd, ccy, source_ref |
| canon.fact_afe_change | 58 | AFE change orders (approved/pending/rejected) | change_id, afe_id, amount_usd, ccy, status, requested_on, decided_on, approver_persona, reason, changed_at |
| canon.fact_afe_commitment | 52 | AFE open commitment snapshots (from PROC) | afe_id, as_of, open_commitment_usd, ccy |
| canon.fact_afe_eac | 265 | monthly EAC versions per AFE | afe_id, version, version_date, actual_to_date_usd, eac_usd, etc_usd, ccy, basis |
| canon.fact_afe_forecast | 104 | forecast spend per AFE month | afe_id, period_id, amount_usd, ccy |
| canon.fact_afe_milestone | 160 | AFE milestones | afe_id, seq, milestone, planned_date, actual_date |
| canon.fact_afe_phasing | 364 | baseline and current phasing per AFE month | afe_id, period_id, baseline_usd, current_usd, ccy |
| canon.fact_available_funds | 50 | 2026 available funds per cost centre: budget YTD + approved transfers in - out - actual YTD; open commitments by currency | cost_centre_id, through_period, budget_ytd_usd, transfers_in_usd, transfers_out_usd, actual_ytd_usd, available_before_commitments_usd, open_commitments_usd_ccy, open_commitments_other_ccy, ccy |
| canon.fact_batch_lineage | 82 | raw table -> source -> batches read -> rows | raw_table, source_id, batch_ids, rows |
| canon.fact_budget_transfer | 30 | in-year budget transfers (approved history with DoA approver, candidates, rejections) | transfer_id, version_id, from_cost_centre_id, to_cost_centre_id, account_id, amount_usd, ccy, status, requested_at, decided_at, approver_persona, doa_rule, reason |
| canon.fact_carryover_allocation | 4 | approved 2027 carryover allocations (separate from candidates) | allocation_id, candidate_id, afe_id, approved_usd, ccy, status, approved_on, approver_persona, budget_version |
| canon.fact_carryover_candidate | 14 | 2026 unspent AFE carryover candidates with rule results | candidate_id, afe_id, phasing_2026_usd, actual_2026_usd, forecast_nov_dec_usd, underspend_usd, open_commitment_usd, ccy, progress, rules_passed, eligible |
| canon.fact_close_reconciliation | 258 | close reconciliation items (TB vs GL, IC matching, unallocated) | recon_id, period_id, entity_id, kind, partner_entity_id, difference_usd, ccy, status, explanation, evidence_doc |
| canon.fact_close_version | 16 | registered close versions (locked) | close_version, period_id, accepted_at, checksum_registered, line_count_registered, status |
| canon.fact_commitment | 191 | PO line open commitment = net value - GR (0 once final delivery) | po_line_id, entity_id, supplier_id, account_id, cost_centre_id, wbs_id, ccy, net_value, received, open_commitment, final_delivery |
| canon.fact_commitment_snapshot | 102 | PROC's own commitment snapshots | as_of, po_line_id, open_value, ccy |
| canon.fact_contract | 37 | commercial contracts | contract_id, kind, customer_id, cp_code, entity_id, product_id, pricing_basis, premium_usd_unit, currency, valid_from, valid_to |
| canon.fact_cpi | 85 | CPI index per country and month | country, period_id, cpi_index, snapshot_id |
| canon.fact_crude_receipt | 104 | refinery crude receipts | receipt_id, receipt_date, qty, unit_id, source, cp_code, bl_date, unit_price, amount, ccy, invoice_ref |
| canon.fact_document | 109 | document versions with registered and recomputed sha256 | doc_id, version, doc_type, title, file_path, sha256_registered, sha256_actual, checksum_ok, size_bytes, created_at, effective_date, status, label, batch_id |
| canon.fact_downtime_event | 5 | field outage events (planned/unplanned) with deferred gross oil | event_id, asset_id, start_date, end_date, kind, cause, availability, deferred_gross_oil_bbl, unit, incident_ref |
| canon.fact_facility_daily | 1000 | gas plant and pipeline daily throughput/availability | asset_id, op_date, throughput, unit, availability, ngl_bbl, residue_mmbtu |
| canon.fact_fx_rate | 4483 | daily market FX (rate type M, USD per unit) | ccy, rate_date, rate_type, usd_per_unit, source_id, snapshot_id, batch_id |
| canon.fact_fx_rate_monthly | 175 | monthly average FX (rate type AVG) | ccy, period_id, rate_type, usd_per_unit, n_days |
| canon.fact_gl_line | 15892 | GL line items: signed amounts in transaction, functional and USD, dated rate, master dimensions, batch | entity_id, doc_no, fiscal_year, line_no, period_id, posting_date, doc_type, doc_ref, assignment, entered_at, account_id, account_native, mgmt_line, in_ebitda, bridge_category, cost_centre_id, profit_centre_id, asset_id, partner_entity_id, supplier_id, customer_id, wbs_id, product_id, qty, unit_id, txn_ccy, amount_txn, func_ccy, amount_func, amount_usd, group_ccy, fx_rate_usd, fx_rate_type, source_id, batch_id |
| canon.fact_goods_receipt | 648 | goods/service receipts (where the GL actual is recognised) | gr_id, po_line_id, gr_date, period_id, amount, ccy, posted_at, batch_id |
| canon.fact_hr_headcount | 800 | headcount/FTE/vacancies per cost centre and month | snapshot_date, period_id, cost_centre_id, headcount, fte, vacancies, headcount_unit, fte_unit |
| canon.fact_hr_movement | 402 | hires and leavers per cost centre and month | period_id, cost_centre_id, hires, leavers |
| canon.fact_hr_position_snapshot | 47118 | position snapshots per month-end | snapshot_date, period_id, position_native, cost_centre_id, entity_id, grade, fte, fte_unit, status, delivered_at |
| canon.fact_inventory_daily | 5500 | stock movements per location/product/day (terminals, refinery tanks) | location, asset_id, product_id, stock_date, opening, production_in, receipts, liftings, losses, closing, unit_id |
| canon.fact_jv_allocation | 32 | JV gross production and partner entitlement per month | jv_id, period_id, entity_id, gross_oil_bbl, gross_gas_mscf, wi, entitlement_oil_bbl, entitlement_gas_mscf, oil_unit, gas_unit |
| canon.fact_jv_budget | 480 | operator budgets (gross) | jv_id, budget_year, budget_version, period_id, cost_code, gross_usd, ccy, status |
| canon.fact_jv_cash_call | 32 | JV cash calls | cash_call_id, jv_id, period_id, entity_id, called_usd, ccy, due_date |
| canon.fact_jv_dispute | 2 | operator query/dispute log | dispute_id, jv_id, raised_on, periods, kind, amount_usd, ccy, status, description |
| canon.fact_jv_invoice | 32 | JV partner billing statements | invoice_id, jv_id, period_id, entity_id, billed_usd, cash_call_applied_usd, net_due_usd, ccy, invoice_date |
| canon.fact_jv_jib | 193 | JIB lines: gross cost, WI applied, billed share | jv_id, period_id, line_no, cost_code, description, gross_usd, entity_id, wi_applied, billed_share_usd, ccy, afe_ref, capital, delivered_at, source_file, batch_id |
| canon.fact_jv_wi_published | 96 | WI as published by the operator | jv_id, period_id, partner_id, wi |
| canon.fact_lifting | 314 | liftings/cargoes (B/L and outturn) | lifting_id, asset_id, terminal_code, product_id, bl_date, bl_qty, outturn_qty, unit_id, customer_id, contract_id, batch_id |
| canon.fact_market_price | 2653 | daily Brent, regional gas index and product quotes | series_id, series_native, price_date, value, unit, snapshot_id, batch_id |
| canon.fact_meter_reading | 5000 | cumulative meter readings per well/day (latest record version) | meter_id, well_id, reading_date, cum_oil_bbl, cum_gas_mscf, record_version, oil_unit, gas_unit, batch_id |
| canon.fact_nomination | 64 | pipeline nominations vs actual per shipper | asset_id, period_id, shipper_id, nominated_bbl, actual_bbl, unit |
| canon.fact_osp_adjustment | 85 | realised price adjustments (OSP differential per grade/month) | grade, period_id, osp_diff_usd_bbl, unit, snapshot_id |
| canon.fact_payroll | 2600 | payroll per cost centre: actual (latest drop) and plan versions | kind, plan_version, period_id, cost_centre_id, entity_id, ccy, base_pay, allowances, total_cost, fte, headcount, delivered_at, source_file |
| canon.fact_period_balance | 4507 | TB vs aggregated GL per entity/period/account (reconciled balances) | entity_id, period_id, account_native, account_id, gl_net_usd, tb_net_usd, gl_net_func, tb_net_func, gl_lines, tb_lines |
| canon.fact_period_status | 17 | period close status (inert) | period_id, status, closed_at, accepted_at, accepted_by_persona, close_version |
| canon.fact_plan | 20969 | plan lines for all versions: budget, LE, working budget, strategic; txn/func/USD at the version's planning rate | version_id, line_no, entity_id, period_id, fiscal_year, fiscal_month, account_id, account_native, mgmt_line, in_ebitda, bridge_category, cost_centre_id, profit_centre_id, wbs_id, product_id, unit_id, qty, plan_ccy, amount_txn, plan_rate_usd, amount_usd, func_ccy, amount_func, version_kind, version_status, version_locked, note, batch_id |
| canon.fact_plan_submission | 109 | budget submission history (returned/resubmitted; inert) | submission_id, version_id, cost_centre_id, seq, submitted_at, status, reason, owner_persona, reviewer_persona |
| canon.fact_po_line | 191 | PO lines with account assignment | po_line_id, po_id, line_no, entity_id, supplier_id, created_on, doc_type, account_id, cost_centre_id, wbs_id, net_value, ccy, final_delivery, closed_on, batch_id |
| canon.fact_price_deck_point | 132 | deck assumption values per series and period | deck_id, version, series_id, period_key, value, unit |
| canon.fact_production_daily | 2500 | daily gross and net (gross x effective WI) per field | asset_id, prod_date, period_id, gross_oil_bbl, gross_gas_mscf, water_bbl, availability, wi, entity_id, net_oil_bbl, net_gas_mscf, gross_boe, net_boe, oil_unit, gas_unit, boe_unit, basis, batch_id |
| canon.fact_production_plan_daily | 5475 | daily production plan per plan version and field | plan_version, asset_id, plan_date, plan_gross_oil_bbl, plan_gross_gas_mscf, planned_availability, wi, plan_net_oil_bbl, oil_unit, gas_unit |
| canon.fact_rate_curve | 119 | synthetic USD rate curve points | curve, tenor, as_of, rate_pct |
| canon.fact_refinery_daily | 500 | refinery crude intake, utilisation, availability | asset_id, run_date, crude_intake_bbl, utilisation, availability, fuel_and_loss_bbl, unit |
| canon.fact_refinery_yield | 2500 | refinery output per product/day | asset_id, run_date, product_id, output_bbl, yield_pct, unit |
| canon.fact_sale | 1082 | sales invoices with benchmark, differential, premium, realised price, quantity and unit | invoice_id, kind, lifting_id, contract_id, customer_id, entity_id, asset_id, product_id, invoice_date, period_id, qty, unit_id, benchmark_price, differential, premium, realised_unit_price, invoice_ccy, amount, batch_id |
| canon.fact_target | 47 | approved 2027 targets per entity and metric | version_id, entity_id, metric, value, unit |
| canon.fact_tb_balance | 4507 | ERP trial balance (period movements) | entity_id, bukrs, period_id, account_native, account_id, func_ccy, debit_func, credit_func, debit_usd, credit_usd, group_ccy, line_count, batch_id |
| canon.fact_threshold_breach | 120 | closed-period variances vs the year's approved budget that breach materiality (cost centre, entity) | level, period_id, object_id, actual_usd, plan_usd, variance_usd, variance_pct, materiality_rule, abs_usd, pct, ccy, sign_convention |
| canon.fact_turnaround | 3 | refinery turnarounds | ta_id, asset_id, start_date, end_date, availability, scope, kind |
| canon.fact_variance_comment | 26 | variance commentary: template drafts (non-AI) and owner comments with source refs | comment_id, period_id, entity_id, mgmt_line, kind, author_persona, comment_text, source_refs, generated_by |
| canon.fact_vendor_invoice | 1302 | vendor invoices (PO-based and direct) | invoice_id, supplier_id, vendor_invoice_ref, entity_id, po_id, gr_id, invoice_date, due_date, amount, ccy, account_id, cost_centre_id, status, batch_id |
| canon.fact_well_downtime | 195 | well-days with downtime and reason | well_id, down_date, hours_down, unit, reason, planned, incident_ref |
| canon.fact_well_production_daily | 5000 | back-allocated daily well production | well_id, prod_date, hours_on, oil_bbl, gas_mscf, water_bbl, oil_unit, gas_unit, batch_id |
| canon.map_cc_owner | 50 | cost centre -> budget-owner position (from HR personas) | cost_centre_id, owner_position, persona_role |
| canon.ref_carryover_rule | 4 | carryover eligibility rules | rule_id, rule_text |
| canon.ref_doa | 9 | delegation of authority thresholds | action, approver_persona, id, max_usd |
| canon.ref_materiality | 3 | materiality thresholds | abs_usd, id, level, pct |
| canon.ref_scenario_sensitivity | 3 | scenario sensitivity definitions | driver, shock, measure, method, scenario_id |
| canon.reg_close_version | 16 | close versions with registered vs recomputed checksum (immutability) | close_version, period_id, checksum_registered, checksum_recomputed, line_count_registered, line_count, immutable_ok |
| canon.reg_dataset_version | 8 | plan version register: official/locked vs working, checksum registered vs recomputed | version_id, kind, fiscal_year, status, locked, approved_at, approver_persona, cutover_period, deck_id, checksum_registered, checksum_recomputed, row_count_registered, row_count, content_matches_register, label |
| canon.stg_gl | 15892 | GL staging (native codes + mapped ids) used for quarantine and TB reconciliation | bukrs, belnr, gjahr, buzei, monat, posting_date, blart, xblnr, cpudt, usnam, hkont, shkzg, wrbtr, waers, dmbtr, hwaer, dmbe2, kursf, kostl, prctr, vbund, lifnr, kunnr, projk, menge, meins, matnr, zuonr, batch_id, entity_id, account_id, cost_centre_id, profit_centre_id, partner_entity_id, supplier_id, customer_id, wbs_id, product_id, unit_id |

## dq

| Table | Rows (tiny) | Purpose | Columns |
|---|---|---|---|
| dq.exception | 0 | DQ exceptions of the last validation | code, rule_id, severity, detail, resolution_state |
| dq.quarantine | 0 | rows excluded from facts because a native code did not map | source_id, source_table, source_key, reason, severity, batch_id, resolution_state |

## meta

| Table | Rows (tiny) | Purpose | Columns |
|---|---|---|---|
| meta.batch | 18 | raw batch register (manifests) | batch_id, checksum, effective_period, extracted_at, high_water_mark, ingested_at, mode, row_counts, schema_version, seq, source_id, status, table_hwm, tables |
| meta.build | 1 | build parameters | namespace, profile, seed, as_of |

## Raw layer views (per source)

| View | Source table |
|---|---|
| raw.capex_afe_changes | CAPEX: afe_changes |
| raw.capex_afes | CAPEX: afes |
| raw.capex_carryover_allocations | CAPEX: carryover_allocations |
| raw.capex_carryover_candidates | CAPEX: carryover_candidates |
| raw.capex_carryover_rules | CAPEX: carryover_rules |
| raw.capex_commitments | CAPEX: commitments |
| raw.capex_cost_actuals | CAPEX: cost_actuals |
| raw.capex_eac_versions | CAPEX: eac_versions |
| raw.capex_forecast_spend | CAPEX: forecast_spend |
| raw.capex_milestones | CAPEX: milestones |
| raw.capex_phasing | CAPEX: phasing |
| raw.capex_projects | CAPEX: projects |
| raw.capex_wbs_elements | CAPEX: wbs_elements |
| raw.comm_contracts | COMM: contracts |
| raw.comm_counterparties | COMM: counterparties |
| raw.comm_crude_receipts | COMM: crude_receipts |
| raw.comm_liftings | COMM: liftings |
| raw.comm_refinery_daily | COMM: refinery_daily |
| raw.comm_refinery_yields | COMM: refinery_yields |
| raw.comm_sales_invoices | COMM: sales_invoices |
| raw.comm_stock_daily | COMM: stock_daily |
| raw.comm_turnarounds | COMM: turnarounds |
| raw.doc_document_links | DOC: document_links |
| raw.doc_documents | DOC: documents |
| raw.erp_bkpf | ERP: bkpf |
| raw.erp_bseg | ERP: bseg |
| raw.erp_budget_transfers | ERP: budget_transfers |
| raw.erp_cepc | ERP: cepc |
| raw.erp_close_reconciliations | ERP: close_reconciliations |
| raw.erp_close_versions | ERP: close_versions |
| raw.erp_csks | ERP: csks |
| raw.erp_fiscal_periods | ERP: fiscal_periods |
| raw.erp_kna1 | ERP: kna1 |
| raw.erp_lfa1 | ERP: lfa1 |
| raw.erp_mara | ERP: mara |
| raw.erp_period_status | ERP: period_status |
| raw.erp_plan_lines | ERP: plan_lines |
| raw.erp_plan_submissions | ERP: plan_submissions |
| raw.erp_plan_targets | ERP: plan_targets |
| raw.erp_plan_versions | ERP: plan_versions |
| raw.erp_ska1 | ERP: ska1 |
| raw.erp_t001 | ERP: t001 |
| raw.erp_tb_balances | ERP: tb_balances |
| raw.erp_variance_comments | ERP: variance_comments |
| raw.hr_headcount | HR: headcount |
| raw.hr_movements | HR: movements |
| raw.hr_payroll_actual | HR: payroll_actual |
| raw.hr_payroll_plan | HR: payroll_plan |
| raw.hr_positions | HR: positions |
| raw.jv_cash_calls | JV: cash_calls |
| raw.jv_disputes | JV: disputes |
| raw.jv_jib | JV: jib |
| raw.jv_jv_master | JV: jv_master |
| raw.jv_operator_budget | JV: operator_budget |
| raw.jv_partner_invoice | JV: partner_invoice |
| raw.jv_production_allocation | JV: production_allocation |
| raw.jv_wi_schedule | JV: wi_schedule |
| raw.mkt_cpi | MKT: cpi |
| raw.mkt_deck | MKT: deck |
| raw.mkt_deck_point | MKT: deck_point |
| raw.mkt_fx_rate | MKT: fx_rate |
| raw.mkt_market_price | MKT: market_price |
| raw.mkt_osp_adjustment | MKT: osp_adjustment |
| raw.mkt_rate_curve | MKT: rate_curve |
| raw.proc_commitment_snapshot | PROC: commitment_snapshot |
| raw.proc_goods_receipts | PROC: goods_receipts |
| raw.proc_po_lines | PROC: po_lines |
| raw.proc_project_allocations | PROC: project_allocations |
| raw.proc_purch_orgs | PROC: purch_orgs |
| raw.proc_purchase_orders | PROC: purchase_orders |
| raw.proc_requisitions | PROC: requisitions |
| raw.proc_suppliers | PROC: suppliers |
| raw.proc_vendor_invoices | PROC: vendor_invoices |
| raw.prod_downtime_events | PROD: downtime_events |
| raw.prod_facility_daily | PROD: facility_daily |
| raw.prod_field_daily | PROD: field_daily |
| raw.prod_meter_readings | PROD: meter_readings |
| raw.prod_nominations | PROD: nominations |
| raw.prod_nonop_daily | PROD: nonop_daily |
| raw.prod_production_plan | PROD: production_plan |
| raw.prod_well_daily | PROD: well_daily |
| raw.prod_well_downtime | PROD: well_downtime |
