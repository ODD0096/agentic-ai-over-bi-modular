# Financial Baseline Processing — closure (Step 05)

Branch `feat/pp-baseline` (from `36abe4a1`). Statuses: **FIXED_TESTED** (built, covered by an executed test named
here), **DEFERRED** (with the gate that must hold first), **BLOCKED** (with evidence). Commands and counts:
[BASELINE_TEST_REPORT.md](BASELINE_TEST_REPORT.md). Test files are under `auto_ontology/server/baseline/tests/`
(`calc` = test_baseline_calculations, `quality`, `work`, `security`, `widgets`).

## Slices

| Slice | Status | Evidence / gate |
|---|---|---|
| P0-A prior review findings | FIXED_TESTED (inherited) | Steps 01–04 fixes were merged in `36abe4a1` (docs/review-fix/REVIEW_CLOSURE_MATRIX_01_04.md); their suites pass on this branch (regression in the test report). R4-15 (certification gate) is now wired for real (P0-G). |
| P0-B input snapshots, period and source quality | FIXED_TESTED | `snapshot.py`, `controls.py` DQ-B01…B23, MET-01, PROV-01; quality + calc tests |
| P0-C metrics and comparisons | FIXED_TESTED | `calc.py`; YTD/PY/budget, bridge, BS, price/volume; legacy parity (BL-070) |
| P0-D versioned package and evidence manifest | FIXED_TESTED | `store.py` append-only tables, content/source hashes, control runs, diff, immutability |
| P0-E diagnostics and agent preparation | FIXED_TESTED (deterministic) | findings + guarded brief; six prompts as drafts; Text-to-SQL refused. A live LLM run is **DEFERRED** (gate: prompt drafts evaluated and activated through Admin → Prompts four-eyes). |
| P0-F widget-backed inspector | FIXED_TESTED (API) / browser QA open | BASE-01…03 via the registry, provider tests; Baseline Inspector, Project Space card, Task Cockpit card typecheck/lint clean. Screenshots in light/dark at 1440/390 px are for the integrator (no dev server in this package). |
| P0-G Work acknowledgement and Step 06 handoff | FIXED_TESTED | submit → Financial Controller task → certify (R4-15 gate) → Head acceptance task → accept (YTD-only acknowledgement) → `BaselineReference`, `require_accepted`, `record_usage`; SoD; events |
| P0-H legacy presentation cutover | DEFERRED | Gate: M0 dependency inventory + M2 old/new parity sign-off + owner decision to retire `ActualsVariance.tsx`. Nothing legacy was removed; `/api/fpa` variance stays the compatibility path. |
| P1 cashflow/CAPEX sources, richer trees | DEFERRED | Gate: source facts for cash movements and capital additions in the contract (DQ-B22/B23 say NOT_CERTIFIABLE today). |

## Acceptance tests BL-001…086

