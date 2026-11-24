# Frontier Finance: roadmap and executable specs

**Historical roadmap notice (21 November 2026):** This is the **11 November product-review execution plan**, retained for its original S/D/H/UX findings and remediation specifications. The current, finance-first V3.1 priorities and acceptance gates are in the [root `ROADMAP.md`](../../ROADMAP.md): **Variance Engine → Predictive Forecasting → FP&A Three-Statement / Latest Estimate**, with Company Brain access/security in parallel. Do not use this historical phase order as an override of the newer user-approved architecture or assume historical target states are shipped.

**Date:** 11 November 2026
**Source:** [2026-11-11-product-review.md](2026-11-11-product-review.md). Finding ids (S1, D2, H3 …) refer to that report.
**For:** an engineering agent (Claude Opus) executing one spec at a time, and the product owner who decides the order.

---

## Part 1. Roadmap

Seven phases. Each phase leaves the product in a better, shippable state. Sizes are relative: **S** is under a day of agent work, **M** is one to three days, **L** is more and should be split into commits per step.

| Phase | Goal | Specs | Why this order |
|---|---|---|---|
| **0. Safety net** | Close the open leaks and make every commit checked | 0.1 – 0.6 | Nothing else matters while data can leak, and nothing stays fixed without CI. |
| **1. A trustworthy analyst** | Chat answers ordinary questions, fast, from one metric definition, with a checked label | 1.1 – 1.7 | This is the TextQL core, and every later phase builds on the metric registry. |
| **2. Honest harness, real documents** | The harness governs what users see; customers can add documents | 2.1 – 2.5 | Connects what is already built, then opens ingestion. |
| **3. One product** | One navigation, one look, one answer card, a usable phone layout | 3.1 – 3.6 | The UI is where the buyer judges it. Can run in parallel with phases 1 and 2. |
| **4. Production platform** | AI gateway, pooled connections, migrations, observability | 4.1 – 4.6 | Needed before a second customer. 4.1 and 4.2 can start early. |
| **5. Ontology and actions** | Object pages, governed actions, lineage, scenarios | 5.1 – 5.4 | The Palantir side. Needs the metric registry from phase 1. |
| **6. Proactive and reach** | Feed, scheduled playbooks, Slack/Teams/email | 6.1 – 6.2 | Needs verified queries (1.5) and the job queue (4.3). |

**Suggested first batch:** all of phase 0, then 1.1, 1.2 and 1.3 in that order, with 3.3 and 3.4 (answer card and phone layout) alongside.

**Owner decisions that gate specs** (details in the report, section 11):

| Decision | Gates |
|---|---|
| D-A. Direct model API behind a gateway for production; CLI proxy for development only | 4.3 |
| D-B. Scheduled work may use registered metrics and verified queries only, never newly written SQL | 6.1 |
| D-C. Inherited pages: fix leaks now, merge the useful ones into Admin and Data, remove the rest | 0.3, 0.4, 3.1 |
| D-D. Arabic as a launch requirement | 0.1 (depth), 2.3 |
| D-E. Object pages and actions after the analyst core | Phase 5 |
| D-F. Relationship with the upstream NVIDIA repository | 0.6, 4.6 |

---

## Part 2. Rules for the executing agent

Read these before any spec. They are the product's standing rules; a spec never overrides them.

### Product rules

1. **A model writes SQL only for the user's own chat question about the data** (ADR-14). Never in background, proactive, scheduled, tile-analysis or refresh work. Enforce in code, not in a prompt. Re-running a saved, checked statement is allowed.
2. **Every figure traces to a row.** AI text is checked in code before it is shown. Never weaken a check to make an answer pass; an honest "not in the data" is correct.
3. **Every organisation gets the same features.** Nothing hard-coded for the bank or the energy company; wording comes from the organisation's profile.
4. **Agents read and propose; people decide.** Approving, publishing, overriding and deploying happen behind a named person and a reason.
5. **The look is "Frontier classic":** white page, grey rounded tiles, violet, ink and lime. No horizontal scroll at 375 px.
6. **Governance is one unified screen.** MLflow is a backend store, never its own screen.
7. **Forecast approval:** in administrator mode one administrator may decide alone; in separated mode four eyes apply.

### Working rules

