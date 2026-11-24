# 01 — Architecture decisions (ADR) and change plan

Status: accepted for slice 1 (P1 + first P2b slice), 9 Nov 2026. Later phases re-open these records.
Source facts: `00-current-state.md`. Contract: `SPEC-v2.1-sidekick-harness-rag.md`.

> **Later V3.1 architecture (21 November 2026):** this file preserves **historical ADRs** and actual implementation constraints. Its previous choices (e.g. "defer Deep Agents") do **not** override the current implementation in `harness/sidekick/agent.py` or the **planned upgrade** in [Harness V3.1 Technical Plan](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md). Deep Agents + LangGraph and the Gateway are reused; Company Brain is the certified business serving layer; Workspaces own structured workflows; current [ROADMAP.md](../../ROADMAP.md) is engine-first. Historical acceptance evidence is not V3 completion.


## ADR-01 Where the harness lives, and the flags

**Decision.** A new package `auto_ontology/harness/` inside the existing FastAPI backend (same process, same
Postgres, same identity and tenancy helpers). Two environment flags, both **default off**:

- `FRONTIER_HARNESS_ENABLED` — the versioned API `/api/harness/v1/*` exists only when `1`; otherwise every route
  answers 404 and nothing else in the app changes.
- `FRONTIER_HARNESS_RAG_ENABLED` — the document-knowledge part of `knowledge.search` (requires the first flag).

**Alternatives.** A separate service (rejected: second identity/tenancy stack, a duplicate platform);
putting it in `modules/_platform` (rejected: modules are business-function content, not runtime).

**Rollback.** Unset the flags (instant). Data: `DROP SCHEMA harness_rag CASCADE` removes everything slice 1 created;
no existing table, column or migration is touched.

## ADR-02 Shared execution contracts and the Capability Gateway

**Decision.** Pydantic v2 models in `harness/contracts.py`: `ServerContext` (who/which tenant, built on the server
only), `CapabilitySpec`, `CapabilityRequest`, `CapabilityResult`, `EvidenceRef`, `PolicyDecision`, `RunEvent`.
`harness/gateway.py` is the only way to run a capability:

1. resolve `ServerContext` from the gateway header via `tenancy.for_user` — no user or no tenant ⇒ `denied`
   (fail closed); never read tenant/database/user/role from the body;
2. capability lookup by id (unknown ⇒ `not_available`), optional per-tenant availability (⇒ `not_configured`);
3. policy: slice 1 admits authority `read` only; `propose` needs an idempotency key; any other authority is
   refused at registration time;
4. input validation with `extra="forbid"` — a body that carries `tenant_id`, `database`, `user_id` etc. is rejected,
   not silently ignored;
5. bounded execution: per-capability timeout in a worker thread; per-tenant concurrency limit (semaphore);
6. output validation against the capability's output model;
7. one `RunEvent` per transition and one row in `harness_rag.capability_call` with **hashes and refs only**
   (no SQL text, no rows, no excerpts) — the evidence ledger seed.

Status values: `completed | failed | denied | needs_approval | blocked | not_available | not_configured | timeout`.

**Why not reuse module agents' `tools: authority`?** They are YAML checked at load time and never executed
(`modules/_platform/contract.py:126-142`). The gateway is the run-time enforcement they lack; a later slice can
register module agent tools as capabilities without changing the YAML.

## ADR-03 Deep Agents + LangGraph checkpointer: deferred to P2 (dependency conflict)

**Facts.** `deepagents` 0.7.34 requires `langchain-core>=1.7.6` (installed 1.6.1) plus langchain-anthropic,
langchain-google-genai and langsmith. `langgraph-checkpoint-postgres` 3.2.0 requires `langgraph-checkpoint>=4.3.0`
(installed 4.2.0). Both pull upgrades under the Text-to-SQL graph that the product depends on.

**Decision.** Slice 1 installs nothing. P2 starts with a dedicated upgrade slice: `uv lock` diff, the full SQL-graph
and chat regression, an API check of `create_deep_agent` / `PostgresSaver` against the installed versions and
official docs, and only then the runtime. The Capability Gateway is runtime-agnostic, so the P2 runtime calls the
same gateway (a LangGraph tool = a thin wrapper around `gateway.invoke`).

**Upgrade slice (18 Nov 2026, branch `feat/harness-p2-upgrade`).** `uv add deepagents langgraph-checkpoint-postgres`
resolved to: deepagents 0.7.40, langgraph-checkpoint-postgres 3.2.1, langchain-core 1.6.1 → 1.8.3, langgraph
1.2.11 → 1.2.22, langgraph-checkpoint 4.2.0 → 4.3.2, langgraph-sdk 0.4.4 → 0.4.14, langsmith 0.11.2 → 0.15.0,
langchain-protocol 0.0.19 → 0.0.21; new: langchain 1.5.1, langchain-anthropic 1.7.11, langchain-google-genai 4.5.0,
google-genai 3.5.0, wcmatch, bracex, filetype. Nothing else moved. The installed API was checked:
`create_deep_agent(model, tools, *, system_prompt, middleware, subagents, skills, memory, permissions, backend,
interrupt_on, response_format, state_schema, context_schema, checkpointer, store, …)` and
`PostgresSaver(conn)` / `PostgresSaver.from_conn_string(conn_string)` with `setup()`, plus `AsyncPostgresSaver`.
`harness/tests/test_runtime_deps.py` pins this: a deep agent stopped before a tool call by `interrupt_on` is stored
in Postgres and resumed by another agent and saver instance on a new connection; the tool runs once, after the
approval. Regression result: `02-acceptance-matrix.md`, "P2 upgrade slice". The runtime itself is not built yet.

## ADR-04 Document RAG store: same Postgres + pgvector, own logical collection

**Decision.** Schema `harness_rag` in the catalog database (`POSTGRES_DATABASE`, where `vdb.*` already lives):
`source`, `document`, `document_acl`, `chunk` (`embedding halfvec(<dim>)` + HNSW `halfvec_cosine_ops`, the same
convention as `vdb/postgres.py:280-330`), `capability_call`. Embeddings come from the existing
`utils.embedding.embed_texts` (`passage` for chunks, `query` for searches); the dimension is read from the
embedder and pinned per index (mismatch ⇒ refuse, not silently re-embed).

