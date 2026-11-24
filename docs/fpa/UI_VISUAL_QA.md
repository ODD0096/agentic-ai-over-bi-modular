# UI visual QA — Budgeting & FP&A (spec v2.0)

Run on 12 Nov 2026 against the local Docker stack (production build of the web app, branch `feat/budgeting-fpa`),
signed in through the app's quick sign-in with the fictional demo people (the browser sends only the account key).

## 1. How it was checked

1. **Hands-on walk-through** in a browser as Daan Kuipers (Cedarline, Head of FP&A): Dashboard Overview → arrows →
   every dashboard and Planning tab; a scenario preview (Volume −10 %); the sensitivity pop-up; a budget transfer
   preview and request; the gate review drawer. Issues found there were fixed and re-checked (§3).
2. **Playwright capture** of every screen and the main pop-ups at three widths, with console errors, page errors and
   page-level horizontal overflow recorded per capture: `scripts/fpa_visual_shots.js` (report:
   `docs/fpa/screens/report.json`).
3. **Clipping check**: on each dashboard and on Projects at 390 and 1024 px, every element that sticks out of the
   viewport without a scrolling ancestor, and every container that scrolls sideways (only tables, tab strips and the
   stage line should): `scripts/fpa_visual_clip.js`.

Re-run (the repository has no Playwright dependency; point at any install whose Chromium is downloaded):

```bash
PLAYWRIGHT_MODULE=/path/to/node_modules/playwright node scripts/fpa_visual_shots.js docs/fpa/screens
PLAYWRIGHT_MODULE=/path/to/node_modules/playwright node scripts/fpa_visual_clip.js
```

Viewports: `d1440` = 1440×900, `t1024` = 1024×768, `m390` = 390×844. The app scrolls inside its main panel, so a
capture shows the first screen of each page (the panel's top), not the whole scroll height.

## 2. Screenshots (`docs/fpa/screens/`)

| Screen | Who | d1440 | t1024 | m390 |
|---|---|---|---|---|
| Home (FP&A blocks) | Head (Cedarline) | `home.d1440.png` | `home.t1024.png` | `home.m390.png` |
| Dashboard Overview | Head | `dashboards-overview.d1440.png` | `dashboards-overview.t1024.png` | `dashboards-overview.m390.png` |
| Planning · Budget | Head | `planning-budget.d1440.png` | `planning-budget.t1024.png` | `planning-budget.m390.png` |
| Planning · Forecast | Head | `planning-forecast.d1440.png` | `planning-forecast.t1024.png` | `planning-forecast.m390.png` |
| Planning · Scenarios | Head | `planning-scenarios.d1440.png` | `planning-scenarios.t1024.png` | `planning-scenarios.m390.png` |
| Planning · Workforce | Head | `planning-workforce.d1440.png` | `planning-workforce.t1024.png` | `planning-workforce.m390.png` |
| Planning · Drivers | Head | `planning-drivers.d1440.png` | `planning-drivers.t1024.png` | `planning-drivers.m390.png` |
| Budget Control | Head | `budget-control.d1440.png` | `budget-control.t1024.png` | `budget-control.m390.png` |
| Actuals & Variance | Head | `actuals-variance.d1440.png` | `actuals-variance.t1024.png` | `actuals-variance.m390.png` |
| Peer Benchmarking | Head | `peer-benchmarking.d1440.png` | `peer-benchmarking.t1024.png` | `peer-benchmarking.m390.png` |
| Projects (cards, stage lines, gate marks) | Head | `projects.d1440.png` | `projects.t1024.png` | `projects.m390.png` |
| Workspace W01 (stages, reviews, Head actions) | Head | `workspace-w01.d1440.png` | `workspace-w01.t1024.png` | `workspace-w01.m390.png` |
| Pop-up · Reconciliation (Budget) | Head | `modal-reconciliation.d1440.png` | — | `modal-reconciliation.m390.png` |
| Pop-up · Budget transfer | Head | `modal-budget-transfer.d1440.png` | — | `modal-budget-transfer.m390.png` |
| Pop-up · Sensitivity | Head | `modal-sensitivity.d1440.png` | — | `modal-sensitivity.m390.png` |
| Pop-up · Monte Carlo | Head | `modal-monte-carlo.d1440.png` | — | `modal-monte-carlo.m390.png` |
| Pop-up · Analyse a variance case | Head | `modal-analyse-variance.d1440.png` | — | `modal-analyse-variance.m390.png` |
| Drawer · Agent final review (G3) | Head | `modal-gate-review.d1440.png` | — | `modal-gate-review.m390.png` |
| Wizard · step 1 (workspace type) | Head | `wizard-step1.d1440.png` | — | `wizard-step1.m390.png` |
| Admin → FP&A settings | IT administrator | `admin-fpa-settings.d1440.png` | — | `admin-fpa-settings.m390.png` |
| Qarnet: Overview, Forecast, Projects | Head (Qarnet) | `qarnet-dashboards-overview.d1440.png`, `qarnet-planning-forecast.d1440.png`, `qarnet-projects.d1440.png` | — | — |
| Overview as a budget owner (fewer tiles) | Jonas Peeters | `owner-dashboards-overview.d1440.png` | — | — |

Not captured: wizard steps 2–5 one by one (the walk-through and `test_ws02…`/`test_ws06…` cover them), 1366 and 768 px
(1440 and 1024 bracket them), a light-theme pass.

## 3. Found and fixed during QA

| Found | Fix |
|---|---|
| Budget and Forecast "Link to Jaarbudget / Forecastcyclus" always opened the wizard, even with a workspace running; the labels were Dutch in an English UI | one `WorkspaceLink`: opens the newest workspace of that template ("Open annual budget"), else starts the wizard ("Start …"); also on Workforce (W06) and Actuals & Variance (W04) |
| Budget lines and submissions showed owners' e-mail addresses | owner names from the organisation's directory (e-mail kept as a tooltip) |
| Sensitivity failed: "no entity has driver diesel_price" | Scenarios offers only drivers the planning engine reads; on Drivers, a driver the engine does not read is marked and its test is disabled with the reason |
| Sensitivity rows with no EBITDA swing looked like errors | the pop-up names them and says why (working-capital days move cash, a ± % shock of a 0 driver changes nothing) |
| Budget transfer defaulted to the first two codes (an overspent source) | the code with most budget left → the most overspent code, both editable |
| Gate review drawer after a Head override said only "Passed" | it shows whose override and the reason; decisions list names instead of user ids |
| Peer Benchmarking at 390 px scrolled sideways (a long basket name in its picker) | context chips and their selects stay within the screen, long names cut with an ellipsis |
| AI refresh logged a warning every cycle for the two FP&A organisations (no packs) | organisations whose modules all render their own screens are skipped |

## 4. Results

| Check | Result |
|---|---|
| Captures | 56 (35 screens at three widths, 14 pop-ups at two, Admin at two, Qarnet three, a budget owner one) |
| Failed to load / page errors | 0 |
| Console errors | 0 |
| Page-level horizontal scroll | 0 |
| Elements cut off at 390 and 1024 px (11 routes each) | 0 |
| Containers scrolling sideways | only tables (`.scroll`), tab strips (`.tabs`) and the stage line — by design |
| Synthetic-data banner | on every FP&A screen of both demo organisations |
| Theme | the app's dark theme only; light theme not checked |

Per-capture rows (route, viewport, file, overflow, console errors): `docs/fpa/screens/report.json`.

Open visual points (not defects, not fixed here): the left rail keeps its full width on a phone (platform shell, not
this module); captures show the first screen of each scrolling panel only.
