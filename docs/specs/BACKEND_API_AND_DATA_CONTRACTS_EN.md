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
