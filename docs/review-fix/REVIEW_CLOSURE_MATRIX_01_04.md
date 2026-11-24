# Review closure matrix — Steps 01–04 (master fix prompt, deliverable 1)

Status words (master fix prompt, rule 1): `FIXED_TESTED`, `VERIFIED_EXISTING`, `DEFERRED_WITH_EXPLICIT_GATE`,
`BLOCKED_WITH_EVIDENCE`. Branch `feat/pp-w01` (integration of `feat/pp-widgets`, `feat/pp-agents`,
`feat/pp-projects`). Nothing deferred or untested is reported as fixed.

## Step 01 — Data foundation (10)

| ID | Finding | Evidence / action | Commit | Test | Status | Residual risk / owner |
|---|---|---|---|---|---|---|
| S01-R-01 | Runtime inventory | Read-only live inventory of all 4 organisations, 9 databases, 134 tables, exact counts, periods, catalog/ontology coverage, provenance (`docs/data/FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md`, evidence JSON) | `d10c3416` (Step 01) | `scripts/step01/check.py` run twice, identical hashes; `scripts/step01/tests` 10 passed | `FIXED_TESTED` | ACL per table not inventoried (owner/data-steward register does not exist) — Data Steward |
| S01-R-02 | Dagster conflict | No Dagster dependency, service or run table anywhere; the only schedulers are the metadata ones; the new GL pipeline has **no** scheduler (manual), so no double ownership; replay is a no-op (`NO_CHANGE`) | `604bbffb` | live run 2 → `NO_CHANGE`; `data_ops/tests` 6 passed | `FIXED_TESTED` (no conflict exists) | Dagster adoption is decision O-3 — owner |
| S01-R-03 | Warehouse-first fixture | Separate simulated SAP source `qarnet_sap_sim` built from the generator model (not the warehouse) → recorded pipeline → `qarnet_etl` raw/silver/candidate; candidate equals today's warehouse `pl_actual` (same business hash); fixture stays labelled `DIRECT_WAREHOUSE_FIXTURE` | `604bbffb` | live run: all checks PASS, equivalence PASS; unit tests 6 passed | `FIXED_TESTED` (P&L actuals only) | balances, drivers, commitments, HR not yet piped — Data Engineer |
| S01-R-04 | FY2026 official outlook | `GET /api/fpa/forecast/readiness`: Qarnet `NO_MODEL` (0 models, 0 runs, 0 released outlooks); readiness doc keeps FY2026 full-year `BLOCKED`, YTD qualified | `6d0aa228`, `d10c3416` | `test_fpa_forecast_readiness.py` 6 passed; live states recorded | `FIXED_TESTED` | an outlook needs W02 G4 (O-4) — Head of FP&A |
| S01-R-05 | Widget and ontology contracts | see Step 02 rows (registry contract, evidence refs) | — | — | see S02 | — |
| S01-R-06 | Legacy module_id | Generated dependency graph (`docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md`, `step01_fpa_legacy_deps.json`); module id kept; 14 templates + 58 work items live with it; switch-off keeps every reference | `6e064281`, `9ad524af` | `test_fpa_legacy_switch.py` 7 passed | `FIXED_TESTED` | DB-stored links not scanned by `git grep` (map §5) — Platform Admin |
| S01-R-07 | Duplicate snapshots | No snapshot or product table added; the only new tables are `data_pipeline_run` (run record) and the ETL databases; the fpa_* store is untouched | `604bbffb` | — | `VERIFIED_EXISTING` | product registry tables (Step 09) must reuse, not copy — Data Product Owner |
| S01-R-08 | Financial tolerance / grain | Existing thresholds reused (0.01 per line; no global %); negative tests plant defects (BS, cash pool/CF, personnel GL, headcount, open-month posting) and each check FAILS | `8b2cc6c8` | `test_finance_checks_negative.py` 6 passed | `FIXED_TESTED` | FX/currency negative case only via DQ-12 code path (single-currency demo) — Controller |
| S01-R-09 | Duplicate document ingest | One document index (`harness_rag`, used by `work/documents.py`); no FP&A-specific index exists | — | grep evidence | `VERIFIED_EXISTING` | Qarnet has 0 documents (Phase 1 data) — Data Steward |
| S01-R-10 | Provenance tiers | `fpa/provenance.py`: six tiers in order of trust, labels; every warehouse `DIRECT_WAREHOUSE_FIXTURE`; ETL candidate `DERIVED_VALIDATED`; checker manifests carry the tier id | `bdb3a759`, `604bbffb` | `test_fpa_provenance.py` 3 passed | `FIXED_TESTED` | rendering in widgets: see S02 — Product |

