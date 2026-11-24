# Frontier Finance — Complete Claude Backend Implementation Prompt (All Phases)
This combined file contains the master prompt, eight phased prompts, and proposed backend API/data contracts. It is implementation guidance rather than evidence of completed code.


---

<!-- SOURCE: 00_MASTER_CLAUDE_CODE_PROMPT_EN.md -->

# FRONTIER FINANCE — CLAUDE CODE MASTER PROMPT
## Implement Admin → Data Operations → Data & AI Flow Explorer, end to end

You are the lead backend/platform engineer, data engineer, security engineer, and senior React engineer for **Frontier Finance**. Implement a genuine, evidence-grounded Data & AI Flow Explorer using the **existing monorepo**. Work in small, verifiable slices. Never replace the established architecture merely because the reference HTML uses mock data.

## User outcome

Within **Admin → Data Operations**, an authorized person can select:

1. **Module View** — any of the 9 V48 modules (the first is displayed as *Budgeting & Analysis* while its canonical ID remains `budgeting_fpa`), with lineage from real sources and assets through validated data products and metric versions to dashboards/forecasts and linked agent capabilities.
2. **Agent View** — Chief of Staff or a specialist agent; distinguish declared permissions from **actual tool executions and data reads for a selected run**. Provide a real run timeline and evidence-backed verification outcome, with unavailable states if traces were not recorded.
3. **Data Lineage** — a selected metric, dataset, or finance product traced upstream to source tables/snapshots and downstream to V48 modules, dashboards, predictions, agents and Work artifacts when evidenced.

A node opens a **centered popup**, not a permanent sidebar, with tabs **Overview / Quality / Lineage / Runs / Usage / Access**. The user can search, filter by organization-authorized entity/period, zoom/pan, inspect upstream/downstream, highlight impact, replay real agent runs, toggle a quality overlay, export **only the scope-filtered visible result**, and open a vertical Quick Help.

Preserve the current premium light Frontier Finance appearance and existing navigation, dialogs, and design tokens. The attached reference is the visual target, not a source of verified production data:

- `reference/Frontier_Finance_Data_AI_Flow_Explorer.html` — standalone React-in-HTML reference, **illustrative only**.
- `reference/flow-explorer-overview.png` — visual baseline.

## Mandatory input/code review — before editing

- Read `CLAUDE.md`, the current app source, design-system skills and relevant ADRs; honor repo instructions.
- Read `docs/data/DATA_INTEGRATION_SPEC_v1.1.md`, `docs/data/DATA_FOUNDATION_SPEC.md`, `docs/data/QARNET_SOURCE_TO_ETL_POC_RESULTS.md`, `docs/data/FINANCE_DATA_PRODUCTS_READINESS.md`, `docs/architecture/IMPLEMENTATION_LEDGER.md`. Treat dated test evidence as *historical*, not current runtime status.
- Inspect these actual paths **as present on your checked-out branch**, and find moved equivalents if necessary:
  - `frontend/components/admin/AdminShell.tsx` (preserve all existing Data links and Agent Studio).
  - `frontend/components/admin/AgentStudio.tsx` and shared popup/graph/chart primitives.
  - `frontend/components/dataPage/DataTree.tsx` (catalog technical tree).
  - `auto_ontology/server/connections/router.py` and `auto_ontology/server/scope.py`.
  - `auto_ontology/ingestion_service/ingest.py` and schedulers (metadata ingestion only).
  - `auto_ontology/data_ops/etl.py` and `auto_ontology/data_ops/db.py` (limited **Qarnet SAP-sim GL** source → raw → silver → candidate POC).
  - `auto_ontology/server/metrics/lineage.py`, metric registry/routes, module catalog and bindings.
  - `auto_ontology/server/predict/lineage.py` and official forecast data/version metadata.
  - `auto_ontology/server/agents_registry.py`, `auto_ontology/harness/sidekick/crew.py`, `team.py`, `tools.py`, and capability gateway.
  - Current Work/approval audit and MLflow/OTel run metadata where applicable.
- Audit the current branch for Dagster/OpenLineage. **Do not claim installed or running** unless dependencies, service, configuration and a real executed run prove it. Keep current scheduler ownership intact.
- Find the current source of `module_id`, `feature_id`, dashboard bindings, agent IDs, and owned datasets. Reuse stable IDs. Do not instantiate a second V48 catalog.

**Known starting evidence at the time this prompt was written (19 Nov 2026):** `ayoubse/Agentic-AI-over-BI` main at `c8a04b93a5622561a3efaa8b787bbe891329a631`; do not pin your implementation to this commit if main advanced. Qarnet ETL has a reproducible GL POC and persistent `data_pipeline_run`, yet this alone does **not** certify or publish Finance Actuals. `ai_agent_run` records model invocations, not necessarily granular table/dataset access. Some Chief of Staff `tool_step` events are retained with response state, but actual per-table access may need new backend instrumentation. Metrics binding lineage is intentionally conservative for computed columns. Prediction lineage has redaction controls and must not be widened.

## Architecture invariants — DO NOT BREAK

1. **Three ingestion paths remain distinct:** business-data ETL ≠ schema/catalog metadata ingestion ≠ document/knowledge ingestion.
2. **Deterministic finance checks own PASS:** never invent lineage, quality status, KPIs, forecasts, or approvals from LLM prose or the static HTML.
3. **Evidence types remain distinct:** `declared_dependency`, `observed_pipeline_materialization`, `observed_agent_tool_call`, `observed_data_access`, `derived_definition_link`, `candidate_hypothesis`, `unknown`. Display each honestly. Declared access ≠ actual use.
4. **Source → pipeline success ≠ certified data product.** Certification needs a version/snapshot and explicit allowed sign-off.
5. **Tenant, user, resource and field-level scope:** all data access and graph traversal must use the caller's real identity and permission intersection; an organization admin is not a cross-tenant superuser.
6. **Agents may read and propose**, not silently approve, certify, mutate source data, grant rights, or publish accounting artifacts.
7. **Re-use** the existing connection/catalog/metric registry, agent registry, finance engine, Work approvals, MLflow/OTel and optional orchestration adapter. No second source of truth.
8. **Historical integrity:** never overwrite the meaning of earlier runs. Support exact data/metric/model/prompt versions and temporal cutoffs. Missing versions remain `null` + `reason`, not guessed.
9. **Keep frontend separate from backend:** Next.js client never accesses warehouse credentials, raw logs, the orchestration admin endpoint or unrestricted tracing stores directly.
10. **No regressions:** existing dashboards, Forecasting and Agent Studio must continue working. Do not seed/delete/reset production or demo databases to force a passing test.

## Execution plan: run these prompts in order

Each prompt is an independent delivery gate. Read and follow the referenced file rather than skipping to the UI:

