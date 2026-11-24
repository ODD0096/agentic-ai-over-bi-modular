# ECL Narrator

> ECL Narrator is one organisation on the platform. Organisations, their data isolation and dashboard packs are described in `docs/TENANTS_AND_PACKS.md`.

ECL Narrator is this fork of NVIDIA Auto-Ontology, set up for an IFRS 9 expected credit loss (ECL)
portfolio of a fictional bank (Sahra Gulf Bank). Everything runs locally.

## Start

```bash
~/tools/start-ecl-narrator.sh
```

Then open http://localhost:3000. The admin login is in `~/tools/auto-ontology/.env`.

## Parts

| Part | Where | What |
|---|---|---|
| App (Next.js + FastAPI) | `~/tools/auto-ontology` (branch `ecl-dashboard`) | Dashboard, chat, data, discovery, tests |
| Claude CLI proxy | `~/tools/claude-cli-proxy`, 127.0.0.1:8787 | OpenAI-compatible endpoint over `claude -p`; local embeddings and reranking |
| Test runner | `~/tools/ecl-test-runner`, 127.0.0.1:8790 | Postgres MCP (ground truth) + Playwright (the app) |
| Data | Postgres `mena_ecl` (portfolio), `ecl_narrator` (stored analyses, dashboards, tests) | generator: `dev_tools/gen_mena_ecl.py` |

## Models

All AI runs through the Claude CLI via the proxy, on Sonnet except the AI Insights and the slides:

- `REASONING_MODEL=openai/sonnet-cli` — medium effort, for writing SQL.
- `NON_REASONING_MODEL=openai/sonnet-cli-fast` — low effort, for classifying, filtering, checks, charts.
- OpenUI pages and tile analyses use the `-fast` route for speed.
- `INSIGHTS_MODEL` (default: the slides model) — **Claude Opus 5.5** writes the AI Insights of the tiles; on Sonnet
  they kept falling short of the skill tests' bar. Insights stored by the earlier model are written again when next opened.
- `SLIDES_MODEL=openai/opus-cli` — **Claude Opus 5.5** writes the PowerPoint decks: the dashboard report
  (`report.py`) and a page's slides (`synth.py`, stored apart from the Word synthesis so a deck never reuses
  Sonnet's text). The proxy maps any name holding `opus` to `claude-opus-5-5` (`PROXY_OPUS_MODEL`); this needs
  Claude CLI 2.1.280 or newer (`claude update`).

Structured answers are enforced by the CLI (`--json-schema`), and the CLI starts lean (no MCP
servers, skills or non-essential traffic). Measured on three test questions: 61 s → 31 s per
question on average, with identical results. Haiku was tried for the light steps and was slower.

## Dashboard

- One screen of tiles; MoM / QTD / YTD change every tile. A click on a tile opens its AI analysis.
- Analyses are stored (`ecl_narrator.insight`) and only written again when the data changed.
- Every figure in an analysis is checked against the evidence; evidence states source and calculation.
- `+` composes a custom dashboard live in OpenUI; "Change with AI" edits it (OpenUI edit mode).

## OpenUI

One catalogue (`frontend/lib/openui/library.tsx`) builds the browser library and the model's system
prompt (`library.prompt`). Pages read data through `Query(...)` and hold no typed figures; the server
refuses a program with a number, an unknown component or column, Mutation/Action, or an undefined
reference (`auto_ontology/server/ecl_dashboard/openui.py`).

## Chat

- Empty chat: proactive insights (stored tile analyses) and stored starter questions.
- One-value answers are a sentence; other answers one compact OpenUI card chosen by data shape.
- A click on a chart item asks the follow-up; follow-up questions are suggested and stored.
- Data rules for the agent live in Settings → Semantic input (custom prompt + glossary).

## Tests

Settings-free: open **Tests**. Each case has an input (chat question, tile, KPI), the expected result
as read-only SQL, a tolerance and optionally a phrase. **Run** sends it to the test runner, which asks
the app through Playwright and checks figures and SQL through the Postgres MCP server. Each run keeps
its checks, the ground truth, the agent's SQL (re-run), the figures read from the screen and a
screenshot.

Note: `@modelcontextprotocol/server-postgres` is the archived reference server; it is used read-only
against the local database.

## Arabic

