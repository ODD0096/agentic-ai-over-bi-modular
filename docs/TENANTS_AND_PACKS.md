# Organisations, dashboard packs and the Azirra demo tenant

The platform is sold to many organisations. ECL Narrator (Sahra Gulf Bank, credit risk) is one of them. Azirra Basin
Energy (a fully synthetic oil and gas company, app name **Agentic AI over BI**) is the second. Nothing in the platform
code assumes a bank or ECL; an organisation's data, wording and dashboards are configuration and content.

## Tenants (`auto_ontology/server/tenancy.py`)

A person belongs to exactly one organisation (tenant). The mapping lives on the server, in the `platform_store`
database:

| Table | Holds |
|---|---|
| `tenant` | one row per organisation: app name, display name, catalog database (its warehouse), its source-system databases (`source_databases`), dashboard kind (`ecl` or `pack`), agent persona, the one-line domain brief the AI prompts use, home title, input placeholder, short label and data banner (synthetic tenants) |
| `user_tenant` | who works for which organisation, who assigned them and when |
| `tenant_access_denial` | security evidence: every request for another organisation's data (who, what, where) |

Rules:

- **Fail closed.** A person without an organisation gets 403 everywhere and sees no data. The first time the table is
  created, the people who already exist are mapped once (accounts on the reserved `demo.example` domain to the demo
  tenant, everyone else to the reference tenant). After that an administrator assigns people
  (`PUT /api/tenancy/assignments/{user_id}`).
- **Chat** may only use the organisation's catalog database: `tenancy.tenant_database()` forces `target_db`, a request
  naming another database is refused (403) and recorded, and the chat worker narrows its connectors to that one
  database, so retrieval and SQL execution cannot reach another organisation's tables.
- **The Data page** (`GET /api/datasources/dbs`) lists only the organisation's own databases: its warehouse first,
  then its source systems (`Tenant.databases()`). `GET /api/schemas/{db_id}` answers 404 for another organisation's
  database. The frontend routes pass the signed-in person to the API (`proxyToBackend(req, { userId })`).
- **The credit-risk workspace** (its dashboard, reports, decks, agent tasks, automations, skill tests) reads the bank's
  database directly, so its routes carry the `ecl_workspace` dependency: only organisations with the `credit_risk` module pass. The routes
  that are product-wide (chat models, speech, chat pages, the chat home's cards and suggestions) answer per tenant.
- **The browser** reads `GET /api/tenancy/me` (server side, in the root layout) and gets only its own organisation's
  public configuration: the top bar shows its app name and label, the data banner, the home title and placeholder,
  and the nav shows only modules that work for it.
- **Accounts across organisations** (roadmap spec 0.3): the auth library's admin endpoints (`/api/auth/admin/*`: list
  users, set role or password, impersonate, ban, remove), the invitation routes (`/api/invitations/**`) and the
  `/settings/users` page are for platform administrators only (`frontend/auth/platform-admin.ts`, the same rule as
  `tenancy.is_platform_admin`: listed in `PLATFORM_ADMIN_USER_IDS` and exactly `admin`). An organisation's
  administrator is sent to `/admin/people`, which lists only their organisation. Inviting people, changing a role
  and resetting a password inside one organisation have no organisation-scoped route yet: until they do, the
  platform administrator does them.
- **The frontend's own tables** (spec 0.3): `acronyms`, `prompts` and `conversation_analytics` carry `tenant_id`;
  their routes read and write the caller's organisation only (`frontend/auth/tenant-scope.ts`, which asks the backend),
  and the chat agent gets only the asker's organisation's acronyms and prompts. Acronym names are unique per
  organisation. `/api/analytics` returns the caller's organisation's questions only. Rows from before have no
  organisation and are shown to nobody until `scripts/p0_attribute_legacy_rows.py` gives them one (analytics by
  each asker's assignment; acronyms and prompts to the organisation named with `--unowned-to`). `configurations`
  holds platform-wide switches (one row per key, also read by the ingestion service): reading stays open,
  changing them is for platform administrators.
- **Every backend request names a person** (roadmap spec 0.4): the identity middleware answers 401 to a request
  without a signed identity, except the health checks and the API description (`identity.PUBLIC_PATHS`); the
  frontend's `proxyToBackend` always forwards the signed user. Scripts sign with `identity.signed_headers`.
- **The inherited catalogue routers** (connections, datasources, exploration, search, terms, tags, SQL attributes,
  metadata, semantic compilation, model import and export) carry one dependency, `scope.tenant_scope`: 403 without
  an organisation, and the organisation's database, schema and table ids bound to the request. The DAL's zone
  resolver (`dal.users.resolve_accessible_catalog_ids`) never returns more than those, so every listing that goes
  through it is the organisation's; search adds the same bound per object type. Objects named in a path or body
  are checked (`TenantScope.require`): another organisation's is a 404, recorded in `tenant_access_denial`. Terms,
  SQL attributes and custom analyses are the organisation's when every table they touch is (a term shared by two
  organisations' tables is shown to neither). Tags belong to the organisation of their author (no author: shared,
  as the PII tag); rename and delete only when everything a tag labels is the organisation's. What acts on every
  organisation is for platform administrators (`scope.platform_admin_only`): connection management, semantic
  compilation trigger and reset, model import, rule changes. Model export without databases exports the
  organisation's, not every database. `auto_ontology/server/tests/test_route_coverage.py` fails for a new route that
  neither resolves the organisation nor is on its reasoned allow-list.
