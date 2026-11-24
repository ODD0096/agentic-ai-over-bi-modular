# Flow Explorer · Gate 01 — source-of-truth audit (19 Nov 2026)

Branch `feat/product-catalogue`, base `810cc833` (the worktree `AI Finance Cockpit`). Requirements:
`docs/specs/00_MASTER_CLAUDE_CODE_PROMPT_EN.md`, `docs/specs/CLAUDE_ALL_PHASES_SINGLE_PROMPT_EN.md` (the eight phase
prompts; the `prompts/` folder named in the master prompt is not in the package, the combined file holds them),
`docs/specs/BACKEND_API_AND_DATA_CONTRACTS_EN.md`, the React reference in
`docs/specs/Frontier_Finance_Data_AI_Flow_Explorer_React_Package.zip` (illustrative only).

Status words: `VERIFIED_RUNNING` (read from the running store on 19 Nov 2026), `CODE_ONLY` (code exists, no run seen),
`PARTIAL`, `NOT_VERIFIED`. Dated documents in `docs/data/` are treated as history, not as today's state.

## Source-of-truth matrix

| Concern | Existing file / endpoint / table | Verified behaviour | Missing evidence | Reuse / Extend / New | Slice |
|---|---|---|---|---|---|
| Business ETL, Qarnet GL | `auto_ontology/data_ops/etl.py`, `platform_store.data_pipeline_run` (append-only trigger) | VERIFIED_RUNNING: run `run-e320ed45d9c5` SUCCEEDED 12 Nov (110 documents, 1,408 lines, 1,298 silver/candidate rows, candidate hash = warehouse hash), then `run-176d6ef4f088` NO_CHANGE | no scheduler (manual/CLI by design); no certification | Reuse (read-only adapter) | 03 |
| Business ETL, daily feeds | `data_ops/daily_feed/pipeline.py`, same table (`feed.<source db>`) | VERIFIED_RUNNING: SUCCEEDED / NO_CHANGE / FAILED runs for Qarnet, Azirra, Sahra, Cedarline; per-table count and sum checks in `checks` | none for lineage (`src.<t>` → `daily_feed.<t>` is in the code) | Reuse | 03 |
| Metadata ingestion | `ingestion_service/`, catalogue tables (`catalog_database/_schema/_table/_column`) | CODE_ONLY for this view: schema scans describe tables, they never load data | — | Kept separate; used only for the PII tag lookup | 03 |
| Document ingestion | `harness/rag/store.py` (`document`, `document_acl`, `chunk`) | VERIFIED_RUNNING (knowledge.search calls in the ledger) | no source-sync job (SharePoint) configured | Separate; document reads shown only from the ledger | 05 |
| Data products / certification | none | — | no product registry, no certification sign-off | New honest state: `NOT_CERTIFIED`, `registry_not_available` | 03 |
| Contract + binding | `modules/<m>/data/contract.yaml`, `data/bindings/<tenant>.yaml`, `metrics/lineage.py` | VERIFIED: Qarnet `pl_actual` ← `erp_gl.journal_line`; computed columns return `None` | multi-table entities have no single source | Reuse (`source_table`, `source_column`) | 04 |
| Metric registry | `server/metrics/registry.py` (+ store, versions) | VERIFIED: Corvane 6 metrics in force (`fpa_cockpit`); Qarnet 0 in force (its `budgeting_fpa` module is not switched on, 13 shipped definitions) | — | Reuse (`for_tenant`, `seed_definitions`, `readable`) | 04 |
| V48 catalogue | `modules/_platform/catalogue.yaml`, `catalogue.py` | VERIFIED: 9 modules / 52 features; `implemented_by` from `module.yaml` `v48:` | `fpa_cockpit`, `fpa_v3`, `operations`, `executive`… cite no V48 label | Reuse; unmapped active folders listed separately, never guessed into a module | 04 |
| Dashboards | module `dashboards:` + `dashboard_meta`, metric `shown_on` | CODE: configured consumers | no dashboard access log | Declared consumers only (`DASHBOARD_USAGE_NOT_OBSERVED`) | 04 |
| Predictions | `predict/store.py` (`pi_spec`, `pi_model_version`, `pi_deployment`), `predict/lineage.py` | VERIFIED: Corvane 14 specs, active deployments with MLflow run ids | — | Reuse; driver sources only for a predictions role (same rule as `predict.lineage`) | 04 |
| Agent registry | `server/agents_registry.py`, `ai_agent_run` | VERIFIED: 17,590 rows; Chief of Staff runs as `cos.chief_of_staff` / `cos.<member>`, subject = thread id | model invocations only, no tool or data refs | Reuse (delegation evidence) | 05 |
| Chief of Staff runs | `harness/sidekick/agent.py` (`sidekick_run`), `crew.py`, `team.py` | VERIFIED: 214 Corvane runs since 18 Nov | the run's tool calls were not linked to the run; members share the lead's turn | Extend: `harness_rag.sidekick_tool_call` link written by `ToolKit.call` | 05 |
| Tool executions | `harness/gateway.py` → `harness_rag.capability_call` | VERIFIED: 1,355 Corvane calls (completed / denied / failed / timeout) | `evidence_refs` keep a query hash and the database only: the tables read were computed (`detail.relations`) and dropped | Extend: additive `observed_resources` column filled from the executed call's own evidence | 05 |
| Saved step list | `harness_rag.sidekick_message.info` | VERIFIED: tool name / status per agent step, with SQL text in `detail` | not linked to the ledger | Used for runs before the link as PARTIAL, tool names only (SQL never leaves the server) | 05 |
| Tenant scope / admin | `server/tenancy.py` (`require`, `is_org_admin`, `record_denial`), `server/scope.py` | VERIFIED (route-coverage test) | — | Reuse | 06 |
| PII classification | `tag` + `tag_target` (Admin → Sensitive data) | VERIFIED tables exist | — | Reuse: a PII-tagged table is drawn as "Restricted table" | 06 |
| Work approvals | `server/work/` | VERIFIED elsewhere | no exact data-product approval event exists | Not linked (no authoritative event to link) | 04 |
| Dagster / OpenLineage | — | NOT present: no dependency in `pyproject.toml`, no service, no config | — | Adapter state `NOT_CONFIGURED`; no install | 03 |
| MLflow | `mlflow-skinny` in `predict/` | VERIFIED: model versions carry `mlflow_run_id` | no run lookups needed here | Run id shown (predictions role) | 04 |
| OpenTelemetry | — | NOT present | — | Not claimed | 08 |

