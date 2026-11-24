# UI/UX review — Budgeting & FP&A, Home cockpit and Projects (12 Nov 2026)

The owner asked for a review of the new features and for a calmer, more Apple-like interface that does not
overwhelm people with information. They also flagged, while looking at the app:
- the dashboard toggle at the top is missing on the FP&A dashboards;
- the styling is off;
- the tile pop-ups are missing;
- the charts are not interactive;
- the Home cockpit's "Insight cards" column is not AI insight cards;
- there is no wizard to create a workflow in Azirra Basin Energy.

This page lists what was found, what changed, and what is still open. Evidence: before/after captures in
`docs/fpa/screens/review/` and the test runs in §4.

## 1. Findings, most severe first

| # | Finding | Where | Severity |
|---|---|---|---|
| F1 | The FP&A dashboards were separate React screens, not dashboards of the platform's dashboard engine. They had no dashboard switcher on top, a different header and tab strip, no ✦ Analyse pop-up on tiles, and mostly static charts. "View 1/5" arrows and an "All dashboards" tab strip duplicated navigation the platform already has | `/dashboards/*` for Cedarline and Qarnet | Blocker |
| F2 | Home's "Insight cards" column showed one card listing dashboard rows ("Headline figures"), not AI insights. The stored AI analyses of dashboard tiles (the purple pop-up) were never surfaced on Home | `/home`, Azirra | Blocker |
| F3 | Organisations without the FP&A module had no wizard to create a workflow, only a plain "New project" dialog and a template grid at /processes/new | `/projects`, Azirra | Major |
| F4 | Information overload: a "Derived: …" paragraph under every number, ALL-CAPS labels, KPI strips repeated inside tabs, long policy notes above tables, every gate review listed (often 5+ rows), and "Reopen G1/G2/G3" buttons always visible | Home, FP&A screens, workspace page | Major |
| F5 | Raw identifiers and seed notes on screen: "seed og_plan27: …" as a project description, unit ids ("ob-cor, ob-dwn") in a control message that became a task title, a user id ("rbwATFYV…") as a transfer's requester, plan ids ("plan-fy2027-draft"), ISO dates ("due 2026-11-10") | Projects, workspace, Budget Control, Budget tab | Major |
| F6 | Qarnet's budget table was empty with only its headers, with no explanation. Its units submit EBITDA totals, not budget lines | Planning → Budget, Qarnet | Major |
| F7 | Money was formatted with "$" by the shared charts and the AI analysis writer, wrong for EUR (Cedarline) and AED (Qarnet) once the FP&A figures go through them | `packs/charts.tsx`, `packs/deck.py` | Major (found while fixing F1) |
| F8 | An AI analysis is stored per dashboard tile, not per reader. With FP&A's per-person data scope, an analysis written at group level could have been shown to a budget owner who only sees one unit | `packs/insights.py` | Major, security (found while fixing F1) |
| F9 | The earlier visual QA captured the dark theme only, and checked errors and overflow, not parity with the existing dashboards. The owner works in the light theme | `docs/fpa/UI_VISUAL_QA.md` | Process |
| F10 | The default dashboards did not follow the owner's reference, the ECL Narrator layout. The top showed a small arrow-and-dash switcher instead of named pill tabs. The title stood alone, with no organisation, compared period or status badges beside it. A "Question this dashboard answers" line and a notice bar pushed the content down. KPI sub-lines carried long notes. Every card had a source footer and "Ask about this" | every default dashboard (all organisations) | Blocker (owner, 12 Nov: "the default dashboards should have this layout. make this a hard rule") |
| F11 | The two FP&A demo companies had no colour palette set (Admin → Brand), so they used the default blue palette and the dark theme. Azirra and the ECL bank use the classic violet-and-lime palette, light by default | `tenant_setup.brand` | Major |
| F12 | Right after a restart, `/dashboards` for Cedarline returned a 500. The local Postgres allowed 100 connections; every warehouse keeps a small read-only pool, and the two new FP&A warehouses tipped it over ("too many clients already") | local Docker stack | Major |