- **An answer's composed page** (`GET /api/openui/answer/{id}`) is read only by the person who asked: the backend
  stores the owner (`chat_page.owner`) and answers 404 to anyone else. Pages from before owners were kept read as
  not composed, so the owner's view composes them again.

## One engine, modules and profiles (since 8 Nov 2026)

Every organisation uses the same dashboard engine and the same features; nothing is built for one organisation only.
The bank's former credit-risk page (`/ecl-risk`, `components/eclRiskPage`) is now the **Credit risk (IFRS 9)** module
on this engine, served from its module folder `modules/credit_risk/` (see `docs/MODULE_STRUCTURE.md`); `/ecl-risk` redirects there (with `?tile=` kept), and the old
page stays in the code base as the reference it was ported from.

- **Modules** (folders under `modules/`, plus the not yet moved ones in `packs/modules.yaml`) are business functions (executive, credit_risk, operations, commercial,
  supply_chain, hse — the five Azirra uses are marked `status: placeholder` until they are reworked, shown as
  "Placeholder" in Admin → Modules; a Budgeting & Analysis module comes next), each with the business functions it serves. An
  organisation lists the modules it uses (`Tenant.modules`); each dashboard in its pack names its `module:`; the
  catalog shows the dashboards of its modules only.
- **Workspace tools for everyone** (phase 4): agent tasks, automations (schedules, alerts on a dashboard's headline
  figure, approvals, audit), tests (answer test cases, AI judge, skill tests) and canvas (spaces, pages, the page AI,
  synthesis) work for every organisation on its own data through `auto_ontology/server/workspace.py`: the
  organisation's headline figures from its own dashboards (`facts`), its schema, read-only SQL on its warehouse, and
  its name and brief for prompts. Their tables carry `tenant_id`; another organisation's row is a 404. Scheduled and
  triggered reports use the shared deck engine (`packs/reports.build_deck`), with every filter of the pack. Only the
  retired credit-risk page's own APIs (`/ecl-dashboard/*` data, its ECL report and AI deck) still require the
  `credit_risk` module (`tenancy.require_module`).
- **Profile** (`Tenant.profile`: `entity_type` commercial | government | non_profit, `sector`, `fiscal_year_start`).
  A dashboard or tile with `when: {entity_type: [commercial]}` is only shown to organisations that fit; a headline row
  can be limited with `row_when: {EBITDA: {entity_type: [commercial]}}` (EBITDA for commercial entities, not for a
  government entity).
- **Periods** per pack: `periods:` (ids `month quarter ytd year mom 3m qtd`, with the pack's labels) and
  `default_period`. `period_basis: snapshot` (balances at month-ends) compares the latest snapshot with the previous
  month-end (MoM), three month-ends back (3M), the last quarter-end (QTD) or the last year-end (YTD).
- **Filters**: any number (`filters:` with `id`, `label`, `all_label`, `options_sql`); each is a query parameter
  (`?region=…&product=…`) and a `:token`.
- **Shared SQL**: `with:` (named CTEs, e.g. the two snapshot dates and the filtered loan book) is put in front of every
  tile, badge and evidence query, so all read the same definitions.
- **Thresholds**: `thresholds:` (name: default) become `:tokens`; a reader's own thresholds from Personalisation (or
  the organisation's policy) override the defaults. Dashboards show **no verdict badges** next to the title (product
  owner, 8 Nov 2026: the ECL narrator's Coverage band and Risk level were removed, and no dashboard draws `badges:`).
- **Chart types** added for the bank's module, available to every pack: `donut` (rows label/value/prev; total in the
  centre), `pairbars` (label/a/b/a_prev/b_prev with `series: [A, B]`), `radar` (label/value/prev, 3–8 axes),
  `columns` (vertical columns: label/value/prev and an optional short `code` under the column; the largest in the
  accent) and `exposures` (the largest positions: customer, stage, stage_at_start, ead as a pale bar, ecl as a lime
  chip, "was S2" when the stage moved). On a slide `columns` is drawn as bars and `exposures` as its table.
- **Palettes** (Admin → Brand): *Linear* (default) changes the accent only; *Frontier classic* is the whole original
  look in the light theme — white page, soft grey rounded tiles, ink-black text and series, violet lead, lime accent —
  and an organisation on classic starts in light unless the person chose dark.
- **Analyse** on every tile is in the reader's language (Arabic too) and their AI Insights skill; a tile's own
  `evidence:` queries (title, sql, formats, calc) add the why, e.g. ECL moved to a worse or better stage,
  remeasured, new and departed accounts per country. Links `?tile=<id>` open a tile's analysis.

## Admin console (`/admin`, `components/admin/`)

