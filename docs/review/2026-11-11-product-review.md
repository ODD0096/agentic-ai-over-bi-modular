# Frontier Finance: full product review

**Date:** 11 November 2026
**Code reviewed:** `~/tools/auto-ontology`, branch `feat/harness-sidekick-rag-d0` at `1b0e8957` (plus the fix `69ba8b65` made during this review)
**Question asked:** are the libraries implemented correctly, is the UI/UX right, does the product make sense, and how far is it from "like TextQL and Palantir"?
**Companion document:** [ROADMAP-AND-SPECS.md](ROADMAP-AND-SPECS.md) holds the roadmap and the executable specs.

---

## 1. The verdict

Frontier Finance has three strong parts and four weak ones.

**Strong, and worth keeping as they are:**

- **The dashboards.** A question per page, KPIs with comparison, bridges that reconcile, an analyst pop-up with ranked reasons and actions. This is the best screen in the product.
- **Forecasting with governance.** Intervals with their backtest hit rate, approval, audit, per-month driver explanations. Neither TextQL nor generic Palantir has this for finance. It is the differentiator.
- **The safety primitives.** Read-only SQL enforced in four layers, signed identity between frontend and backend, tenant-scoped admin, a deterministic verification gate, a strict figure checker, per-warehouse read-only database roles.

**Weak, and blocking the "TextQL and Palantir" ambition:**

- **The chat is not yet an analyst.** It runs one SQL query per question, never asks a clarifying question, takes 40 to 60 seconds, and in Auto mode refuses ordinary data questions because the gate is a fixed word list.
- **There is no single definition of a metric.** "Revenue" is defined in seven places, and two of them disagree.
- **The inherited part of the app is not tenant-safe.** The pages and routes that came with the NVIDIA base (settings, catalogue, users, analytics, translation) were never brought under the organisation boundary. Four of the findings below are open data leaks.
- **It runs on one laptop.** All AI goes through one process on one Mac. Database connections, schema changes, CI and observability are not at production level.

**The short answer to each question:**

| Question | Answer |
|---|---|
| Libraries implemented correctly? | Mostly yes for what is used. The problems are around them: 89 unpooled database connects, schema created at runtime outside Alembic, LangGraph used without checkpoints, React Server Components almost unused (201 client components), three data-fetching patterns, a new Prisma client per call in production. |
| UI/UX optimised? | Dashboards and forecasts are good. Chat answers, mobile, navigation and visual consistency are not: three visual styles, two admin areas, three places for the same setting. |
| Does it make sense as a product? | The new core (chat, dashboards, forecasts, reports, admin) does. The inherited pages around it confuse the picture and carry the leaks. |
| Harness and RAG? | The gateway, access control and verification are well built but mostly not connected to what users see. Documents can only be loaded by a developer; PDF is not supported. |
| Like TextQL and Palantir? | Of the 19 capabilities that define those products, 1 is fully there, 13 are partly there and 5 are missing. See section 3. |

One bug was found and fixed during the review: since 10 November, every chat message that was not a data question and matched no document returned a server error. It came from wiring the AI budget into the chat. Fixed in `69ba8b65`; the four tests that cover it pass again.

---

## 2. How the review was done

Seven reviewers worked in parallel, each read-only and each on one area. I then checked the highest-impact findings myself in the code, the running app or the screenshots.

| Area | Method |
|---|---|
| Backend libraries | Code reading against the locked versions; small local probes |
| Frontend libraries and architecture | Code reading; `tsc` and `eslint` run (both clean) |
| Harness and RAG | Code reading; three in-memory probes; one reproduction of the chat route |
| Text-to-SQL and semantic layer | Code reading; the intent classifier and answer formatter run locally |
| UI/UX | 239 screenshots at 1440 px and 375 px across three accounts, with measurements per page |
| TextQL and Palantir benchmark | Web research on vendor documentation, 11 November 2026 |
| Platform, operations, tests | Code reading; the two failing test groups reproduced |

**Limits you should know:**

- Docker was down when the code reviewers ran (the Mac had restarted), so their findings come from reading code, not from a live database. The UI audit ran on the live app after it came back.
- The benchmark rests on vendor documentation. No independent reviews of TextQL were found.
- Findings marked *suspected* were not reproduced.

**Verified by me:** the public translation dictionary (129 KB returned without a login), the login redirect, the cross-tenant Users page, the question gate refusing plain questions, the two revenue definitions, the chat server error and its fix, the mobile chat layout, the admin console's different style.

---

