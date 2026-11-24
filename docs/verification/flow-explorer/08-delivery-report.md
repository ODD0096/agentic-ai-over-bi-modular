# Flow Explorer · delivery report (19 Nov 2026)

Admin → Data operations → **Data & AI Flow Explorer**, on branch `feat/product-catalogue` (base `810cc833`). Gate 01 is
`01-audit.md`; screens are in `docs/verification/2026-11-19-flow-explorer/`.

## 1. What changed

| Area | Files |
|---|---|
| Graph read model (Gate 02) | `auto_ontology/server/flow/model.py` (vocabulary, opaque ids, checked edges), `graph.py` (dedup, bounded BFS, stable output) |
| Adapters (Gates 03–05) | `flow/sources.py` (one read per owner, tenant-filtered), `flow/build.py` (Qarnet GL, daily feeds, products, metrics, modules, dashboards, predictions, agents, observed reads) |
| Views and API (Gate 06) | `flow/views.py`, `flow/router.py` (`/api/admin/data-ops/flow/…`), `server/__main__.py`, route-coverage allowlist |
| Instrumentation (Gate 05) | `harness/rag/store.py` (`capability_call.observed_resources`, additive), `harness/sidekick/trace.py` (`sidekick_tool_call`), `tools.py` / `crew.py` (link each executed call to its run and agent) |
| Frontend (Gate 07) | `frontend/components/admin/flow/` (page, canvas, pop-up, replay, help), `frontend/types/flow.ts`, `app/admin/data-flow/page.tsx`, the API relay, the nav item in `AdminShell.tsx`, "View data flow" in `AgentStudio.tsx` |
| Tests | `server/flow/tests/` (42), `harness/tests/test_sidekick_trace.py` (7), `e2e/tests/flow-explorer.spec.ts` (7) |
| Contract | `docs/openapi/backend.json` (+7 paths, `ExportIn`) |