The **EN | عربي** switch in the top bar sets the cookie `ecl_lang` and reloads. In Arabic the page
turns right-to-left (`<html dir="rtl" lang="ar">`), uses IBM Plex Sans Arabic and Arabic-Indic digits.

- **Written in Arabic by the model**: tile analyses (stored as `<tile>@ar`), proactive insights,
  starter and follow-up questions. Figures stay as in the evidence, so the grounding check still runs.
- **Interface words** go through the translation layer (`frontend/components/i18n/ArabicLayer.tsx`):
  each English text, placeholder, title and aria-label becomes a template with its figures, dates and
  ids taken out (`Stage {0}`, `{0} accounts`), looked up in the organisation's dictionary
  (`auto_ontology/server/ecl_dashboard/i18n.py`) and written back with the values in Arabic
  (`١٦٥٫٧ مليون $`, `٣٠ يونيو ٢٠٢٦`). Curated words come first (`SEED`, served from code to every
  organisation), new ones are translated once by Claude with an IFRS 9 glossary (`ai`) and stored for
  the organisation, so a screen is only slow the first time.
- **Content is not sent** (roadmap spec 0.1, review finding S1): chat answers and their tables, tile
  bodies, answer charts and analysis text are marked `data-no-translate`, and the layer skips every
  `<table>`. Until the translation catalogue replaces the DOM layer (spec 3.2), a chat answer written in
  English stays English in Arabic mode; tile analyses and insights are still written in Arabic by the model.
- **Organisation boundary**: every `/api/i18n/*` route needs a signed-in person with an organisation
  (401 / 403 otherwise). The `translation` and `dialect_text` rows carry `tenant_id` and are read and
  written for the caller's organisation only; rows from before 11 Nov 2026 have no organisation and are
  never served. `/api/i18n/translate` refuses texts over 120 characters or with a run of four or more
  digits (not translated, not stored; counted in `refused`). The server's own deck text
  (`report.py`, `synth.py`) is not limited but is stored for the reader's organisation.
- **Arabic questions** in the chat are translated to English for the SQL agent; the pair is stored for the
  organisation so the conversation shows the person's own words. SQL, code blocks, inputs and ids
  (`SGB-00143`) stay as they are. The login page has no session, so it is not translated.
- A correction: update the organisation's row in `translation` (`origin='user'`); it wins from then on.

## Data

Month-end snapshots run from Jul 2025 to **Nov 2026** (the current month). The first year comes from
`dev_tools/gen_mena_ecl.py`; later months are appended from the latest snapshot by
`dev_tools/extend_mena_ecl.py` (Q3 2026 stress easing in Oct–Nov). The dashboard and the agent always
use the latest `snapshot_date`; the test expectations do too (except the fixed Mar→Jun case).

## Differences in colour

Every change, movement or delta shows its sign and reads **green, red or black** by what it means
(`frontend/lib/deltaTone.ts`): for risk measures (ECL, allowance, Stage 2/3, PD, LGD, DPD, coverage)
up is red and down is green; for other measures (exposure, outstanding, cure rate) up is green; zero is
black. Applied to the dashboard KPIs, chat KPI tiles and sentences, and OpenUI KPIs and tables.

## Personalization (`/personalize`)

- **One agent** answers in the chat, writes the AI Insights and the reports, and works in canvas pages:
  a name, a look (one of ten 3D figures in `frontend/public/agents/` — the product owner's renders, cut
  out; or an uploaded picture) and custom instructions.
