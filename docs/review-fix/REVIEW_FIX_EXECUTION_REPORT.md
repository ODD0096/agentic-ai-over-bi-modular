# Review-fix execution report — Steps 01–04 (master fix prompt, deliverable 7)

Branch `feat/pp-w01` (worktree `~/tools/auto-ontology-pp`), 13 Nov 2026. Packages built in parallel worktrees and merged
here: `feat/pp-agents` (Step 03), `feat/pp-projects` (Step 04), `feat/pp-widgets` (Step 02).

## Owner decisions executed (12–13 Nov 2026)

1. The legacy Budgeting & FP&A experience is switched off (`FF_LEGACY_FPA_UI`, default off) and deprecated; its
   workspaces, ProjectSpaces, project templates W01–W07 and loose tasks are retired on the demo store with exact
   restore (tested). Nothing deleted. See `docs/migration/FPA_LEGACY_DEPRECATION.md`.
2. Planning & Performance is rebuilt from the specs around one process: a new W01 template `pp_w01_annual_budget`,
   published for Qarnet and Cedarline; one project created through the new wizard (pr-00018).
3. Every spec approved by the owner; open decisions taken with the recommended option: platform-store tables instead of
   Alembic (the live stack checks the Alembic revision at start-up), no Dagster yet (plain recorded pipeline), Widget
   Library visible to analysts and admins, publication under the existing approval policy, evidence hashes kept.

## PR-by-PR (commits on this branch)

| PR | Content | Commits |
|---|---|---|
| PR-0 | engine capability map, official forecast readiness, provenance tiers | `6d0aa228`, `bdb3a759` |
| PR-1 | chat-only SQL, tool policy, scope re-checks, widget cache/share, tenant isolation | Step 03 merge, Step 04 `9babd241`, Step 02 `3b9e5ec6` |
| PR-2 | immutable prompt revisions, pinning, no silent fallback, idempotency hash, honest audit | Step 03, Step 04, merge fix `e6082b75` |
| PR-3 | source → ETL demonstrated, negative finance checks, readiness states | `604bbffb`, `8b2cc6c8`, `6d0aa228` |
| PR-4 | legacy switch-off, aliases, widget registry and governance | `9ad524af`, `fbccada9`, Step 02 merge `11361c58` |
| PR-5 | one canonical wizard, project lead, start vs certification, audit-first Project Space | Step 04 merge `e6082b75` |
| PR-6 | tests, browser review rounds 1–4 with fixes D-1…D-18 | `e792552c`, `de7da80f`, `d2a0fd72`, `97982d96`, `db27dda7`, `3864b8bb`, `66150041`, `45635017` |

## Tests actually run (final, on the integrated branch)

```
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432 pytest \
  auto_ontology/server/{widgets,projects,ai_governance,work,packs,metrics,predict}/tests \
  auto_ontology/server/tests/test_fpa_{legacy_switch,forecast_readiness,provenance}.py \
  auto_ontology/server/tests/test_route_coverage.py auto_ontology/data_ops/tests scripts/step01/tests \
  modules/budgeting_fpa/engine/tests modules/budgeting_fpa/tests modules/_platform
→ 578 passed, 11 failed, 12 skipped (13 min)
```

The 11 failures were all `modules/budgeting_fpa/tests/test_fpa_dashboards.py`: they test the legacy provider
dashboards, switched off by default. That file now runs with the rollback flag on (its tile computations are still
served through the widget registry) → **14 passed**. Net: **589 passed, 0 failed, 12 skipped.**

Frontend: `tsc --noEmit` clean; eslint/prettier clean on every touched file. `pnpm build` not run.

Browser: 30 screenshots in four review rounds (`docs/ui/screens/pp-w01/EVIDENCE.md`), desktop and 375 px; 18 review
defects found, all fixed (two real bugs: the shared pop-up head let content slide under it; the wizard re-planned
forever; one grounding bug: AED shown as $).

Not run: `docs/openapi/backend.json` regeneration (stale since before this work), Playwright suites, `pnpm build`.

## Closure

`REVIEW_CLOSURE_MATRIX_01_04.md`: 60 rows — FIXED_TESTED or VERIFIED_EXISTING for everything in scope; the
DEFERRED_WITH_EXPLICIT_GATE rows belong to later steps (Task Cockpit, redirects, new dashboards, physical retirement,
AI task suggestions, composer wiring). No row is BLOCKED.

## GO / NO-GO

**GO** for the next specs (Scenario Simulation Engine, Decision Optimization Engine) on this branch. **NO-GO** for
merging into `feat/budgeting-fpa` without the owner: another session works there with uncommitted changes, and the
retirement already changed the shared demo store. Remaining risks: data is `DIRECT_WAREHOUSE_FIXTURE` (certification
not available), no released FY2026 outlook, Docker VM memory pressure (cap extra containers).