- `prompts/01_AUDIT_BASELINE.md` — source-of-truth matrix, read-only inventory, contracts and test baseline.
- `prompts/02_GRAPH_FOUNDATION.md` — graph schema/adapters, typed provenance, stable IDs, query/impact limits.
- `prompts/03_DATA_PIPELINE_LINEAGE.md` — SQL metadata, ETL runs, finance quality, source→product lineage; optional orchestration.
- `prompts/04_MODULES_METRICS_CONSUMERS.md` — all V48 modules, metrics, forecast/model/dashboard links, no made-up edges.
- `prompts/05_AGENT_TRACE_AND_EVIDENCE.md` — real scoped tool calls, dataset access, agent run replay, provenance.
- `prompts/06_API_SECURITY.md` — typed, tenant-safe read APIs, authorization, masking, rate limits and export.
- `prompts/07_FRONTEND_INTEGRATION.md` — migrate the visual reference into existing Next.js with real API data and popups.
- `prompts/08_TESTS_RELEASE.md` — data/financial/security/e2e tests, evidence, release gates.

Reference payloads and expected UI states: `BACKEND_API_AND_DATA_CONTRACTS_EN.md`.

**At the start of each slice:** summarize which existing components you verified, what is missing, how you will reuse them, and your planned files/migrations. **At the end:** provide changed files, actual tests and their results, screenshots when UI changes, and explicit blockers. Write actual changes in the checked-out repository, not only recommendations. If an integration does not exist, implement the honest partial state instead of simulating live success.

## Prioritized vertical MVP

Start with **one truthful Qarnet Budgeting & Analysis lineage**, based on the proven GL POC: `qarnet_sap_sim.sap.bkpf/bseg` → `qarnet_etl.raw/silver/candidate` → `data_pipeline_run` and deterministic checks → `finance.actuals` **candidate** → its declared module/metric consumers as such. Never label this `CERTIFIED` unless a real registry and approval exist. Then add actual agent tool access evidence, other modules where real data exists, and broader connectors. A module with no verified assets displays **Not yet traced / No evidence**, not a fabricated 6-stage graph.

## Delivery acceptance (minimum)

- All three views use **server-derived evidence**. No static demo graph leaks into production mode.
- Nine V48 modules selectable; no unsupported module is represented as verified live.
- Exact model/metric/data snapshots and confirmed source lineage; unknown upstream/downstream edges explicitly marked as such.
- Agent View differentiates *potential capability*, *actual tool call*, *actual data read* and *result evidence*; real run ID required for replay.
- Correct upstream and downstream traversal, cycles, pagination, node/edge limits and duplicate run events.
- No data from another tenant visible via node detail, graph, search, impact, export or pagination.
- Per-user and per-resource authorization honored even for admin; sensitive table/column/document names masked or omitted.
- No LLM-generated PASS, approval, source remediation or published status.
- Existing routes/flows preserved, tests and screenshots attached, degraded/empty state works, and rollback documented.

Continue implementing through the gates unless blocked by a genuine missing dependency or safety-sensitive production change. If blocked, leave the last working slice complete with honest tests and clear next steps; do not generate fake green metrics or skip mandatory tests.


---

<!-- SOURCE: prompts/01_AUDIT_BASELINE.md -->

# PROMPT 01 — Baseline audit, mapping and no-regression plan

Act as the Frontier Finance repository auditor. Before coding the Flow Explorer, build a **code-grounded, read-only inventory** for the active branch/commit and the current test environment.

## Execute

1. Read `CLAUDE.md` and relevant agent, data, security and design instructions. Record git SHA, branch, test commands, running services and DB migration conventions.
2. Inspect exact existing components for all three data flows: business-data ETL (transactions), metadata/ontology ingestion (catalog only), and document/RAG ingestion (versions/ACLs). Do not merge them conceptually.
3. Find the source-of-truth for each kind of graph object and link:
   - Connections, database/schema/table/column IDs, tenant ownership.
   - `auto_ontology/data_ops/etl.py` and `platform_store.data_pipeline_run` Qarnet POC events, source/candidate hashes.
   - Finance data contracts and readiness evidence, product registry if newly implemented, certification/approvals.
   - Metric definitions, versions, SQL bindings, `metrics/lineage.py` limitations.
   - Product catalogue (9 V48 modules/52 features), dashboards, widgets, prediction model version/data lineage.
   - `ai_agent_run`, `sidekick_message`/team `tool_step`, capability gateway, true per-tool dataset refs if present.
   - Tasks, Work decisions, on-call/owner registry, data RBAC and masking.
   - Dagster/OpenLineage/OTel/MLflow: determine actual installations, adapters, running endpoints and tested activity. Do not trust dated plans as runtime facts.
4. Compare every visual interaction of `reference/Frontier_Finance_Data_AI_Flow_Explorer.html` with the existing platform design system. Note popup/tabs/filters/selectors/replay/zoom/impact/export/help behaviors.
5. Run only the repo's safe baseline tests. For DB-backed tests use an isolated approved fixture/test tenant; do not reset the shared environment.
6. Propose the smallest vertical slice: Qarnet source journal → recorded ETL → checked candidate finance actuals → confirmed/declared metrics and module dependencies → agent run with actual tool evidence if available.

## Required output

Write `docs/verification/flow-explorer/01-audit.md` (or project equivalent) with a table:
`Concern | Existing file/endpoint/table | Verified behavior | Missing evidence | Reuse/Extend/New | Responsible slice`.

Also include a live-vs-static mapping, current limitations, security threat model, dependency matrix, sample authorized source IDs and a dated baseline test log. Label every proposed new DB/API path as **PROPOSED**. Distinguish `CODE_ONLY`, `VERIFIED_RUNNING`, `PARTIAL` and `NOT_VERIFIED`.

## Gate 01

Do not write business or visual graph features until the source-of-truth matrix is complete. Do not infer that an ETL source, product approval, model training or agent data read occurred just because its class/API exists. No destructive operations.


---

<!-- SOURCE: prompts/02_GRAPH_FOUNDATION.md -->

# PROMPT 02 — Graph foundation: typed nodes, provenance, adapter contracts

Implement a compact **tenant-safe Graph Read Model**, not a new graph database. Use existing Postgres and repo conventions after Gate 01. New schema only if adapters over existing records cannot serve requirements; use repo-approved migrations, not request-time surprise table creation.

## Model

Implement typed records from `BACKEND_API_AND_DATA_CONTRACTS_EN.md`:
- GraphNode: stable opaque ID, `node_type`, owner, source reference/version, display label, operational status, quality state, certification state, scope, provenance and authorized detail summary.
- GraphEdge: `source_id`, `target_id`, relationship, `evidence_class`, `evidence_refs`, first/last observed or effective dates, status and certainty **without manufactured confidence**.
- GraphRun/Event: `run_id`, type, start/end, lifecycle, tool name, data refs and results, with proper visibility boundaries.
- GraphFilter: view, scope id, entity, period, version, evidence filter, page/depth/limit, selected run and date cutoff.

Use separate `operational_status`, `quality_status`, `certification_status` and `evidence_state`. Never use one `green` flag to stand for all.

## Core relation families

