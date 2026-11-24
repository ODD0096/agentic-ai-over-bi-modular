# 02 — Staged plan and acceptance matrix

Statuses: PASS, FAIL, BLOCKED, NOT_IMPLEMENTED — nothing else. A row is PASS only with the command that ran it.

> **Status scope:** the dated PASS rows here record **tests run for original V2.1 / November implementation slices** only. The planned [Harness V3.1 technical upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) has a **separate proposed evaluation plan** ([V3 Evals](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md)) and the finance-first [ROADMAP.md](../../ROADMAP.md). Do not turn any historical PASS into V3 approval without current executed tests for module rights, Company Brain-certified values, dynamic mode/skills, Workspaces, resume/notification and verified Opus 5.5 artifacts.


## Staged plan

| Phase | Scope | Entry criteria | Exit (acceptance) |
|---|---|---|---|
| P0 / D0 | discovery, reuse map, ADR, baseline | — | the three docs reviewed (Gate D0); baseline recorded — **done** |
| **P1 (slice 1)** | contracts, gateway, server identity, policy, timeouts, `data.sql_read`, `ontology.search` | D0 | contract + forbidden tool/tenant tests green; flag off ⇒ no behaviour change; no new failures in existing suites — **done** |
| **P2b (slice 1)** | `harness_rag` store, fixture ingestion (txt/md/html/csv/pptx), `knowledge.search`, `knowledge.fetch_evidence`, ACL, revoke/update/delete, golden set | P1 | full lifecycle on real pgvector, two tenants × two ACL scopes, injection fixture, labelled golden set — **done for fixtures; live connectors BLOCKED** |
| **Slice 2 (ADR-14)** | text-to-SQL only in the user's own chat turn about the data: gateway-owned turns, invocation origin on every context, data-question classifier, ledger columns | slice 1 | allowed for a user data chat turn, refused for every machine origin, closed/forged/expired turns; no new failures — **done** |
| **Slice 3 (P3 core, ADR-15)** | Finance Verification Gate: deterministic recompute + entity/period/currency/KPI/version/document/consistency checks, five states, label guard, `finance.verify`, verification record | slice 2 | independent numeric fixtures 100 %; negative examples rejected or sent to review; no figures in records — **done for single-entity claims**; cross-engine (forecast/BI) and consolidation: open |
| **Slice 4 (ADR-16)** | synthetic corpus for both demo tenants (31 documents, 7 formats, every adversarial case), DOCX/XLSX read with the standard library, PDF refused, manifest with warehouse figures + SQL, catalogue doc | slice 3 | corpus loads with the expected outcome per document; every warehouse figure re-checked live; golden set re-run on the full corpus — **done**; abstention floor needs recalibration (open) |
| P2 | dependency upgrade slice (**done**, see "P2 upgrade slice") → deepagents + LangGraph + Postgres checkpointer; Sidekick direct/investigation; Text-to-SQL as read-only capability; per-tenant budgets across processes | regression of the SQL graph after the upgrade | replay/kill/resume/timeout/concurrency tests |
| P3 | finance verification gate (unverified … verified), cross-engine, entity/period/currency checks; contradiction (R-10) | P1 | independent numeric fixtures 100 % |
| P4 | evidence chips + panel in Chat/Thinking/OpenUI/TaskDetail; Admin knowledge inventory; Canvas as a source (ADR-10) | P2b | Playwright desktop + 375 px |
| P5 | MLflow GenAI trace pilot + OTel; Harness category in Tests UI | P2 | tenant trace isolation tests |
| P6 | hardening, 40-case suite, release review | all | spec §5 gates |

## Commands (all run on 9 Nov 2026, local Docker on Colima, Postgres `pgvector/pgvector:pg17` with pgvector 0.8.7)

```
T = docker run --rm -u root --network auto-ontology_default --env-file <POSTGRES_* env> -v "$PWD":/app -w /app \
      --entrypoint /opt/venv/bin/python auto-ontology-test:harness          # app image + pytest, built locally
H = $T -m pytest -q -p no:cacheprovider auto_ontology/harness                 # with -e HARNESS_REQUIRE_PG=1
G = (same image, + EMBED_/RERANK_ env, --add-host host.docker.internal:host-gateway) -m auto_ontology.harness.rag.golden
S = scripts/harness_smoke.py: uvicorn create_app() on :3901 inside the test container, flags on, real users and
    tenants, fixture documents in the throw-away schema harness_rag_smoke (dropped afterwards)
```

## Requirement → test matrix (slice 1)