## 3. The benchmark: what "like TextQL and Palantir" means

**TextQL** is a chat-first data analyst ("Ana") on a governed ontology. Its defining traits: metrics defined once in version-controlled files, a multi-step agent that runs SQL and Python and shows its work, hover lineage on every figure, clarifying questions as cards, evaluations as a product screen, scheduled playbooks and a shared feed, dashboards made from chat.

**Palantir Foundry and AIP** is an operational platform on an object ontology. Its defining traits: object types with links and governed actions (write-back with validation, approval and audit), an object view for every entity, lineage and data health, branch-and-review for every change to the model, AI that proposes while a named person approves, scenarios on the real model.

Neither is strong at finance-native forecasting with model governance. That is where Frontier Finance is ahead.

### Capability gap

The nineteen capabilities a buyer expects from the two products, ranked, against what exists today.

| # | Capability (source) | Today | Gap |
|---|---|---|---|
| 1 | One governed semantic model used everywhere (both) | Partial | A semantic layer exists, but a metric is defined in 7 places and chat, dashboards and verification read different ones. |
| 2 | Lineage on every figure (TextQL) | Partial | Tiles list source tables, but the same list for every tile on a dashboard. Chat shows a "How" line; the verification gate that could trace a figure is connected to nothing. |
| 3 | Multi-step agent that shows its work (TextQL) | No | One query per question. No comparison, drill-down or computation step. Progress labels are internal names. |
| 4 | Reviewed changes to the model (both) | Partial | Forecast models and AI skills have approval and history. Metric and glossary definitions have a yes/no "certified" flag and nothing else. |
| 5 | Human-approved write-back (Palantir) | Partial | Approval exists on the app's own records (tasks, reports, forecasts). No action is tied to a business object. |
| 6 | AI that respects permissions (both) | Partial | Strong between organisations at the SQL level. Inside an organisation there is no row or column control; sensitive-data tags are not enforced in answers. |
| 7 | Evaluations as a product screen (both) | Partial | A Tests screen, a document-search test set and module evals exist. There is no text-to-SQL accuracy number and nothing runs in CI. |
| 8 | Clarifying questions (TextQL) | No | The dashboard composer asks them; the chat never does. Code for it exists but is not wired. |
| 9 | Proactive agents and a feed (TextQL) | Partial | Home cards, minute-by-minute AI refresh, weekly reports, threshold triggers. No shared feed, no scheduled prompts. |
| 10 | Chat to persistent dashboard (TextQL) | Yes | Pin to dashboard with a 12-column grid, live and read-only. |
| 11 | Object-centric drill-down (Palantir) | No | Only tables and terms. No page for a well, a field, a loan or a customer. |
| 12 | Scenarios on the real model (Palantir) | No | Forecasts have one fixed scenario. |
| 13 | Data lineage and health checks (Palantir) | No | Only the as-of date. |
| 14 | Documents as first-class data (Palantir) | Partial | Search with access control works on 31 test documents. Customers cannot add documents; PDF is refused. |
| 15 | Meet users where they are (TextQL) | Partial | An MCP server and API tokens exist. No Slack, Teams or email delivery. |
| 16 | Observability and cost per query (TextQL) | Partial | Usage is counted per organisation, but token counts are estimates because the AI proxy reports none. |
| 17 | Purpose and audit at sensitive actions (Palantir) | Partial | Governance decisions need a reason and are audited. Data access is not. |
| 18 | Reusable skills and playbooks (both) | Partial | A skills and prompts library with approval. No scheduled playbooks. |
| 19 | Deployment choice (both) | Partial | Runs with Docker Compose on one machine. The Helm chart is the upstream one and misses everything added since. |

**Reading the table:** rows 1, 2, 3, 7 and 8 are what make TextQL feel trustworthy, and they depend on each other. One metric registry (row 1) makes lineage (2), a fast and correct agent (3) and evaluations (7) possible. Rows 5, 11, 12 and 13 are the Palantir side and come after.

---

## 4. Security findings that need fixing first

These are new. They were not visible in the 9 November review because they live in the frontend layer and the inherited routes.