1. `EXTRACTS_FROM`, `MATERIALIZES`, `TRANSFORMS_INTO`, `CHECKS`, `PRODUCES_CANDIDATE`, `PUBLISHED_AS`.
2. `DEFINED_BY`, `CONSUMES_DEFINITION`, `DECLARED_CONSUMER`, `OBSERVED_CONSUMPTION`.
3. `DELEGATES_TO`, `INVOKES_TOOL`, `READS_DATASET`, `FETCHES_DOCUMENT`, `USES_MODEL_VERSION`, `CITES_EVIDENCE`, `PRODUCES_DRAFT`, `SUBMITTED_FOR_APPROVAL`.

Do not silently create an `OBSERVED_*` edge from a declared configuration or a planner suggestion. A query of a table without a bound data product may record a table access, **not** automatically a certified product read.

## Identity and graph invariants

- Nodes have deterministic IDs namespaced to tenant + object type + canonical source key + appropriate version; do not leak raw tenant IDs in public opaque keys if not permitted.
- Historical objects are immutable identities (version and snapshot pinned), while latest aliases resolve at query time and disclose the resolution timestamp.
- Avoid cycles in forward dependency materializations; traversal must handle arbitrary cycles safely anyway (visited-set and bounded depth).
- Idempotent upsert/replay: same event and same source id cannot create duplicate edges or false new observations.
- A `candidate_hypothesis` has no read/evidence authority and never changes source systems.
- Evidence is explicit: canonical run ID, table/snapshot hash, version or source record, check result, authorized citation, source event. Null/missing provenance is retained as `unknown` with reason.

## Query/service layer

Create an adapter interface along the lines of:

```python
class GraphAdapter(Protocol):
    name: str
    def list_nodes(self, context: FlowContext, filters: FlowFilters) -> list[GraphNode]: ...
    def list_edges(self, context: FlowContext, filters: FlowFilters) -> list[GraphEdge]: ...
    def evidence_for(self, context: FlowContext, ref: str) -> EvidenceResult: ...
```

Implement a graph assembler with explicit deduplication and authorization **before and after traversal** (including embedded metadata), deterministic stable sorting, capped hop count, node and edge limits, and safe pagination. Use bounded BFS for upstream/downstream/impact. Do not use network or LLM calls to generate missing edges.

## Tests

Unit tests for stable IDs, deterministic ordering, graph cycles, duplicate events, temporal scopes, missing data, edge direction, permission filters, redacted nodes and rejection of unsupported evidence promotions. Tests must prove no `unknown` check becomes PASS and no declared tool becomes an actual read.

## Gate 02

An empty graph and a small fixture graph serialize safely; no live data fabricated, no cross-tenant IDs leaked, and the existing system is unchanged outside the new read-model integration.


---

<!-- SOURCE: prompts/03_DATA_PIPELINE_LINEAGE.md -->

# PROMPT 03 — Source → ETL → Finance Quality → Data Product lineage

Integrate **real, versioned data processing evidence** with the graph created in Gate 02.

## Required adapters

1. Catalog / connection adapter (read-only): from `auto_ontology/server/connections/`, `auto_ontology/catalog`, tenant scope; source database/schema/table/column, type, schema scan time, owner if known. Mask credentials and unauthorized classifications.
2. Business ETL adapter: `auto_ontology/data_ops/etl.py` and persisted `platform_store.data_pipeline_run`. Support `SUCCEEDED`, `NO_CHANGE`, `FAILED`, missing/unknown and run ID; reuse the existing run schema. Do not treat catalog metadata refresh as financial materialization.
3. Dataset & transform adapter: use real source, raw, silver, candidate tables and their recorded checks; only link an edge where source mapping/provenance is recorded or derivable from the controlled known transform contract. Mark unsupported raw→silver lineage `unknown`, not direct confirmed.
4. Quality adapter: existing deterministic finance reconciliations and `FIN-DQ-*`/`DQ-*` results from the **actual run/snapshot**; show pass, warn, failed, not run, not applicable, quarantined. A non-run check is never green.
5. Data Products adapter: if there is a deployed product/version/certification store, use it. Else show a candidate product with explicit `NOT_CERTIFIED` and do not invent an approval. Reuse actual Work approvals and responsible owner IDs.
6. Metadata ingestion and document ingestion: add independent adapter categories, preserving ACL/version/citation and the fact that schema discovery is **not** data ETL. Unsupported SharePoint sync is shown as absent/not configured.

## Qarnet vertical slice

Prove the path for `qarnet_sap_sim` SAP-like BKPF/BSEG source → `qarnet_etl` raw/silver/candidate `pl_actual` → `platform_store.data_pipeline_run` check results → Finance Actuals candidate and its true dependency links. Demonstrate replay/no-op without duplicate materialization. The historical proof-of-concept observed 1,298 contract lines; **read current data** before displaying any number.

If a materialized Finance Actuals registry/version does not exist, leave `certification_state=not_certified`, `published_snapshot_id=null`, `reason=registry_not_available`. The absence should be visible in the graph, not buried in logs.

## Dagster / optional orchestrator

Inspect actual project dependencies, services, config and tests first. If Dagster is genuinely available and approved, implement a **server-side adapter** mapping Dagster asset keys, partitions, materializations, checks, statuses and run IDs to GraphNodes/GraphEdges. No Dagster cookies/GraphQL/session keys in the browser, no wildcard cross-tenant access, and no second schedule owner per asset/partition. If Dagster is absent, implement the adapter contract + `NOT_CONFIGURED`, keep the Python ETL path as MVP, and document a separate Dagster POC. Do not auto-install Dagster or OpenLineage into production without compatibility/license/ops review.

## UX-driving records

Provide per node: status, time/cutoff, grain, run ID, watermark, row counts **only if observed**, source checksum, quality checks, owner, source link, code/contract version and missing-evidence reasons. Add filters for monthly partitions, entity and source class.

## Gate 03

One real, defensible Qarnet graph with genuine run IDs, checks, hash and non-certified state. Missing data paths show an honest empty/partial state. A failed hard check cannot be surfaced as a published certified product.


---

<!-- SOURCE: prompts/04_MODULES_METRICS_CONSUMERS.md -->

# PROMPT 04 — V48 modules, metric registry, dashboards and predictive model consumers

Add Finance business context to the core graph, without duplicating metric definitions or inventing consumer edges.

## Canonical module catalog

Use `modules/_platform/catalogue.yaml` / the active Product Catalogue API: 9 modules, 52 V48 features. Preserve their canonical IDs, including `budgeting_fpa`; the UI may display its title as **Budgeting & Analysis**. Other eight modules are Revenue & Commercial, Cost & Profitability, Record-to-Report, Order-to-Cash, Procure-to-Pay, Cash & Treasury, Risk, Tax & Compliance, Industry Extensions (display labels from canonical catalog take precedence).

All 9 should be selectable. A module that has no currently evidenced active data pipeline/metrics must show `NO_EVIDENCE_YET`; do not populate with synthetic connectors, ETL checks or owners in live mode.

## Semantic and consumer links

