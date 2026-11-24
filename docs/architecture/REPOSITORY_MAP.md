# Repository map — the outline's target tree and where each part lives today

The master outline §19.1 gives a logical target tree and says **do not move everything at once**; §19.2 keeps the root
`auto_ontology/` path until a safe compatibility migration. So nothing below has been moved: this map says where each
target part lives now, so new work lands in the right place and a later migration is a list, not a search. Status words
as in [REQUIREMENT_TRACEABILITY.md](REQUIREMENT_TRACEABILITY.md).

| Target (outline §19.1) | Lives today | Status |
|---|---|---|
| `apps/web` | `frontend/` (Next.js 16) | exists, not moved |
| `apps/api` | `auto_ontology/server/` (FastAPI) | exists, not moved |
| `apps/worker` | background workers inside the API process (`packs/refresh.py`, `work/runtime.py`, schedulers); `workers/automl/` | partial |
| `apps/ingestion` | `ingestion_service/`, `auto_ontology/connectors/` | exists, not moved |
| `packages/design-system` | `.claude/skills/frontier-design-system/`, `frontend/app/globals.css`, `docs/design/references/manifest.yaml` | partial |
| `packages/app-shell` | `frontend/common/NavRail.tsx`, `AppTopBar.tsx` | exists, not moved |
| `packages/dashboard-system` | `frontend/components/packs/` (`PackDashboard`, `DashboardSwitcher`, `PackAnalysis`) | exists, not moved |
| `packages/widget-system` | `frontend/components/widgets/`, `auto_ontology/server/widgets/` | exists, not moved |
| `packages/admin-ui` | `frontend/components/admin/` (`AdminShell`) | exists, not moved |
| `packages/module-sdk` | `modules/_platform/` (registry, contract, catalogue) | partial |
| `packages/contracts` | `auto_ontology/server/ai_governance/contracts.py`, generated OpenAPI in `docs/openapi` | partial |
| `modules/<9 business modules>` | `modules/budgeting_fpa/` and industry folders; the nine are catalogued in `modules/_platform/catalogue.yaml` | 8 of 52 features partly built |
| `capabilities/finance, prediction, simulation, optimization` | `auto_ontology/server/{fpa,predict,simulation,optimization}/`, `modules/budgeting_fpa/engine/` | exists, not moved |
| `capabilities/bi_diagnostics` | `baseline/diagnostics.py` | partial |
| `capabilities/chief_of_staff` | `auto_ontology/server/chat/`, `auto_ontology/harness/`, `agents_registry.py` | partial (no Deep Agents) |
| `capabilities/work`, `reporting` | `auto_ontology/server/work/`, `auto_ontology/server/packs/reports.py` | exists, not moved |
| `capabilities/sandbox_execution`, `platform/sandbox_control_plane` | — | absent (roadmap P2) |
| `platform/tenancy, identity, admin` | `auto_ontology/server/tenancy.py`, `identity.py`, `packs/admin.py` | exists, not moved |
| `platform/ontology, metrics, knowledge` | `auto_ontology/semantic/`, `auto_ontology/server/metrics*`, `auto_ontology/harness/rag/` | exists, not moved |
| `platform/governance` | `auto_ontology/server/ai_governance/` | exists, not moved |
| `platform/observability` | MLflow (`server/predict/tracking.py`) | partial (no OpenTelemetry) |
| `platform/data_products`, `evidence` | — / evidence inside `server/work/` | absent / partial |
| `integrations/llm, embeddings` | `auto_ontology/utils/model_config.py` (keys from env) | partial (no provider admin) |
| `integrations/databases, enterprise_systems` | `auto_ontology/connectors/` | exists, not moved |
| `integrations/document_sources, media` | — | absent (roadmap P3) |
| `deployments/local-compose` | `docker-compose.yml` (project name pinned to `auto-ontology`) | exists, not moved |
| `deployments/helm` | `helm/auto-ontology/` | exists, not moved |
| `deployments/opentofu-or-terraform`, `sandbox-policy` | — | absent |
| `data_demo/` | `data_demo/`, `data_snapshot/` | exists |
| `tests/e2e`, `tests/visual` | `e2e/tests/` (visual baselines in `e2e/tests/__screenshots__/`) | exists, not moved |
| `tests/contracts, integration, security, agent_sandbox, performance` | per package `*/tests/` | partial; no sandbox or load tests |
| `docs/product` | [`docs/product/`](../product/), sources in [`docs/specs/`](../specs/) | set up 18 Nov 2026 |
| `docs/architecture, design, adr, review, verification` | `docs/<same>` | exists |
| `docs/security`, `docs/operations` | [`docs/security/`](../security/), [`docs/operations/`](../operations/) | set up 18 Nov 2026 |