## 2. What changed

| Finding | Change | Files |
|---|---|---|
| F1 | The FP&A dashboards are **provider dashboards** of the platform's dashboard engine (ADR-FPA-014). The FP&A module declares `provider: fpa`. Its tiles are computed from the FP&A views within the reader's data scope and returned in the same tile contract as SQL tiles. Every FP&A dashboard is drawn by the shared `PackDashboard`, so it has the switcher toggle on top, the same header, the KPI strip, interactive charts (hover tooltips and guides), the ✦ Analyse pop-up on every tile, the methodology section, export, and the person's own dashboards. The module's tools (the five Planning tabs, transfers, variance explanations, peer review) sit under the tiles in an "embedded" mode that drops what the tiles already show. Dashboards: FP&A overview, Planning, Budget Control, Actuals & Variance, Peer Benchmarking | `auto_ontology/server/fpa/tiles.py`, `packs/dashboards.py`, `components/fpa/Workbench.tsx`, `components/fpa/embed.tsx`, `app/dashboards/*` |
| F2 | Home's third column shows AI insight cards: the stored analyses of the organisation's dashboard tiles, most severe first. Each card has a title, a tag (the dashboard), an accent line (the top finding), one or two sentences, evidence chips and ↗. ↗ opens the same purple Analyse pop-up as the dashboard. Home never asks a model: it only reads stored analyses, which the background AI refresh writes. Without stored analyses, the code-written "largest movement" cards stand in | `packs/cards.py`, `work/home.py`, `components/work/InsightCards.tsx` |
| F3 | A "New workflow" wizard for every organisation: Type → Details → Steps & people → Review → Create. "+ New project", "Start a process" and /processes/new all open it. Nothing is created before the last step | `components/work/NewWorkflowWizard.tsx`, `work/templates.py` (`startable` stages, role holders), `GET /api/processes/startable` |
| F4 | Derivations moved behind a small ⓘ (in the tooltip and the accessible name; never deleted). Sentence-case headings. Home lists capped with "Show all". The workspace page shows the newest review per gate, with earlier reviews and "Reopen a gate" behind quiet disclosures. Duplicate KPI strips, charts and the "Top exceptions" and "Largest gaps" cards are left out under the tiles. The commitments policy note is folded into "How commitments count" | `HomeCockpit.tsx`, `fpa/HomeBlocks.tsx`, `fpa/ui.tsx`, `fpa/WorkspacePanel.tsx`, `fpa/BudgetControl.tsx`, `fpa/planning/BudgetTab.tsx` |
| F5 | The budget control names units instead of ids. Transfers carry the requester's name. The workspace line says "works on the budget plan" without the plan id. Due dates read "10 Nov". The demo setup no longer writes the fixture's provenance note as a project goal, and the seven demo projects that had one were cleared (synthetic demo rows only) | `fpa/controls.py`, `fpa/control.py`, `fpa/WorkspacePanel.tsx`, `fpa/planning/BudgetTab.tsx`, `scripts/fpa_demo_setup.py` |
| F6 | When a budget has no lines, the Budget tab shows "Submitted totals · EBITDA" per unit with status and due date, and says why there are no lines to edit | `fpa/planning/BudgetTab.tsx` |
| F7 | Money is shown in the dashboard's currency: the catalog and each dashboard carry `currency`, the charts use `setMoneySymbol`, and the analysis writer uses `deck.MONEY` for the dashboard it writes about | `packs/charts.tsx`, `packs/deck.py`, `packs/insights.py` |
| F8 | A stored analysis of a provider dashboard carries the reader's scope key (`who~all` for group scope, else a hash of what they may see). The background refresh writes at group scope only | `packs/insights.py` (`reader_scope`), `fpa/tiles.py` (`scope_key`) |
| F9 | This review's captures are in the light and the dark theme, at 1440 and 390 px, and compared side by side with the ECL Narrator | §3 |
| F10 | **Hard rule in `CLAUDE.md`**: "Hard rule: the default dashboard layout", with a pointer in `frontend/CLAUDE.md`. The shared page now follows the ECL Narrator layout for every organisation. Top: one pill tab per dashboard (current dark), own dashboards after curated with a small accent dot, and a round accent +. The tabs scroll inside their row on a phone. Header: the uppercase title with the organisation, the compared period ("Aug – Oct 2026 vs May – Jul 2026", "30 Jun 2026 vs 31 Mar 2026") and the status badges on one line; filters and the period control on the right. KPIs: one row with one short sub-line each; the reading note moved to the tooltip. Cards: title, subtitle, ✦ Analyse and the chart only. Sources moved to the methodology section, and "Ask in chat" moved into the Analyse pop-up. The dashboard's question is the title's tooltip; a short notice is a badge. The FP&A tiles use the ECL Narrator chart types: donut ("Where the budget stands"), columns (EBITDA and budget proposal by unit, with the difference to budget or target under each), bars, lines, waterfall | `CLAUDE.md`, `packs/DashboardSwitcher.tsx`, `packs/PackDashboard.tsx`, `packs/tiles.tsx`, `packs/charts.tsx`, `packs/PackAnalysis.tsx`, `packs/packs.module.css`, `fpa/tiles.py` |
| F11 | Cedarline and Qarnet get the classic palette through the platform's own setting (`tenancy.set_setup(…, brand={"palette": "classic"})`); `scripts/fpa_demo_setup.py` sets it for a fresh setup | `tenant_setup`, `scripts/fpa_demo_setup.py` |
| F12 | `docker-compose.yml` starts Postgres with `max_connections=300`; the container was recreated (data kept in its volume) | `docker-compose.yml` |