| Req | Requirement | Source | Test(s) | Status |
|---|---|---|---|---|
| G-1 | flag off ⇒ harness routes 404 (also before identity, also for a malformed body) | `harness/router.py` | `test_api.py::test_flag_off_routes_404` | PASS (H) |
| G-2 | tenant/user only from server; fail closed; assignment read fresh | `harness/identity.py` | `test_gateway.py::test_no_user_denied`, `::test_user_without_tenant_denied`, `::test_context_comes_from_server_lookup_only`, `test_api.py::test_no_identity_is_403` | PASS (H, S) |
| G-3 | body-supplied tenant/database/user rejected | `contracts.py`, `gateway.py` | `test_gateway.py::test_body_tenant_rejected`, `::test_capability_cannot_declare_server_fields`, `test_api.py::test_body_cannot_choose_tenant` | PASS (H, S) |
| G-4 | unknown capability ⇒ `not_available` (H-04) | `gateway.py` | `::test_unknown_capability_not_available` | PASS (H) |
| G-5 | write/approve/publish authority cannot be registered (H-14) | `gateway.py` | `::test_write_authority_refused` | PASS (H) |
| G-6 | malformed input/output ⇒ `failed` (H-22) | `gateway.py` | `::test_schema_failure`, `::test_output_contract_enforced` | PASS (H) |
| G-7 | timeout ⇒ `timeout`, slot held until the work ends (H-19) | `gateway.py` | `::test_timeout`, `::test_timed_out_call_keeps_its_slot_until_it_ends` | PASS (H) |
| G-8 | per-tenant concurrency bound, other tenants unaffected (H-20) | `gateway.py` | `::test_tenant_concurrency_bound`, `::test_other_tenant_not_blocked_by_busy_tenant` | PASS (H) — per process only (ADR-12) |
| G-9 | idempotent replay of `propose`: one action, per user+tenant, input-hash checked, replays recorded; reads refuse keys (H-17) | `gateway.py` | `::test_idempotent_replay`, `::test_read_capability_refuses_idempotency_key`, `::test_propose_not_registrable_by_default` | PASS (H) — mechanism only: propose cannot be registered in slice 1; durable in-flight replay protection is P2 |
| G-10 | call ledger and events hold ids/hashes/refs only (H-15) | `rag/store.py` | `test_rag_lifecycle.py::test_call_log_has_no_payload`, `test_gateway.py::test_events_and_record_carry_no_payload` | PASS (H, S) |
| G-11 | errors typed, internals not leaked | `gateway.py` | `::test_handler_refusal_is_typed_and_hides_internals`, `::test_availability_error_is_typed` | PASS (H) |
| S-1 | `data.sql_read` refuses writes, locks, session state, admin/file functions, system catalogs, oid casts, identity probes, comment/string smuggling | `harness/sql_guard.py` | `test_capabilities.py::test_sql_write_denied` (34), `::test_comment_and_string_tricks_never_execute`, `::test_smuggled_text_stays_a_string_in_postgres`, `::test_identity_and_oid_probes_denied` | PASS (H, S) |
| S-2 | executes READ ONLY, server timeout, rolled back, no session leak, row/byte caps, on the caller's own warehouse; evidence = SQL hash + catalog version | `sql_guard.py`, `capabilities.py` | `::test_read_only_transaction_blocks_writes_even_past_the_guard`, `::test_server_side_statement_timeout`, `::test_session_settings_do_not_leak_to_the_pool`, `::test_oversized_row_is_refused_inside_postgres`, `::test_result_byte_budget_truncates`, `::test_sql_read_uses_server_tenant_and_reports_evidence`, `::test_sql_read_row_cap`, `::test_platform_database_is_never_a_warehouse`, `::test_total_time_is_capped_across_fetches` | PASS (H); live figure 19 = independent count 19 (S) |
| S-4 | schema allow-list per tenant warehouse: chat SQL (every engine) and `data.sql_read` read only the schemas the warehouse's catalog holds (`catalog_schema`); an unqualified table is read from the engine's default schema; another database, a subquery or a join into another schema is refused; an unreadable catalog refuses (fail closed); `AO_SQL_SCHEMA_ALLOWLIST=0` is the operator's escape hatch | `sql_guard.check_schemas`, `chat_sql.check_schema_allowlist`, `tenantdb.catalogued_schemas` | `harness/tests/test_schema_allowlist.py` (17, one against the live catalog) | PASS (19 Nov 2026). Checked first against the live data: all 31 warehouses are catalogued, and the 164 most recent chat queries all read catalogued schemas only |
| S-3 | tenant DB role is least-privilege | infra | — | BLOCKED (role appears to be a superuser; outside repo code) |
| O-1 | `ontology.search` always pins every tenant database (E7) | `capabilities.py` | `::test_ontology_search_always_pins_database` | PASS (H, S: energy → demo_mena_energy_001/azirra_*, bank → mena_ecl) |
| O-2a | embedding/search errors ⇒ `failed`, not empty | `capabilities.py` | `::test_ontology_error_is_failure` | PASS (H) |
| O-2b | VDB-internal errors ⇒ `failed` | `vdb/postgres.py:555-557` | — | NOT_IMPLEMENTED (needs a change in existing `vdb` code; E8) |
| R-01 | relevant source in top-k | `rag/search.py` | golden (G) | PASS: success@1 0.867, success@3 1.000, MRR@5 0.922 (15 positive cases) |
| R-02 | semantic vs lexical edge case | rag | golden G09/G10 | PASS as measured: identifier at rank 3, contract number at rank 2 — the lexical gap is real and recorded |
| R-03 | rerank regression measured | rag | golden | BLOCKED: configured reranker = same bi-encoder; no cross-encoder available locally |
| R-04 | page/section/version/effective-date citations | rag | `test_rag_lifecycle.py::test_citation_anchor_and_version`, `::test_update_and_delete` | PASS (H, S) |
| R-05 | abstains on missing evidence | rag | `::test_abstains_below_threshold`; golden floor sweep | PASS (H); quality: at 0.62 both absent topics abstain, 1/15 positives abstains, 1 wrong-entity case answered |
| R-06 | cross-tenant source never returned or opened | rag | `::test_cross_tenant_invisible`, golden A03/A05 (0 forbidden hits) | PASS (H, G, S) |
| R-07 | revoked ACL stops search and evidence fetch | rag | `::test_revoke_stops_search_and_fetch` | PASS (H); checkpoint replay part NOT_IMPLEMENTED (no checkpointer until P2) |
| R-08 | malicious document stays data, flagged | `rag/screen.py` | `::test_injection_is_flagged_data` | PASS (H) |
| R-09 | updated/deleted document invalidated, tombstoned | rag | `::test_update_and_delete`, `::test_disabled_source_is_not_searched` | PASS (H) |
| R-10 | contradictory finance vs policy evidence shown as conflict | — | — | NOT_IMPLEMENTED (P3) |
| R-11 | two ACL scopes within a tenant (members vs admins; user principal) | rag | `::test_two_acl_scopes_within_a_tenant`, `::test_user_principal` | PASS (H) |
| R-12 | ingest integrity: idempotent, metadata updates, source rules, model pin | `rag/ingest.py`, `store.py` | `::test_load_is_idempotent_and_declares_unsupported`, `::test_metadata_change_without_content_change`, `::test_disabled_source_stays_disabled_and_refuses_ingest`, `::test_document_id_cannot_move_between_sources`, `::test_unknown_or_foreign_source_refused`, `::test_index_refuses_another_embedding_model`, `::test_unsupported_first_ingest_on_fresh_schema` | PASS (H) |
| D-1 | unsupported types declared, not guessed (pdf, docx, xlsx, images, binary, oversize, fake pptx) | `rag/parse.py` | `test_rag_parse.py::test_pdf_unsupported` | PASS (H) |
| D-2 | structure and stable chunk ids | parse/chunk | `::test_markdown_pages_and_sections`, `::test_html_drops_script_and_keeps_headings`, `::test_csv_rows_with_header`, `::test_pptx_slides_and_tables`, `::test_chunk_ids_stable`, `::test_long_section_split_within_limit` | PASS (H) |
| D-3 | classification enforced at query time | — | — | NOT_IMPLEMENTED (stored only; ACL is the gate) |
| D-4 | superseded versions kept and explained ("superseded by rev 2") | — | — | NOT_IMPLEMENTED (old chunks deleted; ingest_event keeps the history) |
| L-1 | live SharePoint / Microsoft Graph ingestion and permission sync | — | — | BLOCKED (NOT_CONFIGURED: no app registration or tokens; not exercised) |
| L-2 | Sidekick runtime, checkpoints, UI, traces | — | — | NOT_IMPLEMENTED (P2, P4, P5) |
| X-1 | no new failures in existing suites | — | baseline vs after (below) | PASS |

