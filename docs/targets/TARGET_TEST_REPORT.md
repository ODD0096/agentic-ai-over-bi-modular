# Target Processing — test report (Step 06)

Branch `feat/pp-targets`, 13 Nov 2026. All runs on a throw-away PostgreSQL database (`work_test_<hex>`, created and
dropped per session) with the loaded Qarnet Energy Group demo warehouse read read-only through the module binding. No
live database, browser, dev server or model was used. Post-gate review agent stubbed in tests (`gate_review.AGENT`).

## Environment

```
cd ~/tools/auto-ontology-targets
set -a; . ./.env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
PY=~/tools/auto-ontology/.venv/bin/python
```

## Step 06 suites

| Command | Result |
|---|---|
| `$PY -m pytest auto_ontology/server/targets/tests -q -p no:cacheprovider` | **28 passed** (calc 12, flow 11, widgets 1, security 4) |
| `$PY -m pytest auto_ontology/server/projects/tests -q -p no:cacheprovider` | **28 passed** (Step 04 25, adapted to the 3-step template; retirement 3) |

Key tests: `test_tp_happy_path_three_steps_exact_revision_g1_postgate_approved` (wizard project → baseline accepted →
targets, allocations incl. signed EBITDA → calculation → submit → G1 with hash + acknowledgements → post-gate →
`APPROVED_FOR_BUDGET_SUBMISSIONS`, approval link, process completed, budget plan untouched),
`test_tp059_send_back_…`, `test_tp051_tp052_…` (428/409/422 guards, `SUBMITTED_LOCKED`, idempotent decision),
`test_tp057_…` (changed candidate → STALE, nothing approved), `test_tp055_tp_h12_…` (preparer never approves),
`test_tp_h07_…` (424 with stored evidence), `test_tp_h10_…` (policy flag blocks Qarnet: 10 of 12 months),
`test_retire_pp_w01_cancels_retires_snapshots_and_restores_exactly`.

## Regression

| Suite | Result |
|---|---|
| `auto_ontology/server/baseline/tests` | 69 passed |
| `auto_ontology/server/simulation/tests` | 50 passed |
| `auto_ontology/server/optimization/tests` | 20 passed |
| `auto_ontology/server/work/tests` | 87 passed |
| `auto_ontology/server/widgets/tests` | 43 passed |
| `auto_ontology/server/ai_governance/tests` | 32 passed |
| `auto_ontology/server/packs/tests` | 97 passed |
| `auto_ontology/server/metrics/tests` | 37 passed, 12 skipped |
| `modules/budgeting_fpa/engine/tests` | 112 passed |
| `modules/budgeting_fpa/tests` | 60 passed (after the fixture retires `pp_*` templates: these tests drive the legacy fpa_w01 G1–G6 engine; 3 failed before because `pp_targets_fy` is now the preferred W01 template) |

## Static checks

* `ruff check` on `auto_ontology/server/{targets,projects,widgets}` and the touched work/fpa files: clean; `ruff format`
  applied to new files only (touched legacy files were not formatted at base and were left unformatted).
* Frontend (touched files): `npx prettier --write`, `npx tsc --noEmit -p .` (whole project) clean, `npx eslint` clean.

## Not run

Browser/Playwright screenshots, `next build`, live Qarnet/Cedarline databases (setup and retirement CLIs not executed),
model evaluations of the prompts.
