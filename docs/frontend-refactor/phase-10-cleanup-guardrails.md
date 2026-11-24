# Phase 10 — Cleanup, dependencies, comments, READMEs, guardrails

**Goal:** remove what is no longer used and make the new structure impossible to drift from.

## Dependencies

Run `pnpm dlx knip` (unused files, exports, dependencies) and confirm each removal with `pnpm build` + tests.
Candidates seen during inspection (verify, do not trust):

| Package | Finding |
| --- | --- |
| `axios` | removed in Phase 1 |
| `y-prosemirror` | 0 direct imports — check whether Tiptap collaboration needs it as a peer |
| `@svgr/webpack` | 0 imports but used by the turbopack rule in `next.config.ts` — **keep** |
| `dotenv` | used by `next.config.ts` / `prisma.config.ts` to read the root `.env` — keep unless `config/env.ts` replaces it |
| `vite` | dev dep for vitest — keep if vitest needs it, else remove |
| `ts-morph` | used by `scripts/generate-openapi.ts` — keep as dev dep |
| `dayjs` | 1 import — replace with `Intl` via `core/i18n/format` and remove |
| `jose` | server auth — keep |
| `pg`, `@prisma/*`, `better-auth*` | BFF — keep |
| `@nvidia/foundations-react-core` | wrapped in Phase 6 — keep |

Also remove: unused files and exports reported by knip, empty folders (`adapters/`, `assets/`, `common/`, `api/`,
`contexts/`, `enums/` UI enums), the re-export shims left by earlier phases.

## Comments
- Delete narration and change-log comments (dated screen-audit notes, "owner said …" history, step-by-step
  descriptions of obvious code). Keep: SPDX headers, comments that explain *why* a non-obvious choice exists
  (security, a backend quirk, a browser bug), and JSDoc on exported service/ui APIs.
- Owner decisions that constrain behaviour move to the feature README (one place), not repeated in code.
- Do this per folder with review; it is easy to delete a load-bearing explanation.

## READMEs
Every folder under `frontend/` (except leaf component folders, whose `index.ts` + test document them) has a
`README.md`:
1. **Purpose** — what lives here.
2. **Structure** — the layout and naming.
3. **Rules** — what may import this, what it may import.
4. **Why** — the benefit of organising it this way.
5. **How to add** — the steps for a new item (a new service, a new ui component, a new string, a new token).

`frontend/README.md` is rewritten as the entry point (it currently describes a Turborepo/`python/` setup that does not
match the repo) with the architecture diagram from the master plan.

## Guardrails (ESLint + CI)
- `no-restricted-imports` / `eslint-plugin-boundaries`: `core/http` only from `core/services`; `features/x` not from
  `features/y`; `components/ui` never imports `features` or `core/services`; `server-only` modules never from client
  files.
- `no-restricted-syntax`: `fetch(` outside `core/http`; `axios`; hex colour literals in TSX; `style={{` with literal
  design values; `queryKey: [` outside `core/query/keys.ts`.
- `react/jsx-no-literals` (or i18next plugin) as error, with the agreed allow-list.
- Stylelint for module CSS: `color-no-hex`, `declaration-property-value-disallowed-list` for raw px on spacing
  properties, logical properties preferred.
- CI: `build-tokens --check`, `check-messages`, `knip` (no new unused deps), component folder convention check
  (`components/ui/*/` has the 4 files).
- Update `frontend/CLAUDE.md`, `.cursor/rules/`, `.coderabbit.yaml` (review rules) and
  `.claude/skills/frontier-design-system` to the final conventions.

## Acceptance
- [ ] knip clean; `package.json` reviewed line by line with a reason for each dependency in `docs/frontend-refactor/dependencies.md`.
- [ ] All guardrail rules on as errors, CI green.
- [ ] READMEs present; `frontend/README.md` accurate.
- [ ] Final metrics in `baseline.md` (after column) next to the Phase 0 numbers.
