---
name: frontier-design-system
description: The Frontier Finance design system (soft glass look, one yellow accent, ink data, dot figures, centered glass pop-ups) and how screens connect to the back-end (dashboard engine, provider tiles, stored AI analyses, Home overview, Work/Cockpit). Use before building or changing ANY screen, card, tile, chart, pop-up, dashboard or Home block in auto-ontology, and when wiring a new module's figures to the UI.
---

# Frontier Finance design system and back-end connections

The owner set these rules on 12 Nov 2026 across many review rounds. They are hard rules; a difference from them is a
defect, not a style choice. The short form also lives in `CLAUDE.md` ("Hard rule: the default dashboard layout").

## 1. The look (Home and the dashboards)

- **One ground.** A pale grey (`#e3e3e6` light / `#0d0e10` dark) with soft light falling on it, set on the body
  when the glass top bar is present (`AppTopBar` adds `ff-topbar-glass` on `/home` and `/dashboards/*`). Top bar, the
  strip behind the navbar and the page share it: no seams, no white bands.
- **Frosted glass surfaces.** Cards, KPI strip, navbar, toggle bar, pop-ups: a white-to-translucent gradient,
  `backdrop-filter: blur(24px) saturate(1.5)`, a 1px white edge, an inset white top line and a long soft shadow
  (`0 22px 44px -22px rgba(20,20,30,.22)`). Dark theme: the same in dark glass.
- **Continuous corners.** `corner-shape: squircle` with a large radius where the browser has it
  (`@supports (corner-shape: squircle)`), 28px rounded otherwise. Never small or sharp corners on cards.
- **Raised inner pills** for rows inside a card (facts, list items, the projects): white, own edge and small shadow
  (`.well`, `.wellList` in `components/home/home.module.css`).
- **Round glass buttons** for ↗ (open large), +, ‹ ›, close; light pills for secondary actions; the main action is
  **ink** (black in light, near-white in dark).
- **Typeface** (owner, 12 Nov 2026, after the Superpower UI): **NB International Pro** (Neubau) for titles, cards,
  labels, buttons and navigation — clean, modern, slightly rounded; the large values use the **dot-matrix figures**
  (`DotNumber`). It is a licensed font: `--font-ff` on `body` in `app/globals.css` puts it first, loaded from a local
  install (`local()` @font-face); add the licensed .woff2 files under `public/fonts` with a `url()` source to ship it.
  Until then the stack falls back to Inter Tight. Never bundle the font without the licence; never use another face
  for UI text (Arabic keeps IBM Plex Sans Arabic).
- **Type.** Light weights: titles 400, big figures 300, tight negative tracking on large text; sentence case; no
  ALL-CAPS labels on Home or the dashboards (the dashboard page title is the one uppercase exception).
- **Figures in dots.** Counts on Home render as a 5×7 dot matrix (`components/home/DotNumber.tsx`, `DotOrText` for
  money and units it can draw). The screen reader hears the value as text.
- **Two gradient hero cards with grain** on Home (green: decisions waiting; orange: the most severe AI insight).
- **Less information at once.** Derivations go behind an ⓘ (`Info` in `components/work/InsightCards.tsx`), lists
  are capped with "See all", nothing says "Derived: …" on a card's face. No status pills on generic dashboard cards.

## 1b. Fit and scroll (super important)

Every screen and pop-up shows everything in view with Home's space to the edges. **Breathing room** (owner, 12 Nov
2026: "still too cramped"): gutters `clamp(24px, 3.2vw, 80px)`, gaps between glass surfaces `clamp(16px, 1.8–2.6vw,
32–56px)`, card padding `clamp(18px, 1.7vw, 30px)`, line-height 1.55 — check at 2000 px wide too, not only 14 inch.
The navbar opened over the page is solid frosted glass like the profile menu (never see-through). Anything longer scrolls inside its own box (list, table, queue strip, pop-up body, board
column); pop-ups are at most `100dvh - 40px`; wide content scrolls sideways inside its card with a fade. Never a long
page scroll, never a page-level sideways scroll. The glass look applies to every screen, Admin included
(`.ff-topbar-glass` from `AppTopBar` / the Admin shell; tokens at the end of `app/globals.css`; shadcn aliases in `frontend/core/theme/shadcn.css`).