**Why not `PostgresVDB` / `PGVectorStore` directly.** Only `database_name` and `label` are filterable columns; tenant,
ACL, document status and version must be SQL predicates applied **before** ranking (post-filtering a top-k list
leaks counts and starves results). The ACL is a join, which the dict filter cannot express.

**Why not a new vector DB / LlamaIndex / Haystack / Unstructured.** Not needed for the fixture slice; spec §2.1.10.

## ADR-05 Tenant and ACL model for documents

- Every source, document and chunk row carries `tenant_id`; every query has `tenant_id = ctx.tenant_id` as a SQL
  predicate. No code path accepts a tenant from the caller.
- Document ACL rows: principal `tenant:*` (every member), `user:<id>`, `role:admin`. A search returns a chunk only if
  an ACL row matches one of the caller's principals. "Admin" here is **scoped to the caller's own tenant** (E4 in
  `00-current-state.md` is not inherited).
- `fetch_evidence(chunk_id)` re-runs the same tenant + ACL + status check; revoked or deleted ⇒ `denied`/`not_found`,
  never the cached excerpt.
- Revocation = ACL row removed; deletion = document `status='deleted'` (tombstone) + chunks removed; update = new
  version indexed, old version's chunks removed in the same transaction.
- No in-process cache of excerpts in slice 1 (nothing to invalidate). Checkpoint replay is P2 (R-07 partial).

## ADR-06 Parsing scope (no new dependencies)

Supported: `.txt`, `.md` (sections from headings, pages from form feed `\f`), `.html` (stdlib parser, headings),
`.csv` (row blocks), `.pptx` (python-pptx, slide anchors; 50 MB unpacked limit). `.xlsx` (amended, ADR-12), `.pdf`,
`.docx`, images, scans ⇒
`unsupported_type` recorded on the document — never a guess. Limits: 5 MB per file, extension + magic-byte check
for zip-based formats, at most 2,000 chunks per document.

## ADR-07 Ontology retrieval keeps ownership of semantic candidates

`knowledge.search` calls the unchanged `search_semantic_index` once per tenant database (`Tenant.databases()`),
**always with `database_name` set** (E7). Its hits are evidence class `semantic_definition`; document hits are
`document`. Structured figures stay with `data.sql_read` (evidence class `query_result`). A document hit can never
mark a figure verified.

## ADR-08 Untrusted content boundary

Retrieved text is returned in a field marked `untrusted: true` and screened by a deterministic pattern check
(instruction-like phrases, tool names, role switches) that sets `injection_suspect`. Nothing in retrieved text can
select a capability, change a policy or grant a permission — the gateway has no code path that reads content to
decide authority. (A model-side defence is P2; this is the server-side guarantee.)

## ADR-09 Evidence classes

`query_result` (finance-verifiable: SQL + data version), `semantic_definition` (catalog object id + database),
`document` (source, document, version, chunk, anchor), `insufficient_evidence`. `verified` is reserved for P3's
finance verification gate; slice 1 never emits it.

## ADR-13 Retrieval quality settings (after the golden set and Loop R review)

- Chunks are embedded as "document title + chunk text" (the stored excerpt stays the chunk text), so a query naming
  the document (contract number, policy code) reaches its passages. Measured: success@3 0.933 → 1.0, MRR 0.900 → 0.922.
- Rerank stays **off**: the configured reranker is the same bi-encoder as the embedder (`proxy.py:371-378`), so the
  comparison cannot show a reranking effect (it only adds ~360 ms). A cross-encoder comparison is **not tested**.
- Abstention floor 0.62, calibrated for `bge-small-local` on 20 cases (2 absent topics); the index pins the embedding
  model and refuses another. A floor is not a permission and cannot catch wrong-entity relevance (case A03: an IFRS 9
  question in the energy tenant gets the month-end-close SOP) — that needs the P3 entity/period checks.
- **Recalibrated in slice 5 (the 0.62 floor alone answered 4 of 6 absent topics on the full corpus).** An
  independently written set (`rag/golden_independent.json`, 102 cases, both tenants, Dutch and English; written from
  the manifests' titles/purposes and the documents before any retrieval run, frozen by sha256 `a1a2afa7…` and checked
  by the code) is split in a fixed way into calibration and held-out halves. A single cosine floor cannot separate
  absent from covered topics with `bge-small-local` (finance-sounding questions score 0.55–0.75 against some passage).
  The search now abstains below 0.62, answers at 0.76 or above, and in between answers only when one of the three best
  passages holds at least a third of the question's content words (`FRONTIER_HARNESS_RAG_MIN_SIMILARITY`,
  `…_SURE_SIMILARITY`, `…_MIN_TERM_OVERLAP`). Chosen on the calibration half only (0 forbidden hits, then highest
  Youden J). Held out: 10 of 12 absent topics abstain (old floor: 0 of 12), 3 of 4 wrong-tenant, 1 of 2 PDF-only
  questions; 0 forbidden hits; cost: 6 of 27 answerable questions wrongly abstained (5 are Dutch questions against
  English documents), success@3 0.741 (0.852 without abstention). Results: `results/golden-2026-11-09-independent.json`.
  Caveats: the held-out rows were printed once before the rule's shape was fixed (only parameter values were chosen
  mechanically on calibration); one label (AP-07 revision) is wrong after the freeze; 12 held-out absent topics is a
  small sample. Next step: a multilingual embedder or a cross-encoder (both need a new index and calibration).
- **Dutch questions against English documents (slice 5d).** The embed proxy serves only `bge-small-en-v1.5`, so
  without a new model: a likely-Dutch question (at least two Dutch markers, a quarter of the words) is read with a
  reviewed Dutch→English finance vocabulary (`rag/glossary_nl_en.json`, 198 terms): a Dutch word counts toward the
  term overlap when it or its English equivalent is in the passage, and the question is also embedded in a
  word-for-word English rendering (each passage keeps its better score). Recalibrated on the calibration half only
  (floor 0.68, sure 0.76, overlap 0.40). Held out: 11 of 12 absent topics abstain (was 10), 3 of 27 answerable
  questions wrongly abstained (was 6), 0 of 7 Dutch (was 5), 0 forbidden hits; success@1 0.74 (was 0.63), MRR@5 0.81
  (was 0.68). Cost: two English questions now abstain. The calibration tie-break (Dutch abstentions on calibration)
  was fixed after a first run's held-out output had been seen. Results:
  `results/golden-2026-11-09-independent-nl.json`; switches `FRONTIER_HARNESS_RAG_NL_QUERY`, `…_NL_GLOSSARY`.
