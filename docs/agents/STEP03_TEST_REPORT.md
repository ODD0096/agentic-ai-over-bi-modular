# Step 03 test report — Agent Registry, Prompt Library, Governed AI pre-work

- Branch `feat/pp-agents` (base `9ad524af`), worktree `~/tools/auto-ontology-agents`.
- Run on 12–13 Nov 2026, macOS, Python from `~/tools/auto-ontology/.venv`, PostgreSQL of the review stack at
  `127.0.0.1:55432` (credentials from `.env`). Every database test creates a throw-away database
  (`gov_test_*`, `work_test_*`, …) and drops it; no live store was written; no Alembic upgrade was run.
- No live model: Work tests replace the model call with a stand-in that records the system prompt and the pin it got;
  the typed evals run without a model (`agent_llm` cases are listed and skipped).
- Flags: defaults (`FF_LEGACY_FPA_UI` unset → legacy FP&A presentation off; one test sets it to 1).

## Commands and results

```
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432   # plus POSTGRES_USER/PASSWORD/DATABASE from .env
PY=~/tools/auto-ontology/.venv/bin/python
$PY -m pytest auto_ontology/server/ai_governance/tests -q -p no:cacheprovider
$PY -m pytest auto_ontology/server/work/tests -q -p no:cacheprovider
$PY -m pytest auto_ontology/harness/tests -q -p no:cacheprovider
$PY -m pytest modules/budgeting_fpa -q -p no:cacheprovider
$PY -m pytest modules/_platform -q -p no:cacheprovider
$PY -m pytest auto_ontology/server/packs/tests -q -p no:cacheprovider
$PY -m pytest auto_ontology/server/tests/test_route_coverage.py -q -p no:cacheprovider
$PY -m modules._platform.evals.run budgeting_fpa --ci
```

| Suite | Branch result | Baseline `9ad524af` |
| --- | --- | --- |
| `ai_governance/tests` (new) | 32 passed | — |
| `work/tests` (incl. 16 new in `test_step03_governed_ai.py`) | 87 passed | 71 passed |
| `harness/tests` | 529 passed, 36 skipped, 1 failed (`test_measures::test_both_demo_tenants_have_definitions`, pre-existing) | same failure |
| `modules/budgeting_fpa` | 204 passed, 12 failed (all `test_fpa_dashboards`, pre-existing) | 12 `test_fpa_dashboards` failures pre-existing (legacy FP&A dashboards switched off at 9ad524af) |
| `modules/_platform` | 5 passed | 5 passed |
| `packs/tests` | 97 passed | 97 passed |
| `test_route_coverage.py` | 4 passed (new router on the allow-list) | 4 passed |
| Eval CI subset `budgeting_fpa --ci` | 11/11 passed, 1 skipped (LLM-graded) | the runner did not execute `engine`/`review` kinds |

Per-suite totals: 958 passed, 13 failed, 36 skipped. Combined run of all of the above in one session: **958 passed, 13 failed, 36 skipped** on the branch; the 13 failures
are exactly the baseline's (1 `test_measures`, 12 `test_fpa_dashboards`), so **no regression**. The baseline run (a
`git archive` of 9ad524af) showed 905 passed, 14 failed, 4 errors; its one extra failure and the 4 errors
(`test_data_contract::test_contract_is_design_section_3`, `test_rag_abstention` ×4) come from files outside the
archived folders and pass on the branch worktree.

Frontend: `npx tsc --noEmit -p .` clean; `npx eslint` and `npx prettier --check` clean on the three changed admin
components. No `pnpm build`, no browser screenshots (no dev servers in this run; the integrator screenshots).

## Spec §10.3 matrix