## Step 02 — Widget registry (16)

Detail and test names: [`docs/widgets/STEP02_CLOSURE.md`](../widgets/STEP02_CLOSURE.md),
[`WIDGET_SECURITY_TEST_REPORT.md`](../widgets/WIDGET_SECURITY_TEST_REPORT.md),
[`WIDGET_PARITY_REPORT.md`](../widgets/WIDGET_PARITY_REPORT.md). Package branch `feat/pp-widgets` (8 commits), merged `11361c58`.

| ID | Finding | Evidence / action | Status | Residual |
|---|---|---|---|---|
| S02-R-01 | Breaking module deprecation | module id kept, aliases, legacy flag; switch-off + retirement with restore | `FIXED_TESTED` (Step 02 part; full W01–W07 replay is Step 10) | — |
| S02-R-02 | Cache and share leaks | cache key with entitlement digest, scope, versions; cross-tenant, BU and HR negative tests | `FIXED_TESTED` | — |
| S02-R-03 | Duplicate tile IDs | generated alias map `module+provider+dashboard+tile`, `kpis` split | `FIXED_TESTED` | — |
| S02-R-04 | Forecast hallucination | forecast provider → NOT_READY for Qarnet; drafts labelled Draft | `FIXED_TESTED` | — |
| S02-R-05 | Mixed temporal semantics | value_class, cutoff, time basis per series in the result | `FIXED_TESTED` | — |
| S02-R-06 | Uncontrolled widget writes | widgets read-only; mutations refused | `FIXED_TESTED` | — |
| S02-R-07 | Second metric authority | metric refs only; registry reconciliation (revenue, EBITDA to the cent) | `FIXED_TESTED` | — |
| S02-R-08 | Overbuilding | 12 definitions + P0 adapters; no new dashboards | `FIXED_TESTED` (scope) | — |
| S02-R-09 | Workbench functional loss | workbench actions inventoried; replacements belong to Steps 04–10 | `DEFERRED_WITH_EXPLICIT_GATE` (L-05) | legacy workbench is off; its actions return in later steps |
| S02-R-10 | Unofficial widget facts | no fact store; result carries source/plan/engine refs + hash | `FIXED_TESTED` | — |
| S02-R-11 | AI arbitrary execution | AI drafts only, allowlisted providers, no SQL, publish needs a person | `FIXED_TESTED` | — |
| S02-R-12 | Broken historic links | old dashboard routes show the retired notice; typed redirects are Step 08 | `DEFERRED_WITH_EXPLICIT_GATE` (L-09) | — |
| S02-R-13 | Layout triggers compute | placement update never recomputes (test) | `FIXED_TESTED` | — |
| S02-R-14 | Dagster ≠ certified | widgets show provenance; certification needs Step 09 registry | `FIXED_TESTED` (widget side) | — |
| S02-R-15 | Actual retirement path | flag + retired routes; physical removal Step 10 | `DEFERRED_WITH_EXPLICIT_GATE` (M5) | — |
| S02-R-16 | Widget overcrowding | composition limits belong to the dashboards (Step 08) | `DEFERRED_WITH_EXPLICIT_GATE` | — |

## Step 03 — Agent registry & prompt library (18)

Detail: [`docs/agents/STEP03_TEST_REPORT.md`](../agents/STEP03_TEST_REPORT.md),
[`AGENT_PROMPT_POLICY_MIGRATION.md`](../agents/AGENT_PROMPT_POLICY_MIGRATION.md). Package branch `feat/pp-agents` (8 commits).

