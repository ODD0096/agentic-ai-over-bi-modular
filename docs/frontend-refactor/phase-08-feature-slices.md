# Phase 8 — Feature migration as vertical slices

**Progress (24 Nov 2026):** slice 1, Settings → Tags (`features/tags`), is done and verified (tsc, unit tests, build, 79 of 80 Playwright; the one failure is the `api-contract` baseline drifting on test-stack data). Next: the other Settings screens.

**Goal:** move each feature area onto the new foundations in one pass per area, so a slice is either fully migrated
or untouched, and the app works between slices.

## Per-slice checklist (copy into the slice's PR description)

1. Run the smoke suite and the contract spec **before** the first edit, so a failure afterwards is known to be new.
2. Move code to `features/<domain>/` (`components/`, `hooks/`, `README.md`). Generic pieces found here go to
   `components/ui` / `charts` / `icons` instead.
3. **Data:** every raw `fetch` / `requests` call from `fetch-inventory.md` for this area → service + query/mutation
   hooks. No URL, header or `fetch` left in the feature.
4. **Pages thin:** `app/<route>/page.tsx` = params → (server prefetch, Phase 9) → `<FeatureView />`. Add
   `loading.tsx` / `error.tsx` where missing.
5. **Split big files** (target < 300 lines per component file; hard limit 500): extract sub-components, hooks
   (state + effects), pure helpers (`*.utils.ts` with tests).
6. **Styling:** hex → tokens, inline style → module/var, Tailwind second look per Phase 5 policy, this area's
   `globals.css` section → module.
7. **i18n:** namespace for the area; all literals → `t()`; numbers/money/dates → `format`.
8. **Access:** role/permission literals → `Can` / `useCan`.
9. **State:** cross-component state → stores; URL state → `useFilters`.
10. Comments: remove narration ("// fetch the data", "// now we …", change-log comments with dates and screen-audit
    notes); keep *why* comments and owner-decision references only where they explain a non-obvious constraint (move
    long rationale into the feature README).
11. Tests: hooks and utils tests; component tests for the feature's main view (renders with mocked services).
12. Smoke suite, the area's e2e specs, contract spec, `tsc`, unit tests, build, commit. No screenshots.

## Slice order (smallest risk first; lines of code in brackets)

| # | Slice | Code today | Routes | Notes |
| --- | --- | --- | --- | --- |
| 1 | Settings | `app/settings/**`, `components/settings` | /settings/* | already on React Query: proves the pattern |
| 2 | Connections, data sources | `connectionsPage` (1.2k), `dataPage` (1.2k), `dataModel` | /data, /data-model | |
| 3 | Terms, discovery, search | `termsPage` (1.8k, `TermsView` 1,776), `discoveryPage` (1.2k), `GlobalSearch*` | /terms, /discovery | |
| 4 | Analysis, analytics, API tokens, plugins, home | small pages | /analysis, /analytics, /account, /plugins, /home | |
| 5 | Exploration graph | `explorationPage` (5.7k: `ExplorationView` 2,438, `GraphCanvas` 1,830) | /exploration | lazy-load sigma/graphology |
| 6 | Data operations | `dataOperations` (4.8k) | /admin/data-operations | |
| 7 | Tasks, automation, work | `tasks`, `automation`, `work` (11.7k) | /tasks, /automations, /work | |
| 8 | Projects, canvas, widgets | `projects`, `canvas` (3k; Hocuspocus/Yjs/Tiptap), `widgets` | /projects, /widgets | collaboration server contract unchanged |
| 9 | Admin console | `admin` (16.5k: `AgentStudio` 2,503, `FlowExplorer` 1,985, `AdminFpa` 1,789; 15 raw fetch files) | /admin/* | split into sub-slices per admin page |
| 10 | Predict, simulation, optimization, targets, baseline | `predict` (11.7k: `ModelsView` 2,780) … | /models, /forecasts | |
| 11 | FP&A, cockpit, budget, ECL | `fpa` (9.1k), `fpaCockpit` (4.3k), `budget` (1.4k), `eclRiskPage` (2.7k) | /dashboards (FP&A), /ecl-risk | **dashboard hard rule**; ECL Narrator is the reference layout |
| 12 | Packs / dashboards | `packs` (14.4k), `insight` | /dashboards | **dashboard hard rule**; prefetch/`dashboardQuery` behaviour kept |
| 13 | Chat, OpenUI, voice, personalisation | `chatPage` (6.2k, 14 raw fetch), `openui`, `voice`, `personal` | /chat | streaming via `core/http/stream`; voice realtime has its own test |
| 14 | Login, invite, OAuth, Dagster frame, tests page | `app/login`, `app/oauth`, `app/dagster`, `testsPage` | public routes | `proxy.ts` public paths unchanged |

Slices 11–13 each need a short design note in their PR before coding (what moves where), because they carry the hard
rules and the most behaviour.

## Acceptance (whole phase)
- [ ] `fetch-inventory.md` all ticked; `grep -rn "fetch(" frontend/{features,components,app} --exclude-dir=api` returns
      only `core/http`.
- [ ] No component file over 500 lines.
- [ ] Every root `CLAUDE.md` hard rule's file paths updated to the new locations.