1. Metric registry: use `auto_ontology/server/metrics/`, versions, sources and `shown_on`; link metric→module as declared when catalog metadata proves it; link source→metric where the controlled SQL binding proves it.
2. Financial data contract: use the module's `contract.yaml` and the active tenant binding. `metrics/lineage.py` returns `None` for ambiguous/computed columns; respect that and disclose unsupported L4 links.
3. Dashboard widget: use existing dashboard configs/metric bindings and versioned product consumers; link only true configured widget→metric/data product links. When execution logs prove a specific dashboard access, optionally add observed usage separately.
4. Prediction models: reuse `auto_ontology/server/predict/lineage.py` with its permission redaction. Link model version→target and driver source→training dataset only if backed by its specification, dataset/version and evidence. Do not mistake SHAP importance or simple correlation for causal effect.
5. Forecasting vs official outlook: label draft/backtest/experimental vs approved/official; a materialization, MLflow model run or trial forecast is not a signed Finance outlook.
6. Work decisions: only add published/approved targets and downstream decisions when the authoritative Work event and exact version reference exist.

## Traversal behavior

Module view: default collapse by stage Source / Process / Checks / Product / Metric / Module / Dashboard / Agent. Allow expansion to actual individual assets. Provide counts based on filtered real records, not number of graphical placeholders. Show consumers with both relation class and edge evidence indicator. Source/period filters must not change the meaning of recorded snapshots.

Data Lineage view: start at metric/product ID; walk both directions with bounded depth. Display unknown for unresolved compiled fields, stale for expired data if SLA exists, and `SLA_NOT_DEFINED` when no SLA policy exists. Impact highlight shows only confirmed consequences vs possible dependencies with distinct legends.

## Tests

Prove 9 module IDs, 52 V48 feature keys, EBITDA/actuals known mappings when verified, and honest empty state for a module missing lineage. Verify an access-restricted payroll/PII field never appears via a module dependency path. Verify driver source redaction remains intact.

## Gate 04

Business users can answer: 'What uses Finance Actuals?' and 'What feeds EBITDA?', with exact source version and an explicit separation between configured consumer links and actual observed data use.


---

<!-- SOURCE: prompts/05_AGENT_TRACE_AND_EVIDENCE.md -->

# PROMPT 05 — Agent View: ACTUAL tool/data access, run replay and verification

Implement truthful Agent View for **Chief of Staff, specialist/module agents and functional agents**. The objective is not to draw a nice imaginary chain: it must establish which capabilities actually ran and which authorized dataset/document/model versions were used for one real agent run.

## Existing sources to reuse

- `auto_ontology/server/agents_registry.py`: registered agent catalog + `ai_agent_run` model invocations (agent_id, tenant_id, actor_id, subject, model, token metrics, timestamp, etc.). A model invocation **does not by itself prove a tool call or read**.
- `auto_ontology/harness/sidekick/crew.py` and `team.py`: selected team members, subtask statuses and emitted `tool_step` events, when present. A UI step summary may be an orchestration trace, not sufficient source-level evidence.
- `auto_ontology/harness/sidekick/tools.py`: `Kit.call` and governed capability `Gateway.invoke`; instrument here or in the capability gateway **after** authorization and **after** the concrete execution has been resolved.
- Existing `sidekick_message`/response-state events, MLflow 3.x / OpenTelemetry where actually available. Preserve compatibility and avoid a second independent 'agent runs' register.
- Existing `predict/lineage.py`: model version target/driver sources and data vintage; do not expose redacted fields to unauthorized staff.

## Proposed event fields / correlations

Introduce typed audit/evidence events where existing storage does not already suffice:

```text
trace_id, parent_span_id, tenant_id, actor_ref, agent_run_id, delegated_agent_id,
capability_id, tool_call_id, start/end, execution_status, policy_decision,
requested_scope, observed_resource_refs[], version_refs[], response_evidence_refs[],
query_fingerprint (not raw SQL), audit_event_ref, error_class (sanitized)
```

`observed_resource_refs[]` must be generated by a successful governed connector/execution path, e.g. `table_id`, immutable `dataset_snapshot`, approved `metric_version`, document ID+version+passage, model version+MLflow run. Do not let LLM text assert its own reads. Log no connection strings/secrets/raw rows, and no PII beyond policy. Use stable event IDs and idempotency on retries.

## Event flow

**User request** → **Chief of Staff chooses agent(s)** → **delegation** → **tool invocation request** → **authorization policy check** → **executed resource access** → **deterministic verification / source refs** → **agent result/draft** → **human decision if any**.

Display **actual tool call** only after execution: `TOOL_SUCCEEDED`, `TOOL_FAILED`, `TOOL_DENIED`, `TOOL_NOT_OBSERVED`. Display **actual dataset access** only with a trustworthy resource reference and result provenance. A tool named `data.sql_read` does not mean every table in the analyst's permission scope was accessed; permissions and actual reads belong in separate panels.

## Per-run replay

- `GET /api/admin/data-ops/flow/agent-runs?...` lists only authorized real runs; select exact `run_id`.
- `GET /api/admin/data-ops/flow/agent-runs/{run_id}/events` returns ordered, timestamped, typed events and evidence references.
- Render sequence status, agent, tool, observed data ref, scope, output artifact, error/denial and verification result. Missing event history → `TRACE_NOT_AVAILABLE` with reason, **never a synthesized 6-step replay**.
- Do not re-execute side-effect tools when the user presses Play; replay is read-only visualization of recorded events.
- A stored result does not imply successful Finance approval or data certification. Keep proposed and accepted actions distinct.

## Agent Studio cross-links

The Flow Explorer may open a registered Agent Studio detail using stable agent IDs, with scoped tools, up to 5 configured skills as currently allowed, data rights, model and feedback. Reuse permissions already enforced in the Agent Studio; no duplicate rights editor here. `View Data Flow` from Agent Studio should deep-link to `view=agent&agent_id=...` (and optionally `run_id`).

## Tests

- 1 run with tool + authorized SQL/table ref → **one observed read** and exact lineage.
- 1 declared tool with no execution → **no observed read**.
- 1 denied call → denial event, no data access.
- 1 replay with missing spans → incomplete trace disclosed, no fabricated nodes.
- Two tenants with overlapping IDs / timestamps → strict partition; a third member with narrower access sees redacted/omitted nodes and evidence.
- Agent proposes but never executes a side effect without the existing human authorization path.

## Gate 05

A real selected agent execution can be traced to its actual tool calls and permitted evidence, or it transparently says why that evidence is unavailable. The replay does not use fake seconds or fake milestones.


---

<!-- SOURCE: prompts/06_API_SECURITY.md -->

# PROMPT 06 — Flow Explorer REST API, authorization and safe exports

Implement a narrow read API integrated into the **existing FastAPI + Next.js proxy/auth architecture**. The endpoint paths below are proposals: first inspect existing routers and route coverage and use an unambiguous namespace that follows repo conventions. Do not create an unrestricted proxy to Dagster, Grafana, MLflow, Postgres or OpenLineage.

