<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

@AGENTS.md

## Frontend Rules

The frontend is being refactored phase by phase: see [`docs/frontend-refactor/`](../docs/frontend-refactor/README.md).
Rules marked **(target)** apply to new and migrated code now; legacy code that has not been migrated yet is not
a violation, and is moved when its slice runs (Phase 8). Do not mix: a file is either migrated fully or left alone.

- **No screenshots (owner decision, 24 Nov 2026)**: do not take, compare or commit screenshots for frontend work, and do not create `docs/verification/` folders. This overrides the root `CLAUDE.md` rule "Screenshots of every screen change". Verify with `tsc`, `corepack pnpm test:unit`, `corepack pnpm build` and the Playwright smoke suite (`e2e/tests/smoke-routes.spec.ts`).
- **Next.js 16**: Has breaking changes from prior versions. Read `node_modules/next/dist/docs/` before writing Next.js-specific code. See `frontend/AGENTS.md` for details.
- **Formatting**: Prettier. **After editing ANY frontend file, ALWAYS run `corepack pnpm format` (or `cd frontend && npx prettier --write <file>`) to auto-format it.** CI will reject unformatted code. Files are LF (`.gitattributes`).
- **Linting**: ESLint. Fix all lint errors; do not disable rules without a comment explaining why.
- **Components**: Arrow function components. No class components.
- **Types**: TypeScript strict mode. No `any` without a comment.
- **Imports use aliases, never `../`** (enforced by ESLint). `@core/*` (http, services, query, store, i18n, theme, access, utils), `@config/*`,
  `@components/*`, `@features/*`, `@lib/*`, `@hooks/*`, `@test/*`, and `@/*` for everything not yet moved (`common`, `api`, `types`, `enums`, `app`, `auth`).
  Same-folder siblings (`./x`) are fine; stylesheets and SVGs keep their relative path. Add an alias in `tsconfig.json`, `vitest.config.ts` and `components.json` together.
- **Calling the backend (target)**: components never call `fetch`, never build URLs, never set headers. A component uses a hook
  (`useX` / `useXMutation`), the hook uses a service in `@core/services`, the service uses `@core/http`, endpoints and the API version
  live in `@config/api`. A service throws an `ApiError`; it never returns `{ error: true }`. The top-level `api/` folder and axios are gone. Legacy screens that still branch on `res.error` call a transitional `*Settled` facade (`core/services/legacy.ts`, grep `Settled`) until their feature slice moves to `try/catch` or a hook (Phase 8). The feature-local `components/*/api.ts` files with their own fetch wrappers (`fpa`, `work`, `projects`, `tasks`) move to services in Phase 8.
- **Generic components (target)**: one folder per component in `components/ui/<Name>/` with `Name.tsx`, `index.ts`,
  `Name.module.css`, `Name.test.tsx`. Import from the folder (`@/components/ui/Button`); no catch-all barrel. **Until
  migrated**: `common/` holds the shared components.
- **Styling (target)**: Tailwind utilities for layout and composition only; a component's own design (surfaces, states, variants,
  animation) goes in its `.module.css`; every colour, radius, shadow, font and motion value comes from the existing design tokens in `app/globals.css` (`--ff-*`), which must **not be changed, renamed or moved**; new shadcn components reach them through the alias variables in `core/theme/shadcn.css`. No hex colours, no arbitrary Tailwind values, no inline `style` except a runtime value passed through a CSS
  variable. **Until migrated**: Tailwind and the existing `.module.css` files, with values from `app/globals.css` variables.
- **Pages (target)**: `page.tsx` is thin and a server component by default; data comes from a service; `'use client'` only on the
  leaf that needs state or browser APIs.
- **Text (target)**: no user-facing string literal in TSX; use `t()` from `core/i18n`, numbers, money and dates through its formatters.
- **State (target)**: server data in TanStack Query, UI and session state in a Zustand store (`core/store`), filters in the URL.
- **Roles and permissions (target)**: use the enums and `<Can>` / `useCan` from `core/migration/access`, never role or resource strings.
- **Enums and types**: types go in `/frontend/types` (domain types next to their service once migrated); enums in `/frontend/enums`
  (until migrated).
- **Dashboards**: every default dashboard uses the ECL Narrator layout through `components/packs/PackDashboard.tsx` — a hard rule; read "Hard rule: the default dashboard layout" in the root [`CLAUDE.md`](../CLAUDE.md) before touching any dashboard screen.
- **Folders**: every folder has a `README.md` (purpose, structure, rules, why, how to add). Update it when you change the folder.
- **Comments**: explain _why_, never narrate _what_. Keep the SPDX header.
