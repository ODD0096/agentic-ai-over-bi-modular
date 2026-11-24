# 00 — Current state, reuse map and baseline (Gate D0)

Branch `feat/harness-sidekick-rag-d0`, cut from `ecl-dashboard` at `2f74936e` on 9 Nov 2026.
Unrelated working-tree change at start: only `docs/harness/` (the spec, untracked). Nothing else was modified.

How this was produced: two read-only discovery agents (chat/worker/tasks/memory/MLflow/MCP; modules/frontend/deps/CI)
plus direct reading by the implementing agent. Every claim below carries a file:line reference and was either
traced in code or run. Claims marked *(spot-checked)* were re-read by the implementing agent after the agent report.
The Gate D0 review result is in section 9.

> **Historical baseline (9 November 2026).** This is the **Gate D0 source audit for the original Harness/RAG slices**, not a current V3.1 deployment assessment. The [planned Harness V3.1 upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) retains Deep Agents, LangGraph and Gateway, and adds mode routing, scoped Company Brain business truth, module rights, flexible human UI and durable jobs/artifacts. See the [current finance-first roadmap](../../ROADMAP.md). Reinspect actual source and execute tests before marking target capabilities live.


## 1. What runs where

| Part | Where | Note |
|---|---|---|
| API | `auto_ontology/server/__main__.py` `create_app()`; routers under `/api` | FastAPI, behind the private Next.js gateway |
| Identity | `auto_ontology/server/identity.py:20` — header `x-auto-ontology-user-id` | **not authenticated in FastAPI**; relies on the backend being private (`docker-compose.yml:47` binds 127.0.0.1:3001) |
| Tenancy | `auto_ontology/server/tenancy.py:258` `for_user`, `:294` `require`, `:311` `tenant_database` | user → exactly one tenant (`platform_store.user_tenant`), fail closed (403), denials recorded (`:281`) |
| Tenant data | per-tenant warehouse DB (`Tenant.catalog_database` + `source_databases`) | read via `packs/tenantdb.py:62` `query` → connector registry |
| App data | shared DBs with a `tenant_id` column (`workspace.py:134`) | several tables lack it — see §7 |
| Roles | `admin` / `viewer` only (`frontend/auth/auth-access.ts`), enforced in Next route handlers | Python trusts `x-ecl-admin`; `tenancy._is_admin` (`tenancy.py:370`) is a substring match and **global across tenants** |
| Stack | Docker on Colima: `auto-ontology`, `auto-ontology-frontend`, `auto-ontology-ingestion-service`, `postgres` (pgvector/pg17), `mlflow` (frontier-mlflow:3.18.0) | all up and healthy during D0 |
| Product AI | host proxy `~/tools/claude-cli-proxy/proxy.py` on :8787 | chat → Claude CLI; `/v1/embeddings` and `/v1/ranking` → local fastembed `BAAI/bge-small-en-v1.5` |

## 2. Traced flows

