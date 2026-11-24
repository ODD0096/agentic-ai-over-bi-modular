# Fixtures and expected results (registry version 1)

Registry: `config/fixtures.yaml` (fixture_id, description, systems, key records, expected values, evidence documents,
assertions). Each assertion is a query in `analytics/fixtures.py`; `validate` runs them all. DQ injection cases:
`config/dq_injections.yaml`. Values below were **measured** on the tiny and demo profiles (seed 20261113, as-of 2026-11-13).

## FX-A-OCT2026-UPSTREAM-EBITDA — October 2026 Upstream EBITDA

| Item (USD m) | Expected | tiny (computed) | demo (computed) |
|---|---|---|---|
| Approved budget EBITDA (BUD-2026) | 468 | 468.000 | 468.000 |
| Accepted actual EBITDA (ACT-2026-10) | 431 | 431.000 | 431.000 |
| Variance | −37 | −37.000 | −37.000 |
| Price | +26 | +26.000 | +26.000 |
| Volume / downtime | −44 | −44.000 | −44.000 |
| Lifting / intervention cost | −11 | −11.000 | −11.000 |
| FX | −3 | −3.000 | −3.000 |
| Other | −5 | −5.000 | −5.000 |

Tolerance USD 1,000 per component; residual of the identity < USD 1. Method: FINANCIAL_LOGIC.md §11.
Traceable records: historian days FLD-UAE-B 2026-10-07..15 at availability 0 and 10-16 at 0.5 (`fact_production_daily`,
events with `incident_ref` INC-2026-UAEB-01), well downtime and meter readings, budget production plan
(PLAN-BUD-2026), liftings/sales of October (FLD-OMN-A heel calibrated: base 184,919 bbl → 66,711 bbl, +118,208 bbl lifted),
OSP ALPHA-BLEND 2026-10 = 1.9174 USD/bbl (base 0.80), GBP subsea repair receipt (tiny GBP 2,405,179.20; demo
2,426,178.67), USD intervention receipt on the expensed AFE (tiny 8,118,730.55; demo 8,093,321.18; AFE approved
9.1m, CFO DoA), AED incident-response receipt (AED 22,331,438.57 = USD 6,080,718.52), BUD-2026 central allocation
(AED 5,645,817.46 = USD 1,537,322.67). Evidence: DOC-INC-INC-2026-UAEB-01 (shutdown log), DOC-AFE-<fixture AFE>,
DOC-MVN-2026-10 (template variance note), DOC-CLOSE-2026-10. Assertions: bridge_matches_targets,
bridge_sql_equals_python, uaeb_shutdown_nine_days, intervention_afe_linked, oct_closed_and_locked.

## FX-B-BRENT-DECKS-2027 — Brent 65 / 80 / 90

Decks PD27-LOW/BASE/HIGH v1 (effective 2026-07-01, superseded; base 78) and v2 (approved 2026-10-16, effective
2026-10-15): Brent 65 / 80 / 90, FX and OSP assumptions per deck. `cli scenario --id BRENT_DECKS_2027`
(`analytics/scenario.py`) recomputes from canonical inputs; nothing is stored. Demo results (USD m):

| Case | Brent | Oil revenue | EBITDA | Capex (deferral) | FCF | Closing net debt | ND/EBITDA | Headroom (3.0×) | FCF break-even Brent |
|---|---|---|---|---|---|---|---|---|---|
| LOW | 65 | 5,325.5 | 3,848.7 | 1,811.7 (504.6 deferred) | 1,443.2 | 1,995.2 | 0.52× | 9,550.9 | 52.0 |
| BASE | 80 | 6,579.4 | 5,102.6 | 2,316.3 | 2,042.0 | 1,396.4 | 0.27× | 13,911.4 | 51.7 |
| HIGH | 90 | 7,415.3 | 5,938.5 | 2,316.3 | 2,777.6 | 660.8 | 0.11× | 17,154.8 | 51.5 |

Inputs (demo): sold oil 81.95 mbbl (PLAN-BUD-2027-WRK × effective WI × (1 − 0.15%)), plan EBITDA 5,102.6m, plan capex
2,300.6m (approved-AFE phasing + unapproved 2027 envelope), approved carryover 15.7m, interest 132m, opening net debt
1,438.4m (GL 2026-10: borrowings 2,400m − cash 961.6m), planned distribution 2,000m, cash tax 12% of EBITDA.
The base case reproduces the plan's crude revenue (assertion). Tiny uses the same plan inputs but a shorter cash
history (opening net debt 558.8m), so its net-debt figures differ; ordering assertions hold in both.