## Planned Harness V3.1 upgrade — implementation ownership map

**Source of target contracts:** [Agent Harness V3.1 Technical Upgrade](HARNESS_V3_UPGRADE_IMPLEMENTATION.md), [current ROADMAP](../../ROADMAP.md) and [technical index](README.md). The upgrade is **planned**: do not mistake current sidekick files for completed notification, Brain or artifacts service.

| Owner area | Code to reuse | Upgrade delta / target |
|---|---|---|
| Sidekick / Deep Agents | `auto_ontology/harness/sidekick/{agent,team,crew,tools,only_tools,steps,trace}.py`, `harness/state.py` | Context/mode selection, approved on-demand skills and dynamic restricted toolsets, true execution/provenance |
| Gateway and business policy | `auto_ontology/harness/{gateway,contracts,identity}.py`, tenant module and Work permissions | Effective tenant+module+entity/BU+classification+action scope, mandatory audit for material actions |
| Company Brain / knowledge | `auto_ontology/semantic/`, `server/metrics/`, `harness/rag/` | Unified certified object/value resolver, source/approval refs, no unauthorized search leakage |
| Finance | `server/fpa/variance.py`, `model.py`, `forecast.py`, `server/predict/`, `modules/budgeting_fpa/engine/` | P0/P1 corrections and typed source/version checked finance reads |
| Workspace and Work | `frontend/components/fpa/`, `modules/budgeting_fpa/processes/WS01–WS09`, `server/work/` | Genuine module finance step UI, stage gates, process ownership; no generic chat start |
| Artifacts / Opus 5.5 | `server/packs/{designed,deck,reports}.py` | Reuse Designed Deck; native PPTX verify, versions, conversation linkage, notifications |
| Personalization + observability | `server/ecl_dashboard/personal.py`, `sidekick/proposals.py`, `sidekick/trace.py`, MLflow | Opt-in memory, durable trace/OTel, separate telemetry and product metrics |

**No mass relocation:** retain current source paths, logical module separation and compatibility; add adapters/contracts as tested slices rather than building parallel runtimes.


## V3.1 architecture handoff — Company Brain, modular access and telemetry

The normative target is [Company Brain as Business Truth / Modular Platform & Access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md). Existing code must remain modular; do not move packages all at once.

| Proposed area | Current code | Missing integration (planned, NOT implemented here) |
|---|---|---|
| Canonical business modules | `modules/_platform/catalogue.yaml`, `registry.py`, `modules/<id>/module.yaml` | Preserve 9 module IDs; map cross-cutting Predictive/BI/ontology capabilities explicitly, no double catalog |
| Per-user module entitlements / CFO/Admin | `server/tenancy.py`, `server/packs/admin.py`, `server/work/permissions.py` | Explicit multi-module grants for ordinary users, CFO + Org Admin all-enabled exceptions, shared effective authorization incl. data scopes/actions |
| Certified Company Brain | `auto_ontology/semantic/`, `server/metrics/`, `harness/rag/`, module data contracts | Certified business object/metric/evidence resolver, typed source lineage, versioned graph, policy-aware APIs for all agents |
| Module publishing | `server/work/store.py` outbox/decisions, `server/predict/store.py`, `server/fpa/` | Governed business events, idempotent source→Brain projection, conflict/staleness and certification lifecycle |
| Product metrics & raw telemetry | Model MLflow integration + partial tracing | Separate product analytics / telemetry DB or isolation schema, privacy/retention/access, no general Company Brain indexing |
| Shared AI access | `harness/sidekick/`, `harness/gateway.py` | Brain-first scoped discovery, module-entitlement constrained tools, no second business ledger inside the chat |

See [V3 Harness](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) and [V3 eval release gates](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).