- **Repository:** `~/tools/auto-ontology`. Work on a new branch per phase cut from `feat/harness-sidekick-rag-d0` (for example `feat/p0-safety-net`). Never push, merge or force-push without the owner's explicit instruction. `origin` is the upstream NVIDIA repository: never push there.
- **One commit per finished spec step**, path-limited `git add`, with tests and docs in the same commit. Other sessions may edit the same checkout: never revert files you did not change.
- **No destructive migrations.** Add columns and tables; never drop or rewrite data. Secrets go in `.env` (git-ignored), never in code or output.
- **Read the Next.js guide** in `frontend/node_modules/next/dist/docs/` before writing frontend code; version 16 differs from older ones.
- **A spec is done when** its acceptance tests pass, the full backend suite shows no new failures against the branch point, `npx tsc --noEmit` and `eslint` are clean, and you have checked the change in the running app (desktop and 375 px for UI work).
- **If a spec's premise is wrong** (the code is not as described), stop and report rather than improvise.

### Commands

```bash
# Rebuild and restart (Docker runs on Colima; only folders under $HOME are mounted)
cd ~/tools/auto-ontology
DOCKER_BUILDKIT=1 docker compose up -d --build --no-deps auto-ontology auto-ontology-frontend

# Backend tests with the database reachable
docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres \
  -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c \
  "/opt/venv/bin/python -m ensurepip >/dev/null 2>&1; /opt/venv/bin/python -m pip -q install pytest pytest-timeout >/dev/null 2>&1; \
   /opt/venv/bin/python -m pytest -q -p no:cacheprovider --timeout=600 <paths>"

# Frontend checks
cd frontend && npx tsc --noEmit -p . && npx eslint .

# AI proxy on the host (needed for any model call)
cd ~/tools/claude-cli-proxy && set -a && . ./.proxy-token.env && set +a && \
  nohup uv run uvicorn proxy:app --host 127.0.0.1 --port 8787 >> proxy.log 2>&1 &
```

Backend calls made by scripts must be signed: `auto_ontology.server.identity.signed_headers(user_id)`.

Known state of the suite at `69ba8b65`: the only failures are 18 Kumo tests (optional package not installed; spec 0.6 fixes the skip).

---

## Part 3. Specs

Each spec has: the goal, the findings it closes, where to work, what to build, how it is accepted, and what is out of scope.

---

### Phase 0. Safety net

#### 0.1 Close the public translation dictionary (S1) — S

- **Goal:** no text from a user's screen is stored in a shared table or served without a login.
- **Where:** `frontend/app/api/i18n/[...path]/route.ts`, `frontend/components/i18n/ArabicLayer.tsx`, `auto_ontology/server/ecl_dashboard/i18n.py`.
- **Build:**
  1. Make the `GET` route require a signed-in user; forward the identity.
  2. Add `tenant_id` to the dictionary table (additive). Reads and writes are scoped to the caller's organisation. Existing rows get no tenant and are never served.
  3. Mark chat answers, tile bodies, tables and analysis text `data-no-translate` so only interface words are sent. The server refuses strings longer than 120 characters or containing a digit run of 4+.
- **Accept:** an unauthenticated `GET /api/i18n/dict` returns 401. A user of organisation A never receives a row written by organisation B (API test). Arabic mode still translates the navigation and buttons (e2e).
- **Out of scope:** replacing the DOM-rewriting approach (spec 3.2).

#### 0.2 Login destination and security headers (S2, S9) — S

- **Where:** `frontend/app/login/page.tsx`, `frontend/next.config.ts`.
- **Build:**
  1. Accept `next` only if it starts with a single `/` and not `//` or `/\`; otherwise use `/`. Apply at all three uses.
  2. Add `headers()` with a content security policy (self, the collaboration websocket, no inline script except Next's nonce), `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, and HSTS when not on localhost.
- **Accept:** e2e: `/login?next=javascript:alert(1)` and `?next=https://example.com` both land on `/`. Every page still renders with no CSP violation in the console (run the existing e2e suite).

#### 0.3 Organisation boundary in the frontend layer (S3, S7) — M

- **Where:** `frontend/auth/auth.ts`, `frontend/auth/with-auth.ts`, `frontend/app/api/users/**`, `frontend/app/api/analytics/route.ts`, `frontend/app/api/openui/answer/[id]/route.ts`, `frontend/prisma/schema.prisma`, `frontend/app/settings/users`.
- **Build:**
  1. The auth library's admin endpoints (list users, set role, set password, impersonate, delete) are allowed only for platform admins (the same allow-list the backend uses, `PLATFORM_ADMIN_USER_IDS`).
  2. Organisation admins manage people only through the backend's tenant-scoped routes. `/settings/users` lists only the caller's organisation, or redirects to `/admin/people`.
  3. Add `tenantId` (nullable, additive) to `Prompt`, `Configuration`, `Acronym`, `ConversationAnalytics`; write it on create; filter on it in every read. The analytics route returns only the caller's organisation.
  4. The answer-by-id route forwards the user; the backend checks the owner.
