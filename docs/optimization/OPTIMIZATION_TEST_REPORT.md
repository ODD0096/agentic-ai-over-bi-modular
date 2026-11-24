# Decision Optimization Engine — test report (spec 02)

13 Nov 2026, branch `feat/pp-optimization`, worktree `~/tools/auto-ontology-optimization`. Every count below is from a
command actually run on this branch (macOS arm64, Python 3.12.9, scipy 1.18.1, numpy 2.5.2). PostgreSQL: the local
test cluster on 127.0.0.1:55432; every database suite creates and drops its own throw-away database
(`work_test_<hex>`); the Qarnet demo warehouse is read read-only. No live store was written, no Alembic ran, no dev
server or Docker was started.

## 1. Environment

```sh
cd ~/tools/auto-ontology-optimization
set -a; . ./.env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
PY=~/tools/auto-ontology/.venv/bin/python
```

## 2. Results

| Suite | Command | Result |
|---|---|---|
| Optimization (new) | `$PY -m pytest auto_ontology/server/optimization/tests -q -p no:cacheprovider` | **20 passed** (94 s) |
| Kernel + engine | `$PY -m pytest modules/budgeting_fpa/engine/tests -q -p no:cacheprovider` | **112 passed** (13 in `test_optimize.py`) |
| FP&A module | `$PY -m pytest modules/budgeting_fpa/tests -q -p no:cacheprovider` | **60 passed** |
| Simulation | `$PY -m pytest auto_ontology/server/simulation/tests -q -p no:cacheprovider` | **50 passed** |
| Widgets | `$PY -m pytest auto_ontology/server/widgets/tests -q -p no:cacheprovider` | **43 passed** (closed-set tests updated for the six OPT widgets) |
| Projects | `$PY -m pytest auto_ontology/server/projects/tests -q -p no:cacheprovider` | **25 passed** |
| AI governance | `$PY -m pytest auto_ontology/server/ai_governance/tests -q -p no:cacheprovider` | first run 1 failed / 31 passed (`test_ar01…`: the catalog count 10 → 11 with the new draft advisor); test updated; re-run **32 passed** |
| Metrics | `$PY -m pytest auto_ontology/server/metrics/tests -q -p no:cacheprovider` | **37 passed, 12 skipped** (`test_live.py`: a warehouse not reachable here — pre-existing skips) |
| Work | `$PY -m pytest auto_ontology/server/work/tests -q -p no:cacheprovider` | **87 passed** |
| Packs | `$PY -m pytest auto_ontology/server/packs/tests -q -p no:cacheprovider` | **97 passed** |

Total: **544 passed, 12 skipped, 0 failing** after the one count update. Each suite ran as its own pytest process (two
suites with separate throw-away databases in one process re-use module-level "tables ready" flags; the optimization
conftest resets those it touches so it can share a session with the simulation and widget suites — tested).

## 3. Static checks

| Check | Command | Result |
|---|---|---|
| Ruff (new and touched Python) | `$PY -m ruff check auto_ontology/server/optimization auto_ontology/server/widgets modules/budgeting_fpa/engine auto_ontology/server/ai_governance auto_ontology/server/agents_registry.py auto_ontology/server/projects/service.py auto_ontology/server/__main__.py auto_ontology/server/fpa/scenarios.py auto_ontology/server/fpa/router.py auto_ontology/server/work/permissions.py` | All checks passed |
| Ruff format | `ruff format --check auto_ontology/server/optimization auto_ontology/server/widgets` | formatted (pre-existing unformatted files such as `engine/optimize.py`, `fpa/scenarios.py` keep their style; not reformatted wholesale) |
| TypeScript | `cd frontend && npx tsc --noEmit -p .` | exit 0 |
| ESLint | `npx eslint components/optimization types/optimization.ts components/widgets/WidgetTileInspector.tsx components/widgets/WidgetLibrary.tsx "app/api/optimization/[[...path]]/route.ts"` | exit 0 |
| Prettier | `npx prettier --check` (same files) | all formatted |
| OpenAPI | `$PY -m dev_tools.generate_backend_openapi` | **not committed**: the committed `docs/openapi/backend.json` was already stale on `feat/pp-w01` (regeneration rewrites ~31,000 lines of unrelated routes); regenerate on the integration branch in one commit |