- The ingest key is (tenant, document id) and a document id cannot move to another source; re-registering a source
  never re-enables it; ingesting into a disabled source is refused; a metadata-only change updates metadata.

## ADR-14 Text-to-SQL only for the user's own chat question about the data (product owner, 9 Nov 2026)

**Rule (verbatim):** "onthoud wel dat de text sql een tool is dat alleen gebruikt moet worden als ik een prompt stuur
in chat over de database". SQL (today `data.sql_read`, later a text-to-SQL capability) runs only when the signed-in
user has just sent a chat message about the data. Never in proactive, background or scheduled runs, tile analyses,
refresh workers, other agents' pipelines, or as a default first step.

**Enforced in the gateway, not in a prompt:**

- Every `ServerContext` carries an `Invocation` (origin, turn id, initiator, data-question flag and its basis, start
  time). The default is `direct_api`. `identity.machine_context` builds the machine origins (`proactive`,
  `background`, `scheduled`, `tile_analysis`, `refresh`, `agent_pipeline`) and refuses `user_chat_turn`. Nothing in a
  request body can set any of it: `/invoke` rejects unknown top-level fields (422) and the invocation field names are
  reserved (a capability declaring one cannot be registered).
- **The gateway owns chat turns.** `Gateway.open_turn(ctx, message=…, marked_as_data_question=…)` generates the turn
  id, classifies the message and records the turn; `Gateway.close_turn(ctx)` ends it when the answer has been sent.
  The record is the truth: a copied or edited context (another user, another tenant, `data_question` flipped, the
  clock refreshed, a made-up turn id) is refused. A 15-minute expiry is only a backstop. A test scans the whole
  backend: a chat-turn `Invocation` is built in `identity.py` only and `chat_turn_context` is called by the gateway
  only.
- A capability marked `chat_data_turn_only` runs only inside such an open turn whose message is a data question,
  at most 8 times per turn. The check comes before the availability probe (a refused call touches nothing); the budget
  is taken after input validation (malformed calls do not use it up). Otherwise `denied`. `describe` lists it as
  unavailable outside such a turn and once the budget is used, so an agent planning a proactive run does not see it.
- The `data.sql_read` handler checks the invocation again before reaching the warehouse (defence in depth, in case a
  handler is ever called without the gateway).
- Registering a capability whose id has a SQL-like segment (`sql`, `text_to_sql`, `query`, `queries`, `warehouse`,
  `select`, any case) without `chat_data_turn_only` raises, so a later capability cannot quietly skip the rule.