## API surface (proposed)

```
GET /api/admin/data-ops/flow/facets
GET /api/admin/data-ops/flow/summary?view=module&module_id=budgeting_fpa&period=...
GET /api/admin/data-ops/flow/graph?view=module|agent|lineage&module_id=...&agent_id=...&subject_id=...&run_id=...&period=...&entity_id=...&depth=...&limit=...
GET /api/admin/data-ops/flow/nodes/{opaque_node_id}?tab=overview|quality|lineage|runs|usage|access
GET /api/admin/data-ops/flow/impact?node_id=...&direction=downstream&max_depth=...
GET /api/admin/data-ops/flow/agent-runs?agent_id=...&cursor=...&limit=...
GET /api/admin/data-ops/flow/agent-runs/{opaque_run_id}/events?cursor=...&limit=...
POST /api/admin/data-ops/flow/export   # filtered graph revision request body
```

JSON schemas are in `BACKEND_API_AND_DATA_CONTRACTS_EN.md`. Implement Pydantic models, OpenAPI examples, JSON schema tests and a typed frontend client. Use actual route names discovered in baseline; do not break existing API consumers.

## Auth and visibility

- Require authenticated session. Reuse tenant resolution and `TenantScope`; authorization must match user role and requested resource, not merely query `tenant_id` or a UI-selected organization.
- For members: either an explicitly authorized read-only subset or 403 for Admin view as policy dictates. For Organization Admin: see only that organization's allowed assets, **not** unrestricted access to sensitive HR/PII or platform secrets.
- All queries include tenant filtering at the data access layer; check object ownership **before** graph expansion, after graph expansion, before resolving modal details and before export. No cross-tenant IDs in errors, counts or cached responses.
- Redact table names, columns, source paths, documents, owner identities and tool arguments when caller lacks permissions. Denied evidence should be represented as a generic hidden/dependency-exists indicator only if policy permits revealing its existence.
- `scope=entity` and `period` filters must be validated against business-unit/entity memberships; do not trust arbitrary filters from the browser.
- Prevent graph disclosure via search suggestions, counts, autocomplete, images, deep links, pagination cursors or ID guessing.
- Secrets, SQL with literals, personal records, document contents and raw ML prompts never enter graph telemetry or logs.
- Server-enforced bounds: `depth` (e.g. 1–5), `limit` (e.g. ≤200 nodes and ≤400 edges), request CPU time, export size, search length, rate limit and cancellation. Chosen values must be justified based on local tests.
- Provenance/policy version and observation timestamp included in API response so stale client caches cannot imply fresh evidence.

## Transaction and cache consistency

- Use consistent `graph_version`/`as_of` for the overview, node detail and export; if a revision cannot be held, return an explicit 'data changed' indicator and refresh client state.
- Add indexes for `(tenant_id, resource_ref, observed_at)` and `(tenant_id, run_id)` only where needed; use repo migration conventions.
- `Cache-Control: private, no-store` for sensitive agent/data graph endpoints, or a demonstrably user+tenant+scope+policy keyed cache that invalidates on revoked rights. Never share cached graph results across users.
- Ensure idempotent event ingestion; repeated tool event or ETL `NO_CHANGE` must not duplicate materializations.

## Status and error contract

- `401` unauthenticated; `403` unauthorized to view; `404` not found or resource hidden; `422` invalid scope/filter; `429` rate limits; `503` data adapter unavailable. Avoid leaking forbidden existence via response variance when appropriate.
- Return machine-readable `coverage` and `warnings`: `SOURCE_NOT_AVAILABLE`, `NOT_VERIFIED`, `LINEAGE_PARTIAL`, `NO_AGENT_EVENTS`, `SLAs_NOT_CONFIGURED`, `INSUFFICIENT_ACCESS`, `ORCHESTRATOR_NOT_CONFIGURED`.
- If a source adapter times out, return verified partial data and an explicit status rather than fake pass or a wholly fictitious route.

## Contract tests

Security tests on every route, including popup/impact/search/export, with overlapping `node_id` and `run_id` across two tenants. Verify redaction for non-predictive staff and HR/payroll. Unit tests for schema stability, pagination, optimistic consistency, denial logs and bounded traversal. Update route-coverage allowlists with justification and behavior tests.

## Gate 06

An authenticated graph client can fetch real, scoped data and drill down securely. A guessed foreign graph node or agent run cannot reveal source names, counts, usage, links or contents.


---

<!-- SOURCE: prompts/07_FRONTEND_INTEGRATION.md -->

# PROMPT 07 — React/Next.js integration of the EXACT Flow Explorer reference

Now that Gates 01–06 produce real API data, integrate the visual reference into the existing Frontier Finance Admin without changing business logic or inventing fake live assets.

## Design fidelity and architecture

- Use `reference/Frontier_Finance_Data_AI_Flow_Explorer.html` and screenshot as design reference; preserve the existing light theme, typography, pill tabs, stage/asset layout, cards, source icons, selected state, curved dependency edges, quality overlay and centered popups.
- **Port the reference into the supported repo React/Next.js stack**; do not paste its global `window.React`, bundled React runtime or giant embedded base64 avatars into production.
- Reuse design tokens and existing `AdminShell`, dialog, dashboard chart, tooltip and agent avatar assets. Do not introduce duplicate React versions or public raw graph data caches.
- Add `Admin → Data Operations → Flow Explorer` in a place consistent with current navigation without removing Metrics, Connections, Zones, Tags, Rules, Sensitive Data, Semantic Input/Compilation, Agent Studio or Predictive Studio. Cross-link from Agent Studio `View Data Flow` and module dashboards where feasible.
- **Centered popup** with tabs `Overview`, `Quality`, `Lineage`, `Runs`, `Usage`, `Access`, using the authorized node detail API. No permanent right sidebar. Focus trap, Escape, click-away when appropriate, restore focus and keyboard navigation.

## View-specific UX

### Module View

- Select any of the nine V48 modules by canonical ID; adapt submodule title if configured, keep `budgeting_fpa` unchanged.
- Draw only real/declared-with-evidence graph nodes. Use collapsed stage groups with counts where appropriate.
- Data quality has distinct `PASS/WARN/FAIL/NOT_RUN/UNKNOWN`; product certification is a **separate badge/state**.
- Show a clean `No traced dependencies yet` state for unsupported modules.

### Agent View

- Select Chief of Staff or specialist; load real runs. Show agent capabilities in *Configured* and real data accesses/tool calls only in *Observed* overlay.
- Replay must select a real run. If none, show `No recorded execution evidence` and disable play; never animate the reference's synthetic timeline as live.
- Preserve avatars (reuse existing `public/agents/studio`), profile links, skill quick preview **maximum 5 agent skills**, no rights escalation from this view.

### Data Lineage

- Select a real metric/product/model and trace from known sources through transformations, verified checks, semantic metric versions and real consumers.
- Compute upstream/downstream impact on server; distinguish confirmed from possible; no purely guessed causal drivers.

## Global interactions