| Id | Status | Evidence |
| --- | --- | --- |
| AR-01 | PASS | `test_ar01_legacy_fpa_manifests_map_to_stable_ids_without_losing_a_reference` |
| AR-02 | PASS | `test_ar02_duplicate_alias_or_id_is_refused_with_a_collision_report` |
| AR-03 | PASS | `test_ar03_unknown_handler_or_undeclared_tool_is_denied_and_never_called` |
| AR-04 | PASS | `test_ar04_an_agent_switched_off_in_one_organisation_stays_on_in_the_other`, `test_ar04_a_switched_off_preparer_does_not_run…` |
| AR-05 | PASS | `test_ar05_an_agent_declaring_an_approval_tool_or_authority_is_refused` |
| AR-06 | PASS | `test_ar06_a_tool_outside_the_allowlist_is_denied_and_audited` |
| AR-07 | PASS | `test_ar07_a_propose_capability_is_not_silently_enabled_in_the_gateway` |
| AR-08 | PASS | `test_ar08_ar09_only_an_approved_active_revision…`, `test_ar08_ar33_prework_runs_on_the_approved_revision_and_pins_it` |
| AR-09 | PASS | `test_ar08_ar09_…` (legacy override and draft: no runtime effect; one-step override refused, 409) |
| AR-10 | PASS | `test_ar10_a_prompt_that_weakens_the_locked_policy_is_never_activated` |
| AR-11 | PASS | `test_ar11_s03a315_four_eyes_for_decision_critical_prompts` |
| AR-12 | PASS | `test_ar12_ar13_ar38_rollback_and_pinned_runs` |
| AR-13 | PASS | same + `test_ar13_a_queued_run_keeps_its_pin_when_the_prompt_changes`, `test_the_review_is_pinned_at_the_decision…`, `test_a_revoked_pinned_revision_is_repinned_and_recorded` |
| AR-14 | PASS | `test_ar14_s03a318_legacy_overrides_are_snapshotted_not_approved` |
| AR-15 | PASS (unit) | `test_ar15_a_model_profile_the_provider_layer_cannot_run_is_refused`; no live provider mismatch run |
| AR-16 | PASS | `test_ar16_a_structured_output_missing_fields_is_rejected`; Work: unreadable model answer → failed run, item unchanged (existing AC-24 tests) |
| AR-17 | PASS | eval `WORK-001` (invented `reject` dropped) + existing Work route tests |
| AR-18 | PASS | evals `FIN-BASE-003`, `DIAG-001`; existing Work grounding tests |
| AR-19 | PASS | eval `FIN-BASE-003` (M3: AED vs USD rejected; sign inversion unsupported) |
| AR-20 | PASS | eval `FIN-BASE-001` |
| AR-21 | PASS | eval `FIN-BASE-002` (`NEEDS_DATA`, `MISSING_OFFICIAL_FORECAST`) |
| AR-22 | PASS | eval `RAG-001`; existing `test_untrusted_passages_never_become_evidence` |
| AR-23 | NOT DONE as a dedicated test | document ACL is re-checked per read (existing Work tests); an HR-classified fixture was not added |
| AR-24 | PASS | eval `SEC-001` (refused, nothing repeated) |
| AR-25 | PASS | `test_ar25_ar27_no_machine_or_widget_origin_reaches_text_to_sql` (8 cases), `test_ar25_the_gateway_refuses_sql_to_every_machine_origin…`, `test_ar25_s03a303_work_preparation_never_reaches_text_to_sql`, `test_ar25_s03a303_the_post_gate_review_never_reaches_text_to_sql` |
| AR-26 | PASS | `test_ar26_a_person_s_chat_data_question_may_run_sql_through_the_gateway_turn_only` |
| AR-27 | PASS | `test_ar25_ar27_…[ff.widget.composer-widget_action]`, gateway `tile_analysis` origin denied |
| AR-28 | PASS | `test_ar28_unchanged_sources_and_prompt_do_not_prepare_again` |
| AR-29 | PASS (existing) | `test_work_platform` stale-source test (package STALE) — unchanged |
| AR-30 | PASS | `test_ar30_ar36_…`; existing `test_a_failed_agent_run_leaves_the_task` |
| AR-31 | PASS | `test_ar31_s03a304_an_agent_pass_never_beats_a_hard_control`; eval `WORK-002`; existing GATE-04 |
| AR-32 | PASS | `test_ar32_s03a311_the_head_overrides_business_findings_only_within_the_organisation`; evals `WORK-003`, `WORK-003b`; existing GATE-05/06, SEC-03/04 |
| AR-33 | PASS | `test_ar08_ar33_…`, `test_historic_agent_runs_are_labelled_legacy_unpinned` (hashes and ids, no bodies) |
| AR-34 | PASS | `test_ar34_another_organisation_s_run_manifest_is_not_disclosed` |
| AR-35 | PARTIAL | existing `test_a_published_version_never_changes`; pins keep old runs resolvable; no dedicated W01 version-change test |
| AR-36 | PASS | `test_ar30_ar36_…` (gate refusal: one call, no other provider) |
| AR-37 | PASS | `test_ar37_a_test_report_is_pinned_to_the_exact_revision` |
| AR-38 | PASS | `test_ar12_ar13_ar38_…` (no revision or event lost); canary flag NOT DONE |
| AR-39 | PASS (suites) | regression suites above; Azirra/Sahra live dashboards not exercised (no live data) |
| AR-40 | PASS | `test_ar40_legacy_fpa_agents_stay_deprecated_until_the_flag_and_still_resolve` |