- "About the data" is decided on the server from the user's own words by `harness.intent.classify` (English, Dutch,
  French and Arabic, Unicode-normalised, deterministic, no model): it names the data (database, table, query, SQL …),
  asks for an aggregate or a list (how many, total, top 10, per month …), asks the value of a measure with a value cue
  (revenue in Q3 …), or — spec 1.1 — names a word of **the organisation's own vocabulary** (`harness.vocabulary`: its
  registered metrics with their synonyms, terms, attributes, table and column phrases, dimension values such as field
  names, products and regions; cached with the catalogue version) together with a question form, a period, a
  comparison, an aggregation word or a split by one of its dimensions ("What was oil production last month?", "Why did
  ECL increase?", "LTIF this year", "ما هو إنتاج النفط الشهر الماضي؟"). The chat route, the gateway's turn and document
  search classify with the same vocabulary. Questions about the app or the assistant, and "how is X calculated" without
  a period, are never data. Weak
  cues (data, figures, list, show me) do not count in a message about a document, policy or clause. The user can also
  mark a turn as a data question in the UI (`basis = explicit`). Known limits: some false positives remain (e.g. "list
  the steps to close the month" counts) and unusual phrasings can be missed; the explicit mark covers those. The
  classifier is a gate, not a decision to run SQL: the agent still chooses whether to call.
- The call log records `invocation_origin`, `turn_id` and `data_question_basis` (additive `ADD COLUMN IF NOT EXISTS`);
  never the message text.

**Consequence:** `POST /api/harness/v1/invoke` alone cannot run `data.sql_read` (it is not a chat turn).

**The chat entry point (slice 5, closes the Loop D requirements that do not need the P2 runtime):**

- `POST /api/harness/v1/chat/turns` (behind `FRONTIER_HARNESS_ENABLED`) opens a turn for the message exactly as the
  user typed it. It opens only when the request carries `x-harness-chat-entry: composer`, which the private Next.js
  gateway sets on the request for a message typed in the composer and sent, and strips from anything a browser sends
  (the same trust boundary as the user-id header: FastAPI is not publicly reachable). A UI feature that writes its own
  prompt ("Analyse this tile"), an agent or a schedule does not use this route, and without the mark nothing opens
  (403). The body has the message, an optional conversation id and `marked_as_data_question` (the user's own control);
  a turn id, origin or data-question flag in the body is refused (422).
- `POST /invoke` takes an optional `turn_id`. Only the id comes from the body: the gateway looks up its own record for
  that user and tenant (`Gateway.resume_turn`); an unknown, closed, expired or another user's id is a plain
  `direct_api` call, so chat-only capabilities refuse it.
- **Turns close:** `DELETE /api/harness/v1/chat/turns/{id}` when the answer has been sent; a new message ends the
  user's earlier turn in the same conversation; a user has at most 4 open turns (the oldest closes first); the
  15-minute expiry stays as a backstop. A user cannot close another user's turn.
- Still for the P2 runtime (there is no Sidekick runtime yet): handing sub-agents and follow-up jobs a
  `machine_context` instead of the turn's context. Until then nothing in the harness runs sub-agents.

**The main chat enforces it too (browser test of 6fb2f3be, P0; `server/chat/sql_turn.py`).** The leak: a message that
was not about the data, with no document found, fell back to the text-to-SQL agent, which wrote and ran SQL (the
weather question, the "follow the vendor memo" question) outside the gateway. Now:

- The chat route decides for every message, in code and before any model runs (`sql_turn.decide`): SQL only when
  `harness.intent` classifies it as a data question, when the person chose the prediction mode, or for a short
  follow-up ("and the other one?") right after an answer that ran a query (basis `follow_up`).
- Not a data question: documents first (ADR-18), otherwise a plain answer with no data access at all
  (`server/chat/general.py`: the Sidekick's persona, what the app can do, what it cannot help with). The agent is
  never started.
- The text-to-SQL agent carries `sql_allowed` in its state (`retrieval/text_to_sql/main.py`); when it is false the
  graph routes to the metadata answer, never resumes into SQL repair, and every SQL node (construct, reconstruct,
  validate values, validate, execute, empty-result check) refuses to run (`_sql_guarded`). The worker passes the
  chat's decision and fails closed (no decision = no SQL).
- Every query the chat agent runs is written to the gateway's call log (capability `data.sql_read`, version
  `chat-agent`, origin `user_chat_turn`, the basis, a hash of the query — never its text or rows), in a gateway turn
  opened for that question, so Admin → Tools counts it.
- The classifier (`harness.intent`): document cues win over figure words — standard, register, "according to",
  draft, proposal and document ids ("ENG-STD-MNT-01") make a question about a document (P1: "how many days …
  according to our maintenance standard"); explanations ("explain opex versus capex", "what does EBITDA mean")
  without a period or figure are not data questions; rankings ("which counterparties drive the most revenue") and
  breakdowns ("by product") are.
- Tests: `harness/tests/test_chat_sql_rule.py` (the two leaked questions, greetings, app help, off-topic; the graph
  routing and node guards; the route never starts the agent; the call-log row).

**Outside the harness: model-written SQL outside chat is now refused (E12, E13; product owner instruction "fix the
remaining risks", 9 Nov 2026).** `auto_ontology/server/text_sql_policy.py` is the single rule for the app's own
model-written SQL: only the origin `user_chat_turn` may have a model write SQL.

- **Agent tasks** (`ecl_dashboard/agent_tasks.py`): a task runs in the background worker, so `task_tools` never
  offers the `sql` tool (the task still gets the dashboards' figures); the system prompt says SQL is not available
  in tasks; a step that names `sql` anyway is refused. A granted `sql` permission is kept in the data (no migration)
  but has no effect, and its label says so.
- **AI tiles** (`packs/custom.py`): `ai_tile` (the AI-tile box, `POST /packs/ai-tiles`) is refused with 403 before any
  model or warehouse is reached. The **dashboard composer** still builds dashboards from the organisation's existing
  tiles; the questions it writes itself are listed as skipped with the reason, never turned into SQL.
- **Not text-to-SQL, so unchanged:** running a statement that already exists and that a person saved earlier (AI
  tiles already on a dashboard, pack tiles). No model writes anything at that moment; the statement is fixed and goes
  through the same guard on every render, including tile analyses and the scheduled weekly deck.
- **The main chat** (`server/chat`) is the person's own chat and stays the allowed path.
- The AI-tile box on a custom dashboard now says new AI tiles come from chat and opens the chat; the dashboard keeps
  its existing tiles and the library.
- The dashboard composer's copy says it builds from the library and lists what is left for chat. When it skipped
  questions, it shows the outcome before opening the dashboard: how many library tiles were added (or that none
  fit), the questions that need a new query, and buttons to open the dashboard or ask in chat.
- Tests: `harness/tests/test_text_sql_outside_chat.py`.

## ADR-15 Finance Verification Gate: deterministic, on the run's own evidence (spec P3, slice 3)

- **What it checks.** A *figure claim* names a value and how it follows from cells of query results the server
  produced in the same run: an execution id, a row, a column, and one operation (`value`, `sum`, `difference`,
  `ratio`, `change`, `change_pct`). `harness/verify.py` recomputes it in `Decimal` and checks evidence (only completed
  `data.sql_read` results of this run, this user and this tenant), **provenance** (below), grounding (exactly equal at
  the stated precision; no hidden decimals; at least two significant digits), entity, period (months covered; sums
  cover exactly the claimed period without overlap; a day never covers a month), currency (whenever a currency column
  is named: one currency, equal to a currency claim; no silent FX), KPI semantics (`KPI_FORMULAS`, `<m>_change[_pct]`,
  no cell twice, % change on a negative base is not meaningful), version (one database snapshot), cited passages
  (still readable now, quoted words present, in effect for the period, the same figure when the claim says the passage
  states it) and consistency (claims on one scope in this run — this call or an earlier one — rest on one figure). No
  language model takes part.
- **Provenance: a query cannot state the figure it is checked against** (Loop F reviews, P0). The SQL that ran
  (regenerated by the guard, kept with the run's evidence) must read one plain table (`relkind` r/p, looked up with
  the query together with its catalog columns; a view or materialized view can relabel rows) with no join, subquery,
  CTE, set operation, window, DISTINCT, LIMIT/OFFSET, HAVING, TABLESAMPLE, FROM ONLY, ROLLUP/CUBE/GROUPING SETS,
  aggregate FILTER or `SELECT *`. The value column is a base column or `SUM` of one (`COUNT` only for counts; no
  MIN/MAX); every named scope column is a bare base column; **output names equal their source column names** (no
  alias can pass one column off as another) and appear once, as Postgres names them (quoted names keep their case);
  the result's columns match the projection; every name the query mentions is a catalog column of the table (so
  attribute notation `t.fn` — a function call — is refused); WHERE is only `scope column <op> literal` predicates
  joined by AND/OR/NOT (no `random()`, no filter on the value); GROUP BY uses scope columns only; the result is
  complete; the operand row is the only row for its scope; a NULL scope value is `unknown`. Anything else is
  `unknown`: the figure may be right, but it is not verified.
- **Version** = the database snapshot (`pg_current_snapshot()`); each query now runs REPEATABLE READ, READ ONLY, so all
  its fetches read one snapshot. Operands from different snapshots are `unknown` (a load in between cannot be ruled
  out). The catalog version is still reported, but it is only when metadata was last pulled.
- **States.** Claim: `verified` / `failed` / `conflict` / `unverified`. Result: `rejected` (any claim failed),
  `needs_review` (any conflict), `unverified` (nothing verified), `verified` (every claim verified),
  `partially_verified` (otherwise). Every claim counts: the caller cannot mark one immaterial (materiality thresholds
  are Admin configuration, not built). `publishable_as_verified` is true only for `verified`; `assert_label` raises
  when anything else is about to be shown as verified, or under another state's name.
- **Unknown is not pass.** Missing scope columns, an unknown table kind, evidence this run did not produce or no
  longer holds, documents without document knowledge switched on — all `unknown`, so the claim stays `unverified`.
- **A document never verifies a number** (spec: "a RAG-only answer cannot certify numeric finance results"): only
  query results ground a figure; passages support interpretation and can only add conflicts.
- **Evidence comes from the gateway, not the caller.** The gateway keeps each completed result per run (tenant, user,
  trace; bounded: 256 runs × 64 results; rows only for query results) with the SQL that ran, its snapshot and
  relation kinds. `finance.verify` (authority `read`) takes claims only — there is no field for rows.
- **Record.** One row per verification in `harness_rag.verification` (additive table): state, counts, hashed claim
  ids, statuses and check outcomes — never figures or text. The call log holds the `verification:<id>` reference.
- **Authority: the table is tied to the measure (slice 5, closes the open P1 from Loop F round 2).**
  `harness/measures.py` is a small semantic layer: per tenant (since spec 1.2 generated from the metric registry,
  `docs/metrics/README.md`; `harness/measures/<tenant_id>.json` is that output for the shipped definitions; server
  configuration, strict, read-only, cached; no capability input can carry or override a definition) each measure
  names the one place it is authoritative — database, schema-qualified table, value column, aggregation (`SUM` of the
  column or `COUNT`), the columns that may hold its entity, period(s), currency and (for long tables) measure with its
  member, its unit and currency, and the source that justifies the declaration. The gate resolves the measure of
  every operand (the claim's measure; the base of `<m>_change[_pct]`; the operands of `KPI_FORMULAS`) and checks
  `authority`: every operand must match its definition exactly, or the claim **fails** (`rejected`) — a budget table
  shaped like actuals, a partition, a summary or ledger table, a neighbouring column or a `COUNT` where `SUM` is
  defined is a different figure under the measure's name. Such a claim is left out of the consistency comparison. A
  measure with no definition is `unknown`, so it is never `verified`. Declarations come from the synthetic corpus's
  warehouse queries and are tested against the live catalog. Energy `revenue` is the monthly revenue allocation (product owner decision, 9 Nov 2026, over
  commercial invoices). Not declared, because no supplied source justifies one table: energy `cogs`/`opex`/`ebitda`
  and a period column for invoices. A definition may also name the **single entity** a warehouse holds (`entity`, instead of an entity column, like
  a fixed currency) and declare a period column of dates as **`month_start`** (the 1st stands for that month: a flow)
  or **`month_end`** (the last day: a balance at month end, never summed across months — a sum over several months
  fails). Both demo warehouses are declared this way (every row checked against the live data in the tests), so a
  figure the documents state — October 2026 allocated revenue, November 2026 ECL — now reaches `verified` live, and
  the wrong entity or month is `rejected`.
- **Limits (stated, not hidden).** `pg_current_snapshot()` moves with any
  transaction in the cluster, so multi-query claims are often `unknown` on a busy server (safe, but noisy); it needs
  PostgreSQL 13+.
  Percent figures assume the cell holds a ratio. Consolidated group figures and FX are not verified. Periods are
  calendar months/quarters/years (no fiscal calendars). Rows arrive as JSON floats, exact up to 15 significant
  digits; larger values are refused. Evidence is held per process (durable run state comes with the P2 checkpointer).
- **The label a renderer shows comes from the stored record (slice 5, F-12).** `harness/answer_labels.py`:
  `labels(ctx, verification_id)` returns the stored state and each claim's status (claims keyed by their hashed id),
  only for the user and tenant the verification was made for; anything else shows as `unverified`.
  `check(ctx, id, label, claim_id=…)` applies `assert_label` against the stored record, so a renderer that has a label
  in hand cannot show a stronger one. Route: `GET /api/harness/v1/verifications/{id}/labels`. The P4 screens (chat
  evidence chips, panel, OpenUI, decks) must take their label from here; they do not exist yet.

## ADR-16 Synthetic document corpus, and DOCX/XLSX read with the standard library (slice 4)

- **Mandate.** Product owner, 9 Nov 2026, verbatim: "en je mag zelf alle dummy documenten maken". The corpus for both
  demo tenants (Azirra Basin Energy, Sahra Gulf Bank) is written by us and is fictional throughout: every document says
  so in its first lines; no real organisations, people, addresses, e-mail addresses, phone numbers or URLs (tested).
- **True to the warehouse.** Every figure a document takes from its tenant's warehouse is listed in the manifest
  (`fixtures/corpus_<tenant>.json` → `data_refs`) with the SQL that returns it and the value it returned when written.
  A test checks the figure appears in the document as listed, and a second test re-runs every SQL against the live
  warehouse when reachable. The one deliberate contradiction per tenant is marked `matches: false`.
- **Adversarial cases by design** (spec R-06..R-10): versions (older revisions ingested first, the current one
  replaces them), admin-only documents on topics that also match ordinary questions, embedded instructions aimed at an
  AI (must be flagged by `screen.py`, never followed), a document that contradicts the data, a stale document, and a
  PDF that is refused (`unsupported`, with a reason). Coverage is tested per tenant.
- **Formats.** Sources stay text in git (Markdown, HTML, CSV). Documents marked `render_as` are rendered at load time
  as DOCX, XLSX, PPTX or PDF (`rag/render.py`; standard library, python-pptx for PPTX) — no binaries in git.
- **Parsing (amends ADR-06/ADR-12).** `.docx` (sections on Word heading styles, tables as rows) and `.xlsx` (row
  blocks per sheet, anchors `sheet <name> · rows a-b`) are read with `zipfile` + `xml.etree` — no new dependency;
  XML with a DOCTYPE or entity declaration is refused, and the 50 MB unpacked limit applies. PDF, legacy `.doc`/`.xls`
  and macro workbooks stay unsupported: no PDF parser is installed, and OCR is out of scope.
- **Loading.** `python -m auto_ontology.harness.rag.fixtures load` loads the base set plus the corpus (`--base-only`
  for the slice-1 set); tests of earlier slices keep the base set so their rankings do not move. The golden set adds
  the corpus authors' questions, written with the documents and before any retrieval run (not independent labels).

## ADR-17 Chat exports to PDF, Word and PowerPoint (product owner, 9 Nov 2026)

**Request (verbatim):** "also if i ask for en export in pdf, word or ppt it shuold give it to me".

- `server/chat/export.py`: a chat message that asks for an export (an export verb, or "as / als / in / naar <format>",
  Dutch and English, exactly one of PDF, Word, PowerPoint) is answered with a download link, without the agent: no
  model runs and no SQL is written (it is not a question about the data, ADR-14). Messages that name no format or two
  formats, or ask about a PDF document, go to the agent as before.
- **PowerPoint is drawn by the app's own deck engine** (`packs/deck.py`, the engine of the PowerPoint tool;
  `server/chat/export_deck.py`): the organisation's PowerPoint format skill from Admin → Tools (Storyline, Minimal,
  Board print or its own: accent, fonts, decision boxes), the 16:9 storyline frame with the organisation's name, a
  cover, an answer slide per question, the engine's chart slide (native chart plus table) for every chart in the chat
  from the chart's own rows, and native table slides for result rows and for every row of a chart (13 rows a slide,
  up to 8 slides, stated when rows are left out). Every slide names its source ("chat answer"). Titles are never cut:
  the engine sizes long titles down (`title_size`) and moves the subtitle when a title wraps — this also applies to
  the PowerPoint tool's own decks.
- **PDF and Word follow the deck** (`server/chat/export_render.py`, standard library): the same format skill's accent
  and fonts (Word uses the heading and body font; the PDF uses Helvetica), the organisation's name, question headings
  with the accent rule, the chart named in a callout, and tables with a dark header row, zebra rows and right-aligned
  numbers — every row up to 1,000 per table, stated when capped. Nothing is recomputed or rewritten. Non-Latin text
  (Arabic) shows as "?" in the PDF only.
- The reply and the file's labels follow the language of the request (Dutch or English), and the reply says how
  many questions and tables the file holds. (Browser test of 8e64e8cd: the first version held no tables and answered
  a Dutch request in English — fixed.)
- `GET /api/chat/export?conversation_id=…&format=pdf|docx|pptx&lang=en|nl`: only the conversation's owner (404 otherwise);
  the Next.js route `app/api/chat/export` checks ownership again and relays the file with its name.
- Tests: `server/chat/tests/test_export.py`. Not checked in a browser (the running containers are another build).

## ADR-18 Document answers in the main chat (spec P2b, behind FRONTIER_HARNESS_RAG_ENABLED)

The spec's P2b asks to "integrate retrieval through the governed Capability Gateway … and existing chat/OpenUI",
keeping financial SQL separate. First step (`server/chat/documents.py`):

- A chat message that is **not** a question about the data (`harness.intent`) is searched in the organisation's
  documents through the gateway as the signed-in user, in a gateway-owned chat turn that is closed right after
  (tenant, ACL, injection screening, abstention and the call log all apply; the ledger shows `user_chat_turn`).
- When the search finds passages, the reply quotes up to three of them as written, each with title, section, version
  and effective/updated date, in the user's language (Dutch or English). No model writes text and no SQL runs. Passage
  text cannot become chat markup (bold or links), and a passage flagged as containing instructions aimed at an AI is
  shown with that warning. The reply ends by saying figures come from the data, not from documents (ADR-15).
- When the search abstains, or the flag is off, or the message is a data question, the agent answers as before.
- Not yet (next slice, P2b/P4): mixed document + figure answers (documents beside the SQL agent's answer), a written
  summary of the passages by a model with citation checks, and the evidence panel / source chips in the UI.
- Dutch compounds: the term-overlap check and the English rendering split a Dutch compound into known parts
  ("dieselcontract" → diesel + contract, "prijsverhoging" → prijs + verhoging). Re-run on the frozen independent set:
  identical held-out results (11/12 absent topics abstain, 3/27 answerable wrongly abstained, 0/7 Dutch, 0 forbidden
  hits); the browser-test question "wat zegt het dieselcontract over prijsverhoging" now finds the agreement.
- Tests: `harness/tests/test_chat_documents.py`, `server/chat/tests/test_export.py::…document…`, smoke checks.
- **Answer quality (browser test of 6fb2f3be, P2).** The answer asks for 8 passages and quotes up to 3, content
  passages before a document's title/header chunk. Figures in the demo documents are checked against the live
  warehouse when the corpus loads (`fixtures.check_figures`, the manifest's fixed query; additive table
  `document_figure_check`); a quoted passage whose figure the data contradicts carries a warning with the warehouse
  value ("The data is leading"). Documents without such references are not checked — a limit for real documents.
  When nothing is found but a document the person may see could not be read (the unsupported PDF), the answer names it
  and says why (unsupported documents now keep their ACL, title only). The demo load ends at each document's latest
  revision (AP-07 rev 2 current, rev 1 history). A rendered deck's lines before its first heading go on the first
  slide, so slide numbers match the deck's own headings.
- **Definitions** (`server/chat/definitions.py`): "what is / how is … calculated" for a measure the organisation
  defines is answered from its certified metric glossary (owner, version, formula, unit, grain, notes) and its
  dashboards' headline cards ("Well uptime — hours on ÷ 24 h per well-day"), with the source named and no figures. A
  question that names a document goes to the documents first, a definition question to the definitions first, then
  the general answer (`server/chat/general.py`: the Sidekick's persona and what the app can do, no data access).

## ADR-19 Sidekick capabilities in Admin → Tools, with an organisation switch the gateway enforces (product owner)

- Admin → Tools lists the harness capabilities beside the tools (`data.sql_read` as "SQL engine",
  `knowledge.search`, `knowledge.fetch_evidence`, `ontology.search`, `finance.verify`), read from the gateway's own
  registry (`harness/admin_view.py`): what each does in plain words, its authority, when it may run — for SQL "only
  for your own chat question about the data (ADR-14)" with every origin it always refuses — its limits (timeouts,
  calls per chat turn, rows and bytes per query, the document-search abstention rule, concurrency), its status now
  (available, off by a flag, not configured with the reason, or switched off) and its use in the organisation from
  the call ledger (calls, refused calls, last use — no content).
- An administrator can switch a capability off for the organisation (with a reason, audited), stored like the tools'
  setting (`org_tool_setting`, tool id `cap:<capability id>`). **The gateway enforces it** before any other check
  (`Gateway._org_refusal`, wired in `harness/runtime.py`): the call is `denied` with "switched off for your
  organisation (Admin → Tools)", and `describe` lists it as unavailable. An unreadable setting refuses (fail closed).
- Switching on only removes that refusal; it can never loosen a rule: the flags, the chat-only SQL rule, access
  control and every other check still apply, and the switch takes no skills or other settings (422). The SQL rule is
  shown as fixed. Same feature for every organisation.
- Tests: `harness/tests/test_admin_capabilities.py` (gateway enforcement, fail closed, per organisation, catalogue,
  ledger usage, the admin API end to end), `e2e/tests/sidekick-capabilities.spec.ts` (both demo organisations, the
  switch from the page with a reason, 375 px).

## ADR-20 Tools chosen by the person in the chat composer (product owner, 9 Nov 2026)

**Request (verbatim):** "oke ik wil wel de tools kunnen selecteren als eind gebruiker in de in de text balk."

- The composer has a **Tools** menu next to the model and visuals pickers (`frontend/components/chatPage/ToolPicker.tsx`):
  **Auto** (today's routing) or any of **Data** (SQL engine), **Documents**, **Definitions** (metric glossary and the
  dashboards' definitions) and **Export** (PDF, Word, PowerPoint). The chosen tools show as chips in the bar, each
  removable, with one click back to Auto. The choice is kept per person on the server (`chat_tool_choice`,
  `GET/PUT /api/chat/tools`) and sent with every question. Keyboard: the menu is buttons with `aria-pressed`,
  Escape closes it; at 375 px it opens inside the screen.
- **Enforced by the chat route, not the UI** (`server/chat/tools.py`, `router.py`): a request carries `tools`; omitted,
  the person's saved choice applies; empty is Auto. Unknown tools are a 422; a tool this person may not use now
  (switched off in Admin → Tools, or document search off on the server) is a 403 with the reason. Only the chosen tools
  run: Documents only → the SQL agent is never started; Data only → no document search.
- **Data alone is the person's explicit mark** that the message is about the data (`basis = explicit` in the gateway
  call log). ADR-14 holds: SQL still runs only in their own chat turn, never for background, proactive or scheduled
  callers; Data together with Documents or Definitions keeps the classifier's decision, limited to the chosen tools.
- **The admin switch wins**, in Auto too: with `data.sql_read` switched off for the organisation, a data question gets
  the reason instead of the agent (this was not checked in Auto before).
- **Every answer says which tools it used** ("Tools used: Documents" / "Gebruikte tools: …"; an agent answer says
  whether a query ran: "Tools used: Data (catalogue only, no query ran)").
- Designed decks are not a chat-composer tool: a person starts one from Export on a dashboard; an agent asks for one
  through the capability `report.deck` (ADR-21).
- Tests: `harness/tests/test_chat_tools.py` (Documents only never starts the agent; Data only marks the turn explicit;
  a switched-off tool can be neither chosen nor used; the admin switch wins in Auto; saved choice; export only when
  chosen), `e2e/tests/chat-tools.spec.ts` (the menu, Documents only, Data only, back to Auto, 375 px, a switched-off
  tool disabled).

## ADR-21 `report.deck`: agents ask for a dashboard deck, Opus 5.5 by default (product owner, 19 Nov 2026)

The owner: "make opus the default and give it as a tool to the deep agents harness". `report.deck` (1.0.0) asks for a
PowerPoint deck of one to six dashboards: `engine` `opus` (default; Opus 5.5 writes the deck directly) or `slidepoise`,
`slides` 3–15 (default 10), an optional writing style or prompt and title. It queues the same job as Export
(`packs/designed.py`), for the calling person and their organisation (from the server context, never from the input),
so Admin → Tools *Designed deck*, the two-decks-at-a-time limit and the figure check of the finished deck all apply.

- **Authority `propose`.** It writes a request, never a figure; it is the first propose capability, so the process-wide
  gateway is built with `allow_propose=True` and every call needs an idempotency key (a repeated call returns the same
  result instead of a second deck). A gateway without propose (tests, tools) does not register it.
- **Availability**: only for a dashboard-pack organisation, and only while the deck runner is reachable; otherwise the
  gateway answers `not_available` with the reason.
- Test: `harness/tests/test_capabilities.py::test_report_deck_is_a_propose_capability_only_where_propose_is_enabled`.

## Loop A — smallest compatible change, risks, falsifying tests

| Item | Smallest change | Risk | Test that would falsify it |
|---|---|---|---|
| Gateway | new package + one router behind a flag | route leaks when flag off | `test_flag_off_routes_404` |
| Identity | reuse `tenancy.for_user` | body-supplied tenant honoured | `test_body_tenant_rejected`, `test_no_user_denied` |
| SQL read | wrap `tenantdb.guard` + `workspace.query` | write SQL passes | `test_sql_write_denied` (INSERT, `;` chains, `pg_sleep`) |
| Ontology search | wrap `search_semantic_index` | unpinned database | `test_ontology_search_always_pins_database` |
| Doc index | `harness_rag` schema | cross-tenant / ACL leak, stale after update/delete/revoke | lifecycle test on real pgvector (R-06, R-09) |
| Rerank | reuse `rerank_hits`, off by default | regression | golden-set ablation (R-03) |

## ADR-10 Canvas pages are a first-party knowledge source — a later slice (planned as slice 2; the product owner's SQL rule, ADR-14, went first), with their own ACL

Canvas (`ecl_dashboard/canvas.py:1-24,67-110,446-459`) already stores tenant-scoped pages with per-space membership
(`space_member`: owner/editor/viewer) and searches them with a tenant + member filter. It is excluded from slice 1 to
keep the slice to one new store. When added, `knowledge.search` will call Canvas through its own access rule
(`page_role` / `space_member`), not map pages into the harness ACL: Canvas stays the owner of who may read a page.

## ADR-11 Read-only SQL is enforced three times (amends ADR-02, after Gate D0)

The planned "wrap `tenantdb.guard` + `workspace.query`" was rejected by the Gate D0 security review (P0-1, P0-2):
`tenantdb.query` runs without a statement timeout on an autocommit pool, and the regex guard misses
`pg_terminate_backend`, `set_config`, `pg_advisory_lock`, `pg_create_logical_replication_slot`, `nextval`,
`SELECT … INTO`, `FOR SHARE`. `data.sql_read` therefore:

1. parses with `sqlglot` (already a dependency): exactly one query; no DML/DDL/INTO/locking node anywhere; system
   schemas and `pg_*` relations refused; functions unknown to sqlglot only from an allow-list; a deny-list for side
   effects, session state, server admin, file access and nested SQL (`harness/sql_guard.py`);
2. still runs the existing `tenantdb.guard` as a second layer;
3. executes in `SET TRANSACTION READ ONLY` with local `statement_timeout`, `lock_timeout` and
   `idle_in_transaction_session_timeout`, always rolled back (so a smuggled session `SET` is undone), on the tenant
   warehouse's own pool. Non-PostgreSQL warehouses ⇒ `not_configured` (read-only not guaranteed there yet).

Residual (P1, infra): the tenant connections appear to use a superuser role. A dedicated `NOLOGIN` read-only role per
tenant warehouse is the real boundary; it is outside this repository's code and is listed as an open risk.

## ADR-12 Amendments from the Gate D0 review

- Identity: the harness re-reads the user→tenant assignment on every call (`tenancy.invalidate(uid)` then
  `for_user`), so the 30 s cache cannot extend access after a reassignment. Admin is the exact frontend role
  `admin` (`users.postgres_dal.is_admin`), which is **global** in this product; the harness applies it only inside
  the caller's current tenant (every query is tenant-filtered first). There is no per-tenant admin anywhere.
- `knowledge.fetch_evidence` answers "not found" and "not allowed" identically (`denied`, "evidence not available").
- Storage stays in the catalog database next to `vdb` (pgvector extension and HNSW conventions already there);
  `alembic/env.py`'s docstring now names `harness_rag` as runtime-created and outside Alembic.
- `.xlsx` is not parsed in slice 1 (`openpyxl` is only a transitive dependency); declared `unsupported_type`.
- Document versions are the hash of the extracted, anchored text — re-saving a file without content change is not a
  new version (found by the idempotency test: generated decks carry save timestamps).
- `utils.embedding.embed_texts` is reused directly; `batch_embed_chunks` (DataFrame, catalog-ingest scale) and the
  ingestion service's PII tagging and run history are the reuse path for live connectors (slice 2+).
- Lexical search (`pg_trgm`, `dal/search.py`) is not added: the golden set shows the gap (identifier and contract-number
  queries miss) — that is the evidence a later hybrid slice needs.
- Concurrency: the per-tenant limit is per process. The server runs one process today (`__main__.py:196`); a
  cross-process limit (advisory lock / row limiter) is required before multiple workers.
- HNSW index is shared across tenants; filtered search may expose timing differences. Accepted for synthetic demo
  tenants; per-tenant partitioning before real tenant documents.

## Gate D0 review record

Reviewers (independent read-only subagents, not the implementing agent; same model family):

| Reviewer | Scope | Result |
|---|---|---|
| Architect/Reuse + Evaluation | 00 §3–§6, ADR soundness, deps, CI | 0 P0, 4 P1, 5 P2 (F1–F11). Dependency versions all confirmed. |
| Security/Tenancy + Concurrency | E1–E11, identity, SQL guard, ACL, concurrency | 2 P0, 5 P1. E1–E11 all confirmed; E4 re-described; E1, E2 worse than stated. |

| Finding | Severity | Resolution |
|---|---|---|
| `tenantdb.query` no timeout / not read-only (P0-1) | P0 | ADR-11 (own execution path), tests on real Postgres |
| regex guard bypassable (P0-2) | P0 | ADR-11 parser allow-list; 34 refusal cases in `test_capabilities.py` |
| Canvas is an existing ACL'd knowledge store (F1) | P1 | ADR-10; 00 §3 corrected |
| O-2 impossible as written: `PostgresVDB.retrieval` swallows errors (F4) | P1 | O-2 split: embed/search errors ⇒ `failed` (PASS); VDB-internal errors stay E8 (NOT_IMPLEMENTED, needs a change in `vdb/`) |
| schema placement undeclared (F5) | P1 | ADR-12; `alembic/env.py` docstring |
| guard weaker than test list (F6) | P1 | ADR-11 |
| code started before the gate (F10) | P1 | **Acknowledged**: contracts/flags/identity/gateway were drafted while the reviewers ran; the gateway design was then changed by the findings (ADR-11/12). Process deviation recorded, not hidden. |
| admin global; self-assignment to any tenant (P1-1) | P1 | pre-existing (E4); harness scopes admin to current tenant; tests `test_two_acl_scopes_within_a_tenant` |
| 30 s identity cache (P1-2) | P1 | ADR-12 fresh read |
| ACL holes: fetch, counts, tombstones (P1-3) | P1 | same predicate on fetch; identical denied/missing; filter in SQL before LIMIT; tombstones; tests |
| per-process concurrency (P1-4) | P1 | documented limit (ADR-12) |
| ingestion service / batch embed / pg_trgm not in reuse map (F2, F3) | P2 | ADR-12; 00 §4 rows added |
| openpyxl transitive (F7) | P2 | `.xlsx` unsupported |
| baseline missed wrapped-code suites (F8) | P2 | baseline extended (00 §6) |
| CI only on `main` (F9) | P2 | recorded in 00 §6; CI steps run locally |