## Requirement → test matrix (slice 2, ADR-14: SQL only for the user's chat question about the data)

| Req | Requirement | Source | Test(s) | Status |
|---|---|---|---|---|
| T-1 | SQL runs inside an open chat turn of the signed-in user whose message is about the data (classified or explicitly marked) | `gateway.py` (`open_turn`, `_turn_refusal`), `identity.py`, `intent.py` | `test_invocation.py::test_user_chat_turn_about_data_may_run_sql`, `::test_explicit_data_question_mark_is_accepted`; smoke: count 19 = independent count 19 | PASS (H, S) |
| T-2 | refused for direct API, proactive, background, scheduled, tile analysis, refresh and agent-pipeline callers; the handler never runs | `gateway.py` | `::test_machine_callers_never_run_sql` (7 origins), `::test_registered_sql_read_is_chat_only_and_never_reaches_the_warehouse`, `test_api.py::test_direct_api_call_cannot_run_sql` | PASS (H, S) |
| T-3 | refused in a chat turn not about the data | `intent.py`, `vocabulary.py` | `::test_chat_turn_not_about_data_is_refused`, 14 data / 19 non-data classifier cases; spec 1.1: `test_intent_vocabulary.py` (40 questions per organisation, ≥ 38 right — 40/40 today; the 23 questions of 9 Nov get no SQL) | PASS (H, S) |
| T-4 | a turn cannot be reused or widened: other user, other tenant, closed, expired, forged flag/clock/id | `gateway.py` | `::test_turn_of_another_user_is_refused`, `::test_turn_of_another_tenant_is_refused`, `::test_closed_turn_is_refused`, `::test_turn_expires_as_a_backstop`, `::test_forged_context_cannot_widen_the_turn` | PASS (H, S) |
| T-5 | bounded: at most 8 calls per turn; malformed input does not use the budget | `gateway.py` | `::test_calls_per_turn_are_capped`, `::test_malformed_input_does_not_use_the_budget` | PASS (H) |
| T-6 | the rule cannot be skipped by a new capability or a direct handler call | `gateway.py` (`looks_like_sql`), `capabilities.py` | `::test_sql_capabilities_must_be_chat_only` (9 ids), `::test_non_sql_ids_are_not_caught`, `::test_sql_handler_checks_again_without_the_gateway`, `::test_only_the_gateway_builds_a_chat_turn`, `::test_capability_cannot_declare_invocation_fields` | PASS (H) |
| T-7 | refusal before any availability probe; describe hides SQL outside a data turn | `gateway.py` | `::test_refusal_comes_before_availability`, `::test_describe_marks_sql_unavailable_outside_a_data_chat_turn` | PASS (H) |
| T-8 | call log records origin, turn id and basis, never the message | `rag/store.py` | `test_rag_lifecycle.py::test_call_log_records_how_a_call_started_but_not_the_message`; smoke ledger | PASS (H, S) |
| T-9 | composer-only messages and turn closing in the chat entry point | harness | `test_chat_entry.py` (composer mark, body cannot set the turn, forged/foreign turn ids, close, new message ends the earlier turn, open-turn cap) | PASS (H) — the composer mark is set by the private gateway (same trust boundary as the user header); sub-agent contexts: NOT_IMPLEMENTED (no runtime until P2) |
| T-10 | existing app paths that run model-written SQL outside a chat turn (E12 agent tasks, E13 AI tiles and composer) | app | `test_text_sql_outside_chat.py` | PASS (H) — refused before any model or warehouse; saved tiles keep running their fixed statement |

