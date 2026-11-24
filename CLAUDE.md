<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# Auto-Ontology

Full-stack repo: Next.js frontend (`/frontend`) + FastAPI backend (`/auto_ontology`).

This file is for **Auto-Ontology maintainers**. User/partner agent skills live in
`skills/` — start at [`AGENTS.md`](./AGENTS.md).

## Current build priority — 21 November 2026

Read the [canonical `ROADMAP.md`](./ROADMAP.md) **before selecting a new task**. Start with the existing **Variance Engine P0** findings, then **Predictive Forecasting P0**, then **FP&A Three-Statement / Latest Estimate P0**. Company Brain business truth, user/module entitlements and finance audit are cross-cutting. The old [11 November roadmap](docs/review/ROADMAP-AND-SPECS.md) remains historical review context, not the current implementation order. The current roadmap is a **proposal**; mark individual tasks verified only with executed evidence in the Implementation Ledger.

## Planned Agent Harness V3.1 upgrade — mandatory engineering context

**Begin with the [technical documentation index](docs/architecture/README.md). Read [Harness V3.1 Technical Upgrade Plan](docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) together with [ROADMAP.md](ROADMAP.md) and [Company Brain/module access](docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) before modifying Chief of Staff, finance tools, Workspaces, ontology or role policies.** The V3.1 architecture is **planned/partial**, not the current running implementation. Confirm actual code and test evidence before changing anything.

- **Reuse existing** `auto_ontology/harness`, Deep Agents/LangGraph checkpointing, `Gateway.invoke`, `OnlyTheseTools`, Work Engine, modular finance engines and **Opus 5.5** Designed Deck. Do not add a parallel agent/workflow system or generic unrestricted tool execution.
- **Engine-first:** repair Variance P0, Predictive P0 and FP&A Three-Statement P0 first; then expose verified typed capabilities to AI and Company Brain. Run independent numerical/regression tests.
- **Four execution patterns:** `DIRECT` (no LLM), `AI_FUNCTION` (bounded LLM call), `WORKFLOW` (Workspace-owned business process), `AGENT` (bounded self-directed investigation). A registered LLM `AI_FUNCTION` must still satisfy this file's **named agent registry and AI budget/audit rule**; registration does **not** require a full Deep Agents loop.
- **Module-first:** dashboards and Workspaces use module APIs directly; annual budget WS2 and rolling forecast WS5 start in their dedicated FP&A Workspace, not via a general chat start tool. Finance engines own arithmetic, Work owns approvals.
- **Company Brain-first:** agents discover authorized certified business objects/values via semantic tools; preserve owner-module source records and exact approval/version provenance. No physical database per business module. No user/agent sees a denied module's object, name, count or value.
- **Access:** ordinary users need explicit module grants; CFO / Org Admin access all enabled modules but never bypass class/BU/entity/data scope, approval or separation of duties. This is a **target authorization migration**; existing code is not yet uniformly deny-by-default.
- **Durability:** a long request must retain exact run state across UI navigation/restart; artifact versions belong to the original conversation; notify on verified completion. No false Ready or phantom PPTX.
- **Quality:** follow [V3 eval gates](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md), original independent finance reviews and executable test evidence. No historic V2 test is evidence V3 passed.
- **Scope protection:** product analytics and raw telemetry use separate operational stores, never an unrestricted business ontology index. Preserve signed user/tenant authority.

All existing UI/screenshot conventions and inherited NVIDIA deployment/skill protocols still apply where they do not conflict with the newer, explicit Frontier Finance user decisions.


## Requirements and evidence

Requirements come from `docs/specs/`: the master outline leads, then the implementation mandate, then the ChatGPT
specs in `docs/specs/chatgpt/`. Record each slice in `docs/architecture/IMPLEMENTATION_LEDGER.md` and keep
`docs/architecture/REQUIREMENT_TRACEABILITY.md` current; never mark something verified without an executed test.
The outline's target tree is not moved into place at once (§19.1): `docs/architecture/REPOSITORY_MAP.md` says where
each part lives now.

## Functional documentation for every major feature (owner decision, 22 Nov 2026)

Every engine and every major feature (a module capability a finance user works with: an engine, a workspace, a
dashboard family, an agent capability) has one functional document in `docs/functional/`, listed in its `README.md`,
written for finance business users in plain language. It has two parts:

1. **The general description** — what it is for (the business question), the data it uses, what it calculates and
   how, what the user sees and where, the controls and governance, the agreed definitions (owner decisions), and the
   known limitations with the step that fixes each.
2. **Release notes**, newest first — per release the roadmap step, the date, its status (*in review* until merged,
   then *released*) and what changed for the user, with before/after figures where a figure changed.

