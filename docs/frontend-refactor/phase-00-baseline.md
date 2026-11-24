# Phase 0 — Baseline and safety net

**Goal:** be able to prove after every later step that nothing broke and nothing looks different.

## Tasks

1. **Version control.** The working copy at `projects/Agentic-FP&A` is not a git repository. Clone or re-attach it to
   the real remote (ask the owner which), check `git worktree list` / `git branch -a` for parallel work, and create
   branch `refactor/frontend` from `main`. Do not start any edit without this.
2. **Record the baseline** in `docs/frontend-refactor/baseline.md`:
   - `pnpm build` output (route table, first-load JS per route), build time.
   - `pnpm lint` warning/error counts, `tsc --noEmit` result, `pnpm test:unit` result.
   - The counts in the master plan's "Why" table (re-run the greps; keep the commands in the file so later phases
     can re-measure the same way).
3. **Test tooling for components** (needed for the `Name.test.tsx` convention):
   - add `vitest.config.ts` (environment `jsdom` for `*.test.tsx`, `node` for `*.test.ts`; alias `@/`), plus
     `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom` as dev deps;
   - `test/setup.ts` with jest-dom matchers and a `renderWithProviders()` helper (QueryClient, i18n, theme — the
     helper grows as Phases 3/5/7 add providers);
   - the existing 12 tests must still pass. `vitest.shims.d.ts` references `@vitest/browser-playwright`: check
     whether anything uses browser mode; keep it only if so.
4. **Smoke suite.** `e2e/tests/smoke-routes.spec.ts`: for every `page.tsx` route (86, list them from
   `find frontend/app -name page.tsx`; dynamic segments with one fixture id) — signed in as the test admin, assert
   HTTP 200, no error boundary, no console error, main landmark visible. Tag `@smoke`.
5. **BFF contract snapshot.** `e2e/tests/api-contract.spec.ts`: for the GET routes under `app/api/**` the UI uses
   most (list from the network log of the smoke run), record status + JSON shape (keys and types, not values).
   Later phases must not change these shapes.
6. **Visual baseline.** `docs/verification/<date>-frontend-refactor-baseline/before/` with `e2e/shots.mjs` for the
   smoke route list, light and `THEME=dark`, plus the Arabic variant of Home, a dashboard, chat, admin.
7. **Rules update.** Rewrite `frontend/CLAUDE.md` "Frontend Rules" to the conventions in the master plan
   (styling rule, API layer rule pointing at `core/services`, component folder convention, i18n rule). Mark the old
   rules "until migrated" where code still follows them, so nobody is told off for legacy files.

## Acceptance

- [ ] Branch exists; baseline commit contains only `docs/frontend-refactor/*`, test config and the new specs.
- [ ] `baseline.md` filled with real numbers and the commands that produced them.
- [ ] Smoke + contract specs pass against the unchanged app.
- [ ] `before/` screenshots taken (local only: git-ignored, not committed).
- [ ] A sample `components/ui/__example__/Example.test.tsx` renders with `renderWithProviders` and passes (deleted
      in Phase 6 once real component tests exist).

## Not in scope

Any change to application code.
