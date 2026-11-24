# Frontend refactor — master plan

Status: **draft for review**. No code has been changed yet. Each phase lives in its own file in this folder and is
written so one implementation session can pick it up, do it, and prove it with the phase's acceptance checks.

## Why

The frontend (`frontend/`, Next.js 16, React 19) works but is not unified:

| Concern | Today (measured 24 Nov 2026) |
| --- | --- |
| Size | 453 `.tsx` files, ~129k lines; 14 files over 1,400 lines (`components/packs/charts.tsx` 3,751) |
| Calling the backend | three ways: `api/requests.ts` (axios, 19 importers), raw `fetch()` in ~70 client files, TanStack Query in 28 files; 44 components set their own `headers` |
| Mutations | 47 `requests.post/put/delete` calls, 0 `useMutation`; nothing invalidates caches in a uniform way |
| State | 2 React contexts, no client store; personalisation/theme/sidebar state spread over `useState` and cookies |
| Styling | `app/globals.css` 4,040 lines holding feature styles; 61 `.module.css`; Tailwind in ~100 files; 558 inline `style={{}}`; 310 hex colours in TSX |
| i18n | no message catalogue. `components/i18n/ArabicLayer.tsx` walks the DOM and translates English text at runtime (server-side, cached); `lib/i18n/lang.ts` is 5 lines |
| RBAC / ACS | `enums/auth.ts` (`Role`), `auth/access.json`, `auth/auth-access.ts`, `auth/permissions.ts` — hard-coded on the frontend, should come from the backend |
| SVG / charts | 70 files with inline `<svg>`; charts hand-drawn in `components/packs/charts.tsx` and `components/ResultChart/` |
| Next.js | 288 `'use client'` files; data fetched mostly on the client; 2 uses of `next/image`, 9 raw `<img>` |
| Tests | 12 unit test files; no vitest config, no React Testing Library |

## What must not change

1. **The backend.** The Python API (`auto_ontology/`, `orchestration/`, `workers/` …) is out of scope.
2. **The BFF contract.** `frontend/app/api/**` (153 route handlers), `frontend/auth/**`, `frontend/proxy.ts`,
   `frontend/prisma/**` are the server layer that sits between the browser and Python. Their URLs, request and
   response shapes, auth and permission checks stay exactly as they are. Allowed changes there: import paths
   (e.g. enums moved into `core/migration`) and swapping their outbound call to the shared server HTTP primitive
   **with identical behaviour** (Phase 1).
3. **The look and feel.** Same Linear-style palettes (dark default, light, `custom` brand palette), Inter Tight /
   Geist / IBM Plex Sans Arabic, same layouts. Verified without screenshots (owner decision, 24 Nov 2026): the generated token CSS must equal the original custom properties (Phase 5 parity test), and component CSS only changes where a phase says so.
4. **The dashboard hard rule** in the root `CLAUDE.md`: every default dashboard renders through
   `components/packs/PackDashboard.tsx` (ECL Narrator layout).
5. **Arabic / RTL** and the reader's display currency keep working at every step.

## Decisions taken

| Topic | Decision |
| --- | --- |
| HTTP | **Native `fetch`**, one client in `core/http`. axios is removed. Works in server components, route handlers and the browser; supports streaming and Next cache tags. |
| State | **TanStack Query for server state, Zustand for client (UI/session) state.** Context only for dependency injection (providers), never for state that changes often. |
| Styling | **The current design is kept literally: no existing token, value or CSS rule is changed, renamed, moved or cleaned up.** shadcn/ui components (Tailwind 4) are added on top and styled to match the components they replace, through a thin alias file (`core/theme/shadcn.css`) that points shadcn's semantic variables at the existing tokens. No theme framework, no TypeScript theme object, no generator, no MUI. No hex colours, no inline styles (except truly dynamic values such as a computed width, which go through a CSS variable). |
| RBAC / ACS | Moved into `core/migration/access/` behind one facade; later the facade switches to a backend fetcher without callers changing. |
| i18n | One provider, typed keys, `en` / `ar` catalogues per feature. Runtime DOM translation is phased out for interface text. |
| Execution | Foundations are horizontal (Phases 0–7); features are then migrated as vertical slices (Phase 8) so the app keeps working between slices. |

## Target structure

```text
frontend/
  app/                      routes only: page.tsx, layout.tsx, loading.tsx, error.tsx, route handlers (app/api unchanged)
    fonts/                  local font files (if we self-host, Phase 9)
  config/
    api.ts                  API base URLs, version, typed endpoint map
    env.ts                  zod-validated env (public + server)
  core/
    http/                   the one HTTP client: client.ts, server.ts, errors.ts, interceptors/, stream.ts
    services/               one folder per domain: <domain>.service.ts (+ types); the only callers of core/http
    query/                  queryClient, queryKeys factory, shared hooks helpers
    store/                  Zustand stores (ui, preferences, session)
    i18n/                   provider, messages/{en,ar}/<feature>.json, formatters, rtl
    theme/                  shadcn.css (aliases onto the existing tokens, adds no value), tokens.guard.test.ts
    migration/access/       Role, resources, actions, access map, getAccessPolicy() facade
  components/
    ui/<Name>/              generic design-system components: Name.tsx, index.ts, Name.module.css, Name.test.tsx
    icons/                  one icon registry (SVG files + <Icon name=…/>)
    charts/                 one chart library (LineChart, BarChart, …) driven by tokens
    layout/                 app shell: NavRail, AppTopBar, Breadcrumbs, SidePanel
  features/<domain>/        feature code: components/, hooks/, <domain>.module.css, README.md
  public/
    brand/  images/  icons/ static assets only
  types/                    shared types (domain types live next to their service)
```