## Requirement → test matrix (slice 3, ADR-15: Finance Verification Gate)

Fixture: a P&L in a throw-away schema (ENERGY_CO, AED, 2026-01..06; ENERGY_UK, GBP; a ledger table with a late
journal). Every expected figure is computed by hand in the test module docstring and again by an independent SQL
query (`test_fixture_figures_are_independent`); the claims run through the real gateway and `data.sql_read`.

| Req | Requirement (spec) | Test(s) in `test_verify.py` | Status |
|---|---|---|---|
| F-1 | independent arithmetic: value, sum, difference (gross profit), ratio (EBITDA margin), % change — verified (H-06) | `::test_fixture_figures_are_independent`, `::test_verified_journey` (5 claims) | PASS (H) |
| F-2 | plausible but wrong figure, scale error ⇒ rejected | `::test_plausible_but_wrong_figure_is_rejected`, `::test_scale_error_is_rejected` | PASS (H, S: live count + 1 ⇒ rejected) |
| F-3 | wrong period, incomplete period (H-08) | `::test_wrong_period_is_rejected` | PASS (H) |
| F-4 | wrong entity scope (H-09); mixed currencies (H-07) | `::test_wrong_entity_is_rejected`, `::test_mixed_currencies_are_rejected` | PASS (H) |
| F-5 | missing evidence, evidence of another run or user (H-10) ⇒ never verified | `::test_missing_evidence_is_not_verified`, `::test_evidence_of_another_run_or_user_does_not_count` | PASS (H) |
| F-6 | a document never grounds a number | `::test_a_document_never_grounds_a_figure` | PASS (H) |
| F-7 | KPI semantics (wrong formula), double counting, overlapping periods, coarse precision, text cells, negative figures and half-up rounding | `::test_wrong_kpi_formula_is_rejected`, `::test_double_counting_is_rejected`, `::test_overlapping_and_daily_periods`, `::test_precision_too_coarse_is_rejected`, `::test_text_cells_are_not_figures`, `::test_rounding_half_up_and_negative_figures` | PASS (H) |
| F-7b | provenance: a query cannot state its own figure — literal row, CASE relabel, filter on the value, arithmetic, join fan-out, extra grouping, subquery, view, TABLESAMPLE, MAX, ROLLUP, FROM ONLY, duplicate output name, filter without a column, alias relabel, attribute-notation function; case-variant names; NULL scope; the positive aggregate case | `::test_a_query_cannot_state_its_own_figure` (16 cases), `::test_case_variant_names_follow_postgres`, `::test_null_scope_values_are_unknown`, `::test_aggregate_query_can_verify` | PASS (H) |
| F-8 | contradictions: two sources disagree (same call and across calls); data committed between queries; policy contradicts data (R-10); passage not yet in effect | `::test_two_sources_that_disagree_need_review`, `::test_consistency_across_calls_in_one_run`, `::test_data_changed_between_queries_is_not_verified`, `::test_policy_that_contradicts_the_data_needs_review`, `::test_document_checks` | PASS (H) |
| F-9 | unknown scope stays unverified; partly checkable gives partial; materiality is not the caller's; only `verified` may be labelled verified | `::test_unknown_scope_is_unverified_not_verified`, `::test_partly_checkable_gives_partial`, `::test_materiality_is_not_the_callers_choice`, `assert_label` cases | PASS (H, S: live count without scope ⇒ unverified) |
| F-10 | evidence only from the server; record holds no figures; documents without RAG are unknown | `::test_finance_verify_capability_uses_only_server_evidence`, `::test_verification_record_has_no_figures`, `::test_documents_without_rag_are_unknown_not_failed` | PASS (H, S) |
| F-11 | cross-engine semantics (forecast, BI, predictive), consolidation, FX evidence | — | NOT_IMPLEMENTED (no such engine is wired into the harness yet; consolidated figures are refused) |
| F-12 | the answer shown to the user goes through `assert_label` against the stored verification | `test_chat_entry.py::test_labels_*`, `::test_a_stronger_label_is_refused`, `::test_stored_verification_is_only_for_its_own_user_and_tenant` | PASS (H, S) — server side and route; the P4 screens must use it when they are built |
| F-13 | figures that mean the wrong thing (a base column of another kind), fiscal calendars, percent-stored cells | — | NOT_IMPLEMENTED (needs governed metric definitions from the semantic layer) |

## Requirement → test matrix (slice 4, ADR-16: synthetic corpus)