| # | Finding | Evidence | Status |
|---|---|---|---|
| S1 | **Anyone without an account can download text that Arabic-mode users have seen.** The Arabic layer sends every untranslated piece of on-screen text to the server, which stores it in one shared table. The route that returns the table is public. Figures are replaced by placeholders; names and narrative are not. | `frontend/components/i18n/ArabicLayer.tsx:186`, `frontend/app/api/i18n/[...path]/route.ts:8`, `auto_ontology/server/ecl_dashboard/i18n.py:299` | Verified: 129 KB returned with no session |
| S2 | **The login page accepts any destination.** `/login?next=...` is followed without checking, so a crafted link can run script in the app for a signed-in user or send them to another site. | `frontend/app/login/page.tsx:48`, `:67`, `:101` | Verified in code |
| S3 | **The frontend's own user management has no organisation boundary.** Every admin gets the auth library's full admin rights over all users of all organisations: list, change role, set password, impersonate. The Users page shows this. The analytics route returns 30 days of every organisation's questions, answers and SQL. Four frontend tables have no organisation column. | `frontend/auth/auth.ts:197`, `frontend/app/api/analytics/route.ts`, `frontend/prisma/schema.prisma:49-100` | Verified: bank accounts visible to the Azirra admin |
| S4 | **The inherited catalogue routes carry no caller and no organisation filter.** About 42 frontend route files relay to the backend without the user. The backend routers behind them (terms, search, exploration, rules, tags, SQL attributes, connections, model import and export, semantic compilation) have no tenant check. Any signed-in viewer reads every organisation's catalogue and connection list. | `frontend/app/api/**` using `proxyToBackend(req)`; the matching routers under `auto_ontology/server/` | Confirmed in code |
| S5 | **The backend accepts requests with no identity at all.** The signed-identity check rejects forged identities but lets header-less requests through. Routes that never ask who is calling (connections, exploration, semantic compilation including reset) are then open to anything that can reach the backend port. | `auto_ontology/server/identity.py:103-104`, `:127` | Confirmed in code |
| S6 | **Warehouse passwords are stored in plain text.** Connection credentials sit as plain JSON in the catalogue when Vault is off, which it is. The app also runs as the database superuser, so one catalogue read yields every organisation's warehouse password. | `auto_ontology/dal/connections.py:74-83` | Confirmed in code |
| S7 | **An answer page can be read by id without an ownership check.** | `frontend/app/api/openui/answer/[id]/route.ts`, `auto_ontology/server/ecl_dashboard/router.py:289` | Confirmed in code; exposure depends on how guessable the id is |
| S8 | **Sign-in tokens are accepted without checking who they were issued for.** A token minted for another application at the same identity provider signs in here as that user. Documented in the code as deliberate. | `frontend/auth/bearer.ts:103`, `frontend/auth/resolve-user.ts:62` | Confirmed in code |
| S9 | **No security headers.** No content security policy, no frame protection, no HSTS. This is what makes S2 fully exploitable. | `frontend/next.config.ts` | Confirmed in code |
| S10 | **Password-less demo sign-in is on by default in the example configuration** and trusts a header the client controls. | `frontend/app/api/dev-login/route.ts:57-59`, `.env.example:90` | Confirmed in code |

Two smaller items in the same family: several backend paths still enter warehouses as the superuser (forecast publishing, two admin reads), and the model-written chart widget loads its chart libraries from a public CDN without an integrity hash and could send its data out by navigating its own frame (*suspected*).

---

## 5. The data intelligence core

### How a chat answer is produced today

```
Message
 ├─ export or deck request?          → handled without a model
 ├─ "is this a data question?"       → a fixed word list (no model)
 │     no  → definitions → documents → general answer
 │     yes → resolve the period against the data's last date
 └─ the SQL agent (one LangGraph run, no checkpoints)
       classify intent            1 model call
       extract entities           1 model call
       find candidate tables      vector search + 0–1 call
       prepare candidates         2–3 calls
       refine evidence            2 calls (when a period is involved)
       write SQL                  1 call
       validate                   parser checks + 1 call   ← reloads every schema each time
       [repair, up to 7 rounds]   2–3 calls per round
       run                        read-only, capped, timed
       write the answer           1–2 calls
       choose and draw the chart  2 calls
```

That is 7 to 12 model calls in sequence, each through the command-line proxy. It explains the 40 to 60 seconds.

### Findings