| ID | Finding | Status | Note |
|---|---|---|---|
| S03-A3-01 | Prompt override not used by Work | `FIXED_TESTED` | one resolver; after the Step 04 merge the run pin hashes the resolved bundle actually sent (`e6082b75`) |
| S03-A3-02 | Direct Work provider bypass | `FIXED_TESTED` | server-owned context, capability allowlist, tracing |
| S03-A3-03 | Chat-only text-to-SQL | `FIXED_TESTED` | refused from Work, review, widgets, schedules, agents, forged turns |
| S03-A3-04 | LLM approval | `FIXED_TESTED` | agents read/propose only |
| S03-A3-05 | Legacy ID coupling | `FIXED_TESTED` | aliases; historic audit unchanged |
| S03-A3-06 | Mutable prompt versions | `FIXED_TESTED` | immutable revisions with sha256; approval recorded with person and reason (not cryptographically signed) |
| S03-A3-07 | Silent prompt fallback | `FIXED_TESTED` | decision-critical run fails closed; prework does not auto-retry |
| S03-A3-08 | Manifest tools not enforced | `FIXED_TESTED` | declared ∩ deployed ∩ origin ∩ scope |
| S03-A3-09 | Wrong eval case types | `FIXED_TESTED` | eval adapter; `evals.run budgeting_fpa --ci` 11/11 (1 LLM case skipped) |
| S03-A3-10 | AI fabricated finance output | `FIXED_TESTED` (deterministic checks and evals) | analyst/target advisor have no runtime yet |
| S03-A3-11 | Head admin bypass | `FIXED_TESTED` | |
| S03-A3-12 | Parallel runtime duplication | `VERIFIED_EXISTING` (design) | no new orchestrator |
| S03-A3-13 | Ten workers overbuilt | `FIXED_TESTED` | 3 active, 7 draft profiles |
| S03-A3-14 | Statuses diverge | `FIXED_TESTED` | |
| S03-A3-15 | Self-approved critical prompt | `FIXED_TESTED` | four-eyes |
| S03-A3-16 | Task Cockpit too dense | `DEFERRED_WITH_EXPLICIT_GATE` | Task Cockpit is Step 07 |
| S03-A3-17 | AI duplicate metrics | `DEFERRED_WITH_EXPLICIT_GATE` (partial) | composer reuse check exists; wiring to the registry composer API follows |
| S03-A3-18 | Unreproducible older prompts | `FIXED_TESTED` | `LEGACY_UNPINNED` |

## Step 04 — Project creation & work assignment (16)

Detail: [`docs/projects/STEP04_TEST_REPORT.md`](../projects/STEP04_TEST_REPORT.md),
[`PROJECT_CREATION_CONTRACT.md`](../projects/PROJECT_CREATION_CONTRACT.md). Package branch `feat/pp-projects` (5 commits);
browser walk-through and one real project (pr-00018) in `docs/ui/screens/pp-w01/EVIDENCE.md` round 3.

| ID | Finding | Status | Note |
|---|---|---|---|
| S04-R4-01 | Partial-scope assignment | `FIXED_TESTED` | re-checked at plan, create, step start, evidence read |
| S04-R4-02 | Rows ≠ readiness | `FIXED_TESTED` | "Not verified", "Data review required" (seen in the browser) |
| S04-R4-03 | W01 checkbox targets | `FIXED_TESTED` (blocking contract only) | the approval actions arrive in Steps 05/06 |
| S04-R4-04 | Two wizards | `FIXED_TESTED` | one wizard; legacy wizard off; browser-verified |
| S04-R4-05 | Idempotency collision | `FIXED_TESTED` | 409 on same key/different body; 3 simultaneous clicks → 1 project |
| S04-R4-06 | False "completed" | `FIXED_TESTED` | (states set in SQL in tests, not a full cycle) |
| S04-R4-07 | Calendar limits | `FIXED_TESTED` | Mon–Fri, "holidays not yet considered", Asia/Dubai (code default) |
| S04-R4-08 | AI task suggestions | `DEFERRED_WITH_EXPLICIT_GATE` (P1) | off; create refuses any |
| S04-R4-09 | Agent identity drift | `FIXED_TESTED` | scope re-check + pinned bundle hash in the ledger |
| S04-R4-10 | Parallel BU collect | `VERIFIED_EXISTING` (documented unsupported) | |
| S04-R4-11 | Visual tooling | `VERIFIED_EXISTING` | no new library |
| S04-R4-12 | Historic timeline | `FIXED_TESTED` | ledger verified; "Not recorded" labels (browser) |
| S04-R4-13 | Old links | `FIXED_TESTED` (partial) | old views resolve with the legacy flag on |
| S04-R4-14 | Lead = creator | `FIXED_TESTED` | separately validated lead (browser: lead = Head of FP&A) |
| S04-R4-15 | Create vs certification | `FIXED_TESTED` | start allowed with data review; `FF_PROJECT_START_REQUIRE_VERIFIED=1` blocks |
| S04-R4-16 | No runtime evidence | `FIXED_TESTED` | pytest numbers + browser walk-through + screenshots |
