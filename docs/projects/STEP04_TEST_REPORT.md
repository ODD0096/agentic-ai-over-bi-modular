# Step 04 — test report (W01 Annual Budget FY2027, Qarnet)

Run 13 Nov 2026 on branch `feat/pp-projects`, code at commit `c35f10be` (the last code commit; this report and the
contract doc follow it). Environment: macOS, Python from `~/tools/auto-ontology/.venv`, PostgreSQL of the review stack at
`127.0.0.1:55432`; every run creates a throw-away database `work_test_<hex>` and drops it; the Qarnet and Cedarline
demo warehouses are read read-only. **No live demo row was written.** Not run: browser/Playwright (no dev servers allowed
in this task; the integrator takes the screenshots).

```
set -a; source .env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
~/tools/auto-ontology/.venv/bin/python -m pytest <path> -q -p no:cacheprovider
```

| Suite | Command path | Result |
|---|---|---|
| Step 04 (new) | `auto_ontology/server/projects/tests` | **25 passed**, 0 failed, 0 skipped (120.7 s) |
| Work regression | `auto_ontology/server/work/tests` | **71 passed** (40.6 s) |
| FP&A regression | `modules/budgeting_fpa/tests` | **42 passed, 12 failed** (128.9 s) — all 12 in `test_fpa_dashboards.py`, `404: No dashboards have been set up` |
| same 12, legacy flag on | `FF_LEGACY_FPA_UI=1 … test_fpa_dashboards.py` | **14 passed** (56.9 s) |
| same file on the untouched base `9ad524af` | (git archive of the base, flag off) | **12 failed, 2 passed** — identical failures |
| Legacy switch | `auto_ontology/server/tests/test_fpa_legacy_switch.py` | **7 passed** |
| Frontend | `cd frontend && npx tsc --noEmit -p .`; `npx eslint components/projects components/work/Projects.tsx components/work/NewWorkflowWizard.tsx`; Prettier | clean |
| Ruff | `ruff check` on all changed Python; `ruff format` on the new files | clean |

The 12 dashboard failures are pre-existing: the owner switched the legacy FP&A dashboards off in `9ad524af` and those
tests expect them on; they pass with the flag on and fail identically on the base commit. Not caused by Step 04.

## Tests → review rows

| Test (`test_project_creation.py`) | Proves |
|---|---|
| `test_p4t01_catalogue_reads_only_and_says_why_not` | P4-T01; catalogue writes nothing; NOT_AUTHORIZED; retired W02 absent; plan uses `pp_w01_annual_budget` |
| `test_p4t02_unauthorised_creator_gets_403_and_nothing_is_written` | P4-T02 |
| `test_r4_01_exact_scope_unit_grant_never_covers_entity_steps` | R4-01, P4-T03/T04 (BU grant ≠ entity; partial entities ≠ project; 409 SCOPE_CHANGED, no writes; BU creator blocked) |
| `test_r4_01_p4t12_scope_revoked_between_plan_and_create_blocks_create` | R4-01, P4-T12 |
| `test_r4_01_p4t11_role_revoked_between_plan_and_create_blocks_create` | R4-01, P4-T11 (422 INVALID_ASSIGNMENT) |
| `test_r4_01_r4_09_p4t11_revoked_before_activation_blocks_the_step[role]`, `[scope]` | R4-01/R4-09 at activation: step BLOCKED, `assignment_revalidation_failed`, no silent swap; Work & people shows "no longer eligible" |
| `test_r4_01_role_queue_is_narrowed_to_exact_scope` | P4-T09 (queue = eligible only) |
| `test_r4_09_evidence_is_not_read_for_an_owner_who_lost_scope` | R4-09 evidence read: run FAILED, 0 evidence rows; viewer re-checked |
| `test_r4_09_an_agent_run_pins_profile_prompt_and_revalidated_owner` | R4-09 pinning (model, prompt sha256, evidence hash, owner) |
| `test_r4_02_r4_15_p4t42_readiness_is_never_falsely_green` | R4-02, R4-15, R4-03 contract (`require_certified` 422), P4-T42, strict start policy → 422 DATA_NOT_READY |
| `test_r4_02_p4t06_missing_rows_stale_report_and_no_report` | P4-T06/T07: MISSING, STALE, no report → NOT_VERIFIED, failed hard check → BLOCKED |
| `test_p4t05_open_month_cutoff_is_rejected` | P4-T05 |
| `test_r4_05_p4t16_p4t17_p4t18_idempotency` | R4-05: replay, 409 different body / other person, no writes, append-only request, legacy route same rule |
| `test_r4_05_p4t16_double_click_creates_once` | 3 concurrent creates → 1 project |
| `test_p4t19_a_failed_create_writes_nothing` | P4-T19 (no project/process/workspace/request/event rows) |
| `test_p4t20_template_republished_after_plan_needs_a_new_plan` | P4-T20 (409 TEMPLATE_CHANGED; running pin kept) |
| `test_r4_14_p4t41_lead_is_validated_and_recorded_apart_from_the_creator` | R4-14, P4-T41 |
| `test_r4_07_p4t21_p4t22_deadlines_are_working_days_in_the_organisation_zone` | R4-07, P4-T21/T22 |
| `test_p4t14_p4t15_no_suggestion_can_be_smuggled_into_create` | P4-T14/T15 |
| `test_r4_06_p4t34_p4t35_completed_only_when_the_closure_policy_passes` | R4-06, P4-T34/T35, P4-T28 (states set by SQL as scaffolding for a full W01 run) |
| `test_r4_12_p4t29_p4t30_p4t33_audit_uses_only_recorded_events` | R4-12, P4-T29/T30/T33 (paging complete and ordered; tampered ledger surfaced) |
| `test_r4_04_r4_13_p4t36_p4t38_one_creation_path_and_old_links_resolve` | R4-04, R4-13, P4-T36/T38 |
| `test_p4t27_http_routes_authority_and_cross_tenant_404` | P4-T27; route order; `tenant_id` in body → 422; no KPI words in the space |
| `test_owner_13nov_only_the_rebuilt_pp_template_starts_and_setup_publishes_it` | owner decision 13 Nov: legacy retired never started; setup adopts + publishes via Work, admin only, idempotent |

## NOT DONE

* **Browser evidence**: no Playwright run, no screenshots (desktop / 375 px, keyboard, focus return) — integrator.
* **AI task suggestions (prompt G, S04-R4-08)**: not built; plan says so; create refuses suggestions.
* **Step 05/06 integration of the certification contract** (S04-R4-03): `require_certified` exists and is tested; no
  baseline/target action calls it yet because none exists.
* **Parallel BU collection** (S04-R4-10): unsupported by the runtime, documented.
* **Archive/reopen-request, audit export, `/projects/{id}/audit-dossier`**: not built (export labelled unavailable).
* **Head of FP&A override flows, P4-T23–T26, T31, T32, T37, T39, T40**: not newly tested here (existing Work/FP&A
  suites cover gate permissions and overrides).
* **Organisation time zone** as a setting: code default `DEFAULT_TZ` until the profile carries `timezone`.
* **OpenAPI spec** (`docs/openapi/backend.json`) not regenerated: it was already ~11k lines stale on the base; the
  integrator regenerates after merge.
* **Live DBs**: the `pp_w01_annual_budget` setup step was not run on Qarnet/Cedarline (not allowed to write live data).
* Cedarline integration test of the canonical facade (spec §12.2 asks one Qarnet and one Cedarline project): only the
  legacy facade is exercised on Cedarline by the FP&A suite.