| # | Severity | Finding | Consequence |
|---|---|---|---|
| D1 | High | **The gate that decides "data question or not" is a word list with a hard-coded list of measures.** In Auto mode it refuses "What was oil production last month?", "Why did ECL increase?", "production by field in Q3" and any Arabic question. | The user gets a metadata answer or "I can't" for the most ordinary analyst questions. Verified by running the classifier. |
| D2 | High | **No single metric definition.** Revenue is `SUM(commercial_invoice.amount_usd)` in the certified glossary and `SUM(revenue_allocation_monthly.allocated_revenue_usd)` in the dashboards and the verification gate. | "What is revenue" in chat describes a different table than the dashboard shows. |
| D3 | High | **The strongest check in the repository protects nothing the user sees.** The verification gate and the measure registry are reachable only through the harness API. No chat answer, tile or screen calls them. | "Verified" cannot be shown anywhere yet. |
| D4 | High | **Chat answers are checked by a weaker rule than tile analyses.** The chat's check compares bare digit strings and waves through numbers from the question. The strict checker (sign, unit, scale, direction) is used for tiles and decks only. | A wrong sign or unit can pass in chat. The UI audit caught a percentage-point change printed as a percentage. |
| D5 | High | **Units are guessed from column names and money is always written with `$`.** `amount_local` becomes "$1.25M"; `credit_limit_aed` becomes "$5.00M". A count of invoices was shown as "$17.00". | Wrong currency on screen. |
| D6 | High | **One query per question, no clarifying turn, no computation.** | "Why", "compare" and "what drives" questions get one aggregate or nothing. |
| D7 | High | **Latency.** 7 to 12 sequential model calls, plus a reload of every schema of every database on every validation pass. | 40 to 60 seconds per answer; the benchmark products answer metric questions in seconds. |
| D8 | Medium | **Nothing the user does teaches the agent.** Ratings, passing test cases and pinned tiles are stored but never reused. Saved analyses have no status, owner or version. | No verified-query library, which is table stakes at Snowflake, Databricks and TextQL. |
| D9 | Medium | **Definitions cannot be reviewed, dated or rolled back.** | A change to "revenue" is invisible. |
| D10 | Medium | **The module contracts feed dashboards only.** Chat and dashboards read two different models of the same business. | Two truths. |
| D11 | Medium | **Table search is vector-only on a small embedding model.** No keyword leg, no reranker. | Fragile on warehouses with 100+ tables; the extra model calls that compensate cost time. |
| D12 | Medium | **No regression set and no accuracy number for text-to-SQL.** | Quality and speed change unseen. The chat error above shipped this way. |
| D13 | Medium | **A budget refusal inside the agent is swallowed.** Every exception in a graph node is caught and the run continues on the previous node's decision. | "Daily AI limit reached" may surface as a wrong route instead of a clear message. |

### What is good here

Read-only execution is enforced, not assumed. Deterministic checks run before any model judgement (degenerate SQL, missing aggregation). Relative periods resolve against the data's last date and are stated in the answer. Approved forecasts are published into the warehouse, so chat reaches them with ordinary SQL. The Tests screen already has the mechanism for a regression set.

---

## 6. Harness and document search

### Where it stands against the owner's specification (v2.1)

| Requirement | Status | Note |
|---|---|---|
| Capability gateway (identity, strict input, policy, timeout, call log) | Done | Read capabilities only. |
| Agent runtime with a plan, tool calls and recovery | Missing | The chat is a fixed router, not an agent loop. |
| Three modes (direct, workflow, investigation) | Missing | |
| One answer that combines documents and figures | Missing | A question that asks for both gets only the document half. |
| Finance verification gate | Built, not connected | See D3. |
| Evidence references linked to answers | Partial | A call log exists; nothing links it to a chat message. |
| Parsing | Partial | Text, Markdown, HTML, CSV, PowerPoint, Word, Excel. **PDF, scans and old Office formats are refused.** |
| Hybrid search and reranking | Missing | The reranker switch lowers accuracy (0.771 to 0.629) because it reuses the same model. |
| Multilingual | Partial | Dutch through a glossary. No Arabic. |
| Access control at search and at fetch | Done | Filter inside the ranking query; re-checked at fetch. |
| Customer ingestion (upload, connectors, sync) | Missing | The only way in is a developer command. |
| Written summary with citation checking | Missing | Answers are up to three verbatim quotes. |
| Source chips and an evidence panel in the UI | Missing | No frontend file calls the harness. |
| Evaluation in the Tests screen and in CI | Partial | The tests exist as code; nothing is surfaced or scheduled. |

**Search quality on the test documents:** the right passage is first 77% of the time and in the top three 91% of the time. On an independent set, 11 of 12 absent topics are correctly declined and 3 of 27 answerable ones are wrongly declined. No forbidden document was ever returned.

### Open findings

Of the thirteen harness findings from 9 November, one is partly fixed (chat SQL now passes the guard) and twelve are open. The ones that matter most:

| # | Severity | Finding |
|---|---|---|
| H1 | High | **Admin → Tools describes limits that the chat does not use.** It shows 500 rows, 20 seconds, 8 calls per turn and "recomputes every figure". The chat runs 10,000 rows with no call budget and no verification, and its call-log row is written as "allowed, completed" before the query runs. |
| H2 | High | **A failed document search is reported as "no document covers this".** Timeouts, a busy slot and a switched-off tool all look like an honest "not found". |
| H3 | High | **State lives in process memory.** Open chat turns, call budgets, concurrency slots and verification evidence break as soon as there are two backend servers. |
| H4 | High | **Arabic and French questions never reach SQL in Auto mode**, and the embedding model is English-only. Both demo organisations are in the Middle East. |
| H5 | High | **The decline thresholds are tuned for one embedding model.** The example configuration names a different one, so a standard deployment is uncalibrated. |
| H6 | Medium | **With document search switched off, a document question is told "nothing covers it"** and advised to upload a document, though no upload exists. |
| H7 | Medium | **Hidden text is indexed** (hidden Word runs, hidden slides and sheets, `display:none` HTML), and the instruction screen is English-only and easy to evade with other languages or look-alike characters. |
| H8 | Medium | **The Excel parser can be crashed** by a crafted cell reference, and silently puts every cell in column A when references are missing. |
| H9 | Medium | **Quoted passages stay in chat history and exports** after access is revoked. |
| H10 | Medium | **Every sync re-embeds every document**, because the "unchanged" check runs after embedding. |
| H11 | Medium | **Word documents lose content silently**: headers, footers, footnotes, text boxes and content controls are skipped, yet the document shows as ingested. |
| H12 | Low | **Question text and full SQL are written to the log**, while the call log is carefully free of content. |

### What is good here

Tenant and access filtering sit inside the ranking query. Identity comes only from the server. Verbatim quoting means no invented document text. The verification gate is deterministic and "unknown" never passes. The documentation is honest about what is not built.

---

## 7. Libraries

### Backend

| Library | Verdict | Note |
|---|---|---|
| LangGraph | Correct but shallow | Compiled without a checkpointer. The state carries live objects (model clients, connections), so durable resume, interrupts and replay are impossible until that changes. |
| LangChain OpenAI client | Correct | One client factory; retries off; timeout set. The version cap exists only because `openai` is pinned for an evaluation harness. |
| Anthropic SDK | Unused by the app | Only reachable from the module eval runner, and not behind the AI budget gate. |
| sqlglot | Sound design, three edges | The guard catches only one error type (an unterminated string escapes it as a different error). It refuses some valid SQL (`AT TIME ZONE`, `make_interval`). Its deny-list is built by name lookup, so a renamed class in a new sqlglot version would silently drop out; the version is uncapped. |
| psycopg and psycopg-pool | Pool use correct, raw connects misused | 89 `psycopg.connect` sites in 35 files; 68 without a timeout. `predict/store.py` opens a connection per statement and is called 174 times. The AI budget opens two per model call. |
| SQLAlchemy and Alembic | Correct for the base catalogue only | 7 migrations. Everything added since creates its tables at first use: 98 `CREATE TABLE IF NOT EXISTS` and 43 `ADD COLUMN IF NOT EXISTS` in 29 modules, with no versioning, no rollback and races between processes. |
| FastAPI and pydantic | Works, weak contract | 90 of 332 routes have a response model, none of the new ones. 253 handlers read the raw request. 232 async handlers hop to a shared 40-thread pool that model calls can hold for minutes; the liveness check uses the same pool. |
| statsforecast, scikit-learn, shap | Correct API use | Models are pickled to a local volume. Library versions are not stored with them, and the recorded hash is not checked on load. |
| MLflow | Works | Relies on two internal APIs; the client version floats while the server is pinned. |
| pandera | Used, minimally | One three-column schema. |
| python-pptx | Correct | |
| Vault client | Wired but off | See S6. |
| Warehouse connectors (Snowflake, Databricks, Trino, Hive, MySQL, HeavyDB, DuckDB) | Wired, untested by the new modules | Every driver is imported into every process, so one broken driver breaks startup. The new modules assume Postgres. |
| Kumo predictions | Dead in the image | 4,108 lines and 7.9 MB of vendored files; the extra is not installed. This is the cause of the 18 "already failing" tests. |

**Used but not declared:** `asyncpg`, `statsmodels`, `Pillow`.