**Chat (EXISTS).** `POST /api/chat/completions` (`server/chat/router.py:535`) → 409 without a semantic layer (`:566`)
→ `tenancy.tenant_database` (`:573`, 403 for another tenant's DB) → slot `user:conversation`, one live stream per pair
(`_try_claim_slot` `:252`) → `WarmPool` (`server/chat/worker.py:358-433`: one prewarmed `spawn` subprocess; cold start
when none; **no global or per-tenant cap**) → connectors narrowed to the tenant (`worker.py:177-185`) → Text-to-SQL graph
→ events `step` / `sql` / `result` / `error` (`retrieval/text_to_sql/main.py:471,502,519,542,546`) + `charts`
(`router.py:381`) + `: ping` / `[DONE]` (`:529-532`) → `_pump` thread persists the result (`router.py:384`,
`conversation_dal.py`; ownership by `user_id` only, no tenant column). Cancel: `/chat/cancel` → SIGTERM then SIGKILL
(`worker.py:347-355,418`); a disconnect only clears `client_alive` and the run continues.

**Text-to-SQL graph (EXISTS).** `StateGraph(AgentState)` (`text_to_sql_graph.py:432`), nodes `:447-463` (+ Kumo
`:485-513`), `graph.compile()` **without a checkpointer** (`main.py:63`), `recursion_limit: 45` (`main.py:462`),
bounded reconstruction → `unconstructable` (`text_to_sql_graph.py:85-120`), full-pipeline restart when no SQL
(`main.py:297,528-537`). **Read-only is not enforced on this path**: `sql_execution.py:172` →
`chat_sql.execute_chat_sql` → `connector.execute` with only a statement timeout (`connectors/postgres.py:90-121`)
*(spot-checked `chat_sql.py:59-86`)*. Protection = database grants (not verified). Regex guards exist elsewhere:
`db_probe/executor.py:54` and `packs/tenantdb.py:54` `guard()` (keyword deny-list + single SELECT/WITH).

**Agent tasks (EXISTS).** `ecl_dashboard/agent_tasks.py`: tables with `tenant_id` (`:81-146`); one global worker
thread under an advisory lock, **serial across all tenants** (`:691-712`); tools gated by the person's settings
(`personal.py:324`); SQL via `run_sql` → `tenantdb.guard` + `workspace.query`, ≤500 rows (`:182-189`); email = draft
only (`:478`); `in_review → done` via `/approve`, creator/assignee/admin may approve — **no separation of duties**
(`:753-759,962-971`). Read-only plugin search (`:235-270`) calls Microsoft Graph / Gmail live with the person's
own delegated OAuth token (`plugins.py`).

**Automation (EXISTS).** scheduler every 30 s under an advisory lock (`automation.py:22,57`); approvers default to the
owner (`:526`); atomic decision `UPDATE … WHERE status='awaiting_approval'` → 409 on a second decision
(`:1143-1166`); append-only audit enforced by a trigger (`:177-195`). **No idempotency-key mechanism exists anywhere
in the server** (grep).

**Memory (PARTIAL).** `personal.py`: `memory_personal` per user; **`memory_business` has no `tenant_id`**
(`:240-254`) and `_active` reads every organisation's business memories into every prompt (`:333-338`)
*(spot-checked)*. Learned memories are proposals; business memories need an admin.

**OpenUI (EXISTS).** server validator bans `Mutation`, `Action`, `@Set` (`ecl_dashboard/openui.py:13,109`); frontend
`@openuidev/lang-core` + `react-lang` pinned **0.3.0** (`frontend/package.json:27-28`, installed 0.3.0). No "0.5"
comment exists in code.

**OIU (EXISTS, gaps).** iframe `sandbox="allow-scripts"` (opaque origin), CSP `default-src 'none'; script-src
'unsafe-inline' https://cdn.jsdelivr.net …` (`frontend/components/chatPage/oiu/frame.ts:51`), chart.js/d3 from
jsDelivr pinned by version, **no SRI** (`frame.ts:35-41`); host checks `e.source` (`ChartView.tsx:31`). Server:
`oiu_widget` keyed by `message_id` only — **no user/tenant column; any caller can read or overwrite a widget**
(`ecl_dashboard/oiu.py:378-438`) *(spot-checked)*; path is in `tenancy.SHARED_PATHS` (`tenancy.py:332`).

**ResultChart (EXISTS).** `frontend/components/ResultChart/` — agent-authored `ChartSpec` as SVG.

**Evaluations (EXISTS).** Tenant answer tests with SQL ground truth (`ecl_dashboard/tests_api.py`, per tenant
`:243-248`); skill evals = code checks + LLM judge (`skill_evals.py:144-171`); module evals `figure` (independent
`expected_sql`) and `analysis` (grounding + judge) (`modules/_platform/evals/run.py:41-86`); user rubric ratings
(`RateAnswer.tsx`, `UserCriteria.tsx`). **CI does not run `modules/` tests** (`.github/workflows/ci-python.yml:12-21,173`);
no e2e in CI.

**Modules (EXISTS, no capabilities).** `modules/_platform/contract.py` validates `module.yaml`, data contract, bindings,
dashboards, agents (`tools: [{name, authority: read|propose}]`, `:126-142`). Authority is **checked at load time
only and never enforced at run time**; no capability id/version/input schema/timeout exists. Registry
`registry.py:27-55`. Provider stack B (`modules/_platform/providers/`) has no explicit timeout/retry and is used only
by evals.

**Predictive / MLflow (EXISTS).** `server/predict/tracking.py`: one MLflow workspace per tenant (`:42,55,70`),
predictive training runs and registry only; `deploy/mlflow/start.py:24-34` `--enable-workspaces`, Postgres backend;
governance SoD rules but default `approval_mode="admin"` (`predict/governance.py:79-83`); pipeline never auto-promotes.

**Telemetry (PARTIAL).** Kumo emits one redacted log line per prediction (`retrieval/kumo/telemetry.py:95-129`).
**No GenAI tracing, no OpenTelemetry import, no checkpointer** in `auto_ontology/`, `modules/`, `mcp/` (grep).
OpenTelemetry 1.45.2 is installed only transitively.

**MCP (EXISTS).** `mcp/` separate project, FastMCP **3.4.7** (`mcp/pyproject.toml:20`), `FastMCP.from_openapi`
(`server.py:196`), tools `search_terms, get_term, get_term_columns, get_term_sql_attributes, get_sql_attribute,
describe_table, check_answerable, ask_question, check_readiness`; read-only by **allow-list** (`tools.py:147-161`),
caller token forwarded to the Next gateway.

## 3. Semantic RAG vs enterprise document RAG — verdict

| Piece | What it really does | Verdict |
|---|---|---|
| `vdb/postgres.py` `PostgresVDB` | langchain-postgres `PGVectorStore`; tables `vdb.data_objects_layer`, `vdb.semantic_layer`; promoted columns `database_name`, `label` only; column `halfvec(2048)` + HNSW (`:280-330`); **`retrieval` swallows errors and returns `[]`** (`:555-557`) | EXISTS — catalog objects only |
| `utils/embedding.py` | OpenAI-compatible `/embeddings`, asymmetric `query`/`passage` (`:1-18`); live model `bge-small-local` via :8787 returns 2048 floats of which 384 non-zero (measured) | EXISTS, reusable |
| `utils/rerank.py` | `rerank_hits` against `/ranking` or `/rerank` | EXISTS; **the live :8787 "ranking" is cosine of the same bi-encoder** (`proxy.py:371-378`), not a cross-encoder |
| `utils/retriever.py` | embed query + k-NN on one `PostgresVDB`, singletons for data and semantic layers | EXISTS |
| `retrieval/data_access/semantic_search.py` `search_semantic_index` | per-label k-NN with `label`/`database_name`/`schema_name` filter (`:303-348`); **`database_name=None` ⇒ no tenant filter: searches every tenant's index** | EXISTS; callers must pin the database |
| `retrieval/kumo/rag.py` | few-shot retrieval of verified PQL examples (label `PqlAnalysis`) | EXISTS, PQL only |
| `interactive/kb_coverage.py`, `grounding.py`, `evidence.py`, Text-to-SQL `candidates_retrieval.py`, `information_tools.py` | domain grounding over catalog candidates and SQL evidence | EXISTS, not document retrieval |
| Live index content (measured) | `semantic_layer`: ColumnAttribute/Term/SqlAttribute rows for 7 databases; `data_objects_layer`: 50–357 rows per database | catalog metadata only |
| Document sources, parsing, chunking, document index, citations with page/section, revocation, tombstones | none in `auto_ontology/`, `modules/`, `mcp/` (grep for sharepoint/pdf/docx/chunk/knowledge/document tables) | **MISSING** |
| Canvas pages (found by the Gate D0 reviewer) | `ecl_dashboard/canvas.py:1-24,67-110`: tenant-scoped pages with per-space members (owner/editor/viewer); plain text kept "for search, the agent"; `ILIKE` search filtered by tenant + membership (`:446-459`) | EXISTS — a first-party, access-controlled text store; not a document index (no chunks, no embeddings, no citations) |
| Catalog ingestion service | `ingestion_service/` (own container): chunked batch embedding (`utils/embedding.py:263,347`), PII detection, run history | EXISTS — catalog metadata, reusable patterns for live connectors |
| Lexical search | `dal/search.py`: `pg_trgm` GIN substring search over catalog objects | EXISTS — catalog only |
| SharePoint | `ecl_dashboard/plugins.py` OAuth per person + `agent_tasks.search_plugin` → live Graph `/search/query`, snippets only, no index, no citation anchors | PARTIAL live search; **NOT_CONFIGURED** here (no app registration / tokens; not exercised) |
| Parsers installed | `python-pptx` 1.0.2, `openpyxl` 3.1.5; **no** pypdf, pdfplumber, python-docx, unstructured, docling, tika, llama-index, haystack | PDF/DOCX parsing MISSING |

**Verdict** (corrected after Gate D0: Canvas). The repository has a working *semantic catalog retrieval* foundation (pgvector, embeddings, a reranker
client, filtered per-label search, PQL few-shot). Canvas pages are an access-controlled first-party text store with substring search. It has **no enterprise document RAG**: no document source registry,
no ingestion, no chunk store, no document ACL, no citations to page/section/version, no revocation. A
`search_knowledge` capability can reuse the embedding client, the reranker client, the halfvec/HNSW convention and
`search_semantic_index` (tenant-pinned); document ingestion + index is genuinely missing and must be added — on safe
fixtures only, with live SharePoint reported NOT_CONFIGURED.

## 4. Conflict & Reuse Matrix

| Spec element | Existing code | Decision | Conflict / risk |
|---|---|---|---|
| Sidekick UI | `ChatView`, `ThinkingMessage`, `OpenUIAnswer`, `TaskDetail` | extend (P4); no new shell | none yet — no UI in slice 1 |
| Harness runtime (Deep Agents + LangGraph) | LangGraph 1.2.11 used by Text-to-SQL and entity coverage; no checkpointer; no deepagents | **defer to P2** | `deepagents` 0.7.34 needs `langchain-core>=1.7.6` (installed 1.6.1); `langgraph-checkpoint-postgres` 3.2.0 needs `langgraph-checkpoint>=4.3.0` (installed 4.2.0) — both force upgrades under the SQL graph |
| Capability gateway / contracts | none; module agents declare `read`/`propose` but nothing enforces it | **new** `auto_ontology/harness/` (adapter, no change to modules) | must not broaden authority; slice 1 allows `read` only |
| Read-only SQL capability | `agent_tasks.run_sql` → `tenantdb.guard` + `workspace.query` | **wrap** (same guard, same row cap) | guard is regex; parser-based guard is a P1 hardening item |
| Ontology/semantic search | `search_semantic_index` | **wrap**, database pinned per tenant | unpinned call = cross-tenant |
| Document RAG store | none | **new logical collection** in the same Postgres/pgvector, own schema `harness_rag`, same embedder and halfvec/HNSW convention | `PostgresVDB` promotes only 2 columns → ACL/tenant/status filters cannot be SQL predicates there |
| Rerank | `rerank_hits` | **reuse**, off by default until a golden set shows benefit | live reranker = same bi-encoder |
| Parsers | python-pptx, openpyxl, stdlib | reuse; PDF/DOCX declared `unsupported_type` | no new dependency |
| Evidence ledger | task events, automation audit, `pi_audit` | new call log with refs/hashes only | no payload copies |
| Durable execution | none | P2 | — |
| Observability | MLflow predictive only; no GenAI/OTel | P5 pilot | keep agent traces out of predictive experiments |
| MCP | read-only allow-list | unchanged | no new MCP tools in slice 1 |
| Evaluations | tests_api, skill_evals, module evals | slice-1 cases as pytest with stable IDs; Tests UI adapter later | 40-case matrix is a release gate, not slice 1 |

## 5. Dependency check (installed vs latest published, 9 Nov 2026)

| Package | Installed (`uv.lock` and running image) | Latest on PyPI | Compatible now? |
|---|---|---|---|
| langgraph | 1.2.11 | 1.2.20 | in use |
| langgraph-checkpoint | 4.2.0 | — | — |
| langgraph-checkpoint-postgres | absent | 3.2.0 (needs checkpoint ≥4.3.0) | **no** without upgrade |
| deepagents | absent | 0.7.34 (needs langchain-core ≥1.7.6, langchain-anthropic, langchain-google-genai, langsmith) | **no** without upgrade |
| langchain-core | 1.6.1 | — | — |
| langchain-postgres | 0.0.17 | — | in use |
| mlflow-skinny | 3.18.0 | — | in use (predictive) |
| opentelemetry-api/sdk | 1.45.2 (transitive) | — | available, unused |
| pgvector (py) | 0.3.6 | — | in use |
| fastmcp / mcp (in `mcp/`) | 3.4.7 / 1.29.0 | — | in use |
| @openuidev/lang-core, react-lang | 0.3.0 / 0.3.0 | not checked | in use; do not upgrade blindly |
| next / react | 16.3.8 / 19.2.4 | — | — |

Official-docs check of the deepagents/checkpointer APIs was **not** done (packages not installable here without the
upgrade); it is a P2 entry criterion.

## 6. Baseline test report

| Check | Command | Env | Result |
|---|---|---|---|
| Backend unit (scoped) | `docker run --rm -u root --network auto-ontology_default --env-file <pg.env> -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python auto-ontology-test:harness -m pytest -q -p no:cacheprovider modules auto_ontology/server/packs/tests auto_ontology/server/predict auto_ontology/utils/tests auto_ontology/vdb/tests auto_ontology/retrieval/data_access/tests auto_ontology/retrieval/kumo/tests` | app image + pytest (`auto-ontology-test:harness`), local Postgres | **463 passed, 1 skipped, 18 failed** in 9.6 s. All 18 failures: `ModuleNotFoundError: kumo_relational_client` in `retrieval/kumo/tests/test_wiring.py` — the optional `kumo` extra is not in the image ⇒ **BLOCKED (env)**, pre-existing |
| Same without Postgres env | as above minus kumo, no `--network/--env-file` | — | 290 passed, 3 skipped, 1 error (`vdb/tests/test_records.py` needs `POSTGRES_USER`) |
| Frontend types | `cd frontend && npx tsc --noEmit -p .` | host node | **PASS** (exit 0, 3 s) |
| Frontend lint | `cd frontend && pnpm lint` | host | **PASS** (0 errors, 1 pre-existing warning `common/UserMenu.tsx:58`) |
| Extended (Gate D0 F8): suites around the wrapped code | same image/env, `pytest -q auto_ontology/retrieval/text_to_sql/tests auto_ontology/server/ecl_dashboard auto_ontology/server/tests auto_ontology/connectors/tests` | local Postgres | **764 passed, 10 skipped, 3 failed** in 41 s. The 3: `retrieval/text_to_sql/tests/test_prediction_override.py` (worker payload shape: test unpacks 6 fields, code sends more) — pre-existing, code untouched by this work |
| Full backend suite (`pytest auto_ontology dev_tools`) | — | — | **NOT RUN** (CI-scale; needs seeded fixtures + alembic). Note: `ci-python.yml` triggers only on `main`, so CI will not run on this branch |
| Frontend build, e2e (Playwright), module evals, tenant SQL tests, skill evals | — | — | **NOT RUN** in D0; slice 1 changes no frontend and no existing module; e2e needs the running stack and LLM |
| Live embedding / rerank probe | `docker exec auto-ontology … embed_texts([...], 'query')`, `rerank_hits(...)` | local :8787 | PASS (2048-d vector, 384 non-zero; rerank returns scores) |

## 7. Pre-existing risks found (not introduced by this work; listed so they are not mistaken for harness defects)

| # | Severity | Finding | Evidence |
|---|---|---|---|
| E1 | P1 | business memories are not tenant-scoped and reach every tenant's prompts; written by any (global) admin | `personal.py:240-254,333-338,842,870` |
| E2 | P1 | `oiu_widget` readable/overwritable by message id, no owner/tenant; `/oiu/stream` draws from client-sent rows, so a planted widget can show made-up figures in someone's answer | `oiu.py:378-438` |
| E3 | P1 | main chat SQL path has no statement-type guard (relies on DB grants) | `chat_sql.py:59-86`, `connectors/postgres.py:90-121` |
| E4 | P1 | admin is global across tenants: a DB role substring match (`tenancy.py:370-378`); `x-ecl-admin` header trusted by personal/agent tasks; an admin can assign any user (themself included) to any tenant | `tenancy.py:370-378,410-429`, `agent_tasks.py:749` |
| E5 | P2 | identity header unauthenticated inside FastAPI (private-network assumption) | `identity.py:17-36` |
| E6 | P2 | no separation of duties on task approval; automation approver defaults to owner | `agent_tasks.py:753-759`, `automation.py:526` |
| E7 | P2 | `search_semantic_index(database_name=None)` searches all tenants | `semantic_search.py:303-348` |
| E8 | P2 | `PostgresVDB.retrieval` returns `[]` on any error (failure looks like "no results") | `vdb/postgres.py:555-557` |
| E9 | P2 | chat subprocess count unbounded; agent tasks serial across tenants | `worker.py:397-406`, `agent_tasks.py:691-712` |
| E10 | P3 | `risk_policy`, `fx_rate` are global rows | `personal.py:217` (risk_policy table) |
| E11 | P3 | OIU CDN imports without SRI | `frame.ts:35-41` |
| E12 | P1 (ADR-14) — **fixed in slice 5** (`task_tools`, `text_sql_policy`) | agent tasks execute model-written SQL from a background loop, not in a user's chat turn | `ecl_dashboard/agent_tasks.py:182,456,691-726` |
| E13 | P1 (ADR-14) — **fixed in slice 5**: the AI-tile box and the composer's own questions no longer have a model write SQL; saved tiles re-run their fixed, guarded statement (not text-to-SQL, ADR-14) | AI dashboard tiles store model-written SQL and re-run it on every render, incl. tile analyses and the scheduled weekly deck; `compose()` writes its own questions | `packs/custom.py:413,640,746,1014`, `packs/insights.py:318`, `packs/reports.py:189,330` |

These are outside slice 1's scope; the harness must not depend on them being fixed and must not reproduce them
(E3/E7/E8 are directly relevant: the harness wraps SQL with the guard, always pins the database, and surfaces
retrieval errors as `failed`, not empty).

## 8. Threat boundaries relevant to slice 1

browser → Next gateway (authn, role) → FastAPI (trusts headers) → harness gateway (derives tenant from the user id
on the server; ignores any tenant/database/user field in a request body) → capability handler → tenant warehouse
(read-only guard) / pgvector (`tenant_id` + ACL predicate in SQL) → result (refs + excerpts, excerpt re-authorized
on fetch). Retrieved document text is untrusted data: never instructions, never permissions.

## 9. Gate D0 review

Two independent read-only reviewers challenged this document and the ADR. Every claim in §5 was confirmed; §3 missed
Canvas, the ingestion service and `pg_trgm` (now added); E1–E11 were confirmed (E4 re-described: the harm is that a
global admin can reassign any user — including themself — to any tenant, `tenancy.py:410-429`). Two P0s were found in
the planned SQL path. Full record and resolutions: `01-architecture-decisions.md` §"Gate D0 review record".
