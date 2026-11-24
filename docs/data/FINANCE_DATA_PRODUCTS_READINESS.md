# Finance data products — quality and readiness (Step 01)

Status: 12 Nov 2026, run `2026-11-12T18:47:15Z` on code `8b510b72`. Deliverable 2 of
[DATA_FOUNDATION_SPEC.md](DATA_FOUNDATION_SPEC.md) §7. Machine-readable:
[`evidence/step01_readiness_qarnet_energy_group.json`](evidence/step01_readiness_qarnet_energy_group.json),
[`evidence/step01_readiness_cedarline_group.json`](evidence/step01_readiness_cedarline_group.json).

Checks run on the **contract entities** — the same `WITH <binding>` SQL the app reads through
(`auto_ontology/server/fpa/data.py`) — plus the generator's own 14 SQL reconciliations on the raw warehouse
(`modules/budgeting_fpa/data/fixtures/generate.py` `SQL_CHECKS`). No formula was written a second time.

## 0. Verdict

| | Qarnet | Cedarline |
|---|---|---|
| Hard data-quality checks (DQ-01…13, 15, 16, 17) | **all PASS** | **all PASS** |
| Generator reconciliations (14) | **14/14 PASS** | **14/14 PASS** |
| Provenance (DQ-18) | **FAILED** — `warehouse-seeded`, no ETL run | same |
| Freshness SLA (DQ-14) | NOT_RUN — no approved SLA policy | same |
| Commitments (DQ-11, soft) | WARN — exceptions disclosed | WARN |
| Data products | 6 candidates, all **BLOCKED** (only on DQ-18) | same |
| FY2025 actuals · FY2026 YTD · FY2025 comparable YTD | **READY_WITH_DISCLOSED_LIMITATIONS** | same |
| FY2026 full-year outlook | **BLOCKED** — no released outlook | **BLOCKED** |
| FY2027 assumptions & targets | READY_WITH_DISCLOSED_LIMITATIONS (draft) | same |

The data is clean and reconciles. What it is not: **ETL-proven** and **certified**. Both stay that way until a pipeline
run and named approvals exist; the checker cannot and does not certify.

## 1. Checks (both organisations)