Create the document with the feature's first change and update it **in the same branch and PR** as every later change
to the feature: the release note, and the general description and limitations wherever the behaviour changed. A
change to a major feature without its functional documentation is not done. Technical evidence stays in
`docs/architecture/IMPLEMENTATION_LEDGER.md`; the functional document links to it, it does not repeat it.

## Screenshots of every screen change (owner decision, 18 Nov 2026)

Every change a person can see gets a folder `docs/verification/<YYYY-MM-DD>-<subject>/`, committed with the change:
`before/` taken **before** the first edit, `after/` once it runs, both from `e2e/shots.mjs` (each route at 1440×900,
1280×760 and 390×844, signed in, light theme), then `uv run python -m dev_tools.screen_compare <folder>`, which writes
`compare/` (before · after · changed pixels in red) and the folder's `README.md` with the share of pixels changed per
screen. Look at every compare image before saying the change is done, and say in the README what you saw. A change
without a visible effect needs no folder. Approved baselines (`e2e/tests/__screenshots__/`) change only through their
manifest (ADR-0003).

## Dev Commands

Backend commands run from the repo root:

| Command | Description |
|---|---|
| `uv run uvicorn auto_ontology.server.__main__:create_app --factory --reload --host 127.0.0.1 --port 3001` | Start FastAPI on :3001 with hot reload |
| `uv run python -m auto_ontology.server` | Start FastAPI on :3001 without reload (what the container runs) |
| `uv run python -m auto_ontology.ingestion_service` | Start the ingestion service on :3002 |

The app factory is `create_app()` in `auto_ontology/server/__main__.py` — there is no
`auto_ontology/server/main.py`.

## Frontend Rules

In [`frontend/CLAUDE.md`](./frontend/CLAUDE.md), loaded when working under `frontend/`.

## Backend Rules

- **The store is Postgres.** `auto_ontology/dal/` queries it with SQLAlchemy Core (no ORM); `auto_ontology/dal/schema.py` is the single source of truth for the schema and `auto_ontology/dal/session.py` owns the pooled engine. Schema changes go through Alembic — `uv run alembic revision --autogenerate -m "..."` — never by hand-editing a migration that has been applied. Several column types and constraints are deliberate and non-obvious — read the comments in `schema.py` before changing a table.
- **Formatting/Linting**: Run `uv run ruff check auto_ontology/` and `uv run ruff format auto_ontology/` from repo root before committing.
- **Dependencies**: Managed with `uv`. Add dependencies via `uv add`, not pip. Do not edit `pyproject.toml` manually for deps.
- **API prefix**: All routes under `/api/`. Routes live in `auto_ontology/server/datasources/router.py`, orchestration in `auto_ontology/server/datasources/service.py`.
- **Type hints**: Required on all function signatures.
- **Exception handlers**: Use plain `def` (not `async def`) for `@app.exception_handler` functions. They perform no async I/O, so synchronous handlers are preferred.

## Hard rule: the default dashboard layout (owner decision, 12 Nov 2026)

