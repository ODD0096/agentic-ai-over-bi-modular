# Baseline — before the frontend refactor

Measured 24 Nov 2026 on branch `refactor/frontend` at the baseline commit, `frontend/` with `pnpm install --frozen-lockfile`
(run pnpm as `corepack pnpm …`; `corepack enable` needs admin rights on this machine).

## Gates

| Gate | Command (in `frontend/`) | Result |
| --- | --- | --- |
| Type check | `corepack pnpm exec tsc --noEmit` | **pass**, ~42 s |
| Unit tests | `corepack pnpm test:unit` | **pass**: 12 files, 72 tests (13 files / 73 tests once Phase 0 added the example component test) |
| Lint | `corepack pnpm lint` | **fails already: 2 errors, 4 warnings** (see below) |
| Format | `corepack pnpm format:check` | **fails already: 176 files** (see below) |
| Build | `corepack pnpm build` | **pass**, 1 m 32 s; 126 static pages; client chunks 6.5 MB uncompressed (`.next/static/chunks`) |

### Pre-existing lint errors (not caused by the refactor; fix when the file is migrated)
- `components/admin/DesignSystem.tsx:42` — `setState` called synchronously inside an effect (React Compiler rule).
- `components/packs/charts.tsx:2201` — variable reassigned after render completes.
- 4 warnings: unused `w` in `components/widgets/WidgetPicker.tsx:28`, an unused `eslint-disable` in `DesignSystem.tsx:63`, others.

Because lint is already red, the per-phase gate is **"no new errors or warnings vs this list"**, and both errors must be gone
before Phase 8 finishes.

### Pre-existing Prettier drift
176 files fail `prettier --check` (app 73, components 65, lib 32, auth 4, types 1, api 1). Do not mass-format them: a
file is formatted when a slice touches it, so reviews stay readable. Phase 10 requires `format:check` to be green.

### Line endings
The working copy arrived with CRLF in every file; Prettier 3 and CI expect LF. The baseline commit adds
`.gitattributes` (`* text=auto eol=lf`) and stores LF. Without that, `format:check` reports 976 files.

## Measurements (`bash docs/frontend-refactor/measure.sh`)

```text
tsx files:                     452
lines (ts+tsx, excl app/api):  148391
files over 500 lines:          82
files over 1400 lines:         13
'use client' files:            336
axios importers:               1
raw fetch( files (client side): 81
react-query files:             28
requests wrapper importers:    1
headers: in components:        43
inline svg files:              69
inline style={{ count:         558
hex colours in tsx:            310
raw <img> tags:                9
next/image files:              2
module.css files:              61
globals.css lines:             4040
test files:                    12
page.tsx routes:               86
app/api route handlers:        153
dependencies:                  48
devDependencies:               17
```

Corrections to the first inspection: `'use client'` files are 336 across the whole frontend (288 was `app` +
`components` only); the axios `requests` wrapper has 1 direct importer, while the `@/api/*` domain modules have 45.

## Environment facts that affect the work

- The repo folder name contains `&`, which breaks `npm.cmd` and Playwright launched from cmd. Use a junction without it
  (`C:\Users\basil\fpa`) for `npm`/`npx playwright`; `corepack pnpm` and `node` are not affected.
- Docker stack running locally: frontend `:3000`, API `:3001`, ingestion `:3002`, mlflow. The containers were built before
  the refactor. To see a branch's changes run your own `next start` on another port against the shared backend.
- That stack has `QUICK_LOGIN` off and the working copy has no root `.env`, so the Playwright suite cannot sign in until it
  is given the administrator credentials (`AUTO_ONTOLOGY_ADMIN_EMAIL` / `AUTO_ONTOLOGY_ADMIN_PASSWORD` in a root `.env`,
  which `e2e/tests/helpers.ts` reads) or the stack is restarted with `QUICK_LOGIN=1`.
- The production build logs Prisma "authentication failed for `build`" errors while collecting page data; the build still
  succeeds. Not caused by the refactor.
- No `error.tsx`, `not-found.tsx` or `global-error.tsx` exists anywhere in `app/` (Phase 9 adds them).

## Test stack state (24 Nov 2026)

- Smoke suite: **72 of 72 static routes pass** as the test administrator against the `fpa-refactor` stack (frontend :3100).
- API contract: 17 GET endpoints recorded in `api-contract.json` (status + JSON shape). Left out because they are not usable
  baselines on this stack: `/api/home` (catch-all route, needs a sub-path) and `/api/packs/dashboards` (**500**, the Corvane
  catalogue and organisation setup is incomplete: `scripts/corvane_app_setup.py` finds no app connection to copy and
  `scripts/corvane_cockpit_setup.py` fails on the missing `fpa_scope` table).
- Seeded: the Corvane warehouse (53 tables, ~34k rows), eight Corvane accounts, the admin. Not seeded: catalogue ingest, ontology
  terms, Home work, peer documents (the peer step needs an embedding model; the Claude CLI bridge has none).
- The app never reaches network-idle (polling, prefetch): wait for `load` plus visible content, never `networkidle`.

## After Phase 1 (24 Nov 2026)

- `axios` removed; `server-only` added. 20 unit-test files, 109 tests, plus the identity test (8 in `core/http/interceptors`).
- Production build passes; the 72 smoke routes and the API contract pass against the rebuilt app on :3200.
- Lint on the files Phase 1 touched is clean (0 warnings); the repo-wide baseline (2 errors, 4 warnings) is unchanged.