- Search nodes/edges with result highlighting; do not reveal restricted names.
- Zoom controls, scrollable/pannable responsive graph, fit-to-view, keyboard focus, high contrast and reduced motion.
- Period/entity filters are scope-authorized and bound to API; stale revisions show refresh affordance.
- Toggle `Quality`, `Impact` and **evidence type** labels; legends clarify `Observed`, `Configured`, `Candidate`, `Unknown`.
- Exports include only the currently authorized graph revision, clear source/evidence labels and permissions; no raw credentials.
- Vertical Quick Help explains six stages from source→processing→controls→data product→module/metric→AI and notes that declared ≠ observed.
- Responsive layouts 1600 / 1280 / 1024 / 768 / 390. Use a flexible graph canvas not tiny unreadable squeezed columns.

## Loading and errors

Distinguish `loading`, `empty/no evidence`, `permission denied`, `partial coverage`, `adapter unavailable`, `failed`, and `real data`. Do not replace failed API results with mock arrays. An explicit `Demo reference` mode may exist in docs/dev builds only and never appear as live tenant data.

## Tests / QA

Use existing Playwright/Vitest. Cover route/selector changes, modal tabs, focus, quality overlay, impact, run chooser and replay, export, browser back/deep link, permission redaction, data unavailable, mobile and accessibility. Capture before/after screenshots aligned with the repo's visual baseline system. No unreviewed visual regression to Agent Studio or Data Operations nav.

## Gate 07

UI looks and behaves like the approved reference, but every production-facing graph and status comes from the backend evidence contract; no sample metrics or pretend agent runs are visible as operational truth.


---

<!-- SOURCE: prompts/08_TESTS_RELEASE.md -->

# PROMPT 08 — Verification, observability, rollout and completion gate

Deliver the **verified** Flow Explorer, not a slide of alleged test results. Use existing project test/visual QA tooling and a dedicated test tenant/environment where needed.

## Automated test matrix

### Domain/data correctness

- Real Qarnet SAP-sim source → raw/silver/candidate → recorded ETL; `SUCCEEDED` vs `NO_CHANGE`, watermark, checksums, candidate hash, data cutoffs and checks reconcile. Replays do not create duplicate business rows or lineage events.
- Freshness SLA unconfigured → `UNKNOWN/SLA_NOT_DEFINED`, **not** PASS. Failed hard finance checks block certified-publication edge. Product without approval stays candidate even if processing succeeds.
- Contract computed expression without one unambiguous column source → `unknown` edge or explanation, never invented source column.
- Cross-domain exact version refs: Forecast model driver lineage remains pinned and redacted, metrics versions and dashboard usage are accurate.

### Agent evidence

- No false observed access from configured tool list; one actual guarded tool invocation generates one correlated event with run/tool/resource refs.
- Replay ordered from persisted events, read-only (no execution), missing events disclosed, failed/denied tool shown safely.
- Entity/period/customer/user access enforced for every agent and object.

### Security

- 2+ tenant fixture, overlapping IDs; ensure graph, facets, node details, impact, searches, cached responses, replay and export never leak foreign resources. Wrong node ID 404/403 per policy; no names/counts leaked.
- Sensitive HR, salaries, credentials, document passages, prediction driver names to unauthorized staff are redacted or omitted.
- Admin role is not carte blanche to read restricted data; model/tool rights are enforced backend-side.
- No unauthorized changes in Data Ops/Forecast/Agent Studio through graph read APIs.

### UX/QA

- Playwright for all views, all module selectors, node modal tabs, zoom, quality/impact, optional run replay, Quick Help, export and error/empty states.
- Screenshot baselines: at least desktop 1600, laptop 1280, tablet 768, mobile 390; compare with existing Frontier design baseline; evaluate graph overflow, clipping and modal focus.
- Navigation to/from existing Admin, Predictive Studio and Agent Studio still works.

### Performance & operations

- Benchmark 50/100/200 node graph; bounded search/traversal under target latency set by local environment, no N+1 queries and no unbounded O(n²) joins across tenant rows.
- Correlate graph API logs, ETL run IDs, agent run IDs, capability event IDs and trace IDs. Emit metrics: adapter failures, missing evidence, authorization denials, graph latency, cache misses, event ingestion lag, export errors.
- Adapter outage degrades gracefully and surfaces partial-data reasons. Alerts and logs contain no secrets/PII.
- Feature flag release; no silent migrations or scheduler takeover. Document rollback of new route/adapter/feature flag, leaving existing event records intact.

## Manual review and handover

Provide `docs/verification/flow-explorer/08-delivery-report.md` with:

1. Git SHA and effective branch; changed file list; actual migrations with backfill and rollback.
2. Verified source-of-truth map for every link type; schema/API contract versions.
3. Test commands, actual pass/fail counts, known unrelated baseline failures (with evidence).
4. Screenshots at four breakpoints, reviewed visual differences, accessibility checks.
5. Security audit and explicit review of tenant boundary and restricted columns.
6. Coverage matrix: each V48 module, each agent class, data products and observed-vs-configured evidence.
7. Not implemented / blocked items, particularly Dagster/OpenLineage and uninstrumented historical agent runs.
8. Operator guide: how to investigate stale/missing lineage, how to restart a projector, where to view source run IDs, how access revocation propagates.

## Acceptance matrix

| ID | Requirement | Pass condition |
|---|---|---|
| FE-01 | Module View | 9 canonical module IDs; only evidenced links are confirmed |
| FE-02 | Agent View | Real run ID + recorded events, or honest `TRACE_NOT_AVAILABLE` |
| FE-03 | Data Lineage | Reproducible source/metric/product version refs |
| FE-04 | Popup | Six tabs, authorized data, keyboard and focus handled |
| FE-05 | Quality | Real deterministic checks; UNKNOWN is not PASS |
| FE-06 | Impact | Correct bounded traversal with confirmed/possible distinction |
| FE-07 | Security | Zero cross-tenant leaks in all tested endpoints and exports |
| FE-08 | Provenance | Declared vs observed usage never conflated |
| FE-09 | UI | Screenshot and interaction review at desktop/mobile |
| FE-10 | Rollout | Feature flag, no regressions, rollback plan |

**Never label a gate PASS without test evidence.** If the work is partially complete, report this and provide the tested slice, not a false complete implementation.


---

<!-- SOURCE: BACKEND_API_AND_DATA_CONTRACTS_EN.md -->

# Frontier Finance — Data & AI Flow Explorer: Backend and UI Contracts

**Status: PROPOSED IMPLEMENTATION CONTRACT — not yet a deployed API.** Bind it to the active repo's existing conventions after auditing. Everything marked `example` below is illustrative, not a real tenant observation.

## 1. Core principles

1. The graph is a **read model** combining canonical registries and persisted events; it is not the financial source of truth and not itself a workflow approval engine.
2. Separate actual observations from declared dependencies and inferred/candidate links. Never upgrade a declared relationship to observed without execution evidence.
3. Keep three independent kinds of ingestion: transactional ETL, metadata/catalog scan, document ingest.
4. Untrusted outputs (LLM proposals, retrieved documents, user SQL text) do not create certified provenance edges without deterministic verification.
5. Use authorized scopes, source-specific owner and version IDs, bounded traversal, stale/unknown states, and safe redaction.