Every organisation's default dashboards — curated packs, module dashboards (e.g. Budgeting & FP&A) and the ECL
Narrator — use **one layout: the ECL Narrator layout** (the owner's reference screenshots of 12 Nov 2026 and
`main:frontend/components/eclRiskPage/EclRiskView.tsx`). Never build a look-alike screen for a dashboard; render it
through the shared dashboard page (`frontend/components/packs/PackDashboard.tsx`) with tiles in the pack tile contract
(SQL tiles, or a module's provider tiles: `PROVIDERS` in `auto_ontology/server/packs/dashboards.py`).

1. **The dashboard toggle bar on top** (`packs/DashboardSwitcher.tsx`, owner decision 12 Nov 2026): a floating bar
   with a round ←, a short dash per dashboard (the organisation's grey, the person's own and shared ones blue), the
   current dashboard as a dark pill with its name, a round →, and a separate round **+** that starts a new dashboard.
   Never replace or remove it. **"All dashboards"** (one card per dashboard with its headline figures,
   `packs/AllDashboards.tsx`; the FP&A version `fpa/Overview.tsx`) is the first page under Dashboards for **every**
   organisation and the toggle bar's first stop.
2. **Header**: a large uppercase title; beside it the organisation, the compared period ("30 Jun 2026 vs
   31 Mar 2026"), and **no status chips** (owner, 20 Nov 2026: no close status, "Data loaded" or forecast
   version chips under the title, on any dashboard); on the right the filters (pill selects) and the period
   segmented control (MoM · QTD · YTD …).
3. **One KPI row**: label, large value, one short sub-line (the change, or what it is of); thin dividers between
   them; no paragraphs under figures.
4. **A grid of soft grey rounded cards**, three across on a desktop (two on a tablet, one on a phone): a title with
   an **ⓘ** beside it that shows the one-line subtitle on hover or focus (ending in "· change in the period" where it
   shows a change; owner decision 19 Nov 2026: the subtitle is not on the card's face), a white **✦ Analyse** pill at the
   top right, and a chart from `frontend/components/packs/charts.tsx` (donut, paired bars, columns, radar, lines,
   ranked lists) in the accent / ink / lavender palette, with changes in green or red by whether they are good news.
   Nothing else on the card's face: sources and definitions live in the Analyse evidence and the methodology section.
5. **✦ Analyse opens the glass pop-up** (`AnalyseModal`, default `look="glass"`; owner decision 12 Nov 2026,
   replacing the purple panel): frosted white panel, scope line, title, badges, headline, the tile's own chart in a
   white card, KPI chips, "AI Insights" (numbered findings with severity), "Recommended actions" (by
   function), Refresh analysis (lime) / View evidence / Ask in chat, and the evidence cards (scope and period, how it
   is calculated, source). The findings section is always called **"AI Insights"**. For a **table** tile the table
   sits on top across the full width, with AI Insights and the recommendations side by side below it. Every figure in it is checked against the tile's rows. The accent on Home and the
   dashboards is yellow (#F2DC3B), the only accent colour.
6. **Colour logic** (owner, 12 Nov 2026: "too much pink, more varied, like the other screens"): ink carries the
   data; the one accent, yellow (#F2DC3B; owner decision 12 Nov 2026), marks **one** thing — the current item (toggle dot, active nav), ✦ Analyse,
   the lead column of a column chart, the highlight slice of a donut, the second series of a line chart. Series run
   ink → yellow → slate → sage → sand → grey (`--ff-series-1…8` in `app/globals.css`, read by `PALETTE` in
   `packs/charts.tsx`); bar charts are dark grey with red for a negative; good/bad changes stay green/red; the main
   action button is ink; text on the accent is ink. There is no other accent colour (no pink, no purple, no lime). ✦ Analyse stays the original yellow (owner, 20 Nov 2026). The design system "Agentic AI over BI"
   (https://claude.ai/artifact/G1dj8F1z5LZZeVo1dQKVse) is the leading reference for every screen.
   A whole chart or row of buttons in the accent is a defect. **Titles** (card and tile titles, pop-up titles and their
   section heads, the AI Cockpit column titles) are in the accent colour through the `--ff-title` (bold ink: #1C1C1F light, #F1F2F4 dark, weight 650 — owner: "make the titles black again") token
   (owner decision 12 Nov 2026).
7. **Cards and tiles open in the middle** (owner, 12 Nov 2026): every card or tile that opens large — dashboard
   tiles, Home's insight cards, FP&A cards, KPI tiles, inspectors — opens a **centered glass pop-up, never a side
   drawer**. Use the shared `components/insight/InsightModal.tsx` (title, headline, figures, the card's chart or table
   — a table on top across the full width —, "AI Insights", "Recommended actions", buttons with the first one lime) or
   `AnalyseModal` for a pack tile; tool dialogs use `fpa/ui.tsx` `Dialog`, whose `side` variant is a wide centered
   panel. Do not add a drawer that slides in from the side.
8. **A module's own tools** (tables, builders, dialogs) go **below** the card grid, never instead of it.

Before a dashboard change is done: capture it next to the ECL Narrator in the light and the dark theme at 1440 and
390 px and compare them side by side; a difference from this layout is a defect, not a style choice.

## Hard rule: fit and scroll, space to the edges (owner decision, 12 Nov 2026 — "super important")

Every screen — Home, dashboards, Work, Projects, Admin, every page and every pop-up — shows everything in view and
has generous space to the edges, as Home does (content centred with a max width; owner, 12 Nov: "still too
cramped" → gutters `clamp(24px, 3.2vw, 80px)`, gaps between glass surfaces `clamp(16px, 1.8–2.6vw, 32–56px)`, card
padding `clamp(18px, 1.7vw, 30px)`, body line-height 1.55 — airy, never packed). Whatever is longer than the screen scrolls **inside its own box** (a list, a table,
a queue strip, a pop-up's body, a board column), never by stretching the page into a long scroll; a pop-up is at most
the viewport's height minus 40px and scrolls inside. Wide content scrolls sideways inside its card (with a fade at
the edge so it reads as more), never the page; such strips (stage lines, queues, tabs) hide their scrollbar. Every screen under the top bar uses **one page frame** (owner decision, 18 Nov 2026): the same distance to the top bar (`--ff-page-top`) and to the screen edges (`--ff-page-x`) inside `--ff-page-max` (`app/globals.css`); a page never sets its own gutter, and narrower content stays left-aligned in the frame. Check it at 1440×900, a 14-inch laptop (1512×900 and a smaller browser window, e.g. 1280×760) and 390×844 before a
screen change is done. Sizes, type and spacing scale with the viewport (`clamp()` on vw/vh), not fixed pixels; a
column layout fills the height below the top bar and each column scrolls inside itself.

The glass look and the one accent apply to **every** screen, Admin included: `AppTopBar` and the Admin shell mark
the page with `.ff-topbar-glass ff-accent-pink`; the shared tokens and surface rules are at the end of
`frontend/app/globals.css`. Details: the project skill `.claude/skills/frontier-design-system`.

## Hard rule: liquid hover in the AI Cockpit, dotted statistics (owner decision, 18 Nov 2026)

- **Something happens on hover**: every component of the AI Cockpit (Home) reacts to the pointer — cards rise with a
  deeper shadow, pills brighten, on a spring. A component with no hover state is a defect.
- **Liquid reveal**: secondary controls (edit, remove, secondary links, legends) appear on hover or focus the way the
  Morning brief's "Edit the prompt" does — the row grows open on `--ios-spring`, the control rises from a blur with a
  slight overshoot; overlays float so nothing moves; always shown on touch, still under reduced motion.
- **Scale and text size are the person's**: the desktop scale (80 / 90 default / 100%; the dashboard toggle bar and
  the profile picture always keep 100%) and the text size (Small / Medium / Large) are set in the profile menu under
  Appearance, kept in cookies and rendered by the server (`data-zoom`, `data-text` on `<html>`). Full-height layouts
  use `--ff-dvh`, never `100dvh`/`100vh`. The logo is drawn 25% larger than before (top bar 58 px).
- **Dotted numbers**: a figure shown as a statistic (KPI values, headline figures, counts) is drawn with `DotNumber` /
  `DotOrText`; numbers inside sentences stay text.

Details and the other cockpit patterns: `.claude/skills/frontier-design-system/SKILL.md`.

## Hard rule: liquid motion (owner decision, 19 Nov 2026 — "smooth like iOS 27, more liquid, pop-ups and everything")

- Screens change through React's `<ViewTransition>` (`components/common/PageTransition.tsx`): the old screen sinks and
  blurs away, the new one clears in on `--ff-liquid-soft`; the toggle bar slides in its direction; the chrome never
  moves.
- Pop-ups grow out of the press that opened them and shrink back into it on `--ff-liquid`
  (`components/common/PopupMotion.tsx`): a pop-up is `role="dialog"`, portalled to `<body>`, with no entrance or exit
  of its own. Every press springs (`scale`, never `transform`).
- A click answers at once: `loading.tsx` skeletons, dashboard figures from the query cache (`dashboardQuery`), the
  likely next period and dashboard read while idle. Reduced motion turns all motion off.

Details: `.claude/skills/frontier-design-system/SKILL.md` §1c–1d.

## Hard rule: every LLM function is a registered agent (owner decision, 12 Nov 2026)

Every model call the platform makes, in the foreground or the background, is a run of a **named agent** in the
registry (`auto_ontology/server/agents_registry.py`): platform agents every organisation has, plus the agents of the
modules it uses (`modules/<m>/agents/*.yaml`). Each run is recorded in `ai_agent_run` by the AI gate, listed per
organisation in **Admin → Agents**, and shown to every member in the audit trails of what it acted on (the work item
audit trail, `/api/agents/runs`). A new LLM call site gets an agent entry (or runs inside
`ai_budget.for_tenant(..., agent=..., subject=...)`); a run no agent claims is recorded as `unregistered` and shown as
a defect in Admin → Agents. Agents read or propose, never more. Docs: `docs/AGENTS.md`.

## Git

- Commit messages: concise imperative style, no `Co-Authored-By` trailers.
- Branch from `main`.

### Opening a PR

**A PR is not done until every GitHub Actions workflow passes.** After opening
one, poll `gh pr checks <number>` until no check is pending, then fix whatever
failed and push again — repeat until the run is green. Report the final state
honestly; do not hand back a PR with unexamined or failing checks.

Run these locally first — they are the same gates CI applies, and catching a
failure here costs seconds instead of a CI round-trip:

| Check | Command | Catches |
|---|---|---|
| Ruff | `uv run ruff check auto_ontology/ && uv run ruff format --check auto_ontology/` | Backend lint/format |
| Pytest | `uv run pytest auto_ontology dev_tools -q` | Backend tests |
| OpenAPI | `uv run python -m dev_tools.generate_backend_openapi` | **Stale `docs/openapi/*.json`** |
| Frontend | `cd frontend && npx prettier --check . && pnpm lint && pnpm build` | Format, lint, build |

The OpenAPI one is the easy one to miss: `docs/openapi/backend.json` and
`ingestion.json` are committed, and the spec embeds each route's **docstring**.
Editing a docstring on any `@router` handler — not just changing a signature or
model — makes the committed spec stale and fails "Backend spec is up to date".
Regenerate and commit the result whenever a route's code or docs change.