- **Accept:** as the Azirra admin, the Users page and the analytics route show no bank rows; a set-password call on a bank user returns 403; a platform admin still can. Reading another user's answer id returns 404.

#### 0.4 Every backend route knows its caller and its organisation (S4, S5) — L

- **Where:** `auto_ontology/server/identity.py`, `frontend/auth/proxy-backend.ts`, and the inherited routers: connections, datasources, exploration, search, terms, tags, rules, sql_attributes, metadata, semantic_compilation, model interchange, `oiu`.
- **Build:**
  1. `proxyToBackend` always forwards the signed user; remove the option not to.
  2. The identity middleware rejects requests without a signed identity on every path except health checks and an explicit allow-list.
  3. One shared dependency `tenant_scope(request)` returns the caller's organisation and its database ids. Each inherited router filters reads by those databases and refuses writes outside them. Connection management and semantic-compilation reset become platform-admin only.
  4. A test walks the OpenAPI route list and fails if a route neither uses the dependency nor is on the allow-list.
- **Accept:** as a bank viewer, terms, search, exploration and connections return nothing from the energy company's databases (API tests per router). An unsigned call to any non-health route returns 401. The route-coverage test passes.
- **Out of scope:** rebuilding these pages' UI.

#### 0.5 Credentials and privileged access (S6, S8, S10) — M

- **Where:** `auto_ontology/dal/connections.py`, `auto_ontology/server/tenancy.py`, `auto_ontology/server/predict/forecasts.py`, `predict/store.py`, `packs/admin.py`, `packs/suggest.py`, `ecl_dashboard/data.py`, `frontend/auth/bearer.ts`, `frontend/app/api/dev-login/route.ts`, `.env.example`, `scripts/`.
- **Build:**
  1. Encrypt connection credentials at rest with a key from the environment (envelope encryption; Vault stays supported). Migrate existing rows in place on first read; never log a decrypted value.
  2. A script `scripts/provision_app_roles.sql`: a non-superuser application role per store database and a per-organisation writer role limited to schema `predictive`. Forecast publishing uses the writer role in one transaction. The remaining superuser reads go through the read-only connector.
  3. Bearer tokens: an audience allow-list from the environment; require `email_verified`.
  4. Demo sign-in: off by default, refused when `NODE_ENV=production`, and no trust in the `Host` header.
- **Accept:** the catalogue table holds no readable password (test reads the row). Forecast publishing works with the writer role and fails cleanly without it. A token with a foreign audience is refused. Demo sign-in returns 404 with the default configuration.

#### 0.6 CI on every branch (P3, D12) — M

- **Where:** `.github/workflows/` in the owner's repository (`handover` remote), `pyproject.toml`, `auto_ontology/retrieval/kumo/tests/test_wiring.py`.
- **Build:**
  1. One workflow on every push and pull request: ruff (make undefined-name errors blocking; fix the current 30 errors), `pytest` with a Postgres service container, frontend `tsc`, `eslint` and `next build`, and a Playwright smoke of 5 specs against a seeded stack.
  2. `pytest.importorskip("kumo_relational_client")` in the Kumo test file.
  3. A route test for the chat's general-answer path that needs no model (stub the answer call), so the 10 November error cannot return.
  4. Remove or disable workflows that publish to NVIDIA's registry.
- **Accept:** the workflow is green on the branch. Reintroducing the undefined-name bug locally makes it red.
- **Needs:** decision D-F for step 4.

---

### Phase 1. A trustworthy analyst

#### 1.1 Decide "data question" from the organisation's own vocabulary (D1, H4) — M

- **Goal:** ordinary analyst questions reach SQL in Auto mode, in English, Dutch and Arabic, without loosening ADR-14.
- **Where:** `auto_ontology/harness/intent.py`, `auto_ontology/server/chat/router.py`, `auto_ontology/server/chat/sql_turn.py`.
- **Build:**
  1. Build, per organisation and cached with the catalogue version, a vocabulary from terms, attributes, metric names and synonyms, table and column labels, and dimension values (field names, products, regions).
  2. A message is a data question when it names something from that vocabulary together with a question form, a period, a comparison or an aggregation word; or when it is a follow-up ("why", "compare", "and per month") to a data answer in the same conversation.
  3. Keep the existing word list only for clear negatives (greetings, app help, document cues). Document cues still win, as today.
  4. Add Arabic and French cue words; normalise Unicode before matching.
- **Accept:** a fixture of 40 questions per organisation (20 data, 20 not), including the four that fail today and five Arabic ones, classifies at least 38 of 40 correctly. The 22-question non-SQL test from 9 November still runs no SQL. All existing ADR-14 tests pass.

#### 1.2 One metric registry (D2, D9, D10) — L