| Test | Status | Where |
|---|---|---|
| BL-001, BL-002 | FIXED_TESTED | quality `test_bl001_bl002_bl003_bl004_qarnet_warehouse_passes_every_hard_control` |
| BL-003 | FIXED_TESTED | quality `test_bl003_profit_effect_sign_from_the_binding` |
| BL-004 | FIXED_TESTED | quality `test_bl004_normal_side_balances` |
| BL-005 | FIXED_TESTED | quality `test_bl005_duplicate_journal_line_blocks` |
| BL-006 | FIXED_TESTED | quality `test_bl006_duplicate_balance_key_blocks` |
| BL-007 | FIXED_TESTED | quality `test_bl007_orphan_cost_centre_and_bu_of_another_entity` |
| BL-008 | FIXED_TESTED | quality `test_bl008_wrong_line_never_folded_into_other_opex` |
| BL-009, BL-010, BL-012 | FIXED_TESTED | quality `test_bl009_bl010_bl012_…`; BL-011/012 also `test_bl011_bl012_fixture_is_synthetic_…`, PROV-01 `test_prov01_…` |
| BL-011 | FIXED_TESTED | quality `test_bl011_bl012_…` (SYNTHETIC_DEMO even with an equivalent pipeline run) |
| BL-013 | FIXED_TESTED | calc `test_bl013_…`, `test_bl014_open_cutoff_…`; work `test_bl013_open_cutoff_refused`; quality `test_bl013_non_finite_amount_blocks` |
| BL-014, BL-015, BL-016, BL-026 | FIXED_TESTED | calc `test_bl013_bl014_bl015_bl016_bl026_periods_of_qarnet_calendar` |
| BL-017 | FIXED_TESTED | calc `test_bl017_prior_full_year_only_when_twelve_closed_months` |
| BL-018 | FIXED_TESTED | calc `test_bl018_non_january_fiscal_year_uses_the_calendar_mapping` (synthetic Apr–Mar calendar; Cedarline is January) |
| BL-019, BL-020 | FIXED_TESTED | quality `test_bl019_bl020_budget_absent_or_incomplete` |
| BL-021 | FIXED_TESTED | quality `test_bl021_only_the_approved_budget_is_selected` |
| BL-022, BL-023, BL-024 | FIXED_TESTED | quality `test_bl022_bl023_bl024_outlook_states_never_conflated` |
| BL-025 | FIXED_TESTED | work `test_happy_path_…` (per-month value class; open months not drawn) |
| BL-027 | FIXED_TESTED | calc `test_bl027_ebitda_uses_four_lines_only` |
| BL-028, BL-029 | FIXED_TESTED | calc `test_bl028_bl029_…` |
| BL-030, BL-031 | FIXED_TESTED | calc `test_bl030_bl031_…`; quality `test_bl031_offsetting_entity_mismatch_is_not_netted` |
| BL-032 | FIXED_TESTED | calc `test_bl032_bridge_ties_to_actual_ebitda` |
| BL-033 | FIXED_TESTED | calc `test_bl033_no_driver_no_split`; the approved budget holds no volumes/prices → vs-budget split UNAVAILABLE |
| BL-034 | FIXED_TESTED | calc `test_bl034_…`; Qarnet vs prior YTD per entity |
| BL-035 | FIXED_TESTED | calc `test_bl035_unit_change_blocks_split_and_units_never_summed` |
| BL-036 | FIXED_TESTED | calc `test_bl036_…` |
| BL-037 | FIXED_TESTED | quality `test_bl037_currency_mix_blocks_group` |
| BL-038 | FIXED_TESTED | quality (DQ-B15 `sum_of_legal_entities`) |
| BL-039 | FIXED_TESTED | work `test_happy_path_…` (cash = BS position, DQ-B07 passing) |
| BL-040, BL-041 | FIXED_TESTED | quality `test_bl040_bl041_cashflow_and_capex_not_certifiable` |
| BL-042 | FIXED_TESTED | calc `test_bl042_driver_change_is_descriptive`; security (hypotheses stay HYPOTHESIS) |
| BL-043 | FIXED_TESTED | calc `test_bl043_materiality_is_the_engines` |
| BL-044 | FIXED_TESTED | security `test_bl044_entity_scope_…`, `test_bl044_business_unit_scope_…` |
| BL-045 | FIXED_TESTED | security `test_bl045_position_detail_never_read` |
| BL-046 | FIXED_TESTED | security `test_bl046_other_tenant_never_sees_the_package` |
| BL-047 | FIXED_TESTED | widgets `test_bl069_bl047_…` (cached widget re-checks scope) |
| BL-048 | FIXED_TESTED | security `test_bl048_scope_revoked_after_preparation_blocks_certification` |
| BL-049 | FIXED_TESTED | work `test_bl049_expected_hash_mismatch` (metric version change is part of content/staleness) |
| BL-050, BL-053 | FIXED_TESTED | work `test_bl050_bl053_source_change_after_review_is_stale` |
| BL-051, BL-052, BL-075 | FIXED_TESTED | work `test_bl051_bl052_idempotency_and_content_addressing` |
| BL-054 | FIXED_TESTED | work `test_bl054_accepted_package_is_immutable` |
| BL-055, BL-079 | FIXED_TESTED | work `test_bl055_bl078_bl079_supersede_and_pinned_usage` |
| BL-056, BL-062 | DEFERRED | Gate: document evidence in diagnostics (Qarnet has 0 documents; no document is read in this slice, so nothing can leak). |
| BL-057 | FIXED_TESTED | work `test_happy_path_…` (human + system actors, `verify_chain`) |
| BL-058, BL-081 | FIXED_TESTED | work `test_bl058_bl081_hard_control_failure_has_no_route` |
| BL-059, BL-073, BL-082 | DEFERRED | P0-H gate (no route, module id or W01 reference was changed; projects/work regressions pass) |
| BL-060, BL-061, BL-063, BL-065, BL-068 | FIXED_TESTED | security `test_bl060_bl061_bl065_bl068_bl063_guard_rejects_bad_claims` |
| BL-064 | FIXED_TESTED | security `test_bl064_existing_variance_explanation_is_kept` |
| BL-066 | FIXED_TESTED | security `test_bl066_failed_brief_leaves_figures` |
| BL-067 | FIXED_TESTED | security `test_bl067_text_to_sql_refused_for_baseline_agents` |
| BL-069, BL-071 | FIXED_TESTED | widgets `test_bl069_bl047_…` |
| BL-070 | FIXED_TESTED | work `test_happy_path_…` (legacy variance view EBITDA actual/budget and bridge lines equal) |
| BL-072 | DEFERRED | Gate: browser QA by the integrator (the shared `Dialog` already traps focus and closes on Escape). |
| BL-074 | FIXED_TESTED | security `test_events_carry_the_project_for_the_audit`; events are in the Project Space audit set |
| BL-076 | FIXED_TESTED | work `test_happy_path_…` (synthetic data reviewable; only a named controller certifies) |
| BL-077, BL-083 | FIXED_TESTED | work `test_bl077_bl083_nothing_is_an_approved_target_or_budget` |
| BL-078 | FIXED_TESTED | work `test_bl055_bl078_bl079_…` (`YTD_ONLY_REFERENCE`) |
| BL-080 | DEFERRED | Gate: Step 06 publishes a W01 template version with a baseline/target step; no template was changed here. |
| BL-084 | DEFERRED | Gate: a Cedarline test organisation fixture (the test harness seeds Qarnet only); the code reads currency and scale from the company row. |
| BL-085 | FIXED_TESTED | security `test_http_facade_…` (503 `SOURCE_TEMPORARILY_UNAVAILABLE`) |
| BL-086 | FIXED_TESTED | calc `test_bl086_…` (byte-stable hash, parity with the Step 01 checker) |

Totals: **78 FIXED_TESTED**, **8 DEFERRED** (BL-056, BL-059, BL-062, BL-072, BL-073, BL-080, BL-082, BL-084), **0 BLOCKED**.

## Decisions taken in this package (autonomous, per the brief)

1. Certification = the Financial Controller's sign-off of the package's closed actuals (status CERTIFIED); acceptance
   for targets = the Head of FP&A (ACCEPTED_FOR_TARGETS). Three different people (preparer ≠ certifier ≠ acceptor).
2. The R4-15 gate (`projects/readiness.certification`) now reads the package state instead of the static Step 01
   report; the report's verdicts travel as qualifications.
3. YTD-only acceptance is permitted by policy flag (default on) and needs an explicit acknowledgement.
4. Decisions are recorded in baseline tables + Work tasks + the Work ledger (as Decision Optimization does), not in
   Work's template-bound `decide()`, because the running W01 template has no baseline step.
5. New permissions: `fpa:baseline:prepare` (FP&A analyst, Head of FP&A), `fpa:baseline:certify` (Financial
   controller), `fpa:baseline:accept` (Head of FP&A).
