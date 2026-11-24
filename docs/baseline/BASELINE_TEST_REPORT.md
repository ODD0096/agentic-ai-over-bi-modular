# Financial Baseline Processing — test report (Step 05)

Run on 13 Nov 2026 on branch `feat/pp-baseline` (worktree `~/tools/auto-ontology-baseline`, base `36abe4a1`),
macOS, Python from `~/tools/auto-ontology/.venv`, PostgreSQL on 127.0.0.1:55432. Every database test uses the Work
tests' throw-away database (`work_test_<hex>`, dropped at the end); the Qarnet demo warehouse is read only, through
the module's binding. No live demo store was written, no Alembic migration ran, no dev server was started.

Environment for every command:

```
cd ~/tools/auto-ontology-baseline
set -a; . ./.env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
P=~/tools/auto-ontology/.venv/bin/python
```

## Step 05 suite

| Command | Result |
|---|---|
| `$P -m pytest auto_ontology/server/baseline/tests -q -p no:cacheprovider` | **69 passed**, 0 failed, 0 skipped (178 s) |

By file: calculations 20 (pure, no database), quality 19, work 15, security 13, widgets 2. Two assertions added
after that run (BL-025/BL-039 in `test_happy_path_…`, `/latest` in `test_http_facade_…`) were re-run:
`-k "happy or http"` → 2 passed.

## Regression

| Command (`$P -m pytest <path> -q -p no:cacheprovider`) | Result |
|---|---|
| `auto_ontology/server/simulation/tests` | 50 passed |
| `auto_ontology/server/optimization/tests` | 20 passed |
| `auto_ontology/server/work/tests` | 87 passed |
| `auto_ontology/server/widgets/tests` | first run 42 passed, **1 failed** (`test_T25_flag_off_answers_404_and_flag_on_serves`: its hard-coded list of published widgets lacked BASE-01…03); list updated as the Decision Optimization package did → **43 passed** |
| `auto_ontology/server/projects/tests` | 25 passed (the R4-15 certification tests still block without a package) |
| `auto_ontology/server/ai_governance/tests` | 32 passed |
| `auto_ontology/server/packs` | 97 passed |
| `auto_ontology/server/metrics` | 37 passed, 12 skipped (skips are pre-existing environment skips) |
| `modules/budgeting_fpa/engine/tests` | 112 passed |
| `modules/budgeting_fpa/tests` | 60 passed |

## Static checks

| Command | Result |
|---|---|
| `~/tools/auto-ontology/.venv/bin/ruff check auto_ontology/` | All checks passed |
| `ruff format` on `auto_ontology/server/baseline/`, `widgets/providers/baseline.py`, `projects/readiness.py`, `projects/service.py` | formatted |
| `cd frontend && npx tsc --noEmit -p .` | no errors |
| `npx eslint` + `npx prettier --write` on `components/baseline/BaselinePanel.tsx`, `components/optimization/InspectorExtra.tsx`, `components/projects/ProjectSpace.tsx`, `components/work/WorkFocus.tsx`, `types/baseline.ts`, `app/api/finance/[[...path]]/route.ts` | clean |

## Not run here

Browser checks (light/dark, 1440/1512/1280/390 px, pop-up focus and Escape), Docker builds and a live W01 project
walk-through — the integrator runs those (see the screenshot list in the final report). No live LLM call: the
brief is deterministic and guard-checked.

## Observed Qarnet result (the throw-away store, warehouse as loaded)

Cutoff Oct 2026 (closed 2026-11-05 17:00 UTC); all 15 hard controls + MET-01 pass on 5 entities × 20 compared months
(1,298 journal lines, 1,540 balance rows, 100 entity-months balanced, largest residual 0.00); status
`CANDIDATE_VALIDATED`, `YTD_ONLY` (Nov–Dec 2026 no released outlook, forecast readiness `NO_MODEL`); provenance
`SYNTHETIC_DEMO`; EBITDA bridge to the approved FY2026 budget ties (residual 0.00); figures equal the legacy variance
view (BL-070).