## 2. Canonical node and edge types

| Node kind | Source of truth (audit actual branch) | Version or run key | Notes |
|---|---|---|---|
| `SOURCE_SYSTEM` | Connections registry | Connection version / source ID | No credentials in graph |
| `SOURCE_ASSET` | Catalog metadata | Database/schema/table/column ID | Catalog scan only, no implied data ETL |
| `DOCUMENT_ASSET` | Harness RAG/source sync | Doc ID + version + ACL | No text exposed unless authorized |
| `PIPELINE` | Business ETL definitions | Pipeline ID + version | Dagster optional adapter |
| `PIPELINE_RUN` | `data_pipeline_run` / orchestrator | Run ID | Observed status and attempt |
| `RAW_ASSET`, `STANDARDIZED_ASSET` | Recorded materializations | Snapshot/batch ref | Must have recorded data vintage |
| `CANDIDATE_DATASET` | Candidate/contract data | Content hash + cutoff | Not necessarily published |
| `QUALITY_CHECK` | Deterministic check engine | Rule version + run/snapshot | State not one global green badge |
| `DATA_PRODUCT` | Product registry (if exists) | Product version + snapshot | Certification separate from materialization |
| `METRIC` | Metric registry | Metric ID + version | Computed mapping can be unresolved |
| `MODULE`, `FEATURE` | V48 canonical catalog | Module/feature ID | Exactly 9/52; no duplicate catalog |
| `DASHBOARD`, `WIDGET` | Existing dashboard/widget registry | dashboard/widget config/version | Declared vs observed separate |
| `PREDICTION_MODEL` | Predictive registry | Model version + dataset/run | Backtest not official forecast |
| `AGENT` | Chief of Staff team / Agent Registry | Agent stable ID | Configured tools ≠ executed tools |
| `AGENT_RUN` | `ai_agent_run` / Chief of Staff run | Agent run/correlation ID | Legacy history may be incomplete |
| `TOOL_INVOCATION` | Capability gateway execution event | Invocation ID | Must be persisted on execution |
| `OUTPUT_ARTIFACT` | Chat answer/report/dashboard draft | Artifact ID + version | Draft != published or approved |
| `WORK_DECISION` | Work/approval runtime | Decision ID + approved version/hash | Human authority only |

Edge relation examples: `EXTRACTS_FROM`, `MATERIALIZES`, `STANDARDIZES`, `CONTAINS_CANDIDATE`, `VALIDATED_BY`, `CERTIFIED_AS`, `DEFINES_METRIC`, `DECLARED_CONSUMER`, `OBSERVED_CONSUMER`, `MODULE_HAS_AGENT`, `DELEGATED_TO`, `INVOKED_TOOL`, `OBSERVED_READ`, `USES_MODEL`, `CITES`, `PRODUCED`, `SUBMITTED_TO_WORK`. Add only when source evidence supports them. Never treat SHAP/correlation as causal evidence.

## 3. Required evidence and status vocabulary

### Evidence classes

- `observed_execution` — persisted pipeline materialization, connector access, tool execution, or agent run event.
- `observed_data_access` — actual authorized resource read, correlated to executing tool/run.
- `declared_config` — mapping/allowed tool/contract/module consumer configured but not necessarily executed.
- `derived_from_definition` — a verifiable interpretation of a versioned SQL binding or metric definition; include method.
- `candidate_proposal` — AI or human proposed but not approved/observed.
- `not_verified` — source exists but there is no enough evidence to assert the link.

### Independent status dimensions

`processing_status`: `SUCCEEDED`, `NO_CHANGE`, `RUNNING`, `FAILED`, `CANCELED`, `NOT_RUN`, `UNKNOWN`.

`quality_status`: `PASS`, `WARN`, `FAILED`, `QUARANTINED`, `NOT_RUN`, `NOT_APPLICABLE`, `UNKNOWN`.

`certification_state`: `DRAFT`, `BUILDING`, `BLOCKED`, `VALIDATED`, `CERTIFIED`, `STALE`, `DEPRECATED`, `RETIRED`, `NOT_APPLICABLE`, `UNKNOWN`. If the repo has an existing enum, map without changing its meaning.

`evidence_state`: `OBSERVED`, `DECLARED`, `PROPOSED`, `PARTIAL`, `UNKNOWN`, `REDACTED`.

`link_confidence`: prefer no numeric confidence. Use `confirmed` for direct/verified evidence, `possible` for explicitly derived candidates, `unknown` otherwise, plus reason and provenance.

**Never**: a color from the illustrative HTML must not become an API-reported operational status.

## 4. Proposed GraphNode JSON

```json
{
  "id": "opaque-node-id-example",
  "kind": "CANDIDATE_DATASET",
  "label": "Finance Actuals (candidate)",
  "subtitle": "Contract pl_actual",
  "stage": "DATA_PRODUCTS",
  "owner": {"user_id": null, "display_name": null, "unassigned_reason": "not_configured"},
  "resource_ref": {"source_type": "finance_data_contract", "source_id": "pl_actual", "version": null, "snapshot_id": null, "content_hash": null},
  "scope": {"entity_ids": [], "period_from": null, "period_to": null, "currency": null, "unit": null},
  "processing_status": "UNKNOWN",
  "quality_status": "UNKNOWN",
  "certification_state": "UNKNOWN",
  "evidence_state": "DECLARED",
  "last_observed_at": null,
  "reasons": ["No verified data-product publication record"],
  "available_tabs": ["overview", "quality", "lineage", "runs", "usage", "access"]
}
```

Nulls in this contract are intentional. Do not prefill fictitious values from the UI reference.

## 5. Proposed GraphEdge JSON

```json
{
  "id": "opaque-edge-id-example",
  "from": "opaque-node-1",
  "to": "opaque-node-2",
  "relation": "DERIVED_FROM_DEFINITION",
  "evidence_class": "derived_from_definition",
  "certainty": "confirmed",
  "evidence_refs": [{"kind": "metric_definition", "id": "opaque-ref", "version": "v1"}],
  "first_observed_at": null,
  "last_observed_at": null,
  "effective_at": null,
  "missing_evidence_reason": null,
  "redacted": false
}
```

Key difference: **an edge can be confirmed as an approved definition but never observed in a specific execution**. Expose both facts separately; do not convert `derived_from_definition` to `observed_data_access`.

## 6. Proposed graph response