| ID | FIN-DQ | Check | Qarnet | Cedarline | Evidence (Qarnet unless stated) |
|---|---|---|---|---|---|
| DQ-01 | — | contract shape, 19 entities | PASS | PASS | 0 missing columns, 0 empty entities |
| DQ-02 | 01 | unique grain + source record id | PASS | PASS | 0 duplicate keys in 18 entities; 0 duplicate `source_system + source_record_id` |
| DQ-03 | 12 | referential integrity | PASS | PASS | 0 orphans in 9 relations |
| DQ-04 | 02 | actuals only in closed periods | PASS | PASS | cutoff 2026-10, 22 closed, 2026-11 open; 0 facts outside closed months |
| DQ-05 | — | sign convention | PASS | PASS | revenue +, all expense lines −; interest not asserted (can be net income) |
| DQ-06 | 04 | journal ↔ `pl_actual` | PASS | PASS | 1,298 = 1,298 rows; amount difference 0.00 (Cedarline 638 = 638, 0.00) |
| DQ-07 | 04 | P&L accounts → canonical lines | PASS | PASS | 7 P&L accounts (Cedarline 14), 0 unmapped, all 7 lines have rows |
| DQ-08 | 05 | assets = liabilities + equity | PASS | PASS | 110/110 entity-months (Cedarline 88/88), tolerance 0.01 |
| DQ-09 | 06 | cash roll-forward | PASS | PASS | 21 months; **indirect method** from balances + P&L — no independent cash-flow facts exist |
| DQ-10 | 09 | FTE roll-forward + chain | PASS | PASS | 462 rows, 0 breaks (Cedarline 132) |
| DQ-10b | 09 | personnel GL = HR cost | PASS | PASS | 110 unit-months, 0 differences |
| DQ-11 | 08 | commitment chain | WARN | WARN | 0 PO without PR; 1 invoice without PO; 1 possible duplicate (Cedarline 7, by PO line + amount — a heuristic, the generator's stricter rule finds 1 deliberate one); 1 GR reversal; 1 reversed invoice; 0 invoice journals missing from the GL |
| DQ-12 | — | FX and external vintage | PASS | PASS | single currency (AED / EUR); FX for every closed month; every external value has `published_on`, none in the future (max 2026-11-10), none before its period |
| DQ-13 | 07 | intercompany nets to zero | PASS | PASS | 22 months |
| DQ-14 | — | freshness SLA | NOT_RUN | NOT_RUN | last close 2026-11-05 17:00Z; no approved SLA policy to measure against |
| DQ-15 | — | HR position detail restricted | PASS | PASS | `RESTRICTED = {"position"}` in `fpa/data.py`; unit test `test_position_is_restricted`; 0 position rows read |
| DQ-16 | — | approved FP&A metrics | PASS | PASS | 13 metrics in force (revenue … headcount), 0 conflicts; all are version 1 from `metrics.yaml`, **0 stored versions** — no person has yet approved a change |
| DQ-17 | — | plan / forecast separation | PASS | PASS | 0 outlook plans; 0 released forecasts; 4 draft forecasts (Cedarline 5) kept as drafts |
| DQ-18 | — | lineage refs on the snapshot | **FAILED** | **FAILED** | `run_ref` null: no pipeline produced these rows |

Generator reconciliations (all 0 failures, both organisations): `bs_balanced`, `bs_assets_eq_liabilities_equity`,
`equity_moves_by_profit_and_dividends` (the equity gaps are attributed to dividends by the check; **no dividend facts
exist** to prove each one), `cash_explained_by_cfo_cfi_cff`, `working_capital_days`, `revenue_eq_volume_x_price`,
`headcount_rollforward`, `personnel_gl_eq_hr`, `intercompany_nets_to_zero`, `commitment_edge_cases`,
`invoices_within_ledger`, `periods_and_cutoff`, `positions_vs_headcount` (exactly the one deliberate mismatch),
`commitments_by_budget_code` (information).

FIN-DQ-03 (balanced journals): NOT_APPLICABLE — the ledger is a one-sided monthly P&L feed by design; decision O-1.
FIN-DQ-10 (revenue semantics) and FIN-DQ-11 (currency & unit): single-currency groups, one revenue measure
(`pl_actual` line `revenue`); nothing to separate yet.

## 2. Candidate data products

Content hash = sha256 over the ordered contract rows (`scripts/step01/check.py` `content_hash`). **Two consecutive
runs produced identical hashes for all 12 products** (DF-AC07 at checker level). Prefixes below; full values in the JSON.

| Product (v1.1 §10.1) | Entities | Qarnet rows | Range | Qarnet hash | Lifecycle |
|---|---|---|---|---|---|
| `finance.actuals` | `pl_actual` | 1,298 | 2025-01…2026-10 | `2465a3a4b030` | BLOCKED (DQ-18) |
| `finance.balance_snapshot` | `bs_balance` | 1,540 | 2025-01…2026-10 | `ef2282d9d13f` | BLOCKED (DQ-18) |
| `finance.production_drivers` | `driver_actual` | 792 | 2025-01…2026-10 | `f1063025f76e` | BLOCKED (DQ-18) |
| `finance.headcount_costs` | `headcount_monthly` | 462 | 2025-01…2026-10 | `7a60120100ad` | BLOCKED (DQ-18) |
| `finance.budget_commitments` | PR, PO, GR, invoice | 376 | 2026 | `8262942d…`, `c7f6a327…`, `eacfe1fe…`, `26272561…` | BLOCKED (DQ-18; DQ-11 WARN) |
| `finance.market_assumptions` | `external_series`, `fx_rate` | 66 | 2025-01…2026-10 | `1bf56ef9…`, `2f23a5cb…` | BLOCKED (DQ-18) |

Certification state of every product: `candidate`, approvals `[]`. Not built: `forecast_baseline` (no released
forecast), `budget_baseline` (FY2026 approved exists in the store, but the product registry that would pin it does
not), `knowledge_policy_pack` (0 documents for Qarnet). The product/version records themselves (`data_product`,
`data_product_version`) are not created: decision O-2 (where new tables live) comes first.

**If DQ-18 is set aside** (an owner decision to accept `warehouse-seeded` for the demo, O-6), every product would be
VALIDATED: no other hard check fails.

## 3. Readiness per period class (Qarnet)

| Class | Status | Basis |
|---|---|---|
| FY2025 actuals | READY_WITH_DISCLOSED_LIMITATIONS | 12/12 closed months, P&L and BS for all 5 entities, 0 gaps; limitation: warehouse-seeded |
| FY2026 YTD | READY_WITH_DISCLOSED_LIMITATIONS | Jan–Oct closed; **0 actual rows after the cutoff**; Nov–Dec open/future; budget reference `plan-fy2026-approved` (approved, frozen, 708 lines) — its `approved_at` is the seed date, not a historical approval (earlier inventory §2.3) |
| FY2025 comparable YTD | READY_WITH_DISCLOSED_LIMITATIONS | 2025-01…10, same entities, binding and sign convention |
| FY2026 full-year outlook | **BLOCKED** | no `outlook` plan and no approved/published forecast; 4 draft forecasts, each with 660 driver values for 2026-11…2027-10, exist and stay drafts — decision O-4 |
| FY2027 assumptions & targets | READY_WITH_DISCLOSED_LIMITATIONS | `plan-fy2027-draft` (draft); 5 EBITDA targets per BU; submissions 3 submitted, 1 returned, 1 in progress; **0 FY2027 budget lines** (Cedarline: 144) |

Cedarline is identical in status (outlook BLOCKED, FY2027 draft with 4 revenue targets and 144 budget lines).

## 4. Blockers, owners and routing (Step 01 §6 failure routing)

| # | Blocker | Blocks | Routed to | Resolution path |
|---|---|---|---|---|
| B-1 | No source → ETL run (DQ-18) | ETL-proven claims, certification | Data Engineer | Dagster POC after O-1/O-3 ([POC results](QARNET_SOURCE_TO_ETL_POC_RESULTS.md)) |
| B-2 | No released FY2026 outlook | full-year outlook claims, targets needing a full year | Head of FP&A | release through W02 G4, or accept a YTD-only baseline (O-4) |
| B-3 | No approved freshness SLA (DQ-14) | stale/fresh signals | Data Steward + Admin | policy in Governance & Settings (v1.1 §13.10) |
| B-4 | No product registry records | pinning a certified snapshot | Data Product Owner | Step 09 after O-2 |
| B-5 | Commitment exceptions (DQ-11) | nothing (soft) | Data Steward | review; they are deliberate fixture edge cases |
| B-6 | No Qarnet documents | strategy/guideline claims | Data Steward | Phase 1 document set (gated) |
| B-7 | Qarnet FY2027 has no budget lines | bottom-up vs target comparison | FP&A Analyst | W01 collect step, not seeding |

No head-of-FP&A override applies to DQ-08, DQ-09 or DQ-15 (hard integrity/security).

## 5. Acceptance status (Step 01 §13.2)

| AC | Result |
|---|---|
| DF-AC01 inventory | **PASS** — 9 databases, 134 tables, 0 unreachable |
| DF-AC02 binding | **PASS** — 19/19 entities, both organisations |
| DF-AC03 fiscal boundary | **PASS** — cutoff 2026-10, no actuals after it |
| DF-AC04 reconciliation | **PASS** — DQ-06, DQ-08, DQ-09 (indirect), DQ-13 |
| DF-AC05 scenario isolation | **PASS** — DQ-17 |
| DF-AC06 provenance | **PASS** — reported truthfully as `warehouse-seeded` |
| DF-AC07 idempotent replay | **PARTIAL** — identical hashes over two runs; pipeline replay needs the POC |
| DF-AC08 invalid input | **PASS** — unit tests: failed/unknown hard check → BLOCKED / NOT_VERIFIED |
| DF-AC09 staleness | OPEN — needs an SLA policy and a registry |
| DF-AC10 cross-tenant | NOT RE-RUN — existing scope tests; the checker reads as database owner |
| DF-AC11 HR fields | **PASS** — DQ-15 + unit test |
| DF-AC12 signs | **PASS** — DQ-05, DQ-06 |
| DF-AC13 metric governance | **PASS** — DQ-16 (13 approved, 0 conflicts) |
| DF-AC14 external vintage | **PASS** — DQ-12 |
| DF-AC15 plan store preserved | **PASS** — read-only connections; no write path in the checker |
| DF-AC16 W01 G1 | **PASS (by reference)** — G1 keeps `fpa_cutoff_closed` as its hard control (`W01_annual_budget.yaml`) |
| DF-AC17 no premature deprecation | **PASS** — nothing deleted; dependency map lists every consumer |
| DF-AC18 scheduler | **PASS** — one owner per asset (only the metadata schedulers exist) |
| DF-AC19 readiness endpoint | **CONTRACT ONLY** — JSON shape here; HTTP endpoint in Step 05 |
| DF-AC20 baseline compatibility | **PASS (contract)** — certified refs absent, outlook absence explicit |
| DF-AC21 documentation | **PASS** — every figure here is in the evidence JSON |