## FX-C fixtures (budget inputs, close, variance/forecast, transfers/carryover, JV/capex risk)

| Fixture | What the data contains | Assertions |
|---|---|---|
| FX-C-BUDGET-INPUTS | BUD-2026 locked by cost centre; HR-PLAN-2026 equals budget staff cost (NEG-002 checked); AFE phasing; 2027 targets (TGT-2027); BUD-2027 submissions incl. returned and resubmitted; budget assumption register v1/v2 | budget_locked_and_unchanged, returned_submissions_present, hr_plan_matches_budget_staff_cost, cc_owner_mapping_complete |
| FX-C-CLOSE-OCT2026 | 2026-10 closed 2026-11-06, ACT-2026-10 locked; IC in-transit difference 1500/5100; unallocated line on 599990 (MJ-2026-10-0042, AED 1,542,500) with a management adjustment *proposal* document (not posted) | oct_close_items_present |
| FX-C-VARIANCE-FORECAST | October template drafts (labelled "template (non-AI)") and owner comments with source refs; LE1–LE3 locked with cutovers, LE4 working; MAPE per LE; threshold breaches vs materiality | comments_with_refs, le_versions_with_cutover, forecast_accuracy_computable, threshold_breaches_present |
| FX-C-TRANSFERS-CARRYOVER | 30 transfers (22 approved with DoA approver by amount, 5 candidates, 3 rejected); available funds per cost centre; carryover candidates with CR-1..CR-4 results and separate approved allocations (tiny 4, demo 7) | transfers_follow_doa, available_funds_computed, carryover_separate_and_eligible |
| FX-C-JV-CAPEX-RISK | DSP-QJV-2026-01 (WI 30% billed vs 32.5% effective; USD 1,655,580.09) equals the computed difference; DSP-UJV-2026-02 (WO-U-0917, USD 2.7m NEG share) open; QAT-JV compression AFE with rising EAC (overrun risk); AFEs ≥ 90% consumed | jv_wi_difference_equals_dispute, jv_operator_dispute_present, afe_overrun_and_90pct |

O&G pack coverage as data: price decks low/base/high; AFE tracking with the 90% flag; JV WI checks; refinery
turnarounds per unit; Brent break-even (scenario); reforecast trigger — demo: Brent above the LE26Q2 deck by more than
USD 5 for 36 consecutive trading days (2026-09-01..2026-10-20).

## DQ injection cases (deterministic, reversible)

| Case | Source change | Expected exceptions (tiny, measured) |
|---|---|---|
| unmapped_account | ERP doc at 1500 on account 699999 (no mapping) | DQ-MAP-ACCOUNT 1 (line quarantined) |
| stale_hr_extract | HR drops after 2026-08 withheld | DQ-HR-STALE 1, DQ-FRESH-SRC-HR 1 |
| duplicate_vendor_invoice | invoice re-entered under VI-9999001 | DQ-PROC-DUP-INVOICE 1 |
| missing_fx_rate | Oct snapshot v3 without EUR 2026-10-05..16 | DQ-FX-MISSING 14 (predicted from clean data before injecting), DQ-REC-R03 1 |
| out_of_period_gl_line | doc dated 2026-09-29 entered on the as-of date | DQ-ERP-OUT-OF-PERIOD 1, DQ-REC-R12 1 (ACT-2026-09 checksum changed) |
| stale_commodity_deck | PD27-BASE v2 withheld (v1 as of 2026-06-26) | DQ-MKT-STALE-DECK 1 |

`inject --revert <case>` restores the source and re-ingests in full; the baseline is clean again. All six are verified
by the tests on tiny. On demo, five were run and matched (unmapped_account 1, stale_hr_extract 1+1,
duplicate_vendor_invoice 1, missing_fx_rate 41 + R03 1, out_of_period_gl_line 1 + R12 1, each reverted to a clean
baseline); stale_commodity_deck on demo was not completed because the host disk filled up (see SEED_RUNBOOK.md).

## Clean baseline

After `pipeline` (seed → ingest → publish incremental → ingest → canonical): 300 rules, 0 errors, 0 warnings, 7/7
fixtures pass, on tiny and demo. Known *business* exceptions (open JV disputes, IC in transit, the unallocated line)
are reported in `known_business_exceptions` of the report, not as DQ failures. Before the incremental stage the
validation correctly flags the pending late corrections (HR Sep v1 vs GL, frozen meter readings).