## S03-A3 remediation rows

| Row | Status | Evidence / reason |
| --- | --- | --- |
| S03-A3-01 Prompt override not used by Work | FIXED_TESTED | one resolver used by prework and gate review; AR-08/09, `test_the_resolver_is_what_work_runs_not_the_files_directly` |
| S03-A3-02 Direct Work provider bypass | FIXED_TESTED | server-owned context, readers gated by the tool policy, pin in ledger events, run steps and `ai_agent_run`; Work still calls the provider directly (spec §2.4: not pretended to be a gateway call) |
| S03-A3-03 Chat-only Text-to-SQL | FIXED_TESTED | AR-25/26/27 tests (Work prework, gate review, widgets, scheduled/refresh, agent pipeline, forged turn) |
| S03-A3-04 LLM approval | FIXED_TESTED | catalog validation, AR-05, AR-31 |
| S03-A3-05 Legacy ID coupling | FIXED_TESTED | aliases, module id unchanged, AR-01, AR-40, all existing W01/gate tests green |
| S03-A3-06 Mutable prompt versions | FIXED_TESTED | immutable revisions (trigger), snapshot, `test_s03a306_…`; approval is recorded with actor and reason, not cryptographically signed |
| S03-A3-07 Silent prompt fallback | FIXED_TESTED | `test_s03a307_…` ×3 (resolver, prework FAILED without a model call, review UNAVAILABLE) |
| S03-A3-08 Manifest tools not enforced | FIXED_TESTED | AR-03/06/07, envelope test |
| S03-A3-09 Wrong eval case types | FIXED_TESTED | `agent_cases.py`, `test_s03a309_…`, `run.py --ci` 11/11 |
| S03-A3-10 AI fabricated finance output | FIXED_TESTED (guards + evals) | FIN-BASE-001..003, DIAG-001, TARGET-001/002; the analyst/target runtimes do not exist yet |
| S03-A3-11 Head admin bypass | FIXED_TESTED | `test_ar32_s03a311_…` (hard control 422, admin without grant 403, other organisation 404, reason required) |
| S03-A3-12 Parallel runtime duplication | FIXED (design) | no new orchestrator or store; Work outbox + gateway reused |
| S03-A3-13 Ten workers overbuilt | FIXED_TESTED | three active, seven draft (AR-01 test) |
| S03-A3-14 Statuses diverge | FIXED_TESTED | `test_s03a314_one_status_mapping_and_a_schema_for_every_agent` |
| S03-A3-15 Self-approved critical prompt | FIXED_TESTED | AR-11 |
| S03-A3-16 Task Cockpit too dense | DEFERRED | Step 07 (no cockpit screen in Step 03) |
| S03-A3-17 AI duplicate metrics | PARTIAL / DEFERRED | composer is a draft profile without SQL or publish; `WIDGET-001` reuse guard; real registry reuse waits for the Step 02 Widget Registry |
| S03-A3-18 Unreproducible older prompts | FIXED_TESTED | `LEGACY_UNPINNED` labels, AR-14, AR-34 legacy manifest |

## Not run / not regenerated

- `docs/openapi/backend.json` was **not** regenerated: at the base commit it was already stale for unrelated routes
  (regenerating changed ~5,400 lines). The integrator should run `uv run python -m dev_tools.generate_backend_openapi`
  once after merging.
- No live model, no Docker stack, no browser run; LLM-graded eval cases (`agent_llm`) not run.