Administrators have their own console in the manner of Linear: a dark frame with a sidebar and the page on a sheet, no
dashboards. `/admin` (Overview: people, sign-ins in the last 7 days, questions per day for 14 days, answer ratings, what
is set up — counts of rows only, `GET /api/packs/admin/overview`), `/admin/people` (business functions),
`/admin/dashboards` (profile, modules, who sees which dashboard, with a Preview link per dashboard), `/admin/feedback`
(thumbs, scores and comments on the chat's answers, `GET /api/packs/admin/feedback`), and every former Settings page
(predictions, data, accounts and invitations, single sign-on, assistant, import and export) in the same sidebar. An
administrator starts in the console; "Open Frontier Finance" goes to the app, whose nav rail links back ("Admin").
The sidebar's foot has the light/dark switch and **Sign out**.

### AI refresh (`packs/refresh.py`, `/admin/ai-refresh`)

Every minute a worker in the backend (one at a time, a Postgres advisory lock) checks every organisation: its data
stamp is the as-of date, the catalog version, the rows of every dashboard's headline tile at the default view and the
versions of its own prompts and AI skills. When the stamp changed, it forgets the cached dashboard results and writes
again, in the background: the analysis of every tile at each dashboard's default view (so ✦ Analyse opens at once; a
tile whose rows did not change keeps its analysis), the home's proactive cards, the chat's starter questions (keyed on
the stamp) and the dashboard suggestions of everyone who has them. Admin → **AI refresh** shows the last check, the
data date, each run with what it wrote and what could not be written, and **Refresh now**. Checks and runs are kept in
`ai_refresh_state` and `ai_refresh_run`. `AI_REFRESH=0` switches the worker off; `AI_REFRESH_SECONDS` and
`AI_REFRESH_WORKERS` (analyses written at once) tune it. Same for every organisation. A person with their own AI
Insights skill, or reading in Arabic, still has their analysis written when they open it.

### AI library: Tools, Skills, Prompts (`packs/library.py`, `components/admin/AdminLibrary.tsx`)