**Other code-health facts:** `retrieval/interactive` (4,521 lines) is imported only by tests. `server/ecl_dashboard` (10,842 lines, no tests of its own) duplicates `packs`. There are 495 broad `except Exception` blocks. No type checker runs in CI.

### Frontend

| Library | Verdict | Note |
|---|---|---|
| Next.js 16 | Misused in part | No `loading`, `error` or `not-found` files anywhere. One root layout picks the admin or app frame from a header, which is why the code forces full page reloads in five places. |
| React 19 Server Components | Almost unused | 201 client files (134 of 141 components). Pages are thin shells; data loads in 236 `useEffect` calls. No Server Actions. |
| better-auth | Wired correctly, risky set-up | Two global roles in a multi-tenant app (S3); open client registration; localhost origins trusted in production. |
| Prisma | Misused | A new client per call in production (`lib/prisma.ts:39-44`); schema managed with `db push`. |
| TanStack Query, axios, raw fetch | Three patterns side by side | 8 query hooks, 24 axios modules, about 76 raw fetch calls behind 12 private helpers. 122 silent catches. |
| OpenUI (generative chat visuals) | Correct | A fixed catalogue with validated properties and a fallback. |
| Chart.js and d3 in the widget frame | Risky | Loaded from a public CDN at runtime with no integrity hash; fails on closed bank networks. |
| tiptap, yjs, hocuspocus (shared pages) | Correct | |
| sigma and graphology (ontology graph) | Correct | Lazy-loaded; one 1,707-line file. |
| pptxgenjs, docx, exceljs | Correct placement, duplicated | Two JavaScript deck builders plus three Python ones. |
| zod | Underused | Runtime validation in 3 of 108 route handlers; 54 unchecked casts. |
| NVIDIA design system | Near-unused | A spinner and a tooltip, still shipped in the bundle. |
| Styling | Three systems | Tailwind (647 `zinc-*` classes), 25 CSS modules, a 1,915-line global stylesheet, 306 inline styles, 265 hard-coded colours. |
| Charts | Five separate implementations | And at least nine number formatters, plus the backend's. |
| Tests | None | No frontend unit tests. The 39 Playwright specs are not in CI. |

**Two design problems behind several bugs:**

- **Arabic and display currency are applied by rewriting the page after it renders.** A watcher scans the whole document, swaps text and converts `$` amounts with patterns. The figures on screen are then not the figures the app rendered, and it is the source of leak S1.
- **Types are written by hand**, not generated from the backend's contract, so the two sides drift.

**What is good here:** every route handler is explicitly guarded and a lint rule enforces it. The frontend-to-backend hop is signed. There is no `dangerouslySetInnerHTML` anywhere. TypeScript is strict with almost no `any`. Chat streams finish even if the browser disconnects.

---

## 8. UI and UX

The audit covered 44 views at two widths for the Azirra admin, plus a viewer and the bank admin. Screenshots are in `.parity/uxaudit/shots/` (not committed).

### What already feels right

- The dashboards: a guiding question, KPIs with comparison, a bridge that says it reconciles.
- The forecast screens: "a range, not a promise", the backtest hit rate, approver and version.
- The Analyse pop-up: ranked reasons, severity, role-addressed actions.
- Speed and cleanliness: sub-second page loads, zero console errors, zero controls without a name, visible focus rings.

### The fifteen issues, by user impact