**One page frame** (owner decision, 18 Nov 2026: "every screen, as a user, has the same distances to the top bar and
the edge of the screen"): every screen under the top bar puts its first heading `--ff-page-top` below the top bar and
its content `--ff-page-x` from the nav rail and the window's right edge, inside `--ff-page-max` (tokens in
`app/globals.css`). A page's wrapper (`.inner`) reads these tokens and never sets its own gutter or top padding; a page
whose content reads better narrower keeps that width **left-aligned** inside the frame (`.inner > * { max-width }`),
never centred, so its left edge lines up with every other screen. Home subtracts its column offsets so its cards sit on
the same line. Check a new screen with the measuring step in `docs/verification/2026-11-18-page-spacing/README.md`.
Exceptions: the Admin shell (its own sidebar, no top bar), the empty chat (centred by design) and the older catalogue
screens (`/data`, full-width header bar).

**Liquid reveal — the general rule for secondary controls** (owner decision, 18 Nov 2026, from the Morning brief's
"Edit the prompt"): a secondary control on a card (edit, remove ✕, a secondary link, a legend) is hidden at rest and
appears while the pointer rests on the card or focus is inside it — the row grows open on `--ios-spring` (animate
`grid-template-rows` 0fr → 1fr, never `display`), the control rises from a blur with a slight overshoot
(`cubic-bezier(0.34, 1.45, 0.5, 1)`) and melts away on leave. Overlays (a legend) float over existing content so
nothing moves. Always shown on touch screens (`hover: none`), without movement under reduced motion. Collapsible lists
(the tasks tab) open and shut the same way.

**Something happens on hover — everywhere in the AI Cockpit** (owner decision, 18 Nov 2026): every card, hero, block,
pill and row in the cockpit reacts to the pointer: cards rise 2px with a deeper shadow, inner pills brighten, buttons
fill, on `--ios-spring` (`home.module.css`, "something happens under the pointer"). A component with no hover state is
a defect. Never a layout jump.

**Dotted numbers for statistics** (owner decision, 18 Nov 2026: "a must always"): a figure shown as a statistic — a
KPI value, a headline figure on a card, a count — is drawn with `DotNumber` / `DotOrText`
(`components/home/DotNumber.tsx`; the text stays as visually hidden text for screen readers, copy and tests). Numbers
inside a sentence stay text. A figure with a character the dot font lacks falls back to text in the same place.

**Workspaces and Tasks** (owner, 18 Nov 2026): the cockpit's fourth column shows the person's projects first, one
separate block each with a coloured stage bar (green done, yellow current, red blocked, grey to come; round gate marks
G1, G2), its status and the current step with who does it; the legend floats in on hover. The tasks sit under them
as a tab, set in from the left, folding open and shut.

## 1c. Liquid motion and speed (owner decisions, 19 Nov 2026: "smooth like iOS 27 — more liquid, pop-ups and everything")

- **Two springs, nothing else for movement** (`app/globals.css`, "Liquid motion"): `--ff-liquid` (a damped spring as a
  CSS `linear()` curve, overshoots about 8% and settles) for pop-ups and presses; `--ff-liquid-soft` (about 1.5%) for
  whole screens; `--ios-spring` stays for hovers and reveals. Do not add other easing curves for these.
- **Screens move like iOS** (`components/common/PageTransition.tsx`): the page under the top bar is keyed on its path
  inside React's `<ViewTransition>` (Next 16, no library). The old screen sinks to 96% and blurs away (200 ms); the
  new one comes in from slightly larger and clears on the soft spring (620 ms). The dashboard toggle bar's arrows
  and dashes pass `transitionTypes: ['nav-forward' | 'nav-back']` and the screens slide that way. The top bar, nav
  rail and call notch never move (the root cross-fade is off); a period or filter change on the same page never
  animates. A new in-app link that goes "deeper" or "back" may pass the same transition types.
- **Pop-ups grow out of the press that opened them** (`components/common/PopupMotion.tsx`): every `[role="dialog"]`
  is marked `data-ff-liquid` with the press's offset from its centre (`--ff-ox`, `--ff-oy`) and grows out of a small,
  round, blurred pill there on `--ff-liquid`; on closing, a still, inert copy shrinks back into that place while the
  backdrop's blur and tint clear (≈300 ms). This works for every portal pop-up with no code in the pop-up — so **a
  pop-up must carry `role="dialog"` and be portalled to `<body>`**, and must not build its own entrance or exit.
  `backdrop-filter` is animated to `blur(0)`, never to `none` (it does not interpolate).
