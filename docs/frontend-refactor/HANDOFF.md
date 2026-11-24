# Handoff: where the frontend refactor stands

Read this first in a new session, then `README.md` (the master plan) and the phase files. Written 24 Nov 2026.

## The goal (the owner's words, condensed)
Unify and clean `frontend/` (Next.js 16) without touching the backend or the look: one way to call the backend, services, state, an access (RBAC) package, localisation, a theme mechanism, components in their own folders (`.tsx`, `index.ts`, `.module.css`, `.test.tsx`), thin pages, a README per folder, no magic strings, no AI-style comments. **Visible structure matters to the owner**: they said they "don't see great changes", so work in complete vertical slices (Phase 8), not more invisible layers.

## Owner decisions that bind every change
- **The design stays exactly as it is, literally.** Do not change, rename, move or re-value any token or CSS (`--ff-*`, `app/globals.css`, the 61 `.module.css`). The theme mechanism is only `core/theme/shadcn.css`: variables that alias existing tokens (Gemini built it, merged). shadcn/ui components are restyled to match the old ones. No MUI, no `createTheme`, no generator, no `shadcn init`. Known trap: `secondary`, `foreground`, `brand` collide with the original tokens (original wins), so shadcn `bg-secondary` is wrong; see `phase-05`.
- **No screenshots, ever** (too slow and costly). Verify with `tsc`, unit tests, `build`, and Playwright.
- **HTTP is native `fetch`**, one client (`core/http`). **State**: TanStack Query for server data, Zustand for UI. **Tailwind stays**; bespoke design goes in `.module.css`.
- **Imports use aliases, never `../`** (lint-enforced): `@core`, `@config`, `@components`, `@features`, `@lib`, `@hooks`, `@test`, and `@/` for the rest.
- `app/api/**`, `auth/`, `proxy.ts`, `prisma/` are the BFF and count as backend: frozen. `auth/access.json` must stay put (the Python generator reads it).
- Commits: concise imperative, **no `Co-Authored-By`** (the repo's rule). Never commit screenshots.

## Repository and branches
- Local repo `C:\Users\basil\projects\Agentic-FP&A` (the `&` breaks `npm`/Playwright under cmd: use the junction `C:\Users\basil\fpa` for them).
- GitHub: `https://github.com/ODD0096/agentic-ai-over-bi-modular` (private; the owner's login is `ODD0096`). Branches: `main`, `refactor/frontend` (my work), `refactor/ui-theme` (Gemini, worktree `C:\Users\basil\projects\Agentic-FPA-gemini`).
- `main` = `refactor/frontend` = `abd62a3` (Phases 0 to 4 and the preferences store). Push both with `git branch -f main refactor/frontend && git push origin main refactor/frontend`, after checking Gemini overlap (below).
- **Never touch** `C:\Users\basil\projects\latest-fpa-and-budgeting` (the owner's other repo and running stack).

## Status by phase
| Phase | State |
| --- | --- |
| 0 Baseline | done (screenshots dropped) |
| 1 HTTP client | done: `core/http`, `config/api.ts`, axios removed |
| 2 Services/queries | done: 22 services in `core/services`, the old `api/` is gone. Big legacy screens use the **transitional** `*Settled` facades (`core/services/legacy.ts`, `grep Settled`). 128 raw `fetch` calls remain: `fetch-inventory.md` |
| 3 State | partly: `core/store` preferences store (theme, zoom, text, language) wired. Other `localStorage` uses move with their slices |
| 4 Access | done: `core/migration/access` (+ `MIGRATION.md`) |
| 5 Theme | done (Gemini): `core/theme/shadcn.css` + token guard test |
| 6 UI/icons/charts | **Gemini, in progress**: ~264 uncommitted files in `components/ui|icons|charts|layout|motion`, **no page uses them yet** |
| 7 i18n | **started, uncommitted** (see below) |
| 8 Feature slices | **started with `features/tags`, uncommitted** |
| 9 Next.js platform, 10 cleanup | not started |

## In progress, uncommitted in `refactor/frontend` (verify with `git status`)
Slice 1, Settings → Tags, rebuilt in the target structure, plus the i18n infrastructure it needs.
- `frontend/features/tags/`: `index.ts`, `paths.ts`, `utils/tagItemPath.ts`, `hooks/{useTagsList,useTagActions,useTagDetail}.ts`, `components/{TagsScreen,TagsList,TagsTable,TagNameDialog,DeleteTagDialog,TagDetail,TaggedItemsTable,TaggedByCell,TagAuthorCell}/`, `README.md`. `app/settings/tags/page.tsx` is now thin; the old `TagsSettingsView.tsx`/`TagDetailView.tsx` are deleted.
- `frontend/core/i18n/`: `config.ts`, `request.ts` (cookie `ecl_lang`, no locale in URLs), `messages.ts` (NAMESPACES `common`, `tags`), `messages/{en,ar}/{common,tags}.json`, `global.d.ts` (typed keys), `messages.test.ts` (parity). `next-intl` is installed.
- Wiring: `next.config.ts` uses `createNextIntlPlugin('./core/i18n/request.ts')`; `app/layout.tsx` wraps in `NextIntlClientProvider`; `test/renderWithProviders.tsx` and `test/messages.ts` provide English messages to tests; `common/GlobalSearchResults.tsx` imports `tagPath` from `@features/tags/paths`.
- At the last check `tsc` was clean and the message parity test passed. **Not yet done:** the slice's own tests may be incomplete (`tagItemPath.test.ts`, `TagAuthorCell.test.tsx`), a `core/i18n/README.md`, then **build and run the browser checks** (`tags-flow` is the key one: it clicks "Create New Tag", "Type Tag Name", "Create", `Actions for <name>`, "Rename Tag", "Save", "Delete Tag"; the English text must stay identical). Note the Create/Rename/Delete controls are now under `<Can>`, so viewers no longer see them (intentional); the controls appear once the session loads.
- Then update the phase files (3, 4 done; 7 and 8 progress), commit, check Gemini overlap, push.

## Next steps
1. Finish and verify the tags slice (above), commit, push.
2. Repeat the slice approach for the other Settings screens (zones, connections, rules, users/groups, API tokens, semantic-input), then Terms, Data, Exploration, Admin, Chat, Packs/FP&A. Each slice: feature folder, thin page, hooks, messages en+ar, `<Can>`, services (drop `*Settled` there), README, tests.
3. **Gemini**: it must commit, `git merge main`, then swap `@/common/*` imports for `@components/ui/*` inside the slice files. Until pages use its components the owner sees nothing from it. Its brief is `PARALLEL.md`. It touches only `components/{ui,icons,charts,layout,motion}`, `common/`, `core/theme`, the skill doc; never `package.json`, `app/api`, `core/http|services|query|store|migration|i18n`.
4. Phase 9 (server components and prefetch, `loading.tsx`/`error.tsx`, `next/image`, fonts, lazy-load heavy libraries) and Phase 10 (knip, comments, folder READMEs, lint guardrails).

## Gemini overlap check before every push
`G=C:/Users/basil/projects/Agentic-FPA-gemini; (git -C $G diff --name-only HEAD; git -C $G ls-files --others --exclude-standard) | sort -u > gem.txt; git diff --name-only main HEAD | sort -u > mine.txt; comm -12 gem.txt mine.txt` must print nothing. Never run git commands that change Gemini's worktree or stash.

## The test environment (not in the repo)
- Isolated Docker project `fpa-refactor` (containers `fpar-*`): frontend `:3100` (an **old** image), backend `:3101`, ingestion `:3102`, Postgres `:5433`. Started with `docker compose -f docker-compose.yml -f docker-compose.refactor.yml up -d auto-ontology auto-ontology-frontend`. The owner's own stack (`fpa-*` on 3000 to 3002, 5432) must never be touched. Root `.env` (gitignored) was generated from `.env.example`; quick sign-in is on.
- The Claude CLI bridge for the AI models: `node dev_tools/claude-cli-bridge/server.mjs` from `C:\Users\basil\projects\Agentic-AI-over-BI\Agentic-AI-over-BI`, with `CLAUDE_BRIDGE_PORT=8787` and the token from `.env` (`CLAUDE_BRIDGE_TOKEN`). The chat composer is hidden on this stack (no semantic layer built); Corvane catalogue/ontology/peer documents are not seeded (needs an embedding model).
- **To test a change**: stop whatever listens on `:3200`, `cd frontend && corepack pnpm build`, start `PYTHON_API_URL=http://127.0.0.1:3101 APP_URL=http://localhost:3200 NODE_ENV=production QUICK_LOGIN_PRODUCTION_BUILD=1 corepack pnpm exec next start -p 3200`, then from the junction `C:\Users\basil\fpa\e2e`: `$env:ECL_URL='http://localhost:3200'; npx playwright test smoke-routes api-contract tags-flow service-flows preferences-flow --workers=4`. All 80 passed at `abd62a3`. `/api/me/profile` answers 500 for the test admin with or without the refactor (the specs allow it).
- Commands: `corepack pnpm exec tsc --noEmit`, `corepack pnpm exec vitest run`, `corepack pnpm exec prettier --write <files>`, `corepack pnpm lint`. Baselines: lint 2 errors and 4 warnings (existing), Prettier 176 unformatted files (existing). Do not add to either: after a bulk change run the drift check (files clean at `HEAD` that are unformatted now) and format only those.
- Practical: write files with the Write tool, not shell heredocs with quotes (the shell rejects them); do codemods as a script file in the scratchpad. A `[[x]]` is not needed here.