## 4. What the tests prove (by file)

- `modules/budgeting_fpa/engine/tests/test_optimize.py` (13): kernel O1 — infeasible not called proof, verified
  feasible by an independent hand re-application, no all-entities default, deferral never outside the horizon and
  moving every unit, cancellation authority, evidenced opex pool, engine-measured objectives, end-cash objective,
  no-action, bounded/cancelled runs, input validation (NaN/inf/negative/duplicates/closed months), order independence
  and the shared linearisation.
- `auto_ontology/server/optimization/tests/test_flow.py` (10): baseline and hash mandatory, Qarnet horizon and bridge
  truth, registry and eligibility (four-eyes, overlap, evidence), deferral horizon, no-action run, independent
  verification of every option with its control table, a downside scenario revision with three verified options and
  dominance checked, idempotent concurrent solves, staleness, immutable revisions.
- `.../test_work_security.py` (6): submission and decision in Work with SoD, hard-control non-override, acknowledged
  qualifications, idempotency, Project Space audit; scope and tenancy (entity, BU, outsider, another organisation);
  authority per role and the legacy endpoint; the HTTP surface (extra-field refusal, flags 503); the agent pack
  (no model, claims verified, malicious evidence inert); prompts as drafts.
- `.../test_widgets.py` (4): OPT-01…05 and AIOPT-01 equal the run's stored figures, show entity names, refresh writes
  nothing, access on every read, stale marking, switch-off.

## 5. Not executed here (with the gate)

| Item | Why | Gate |
|---|---|---|
| Browser captures of the Optimization Inspector (light/dark, 1440/390) and a11y run | the task forbids dev servers and Docker | screenshot round on the integration stack (list below) |
| Async worker, cancel endpoint, queue retry under load (OPT-043) | not built (synchronous, bounded) | O4 worker POC |
| Ontology links (OPT-062), legacy cutover parity (OPT-066) | O7 / O8 not in scope | their slices |
| SBOM / bundled HiGHS notice (OPT-067) | release evidence | O9 |

**Screens to capture for Qarnet as Hessa Al Mansoori (Head of FP&A)** — sign in as `hessa.almansoori@qarnet.example`,
Planning & Performance → Widget Library (or a dashboard tile):

1. Widget Library → *Scenario Comparison* (PLAN-03) → pop-up → **Optimize**: the inspector header shows the baseline
   label, "FY 10 of 12 months modelled", "Conditional — provisional bridge", "Simulation · verified candidates only".
2. Levers & eligibility tab: the register empty → **Validate** shows blocker "No lever value has an approved
   eligibility record…" (Hessa proposes a record; Omar Farouk, Financial Controller, approves it).
3. With records approved and "Run as a provisional experiment" ticked, objective *Minimum intervention* → **Run**:
   outcome "No action required" (Qarnet's frozen baseline keeps every entity above the AED 6,000 million floor).
4. Objective *Maximise net cash* → **Run**: no action + verified options with net cash at 2027-10, EBITDA change,
   levers moved; "Qualified".
5. With a downside scenario revision pinned (e.g. oil price −25 % on the upstream entity from Jan 2027, made in the
   Scenario Inspector): no action **Blocked — a hard control fails**; *Minimum intervention*, *Protect operating
   performance*, *Maximise net cash* verified; constraint headroom per entity name.
6. Solver & verification tab: method, scipy/HiGHS, statuses, the receipt control by control (Fin group consolidation
   **Not certified**, Ops production min **Not certified**).
7. **Explain trade-offs**: AI Insights from the deterministic pack ("Cannot recommend yet: …").
8. As Priya Raman (analyst): **Submit for review** → task for Hessa; as Hessa: the task in the Task Cockpit
   (`/home?cockpit=<task id>`), and in the inspector **Accept as target input** with the acknowledgement.
9. Widget Library: OPT-01 … OPT-05 and AI Decision Advisor tiles; Project Space → Artifacts & Evidence lists the
   submitted option; Timeline shows the optimization events.