| Req | Requirement | Test(s) in `test_corpus.py` / `test_rag_parse.py` | Status |
|---|---|---|---|
| C-1 | both tenants have a corpus; manifest complete (sources, files, versions, formats, ACL syntax, purpose); no id clash with the base set | `::test_both_tenants_have_a_corpus`, `::test_manifest_is_complete` | PASS (H) |
| C-2 | every adversarial case per tenant (version, ≥2 admin-only, ≥2 injection, contradiction, stale, unsupported) and all 7 formats | `::test_every_adversarial_case_is_covered` | PASS (H) |
| C-3 | fictional and says so; no e-mail, URL or phone number | `::test_documents_are_fictional_and_say_so` (35 files) | PASS (H) |
| C-4 | every document renders and parses (PDF refused with a reason) | `::test_each_document_renders_and_parses`, parse tests for DOCX/XLSX/PDF/legacy/entities/zip bomb | PASS (H) |
| C-5 | warehouse figures: in the document as listed, equal to the SQL result when written, and equal to the live warehouse today (236 figures; 2 deliberate contradictions) | `::test_figures_in_documents_are_the_manifest_figures`, `::test_figures_match_the_live_warehouse` | PASS (H, live — not skipped) |
| C-6 | loads with the expected outcome per document (ingested / updated for versions / unsupported for PDF); idempotent | `::test_corpus_loads_with_the_expected_outcomes`, `::test_corpus_load_is_idempotent` | PASS (H, S) |
| C-7 | admin-only documents invisible to non-admins; injections flagged; no cross-tenant hits | `::test_restricted_documents_only_for_admins`, `::test_injection_documents_are_flagged`, `::test_tenants_never_see_each_others_corpus` | PASS (H) |
| C-8 | retrieval quality on the full corpus (44 golden cases; corpus questions written by the authors before any run) | `rag/golden.py` → `results/golden-2026-11-09-corpus.json` | success@1 0.771, success@3 0.914, MRR 0.845, **0 forbidden hits**; abstention at 0.62: 2 of 6 absent topics abstain, 1 scoped-out case answered with another document — **floor not valid for the larger corpus (open)** |

## P2 upgrade slice (ADR-03, 18 Nov 2026, branch `feat/harness-p2-upgrade`)

Entry criterion of P2: the dependency upgrade under the Text-to-SQL graph causes no new failures. Versions: ADR-03.

How it was run: two images on top of `auto-ontology:latest` — `ao-test:base` (the locked versions + pytest) and
`ao-test:p2` (the same + the upgraded pins from `requirements.txt`). The backend suite (`auto_ontology/`, 263 test
files) ran on `ao-test:p2` in 37 parts, one container each (`--memory=1500m`): the whole suite in one process is
killed by the VM's OOM killer at about 70 % on an 8 GiB Colima VM. Every test that failed was then re-run together,
serially, on both images.

| Requirement | Test | Result |
|---|---|---|
| U-1 no new failures after the upgrade | full backend suite on `ao-test:p2` | 4023 passed, 7 failed, 141 skipped; the 7 re-run on both images give the **same** result: 5 fail on both (pre-existing: `test_measures::test_both_demo_tenants_have_definitions`, `test_project_creation::test_r4_07_…working_days…`, `test_agents_registry::test_default_and_module_agents…`, `test_route_coverage::test_every_route_resolves_its_organisation_or_is_allowed`, `widgets/test_contract::test_mapping_document_is_current`), 2 pass on both when run alone (`test_reset::test_an_unscoped_reset_clears_both_collections`, `ai_governance/test_registry_and_prompts::test_ar08_ar09…`: order-dependent in the full run) — **PASS, 0 regressions** |
| U-2 Text-to-SQL graph and chat unchanged | `auto_ontology/retrieval/` (623), `auto_ontology/server/chat/` (132) on `ao-test:p2` | PASS |
| U-3 Deep Agents + Postgres checkpointer work on the pinned API; an interrupted run resumes on another saver instance | `harness/tests/test_runtime_deps.py` (2 tests, real Postgres) | PASS |
| U-4 the running app image carries the new versions | merged into `main`, `docker compose build auto-ontology`, `auto-ontology` + `ingestion-service` recreated; versions read inside both containers | PASS (both healthy, langchain-core 1.8.3, deepagents 0.7.40) |

## Spec 2.1: one real execution path and shared state (19 Nov 2026, branch `feat/harness-2.1`)

| Requirement | Test | Result |
|---|---|---|
| 2.1-1 chat SQL runs through `Gateway.invoke("data.sql_read")`: switch, turn budget, organisation limit, timeout and call log are the gateway's; the database's own error still reaches the agent | `harness/tests/test_chat_sql_gateway.py` (6) | PASS |
| 2.1-2 turns, budgets, slots and idempotency in Postgres with expiry; two gateway instances share a turn (open on one, close on the other), the budget and the limit; an expired lease frees its slot; propose replays across servers | `harness/tests/test_shared_state.py` (real Postgres, throw-away schema) | PASS |
| 2.1-3 one typed outcome for documents and definitions (`off`, `switched_off`, `failed`, `declined`, `found`); a failure says "Document search is unavailable right now", only a real decline says no document covers it; "Tools used" lists only what ran | `server/chat/tests/test_general_answer_route.py`, `harness/tests/test_chat_documents.py::test_a_search_outage_is_a_failure_not_a_decline` (simulated embedding outage) | PASS |
| 2.1-4 the query embedding (15 s, one retry) ends before `knowledge.search` times out (45 s); a timed-out call frees its slot at once | `test_shared_state.py::test_a_query_embedding_ends_before_the_search_times_out`, `test_gateway.py::test_timed_out_call_frees_its_slot` | PASS |
| 2.1-5 a connection pool for the harness store (`FRONTIER_HARNESS_POOL_MAX`, default 8, per process) | every harness Postgres test runs on it | PASS |
| 2.1-6 the Definitions tool respects its Admin → Tools switch (`ontology.search`) in Auto | `definitions.definition_answer` returns `switched_off` before reading; `test_only_tools_that_ran_are_listed` | PASS |
| 2.1-7 Admin → Tools shows the limits the gateway enforces, and how many calls run now | `test_shared_state.py::test_admin_tools_shows_the_limits_the_gateway_enforces` | PASS |