| # | Issue | Fix |
|---|---|---|
| 1 | The old Users page shows other organisations' accounts (this is S3). | Scope it, or retire it for Admin → People. |
| 2 | **Chat answers are unreadable on a phone.** Follow-up chips render as clipped ovals over the text, the composer takes most of the screen, the rail covers the left edge. | Below 640 px: follow-ups in the flow under the answer, rail behind the menu button, the three pickers in one sheet. |
| 3 | **Chat answers are inconsistent and thin on trust.** No text for 39 seconds; progress reads "Preparing candidates"; some answers have no chart, no source line, no query toggle, no actions, no timing. | One answer card for every answer: text, chart, table, "Sources … as of …", "Show query", a checked label, actions, elapsed time. Stream the first sentence early. |
| 4 | **Three visual styles.** Frontier classic in the app, an indigo "Linear" look in Admin, the old NVIDIA layout on Data, Discovery, Analysis, Analytics and the ontology explorer. Admin shows "Frontier classic · In use" while not using it. | Admin on the brand tokens; restyle the old pages. |
| 5 | **Duplicate homes.** Two admin areas, three places for predictions, three places to switch modules, two people screens. | One of each; redirect the rest. |
| 6 | **Bank wording inside the energy organisation.** `/plugins` and `/data-model` talk about "the bank" and ECL; the ontology explorer shows an ECL node. | Take the wording from the organisation's profile; add a check. |
| 7 | **The rail is icon-only** and opens over content; on phones it is a permanent 70 px strip plus a separate menu button. | Labels at desktop width; a drawer on phones; an Admin entry for admins. |
| 8 | **Reports and Automations disagree.** Reports shows a live weekly schedule while Automations and Admin show zero schedules. | Reports lists outputs, Automations lists schedules; show the same schedule in both. |
| 9 | **The user menu is a junk drawer** of 11 items. | Keep Personalisation, theme, language, sign out. Move the rest into Admin or Data. |
| 10 | **Every tile on a dashboard shows the same 10–11 source tables.** | Show the tables that tile reads, with the as-of date. |
| 11 | **Tables and labels clip without a cue**, worst on phones. | A visible horizontal scroller; wrap long labels; the period control becomes a select on phones. |
| 12 | **The composer has no send button.** The round black button is voice mode. | An arrow button when there is text. |
| 13 | **Inconsistent terms.** Dashboard/Dashboards; Assistant/Agent/Jameel/Rayan/Noor; Forecasts/Predictions/Models; Space/Canvas/Page; "ECL narrator" as the bank's dashboard title. | One glossary; sentence case. |
| 14 | **Low contrast.** Lime on pale grey is 1.13:1; Admin grey text is about 3:1. 38 of 111 text nodes on the Admin overview fail AA. | Dark green or ink for text on pale chips; darken the Admin grey. |
| 15 | **Silent states.** A viewer who opens an admin page lands on chat with no message. "Nothing here." The ontology explorer is blank while loading. | A "you need an administrator" page; empty states with one action; skeletons. |

### Proposed navigation

- **Rail:** Chat · Dashboards · Forecasts · Data (catalogue, glossary, ontology) · Tasks · Spaces · Reports and automations · Admin (admins only).
- **User menu:** Personalisation · theme · language · sign out.
- **One Admin console**, in the organisation's brand:
  - *Organisation:* overview, modules and dashboard access, people and access, brand.
  - *AI:* assistant (settings, tools, skills, prompts), AI refresh, quality (feedback, tests, question log).
  - *Predictions:* new predictions, governance and monitoring.
  - *Data:* connections, zones/tags/rules, sensitive data, semantic layer, import and export.
- **Remove or redirect:** `/models`, `/settings/dashboards`, `/analysis`, `/analytics`, the `/settings` landing.

---

## 9. Platform and operations

### Scorecard (0 to 5)

| Area | Score | Reason |
|---|---|---|
| Deployment and packaging | 2 | Compose is sound for one host. The Helm chart is the upstream one and misses the identity secret, collaboration, MLflow, the model volume and the read-only database settings. |
| Secrets | 2 | One `.env` goes to every container. Vault support is real but off. |
| Database and migrations | 2 | About 140 schema statements run at first use, outside Alembic. |
| Connections and pooling | 1 | See below. |
| AI runtime | 1 | One Mac, six slots, no failover, no real token counts. |
| Security posture | 2 | The new parts are solid; the inherited parts are open (section 4). |
| Observability | 1 | Plain-text logs. No request ids, metrics, tracing or error tracker. |
| Tests | 3 | About 2,900 Python tests, strong on the data layer and harness. None for the 115 dashboard-engine routes; none in the frontend. |
| CI/CD | 1 | Workflows run only on `main`, publish to NVIDIA's registry and never run end-to-end tests. Lint currently fails (30 errors). |
| Readiness for several servers | 2 | Background workers are safe (locks and leases). Chat state, harness state and caches are per process. |
| Repository hygiene | 2 | 51 commits ahead of local `main`, 119 ahead of upstream. NVIDIA's security contact, code owners and base images remain. |

### Why Postgres hit 100 connections

One backend process can hold up to 78 pooled connections: 10 for the catalogue, 40 for two vector stores, 28 for seven warehouse connections. On top come the unpooled connects.

- Idle, the whole stack sits at roughly 35 to 50 of 100.
- Each concurrent conversation starts its own worker process, which opens pools to **all seven warehouses of all organisations** and adds 12 to 15 connections.
- Four or five conversations, a dashboard load and the AI refresh together reach 100.
- A second limit is close behind: each read-only role allows 20 connections, which five processes exhaust.

### The two "already failing" test groups