## Live vs static

Nothing of the reference's data is used. Its six-stage graph, connections, owners, timings, statuses and replay are
illustrative; every node and edge on the screen comes from the API, and a module without records shows "No traced
dependencies yet".

## Threat model (what the API must not do)

- Reveal another organisation's node, run, subject, count or name — through the graph, a node id, impact, events,
  facets, export or a cursor. Ids are `sha256(tenant | kind | key)` (no tenant id or name inside); every read filters by
  the caller's organisation; an unknown and a foreign id answer the same 404.
- Treat an organisation administrator as more than that: admins of *their* organisation only; PII-tagged tables
  withheld for them too; driver sources need a predictions role.
- Leak run contents: the person's message, SQL text, rows, passages and raw prompts are never read into the graph;
  a query is identified by its fingerprint.
- Promote evidence: a configured tool or a declared consumer is never an observed read; a candidate never certified.

## Baseline tests (19 Nov 2026, before the change)

`uv run pytest auto_ontology/server/tests/test_agents_registry.py` → 1 failure at HEAD
(`test_default_and_module_agents_and_where_each_runs`: no `modules/budgeting_fpa/agents/tile_analysis.yaml` in the
tree), unrelated. Harness tests need the Docker network (`postgres` host) and run in the dev API container.

## Smallest vertical slice (taken)

`qarnet_sap_sim.sap.bkpf/bseg` → pipeline `qarnet.sap_gl_to_pl_actual` (run ids, batch, checksum) → `qarnet_etl`
raw / silver / candidate `pl_actual` (hash) → the run's checks → Finance Actuals (contract `pl_actual`, NOT_CERTIFIED)
← `erp_gl.journal_line` (binding) → the module's metrics (shipped, not in force) → Budgeting & Analysis → its agents.
Then agent runs from the ledger, linked at execution from 19 Nov 2026.