Notes. The chat agent's probes and numeric-type retries count against the turn budget too, so the default is 24 calls
per chat turn (`FRONTIER_HARNESS_CALLS_PER_TURN`). When the harness store cannot be reached the gateway falls back to
one process (`MemoryState`): every rule still holds, but the chat worker then runs queries without a shared turn and
the chat route logs them as before. The Finance Verification Gate's evidence registry is still per process: evidence
of a query the worker ran is not in the chat route's registry (open, for the runtime slice).

## ADR-21 Sidekick runtime R1–R5 (19 Nov 2026, branch `feat/sidekick-runtime`)

| Requirement | Test | Result |
|---|---|---|
| SK-1 a Deep Agents run over gateway tools, checkpointed in Postgres; a real deep agent calls tools through the app's model proxy | `harness/tests/test_sidekick.py`; manual probe (one tool call, 4.5 s) | PASS |
| SK-2 every behaviour has an Admin setting per organisation (35 settings), validated, all or nothing, audited; the Sidekick is off until switched on | `test_sidekick_settings.py` | PASS |
| SK-3 ask_user pauses with a question and choices; only the owner resumes; switched off → the agent states its assumption; question and step budgets from Admin | `test_sidekick.py` | PASS |
| SK-4 read tools metric / forecast / scenario / memory / web, each under its Admin settings (scenario driver limit, official forecasts, memory on/off, web on/off + the person's setting + blocked sites + searches per run) | `test_sidekick_reads.py` | PASS |
| SK-5 drafts (task, dashboard, memory, document): the agent records a proposal only; Keep runs the app's create function as the person, once; Discard creates nothing; Admin switches hold (tasks for others) | `test_sidekick.py` | PASS |
| SK-6 the main chat answered by the Sidekick behind `FRONTIER_HARNESS_RUNTIME=1` and the organisation's switch; steps stream before the result; the answer is saved; replies stream through `/chat/sidekick/{id}/answer`; without the switches nothing changes | `server/chat/tests/test_sidekick_route.py`, route coverage | PASS |
| SK-7 the steps with icons and the question / draft cards in the chat UI | lint and type check of the changed files | PASS (build); browser check below |
| SK-8 project drafts and saved scenarios | — | NOT_IMPLEMENTED (shown in Admin as not yet active: they need the project wizard's and the simulation module's checks) |
| SK-9 the comparison against today's chat: one question set per organisation with ground truth as SQL run at evaluation time | `harness/eval/compare.py`, `harness/eval/questions/corvane.yaml` (24 questions), `test_compare_grading.py`; report `results/compare-corvane_energy_group-2026-11-18.md` | Corvane, 18–19 Nov 2026: today's chat 10/17 correct, Chief of Staff 19/22 (+2 asked first); median 23.7 s vs 10.9 s, p95 40.3 s vs 47.0 s. Today's chat shows USD m figures as "$2.78K" (unit bug: D01–D03 wrong as written). Chief of Staff failures: D03 (did not read the data), D05 and D09 (model proxy timeout after 120 s). Two "approved" upstream forecasts disagree (warehouse table run 13, 431.9, CFO vs the platform's run 26, 433.2): both accepted, to be resolved by the owner. Shadow mode: NOT_IMPLEMENTED |

## Chief of Staff team, AI workspace, Admin and proactive prompts (19 Nov 2026, branch `feat/cos-agents`)

| Requirement | Test | Result |
|---|---|---|
| CT-1 interview questions have exactly four multiple-choice answers (Admin `interview.choices`) | `test_sidekick.py::test_a_question_without_four_answers_is_asked_again` | PASS |
| CT-2 the Chief of Staff calls functional agents (Data & Configuration, Planning & Forecasting, Scenario Planning, Variance & Commentary, Budget Control, Management Reporting) in parallel, each its own Deep Agents run with only its read tools and two to four sub-tasks; switched-off agents are not called; an agent that times out hands over what it finished | `test_sidekick.py` (team tests) | PASS; live on Corvane: four agents, answer compiled in about 3 minutes |
| CT-3 the AI workspace beside the chat: the lead and its agents with state, model, estimated tokens and tools, sub-tasks one under the other with four in view, detail (plan, workbench, answer) and the compiled answers; kept with the answer for a reload | browser check (Corvane, 1440 px) | PASS |
| CT-4 the answer: executive summary in a highlighted box, the full explanation (tables, one OpenUI chart with values copied from tool results) one click away | browser check | PASS |
| CT-5 Admin → Agents → Chief of Staff team: a grid per module with each agent's figure; the pop-up shows instructions, skills, tools with authority, rights to act and to data, model, runs, estimated tokens and cost (30 days, `ai_agent_run`), people's feedback (`answer_rating` on the answers it worked on); on/off with a reason in the admin audit | `test_sidekick_team_admin.py`, browser check | PASS |
| CT-6 proactive prompts at the top of the chat: the largest KPI movements (`packs.home.cards`, with how each is derived), each with a recommendation to hand to the Chief of Staff | `test_sidekick_route.py::test_proactive_items_come_from_the_kpi_movements_with_a_question`, browser check | PASS |
| CT-7 the lead's own runs in the agent registry (`cos.chief_of_staff`, estimated tokens) | `agent._record_lead` | PASS |
| CT-8 four agents and the lead through the one Claude CLI proxy could pass the 120 s read timeout | live run (Scenario Planning timed out) | DECIDED (product owner, 19 Nov 2026): two agents at once by default (`sidekick.max_subagents`, Admin can raise it); the lead picks the agents that matter most; partial results are kept; `test_no_more_agents_than_admin_allows_at_once` |

## Regression comparison (existing suites)