**Schema changes, no migration tool involved.** Both follow the harness store's own convention: `CREATE … IF NOT
EXISTS` / `ADD COLUMN IF NOT EXISTS` at first use, additive only.

- `harness_rag.capability_call.observed_resources jsonb`: NULL on every earlier row, which reads as "not recorded".
- `harness_rag.sidekick_tool_call`: primary key `(tenant_id, execution_id)`, so a retried write is a no-op.

No backfill. Older runs are shown as PARTIAL or TRACE_NOT_AVAILABLE; they are never matched afterwards.

**Rollback.**
- `FRONTIER_FLOW_EXPLORER=0` turns every route off (404), and the page then says it is switched off.
- To remove the feature entirely: revert the commit. The two harness additions are harmless left in place; recorded rows stay.

## 2. Source of truth per link

| Link | Evidence class | Source |
|---|---|---|
| source table → pipeline → raw → silver → candidate | observed_execution | `data_pipeline_run` (run id, batch, checksum, counts) |
| candidate → checks → product | observed_execution | the run's `checks` (FIN-DQ-03, unique ids, unmapped codes, counts, amount, hash equivalence) |
| candidate → Finance Actuals | observed (hash equal at that run) or not_verified | `checks.equivalent_to_warehouse` |
| warehouse table → product | derived_from_definition | the module binding (`metrics.lineage.source_table`) |
| product → metric, metric → metric | derived_from_definition | metric registry (version, approver) |
| metric → module, module → dashboard / agent, metric → dashboard | declared_config | module folder, `v48:`, `shown_on`, the team's module |
| table → prediction model | declared_config | `pi_spec` target / drivers (drivers only for a predictions role) |
| run → agent, lead → member | observed_execution | `ai_agent_run` (subject = run) |
| agent → tool call | observed_execution | `sidekick_tool_call` ⨝ `capability_call` |
| tool call → table / document | observed_data_access | `capability_call.observed_resources` (relations the database resolved) |
| tool step of an older run | observed_execution, certainty *possible* | `sidekick_message.info` (tool name and status only) |

## 3. Tests run (19 Nov 2026)

- `uv run pytest auto_ontology/server/flow auto_ontology/harness/tests/test_sidekick_trace.py`: **49 passed**.
- Harness suite plus flow plus route coverage, inside the dev API container (the `postgres` host only resolves there): **709 passed, 1 failed, 4 errors**, none in this change:
  - The failure is `test_measures.py::test_both_demo_tenants_have_definitions`, whose expected tenant list is stale.
  - The four errors are `test_rag_abstention.py`, which needs `docs/harness/results/…` files that aren't mounted in the container.
  - The Sidekick, gateway and capability suites pass with the new link and ledger column.
- `uv run pytest auto_ontology/server/tests/test_route_coverage.py`: passes.
- `test_agents_registry.py::test_default_and_module_agents_and_where_each_runs` fails at HEAD as well: there is no `tile_analysis.yaml`.
- `npx playwright test tests/flow-explorer.spec.ts tests/agent-studio.spec.ts` against the dev stack: **11 passed**.
- `tsc --noEmit` clean; ESLint 0 problems on the changed files; Prettier applied; `ruff check` clean.

**Performance**, on the real store, median of 5 runs:

| Call | Time |
|---|---|
| Qarnet module view | 206 ms (cold first call 2.1–3.3 s: registry and catalogue warm-up) |
| Corvane module view | 245 ms |
| A run's agent view | 36 ms |
| A run's events | 32 ms |
| Synthetic graph, 50 nodes | 1 ms |
| Synthetic graph, 100 nodes | 2 ms |
| Synthetic graph, 200 nodes / 392 edges | 3 ms |

The observed reads are one query for all recent runs, not one per run.

## 4. Screens

`docs/verification/2026-11-19-flow-explorer/` holds:
- before/after pairs at 1440, 1280 and 390, with compare images;
- `interactions/`: the pop-up and its tabs, impact, Quick Help, an empty module, lineage, the agent view (configured, linked, partial, replay) and the phone.

No console errors. No sideways page scroll at 390.

**Breakpoints.** The page uses the admin frame's breakpoints (760 px, 1000 px) and has been checked at 1600, 1440, 1280 and 390. 1024 and 768 have not been captured separately.

## 5. Security review

- **Organisation admins only.** Every route takes the organisation from the signed caller and requires `is_org_admin`. A refusal is recorded (`admin:data-ops:flow`).
- **No ids from other organisations.** Ids are `sha256(org | kind | key)`. Every read filters by organisation, and a foreign or unknown id gets the same 404. Tests cover this with two organisations sharing pipeline run ids, thread ids and execution ids, across the graph, node, impact, lineage subject, run view, events, run list, facets and export.
- **PII tables.** A table tagged PII is drawn as "Restricted table": its name stays out of the graph, the replay and the export. This applies to administrators too.
- **Prediction drivers.** Driver sources and the MLflow run id are shown only to a predictions role, the same rule as `predict.lineage`.
- **What is never read.** The person's message, SQL text, rows, passages and prompts. A query appears only as its fingerprint (`sql:<hash>`).
- **Bounds.** Depth 1–6 (the module view walks up to 12 internally); at most 200 nodes and 400 edges; 100 events a page; 120 requests a minute per person. Responses are `Cache-Control: private, no-store`.
- **Read-only.** The routes change nothing. Replay re-executes nothing.

## 6. Coverage

- **V48 modules.** All 9 are selectable. Read through the API on 19 Nov:

  | Organisation | Modules with evidence | Metrics | Active folders not mapped to V48 |
  |---|---|---|---|
  | Qarnet | Budgeting & Analysis (GL pipeline + binding) | 13 shipped, 0 in force (module not switched on) | — |
  | Cedarline | Budgeting & Analysis (binding) | 13 shipped, 0 in force | — |
  | Sahra | Order-to-Cash and Risk, Tax & Compliance (through `credit_risk`) | 7 in force | — |
  | Corvane | none | — | `fpa_cockpit` (6 metrics in force, 7 dashboards) |
  | Nerava | none | — | `fpa_v3` |
  | Azirra | none | — | `commercial`, `executive`, `hse`, `operations`, `supply_chain` |

  - Every other module shows "No traced dependencies yet".
  - Unmapped folders are listed separately, as "Active, not mapped to V48". Placing one under a catalogue module is an owner decision (a `v48:` line in its `module.yaml`), not a guess.
- **Agents.** The Chief of Staff and its six team agents, plus any module agent a run recorded.
  - Configured tools are declared. Data reads are observed only from runs linked since 19 Nov 2026, 18:00.
  - Older runs: model invocations from `ai_agent_run`, plus tool names from the saved step list (PARTIAL). No reads.
  - Registry agents outside the Chief of Staff (tile analysis, work preparer, …) record model calls only and are not in the Agent View.
- **Data products.** Contract entities as bound, all NOT_CERTIFIED (`registry_not_available`).

## 7. Not implemented / blocked

- **Dagster / OpenLineage.** Not installed; the adapter state is NOT_CONFIGURED. Nothing was installed.
- **Product registry and certification sign-off.** Do not exist, so nothing is certified. No Work approval is linked to a product.
- **Dashboard usage.** No dashboard access log exists, so dashboard links are configured consumers only.
- **Entity filter.** Lineage is not recorded per legal entity, so the filter is disabled and the screen says why.
  - The period filter is an "as of" date over pipeline runs only.
- **Document sync.** Not configured. Document reads appear only through `knowledge.fetch_evidence` / `search` evidence of linked calls.
- **OpenTelemetry.** Not installed. Correlation uses the ledger's trace / execution ids and the run (thread) id.
- **Freshness SLA.** No SLA policy exists, so the state is `SLA_NOT_DEFINED` everywhere.
- **Not done in this change:**
  - an "export to CSV";
  - a graph cache (deliberately: every request is rebuilt for the caller);
  - separate screenshots at 1024 and 768.

## 8. Operator guide

- **A link is missing.** Open the node's Lineage tab: every edge names its record (run id, binding, definition, ledger execution id). No record means no edge. The "Coverage & missing evidence" panel lists what the build could not read (`SOURCE_NOT_AVAILABLE`, `CLASSIFICATION_UNAVAILABLE`, …).
- **ETL runs.** `platform_store.data_pipeline_run` by `run_id`; rerun the GL pipeline with `python -m auto_ontology.data_ops.etl run`. A rerun without a source change is a NO_CHANGE row, not a new materialisation.
- **Agent runs.**
  - `harness_rag.sidekick_run` (thread id) holds the run.
  - `ai_agent_run.subject_id` holds the run's model calls.
  - `harness_rag.sidekick_tool_call` joined to `capability_call` holds its tool calls and reads.
- **Revoking access.** Nothing is cached. A person who loses the admin role, or a table newly tagged PII, takes effect on the next request.