- **Kumo (18 tests):** the optional package is not installed in the image and the test file does not skip without it. An environment gap, not a regression.
- **Chat SQL rule (4 tests):** these were the chat server error. They pass after `69ba8b65`. They need a database, which CI does not provide on this branch. That is why the error shipped.

### Other operational findings

| # | Severity | Finding |
|---|---|---|
| P1 | High | All AI depends on one laptop process. The proxy returns zero token usage, so cost is estimated from character counts. |
| P2 | High | The app creates databases at runtime and therefore needs a privileged database role. The store that holds automations, shared pages and agent tasks for every organisation derives its connection from one warehouse's credentials. |
| P3 | High | CI does not run on the working branch. Nothing checks a commit before it reaches the running app. |
| P4 | Medium | Forecast training runs in a background thread and is lost on restart. Model files sit on a local volume that a second server cannot see. |
| P5 | Medium | A governance approval and its audit row are written on two separate connections with no status guard. A crash leaves an approval without its audit row. |
| P6 | Medium | When a dashboard asks for an unknown database name, the code closes every warehouse pool while other requests may be mid-query (*effect suspected*). |
| P7 | Medium | About 100 environment variables are read by the code but not documented. |
| P8 | Low | Uploads are read fully before the size check. Sensitive-data detection only tags columns; nothing enforces the tags in answers. |

---

## 10. What was already fixed (9 to 11 November)

So the roadmap does not repeat them:

- Chat and tile SQL run read-only through one guard, with a row cap and a timeout.
- Read-only database roles per warehouse are live for all seven databases.
- Organisation admins are limited to their organisation; platform admin is separate.
- The user identity between frontend and backend is signed.
- Business memories, risk policy, zones, groups, the owner list and display currency rates are per organisation.
- The figure checker compares sign, unit, scale and direction (for tile analyses and decks; not yet for chat, see D4).
- Forecast governance: four eyes in separated mode; one administrator may decide alone in administrator mode (owner decision, 10 November).
- The AI proxy and deck runner need a token, have hard time limits, and the deck agent has no shell tools.
- Background jobs survive restarts; an AI budget per organisation exists; forecast data quality checks are real.
- "Create a deck" and "create a report" work from chat; relative periods count from the data's last date; percentage columns are scaled per column.
- Chat visuals can be pinned to a dashboard; own dashboards have a grid.
- The chat server error for non-data messages (`69ba8b65`).

---

## 11. Decisions the owner needs to make

These shape the roadmap and cannot be settled by an engineer.

1. **AI runtime.** An earlier decision keeps all product AI on the Claude command-line tool. Production needs direct API calls behind a gateway (real token counts, failover, per-organisation keys). Keep the CLI for development only?
2. **Scheduled prompts against the SQL rule.** TextQL's playbooks run prompts on a schedule. Your rule says a model writes SQL only for a person's own chat question. The proposal that respects the rule: scheduled work may only use registered metrics and verified queries, never newly written SQL. Agree?
3. **The inherited pages.** Retire, hide for tenants, or rebuild under the organisation boundary? The specs assume: fix the leaks now, then merge what is useful into Admin and Data and remove the rest.
4. **Arabic.** Is Arabic a launch requirement? If yes, it moves multilingual retrieval and a proper translation catalogue forward.
5. **How far toward Palantir.** Object pages and governed actions are a large step. The roadmap puts them after the analyst core. Confirm the order.
6. **Fork status.** The repository still carries NVIDIA's security contact, code owners, registry and licence headers. Decide the relationship with upstream.

---

## Appendix A: benchmark sources

TextQL: `docs.textql.com` (Ana overview, ontology, citations, forms, evaluations, feed, dashboards, RBAC, changelog) and `textql.com/blog` (launch roundup, ontology v3).

Palantir: `palantir.com/docs/foundry` (ontology, action types, AIP features, AIP Analyst, AIP Evals, Logic, Automate, Workshop, security, Checkpoints, global branching, ontology scenarios, document intelligence).

Adjacent: Snowflake semantic views with verified queries, Databricks Genie, ThoughtSpot Spotter, Hex threads.

All fetched on 11 November 2026. TextQL claims are vendor-stated.

## Appendix B: where the evidence lives

- UI screenshots and per-page measurements: `.parity/uxaudit/` (git-ignored).
- Harness decisions and acceptance matrix: `docs/harness/`.
- Document-search test results: `docs/harness/results/`.
- Earlier review and fixes: commits `7fc0d4a7` to `1b0e8957` on this branch.