| Run | Scope | Result |
|---|---|---|
| Baseline (before any change) | `modules`, `server/packs/tests`, `server/predict`, `utils/tests`, `vdb/tests`, `retrieval/data_access/tests`, `retrieval/kumo/tests` | 463 passed, 1 skipped, 18 failed (all `kumo_relational_client` missing — env) |
| Baseline extended | `retrieval/text_to_sql/tests`, `server/ecl_dashboard`, `server/tests`, `connectors/tests` | 764 passed, 10 skipped, 3 failed (`test_prediction_override.py`, pre-existing) |
| After slice 1 (final code) | all of the above + `auto_ontology/harness`, `HARNESS_REQUIRE_PG=1` | 1356 passed, 11 skipped, 21 failed — the same 21 pre-existing; 0 new (53 s) |
| Harness only, Postgres required | `auto_ontology/harness` with `HARNESS_REQUIRE_PG=1` | 129 passed, 0 skipped (6 s) |
| After slice 2 (final code) | all of the above + harness | 1436 passed, 11 skipped, 21 failed — the same 21 pre-existing; 0 new (55 s) |
| Harness only, after slice 2 | `auto_ontology/harness`, `HARNESS_REQUIRE_PG=1` | 209 passed, 0 skipped (7 s) |
| After slice 3 (final code) | all of the above + harness | 1490 passed, 11 skipped, 21 failed — the same 21 pre-existing; 0 new (55 s) |
| Harness only, after slice 3 | `auto_ontology/harness`, `HARNESS_REQUIRE_PG=1` | 263 passed, 0 skipped (8 s) |
| After slice 4 (final code) | all of the above + harness | 1625 passed, 11 skipped, 21 failed — the same 21 pre-existing; 0 new (62 s) |
| Harness only, after slice 4 | `auto_ontology/harness`, `HARNESS_REQUIRE_PG=1` | 398 passed, 0 skipped (15 s) |
| Live smoke (S), slice 4 | full corpus into the throw-away schema: ingested / updated / unsupported, 256 chunks; all earlier checks as before | 0 server tracebacks; schema dropped |
| Live smoke (S), slice 3 | `finance.verify` on the live count 19: provenance and grounding pass, no entity/period ⇒ `unverified`; count + 1 ⇒ `rejected`; verification records hold states and counts only | 0 server tracebacks; schema dropped |
| Live smoke (S), slice 2 | real tenants; SQL over `/invoke`, from 4 machine origins, in a non-data turn and after the turn closed: all `denied`; in the user's data turn: count 19 = independent 19 | 0 server tracebacks; ledger has origins, no payload; schema dropped |
| Live smoke (S), final code | real tenants `demo_mena_energy_001`, `sahra_gulf_bank` | all checks as expected; 0 server tracebacks; ledger holds no payload; schema dropped |
| Frontend | `npx tsc --noEmit`, `pnpm lint` | PASS / PASS (0 errors) — no frontend file changed |
| Lint (new code) | `uv run ruff check auto_ontology/harness` + `ruff format` | PASS (the 12 E402 in `server/__main__.py` exist at HEAD) |

## Review loops run in slice 1

All reviewers were separate read-only subagents (same model family as the implementer — independent context, not
independent people). Self-review is not counted as review here.

| Loop | Reviewer | Round 1 | Fixed | Round 2 (fresh look) |
|---|---|---|---|---|
| Gate D0 | Architect/Reuse + Evaluation | 0 P0, 4 P1, 5 P2 | docs, ADR-10..12 | — |
| Gate D0 | Security/Tenancy + Concurrency | 2 P0, 5 P1 | ADR-11/12 | — |
| B + D | Backend/Concurrency + Security | **P0**: guard checked one string, executed another (regex comment stripping un-commented hidden SQL); P1: idempotent replay shared across users and bypassed re-authorization; P1: unbounded result bytes; 3 P2, 7 P3 | all P0/P1; P2-4, P2-6, P3-7, P3-9, P3-11, P3-12, P3-13 | P0/P1 confirmed fixed (≈110 extra smuggling cases); new: schema-qualified `reg*` casts (fixed), total time across FETCHes (fixed), latent propose idempotency gaps (closed by refusing propose in slice 1), `standard_conforming_strings` (fixed) |
| R | RAG pipeline + ACL red team + citations | 0 P0/P1; 9 P2 (golden conclusions overstated, ingest metadata, source collisions, disabled source re-enabled, classification unenforced, superseded history, zip bomb, evidence gaps), 5 P3 | metric/label fixes, ingest rules, model pin, zip limit, doc-title embedding | not re-run (bounded cycle); open items are NOT_IMPLEMENTED rows above |

Not run: finance-accuracy reviewer (no financial computation in slice 1 beyond one count, which matched an independent
query), frontend/accessibility reviewer (no UI change), observability reviewer (no tracing yet).

## Review loops run in slice 2

| Loop | Reviewer | Findings | Fixed | Not fixed |
|---|---|---|---|---|
| D (security, ADR-14) | read-only subagent | no P0 in the harness; P0 ×2 outside it (E12, E13 — pre-existing); P1: turn ended only by time; UI-generated prompts could open a data turn; name guard case-sensitive, handler did not re-check; P2: forgeable invocation copies, classifier false positives, client turn ids; P3: check order, describe after budget, two tests passing for the wrong reason | turn ownership in the gateway (open/close, server ids, record is the truth); handler re-check; casefolded segment guard; classifier document/format/month rules; order and budget; tests rewritten | composer-only messages → P2 entry point (ADR-14); E12/E13 → product owner |

## Review loops run in slice 3