- **Goal:** a metric is defined once, versioned and approved, and every surface reads that definition.
- **Where:** new `auto_ontology/server/metrics/` (store, compiler, router), an Alembic migration, `auto_ontology/harness/measures.py`, `auto_ontology/server/packs/dashboards.py`, `auto_ontology/server/chat/definitions.py`, `auto_ontology/harness/verify.py`, `modules/*/dashboards/*.yaml`, `modules/*/data/contract.yaml`.
- **Build:**
  1. Tables `metric` and `metric_version`: organisation, id, name, synonyms, version, status (draft, approved, retired), owner, approver, approved_at, effective_from, the SQL expression over contract entities, unit, currency, grain, time column, allowed dimensions, "higher is better".
  2. A loader that imports today's definitions from `demo_meta.metric_definition`, `harness/measures/*.json` and tile YAML, and **reports conflicts instead of picking one** (revenue is the known case; the owner decided on 9 November that energy revenue is the monthly allocation).
  3. A compiler: metric + dimensions + period + filters → one SQL statement through the organisation's binding.
  4. Consumers switch over: tiles may reference `metric: <id>`; the chat's "what is X" reads the registry; the verification gate reads the registry; the measures JSON becomes generated output.
  5. Admin → Data → Metrics: list, definition, version history, propose a change, approve (administrator mode: one admin; separated mode: four eyes), with a diff.
- **Accept:** for every registered metric, the compiled SQL returns the same value as the tile that shows it (a test per organisation). Chat's definition of revenue names the same table as the dashboard. A changed definition is not used until approved, and the previous version stays readable.
- **Out of scope:** migrating every tile; start with the KPI strip tiles of each module.

#### 1.3 Check every chat answer strictly and show the result (D3, D4, D5) — M

- **Where:** `auto_ontology/retrieval/text_to_sql/answer_from_rows.py`, `agents/response.py`, `auto_ontology/server/grounding.py`, `auto_ontology/harness/capabilities.py`, `frontend/components/chatPage/MessageBubble.tsx`.
- **Build:**
  1. Replace the digit-set check with `grounding.Evidence` built from the typed result rows. A figure that fails is removed or flagged, as tile analyses do.
  2. Unit and currency come from the metric (1.2) or the column's attribute. Never default to `$`. Percentage points are written "pp".
  3. For answers built from registered metrics, run `finance.verify` and return a label bound to the figure (value, unit, period, metric version).
  4. The answer shows one of: "Checked against the data", "Partly checked" (with which figures), or nothing. A hover on a figure shows metric, version, source table and period.
- **Accept:** the four wrong examples from the 9 November review (direction, unit, scale, digits) are refused in a chat answer. `amount_local` and `credit_limit_aed` are not written with `$`. A registered-metric answer shows the checked label; changing the stored figure in a test makes the label disappear.

#### 1.4 A fast path for metric questions, and a faster agent (D7) — L

- **Goal:** a question about registered metrics answers in under 10 seconds; others in under 25.
- **Where:** `auto_ontology/retrieval/text_to_sql/text_to_sql_graph.py`, new `agents/metric_plan.py`, `agents/sql_parse_validation.py`, `auto_ontology/server/chat/router.py`, `auto_ontology/visualization/analyze.py`.
- **Build:**
  1. New entry branch: one model call parses the question into metrics, dimensions, period and filters (structured output, validated against the registry). If it resolves fully, compile the SQL with 1.2, run it, write the answer (one call). No retrieval, no repair loop.
  2. Otherwise fall through to the existing graph, with: intent and extraction merged into one call; schemas cached per organisation and catalogue version, scoped to the target database; simple charts chosen in code (time series → line, categories → bars, one number → KPI), model only for the rest.
  3. Stream the first sentence of the answer as soon as it exists; draw the chart after.
  4. Record per answer: path taken, model calls, seconds.
- **Accept:** on the 1.7 question set, median time for metric questions is under 10 s and the fast path's answers equal the slow path's on the same questions. No regression in the ADR-14 tests.

#### 1.5 Verified queries that the agent reuses (D8) — M

- **Where:** `auto_ontology/dal/schema.py` (`custom_analysis`), `ecl_dashboard/tests_api.py`, `packs/custom.py` (pins), `chat/worker.py`, `agents/candidates_preparation.py`, Admin → AI → Quality.
- **Build:**
  1. Saved queries get organisation, status (candidate, verified, retired), owner, verified_by, version and the questions they answer.
  2. Candidates come from: an answer rated up, a passing test case, a pinned tile. An admin verifies them on one screen (question, SQL, result preview).
  3. The agent retrieves verified queries first. An exact or near-exact question match runs the verified SQL (re-checked by the guard) and marks the answer "Verified query".
