# Budget Development & Submission — test report (Step 07)

Branch `feat/pp-budget`, 13 Nov 2026. All runs on throw-away PostgreSQL databases (`work_test_<hex>`, created and
dropped per test) with the loaded Qarnet Energy Group demo warehouse read read-only through the module binding. No
live database, dev server, browser or model was used; the post-gate review agent is stubbed (`gate_review.AGENT`).

```
cd ~/tools/auto-ontology-budget
set -a; . ./.env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
PY=~/tools/auto-ontology/.venv/bin/python
```

## Step 07 suite

`$PY -m pytest auto_ontology/server/budget/tests -q -p no:cacheprovider` → **14 passed** (calc 8, flow 3, security 3).

| Test | Covers |
|---|---|
| `test_bd033_bd035_…`, `test_bd036_bd038_…` | spreads ±100/3 and 12 months to the cent (engine reuse), bad weights, %/non-money refused |
| `test_bd019_bd021_…` | cost centre outside the unit, interest/BS/unknown account, closed 2026-10 and bridge 2026-11 months, signs, duplicate line, null = missing |
| `test_bd039_bd041_…`, `test_bd046_bd048_…` | P&L summaries, undefined margin at zero revenue, gaps −5 / −4 / +3 / null, engine `reconcile_targets` parity |
| `test_bd009_bd056_bd063_…`, `test_bd009_bd010_…`, `test_bd042_bd043_…` | manifest set equality (zero, partial, empty scope, unit outside scope), Jan–Dec calendar, Dec missing ≠ zero, tie-outs and double-count detection |
| `test_bd_happy_path_targets_to_reconciled_draft` | Step 06 G1 → W01S wizard project (5 stages) → cycle on exactly the approved hash, 5 tasks to the ERP owners, replay → 4 units filled/submitted/accepted, Midstream waived (Head) → G2 428/422/accept → post-gate G2_ACCEPTED → frozen units → calculation (statements UNVERIFIABLE, waived gap null, ties, parity) → G3 409 stale hash, confirm with Omar's acknowledgements → RECONCILED_DRAFT, process completed, legacy plan untouched, ledger events, widgets PLAN-05/08/09/CTRL-04 equal to the run |
| `test_bd056_bd067_…` | unwaivable reason 422, own exception 403, replacement amount 422, zero submissions blocked, change after freeze → 409 STALE_CANDIDATE, send-back, return → new revision, old readable |
| `test_bd070_bd079_…` | statements policy on → 424 HARD_CONTROL_FAILED, failed run stored unsubmitted, cycle never reconciled; the working forecast (`model.run`, `working_plan_id`) is never called |
| `test_bd001_…` | W01S offered next to W01; plan blocked without an approved target set |
| `test_bd015_bd030_…` | owner sees only own unit (404 / 403), no figures in the project card, analyst cannot edit, atomic batches, 428/409/idempotent replay/key reuse, incomplete submit 422, owner and Omar never review their own unit, accepted/submitted locked |
| `test_http_contract_widgets_and_agents` | body authority fields 422, typed errors, preview over HTTP, cross-unit 404, cross-tenant refused, `/latest` without disclosure, widgets deny a unit owner, prompts drafted by an admin only, no SQL tool |

## Regression

First run (two groups in parallel, suites concatenated): group 1 (targets, baseline, projects, work) 211 passed / 4
failed; group 2 (simulation, optimization, widgets, ai_governance, packs, metrics, engine, module, connectors
concurrency) 455 passed / 12 skipped / 2 failed. Causes and outcome:

* `projects/test_project_creation::test_owner_13nov_…`, `widgets/test_security::test_T25_…`,
  `modules/budgeting_fpa/tests/test_fpa_platform::test_module_contract_and_templates` — expectations that listed the
  published templates / widget ids / template keys; updated for W01S and the four budget widgets. Re-run: pass.
* `baseline/test_baseline_quality::test_bl022…`, `baseline/test_baseline_widgets` ×2 — fail only when the baseline
  suite runs after the targets suite in one process (a store `_ready` flag survives a dropped test database:
  `widget_definition does not exist`, predict state `UNKNOWN`). They pass in isolation and the baseline suite alone is
  green. Not caused by Step 07 code (no budget code runs in those suites).
* `widgets/test_security::test_T28_…` failed once only when `modules/budgeting_fpa/tests` ran first in the same
  process; it passed in group 2 and in the widgets suite alone. Same ordering class.

Separate re-runs after the fixes:

| Suite | Result |
|---|---|
| `auto_ontology/server/budget/tests` | 14 passed |
| `auto_ontology/server/baseline/tests` | 69 passed |
| `auto_ontology/server/projects/tests` | 28 passed |
| `auto_ontology/server/widgets/tests` | 48 passed |
| failed-in-group tests re-run individually (T25, module contract, projects setup, baseline ×3) | all passed |
| targets, work, simulation, optimization, ai_governance, packs, metrics, engine, module, connectors concurrency | green within the group runs above (no failure attributed to them) |

Static checks: `ruff check` clean on the budget package and touched Python; `npx tsc --noEmit -p .` no errors;
`eslint` and `prettier` clean on the touched frontend files.

Not run: browser review (desktop / 375 px), live database, the spec's full 100-case matrix (the ids covered are named in
the test names), load/latency.
