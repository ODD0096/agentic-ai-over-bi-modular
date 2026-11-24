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