- **Every press gives**: buttons, pills and links scale to 0.96 under a press and spring back, through the
  independent `scale` property (a component's own `transform` stays its own). Do not use `transform: scale()` for
  press feedback.
- **A click is answered at once**: every main route has a `loading.tsx` with `RouteSkeleton` (the page's shape, no
  figures); a dashboard's figures, its catalogue and pop-up analyses come from the React Query cache
  (`components/packs/prefetch.ts`, `dashboardQuery`): coming back is instant, a period or filter change keeps the last
  figures on screen, dimmed, until the new ones arrive; after a dashboard shows, its other periods and its neighbours
  in the toggle bar are read while the browser is idle. A new dashboard read uses `dashboardQuery`, never its own
  `useEffect` fetch.
- **Reduced motion** turns all of it off; nothing may depend on an animation to be usable.
- Checking motion: the in-app browser pane counts as a hidden page, where browsers skip view transitions — check in
  headless Chromium (Playwright) and read `document.getAnimations()` during the transition.

## 1d. The call notch (owner decision, 19 Nov 2026)

A slim tab on the right edge of every signed-in screen, a third of the way down (`components/voice/CallNotch.tsx`,
after the owner's Codenotch example): ink at rest; on hover it opens to a frosted glass panel with **one green call
button**. In a call it holds the status (a yellow listening dot), round glass **mute** and **pause** buttons (yellow
while on) and a red **hang up**; the screen behind never changes. Green for call and red for hang up are meanings,
like good and bad, not a second accent. Each spoken sentence goes to the Chief of Staff with what is on screen as
`evidence` (not stored as the person's words); the call is one conversation in Chat from its first sentence.

## 2. Colour logic (the one most often broken)

- **Ink carries the data.** Line series start with ink; bar charts are dark grey; red for a negative.
- **One accent: yellow `#F2DC3B`** (`--ff-accent` under `body:has(.ff-accent-pink)` in `app/globals.css`). It marks
  ONE thing per place: the current item (toggle dot, active nav, avatar, logo), ✦ Analyse, chips (High,
  Recommended), the lead column, the donut highlight, the second line series, the first (lime-style) button in a
  pop-up. There is no other accent: no purple, no pink, no lime.
- **Yellow buttons and hover** (owner, 12 Nov 2026): ✦ Analyse and Export are yellow; anything solid black turns
  yellow under the pointer (ink buttons, the dark data bars and ink chart marks), text on it stays ink
  (`app/globals.css`, "Accent buttons and hover").
- **Text on the accent is ink, never white.** Use `color: var(--ff-on-accent, #fff)` / Tailwind
  `text-[var(--ff-on-accent,#fff)]` on every element whose background is the accent.
- **Then calm, distinct hues**: series ink → yellow → slate → sage → sand → grey (`--ff-series-1…8`, read by
  `PALETTE` in `components/packs/charts.tsx`); donut slices `--ff-stage-1…3`; columns `--ff-col` / `--ff-col-lead`;
  bars `--ff-bar`. Good and bad changes stay green and red.
- A whole chart, a row of buttons or every badge in the accent is a defect ("too much pink" was the owner's words).
- **Titles** of cards, tiles, pop-ups and pop-up sections use `--ff-title`, **bold ink** (#1C1C1F light, #F1F2F4
  dark, weight 650; owner, 12 Nov: "make the titles black again" — not yellow, not gold), set once in `app/globals.css`.

## 3. Layout of a dashboard (every organisation, `PackDashboard`)

1. The floating **toggle bar** on top (`packs/DashboardSwitcher.tsx`): ←, a dash per dashboard, the current one as a
   raised pill with a yellow dot, →, round +. Never remove or replace it. **"All dashboards"** (one card per
   dashboard, `packs/AllDashboards.tsx`, FP&A: `fpa/Overview.tsx`) is the first page and the bar's first stop.
2. Header: the large title; on the right the **filters** (pill selects) and, always the
   period control (one window shows as a fixed pill); Export. No line of company, dates and badges beside the title.
3. One **KPI strip** (glass): label, light big value, one short sub-line.
4. A **card grid**, three across: title, one-line subtitle, ✦ Analyse, the chart. The leading chart takes two
   widths (`span: 2`), tables the full row (`span: 3`). Nothing else on the card's face; sources live in the
   methodology section and the pop-up's evidence.
5. A module's own tools (tables, builders, dialogs) **below** the grid (`fpa/Workbench.tsx`, embedded mode).

## 3b. The chart library for dashboards (owner's favourites, 12 Nov 2026)

Build a dashboard from these tile types (all in `components/packs/charts.tsx`, chosen by the tile's `type`); match
the question to the chart:

| Question | Tile type | Rows | Example |
|---|---|---|---|
| How is a whole split, and how did each part move? | `donut` | `{label, value, prev}` (≤ 3–5 parts) | Exposure by stage |
| Two parts of each item side by side, with their sum and change | `pairbars` | `{label, a, b, prev}` + `series: [a, b]` | High risk products, Stage migrations |
| Ranking of one measure across items, with the change under each | `columns` | `{label|code, value, prev}` | ECL by country |
| A share profile across categories | `radar` | `{label, value, prev}` | Sector distribution |
| The largest positions with size, loss and a status badge | `exposures` | `{customer, stage, stage_at_start, ead, ecl}` | Largest stage 2/3 exposures |
| A trend over months against a baseline or plan | `line` | `{x, series, value}` + `dashed`, `order` | ECL trend, revenue |
| A bridge from one total to another | `waterfall` | `{step, value, kind}` | Budget to actual EBITDA |
| A ranked list with a reference tick | `bars` | `{label, value, prev}` + `prev_label` | Budget by unit |

Every chart: hover shows a tooltip with the row's figures (and a soft row highlight); the accent marks one series
or the lead item; ink for the second series; a one-line caption says how to read derived figures ("Grey figure:
Stage 2 + Stage 3; coloured: its change"). Figures on yellow are ink.

## 4. Pop-ups: cards and tiles open in the middle

- Every card or tile that opens large opens a **centered glass pop-up, never a side drawer.**
- Pack tile → `AnalyseModal` (`components/packs/PackAnalysis.tsx`, default `look="glass"`).
- Any other card → the shared `InsightModal` (`components/insight/InsightModal.tsx`).
- Layout: title (large, light), headline (one sentence), the card's chart or table with figure chips, **"AI
  Insights"** (always this name; numbered findings with a severity or verification tag), **"Recommended actions"**
  (by owner), buttons (the first one in the accent).
- A **table** tile: the table on top across the full width, AI Insights and recommendations side by side below
  (`modalTable`).
- Tool dialogs use `fpa/ui.tsx` `Dialog`; its `side` variant is a wide centered panel, not a drawer.
- Motion: every pop-up is `role="dialog"`, portalled to `<body>`, and gets the liquid open and close of §1c for free.
- **A tile's chart in a pop-up has less room than on the dashboard**: build tile bodies to reflow by their own width
  (container queries), never by the viewport. The three statements stack one under the other below 760 px of room
  (`.stmts`), and a table never runs over its neighbour (`overflow-x: clip`). Open every pop-up you change at 1440
  and 390 px and look at the chart inside it.
- **Tasks** open the **Cockpit** (`components/work/Cockpit.tsx`, `/home?cockpit=<id>`): the task view's content in
  the same glass frame (large title, quiet position line, round buttons). The decision in focus on Home opens
  `InsightPopup` (built on `InsightModal`).

## 5. AI Cockpit — the start page, route /home (`components/work/HomeCockpit.tsx`)

Names (owner, 12 Nov 2026): the start page is the **AI Cockpit**; the task pop-up (`Cockpit.tsx`) is the **Task
Cockpit**.


Four columns: **Prioritization** (a list of widgets each organisation's admin manages in Admin → AI Cockpit, `work/widgets.py` catalogue, `GET/PUT /api/admin/home-widgets`; default: green hero decisions waiting, FP&A KPI tiles, open variances, projects, open work by module) ·
**Morning brief** (written by the Morning brief agent, `work/morning_brief.py`, stored per person per day, Home only reads it; prompt per person with version history in Personalization → Morning brief, organisation default in Admin → Morning brief; below it the business unit in focus and the decision in focus) · **Insight cards** (orange hero with the top stored AI
analysis, then AI cards, FP&A cards, movement cards, other prepared decisions; ↗ opens the pop-up) · **Tasks**
(Start a workflow, task cards whose Open goes to the Cockpit, agent work). No greeting block. The work timeline is a
reusable component (`components/home/WorkTimeline.tsx`), not on Home now.

## 5b. ProjectSpaces — the projects page, route /projects (`components/work/ProjectSpaces.tsx`)

Named **ProjectSpaces** (owner, 12 Nov 2026; nav label too). Header: small "Projects" eyebrow, the title, one
sentence, Workflows · Start a process · ink "+ New ProjectSpace". A glass filter bar: search, All/Mine, status,
workflow, "At risk N", sort, the count, grid/list (the active view in the accent). One glass card per space: yellow
icon tile, name, owner · workflow, status pill with a dot, description, the stage line with gate marks and roles,
and a footer: open tasks, people as initials (owner first in the accent, then +N; names from `members` of
`GET /api/projects`), a progress bar "N% complete" = done stages of all stages (stated in its tooltip).

## 6. How screens connect to the back-end

- **Every figure is a row or a stated derivation of rows.** Never compute a business figure in the browser; never
  invent one. A tile with nothing yet shows its reason (`empty`), never a zero.
- **Dashboards**: `GET /api/packs/dashboards` (catalog: dashboards, periods, filters, currency) and
  `GET /api/packs/dashboards/{id}?period=…&<filter>=…` (tiles with rows) in `auto_ontology/server/packs/dashboards.py`.
  Tiles come from SQL (a module's `dashboards/*.yaml`) or from a **provider module** in code: declare
  `provider: <name>` in `modules/<id>/module.yaml`, register it in `PROVIDERS`, and implement `pack(tenant)`,
  `visible(tenant, uid, dash_id)`, `tiles(tenant, uid, dash, values)`, `scope_key(tenant, uid)` (see
  `auto_ontology/server/fpa/tiles.py`). Tiles follow the pack tile contract (`Tile` in `components/packs/tiles.tsx`):
  `kpis` rows `{label, value, prev, format, metric_id, sub|vs}`; `line` rows `{x, series, value}`; `bars`/`columns`
  rows `{label, value, prev}` with `prev_label`; `donut` rows `{label, value}`; `waterfall` `{step, value, kind}`;
  `table` rows + `columns`. Each KPI's `metric_id` needs a definition in the dashboard's glossary.
- **Filters** narrow every tile within the reader's own data scope, never wider (FP&A: `_narrow`).
- **Money** shows in the organisation's currency: the catalog/dashboard `currency` → `setMoneySymbol` in charts; the
  analysis writer uses `deck.MONEY`.
- **AI analyses** (`auto_ontology/server/packs/insights.py`): stored per tile, period, filters, language, skill and
  — for provider dashboards — the reader's scope (`reader_scope`, `who~…`), so an analysis is never shown to someone
  with another scope. The background refresh (`packs/refresh.py`) writes them; **Home never asks a model**: it reads
  stored analyses only (`packs/cards.py` → `ai_cards` in `GET /api/home/overview`, `auto_ontology/server/work/home.py`).
- **Home overview** (`GET /api/home/overview`): counts, priorities, insights (prepared decision packages: claims with
  verification and evidence, options), projects, processes, agent runs, `ai_cards`, `movement_cards`, `fpa` blocks.
- **Work / Cockpit**: items, decisions and evidence under `/api/work/*`, processes under `/api/processes`
  (`startable` with stages and role holders for the New workflow wizard, `components/work/NewWorkflowWizard.tsx`).
- **Agents read and propose only**; a person decides. Gate reviews, overrides and their reasons are rows.

## 7. Before a UI change is done

1. Build the web app (`docker compose up -d --build --no-deps auto-ontology-frontend`; the API too when Python
   changed) — mind memory: one build at a time, tell other sessions.
2. Capture with Playwright in **light and dark at 1440 and 390 px** (quick sign-in `POST /api/dev-login {key}`, theme
   cookie `ff_theme`), open the pop-ups, compare with the owner's reference images, fix, capture again (at least two
   rounds). Check: no white text on yellow, the accent used once per place, no page-level sideways scroll, no
   console errors, a tile's chart readable inside its pop-up, and the motion of §1c (screens, pop-ups open and close,
   presses) with reduced motion off and on.
3. `pnpm exec tsc --noEmit -p .`, ESLint and Prettier on changed files; backend tests in the stack's network
   (`modules/budgeting_fpa/tests`, `auto_ontology/server/packs`, `auto_ontology/server/work`).
4. Update `CLAUDE.md` when a rule changes, and commit with the docs.