## 3. Visual check (12 Nov 2026, rebuilt stack)

| Check | Result |
|---|---|
| Light theme, 1280 px: ECL Narrator, Azirra, Cedarline (all five FP&A dashboards, Home, Projects), Qarnet | 14 captures, 0 console errors, 0 page-level sideways scroll; the FP&A dashboards show the same tab row, header, KPI row, card grid and ✦ Analyse as the ECL Narrator (`screens/review/after.*`) |
| Dark theme, 390 px: the same 14 screens | 0 console errors, 0 page-level sideways scroll |
| ✦ Analyse on an FP&A tile (Budget Control → "Where the budget stands") | the purple pop-up with the donut, KPI chips, three findings with severity, three actions by function, amounts in € (`screens/review/after.analyse-popup.cdl.png`); written in 13 s, every figure checked |
| Before | `screens/review/before.*` (light theme, the screens as they were) |

## 4. Tests

- Backend: `auto_ontology/server/packs`, `auto_ontology/server/work`, `modules/budgeting_fpa`: **332 passed**. The new tests are `test_fpa_dashboards.py` (7), `test_home_cards.py` (4) and `test_startable_plan.py` (4).
- Web: `tsc --noEmit`, ESLint and Prettier are clean, and the production build succeeds.
- e2e specs updated for the tab row: `e2e/tests/tenancy.spec.ts`, `e2e/tests/custom-dashboards.spec.ts`. Not run here; CI runs them.

## 5. Still open (not done here)

- The platform's left rail keeps its full width on a phone (platform shell, all organisations).
- The spec's "arrows that stop at the ends" (C3) gave way to the ECL Narrator's tab row (owner's request: "the
  dashboard toggle", "this layout"); there are no arrow buttons any more, and ←/→ on a focused tab wrap around.
- Tasks created before this change keep their titles (e.g. unit ids in a rework task); records are not rewritten.
- The Budget tab's line table is still wide at 1024 px (it scrolls inside its card).