```json
{
  "view": "module",
  "scope": {"module_id": "budgeting_fpa", "entity_ids": [], "period": "FY2026", "data_as_of": null},
  "graph_version": "opaque-hash-or-revision",
  "as_of": "2026-11-19T00:00:00Z",
  "coverage": {
    "source": "mixed_verified_and_unverified",
    "traces_available": false,
    "orchestrator": "NOT_CONFIGURED",
    "quality_coverage": "PARTIAL",
    "certification_coverage": "UNKNOWN"
  },
  "nodes": [],
  "edges": [],
  "summary": {
    "node_count": 0,
    "edge_count": 0,
    "observed_node_count": 0,
    "unverified_links": 0
  },
  "warnings": [{"code": "NO_EVIDENCE_YET", "message": "No verified lineage is available for this scope"}],
  "pagination": {"cursor": null, "has_more": false}
}
```

The `as_of` value above is just a JSON shape example; real responses must compute it from the actual read model or record that no observation time is known. A graph with zero nodes must not claim proven success.

## 7. API endpoint contracts

`GET /api/admin/data-ops/flow/facets`:
- authorized lists of modules, metric/product IDs, agent IDs, run IDs, entity/period options, available adapter states and filters.
- no cross-tenant autocomplete or counts.

`GET /api/admin/data-ops/flow/summary`:
- bounded counts by evidence state, quality state, module, agent and current filter; counts reflect only visible authorized nodes.

`GET /api/admin/data-ops/flow/graph`:
- `view=module|agent|lineage`, module/agent/metric/product/snapshot/real-run ID, scope/cutoff, bounded depth, evidence filter and cursor.
- response `GraphResponse` above.

`GET /api/admin/data-ops/flow/nodes/{node_id}`:
- selected node + tab (`overview`, `quality`, `lineage`, `runs`, `usage`, `access`), owner, current status, provenance/lineage refs and action links; only authorized content.
- `Runs`: actual run references; `Usage`: declared vs observed consumer links; `Access`: **rights and scope**, not actual access unless evidence exists.

`GET /api/admin/data-ops/flow/impact?node_id=...`:
- bounded upstream/downstream graph; each affected target identifies `confirmed` / `possible` / `unknown`, reason, severity if independently verified, and source change/run if applicable. The impact graph does not infer business loss dollars from missing data.

`GET /api/admin/data-ops/flow/agent-runs` and `.../{run_id}/events`:
- chronologically ordered executed events, record source and trace completeness; no fake replay steps.

`POST /api/admin/data-ops/flow/export`:
- request graph_version + filters + allowed format; server reconstructs the **same authorized view** from source of truth; output includes provenance labels and redactions.
- refuse an out-of-date revision or return explicit revision mismatch.

## 8. Event schema and runtime hooks

An **observed agent tool invocation** event minimally includes:

```json
{
  "event_id": "opaque-unique-id",
  "trace_id": "opaque-trace",
  "agent_run_id": "opaque-agent-run",
  "tenant_id": "server-derived-only",
  "actor_ref": "server-derived-user",
  "agent_id": "cos.variance_commentary",
  "capability_id": "data.sql_read",
  "event_type": "TOOL_SUCCEEDED",
  "started_at": null,
  "completed_at": null,
  "requested_resource_refs": [],
  "observed_resource_refs": [],
  "result_evidence_refs": [],
  "query_fingerprint": null,
  "policy_decision_ref": null,
  "failure_class": null
}
```

Implementation MUST populate and validate `observed_resource_refs` from the actual invoked adapter **after** policy and execution. An empty list means **no confirmed asset access**, not implicit full access. Denied calls have no confirmed read edge. Dataset query hashes never reveal SQL literals.

## 9. Authoritative sources / integration mapping

| Required field | Existing likely source | Missing/unverified concern |
|---|---|---|
| Tenant scope | `server/scope.py`, `tenancy.py` | Additional object-level policy may be required |
| Source name/type | `server/connections/`, catalog | Credentials must never be exposed |
| Catalog structure | `ingestion_service/ingest.py`, catalog DAL | Metadata ≠ materialized financial data |
| Qarnet ETL run | `auto_ontology/data_ops/etl.py` `data_pipeline_run` | POC only for GL; not a broad ERP pipeline |
| Finance checks | `modules/budgeting_fpa/engine`, `server/fpa/controls.py`, ETL check JSON | Verify check/snapshot correspondence before PASS |
| Metric lineage | `server/metrics/lineage.py` | Computed/ambiguous source columns unresolved |
| Prediction driver lineage | `server/predict/lineage.py` | Existing role-based redaction must persist |
| Module / feature IDs | `modules/_platform/catalogue.yaml` | 9/52 canonical; keep IDs |
| Agent catalog & runs | `server/agents_registry.py`, `ai_agent_run` | Records model invocation, not every tool/data read |
| Chief of Staff execution | `harness/sidekick/crew.py`, `tools.py` | Persist and correlate tool/resource refs if missing |
| Tool authorization | Harness gateway / `ServerContext` | No new bypass path |
| Work decisions | Existing Work store / approval events | Approval always a human decision; version pinned |
| Document retrieval | Harness RAG / doc ACL store | Private passages and versions masked |
| Orchestration | Python ETL; Dagster optional | Runtime status NOT_CONFIGURED if absent |

## 10. Data model / migrations (design proposal)

First try **read-through + bounded caching** via the existing system; if it cannot meet run history, stable edge provenance or performance, propose a small Postgres read model such as:

- `flow_object_index(tenant_id, object_uid, kind, source_type, source_ref, version_ref, metadata_masked, last_seen_at)`;
- `flow_relation_index(tenant_id, relation_uid, from_uid, to_uid, relation, evidence_class, evidence_ref, recorded_at, valid_from, valid_to)`;
- `flow_observation(tenant_id, event_uid, run_ref, object_uid, event_type, observed_at, evidence_ref, status)`;
- `capability_access_event(tenant_id, invocation_id, agent_run_ref, capability, resource_ref, resource_version, policy_ref, status, observed_at)` only if current audit/event infrastructure lacks equivalent fields.

Do not create a second copy of GL amounts, documents, salaries, model artifacts or source secrets. Database constraints must enforce tenant and idempotency keys. Prefer migrations under the repo's approved path, and one owner for each event. No request-time DDL. TTL/retention and deletion/revocation behavior should be explicit. If you can reuse existing event tables, do that instead.

## 11. Practical frontend mapping

| Reference control | Production behavior |
|---|---|
| Module View selector | `facets.modules` → `/graph?view=module&module_id=...` |
| Agent View selector | `facets.agents`; select actual run before replay |
| Data Lineage selector | `facets.metrics/products`; pinned version |
| Quality toggle | Show real `quality_status` vs unknown; no fake passes |
| Impact | `/impact`, confirmed/possible display |
| Node click | `/nodes/{id}` → centered popup, six tabs |
| Runs tab | Real source/agent run IDs and sanitized events |
| Access tab | Effective policies; not proof of actual reads |
| Search | Filter authorized node labels only |
| Export | Server-side re-authorized, version-aware export |
| Quick Help | Vertical explanatory six-stage journey |
| Empty state | No evidence/not configured, not invented graph |

## 12. Completion invariant

A valid live graph is allowed to be **small**. A tiny, source-backed path with accurate controls is preferable to a fully populated graph using made-up source connections, invented agent observations or synthetic success states.
