# Working in parallel (Claude and Gemini)

## Rules that override the root CLAUDE.md

- **No screenshots.** Do not run `e2e/shots.mjs` or `screen_compare`, and do not create `docs/verification/` folders, whatever the root `CLAUDE.md` says about screenshots (owner decision, 24 Nov 2026).

## Which folder to work in (read this first)

- **Gemini works only in** `C:/Users/basil/projects/Agentic-FPA-gemini` (a git worktree on branch `refactor/ui-theme`).
  Open the CLI there, run every command there, and never edit, commit or switch branches in
  `C:/Users/basil/projects/Agentic-FP&A` (Claude's checkout, branch `refactor/frontend`) or in
  `C:/Users/basil/projects/latest-fpa-and-budgeting` (the user's separate, running repo: never touch it).
- **Claude works only in** `C:/Users/basil/projects/Agentic-FP&A`.
- Check before the first edit: `git branch --show-current` must print `refactor/ui-theme` for Gemini.
- Never run `git checkout`/`git switch` to another branch inside your worktree, never `git stash` (the stash is shared between worktrees),
  and never push or merge: the user or Claude merges.

One branch and worktree per track. Never edit the other track's folders. Merge into `refactor/frontend` one branch at a time,
rebasing first; the track that merges second resolves conflicts.

| Track | Agent | Branch | Worktree | Phases |
| --- | --- | --- | --- | --- |
| A | Claude | `refactor/frontend` (+ sub-branches) | `projects/Agentic-FP&A` | 0, 1, 2, 4 |
| C | Gemini | `refactor/ui-theme` | `projects/Agentic-FPA-gemini` | 5, then 6 |

## Gemini's brief (Track C)

Read, in order: `docs/frontend-refactor/README.md`, `phase-05-theme-and-styling.md`, `phase-06-ui-icons-charts.md`,
`frontend/CLAUDE.md`, the root `CLAUDE.md` hard rules (dashboard layout, page frame, motion, one accent colour) and
`.claude/skills/frontier-design-system/SKILL.md`.

**You own:** `frontend/core/theme/**`, `frontend/components/ui/**`, `frontend/components/icons/**`,
`frontend/components/charts/**`, `frontend/components/layout/**`, and the CSS you move out of `frontend/app/globals.css`.

**Do not touch:** `frontend/core/http`, `core/services`, `core/query`, `core/store`, `core/migration`, `config/`, `app/api/**`,
`auth/**`, `proxy.ts`, `package.json` dependency lists (ask Claude to add a dependency; two agents editing the lockfile
conflict), the Python backend.

**Rules**
- **The design must stay exactly as it is, literally.** Do not change, rename, re-value, move or split any existing token or CSS: not `--ff-*`, not the `@theme`/`[data-theme]`/`[data-palette]`
  blocks, not any part of `app/globals.css`, not the `.module.css` files. Read `phase-05` first: the only theme work is one new additive file, `core/theme/shadcn.css`, whose
  variables are **aliases of existing tokens**. No `@mui/*`, no `createTheme`, no generator, no TypeScript theme object, no `shadcn init`.
- **If your branch already rewrote `globals.css` or the tokens (commit `42dc7c6`), undo it**: restore `frontend/app/globals.css`, `frontend/app/layout.tsx`,
  `.claude/skills/frontier-design-system/SKILL.md` from `refactor/frontend`, delete `core/theme/build-tokens.ts`, `tokens.css`, `tokens/*.ts`, `theme.ts`, and the `build-tokens` scripts and
  `tsconfig` exclude it added. Keep nothing that changes a value.
- shadcn dependencies (`class-variance-authority`, `clsx`, `tailwind-merge`, `radix-ui`, `tw-animate-css`), `components.json` and `core/utils/cn.ts` are added by Claude;
  merge `refactor/frontend` to get them. `npx shadcn@latest add <name>` is fine afterwards; if it needs another package, add only that (separate commit, `package.json` + lockfile only).
- Component folder: `Name.tsx`, `index.ts`, `Name.module.css`, `Name.test.tsx`; no catch-all barrel.
- Keep the SPDX header on every file; run `corepack pnpm exec prettier --write <files>`.
- Use `corepack pnpm`, not `pnpm`; run npm/Playwright from the junction `C:\Users\basil\fpa` (the `&` in the folder name breaks cmd).
- Each commit passes `tsc --noEmit`, `test:unit`, `build`, with no new lint errors (baseline: 2 errors, 4 warnings, see `baseline.md`).
- Move components with a temporary re-export left at the old path, so Claude's service work never breaks on a missing import;
  the old path is deleted in Phase 10.
- No screenshots (owner decision): prove "the look did not change" with the token-parity test and by not editing component CSS beyond the phase.
- Commit messages: concise, imperative, no `Co-Authored-By` trailer (repo rule).

## Shared test stack
Docker project `fpa-refactor` (containers `fpar-*`): frontend :3100, backend :3101, Postgres :5433, Claude CLI bridge :8787.
The frontend container is the **old** build. To see a branch's changes run your own `next start`/`next dev` on another port
(Claude 3200, Gemini 3300) with `PYTHON_API_URL=http://127.0.0.1:3101`, and set `ECL_URL` for the e2e scripts. Only one agent
restarts or rebuilds the Docker stack at a time.