Every folder gets a `README.md`: what lives here, how it is organised, the rule that keeps it clean, and why
(Phase 10, but each phase writes the README of the folders it creates).

## Import aliases (owner decision, 24 Nov 2026)

One alias per layer, no `../`: `@core/*`, `@config/*`, `@components/*`, `@features/*`, `@lib/*`, `@hooks/*`, `@test/*`, and `@/*` for the rest.
Defined in `tsconfig.json`, `vitest.config.ts` and `components.json`; the no-`../` rule is in `eslint.config.mjs`.

## Layer rules (enforced by ESLint in Phase 10)

```text
app/(page)  →  features/*  →  components/ui, components/charts, components/icons
                 │
                 └→ hooks (useX / useXMutation)  →  core/services  →  core/http  →  config/api
```

- A component never imports `core/http`, never calls `fetch`, never builds a URL, never sets headers.
- A page (`page.tsx`) is thin: it reads params, calls a service (server) or renders a feature that uses a hook
  (client), and renders. No business logic, no styling beyond layout.
- `features/a` does not import `features/b`; shared things move to `components/` or `core/`.
- No user-facing string literal in TSX; every string goes through `t()`.
- No hex colour or raw px design value in TSX or CSS modules; use tokens.

## Phases

| # | Phase | Risk | Depends on |
| --- | --- | --- | --- |
| 0 | [Baseline and safety net](./phase-00-baseline.md) | low | — |
| 1 | [API config and the one HTTP client](./phase-01-http-client.md) | medium | 0 |
| 2 | [Service and query layer](./phase-02-services-and-queries.md) | medium | 1 |
| 3 | [Client state (Zustand)](./phase-03-state.md) | low | 0 |
| 4 | [RBAC / ACS migration package](./phase-04-access-migration.md) | low | 0 |
| 5 | [Theme tokens and styling system](./phase-05-theme-and-styling.md) | medium | 0 |
| 6 | [Generic UI components, icons, charts](./phase-06-ui-icons-charts.md) | medium | 5 |
| 7 | [Localisation provider](./phase-07-i18n.md) | medium | 0 |
| 8 | [Feature migration — vertical slices](./phase-08-feature-slices.md) | high (volume) | 1–7 |
| 9 | [Next.js platform: rendering, caching, assets, fonts](./phase-09-nextjs-platform.md) | medium | 2, 8 (per slice) |
| 10 | [Cleanup, dependencies, comments, READMEs, guardrails](./phase-10-cleanup-guardrails.md) | low | 8 |

Phases 3, 4, 5, 7 only depend on Phase 0 and can run in parallel with 1–2 if wanted.

## Definition of done (every phase, every slice)

- `pnpm lint`, `pnpm exec tsc --noEmit`, `pnpm test:unit`, `pnpm build`, `pnpm format:check` all pass.
- Smoke suite (Phase 0) passes: every listed route renders, signs in, loads data.
- **No screenshots** (owner decision, 24 Nov 2026: too slow and too many tokens). Do not run `e2e/shots.mjs` or `screen_compare`, and do not create
  `docs/verification/` folders for this refactor. The look is protected by the token-parity test (Phase 5), the unchanged module CSS, and the smoke suite.
- The existing Playwright suite (`e2e/tests/*.spec.ts`) passes for the touched area.
- No change in `app/api/**` behaviour (the API contract tests from Phase 0 pass).
- The phase's own acceptance checklist is ticked in its file.
- One commit (or a small series) per phase/slice, so any step can be reverted alone. Repo rule: concise imperative
  commit messages, **no `Co-Authored-By` trailers**, branch from `main`.

## Existing rules this plan keeps

The hard rules in the root `CLAUDE.md` (default dashboard layout, fit-and-scroll page frame, liquid hover, liquid
motion, dotted numbers, one accent colour) and the project skill `.claude/skills/frontier-design-system/SKILL.md`
describe the look this refactor must keep. Their tokens (`--ff-*`, `--ff-series-1…8`, `--ff-page-*`, `--ff-dvh`,
`--ios-spring`, `--ff-liquid*`) stay exactly where they are (Phase 5 only aliases them). The components they name
(`PackDashboard`, `DashboardSwitcher`, `AnalyseModal`, `InsightModal`, `PageTransition`, `PopupMotion`, `DotNumber`)
move only as a whole and keep their behaviour. When a file path in those rules changes, update the rule's path in
the same commit.

## Implementation notes for the implementing model

- Next.js 16 has breaking changes: read `frontend/node_modules/next/dist/docs/` for anything Next-specific
  (caching, `proxy.ts`, `'use cache'`, fonts, images) before writing it. Do not rely on memory of Next 13–15.
- Run `pnpm format` after edits (CI rejects unformatted code).
- Keep SPDX licence headers on every file; they are not "comments to remove".
- When a phase uncovers something this plan got wrong, update the phase file in the same commit.