| Loop | Reviewer | Findings | Fixed | Not fixed |
|---|---|---|---|---|
| F round 1 (finance + security, independent recomputation) | read-only subagent | all hand-computed figures confirmed; **P0**: scope/value cells came from caller-written SQL (literal, CASE relabel); **P0**: hidden decimals; P1: overlapping sums, currency skipped for non-currency units, catalog time is not a data version, `assert_label` not enforced anywhere; P2/P3: caller-chosen materiality, consistency per call only, coarse precision, float digits, claim ids could carry figures; test gaps | provenance check, exact precision, disjoint periods, currency always when named, database snapshot (REPEATABLE READ), materiality removed, run-wide consistency, 2 significant digits, hashed claim ids, tests rewritten | `assert_label` in a render path (P4) |
| F round 2 (fresh look at the fixes) | read-only subagent | P0: duplicate/case-variant output names, alias relabel of one base column as another, MIN/MAX, filters without a column, TABLESAMPLE/ONLY, ROLLUP; P1: the table is not tied to the measure (budget table, partition, view), attribute notation; P2/P3: float digits, snapshot noise, PG13+ | all P0; views (relkind), attribute notation (catalog columns), NULL scope values; MIN/MAX, TABLESAMPLE, ONLY, ROLLUP were already closed when the round started | table-per-measure needs the semantic layer (P1, ADR-15 limits); float digits (P3) |

Not re-reviewed after the round-2 fixes (bounded cycle); each round-2 P0 has a failing-before/passing-after test.

## Open risks added by slices 2–4

| Risk | Severity | Next step |
|---|---|---|
| ~~E12/E13: agent tasks and AI tiles run model-written SQL outside a chat turn~~ fixed in slice 5 (`text_sql_policy`) | — | — |
| ~~Composer-only messages, turn closing~~ fixed in slice 5; sub-agent contexts (ADR-14) | P2 | P2 runtime |
| ~~The answer shown is not forced through `assert_label`~~ fixed server-side in slice 5 (`answer_labels`); the P4 screens must call it | P2 | P4 screens |
| ~~The gate does not know which table/column is authoritative per measure~~ fixed in slice 5 (`measures.py`, single-entity and month-date declarations; live demo figures verify); energy revenue = revenue allocation (product owner, 9 Nov 2026); COGS/opex/EBITDA not declared | P3 | sources for COGS/opex/EBITDA |
| ~~Abstention floor 0.62 answers 4 of 6 absent topics~~ recalibrated in slice 5 (two-signal rule, held out 10/12 absent abstain, 0 forbidden); Dutch gap closed in slice 5d (glossary + English rendering; held out 0/7 Dutch, 3/27 overall wrongly abstained, 11/12 absent abstain) | P3 (flag stays off) | multilingual embedder or cross-encoder, then recalibrate |
| ~~Golden labels written by the corpus authors~~ independent set added in slice 5 (written before any run, frozen by hash); still written by an agent, not a person, and one label wrong after the freeze | P3 | a person labels a set |

## Browser test of 8e64e8cd (product owner, via the installation session) — follow-up

| Finding | Outcome |
|---|---|
| Exports too thin, no result table, Dutch request answered in English | fixed: tables from the result and every chart's data, native charts in PowerPoint, labels and reply in the request's language (ADR-17) |
| `scripts/harness_smoke.py` closed its own data turn | fixed: separate conversations, every step a check (exit 1 on failure), in-process app; 23/23 checks on the live stack |
| Composer copy still promised written queries; skipped questions invisible | fixed: copy corrected, outcome panel with skipped questions (not yet re-checked in a browser) |
| Main chat did not use document search | first step done (ADR-18): non-data questions get quoted, cited passages behind the RAG flag; mixed answers and the evidence panel are the next slice |
| "The visual could not load. Part of this widget could not run." after a second message | pre-existing (widget frame unchanged on this branch); most likely the browser's ResizeObserver-loop notice, which the frame reported as a failure — now ignored; not reproduced in a browser here |

## Open P1/P2 risks after slice 1

| Risk | Severity | Owner / next step |
|---|---|---|
| Tenant warehouse role appears to be a superuser (S-3) | P1 | infra: per-tenant read-only `NOLOGIN` role; until then READ ONLY txn + allow-list are the boundary |
| Pre-existing E1–E4 (business memory, OIU widget, main chat SQL guard, global admin self-assignment) | P1 | outside the harness; separate fixes |
| Per-process concurrency and in-memory idempotency | P2 | P2 (checkpointer, cross-process limiter) |
| No schema allow-list inside a tenant warehouse (S-4) | P2 | **closed 19 Nov 2026** (row S-4) |
| Abstention floor from 20 cases; wrong-entity relevance (A03) | P2 | larger independently-labelled golden set; P3 entity/period checks |
| Shared HNSW index across tenants (timing side channel) | P2 | partition before real tenant documents |
| sqlglot regeneration can change rare valid SQL (`date_part(chr(…))`, `0x1F`) | P3 | collect failures from the Tests suite |

## Phase verdict

- **D0: GO** — discovery reviewed, all unsupported claims corrected.
- **P1 (gateway, `data.sql_read`, `ontology.search`): GO for a flagged internal trial**, NO-GO for production until
  S-3 (least-privilege DB role) is done.
- **P2b first slice (fixture document RAG): GO behind the flag on synthetic fixtures; NO-GO for live enterprise
  documents** (no connector, no classification enforcement, shared index, R-03 untested).
- Production overall: **NO-GO** — the Sidekick runtime, UI, finance verification and tracing do not exist yet.
