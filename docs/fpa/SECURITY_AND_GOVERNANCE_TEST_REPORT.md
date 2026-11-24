# Security and governance test report — Budgeting & FP&A (spec v2.0)

Scope: what this branch (`feat/budgeting-fpa`) adds — the `budgeting_fpa` module, `/api/fpa`, the post-gate review in
Work, the FP&A Head, the two demo organisations and their warehouses. Checked on 12 Nov 2026 on the local Docker stack
by automated tests and direct database checks. **This is an engineering self-check, not an independent security audit
or penetration test.**

## 1. Results

| # | Control | How it is enforced | Evidence | Result |
|---|---|---|---|---|
| S1 | A person sees and edits only their own scope (entity / BU / cost centre); no scope = no data | `FP/scope.py` (`require`, deny when a person has no `fpa_scope` row); every `/api/fpa` reader filters by it | `test_sec01_an_owner_sees_and_edits_only_their_scope` | pass |
| S2 | HR detail only for the HR role; finance sees aggregates | `scope.require_hr`; settings `workforce.aggregate_only_for_finance: Literal[True]`; control `fpa_hr_privacy` keeps HR detail out of agent prompts | `test_settings_are_typed_versioned_and_policy_fixed`; control registered in `FP/controls.py` | pass |
| S3 | The module can be switched off for one organisation without touching another | `FP/admin.py` `set_enabled` (append-only `fpa_module_state`), checked on every route | `test_sec02_module_off_for_one_organisation_only` | pass |
| S4 | An administrator without the FP&A Head grant cannot sign off a business gate | permissions are separate (`fpa:configure` ≠ `fpa:gate:approve:any`) | `test_sec03_an_admin_without_the_head_grant_decides_nothing` | pass |
| S5 | The Head decides any business gate of their own organisation, nothing across organisations | `WR/decisions.py` `super_approver`, tenant id on every Work query | `test_sec04_the_head_decides_any_business_gate_of_their_own_organisation` | pass |
| S6 | Segregation of duties binds the Head too (no approving one's own submission; independent sign-off gates stay with their role) | `decisions._authorise` keeps SoD and `independent_signoff` for the super-approver | `test_gate06_segregation_of_duties_binds_the_head_too` | pass |
| S7 | A hard finance control can never be overridden; a business finding only with a reason (≥ 15 characters) by the Head | `WR/gate_review.py` `policy()` and `resolve()`; settings `allow_hard_control_override: Literal[False]` | `test_gate04_…`, `test_gate05_…`, `test_an_override_clears_a_failing_business_control_but_never_a_hard_one` | pass |
| S8 | The agent cannot pass a gate: the server's policy decides; an outage is never a pass | `gate_review.policy()` on deterministic controls + structured findings; `UNAVAILABLE` retried, blocks | `test_gate02_…`, `test_gate08_an_outage_is_never_a_pass_and_retries_are_idempotent`, `test_a_claim_without_evidence_is_not_counted` | pass |
| S9 | A change after sign-off makes the review stale | candidate content hash compared before the result is applied | `test_gate07_a_version_change_before_the_review_makes_it_stale` | pass |
| S10 | Agents read, verify and propose only | every FP&A agent tool has authority `read` or `propose` (`MOD/agents/*.yaml`, `packs/library.py`); no tool approves, publishes, transfers or changes a figure | `packs/tests/test_library.py` (6 pass); review of the four agent manifests | pass |
| S11 | Text-to-SQL stays a chat-only tool | the FP&A module and its agents do not use `data.sql_read`; FP&A reads go through fixed, server-written queries on the module's binding | review (`grep sql_read modules/budgeting_fpa` → none) | pass |
| S12 | Tenant warehouses are read through a read-only role, never the superuser | `scripts/fpa_readonly_roles.sh` + `scripts/provision_readonly_roles.sql`; the connector uses `AO_WAREHOUSE_RO_DSN_<DB>` | as `ro_cedarline_group`: `rolsuper = f`, `default_transaction_read_only = on`, `CREATE TABLE` refused, a forced read-write transaction refused (`permission denied for schema`), reads work | pass (fixed during this QA: before it, both demo warehouses were read as the superuser) |
| S13 | Every FP&A query also passes the SQL guard and runs in a READ ONLY transaction with a deadline | `packs/tenantdb.query` (existing) | existing tests (`harness/tests`) | pass (existing) |
| S14 | Audit history cannot be rewritten | triggers refuse UPDATE/DELETE on `fpa_settings_version`, `fpa_module_state`, `fpa_driver_change`, `fpa_scenario_run`, `fpa_artifact_snapshot`, `fpa_peer_review`, `fpa_peer_snapshot`, `gate_review`, `gate_resolution`; the Work ledger `work_event` is hash-chained | `DELETE FROM gate_review …` → `gate_review is append-only` (checked in a rolled-back transaction) | pass |
| S15 | Closed actuals are immutable; a scenario never changes a closed month | settings `planning.closed_periods_immutable: Literal[True]`; the engine refuses deltas before the cutoff | `test_fin01_fin02_…`, engine `test_scenario.py` | pass |
| S16 | Settings are typed and versioned; fixed policies cannot be switched off | `FP/settings.py` (pydantic, `Literal[...]` for the fixed rules, optimistic `expected_version`) | `test_settings_are_typed_versioned_and_policy_fixed` | pass |
| S17 | Peer data: no fabricated figures, real and synthetic never pooled, unreviewed data never in an official benchmark, no redistribution of filings | `MOD/peers/compute.py`; settings `allow_unreviewed_data_in_official_benchmark` and `allow_export_of_original_documents` are `Literal[False]` | PEER-01..06 tests | pass |
| S18 | Idempotent and atomic workspace creation (no half-made workspace, no duplicates on retry) | `FP/workspaces.create` in one transaction with an idempotency key | `test_ws06_ws07_create_once_and_reference_the_plan` | pass |

## 2. Secrets

* The demo people share one generated password, `FPA_DEMO_PASSWORD`, written to `.env` (git-ignored) and never printed.
  Quick sign-in sends only an account key; the password stays on the server, and the route answers 404 unless
  `QUICK_LOGIN=1` (and, on a production build, `QUICK_LOGIN_PRODUCTION_BUILD=1`).
* The read-only DSNs of the two warehouses are generated secrets in `.env`; the script prints only variable names.
* No secret is in a prompt, a log line written by this module, a fixture or a committed file.

## 3. Things to know (honest)

* **SEC EDGAR User-Agent.** The committed adapter sends a non-personal, identifying User-Agent from
  `SEC_EDGAR_USER_AGENT`, ≤ 5 requests/s, cached; 11 requests in total. One manual test request made during development,
  before that setting existed, carried the owner's personal e-mail address in its User-Agent header to `sec.gov`.
  Nothing else was sent.
* **Connection headroom.** The two warehouses add connection pools; with the whole stack running, the full test suite
  hit PostgreSQL's `max_connections` (100) — see the matrix §4. Raise `max_connections` or shrink pools for heavier use.
* **After a warehouse reset** (`generate.py --reset`) re-run `scripts/fpa_readonly_roles.sh`: the reset recreates the
  schemas, and their grants with them.

## 4. Not assessed

Penetration testing, rate limiting of `/api/fpa`, browser-side security headers (unchanged platform behaviour), load and
concurrency beyond the idempotency tests, and a legal review of data terms.
