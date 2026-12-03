# Upstream sync: ayoubse/Agentic-AI-over-BI

This repo is a cleaned copy of Ayoub Selmani's `ayoubse/Agentic-AI-over-BI` (private). His work is brought in by hand,
without screenshots and other unneeded files. This file records each sync so the next one starts from the right
commit.

## Sync log

| Date        | Upstream range       | Upstream PRs | Branch here               | Files in | Files left out |
| ----------- | -------------------- | ------------ | ------------------------- | -------- | -------------- |
| 24 Nov 2026 | up to `30bbd7c3`     | up to #43    | `main` (baseline f292574) | 5046     | 2727           |
| 29 Nov 2026 | `30bbd7c3..0edbcfd9` | #44 – #76    | `sync/ayoub-2026-11-27`   | 127      | 362            |
| 3 Dec 2026  | `0edbcfd9..952dbfd3` | #78 – #86    | `sync/ayoub-2026-12-03`   | 33       | 75             |

**Next sync starts from `952dbfd3`** (PR #86, 2 Dec 2026).

## What is left out

The same rule as the original cleanup:

- images and media: `.png`, `.jpg`, `.webp`, `.gif`, `.mp4`
- documents and binaries: `.pptx`, `.pdf`, `.docx`, `.xlsx`, `.dump`, `.duckdb`, `.zip`
- `docs/verification/**` (before/after screenshot runs and their write-ups), `docs/ui/**`, `exports/decks/**`,
  `data_snapshot/**`
- any upstream file the cleanup already removed

## How a sync is done

1. Clone or pull `ayoubse/Agentic-AI-over-BI` (for example `projects/Agentic-AI-over-BI-ayoub`).
2. `git diff --name-status <last>..<new>`, then drop everything in the list above.
3. Branch here from `origin/main` (`sync/ayoub-<date>`).
4. Added files are copied in. Modified files get a 3-way merge per file (`git merge-file` with upstream `<last>` as
   the base), with CR stripped because this repo is LF (`.gitattributes`) and upstream is not.
5. Check: `tsc --noEmit` in `frontend/`, ESLint on the touched files, and the touched backend tests in the `ao-dev`
   image.

## 3 Dec 2026: PRs #78 – #86

Branched from `sync/ayoub-2026-11-27` (not yet merged into `main`), so this branch carries both syncs. 17 upstream
commits; 33 of 108 changed files kept, +1,897 / −155 upstream. Left out: 71 screenshots and 4 `docs/verification`
write-ups.

- 6 new files copied in, 20 changed files taken as they are upstream (unchanged here since the last sync).
- 4 frontend files 3-way merged onto the frontend refactor without conflicts: `MessageBubble`, `SidekickSteps`,
  `work/types.ts`, `lib/useChat.ts`.
- 3 upstream files were moved by the refactor; their changes are applied at the new place, and the old paths stay
  one-line re-exports:
  - `frontend/api/chat.ts` → `core/services/chat/chat.service.ts` (`question_id` on `SidekickReply`)
  - `frontend/common/AppTopBar.tsx` → `components/layout/AppTopBar.tsx` (the notification bell)
  - `frontend/components/work/api.ts` → `core/services/browser/work.ts` (the notification calls)

| PR  | Change                                                                                  |
| --- | --------------------------------------------------------------------------------------- |
| #78 | Contextual questions with a question id; an answer is applied once and recorded (H4-01) |
| #79 | The person's own Work decisions in chat, each decided on the Work screen (H4-02)        |
| #80 | What the person already named is not asked again, enforced in `ask_user` (H4-03)        |
| #81 | Fix: harness capability lists include `work.decisions.read`                             |
| #84 | A Chief of Staff run is kept and announced; the notification bell (H5-01)               |
| #85 | Fix: a run whose listener left is stored even without a notifier                        |

Docs-only upstream PRs (#82, #86) were screenshot evidence; their ledger and functional-doc text came in with the
other PRs. Upstream PRs #77 (Strategic Planning) and #83 (voice fixes) are still open and are not included.

### Verification (3 Dec 2026)

- Frontend `tsc --noEmit`: clean.
- ESLint on the 9 touched frontend files: clean.
- Backend: not run (no Docker or `uv` on this machine). The backend files are taken unchanged from upstream.

### Follow-ups

- Run the touched backend tests (`harness/tests`, `server/chat/tests`) in `ao-dev` with Postgres.
- Merge `sync/ayoub-2026-11-27` and this branch into `main`.

## 29 Nov 2026: PRs #44 – #76

127 files, +9,007 / −405. No merge conflicts; 7 frontend files were 3-way merged onto the frontend refactor
(`dev-login/route.ts`, `AdminModules`, `MessageBubble`, `SmallMultiples`, `charts`, `ForecastsView`,
`VarianceCase`). Left out: 347 screenshots and 15 `docs/verification` write-ups.

### Company Brain

| PR  | Change                                                                                      |
| --- | ------------------------------------------------------------------------------------------- |
| #44 | Approved forecasts become Company Brain facts (FF-PF-12)                                    |
| #58 | The released outlook's statements are certified Brain facts; M6 complete (FF-FF-10)         |
| #61 | The Chief of Staff reads certified Brain facts within the Brain's access rules (B-03)       |
| #69 | Typed Company Brain objects (B-01)                                                          |
| #70 | Brain publication outbox: idempotent, retried, audited reprocessing (B-02)                  |
| #72 | One certified fact across WS4, WS5, the Performance dashboard and the Chief of Staff (B-05) |

### FP&A three-statement engine

| PR  | Change                                                                                  |
| --- | --------------------------------------------------------------------------------------- |
| #47 | Group figures need a group-wide FP&A scope (FF-FF-01, TS-P0-01)                         |
| #48 | An incomplete opening balance sheet stops the plan (FF-FF-02, TS-P0-02)                 |
| #49 | The group plan is net of governed intercompany rules (FF-FF-03, TS-P0-03)               |
| #50 | A released plan version is read from its pinned input; M5 complete (FF-FF-04, TS-P0-04) |
| #51 | Currency translation; workforce costs weighted by planned staff (FF-FF-05)              |
| #52 | Input-hash cache; a result status that withholds failed KPIs (FF-FF-06)                 |
| #53 | A forecast names its predictive run; the current year's outlook is shown (FF-FF-07)     |

### WS5 forecast workspace

| PR  | Change                                                                                                     |
| --- | ---------------------------------------------------------------------------------------------------------- |
| #57 | WS5: six screens on the plan, started from the wizard, released and pinned at CFO approval (FF-FF-09)      |
| #59 | Corvane on the three-statement engine: ledger with a synthetic balance sheet, WS5 with a Predictive driver |
| #60 | M6 closing on Corvane; WS5 KPIs as dotted figures                                                          |

New frontend: `components/work/Ws5Panel.tsx`, `components/work/BrainState.tsx`.

### Predictive forecasting

| PR     | Change                                                                                   |
| ------ | ---------------------------------------------------------------------------------------- |
| #45    | Run the official forecast from the Forecasts screen; the demo refresh keeps publications |
| #46    | Published forecast runs are reconciled with the warehouse (FF-PF-14)                     |
| direct | Predictive routes, forecast tiles and model series follow the FP&A scope (FF-PF-15)      |
| direct | Model files are hash-checked before they are unpickled (FF-PF-16)                        |
| direct | Experiments cut off by a restart are failed; unclaimed ones restart (FF-PF-17)           |
| direct | M4 closing: PF-P2-03 evidence and calibration decision (FF-PF-18)                        |
| #63    | Driver analysis names drivers, windows and tests in its evidence                         |
| #65    | Forecasts for every operational KPI; charts draw the published forecast                  |
| #67    | Drivers for the seven predictions without a passing model                                |
| #68    | Refinery chart: no crude-unit forecast on the two-unit total                             |
| #71    | Forecast model information from the governed engine                                      |

"direct" = merged upstream without a GitHub PR.

### Module access

| PR  | Change                                                                     |
| --- | -------------------------------------------------------------------------- |
| #64 | Module access is deny-by-default, with CFO and org admin exceptions (B-04) |

### Chief of Staff / Harness V3

| PR  | Change                                                                                      |
| --- | ------------------------------------------------------------------------------------------- |
| #55 | The Chief of Staff reads the financial plan through one typed, scoped capability (FF-FF-08) |
| #73 | Execution mode: DIRECT certified reads and WORKFLOW pointers, no agent (FF-H3-01)           |
| #74 | AI_FUNCTION: draft commentary on one certified variance in one bounded call (FF-H3-02)      |
| #75 | Skills selected per task, pinned to their text and recorded per run (FF-H3-03)              |
| #76 | DIRECT reads of the plan's full-year KPIs and the dashboard variance result (FF-H3-04)      |

Docs-only upstream PRs (#54, #56, #62) were screenshot evidence and are left out.

### Verification (29 Nov 2026)

- Frontend `tsc --noEmit`: clean.
- ESLint on the touched frontend files: one error in `components/packs/charts.tsx` (`run += v`,
  `react-hooks/immutability`), already on `main` before this sync.
- Backend, the 37 touched test files in `ao-dev`: 272 passed, 21 skipped, 3 failed and 9 errors. The 12 fail
  identically on upstream `0edbcfd9`: the container has no `postgres` host and no `deepagents` package.

### Follow-ups

- Run the 12 environment-dependent tests against the full Docker stack (Postgres + `deepagents`).
- `ROADMAP.md` links to `docs/verification/*` write-ups that are not kept in this repo.