- **Tools** (`/admin/tools`) — what the platform can do: *PowerPoint deck* (Reports' download and schedules), *Tile
  analysis* (✦ Analyse), *Dashboard suggestions* (New dashboard), *Brand designer* (Admin → Brand). A tool is code and
  the same for everyone; it has skill slots — a **content** skill (what to write, in which voice) and, for documents, a
  **format** skill (accent colour, callout colour, title and body fonts, decision boxes). The administrator picks the
  skill per slot and can switch a tool off (its endpoints then answer 403; dashboard suggestions fall back to the
  examples). "Download a sample deck in these skills" shows the effect at once.
- **Skills** (`/admin/skills`) — built-in (the report styles, three deck formats: Storyline, Minimal, Board print, and
  each module's `skills/*.md`), read-only with "Copy to edit"; the organisation's own (`org_skill`) start as a draft, are
  used only after an administrator approves them, and a change makes them a draft again. Retiring a skill takes it off
  every tool that used it. The source line under every slide is not a setting: every figure names where it comes from.
- **Prompts** (`/admin/prompts`) — every system prompt of the AI pipeline (`packs/prompts/*.md`,
  `modules/<id>/prompts/*.md`) with the tools and agents that use it; an administrator can give the organisation its own
  version (`org_prompt_override`) and go back to the shipped one. The pipeline reads prompts through
  `library.prompt_text` (tile analysis, dashboard suggestions, brand designer, and module guidance for reports and the
  canvas). The grounding checks in code are not prompts and cannot be edited away.
- Every change asks for a reason and lands in `org_admin_audit`. Tests: `packs/tests/test_library.py`.

The product is called **Frontier Finance** for every organisation; the top bar shows the organisation next to it
("Sahra Gulf Bank · fictional", "Azirra Basin Energy · synthetic"). Quick sign-in (local demo) asks for the company
first, then the role. The user screens follow the person's light/dark choice (Linear-like tokens in `app/globals.css`).

## Admin view per organisation: Admin → Dashboards and access (`packs/admin.py`, `DashboardsAdmin.tsx`)

Each organisation's administrators manage its dashboards themselves (the API checks the administrator role and only
ever reads or changes the administrator's own organisation):

- **Organisation**: type (commercial company, government entity, non-profit), sector, fiscal year start. Saved with a
  reason in `tenant_setup` (on top of the tenant's seed configuration); dashboards and tiles with `when:` follow it.
- **Modules**: switch the business-function modules on or off (with a reason).
- **Who sees which dashboard**: per dashboard (curated, and dashboards people shared with the organisation) the
  business functions it is pushed to. Toggling functions is a **draft**; **Publish** asks for a reason and makes it
  version n+1 (`org_dashboard_assignment`). Until a curated dashboard is published, the functions of its module
  (`modules.yaml`) see it; a shared dashboard is seen by everyone until it is pushed.
- **People**: each person's business function(s) (`org_person_function`). Administrators see everything; a person
  without a function sees every dashboard, and the page counts them so the administrator can assign one.
- **Audit trail**: every change with who, when and the reason (`org_admin_audit`).

The switcher, opening a dashboard, the export and the list of shared dashboards all apply it
(`dashboards.visible_dashboards(tenant, pack, uid)`, `admin.sees`).

## Dashboard packs (`auto_ontology/server/packs/`)

Every organisation gets its curated dashboards from the **modules** it uses (`modules/<id>/dashboards/`), each tile
one read-only SQL statement on the module's data contract; the organisation's **binding**
(`modules/<id>/data/bindings/<tenant_id>.yaml`) maps its own tables onto that contract, run through the platform's
connectors, so any supported warehouse works. `packs/content/<tenant_id>.yaml` holds only what is the organisation's
own (as-of date, glossary, targets, data version, source names, filters). Selling the platform to a new organisation
means writing its bindings (see `docs/MODULE_STRUCTURE.md`).

- Tile types, each drawn by the generic renderer (`frontend/components/packs/`): `kpis` (headline strip with change
  and policy target), `line` (multi-series, optional dashed series and a target line from a target row), `bars`
  (ranking with the previous period as a tick), `stacked` (columns), `waterfall` (bridge; it states whether the steps
  add up to the end figure), `heatmap`, `pareto` (with the running share stated), `balance` (where a flow went),
  `events` (timeline) and `table`.
- Tokens the server fills with validated values only: `:cur_start :cur_end :prev_start :prev_end :trend_start :asof`
  (from the period: month, quarter, year to date, 12 months; the previous period is the same span just before) and
  each filter (`:division`, checked against its options query).
- Grounding: every figure on a tile is a row of its query; derived values (a change, a running share, a total of the
  rows) say how they were made on the tile. Each tile names its sources and links to the chat with a question
  ("Ask about this"). Metric definitions with status (certified, provisional), owner and formula, the policy targets
  and the dataset version come from the pack's `glossary_sql`, `targets_sql` and `version_sql`; the status is shown in
  "Methodology, definitions and sources", never as a badge in a tile header.
- Readable sources, no codes on screen: every tile carries `source_labels: [{table, label, system?}]` next to the raw
  `sources`. The label is the first clause of the table's catalog description, else the table name humanized (schema
  dropped, underscores as spaces, sentence case: `well_ops.production_daily` → "Production daily"); `system` is the
  source system's description by schema, from the pack's optional `sources_sql` (`schema, description`). The footer
  shows the labels; the raw table name is only in the tooltip (`dashboards.source_labels`, cached per catalog
  version). Row texts (labels, series, events, table cells) use names, not ids: the pack's SQL joins the master data
  (well, equipment, facility names) instead of showing `W-…`, `EQ-…`, `FAC-…`, `PL-…` or `CT-…` codes.
- Plain names: a dashboard has a short title and no subtitle; a tile subtitle states only the unit and grain (and, where
  a figure is derived, the formula), never commentary.
- The chat home of a pack tenant shows up to three cards: the largest movements among the figures each dashboard
  lists under `cards`, worst first, written from the rows by code (no model). Suggested questions are generated from
  the organisation's own catalog (tables, columns, descriptions) and stored per organisation and catalog version.

API: `GET /api/packs/dashboards` (catalog: dashboards with their module, periods, default period, filters, modules),
`GET /api/packs/dashboards/{id}?period=&<filter>=…` (every filter of the pack by its id).
From Python: `dashboards.dashboard(tenant, dash_id, period, filters, uid)` returns the same dashboard with its tiles.

**Moving between dashboards** (`frontend/components/packs/DashboardSwitcher.tsx`): one frosted capsule above the
dashboard: a round ← button, a short dash per dashboard (the curated ones grey, the person's own and the shared ones
blue), the current dashboard as a dark pill with its name, a round → button, and a separate round **+** that starts a
new dashboard (the name dialog). Dashes are links with the dashboard's name as label and tooltip; the arrows and the
←/→ keys (when the switcher has focus) go to the previous/next dashboard and wrap around. It is a `nav` with
`aria-current="page"` on the current dashboard; on a phone the dashes shrink and the name is cut with an ellipsis.

Line charts draw a thin vertical guide at the hovered month with a dot on each series, and the tooltip follows that
month. Approved forecasts are shown on the Forecasts page (and as forecast tiles on a person's own dashboard), not as a
strip on the curated dashboards.

## Your own dashboards (`auto_ontology/server/packs/custom.py`)

Anyone in an organisation with a pack can make dashboards of their own on `/dashboards`: in the switcher they follow the
curated dashboards as blue dashes (the tooltip says "Yours", "Yours, shared with your organisation" or "Shared by …"),
and the round **+** opens the purple **What should it show?** dialog (the same look as the bank's dashboard): the person
describes the dashboard. **Compose** first asks up to three questions that sharpen the request (`POST
/api/packs/custom-dashboards/interview`, prompt `packs/prompts/dashboard_interview.md`): who it is for, which
measures, the breakdown, the period — each with answer options from the organisation's own modules, filters, periods
and tiles, and room for the person's own words; they answer what applies, **Skip questions** or go **Back**. The
answers go with the request to `POST /api/packs/custom-dashboards/compose` (Admin → Tools: *Dashboard composer*), which asks the model for a title, up to six existing
pack tiles that answer it and up to three questions for new tiles where none fits; the new tiles are AI tiles, each
checked and run before it is added. **Start empty** keeps the old way (a name, then add tiles by hand).
A dashboard opens at `/dashboards/mine/{id}`; its owner edits it in place (Edit dashboard): **Add from library**, **Ask
AI for a tile**, move a tile up or down, remove it, **Rename**, **Share with my organisation** (a switch) and **Delete**
(confirmed in an in-app dialog). The period and filter pickers work as on the curated dashboards. Nothing on it is
specific to one industry.

**Analyse.** Every tile with rows, on the curated dashboards and on your own, has a **✦ Analyse** pill. It opens the
tile large in the purple pop-up: a headline, *Why is this flagged?* (three findings with a severity), *Recommended
actions* (each with the team that acts), **Refresh analysis** and **View evidence**. `GET
/api/packs/dashboards/{id}/tiles/{tile}/insight` (`packs/insights.py`) builds the evidence in code from the tile's own
rows (each row with its previous period and change, the tile's computed takeaway, its target and metric definitions);
the model (the insights model, Opus via the Claude CLI) may only quote figures from it; every sentence is checked with
the same grounding check as the bank's insights, retried up to twice, and a figure not in the data is shown as such.
The analysis is saved in `pack_tile_insight` per tile, period and filter, and Refresh writes it again only when the
tile's rows changed.

Tiles come from three places:

- **The library**: every tile of the organisation's pack, grouped by dashboard, previewed with this period's rows. The
  dashboard stores a *reference* (dashboard id + tile id), not a copy: it is drawn from the same query, cache, metric
  definitions and targets as the curated tile. A tile that leaves the pack shows that it is gone.
- **An approved forecast** (the library's **Forecasts** group): the person picks a prediction that has an approved
  (official) forecast, the widget (its kinds and their descriptions come from `GET /api/predict/insights/forecast-tiles`)
  and the months ahead, and sees the tile with the latest approved forecast before adding it. The dashboard stores a
  *reference* `{source: forecast, spec_id, kind, horizon, title}`; every time it is drawn the server reads the latest
  official run (`predict.insights.forecast_payload`) and the tile renders `ForecastWidget`. A forecast that is no longer
  approved shows an empty state saying so. The tile is marked with a quiet **AI forecast** tag; its footer names the
  approved forecast version.
- **An AI tile**: the person asks a question. The platform's model (`llm_invoke`) gets the organisation's own schema
  (`tenantdb.schema_text`), the period tokens and the pack's filters, and returns ONE SELECT, a tile type (`kpis`,
  `line`, `stacked`, `bars`, `pareto`, `table`), a number format and the result columns to draw (`x`, `series`,
  `label`, `value`, `prev`). The server accepts it only if it passes `custom.ai_guard`: one read-only statement
  (`tenantdb.guard`: SELECT/WITH, no semicolon, no write or session keywords), no `SELECT INTO`, no system catalogs,
  `pg_*`, `set_config`/`current_setting` or `dblink`, only the known `:tokens`, and every `schema.table` it reads is a
  table of the organisation's own catalog. It runs, capped at 500 rows, on the organisation's database only, through
  `tenantdb.query`; the mapping renames columns and never changes a value. A refused or empty answer goes back to the
  model with the reason (three tries at most). The person sees the tile with its rows, its source tables and the query
  before **Add to dashboard**; the proposal is kept server-side for a day (`user_dashboard_tile_proposal`), so a browser
  cannot submit SQL of its own. A stored AI tile is checked again every time it runs. On the tile: an *AI-made* badge,
  the question, the query ("The query these figures come from"), its sources and "Ask about this".
- **A visual pinned from chat** (`POST custom-dashboards/{id}/pins`, `frontend/components/chatPage/PinToDashboard.tsx`):
  under a data answer, **Pin to dashboard** asks which of the person's own dashboards (or a new one) gets it. No model
  runs (ADR-14): the browser sends the conversation id, the answer's SQL and how the chat drew it (chart type, x and
  value columns, labels, format); the server accepts the SQL only when it is an assistant answer in the person's own
  conversation (`frontend.messages`) **and** the server's own record says the chat ran it for that person in this
  organisation (`harness_rag.capability_call`, `data.sql_read`, completed, same tenant, user and conversation, by SQL
  hash; without the harness, the analytics row the chat route writes). Messages added from the browser have neither
  record, so they cannot be pinned (409). The statement's `database.` prefix must be one of the organisation's
  databases; it is then held to `custom.ai_guard` on that database's catalogued tables and run read-only through
  `tenantdb.query`. The chat's chart becomes a `line` (dated x), `bars` (one value), `kpis` (one row) or `table` tile;
  the rows are renamed or unpivoted only. The tile re-runs the same statement on every render (it keeps the
  question's own dates, so it does not follow the period picker, and says "period as asked"); if it can no longer be
  read, the rows read when it was pinned are shown with a **Snapshot** tag and their date.
- **The grid**: each tile keeps `layout` = `{x, y, w, h}` on 12 columns of 56 px rows (`custom.place`: a tile without
  one is placed first fit by type — headline figures full width, charts a third, tables half). In edit mode the owner
  drags a tile by its handle or resizes it by its corner (`frontend/components/packs/DashboardGrid.tsx`, no library);
  other tiles make room and rise to close gaps, and the places are saved with `PATCH {layout}`, which refuses places
  outside the grid or on top of each other. Arrows on the handle move a tile, Shift + arrows resize it; ↑/↓ swap it
  with its neighbour. At 760 px and below the grid is one column in reading order.

Stored in `platform_store`, created idempotently on first use:

| Table | Holds |
|---|---|
| `user_dashboard` | id, `tenant_id`, `owner_id` (user id), title, `shared`, `tiles` (jsonb, in order: `{key, source: pack, dashboard_id, tile_id, title}`, `{key, source: forecast, spec_id, kind, horizon, title}` , `{key, source: ai, question, sql, type, format, mapping, title, subtitle, x_type, better}` or `{key, source: chat, question, conversation_id, database, sql, chat: {type, x, values, labels, format, x_type}, type, pinned_at, snapshot: {at, rows, sources}}`; every tile may carry `layout: {x, y, w, h}`), created and updated |
| `user_dashboard_tile_proposal` | AI tiles shown but not yet added: id, `tenant_id`, `owner_id`, question, spec |

Rules: every route resolves the organisation with `tenancy.require`; a dashboard of another organisation answers 404 and
is recorded in `tenant_access_denial`; a colleague's dashboard is readable only when shared; only the owner changes,
reorders, shares or deletes it (403 otherwise); at most 40 dashboards per person and 24 tiles per dashboard.

API (all under `/api/packs/`, relayed by `frontend/app/api/packs/[...path]/route.ts`):

| Route | Request | Answer |
|---|---|---|
| `GET tile-library` | | `{dashboards: [{id, title, tiles: [{tile_id, type, title, subtitle}]}]}` |
| `POST ai-tiles` | `{question, period, division}` | `{proposal_id, tile, windows}` (`tile` as a pack tile, plus `sql`, `question`, `source: ai`); 422 when no valid tile could be written, 503 when the model is unavailable |
| `GET custom-dashboards` | | `{dashboards: [summary]}`, summary = `{id, title, shared, mine, owner_name, tiles: [{key, source, dashboard_id, tile_id, title, question}], updated_at}` |
| `POST custom-dashboards` | `{title}` | summary (201) |
| `GET custom-dashboards/{id}?period=&division=` | | summary with `tiles` drawn (rows, sources, `source_labels`, errors; a forecast tile has `forecast` = widget data or null with a `notice`) + `period`, `period_label`, `windows`, `filters`, `glossary`, `targets`, `dataset` |
| `PATCH custom-dashboards/{id}` | `{title?, shared?, order?: [every tile key], layout?: {key: {x, y, w, h}}}` (422 for a place outside the 12 columns or an overlap) | summary |
| `POST custom-dashboards/{id}/pins` | `{conversation_id, sql, visual: {type, x?, values, labels, format?}, title?}` | summary + `pinned` key (201); 403 not your dashboard, 404 not in your conversation, 409 not recorded as run by the chat for you here, 422 refused by the guard |
| `DELETE custom-dashboards/{id}` | | `{deleted: id}` |
| `POST custom-dashboards/{id}/tiles` | `{source: pack, dashboard_id, tile_id}`, `{source: forecast, spec_id, kind, horizon?, title?}` (422 for an unknown kind or a horizon outside 1–36, 409 without an approved forecast) or `{source: ai, proposal_id}` | summary |
| `GET forecast-preview?spec_id=&kind=&horizon=` | | `{kind, kind_label, horizon, data}` (the widget data of the latest approved forecast); 422 for an unknown kind, 409 without an approved forecast |
| `DELETE custom-dashboards/{id}/tiles/{key}` | | summary |

Front end: `frontend/components/packs/CustomDashboard.tsx` (the dashboard, its editor and dialogs), the shared tile in
`frontend/components/packs/tiles.tsx`, the route `frontend/app/dashboards/mine/[id]/page.tsx`. Unit tests of the guard,
tile validation, mapping and order: `auto_ontology/server/packs/tests/test_custom.py`; pins and the grid:
`auto_ontology/server/packs/tests/test_custom_pins.py` and `e2e/tests/pin-to-dashboard.spec.ts`; readable source names and forecast
tile references: `auto_ontology/server/packs/tests/test_sources.py`. From Python (reports, exports):
`custom.render_dashboard(tenant, uid, dash_id, period, filters)` returns a person's dashboard with every tile drawn.

## The Azirra Basin Energy demo tenant

Tenant `demo_mena_energy_001`, label **ABE · SYNTHETIC DEMO** in the top bar (the full-width data banner was removed
at the product owner's request on 8 Nov 2026; the label still marks the data as synthetic). Every company, field, well, plant, terminal, counterparty, supplier, person and figure is invented.

**Data** (`dev_tools/gen_azirra_energy.py`, seed 42173, dataset `abe-2026.10-v1`, profiles small / medium / large):
the warehouse database `demo_mena_energy_001` with one schema per synthetic source system —
`well_ops`, `petro_scada`, `eam_maint`, `logistics_tms`, `crm_contracts`, `erp_finance`, `hse_portal`, `env_reporting`,
`market_context`, `demo_meta` (source systems, dataset version, metric definitions, policy targets, people), and
business-support sources any organisation has, with five years of history (Nov 2021 – Oct 2026) and their own random
stream so the story below is unchanged: `utilities` (site power per facility), `fleet_ops` (diesel per depot),
`hr_workforce` (monthly headcount, regular and overtime hours per unit), `it_service` (service tickets), `ops_supply`
(spare-part issues) and `crm_contracts.gas_nomination_daily` (customer nominations). Each has a trend, an annual season
and noise, so the prediction engine finds targets that are genuinely forecastable next to ones where a simple rule wins.
Window 1 Nov 2023 – 31 Oct 2026; about 320,000 rows in the medium profile (daily production for 72 wells, hourly
compressor telemetry, work orders, downtime, pipelines, tanks, cargoes, invoices in USD/AED/SAR/OMR, costs, purchase
orders, safety events, flaring and illustrative emission estimates).

The drivers are coherent: Arps decline and shut-ins drive well output; compressor availability caps gas throughput
(excess gas is choked back at gas wells or flared); pipelines move field oil into terminal tanks; a weekly lifting
programme lifts cargoes; invoices price cargoes on the synthetic benchmark plus the contract differential; revenue is
allocated back to fields by delivered volume; costs, flaring, emissions and HSE follow activity. Reconciliations hold
by construction (tank balance, pipeline balance, invoices = allocated revenue).

**The story** for *Why did profitability weaken in Eastern Operations despite stable production?* (Aug–Oct 2026
against May–Jul 2026): Eastern oil output is flat (−1.7%) but its operating margin falls about 16% while Western falls
about 8% (price only). The causes are in the data: compressor C-202 at the East Gas Plant failed on 12 Aug after its
preventive maintenance was deferred (rising vibration in the telemetry, gas choked back and flared), its maintenance
supplier's on-time delivery collapsed, the Saffa term contract renewed on 1 Aug with a wider discount, an emergency
repair hit costs, and the benchmark price fell for both divisions.

**Set up or reset** (only this tenant's database is touched):

```bash
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --profile medium --reset < dev_tools/gen_azirra_energy.py
```

The warehouse is what the dashboards, the chat and the predictions read. Next to it, the source systems are databases of
their own (`scripts/split-azirra-sources.sh`, run by `start-demo.sh`), each a copy of the schemas that system owns:

| Database | Schemas |
|---|---|
| `azirra_sap_s4hana` | `erp_finance`, `sap_hcm`, `sap_pm`, `sap_pp`, `ops_supply`, `hr_workforce` |
| `azirra_scada_historian` | `petro_scada`, `well_ops`, `utilities` |
| `azirra_maximo_eam` | `eam_maint`, `fleet_ops`, `it_service` |
| `azirra_hse_env` | `hse_portal`, `env_reporting` |
| `azirra_commercial` | `crm_contracts`, `logistics_tms`, `market_context`, `weather_service` |

Foreign keys into another system's schema are left out of the copies (separate systems share no keys; the columns
stay). All six databases are registered as connections (`CONNECTION_STRINGS` in `.env`, and `scripts/demo_setup.py`
adds a stored connection for each source database, because the ingestion service reads `CONNECTION_STRINGS` only while
the catalog has no connections) and ingested into the catalog; the Data page shows Azirra exactly these six.

**Six dashboards** (the module folders `modules/executive`, `operations`, `commercial`, `supply_chain`, `hse`, all
placeholders; ids unchanged so links stay; renamed to plain names on 8 Nov 2026): Overview (`executive`: headline figures, margin trend, operating margin bridge, field scorecard), Fields and
wells (`field-well`: production by field, uptime heatmap, largest well declines, well downtime by cause), Gas
processing (`gas-processing`: inlet against compressor capacity, plant gas balance, vibration against the alarm level,
compressor events), Commercial margin (`commercial`: revenue bridge by benchmark, differential, volume, gas and FX,
realized price against benchmark, counterparties, term contracts), Supply chain (`supply-chain`: tanks, cargo delays,
pipeline balance, supplier reliability) and Safety and environment (`hse`: rolling TRIR against target, modelled
emissions, flaring, events by type).

## Tests

`e2e/tests/tenancy.spec.ts`: the Azirra login sees its app name, label, banner and six dashboards in the switcher, the
arrows and ←/→ keys move between them (wrapping around), every tile names its sources readably (the table only in the
tooltip) and none failed, no CERTIFIED/PROVISIONAL badge in a tile header, no "Approved forecasts" strip, no internal
codes (`FLD-`, `FAC-`, `EQ-`, `PL-`, `CT-`, `W-`) in the page, no bank wording anywhere, the division filter and the bridge reconciliation, no
credit-risk modules in the nav; its chat home speaks about its own business; the bank's API and chat database are
refused (403); no horizontal scroll at 375 px; the bank login keeps its workspace and is refused the energy database.

`e2e/tests/custom-dashboards.spec.ts`: Azirra builds a dashboard from two library tiles, renames, reorders and shares
it, finds it in the switcher after a reload (and leaves and returns to it with the arrows) with the division filter
applied, adds an approved forecast from the library's Forecasts group (previewed, stored by reference, tagged AI
forecast; skipped when no forecast is approved), a colleague may read but not change it,
the bank gets 403/404 for it, it is deleted through the in-app dialog; an AI tile is one validated SELECT on the
organisation's own tables (skipped with the reason when the model is unavailable); no horizontal scroll at 375 px.

## Predictions

Every organisation gets Predictive Intelligence (discovery from its own ontology, governed models, approved
forecasts): see `docs/PREDICTIVE_INTELLIGENCE.md`.

## Not built yet

- Agent tasks, automations, AI reports and decks still read the credit-risk database: they are hidden and refused for
  pack tenants until they are made tenant-neutral.
- Catalog pages (Discovery, Terms, Analysis, Exploration) still list every connected database.
- Data Rescue (the brief's 18 defect fixtures with quarantine and repair), scenario simulation and decision
  optimisation are not built.

The two conversations the demo account held before the split (credit-risk questions asked while it still saw the
bank's data) were deleted on 8 Nov 2026 at the product owner's request, through the app's own delete route.

## PowerPoint export and weekly reports (`auto_ontology/server/packs/reports.py`)

**Export** on a dashboard downloads this dashboard or all of them as a PowerPoint deck in a consulting storyline: an
executive summary of the largest movements, then per tile an action title that states what happened (computed from
the tile's rows), a subtitle with the measure, period and scope, a native chart next to a compact table, a takeaway and,
per dashboard, its question as a decision bar (`packs/deck.py`). A **writing style** can be chosen: a built-in skill
(Board pack, Operations weekly, CFO brief, Safety and environment brief) or a prompt of the organisation (yours or
shared, `/packs/reports/prompts`); one model call rewrites titles and takeaways, and a rewrite is kept only when every
figure in it is in that slide's facts. The deck is drawn on the server from the tiles' own read-only queries: native PowerPoint charts (line, stacked and clustered
columns, bars, a waterfall with its steps) and tables (scorecards, heatmaps with colour, events), a slide of headline
figures with their change, a section per dashboard, readable source names and the period on every slide. Six
dashboards make about 40 slides in under a second. Your own dashboards (`mine:<id>`) and forecast tiles are included.

**Export → This dashboard / All dashboards** (owner, 18–19 Nov 2026) asks an agent for the deck; the menu chooses
**Made by** — **Opus 5.5** (the default: Claude Code on Opus 5.5 writes the deck itself as native python-pptx, a few
minutes; runner mode `direct`) or **SlidePoise** (below; Opus 5.5 plans, rebuilds and reviews, Codex draws the slide
images, which Claude Code cannot) — and **Slides** (3–15, default 10; not tied to the number of tiles: the agent splits,
combines or adds slides and shows a labelled gap where the data has nothing). The chosen writing style or prompt goes
into the agent's brief. **The instant deck is never delivered to a person** (owner, 19 Nov 2026: "I never want to see
these ugly slides again"): it is only the agents' source material. While the deck runner is down a request waits in the
queue and starts when it is back. Weekly reports ("Make it now" and the schedule) queue the same agent deck — the
schedule keeps its **Made by** (default Opus 5.5) and **Slides** (default 10) — and the deck lands under Reports when
it is ready. Admin → Tools no longer offers a sample instant deck.
Agents ask for the same deck through the harness capability `report.deck` (ADR-21).

**Designed deck (SlidePoise)** (`packs/designed.py`, Admin → Tools: *Designed deck*): the same
report designed slide by slide by an AI agent. The backend builds the instant deck first and reads from it, per slide,
every text, table and chart series: that is the brief and the data the agent may use. The deck runner on the host (the
Claude CLI proxy, `~/tools/claude-cli-proxy/deck_runner.py`, `DECK_RUNNER_URL`) runs Claude Code on Opus 5.5
(`DESIGNED_DECK_AGENT`, default `claude`; `codex` runs Codex alone) with the SlidePoise skill: it plans, has Codex draw
each slide (`slide-image`), rebuilds it as
editable PowerPoint and reviews the rendered result, in the organisation's colours (Admin → Brand) and for its
management team. About 30 minutes for 10 slides, one deck at a time; jobs wait in a queue (`pack_designed_deck`) and a
worker in the backend starts and follows them, also after a restart. The returned deck is checked: every number on a
slide and every chart value must be in the brief or the data (page numbers, small counts and years excepted). A deck
that passes lands under **Reports** as "designed with SlidePoise"; one with a number the data does not have is kept as
"needs review" with those numbers listed. Reports → **Designed decks** shows each one waiting, being designed (with
what the agent says it is doing), ready, needing review or failed; a waiting one can be cancelled. When the runner is
not reachable, decks wait and the page says so.

**Weekly reports**: Export → Weekly report…, or Reports → New weekly report: a name, the dashboards, a weekday and hour
in your time zone, the period, who makes it (Opus 5.5 or SlidePoise) and how many slides. A scheduler thread (one
process at a time, by a Postgres advisory lock) asks the agent for the deck when it is due; it lands under **Reports**,
where a schedule can be made now, paused and deleted, and a deck downloaded. Decks
are kept in the platform (`pack_report_schedule`, `pack_report_file`); nothing is sent by email. Routes:
`GET /packs/export/pptx?dashboards=&period=&division=` (the instant deck: internal source material and API checks only,
linked from no screen), `GET /packs/reports`, `POST /packs/reports/schedules`,
`PATCH|DELETE /packs/reports/schedules/{id}`, `POST /packs/reports/schedules/{id}/run`,
`GET|DELETE /packs/reports/files/{id}`. Every route is scoped to the person's organisation and to their own schedules
and decks. Tests: `e2e/tests/reports.spec.ts`, `packs/tests/test_reports_agent.py`, `packs/tests/test_deck_slides.py`.