- **Settings** (`personal.SETTINGS`): tone (businesslike, friendly, formal, direct), answer length,
  level of detail (executive, professional, expert), opinions (descriptive, advisory), summary on top,
  prefer tables, favourite chart (automatic, bar, line, area, pie, table), default period (7, 30, 90
  days, YTD — the data is month-end, so 7 and 30 days read the last month and 90 days the last three
  month-ends, the dashboard's **3M**), display currency, risk thresholds (organisation policy or your
  own; an administrator sets the policy), research depth, web search (allowed lets the agent search the
  web in canvas pages, through the proxy's `-web` models with WebSearch/WebFetch only).
- **Display currency**: the data is USD. AED, SAR, QAR, BHD, OMR and JOD use their official peg; EUR,
  KWD, EGP and MAD need a rate an administrator sets with its date and source. Every "$" amount on screen
  is rewritten at that rate (`components/i18n/CurrencyLayer.tsx`; in Arabic the Arabic layer does it),
  the widgets and the PowerPoint convert too, and the method states the rate. User-written canvas text
  is never rewritten.
- **Skills**: a library per reader (`agent_skill`): built-in AI Insights, PowerPoint report and Canvas
  writing (edit, switch off, reset), plus your own — written here or uploaded as **SKILL.md** (front
  matter `name`, `description`, `applies_to: chat, insights, report, canvas`, then the instructions).
  `personal.skill_text(user, target)` gives the agent every enabled skill for that work with the
  settings, instructions, who you are and the memories it may use. AI Insights are stored per skill.
- **About you** and **Chat answers** (OpenUI or Open Intelligent UI) as before.

## Memory (MEM-01..05)

- `memory_personal` (per user) and `memory_business` (organisation; only administrators write it) are
  separate tables. Each memory has a kind (chart, format, focus, about, other), where it applies (chat,
  visuals, AI Insights, reports), and can be edited, switched off or deleted on `/personalize#memory`.
- **Learning**: a message with a preference cue is read by the model (`/api/me/learn`); the reader's
  learn mode decides: off, suggest (each waits for a yes) or automatic (personal details still ask
  first). A quiet line in the chat says what was remembered, with Undo.
- **Applying**: a chart-type memory steers the chat's visual and the report's charts; the answer then
  says so ("Bar chart chosen based on your preference."). Other memories go into the dots' prompts.
- Engine: Postgres plus one model call per learning step. mem0 was considered (the supplied choice) but
  needs an embedding model Claude does not provide; with tens of memories per reader every active one
  is applied, so no vector search is needed. The memory API can take mem0 as its engine later.

## Plugins (`/plugins`)

Databases (live: the app's connections) and SharePoint, Outlook and Gmail through OAuth 2.0
(authorization code + PKCE, read-only scopes). An administrator registers the organisation's app
(Microsoft tenant/client, Google client); each person connects their own account. Secrets and tokens are
encrypted (Fernet, key from `AUTH_SECRET`) and never sent to the browser
(`auto_ontology/server/ecl_dashboard/plugins.py`). Not verified with a real account yet.

## OpenDots (assessed, not adopted)

CopilotKit's OpenDots is a separate single-owner app (Vite/Node 24) whose conversations need CopilotKit
Intelligence (hosted cloud, or a local evaluation that needs a CopilotKit sign-in; production
self-hosting is licensed). It has no multi-user identity or tenant separation, so MEM-04 is not met, and
bank data would leave the bank in the hosted setup. Its model — specialist Dots with a name, role,
instructions, permitted tools and per-Dot memory permission — is what the dots here follow.

## Open Intelligent UI (chat answers, optional)

Chosen per reader on `/personalize#answers`; custom dashboards always use OpenUI. CopilotKit's
OpenIntelligentUI is a full app (CopilotKit runtime, a Python Deep Agent, the paid Jev router and OpenAI
by default); ECL Narrator adopts its rendering technique, "Open Generative UI": per answer the model
streams one widget in a fixed order (`initialHeight` → `placeholderMessages` → `css` → `html` →
`jsFunctions` → `jsExpressions`) into a sandboxed iframe (`allow-scripts` only, own CSP, Chart.js 4.4.1
and D3 7.9.0 from jsDelivr). The answer rows are injected as `ECL_DATA`; the server refuses (and retries,
at most 3 times) a widget that types any figure from the rows, uses storage or the network, or reaches
the parent window. A follow-up from the widget comes back through a validated `ECL.ask` bridge.
Plain tables vs charts are decided by the data's shape instead of Jev
(`auto_ontology/server/ecl_dashboard/oiu.py`, `frontend/components/chatPage/oiu/`).

## PowerPoint report

**PowerPoint report** on the dashboard downloads a 9-slide deck for the current filters and language
(title, executive summary with KPIs, ECL by stage, countries, high-risk products, sectors, ECL over time,
recommendations, sources & method). Charts are native and editable; every slide has its source line
and as-of date, and the speaker notes carry the evidence and calculation. The narrative is written by
the report dot with its skill (`personal.skill_text(user, "report")`), from the stored AI Insights,
grounded like them (figures only from the evidence, up to 3 attempts) and cached per scope, language,
skill and data version. A chart-type memory changes the category charts and the slide says so.
Arabic decks run right to left. Backend `auto_ontology/server/ecl_dashboard/report.py`
(`/api/ecl-dashboard/report/content`), deck `frontend/lib/report/deck.ts` (pptxgenjs 3.12.0), route
`frontend/app/api/report/pptx/route.ts`. Fonts: Arial (a .pptx cannot embed Inter Tight).

## Automation Center (`/automations`)

AUT-01..05 (`auto_ontology/server/ecl_dashboard/automation.py`): schedules (daily, weekly on chosen
days, monthly; time and time zone) that prepare the dashboard report as a numbered version; triggers
(ECL above an amount or ECL growth above a percentage, checked hourly/daily/weekly, firing once per
crossing); approvals (approve, reject with a reason, request changes with a comment — the next version is
rewritten with it); a task overview (upcoming, running, awaiting approval, completed, failed); an
append-only audit log (user, time, task, report version, action — UPDATE/DELETE refused by a trigger).
Delivery is in-app ("Delivered to you"); email is not available while the mail plugins are read-only.
A scheduler thread wakes every 30 s under a Postgres advisory lock (`ECL_AUTOMATION_SCHEDULER=0` stops it).

## Tests: user criteria

Next to the cases, a **User criteria** tab scores answers on ten criteria from the user's point of view
(P0: relevance, factual accuracy, completeness, clarity, actionability; P1: visualization, transparency,
context awareness, efficiency, insight quality). An AI judge scores every test run 1–5 with a reason;
users rate runs and chat answers (thumbs, then the ten criteria). The bar: every P0 average ≥ 4 and no
P0 rating below 3.

## Canvas synthesis

A canvas page (saved chat answers plus your own text) becomes a **Word report**, a **PowerPoint** or an
**Excel workbook** (`synth.py`, `frontend/lib/synth/`, menu `components/canvas/ExportMenu.tsx`). Word and
PowerPoint are written by the agent with its report skill, grounded on the saved answers (every figure
must appear in their rows or text, up to 3 attempts); Excel has a sheet per answer with real numbers, a
summary and the sources. Arabic runs right to left; amounts use the display currency.

## Canvas, Pages and Spaces (`/spaces`, `/pages/<id>`, the chat's canvas panel)

- **Save to canvas** on every chat answer puts it (question, explanation, rows, SQL, the visual's
  OpenUI program) into the canvas page open on the right of the chat (`eclAnswer` node,
  `frontend/lib/canvas/answer.ts`). The chat history on the left can be collapsed.
- **Pages** are TipTap 3 documents, edited live together through a Hocuspocus 4 server (`collab/`,
  compose service `collab` on 127.0.0.1:1234): presence avatars, named carets, autosave state. The
  server stores the Yjs state and, on each save, the page as TipTap JSON and plain text in
  `ecl_narrator.page`. Access is a short-lived token per page (HS256, key derived from `AUTH_SECRET`);
  viewers connect read-only.
- **Comments and the agent**: highlight text → Comment or Ask the agent; an @-menu names the agent,
  colleagues and dates. The agent rewrites the selection (applied for everyone, recorded in the thread
  with Undo), answers in the thread, or writes into the page from an inline "@agent instruction". Its
  figures must come from the page, the selection or the saved answers (checked, up to 3 attempts); with
  web search allowed it may search the web for definitions, regulation and context, citing the source.
- **Spaces** hold pages and members (owner, editor, viewer) with a Share dialog; "My canvas" is each
  person's own space. Mentions are listed on `/spaces`. Membership is checked on every read and write
  (`auto_ontology/server/ecl_dashboard/canvas.py`).
- **Synthesize** (page header and canvas panel): Word, PowerPoint or Excel — see Canvas synthesis.

## Chat in ChatGPT style

Answers are plain text on the page (no card) with a quiet action row (`AnswerActions.tsx`): copy, read
aloud, thumbs and the detailed rating, share, save to canvas, and "…" (make it a task for the agent,
show the SQL). Your questions sit in a soft grey bubble. The composer is a round box with dictation
(microphone) and, while it is empty, a button that opens voice mode.

## Voice mode (`frontend/components/voice`, `frontend/lib/voice`)

Talk with your agent: it stands in the left 25% of the screen (the top 25% on a phone; mirrored in
Arabic) as its 3D figure with lip-sync — a mouth drawn per viseme on anchors measured for each of the ten
figures, blinking, breathing and head movement — and speaks its answers. Your words appear as you speak
(interim, then final); its reply appears word by word as it is spoken; mute, captions, end (Esc), tap to
interrupt. Figures are spoken naturally in the reader's currency.

- Engines (`lib/voice/engines.ts`): today the browser's Web Speech API (recognition in Chrome/Edge and
  Safari 17+; speech in all major browsers). Where recognition is missing (e.g. an embedded browser), the
  screen says so and offers a type box; the agent still speaks.
- Realtime later: one engine class implementing `SpeechInput` and `SpeechOutput` — audio over WebRTC
  through the server, server transcripts feeding the captions, the agent's audio driving the mouth via
  an audio-worklet viseme detector (HeadAudio, MIT). Only `createVoiceEngines()` changes.
- Dialect: the agent's Arabic dialect and voice follow its figure — Rashid and Mariam Emirati, Faisal
  and Noura Saudi, Khalid and Aisha Qatari, Omar and Nour Egyptian, Youssef and Salma Moroccan; male or
  female by the figure — or the reader's choice on Personalization (Voice: dialect, male/female). It sets
  the recognition locale (ar-AE, ar-EG …), the system voice preferred (pitch adjusted when the system has
  no voice of that gender), and how a spoken answer is phrased: `/api/i18n/dialect` rewrites the Arabic
  into the dialect with every figure unchanged (checked; stored per dialect and voice). Written answers
  stay in standard Arabic.
- Research and choices: `frontend/components/voice/RESEARCH.md` (TalkingHead needs rigged 3D avatars with
  viseme blend shapes, which 2D renders do not have; the call screen pattern follows CopilotKit's MIT
  example).

## Product names

The interface shows only ECL Narrator: the app's own mark replaces the logo and favicon; renderers are
called "Standard" and "Interactive"; third-party names appear only in code comments and licence notes.

## End-to-end tests (`e2e/`)

`cd e2e && npm install && npx playwright test` drives the running app (http://localhost:3000) as the test
administrator from `.env`: dashboard, chat with canvas and rating, personalization (tools, currency),
voice mode, agent tasks, every screen, Arabic at 375 px, and no third-party names. Results land in
`e2e/results/` (list, JSON and an HTML report).

## Navigation

The sidebar (`frontend/common/NavRail.tsx`) has four areas, as in ChatGPT and Linear: **Ask** (Chat),
**Analyse** (Dashboard, Data), **Work** (Tasks, Spaces, Automations) and, at the bottom, **Settings**
(Personalization, Plugins, Tests, Data model, and for administrators Analytics and Admin). The screens
that show how the agent understands the data — Discovery, Terms, Analysis, Exploration — sit under
Settings → Data model (folded open in the sidebar; an overview at `/data-model`). The sidebar is a floating
pill of icons in the house colours, centred on the left, only as tall as its icons. Pointing at it opens it with its
labels over the page (nothing moves) and it closes again when the pointer leaves; there is no collapse button. On a
phone it stays icons. *Tasks*
carries a count of the tasks waiting for your review (a dot when collapsed), read on each page change and every minute.

## Progress while the agent works

- **Chat:** one quiet line, as in ChatGPT, names the step the agent is on, how many seconds it has been
  working and how many steps are done; click it to read every step and the query it is running
  (`components/chatPage/ThinkingMessage.tsx`). Once the answer is in and only its chart is still being made, a
  chart-shaped placeholder shows. The answer then appears word by word (`lib/chat/useReveal.ts`): the agent
  writes its answer together with the query, so this paces the reading, not the model; it takes at most about
  two seconds, answers from history show whole, and reduced motion shows the text at once. True token
  streaming needs the answer written in its own model call after the query has run.
- **Tasks:** a running task shows how long it has been working and how long a run usually takes — the median
  of the runs that reached review, with the number of runs it rests on (`expected` on `GET /agent-tasks` and
  `GET /agent-tasks/{id}`). Before any run has finished, it says the first run sets the expected time.

## What the screens leave out

The dashboard header shows the title and the period only: no bank name, no coverage or risk badges, and
no rules footnote under the tiles (the tile analysis still shows the coverage band and risk level). The top
bar has no search button, and the chat home shows the proactive insight cards without a heading.

## Canvas per conversation, the agent picker, and speech said once

- **Canvas:** every conversation has its own canvas page. A new conversation starts with an empty one, made
  in your personal space (titled "Canvas · date time") when you first open the canvas or save an answer;
  going back to a conversation opens its page again (`components/canvas/CanvasContext.tsx`). Conversations
  from before this keep "My canvas". Pages stay in Spaces.
- **Agent picker:** click the agent on the empty chat for a small popup with the ten agents; picking one saves
  its figure and name at once (its dialect and voice follow the figure). Other settings stay in
  Personalization (`components/chatPage/AgentPicker.tsx`).
- **Speech once:** the first time a browser loads its voices, speech used to start twice (the voices event
  and a fallback timer), so the agent repeated itself. It now starts once, and each sentence hands over to the
  next once (`lib/voice/engines.ts`).

## Custom dashboards: changes you approve, and their history

- **Changing with a prompt.** A dashboard is a program of named parts (`countryBars = Bars("ECL by Country", …)`).
  Every change made with a prompt (or Recompose) becomes a version that records the prompt, who gave it and what it
  did to the parts: added, changed or removed (`dash_versions.diff`). A change that **only adds** is applied at once.
  A change that **alters, reorders or removes** a part already on the dashboard waits as a proposal: the dashboard
  shows what it changes, a preview, and *Approve and apply* or *Reject*. Approval is refused when the dashboard moved
  on after the proposal was made. One proposal waits at a time; a newer one replaces it.
- **Version history.** *Version history* lists every version with its prompt, kind, status and changes; any version
  can be previewed and restored (a restore is itself a new version). Versions stay when a dashboard is deleted.
  Stored in `custom_dashboard_version`; API: `GET/POST /ecl-dashboard/custom/{id}/versions[/{version}]`.
- **Your prompts for Personalization.** Every request is stored with the person who made it. Personalization →
  Memory → *Dashboard requests* lists them, and the agent follows your five latest kept requests when it composes or
  changes a dashboard (`GET /ecl-dashboard/my-prompts`).
- **The same look as the overview.** A custom dashboard is drawn with the overview's cards, titles, bars and black
  tabs (`OpenUIPage variant="dashboard"`). It has no second title, no "Live data" marker and no filter bar of its
  own: the dashboard's filters set `$region`, `$product` and `$period`. A donut shows at most eight slices (the
  seven largest and Other), and its total and shares are of the whole.

## AI Insights: what makes them good

From published practice (Tableau Pulse, Power BI Copilot, ThoughtSpot SpotIQ, Narrative Science, Amplitude; IFRS 7
§35H–35I and the PRA's 2025 IFRS 9 feedback):

- **Facts are computed before the model writes.** Besides the figures per tile, the evidence now holds what drove the
  change (each country or sector's contribution and its share of the net change) and the concentration (the fewest
  countries or sectors holding half of the ECL), computed in `insights.py`. The model only writes them up, and every
  figure is still checked against the evidence.
- **Shape.** A headline of at most 16 words that leads with the so-what and its figure against a comparison; three
  findings, each of a kind (*Change, Driver, Concentration, Unusual, Against a limit, No material change*, shown as a
  label); two or three actions, each with one owner from a fixed list (CRO, Credit risk, Collections, Underwriting,
  Finance, Model risk, Risk committee). When nothing moved materially it says so.
- **Checked in code**, with up to two rewrites: the headline has a figure and at most 18 words, no filler ("it is worth
  noting", "significantly", "various factors" …). Insights stored before findings had a kind are written again.
- **Known gap.** The data has no split of ECL into modelled and overlay (post-model adjustment) parts, so insights
  cannot separate them; that needs an overlay column in the source.

## Skill tests

Tests → *Skill tests* runs each skill on fixed cases with the bank's own data and the person's current skill text
(`skill_evals.py`): AI Insights (country, stage and sector tiles, and the country tile in Arabic), the PowerPoint
report narrative, and Canvas writing (shorten a paragraph keeping its figures; answer a question about the page, on a
temporary page that is deleted afterwards). A case passes when every check in code passes (every figure in the data,
the shape, the language, no filler, an owner per action) **and** the judge, Claude Opus 5.5, scores every rubric
dimension at least 4 out of 5 with a mean of at least 4.2. The judge thinks before it scores and gives a reason per
dimension. Runs and results are stored (`skill_eval_run`, `skill_eval_result`); the page shows the latest run per
skill, what failed and why, the output and the rubric. The thresholds are this app's choice, not a standard.

## Chat answers state their figures

The SQL step writes its text before the query runs, so on its own it can only describe the query ("this gives the
headline figures …"). After the query, `answer_from_rows.py` formats every value in code (money as $182.3M, shares
as 5.2%, dates as 30 Nov 2026, counts with separators) and a fast model writes the answer in one to three sentences
from those values only; every number must appear among them (one retry, else the description stays). The answer
leads, with one sentence of *How:* under it. A request for a graph returns rows that can be drawn (one per category or
date), and nothing says it "cannot draw" a chart: the chart or table appears under the answer.

- Result tables show the same formatted values with readable column names (the exact value on hover); a one-row
  result shows as key figures, not a wide table. A two-part answer (text, then its chart) reads as one, without the
  agent's name twice.
- **Voice mode** says only the answer (not the *How:* note) and shows the answer's chart or key figures in the
  transcript.

## Personalization as ChatGPT's settings

One part at a time, chosen from a list on the left (Agent, How it answers, Skills, About you, Answers, Memory; a row of
tabs on a phone), each in rows with dividers, in the app's own colours and fonts. The part is in the address
(`/personalize#settings`), so links such as *More agent settings* open the right one.

## The PowerPoint report, made by an AI agent with SlidePoise

By default the *PowerPoint report* button has an AI agent make the deck with **SlidePoise**
(github.com/henryhyw/slidepoise, MIT): the agent plans the deck, has its image tool draw every slide, rebuilds each
one as editable PowerPoint (native text, tables and charts) and reviews the render.

- **Where it runs.** On the Mac the app runs on, because the agents live there with the owner's own login: the proxy
  (`~/tools/claude-cli-proxy/deck_runner.py`, 127.0.0.1:8787) writes the brief and the data into a folder of its own
  (`~/.slidepoise-runs/<id>/`) and starts the agent there: **Codex** (`codex exec`, the copy bundled with the ChatGPT
  app, in its workspace-write sandbox: it may write only in that folder and SlidePoise's runtime) or **Claude Code**
  (`claude -p` with only the tools SlidePoise needs). One deck at a time, stopped after 40 minutes.
- **What it is given.** The report's own content (`report.content`): the key figures, the narrative (checked against
  the data), each section's takeaway and chart series, the recommendations, sources and method, as `brief.md` and
  `data.json`. The agent is told to copy every number exactly and to build charts from the data, not the image.
- **The check.** When the agent is done, the backend (`ai_deck.py`) reads every number on the slides and every chart
  value straight from the .pptx XML. A number must be in the brief or the data (page numbers and years aside); a chart
  value must be one of the data's chart series or a number the brief or data writes (a share drawn as 10.4 that the
  data writes as 10.4%). A deck that fails is **refused** and never offered; the reason is shown, with *Quick template
  deck instead*. `ai_deck.recheck(id)` checks a refused deck again with the current rules.
- **The full SlidePoise flow.** The agent uses the Consulting profile: the image model designs complete slides (a
  layout and style guide; wrong numbers in an image are expected and never reach the deck), the reconstruction writes
  every value from the data, and SlidePoise's render review runs. LibreOffice cannot run inside Codex's macOS sandbox,
  so each run gets a `libreoffice` command that asks the runner, outside the sandbox, to render; it renders only files
  in that run's own folder.
- **In the app.** The button shows the agent's progress ("Codex is designing and building the slides · 3 min"); the
  deck downloads when it is ready and checked, and a deck still being made is picked up again on the next visit.
  Jobs and finished decks are stored (`ai_deck`).
- **Choices** (Personalization → Visuals → PowerPoint report): who makes the deck (*AI with SlidePoise* or the
  *Template*), the agent (*Codex* or *Claude Code*, each marked ready when its SlidePoise skill is installed), and the
  image tool (*the agent's own* — Codex has one built in — or a connected *OpenAI* or *Gemini* tool).
- **Set-up** (done once, `npx github:henryhyw/slidepoise setup --agent codex --agent claude`): SlidePoise's Python and
  Node runtime in `~/.slidepoise`, the skill in `~/.codex/skills` and `~/.claude/skills`, LibreOffice and Poppler
  (Homebrew) for its render review. SlidePoise's authors test end to end with Codex; Claude Code runs are not yet
  verified by them, and Claude Code needs an image tool connected over MCP.

### The template deck

The quick template (`lib/report/deck.ts`) builds the deck in the app from the same content, with SlidePoise's layout
rules: text fitted to its box, charts only from sound data, page numbers on every content slide.

## Choosing the model in the chat box

A pill in the chat box ("Sonnet 5.5 · Medium") opens the models and reasoning levels, as in ChatGPT:

- **Claude** — Opus 5.5, Sonnet 5.5, Haiku 5.5, through the Claude CLI; reasoning Low, Medium, High or Max.
- **GPT, through Codex** — the models the Codex CLI offers with the owner's ChatGPT login (read with
  `codex debug models`, e.g. GPT-6.1-Sol, GPT-6-Sol, GPT-6-Luna, GPT-5.6-Terra), each with the reasoning levels it
  supports (Low up to Max or Ultra). They run with `codex exec` in a read-only sandbox, no session kept; a structured
  answer is enforced with `--output-schema`.

The choice is kept in the browser (`lib/chat/modelPick.ts`) and sent with every question as
`pick~<engine>~<model>~<effort>`. The chat worker sets it for that one question (`llm_invoke.set_model_pick`): the
agent's reasoning steps use the chosen model and level, its quick steps the same model at low effort. AI Insights,
the reports and the slides keep their own models. The proxy lists the models at `/v1/pick-models` (the app reads it
through `/api/ecl-dashboard/chat-models`).

The chat box has two rows: the text, then the tools (the model pill on the left; dictation and voice or send on the
right). The menu opens right above the pill; a model's reasoning levels open to its right, level with it, and
*More models* opens the other GPT models beside the list. Moving the pointer to a side menu keeps it open: a hover
switches the side menu only after a short pause and leaving closes it after 300 ms. Where the screen has no room
beside the menu, the side menus open over it.

## Speech that works in every browser

A browser's own speech recognition sends the voice to the browser maker's service. Where that service is missing (some
browsers and embedded windows) the microphone is on but nothing comes back. Voice mode and dictation therefore use
both (`lib/voice/engines.ts`, `HybridSpeechInput`):

- the browser's recognition first, because it shows the words while you speak;
- alongside it the app records the utterance itself; when the browser gives nothing while the microphone clearly heard
  speech, or its service fails, **Whisper** (faster-whisper, model *small*, English and Arabic) reads the recording on
  the host (`~/tools/claude-cli-proxy/transcribe.py`, `/v1/transcribe`; the app calls `/api/ecl-dashboard/transcribe`),
  and Whisper is used for the rest of the visit. A pause of about a second ends an utterance. Nothing leaves the Mac.

## Chat: chart clicks and follow-ups

- A click on a chart's data point (a bar, a slice) puts its follow-up question in the chat box, ready to change or
  send; it is not sent by itself (`lib/chat/compose.ts`).
- Each answer has one row of actions (copy, read aloud, rating, share, save to canvas, more), under its last part:
  the text and its chart share it. The chart carries no "Interactive" label. How the chat draws a chart answer
  (Standard or Interactive) is chosen under Personalization → Visuals → Chat answers.
- Up to three follow-up questions sit under the answer in two columns, so they take at most two rows, each shown
  whole, with dates written as 30 Jun 2026. A request that fails is tried once more; the chat sends each turn's text, not its chart data.
- Charts name stages (*Stage 1*, not *1*) and columns (*Total ECL (USD)*, not *total_ecl_usd*), and answers write dates
  as 30 Jun 2026.

## Demo logins

- **Azirra Basin Energy demo admin** (for the *Agentic AI over BI* synthetic demo, tenant `demo_mena_energy_001`):
  `azirra.demo.admin@demo.example`, role *admin*, created 7 Nov 2026 through the app's admin API. The password is in
  the project's `.env` (`AZIRRA_DEMO_ADMIN_EMAIL`, `AZIRRA_DEMO_ADMIN_PASSWORD`; never committed). Until the demo
  tenant was built (8 Nov 2026) this login saw the bank's data; it now works for its own organisation, Azirra Basin
  Energy (app *Agentic AI over BI*, synthetic oil and gas data and six dashboards), see `docs/TENANTS_AND_PACKS.md`.
- **Quick sign-in** (local demos only): with `QUICK_LOGIN=1` in `.env` and the app opened on `localhost`, the login
  page shows a *Quick sign-in* list of the demo accounts; picking one signs in with the password from `.env`
  (`app/api/dev-login`). Elsewhere, or without the switch, the list is not there and the route answers nothing.