- **Accept:** verify a query, ask the same question in new words: the answer uses the verified SQL, shows the badge and takes one model call. Retiring it removes the badge.

#### 1.6 An analyst loop inside the chat turn (D6) — L

- **Where:** `text_to_sql_graph.py`, `auto_ontology/retrieval/interactive/clarify.py` (exists, unwired), `chat/router.py`, `chat/sql_turn.py`, the chat frontend.
- **Build:**
  1. **Clarify:** when the question is ambiguous on metric, period or scope, ask one question as a card with two to four options and "something else". On by default; the user can switch it off.
  2. **Plan:** for "why", "compare" and "what drives" questions, plan up to five read-only queries inside the same turn (ADR-14 allows several reads in the user's own turn; each passes the guard and lands in the call log).
  3. **Compute:** a whitelist of calculations on the returned rows, in code: change and percentage change, contribution to change, variance decomposition (price, volume, mix where the metric allows), ranking, correlation, seasonal decomposition (reuse `predict`). No free Python.
  4. **Show the work:** the answer lists the steps in plain words, each with its query behind "Show query".
  5. Make the graph state serialisable (no live clients or connections in state) and add a Postgres checkpointer so a turn can pause for the clarifying answer.
- **Accept:** "Why did operating margin fall last quarter?" returns a decomposition with at most five queries, each visible. An ambiguous "show me the numbers" produces one card, and the reply continues the same turn. Total queries per turn are capped and logged.

#### 1.7 Evaluations as a product screen (D12) — M

- **Where:** `modules/*/evals/`, `ecl_dashboard/tests_api.py`, Admin → AI → Quality, the CI workflow.
- **Build:**
  1. A question set per organisation of at least 50 questions with expected SQL or expected values with tolerance, covering each module, periods, follow-ups, and questions that must be declined.
  2. A runner that records per question: correct (rows match), path, model calls, seconds, checked-label state.
  3. A screen showing the latest run, the trend, and failures with a side-by-side diff. Runs nightly and on demand.
  4. A 10-question subset as a merge gate in CI (with recorded model responses so it is deterministic).
- **Accept:** the screen shows an accuracy number and median latency per organisation; a deliberately broken metric definition turns the run red.

---

### Phase 2. Honest harness, real documents

#### 2.1 One real execution path and shared state (H1, H2, H3, H6) — L

- **Where:** `auto_ontology/harness/gateway.py`, `verify.py`, `rag/store.py`, `rag/embed.py`, `capabilities.py`, `auto_ontology/server/chat/sql_turn.py`, `documents.py`, `definitions.py`, `router.py`, `harness/admin_view.py`.
- **Build:**
  1. Chat SQL runs through `Gateway.invoke("data.sql_read")`, so the limits, the organisation switch and the call log are real. Admin → Tools then shows true numbers.
  2. Turns, call budgets, concurrency slots, idempotency keys and verification evidence move to Postgres with expiry. A turn can be closed from any server.
  3. One typed outcome for document search and definitions: `off`, `switched_off`, `failed`, `declined`, `found`. The chat says "Document search is unavailable right now" for failures and only says "no document covers this" for a real decline. "Tools used" lists only what ran.
  4. The embedding timeout plus retry is shorter than the capability timeout; a timed-out call frees its slot.
  5. A connection pool for the harness store.
  6. The Definitions tool respects its admin switch in Auto.
- **Accept:** a simulated embedding outage gives the "unavailable" message. Two gateway instances share a turn (open on one, close on the other). The limits on Admin → Tools match what a test measures.

#### 2.2 Answers that combine documents and figures (spec v2.1) — L

- **Depends on:** 1.6 (the loop), 2.1.
- **Build:** inside the bounded loop, a question that needs both a document and a figure calls both tools. The written answer cites each sentence: document sentences to a quoted span (checked: the span must contain the claim's key terms), figures to a query result that passed 1.3. Sentences without support are dropped.
- **Accept:** "What does the overlay policy say, and what is total ECL for November 2026?" returns both halves with a citation each. A document that contradicts the data produces the existing warning.

#### 2.3 Retrieval quality (H4, H5, D11) — M

- **Where:** `auto_ontology/harness/rag/search.py`, `embed.py`, `store.py`, `auto_ontology/vdb/postgres.py`.
- **Build:** a multilingual embedding model (English, Arabic, Dutch, French); a keyword leg (Postgres full-text and trigram) fused with the vector leg; a real cross-encoder reranker, or remove the rerank flag; decline thresholds stored per embedding model in the index metadata, with "no calibration → do not answer on the rule"; the query rewritten with conversation context; one index partition per organisation.
- **Accept:** on the existing held-out set, first-hit accuracy rises above 0.85 with zero forbidden hits, Arabic questions against English documents find their passage in the top three at least 80% of the time, and a small organisation's results do not change when another organisation's index grows tenfold.
- **Needs:** decision D-D for Arabic depth.

#### 2.4 Customers can add documents (spec v2.1) — L

- **Where:** new upload route and `auto_ontology/harness/rag/ingest.py`, `parse.py`; a new Admin → Data → Knowledge screen.
- **Build:**
  1. Upload API with size and type limits checked before reading the body; virus-scan hook; one job per document on the job queue.
  2. A text-PDF parser (page anchors, tables as rows). Scanned PDFs are declared unsupported with the reason, until OCR is added.
  3. Parser hardening: skip hidden runs, slides, sheets and hidden HTML or flag them; Excel references bounded and validated (H8); Word headers, footers, footnotes and text boxes read, with an extraction-coverage figure per document (H11).
  4. Access: organisation, groups (resolved on the server), named people, and classification enforced in the filter.
  5. The Knowledge screen: documents with status, version, access, chunks, last sync; replace, revoke, delete; a "try a question" box that shows what would be retrieved and why.
  6. Hash before embedding, so unchanged documents cost nothing (H10).
- **Accept:** an admin uploads a PDF policy, asks about it in chat and gets a cited passage; a viewer outside the document's group does not. A crafted Excel file is refused with a reason, not a crash.
- **Out of scope:** SharePoint, Drive and S3 connectors (one follow-up spec per connector).

#### 2.5 Evidence in the interface (H7, H9) — M

- **Build:** source chips under every document answer; an evidence panel that re-authorises each passage when opened; chat history and exports store references and re-check access at render time, replacing revoked passages with "no longer available"; text normalised (Unicode, zero-width, look-alikes) before the instruction screen, with Dutch and Arabic patterns added.
- **Accept:** revoke a document, reopen the conversation and export it: the passage is gone from both. A Dutch and an Arabic injected instruction are flagged.

---

### Phase 3. One product

#### 3.1 One navigation, one admin (UX 5, 7, 8, 9, 13) — M

- **Where:** `frontend/common/NavRail.tsx`, `frontend/common/UserMenu.tsx`, `frontend/components/admin/AdminShell.tsx`, `frontend/app/settings/**`, `frontend/app/models`, redirects.
- **Build:** the navigation proposed in the report (section 8): rail with labels at desktop width and a drawer on phones; a four-item user menu; one Admin console grouped as Organisation, AI, Predictions, Data; Reports and Automations as one area with tabs. Redirect `/models`, `/settings/dashboards`, `/analysis`, `/analytics` and the `/settings` landing. Apply one glossary: Dashboards, Assistant, Forecasts, Spaces, "Credit risk" (not "ECL narrator").
- **Accept:** every old URL redirects to its new home; no setting can be changed in two places; the e2e navigation spec is rewritten and green.
- **Needs:** decision D-C.

#### 3.2 One design system (UX 4, 10, 14; frontend findings 13, 16) — L

- **Build:**
  1. Admin shell and inherited pages on the `--ff-*` brand tokens; remove the indigo palette from Admin unless the organisation chose it.
  2. One chart kit (keep `components/packs/charts.tsx` as the base) used by chat, dashboards and forecasts; one number formatter that takes locale, unit and currency **at render time**. Retire the Arabic and currency DOM-rewriting layers in favour of message catalogues and the formatter.
  3. Contrast: no lime text on pale backgrounds; Admin grey at least 4.5:1.
  4. Each tile's source line shows the tables that tile reads, with the as-of date.
  5. Self-host the chart libraries used inside the widget frame.
- **Accept:** an automated contrast check passes AA on the ten sampled pages; a visual diff shows Admin in the classic look; switching display currency changes figures without any DOM watcher; no request leaves for a public CDN.

#### 3.3 One answer card (UX 3, 12) — M

- **Where:** `frontend/components/chatPage/**`.
- **Build:** every answer renders the same card: the period used, the text (first sentence streamed early), chart when two or more numeric series exist, table in a scroller, a "Sources · as of" line, "Show query", the checked label from 1.3, actions (copy, pin, export, rate), elapsed time. Progress steps in plain words ("Reading your data", "Checking the figures"). A send button in the composer; voice is secondary. Model picker shows only models the organisation may use, with plain names.
- **Accept:** the same five questions produce cards with identical structure; the e2e test asserts each element exists.

#### 3.4 Phone layout (UX 2, 11) — M

- **Build:** below 640 px: rail becomes a drawer; follow-ups are full-width rows in the flow; the three pickers collapse into one "Options" sheet; wide tables get a horizontal scroller with a fade; the period control becomes a select; the Analyse pop-up becomes a full-screen sheet with a readable chart.
- **Accept:** screenshots at 375 px for chat, a dashboard, the Analyse sheet and a forecast show no overlapping or clipped text; no horizontal page scroll anywhere (the `/analysis` overflow is gone or the page is removed).

#### 3.5 Frontend architecture (frontend findings 6, 10, 11, 12, 15, 17) — L

- **Build:** route groups `(auth)`, `(app)`, `(admin)` with their own layouts (removes the forced full-page reloads); `loading`, `error` and `not-found` files per group and a global error boundary; a Prisma singleton in every environment; one typed API client generated from the backend's OpenAPI contract, used by TanStack Query, replacing axios and the private fetch helpers; first paint of dashboards and Admin read in Server Components; the backend proxy streams bodies and has a timeout; session and tenant read once per request with React `cache()`.
- **Accept:** no `window.location.assign` used for layout reasons; a thrown error in a tile shows the group's error screen, not the framework default; a load test of 50 concurrent requests opens one Prisma pool.

#### 3.6 Wording and states (UX 6, 15) — S

- **Build:** remove bank wording from shared pages (take it from the organisation's profile); a test that fails if "ECL", "IFRS" or "bank" appears on shared routes for a non-bank organisation; a "You need an administrator for this" page; empty states with one action; skeletons for forecasts, reports and the ontology explorer.
- **Accept:** the wording test passes for both organisations; a viewer opening `/admin` sees the message.

---

### Phase 4. Production platform

#### 4.1 Database connections under control (backend findings 2, 3, 8) — M

- **Build:** one pooled accessor per store database behind a shared helper, replacing the 89 raw connects (start with `predict/store.py`, `tenancy.py`, `ai_budget.py`, `harness/rag/store.py`); connect timeouts everywhere; chat workers capped (a 429 with a clear message beyond the cap) and given only the asking organisation's connectors; never close shared pools on an unknown database name; a written budget per process; PgBouncer in the compose file and chart.
- **Accept:** a load test with 20 concurrent conversations, a dashboard load and an AI refresh stays under 60 server connections. A blackholed database times out in under 10 s.

#### 4.2 Schema under migration control (backend finding 4, P2) — L

- **Build:** Alembic trees for `platform_store` and `ecl_narrator`, generated from today's live schema as the baseline; move the 98 `CREATE TABLE` and 43 `ADD COLUMN` statements into revisions; module code no longer runs DDL; databases created by a migrate job, not at runtime; a startup check that refuses to serve on a stale schema (as the catalogue already does); the store gets its own connection settings.
- **Accept:** a fresh environment comes up with the migrate job alone; grep finds no DDL outside `alembic/`; downgrade of the latest revision works on a copy.

#### 4.3 AI gateway and job queue (P1, backend findings 7, 11) — L

- **Needs:** decision D-A.
- **Build:**
  1. An internal gateway that calls the model API directly, with a routing table (strong model for SQL and reasoning, fast model for classification and labels), per-organisation keys or workspaces, real token usage (including cache reads and writes) into `ai_usage`, a price table per model, prompt caching of the static system, schema and semantic blocks, timeouts and one retry.
  2. A Postgres-backed job queue with worker processes for refresh, reports, decks, training, explanations and ingestion; idempotent job rows; a Jobs screen in Admin.
  3. Model calls leave the request thread pool; the liveness check becomes async.
  4. The CLI proxy remains as a development provider behind the same interface.
- **Accept:** the AI usage screen shows real tokens and cost per feature; killing a worker mid-job resumes it; 40 concurrent slow model calls do not affect the liveness check.

#### 4.4 Observability (P-scorecard) — M

- **Build:** JSON logs with request, organisation and user ids; no question text or SQL at info level (hashes instead); OpenTelemetry traces from frontend through backend, gateway and database; metrics for latency, pool usage, AI spend, queue depth and job age; an error tracker; alerts on budget, queue age and 5xx rate. An Admin → AI usage screen (usage per feature against the limit) and the weekly-report run status.
- **Accept:** one trace id follows a chat question end to end; the dashboards show the four metric families; a forced error appears in the tracker with its request id.

#### 4.5 Storage, governance atomicity and deployment (P4, P5, backend findings 5, 9, 13) — M

- **Build:** model files, decks and documents in object storage (through MLflow artifacts for models), with the SHA-256 checked before loading and library versions stored alongside; training on the job queue; each governance decision and its audit row in one transaction with a status guard; `uv sync --locked` in the image; a Helm chart for the current services with secrets per service, ingress with TLS, resource limits and a backup job.
- **Accept:** a second backend server serves forecasts made by the first; a tampered model file is refused; two simultaneous approvals produce one decision and one audit row.

#### 4.6 Code health (backend findings 6, 12, 15, 16, 18) — M

- **Build:** re-raise budget and gate errors in graph nodes; catch all sqlglot errors in the guard, assert the deny-list names at import and cap the sqlglot major version; declare `asyncpg`, `statsmodels` and `Pillow`; drop the `openai` hard pin if the eval harness allows; lazy-load warehouse drivers; remove dead code (Kumo unless wanted, `retrieval/interactive` after 1.6 takes what it needs, `components/eclRiskPage/EclRiskView.tsx`, `GlobalSearch`, the old settings chrome); a typed settings module that generates `.env.example`; response models on the new routers; a type checker in CI.
- **Accept:** an unterminated string in SQL is refused as unsafe, not a 500; a budget refusal inside the agent reaches the user as the friendly message; the image is smaller; `.env.example` lists every variable the code reads.
- **Needs:** decision D-F for removals that touch upstream code.

---

### Phase 5. Ontology and actions

#### 5.1 Object types, links and object pages — L

- **Build:** promote module contract entities to `object_type`, `property` and `link_type` (links from the ERD files, foreign keys and semantic keys), per organisation and versioned like metrics. An object page for each instance (a field, a well, a customer, a loan): its properties, its metrics over time (from 1.2), its forecast, linked objects, related documents, tasks and comments. Every row in a table and every bar in a chart links to its object page. Chat answers link named objects.
- **Accept:** from the Fields dashboard, clicking "Zafran Field" opens its page with production, uptime, forecast, wells (linked) and the documents that mention it; the same engine renders a loan for the bank with no bank-specific code.

#### 5.2 Governed actions — L

- **Build:** action types declared per object type (comment, assign, create task, flag for review, set target, approve) with parameters, validation, who may submit, who approves, side effects (notification, task) and an append-only audit row that can be reverted. Agents get `propose` authority enforced in the gateway at run time: an agent's proposal is a pending action for a named person. `agent_task`, comments, triggers and forecast overrides carry `object_type` and `object_id`.
- **Accept:** the Sidekick proposes "flag well Layan 10 for review" with its evidence; a named person approves; the audit shows who, when and why; an agent attempt to approve is refused in code.

#### 5.3 Lineage and data health — M

- **Build:** per answer and per tile, store metric version → SQL hash → tables → data snapshot, and show it on hover and on the object page. Per table: freshness, completeness and row-delta checks run by the refresh worker, with a status shown on Data and stated in answers when a source is stale ("Production data for 31 Oct is incomplete").
- **Accept:** hovering a KPI shows its chain; delaying a table's load in a test makes its tiles and answers carry the stale notice.

#### 5.4 Scenarios — M

- **Build:** on a forecast, a what-if sandbox: change a driver or an assumption, see the forecast and its interval against the baseline, save the scenario with a name and owner, compare up to three. Scenarios never overwrite the approved forecast; promoting one goes through the normal approval.
- **Accept:** a "diesel price +10%" scenario on Site power shows the difference per month and reconciles with the driver explanation.

---

### Phase 6. Proactive and reach

#### 6.1 Feed and playbooks — L

- **Needs:** decision D-B; depends on 1.2, 1.5, 4.3.
- **Build:** a shared feed per organisation where scheduled playbooks post insights and threshold alerts, with comments, mentions, follow and "continue in chat". A playbook is a named procedure that may only use registered metrics, verified queries, document search and the whitelisted computations: it never writes new SQL. Each run is a job with a visible status and its evidence.
- **Accept:** a weekly "margin by division" playbook posts a checked insight to the feed; the call log shows no model-written SQL; a user forks it into a chat and asks a follow-up.

#### 6.2 Delivery where people work — M

- **Build:** email delivery for reports and playbook posts (with the honest "not sent" state replaced by real delivery and a log); a Slack and a Teams app that answer in a thread as the signed-in user, with the same permissions and the same checked labels; the existing MCP server documented and covered by tests.
- **Accept:** a scheduled report arrives by email with its file; a question in Slack returns the same answer and label as the app for that user, and nothing for a user without access.

---

## Part 4. How to run this with Opus

1. Give Opus this file and the report. Name one spec id.
2. Opus reads Part 2, then the spec, then the files named under "Where", and confirms the premise before editing.
3. Opus works on the phase branch, commits per step, and reports: what changed, the acceptance results, what is left, and anything in the spec that turned out to be wrong.
4. The owner reviews the running app and decides whether to push.

Specs inside a phase are ordered. Across phases, these can run in parallel without touching the same files: **0.1 + 0.2 + 0.6**, **1.1 + 3.3 + 3.4**, **4.1 + 3.6**.
