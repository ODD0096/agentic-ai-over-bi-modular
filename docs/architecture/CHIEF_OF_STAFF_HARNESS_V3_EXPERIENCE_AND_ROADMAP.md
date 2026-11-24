# Frontier Finance — Chief of Staff & Agent Harness V3
## Ten User Experiences, Architecture, Open-Source Reuse, User Memory, Observability and Roadmap

**Design date:** 20 November 2026  
**Status:** TARGET ARCHITECTURE / PROTOTYPE; not a claim that all capabilities are deployed  
**Repository baseline reviewed:** [`c33e683a58202b4e123a9be43c0a71751f928a68`](https://github.com/ayoubse/Agentic-AI-over-BI/commit/c33e683a58202b4e123a9be43c0a71751f928a68)  
**UI prototype:** delivered separately as `Frontier_Finance_Chief_of_Staff_V3_10_Experiences.html` (self-contained, interactive, synthetic mock data, no live API)  
**Architecture continuity:** [existing Agent & Capability Architecture](AGENT_CAPABILITY_ARCHITECTURE.md), [Predictive Engine Review](../reviews/2026-11-20-predictive-forecasting-engine-review.md), [Three-Statement Review](../reviews/2026-11-20-financial-planning-three-statement-engine-review.md), [Variance Review](../reviews/2026-11-20T1655Z-variance-engine-review.md).  
**Prior context:** user-provided `Onderzoek Harness Engineering.txt` (Personal AI Sidekick & Agent Harness v2.0, 8 Nov 2026), `Onthouden Voor FP&A V3.txt` (D1 Executive Overview V4 UX feedback), and Frontier Finance architecture discussions. User-supplied source files are design context, not independently executed tests.

> **Source-of-truth distinction:** This document records *project-level architectural decisions and proposed work*. It is **not** ChatGPT account memory, a persistent user profile, or a production authorization. Personal memory in the Frontier Finance product must be consented to and stored under a proper per-user/tenant policy.

---

### Engineering handoff — proposed V3.1 upgrade (not all implemented)

The implementation-oriented companion is [Agent Harness V3.1 Technical Upgrade](HARNESS_V3_UPGRADE_IMPLEMENTATION.md); the [technical documentation index](README.md) establishes ownership and source precedence. Use the [root finance-first roadmap](../../ROADMAP.md) for **actual build order**: independent Variance and Forecasting financial correctness first, minimum Company Brain module/security contracts in parallel, then advanced agent experiences. All **ten examples** below are preserved as product acceptance journeys; they are not evidence the full backend and V3 interactions already run.

**Strict reuse:** Deep Agents + LangGraph + checkpointing, Gateway + restricted tools, Work Engine and **Opus 5.5**. No generic budget-cycle chat start, no automatic Company Brain certified writes from chat, no per-business-module physical DB requirement, and no fabricated result/notification/artifact. Ordinary users see assigned modules; CFO/Org Admin see enabled modules but cannot bypass data classifications and approvals.


## 1. Executive decisions

1. **Keep Deep Agents and LangGraph** for Chief of Staff and genuinely exploratory investigations. Do not add a second autonomous-agent framework.
2. **One Chief of Staff**, one *logical* intelligent domain per product module, and a shared **Capability Registry/Gateway**. A module is not an always-running separate LLM.
3. **Four execution types** are first-class: `DIRECT`, `AI_FUNCTION`, `WORKFLOW`, `AGENT`.
4. **Business action verbs** are distinct: `READ`, `CALCULATE`, `RUN_FORECAST`, `SIMULATE`, `DRAFT`, `SAVE`, `SUBMIT`, `APPROVE`, `PUBLISH`, `SCHEDULE`, `DELETE`. A read must never silently write.
5. **Financial engines and governed metrics** own numbers. LLMs explain or investigate; they cannot declare their own numeric output official.
6. **Skills are versioned instructions**, loaded on demand. **Tools are governed callable adapters.** A skill may never grant a capability permission.
7. **Dashboards, workbenches, chat and Workspaces** are equal entry points. Normal dashboard loads and scenario sliders do not require a chat agent loop.
8. **Human questions, choices, reviews and approval gates** are first-class persistent interrupts; user interaction is optional when requirements are already sufficient.
9. **Artifact Service** produces real editable PowerPoints and other files, with narrative planning, source tie-out, rendering, review, and versioned delivery. Existing chat-export is distinct.
10. **Audit and observability are different**: mandatory transaction-linked audit for material actions, best-effort operational traces/MLflow/OTel for diagnostics.
11. **User Memory & Personalization is a specific roadmap workstream, not a vague LLM feature**; extend the existing `memory_personal`/`memory_business` and Sidekick Keep/Discard architecture.
12. **Execution Tree reflects what happened**: real capability/engine/AI/workflow/approval/artifact nodes, not fictional avatars. Only actual autonomous agents appear as agent nodes.

**Golden principle:** The Chief of Staff chooses *how* to help; the user's **module entitlements** and finance policies determine *what* can be done; the **Company Brain is the certified enterprise business truth and agent-discovery layer**, grounded in owner-module source records. Source references and versioned approvals establish *why a result can be trusted*.

**Current architecture decision (V3.1, 21 November 2026):** [Company Brain / Modular Platform / Access ADR](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) is normative for **ontology-as-business-truth, nine independently owned business modules, explicit user module assignment, CFO & Org Admin all-enabled-module exceptions, and separate telemetry/product-metrics storage**. Older language that calls ontology "only a dictionary" or makes raw database access the agent's default entry point is superseded.

### Budgeting & FP&A Workspace visual/functional reference — user screenshots 21 November 2026

**Normative module-specific UX reference:** [Budgeting & FP&A — Nine Workspace Blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md) documents the user-supplied workflow-card/timeline and five-step creation wizard screenshots, **nine existing WS1–WS9 templates**, exact stage roles and approval milestones, current source files, and **20 proposed FPWS acceptance tests**. The Budgeting & FP&A **Workspace is the process owner**, not the Chatbot. Existing `modules/budgeting_fpa/processes/WS01...WS09` and `frontend/components/fpa/Wizard.tsx`/`WorkspacePanel.tsx` must be reused; most YAML stage input forms remain generic notes and need real finance widgets and hard controls. CFO/Admin module entitlements, data scopes, Company Brain publication and durable status apply. Avoid conflating **WS** workflow templates with W01–W07 process contracts.


## 2. Logical system architecture — modular business platform with Company Brain

```mermaid
flowchart TD
    DASH["Dashboards / KPI Cockpit"] --> API["Module API + authorized metrics"]
    WS["Budgeting / Predictive / Treasury / other Workspaces"] --> API
    CHAT["Chief of Staff / Contextual AI"] --> HAR["Deep Agents + LangGraph Harness"]
    ART["Reports / Artifacts / Work"] --> API
    ADMIN["Admin: Users + Module Grants + Governance"] --> ACCESS["Module entitlement + data/action policy"]
    API --> CAP["Business capability contracts + Gateway"]
    HAR --> BRAIN["Company Brain API: certified business objects + KPI semantics + evidence"]
    HAR --> CAP
    ACCESS --> CAP
    ACCESS --> BRAIN
    CAP --> FIN["Module Engines + Workflows + Opus Artifact Engine"]
    FIN --> STORES[("Domain Stores: FP&A, Predictive, Work, Documents, Artifacts")]
    STORES -->|"Audited versioned publication events"| PROJ["Governed Company Brain projection"]
    PROJ --> BRAIN
    BRAIN --> API
    BRAIN --> CAP
    API -.-> TELEMETRY[("Separate product analytics / telemetry DB")]
    HAR -.-> TELEMETRY
    CAP -.-> AUDIT[("Mandatory audit ledger")]
    FIN -.-> AUDIT
```

**Module-first, not chat-first:** Dashboards and Workspaces access authorized module APIs directly; they never require an LLM router for ordinary operations. Every agent uses **Company Brain** as the shared discovery and business-grounding entry point, then governed tools for engine calculations or explicitly authorized actions. **Company Brain owns certified business meaning and knowledge** while module databases remain the durable transaction/value systems of record. Raw telemetry, product usage and LLM spans use independent stores with independent retention and ACLs. CFO and Org Admin automatically see tenant-enabled modules; other users need explicit module assignment, with financial scope and action gates still enforced.

This diagram is a **target design**; the unified Company Brain serving layer and default-deny module membership policy are not yet fully implemented.


### 2.1 Eight shared Harness Capabilities retained from v2

| Capability | Requirement in V3 |
|---|---|
| 1. Understand & Personalize | Intent, authorized context, user preferences, screen context |
| 2. Plan & Orchestrate | Choose mode, available capabilities and dependency DAG |
| 3. Delegate & Execute | Restricted tool invocation, guarded investigators and workers |
| 4. Manage Context & State | Compaction, thread checkpoints, data versions, memory retrieval |
| 5. Verify & Govern | Mathematical tie-outs, source proofs, scopes, policy and human gates |
| 6. Deliver & Collaborate | OpenUI, interactive results, artifacts, reviews, tasks and Workspaces |
| 7. Observe & Evaluate | OTel, MLflow GenAI, audit linkage, latency, cost and quality |
| 8. Improve & Adapt | Feedback, regression/evals, controlled prompt/skill releases |

These are **platform services, not eight agents**.

### 2.2 Runtime building blocks and data boundaries

- **Orchestrator**: `auto_ontology/harness/sidekick/agent.py` — retain `create_deep_agent`, checkpoint, thread ownership and user resumption.
- **Specialists**: `sidekick/team.py`, `sidekick/crew.py` — preserve specialist identities only for actual autonomous investigations. Add structured contract, bounded DAG and citations; do not launch agents for simple reads.
- **Tool adapters**: `sidekick/tools.py`, `sidekick/capabilities.py` — add typed finance/artifact/memory tools; keep business identity server-side.
- **Gateway**: `harness/gateway.py`, `harness/contracts.py`, `harness/runtime.py` — enforce per-object authorization, schema versions, side effects, idempotency, timeouts, control results and audit events.
- **Skills**: current `modules/{id}/skills/*.md`, `server/packs/library.py`, `sidekick/team.py` — use read-only skill delivery with approved skill ID/version/hash; do not enable general filesystem/shell to load a skill.
- **Personal memory**: `server/ecl_dashboard/personal.py` (`memory_personal`, `memory_business`), `sidekick/proposals.py` and `memory.read`. **Extend, not duplicate.**
- **Business truth**: **Company Brain / Ontology** is the **canonical certified business knowledge and semantic serving layer** for every authorized agent and cross-module read. Module/ERP/FP&A/Predictive/Work databases preserve the authoritative source transaction and result version underneath; certified Brain objects link or materialize verified facts without replacing the original ledger. Personal memory and raw telemetry never substitute for business truth.
- **Workflows**: current Work engine and W01–W07; preparing a process is not permission to approve/publish it.
- **Artifacts**: `server/packs/deck.py`, `server/chat/export.py`, `packs/library.py` plus a proposed `artifact.*` service. Conversation export is not authored boarddeck generation.
- **UI**: current dashboards, Analyze popups, AgentWorkspace and OpenUI; generalize to a mixed-type Execution Tree.
- **Audit/Observability**: existing capability calls, `sidekick_tool_call` and Work audit; MLflow GenAI + OpenTelemetry is the target cross-layer instrumentation.

---

## 2.3 Workspace-owned processes, persistence and ontology projection — REQUIRED

### Core decision: execution ownership, persistence, and retrieval are separate

The primary entry and owner of a structured finance workflow is its **module Workspace** (e.g., Budgeting & FP&A), not the Chief of Staff conversation. Each step may invoke DIRECT engines, AI_FUNCTIONs and even a bounded AGENT, but these are **workers/subservices** in that process, not the source of truth for its state. The **Work/FP&A process databases** own transitions, artifacts, review decisions, evidence and output versions. The **Company Brain / Ontology is the central certified business truth layer** (canonical definitions, governed business objects, business facts and relationships) through which agents discover and read organizational information. Source modules remain responsible for their persisted transactions and exact numeric values; Company Brain contains authoritative certified representations and versioned provenance rather than an uncontrolled second ledger. The Chief of Staff may read and explain authorized process outcomes or deep-link the user to a Workspace, but it must never maintain a parallel private process result store.

```mermaid
flowchart TD
    USER["User enters Budgeting & FP&A Workspace"] --> UI["Workspace UI: setup, submissions, approvals"]
    UI --> WORK["Work Engine: durable process + state"]
    WORK --> ENGINES["Finance engines / bounded AI / specialist investigation"]
    ENGINES --> VERIFY["Verification and human approval gates"]
    VERIFY --> STORE["Authoritative results: FP&A / Work / Forecast / Artifact stores"]
    STORE --> SEM["Ontology projection: typed business objects + versioned relationships"]
    STORE --> UI
    SEM --> UI
    STORE --> CHAT["Chief of Staff: authorized read and explanation"]
    SEM --> CHAT
    WORK --> AUDIT["Audit ledger / outbox / traces"]
    STORE --> AUDIT
```

### Storage rules for outcomes

| Output or information | Canonical persistence | Ontology role | Reuse / visibility |
|---|---|---|---|
| Workflow stages, tasks, owner assignments, approval choices | Work PostgreSQL: process/step/work-item/decision and audit tables | Link typed `Process`, `Step`, `Decision`, `Owner`, `Source` nodes | Workspace stage tracker, audit, authorized reports |
| Budget submissions and official approved plan | FP&A planning store / relevant versioned finance tables | Link `BudgetVersion`, `Entity`, `Period`, `KPI`, `Approval`, `SourceVersion` | FP&A workspace, dashboards, Chief of Staff read |
| Forecast run and forecast quality | Predictive store / MLflow metadata as appropriate | Reference forecast/model/run/metric identities, provenance | Predictive workspace, FP&A and reporting |
| Scenario preview | Temporary bounded calculation result or expressly saved scenario version | Draft scenario relationship **only if persisted**; never imply official | Scenario workspace; explicit save/submit if authorized |
| Investigation findings and AI commentary | Versioned investigation/case result or message/briefing store with verification status and evidence | Optional typed `Finding`, `Claim`, `Evidence` relationships if governed and published as reusable knowledge | Investigation workspace, reports, controlled chat reuse |
| PowerPoint, PDFs, spreadsheets | Existing file/export/artifact store; conversation-to-artifact metadata link | Reference the artifact, version and source lineage, not binary content | Conversation Artifacts + global Exports |
| Ad hoc chat answer | Conversation message store and source/run refs | **Not automatically an ontology fact** | Conversation history; formalization requires explicit governed action |
| Personal user preference | Existing per-user memory store with consent | No business fact write to ontology | Approved personalization, separate privacy lifecycle |
| Company Brain certified business truth | Versioned ontology/semantic store, object registry and source-backed certification | **Authoritative enterprise business read model:** KPI definitions, business objects, certified facts, evidence and relationships | Primary discovery/grounding for authorized agents, dashboards, workspaces and reports |

A published value becomes **certified Company Brain business truth** only after the owner module has persisted the valid business version and the projection/serving contract has verified its source. The original immutable value remains in the module's finance/forecast store, while the Company Brain can serve the certified value or a guarded reference with precise provenance. **Reference or safely materialize certified facts; never create competing ungoverned copies.** Projections are idempotent, versioned, access-controlled and freshness-aware.

### Persisted result contract (proposed)

```yaml
result_id: "result-0001"
tenant_id: "authorized-tenant"
owner_workspace: "budgeting_fpa"
process_id: "pc-0001"
step_id: "st-000001"
result_type: "budget_version | variance_result | finding | commentary | artifact"
status: "DRAFT | VERIFIED | APPROVED | PUBLISHED | REJECTED | STALE"
business_object_ref: "approved-object-id"
business_object_version: "version-identifier"
metric_refs: ["metric-id"]
source_snapshot_refs: ["pinned-source-id"]
verification_receipt_ref: "verification-record-id"
decision_ref: "approval-record-id-if-applicable"
actor_ref: "server-authenticated-principal"
created_at: "UTC-timestamp"
ontology_object_ref: "optional-projected-object-id"
run_id: "traceable-execution-run-id"
```

The contract is illustrative; implement typed schemas and reuse existing IDs/tables. A persisted result is not automatically **approved** or **published**; state changes require the corresponding business gates and auditing.

### Independent lifecycle and correct UI

1. A person opens the relevant Workspace and starts a configured process from that Workspace's authorized wizard (existing `start_via=fpa_workspace` boundary).
2. Work owns the active process and stores step input/output, user ownership, decisions, evidence and transition events transactionally. Engines and AI components return typed outputs for process consumption, not freeform chat replies as the primary result.
3. Results are independently verified and stored in the domain-specific database with version/owner/scope. The approved/published state is not inferred from the existence of a row.
4. A governed ontology projection or semantic index **links** the result to entities, periods, KPIs, documents, drivers and other objects, using source/target IDs, hashes and versions. No duplicate official finance facts in personal memory or LLM prompts.
5. Workspace shows status, approved output, history and source/evidence. Authorized dashboards, Chief of Staff and reporting services **read** these persisted results; they do not recompute a workflow decision or require its original chat.
6. Material results and approvals create durable audit/outbox events. Reprocessing a failed ontology projection must not duplicate an approved budget, decision or artifact.

**Source review:** `auto_ontology/server/work/store.py` already has `process_instance`, `process_step_instance.inputs/outputs`, `work_item`, `decision_record`, `decision_package`, `evidence_reference`, and an outbox; `work/runtime.py` owns transactions/stages and guarded steps; `work/templates.py` marks applicable FP&A templates `start_via=fpa_workspace`; `work/decisions.py` commits decisions and evidence in one transaction. Existing architecture [Agent Capability Architecture §16](AGENT_CAPABILITY_ARCHITECTURE.md) explicitly separates Platform Store, Predictive Store, Documents, Harness State and traces. **A universal typed ontology-writeback of all workflow results is a proposed extension, not an existing verified runtime capability.**

### Common misunderstanding to avoid

`WORKFLOW` means the **execution pattern and durable process state**, not the conversational screen where work must begin. A user may ask the Chief of Staff to *explain* or *find* a workflow and see an existing result, but the Chief of Staff is a **consumer / contextual assistant** rather than a second Work Engine. Direct reads and ad-hoc conversational outputs may be persisted for provenance, but should not be promoted to a semantic business fact without schema validation, authorization and explicit publication.


## 2.4 Forecasting: Workspace ownership, databases and ontology — REQUIRED

**Product decision:** Forecasting is primarily executed inside the owning **Predictive Intelligence Workspace** or **FP&A Forecasting Workspace**, rather than through the Chief of Staff chat. Chat, dashboard widgets, reports and other modules may consume an existing governed forecast. The Chief of Staff can read, explain and investigate; formal model governance, forecast runs and the W02 financial release belong to their respective business Workspaces.

### Two forecasting domains and four distinct business objects

| Object | Owner / entry point | Persisted source of truth | Publication meaning |
|---|---|---|---|
| `ModelVersion` and deployment | Predictive Intelligence Workspace | `pi_model_version`, `pi_deployment`, `pi_approval`, MLflow metadata | Approved model is **not** a forecast run |
| `PredictiveForecastRun` | Predictive Intelligence Workspace | `pi_forecast_run`, `pi_forecast_value`, dataset and model version | Run may be `exploratory` or `official`; warehouse publication is a **separate** step |
| `FinancialForecastVersion` | FP&A Forecast Workspace | `fpa_plan` and FP&A driver/statement/financial calculation records | Draft calculation is **not** an approved outlook |
| `OfficialOutlook / LatestEstimate` | FP&A Forecast Workspace, W02 approval gate G4 | Approved/released FP&A plan plus durable Work approval | Official business version, not merely an ML model's latest run |

The repository explicitly implements this distinction in `auto_ontology/server/fpa/forecast.py`: **FP&A never reruns the predictive model** and the presence of an official Predictive run does not by itself release an FP&A business outlook. `auto_ontology/server/fpa/model.py` calculates the financial plan using closed actuals, drivers and Three-Statement Engine, with a version/input-hash cache that **does not automatically create a published finance plan**.

```mermaid
flowchart TD
    PW["Predictive Intelligence Workspace"] --> DS["Specification + Data Quality + As-Of Snapshot"]
    DS --> BT["Experiments + Backtests + MLflow + Risk"]
    BT --> GOV["Model Governance / Deployment"]
    GOV --> RUN["DIRECT: Predictive Forecast Run"]
    RUN --> PDB[("Predictive Database: forecast run and values")]
    FW["FP&A Forecast Workspace"] --> PLAN["Working Plan + Actuals + Drivers"]
    PDB -->|"Governed prediction input when selected"| PLAN
    PLAN --> FIN["DIRECT: Three-Statement Engine"]
    FIN --> REVIEW["WORKFLOW: W02 Forecast Cycle + Finance Approval"]
    REVIEW --> FDB[("FP&A Database: plan and released outlook")]
    PDB --> ONT["Ontology + Semantic Layer: versioned references"]
    FDB --> ONT
    ONT --> DASH["Dashboards + Reports"]
    PDB --> COS["Chief of Staff: authorized READ / EXPLAIN"]
    FDB --> COS
```

**Predictive Workspace journey:** Configure and approve target spec, target-grain, horizon, allowed model and as-of data; train/backtest and approve the model under Model Governance; run official/exploratory prediction via Predictive Intelligence; persist append-only run and value rows, model/dataset provenance, quality and uncertainty; track **warehouse publication separately**; expose typed versioned references to ontology for retrieval. A new run is a side-effect action and must be authorized; it is not `forecast.read`.

**FP&A Forecast Workspace journey:** Select the working financial plan version, entity/BU scope, closed actuals and driver inputs; optionally import an explicitly chosen and converted Predictive run as a driver source; calculate P&L/BS/cash with Three-Statement Engine; show `PREVIEW` until an authorized Save; persist draft financial version; conduct W02 submissions/review, finance tie-out and human approval; only an authorized W02 release can produce `OfficialOutlook`. Ontology links financial plan version, entity/period/KPI, approval, driver set and source Predictive run, but does not become a second GL/forecast database.

**Correct entry points by question or action:**
- “What is our last official production prediction?” → `DIRECT` read of an existing **Predictive** run, no model refit.
- “What is our approved EBITDA latest estimate?” → `DIRECT` read of the released **FP&A** outlook/version, no confusion with a prediction.
- “Run a new production forecast” → **Predictive Workspace** and a governed new prediction run.
- “Recalculate the working financial outlook” → **FP&A Forecast Workspace**, `DIRECT` Three-Statement calculation and explicitly governed save.
- “Start the quarterly/rolling forecast cycle or approve the outlook” → **FP&A Forecast Workspace + W02 Work Engine**; formal human gates, not chat.
- “Why is forecast accuracy deteriorating?” → **Predictive Diagnostics** via direct backtests/passport; optional bounded investigator `AGENT` if the question remains unresolved.
- “Explain forecast variance” → bounded `AI_FUNCTION` grounded in exact result version, entity, metric, period, unit and evidence.

**Persistence and Company Brain invariant:** Underlying actual values, forecast distributions, statement calculations and approval history remain recorded in the authoritative **Predictive, FP&A and Work domain stores**. **Company Brain is the canonical certified business serving layer** for those persisted outcomes, with types and versioned semantic relations such as `ForecastRun -> ModelVersion -> Metric -> Entity -> Period` and `OutlookVersion -> Approval -> SourceRun`. Safe materialization is allowed only with source/approval/status and ACLs; an exploratory forecast must never silently become an official outlook. **Full workflow-result-to-ontology writeback is target design, not verified deployed functionality.**

**Open engineering blockers:** The independent [Predictive Forecasting Engine Review](../reviews/2026-11-20-predictive-forecasting-engine-review.md) documents P0 cross-spec model-version acceptance and daily average-to-monthly sum calculation, plus P1 publication/FP&A scope and point-in-time limitations. The Three-Statement review also identifies material FP&A correctness gates. Those must be closed before certifying results.


## 2.5 Module boundaries, assignment and storage isolation — REQUIRED

**Product split:** retain the existing nine business modules from `modules/_platform/catalogue.yaml` (52 features), with independent Workspaces, dashboards, processes, capability manifests, source-data contracts, result versions, scope and tests. The shared platform capabilities **Data Integration & Management; Company Brain / Ontology; BI & Digital Diagnostics; Predictive & Decision Intelligence; AI Sidekick; Work/Automation; Governance** may serve many modules but do not erase their business ownership. See the full [Company Brain / Modular Platform ADR](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) for the nine stable IDs and mapping from logical modules to physical code packages.

**Default per-user access:** organization Admin assigns one or more module IDs to ordinary members, possibly via controlled user-role group membership. **No assignment = no business-module access** after a deliberate migration from legacy open defaults. **CFO and organization Admin automatically access all tenant-enabled modules**, without manual module assignments. However tenant enablement, sensitive-data classification, entity/BU scope, function/action rights, separation-of-duties and business approvals remain effective even for CFO and Admin. Admin's technical control does not imply power to approve their own budgets or view privileged HR data.

**Effective authorization** = tenant membership + enabled module + (CFO/Admin OR assigned module) + data/object scope + action permission + certification/SoD rules. The same decision must gate the navigation, module API, Dashboard, Work Engine, Company Brain search/traversal, document RAG, cached result, Agent tool, notification deep link and artifact download. A disallowed module must not leak titles, object counts, source excerpts or vector-search hits.

**Business storage:** module-owned databases or namespaces contain original finance values, model runs, decisions, workflow state and official versions. They publish certified business objects into **Company Brain** through controlled events/outbox. Brain offers the one enterprise business read/knowledge interface used by agents; it does not replace the accounting ledger or a model's immutable forecast value table. **Separate product analytics and telemetry databases** collect adoption, funnels, OTel/MLflow spans, costs and operational metrics; they are governed by Platform Operations and are **not** searchable as general business facts in Company Brain.

**Current code reality:** tenant modules and module access settings already exist (`tenancy.require_module`, `packs/admin.py::person_has_module`, `org_module_setting.access_people/access_functions`). Current unrestricted module defaults and the absence of a CFO-wide module exception **do not yet meet the target**. Work/FP&A permissions and source-scoped entitlements must be reused, not bypassed. A module-access migration and automated negative tests are mandatory.


### 2.6 Physical storage clarification: ontology-first approved values

**No one-database-per-module requirement.** The nine businessmodules describe independent UI, business APIs, workflows, capabilities, domain ownership and logical data contracts. They may use schemas in the same tenant database. Existing physical stores stay in place where useful; only product analytics and technical telemetry require distinct production storage for privacy/retention/scaling. The **Company Brain is the central certified business serving layer**: after authorization and domain approval, an official forecast is discoverable and can serve its **verified values and periods** centrally, not only a label/link to a module store. A source reference/version must still be present to maintain auditability.

For a question "find the approved forecast", the path is: **authenticated user/agent → effective module + row/classification authorization → Company Brain object+fact resolver → authorized official forecast with values, version, period and evidence**. The model must never receive denied object names/metadata/counts, and must not need permission to execute raw SELECT on the FP&A/Predicitive database. Distinguish an approved predictive run from an FP&A-released OfficialOutlook.

This clarification and its precise design/test rules are normative in [Company Brain / Modular Platform & Access — §4.4](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md). It overrides examples that appear to demand a separate domain database for each module or depict Company Brain as a metadata-only layer.


## 3. Ten fully specified experiences

All data, outputs and statuses in examples are **synthetic design fixtures**. No actual finance API or model was run to produce them. The separate interactive HTML prototype lets the user switch between these ten experiences, inspect a representative Execution Tree and play with simulated interactions.

### 01 — Latest official production forecast

**Question:** “What is our latest official production forecast for January 2027?”  
**Mode:** `DIRECT`; no subagent.

```text
Chief of Staff [intent]
  └─ forecast.resolve [DIRECT, choose run by scope/version]
      ├─ forecast.read [DIRECT, existing approved forecast]
      ├─ entitlement/unit/period/version check [VERIFY]
      └─ Forecast KPI Card [RESULT]
```

**Skill/context:** Forecast Interpretation and Finance Verification, loaded only where necessary.  
**Tool:** existing `read_forecast()` -> `forecast.read`; proposed `forecast.resolve()`.  
**Engine:** existing Predictive Intelligence approved forecast repository. A READ does not train an ML model.  
**Visual UX:** `104 kboe/d` KPI, trend line, as-of, model and run reference, official vs warehouse-published flags, hover or click for source details.  
**Example output:** `104 kboe/d`, January 2027, example run `F-024`, `as_of=2026-10-31`; no new run.  
**Human interaction:** none if the exact target and period are known.  
**Audit:** actor, scope, spec/metric ID, run ID, data/model version, selection policy, result refs.  
**Current vs target:** `forecast.read` exists; unified resolver/current deployment parity and object-scope controls are pending per Predictive Review.

### 02 — EBITDA variance analysis and AI commentary

**Question:** “Why is EBITDA €8m below budget? Prepare management commentary.”  
**Mode:** `DIRECT` + `AI_FUNCTION`; no autonomous specialist by default.

```text
Chief of Staff
  ├─ Resolve entity/month/comparator [DIRECT]
  ├─ fpa.variance.calculate [DIRECT, deterministic engine]
  ├─ Driver and residual tie-out [VERIFY]
  ├─ commentary.draft [AI_FUNCTION, verified facts only]
  └─ Waterfall + explanation + evidence [RESULT]
```

**Skills:** Variance Methodology, Finance Verification, Commentary.  
**Tools:** proposed typed `variance.calculate` and bounded `commentary.draft`; reuse existing variance engine and UI.  
**Visual UX:** cards `€92m Actual`, `€100m Budget`, `−€8m`, waterfall for Volume `−€5m`, Price `+€2m`, OpEx `−€4m`, FX `−€1m`; separate `AI Insights`, `Structure`, `Evidence`.  
**Output:** an explanation of *calculated contributors*, not unsupported causal certainty.  
**Questions:** none unless comparator/baseline cannot be derived safely.  
**Audit:** comparator version, unit, materiality, exact reconciliation, AI model/version and verified citations.  
**Current vs target:** financial calculation exists; uniform agent-facing typed tool and outstanding Variance P0 fixes are not complete.

### 03 — Complex profitability investigation

**Question:** “Production increased, but profitability declined. Investigate the underlying causes.”  
**Mode:** `DIRECT` + conditional `AGENT`.

```text
Chief of Staff
  ├─ Financial baseline and metric definition [DIRECT]
  └─ FP&A Investigator [AGENT]
      ├─ Operational volumes and mix [CAPABILITY]
      ├─ Realized prices and external context [CAPABILITY]
      ├─ Cost variance calculation [DIRECT ENGINE]
      ├─ Read authorized documents [CAPABILITY]
      ├─ Hypothesis test and unexplained residual [AGENT]
      └─ Financial evidence gate [VERIFY]
          └─ Investigation Report [RESULT]
```

**Skills:** Financial Root Cause, Hypothesis Testing, Finance Verification.  
**Tools:** existing `look_up_definitions`, `query_data`, `search_documents`; proposed targeted `variance.drivers`.  
**Visual UX:** expandable investigator node with tool steps; hypotheses `supported`, `not supported`, `insufficient evidence`; side-by-side source excerpts and KPI waterfall.  
**Output:** quantified supported observations, unresolved claims, actions and potential owners.  
**Question trigger:** only genuinely missing scope or decision-critical ambiguity.  
**Audit:** actual agent/delegation, effective rights, tool sequence, sources, risk classification and measured costs; no pretend root-cause guarantee.  
**Current vs target:** team agent and tool patterns exist; governed financial investigation contract is partial.

### 04 — Interactive Brent downside scenario

**Question:** “What if Brent falls by 10%? Show EBITDA, cash flow and liquidity.”  
**Mode:** `DIRECT` deterministic simulation, not a fresh official forecast.

```text
Choose authorized pinned baseline LE-10 [DIRECT]
  └─ Apply temporary Brent shock −10% [CALCULATE]
      └─ fpa.scenario.preview [DIRECT]
          └─ Three-Statement Engine [P&L, BS, CF]
              └─ Financial reconciliation and frozen history checks [VERIFY]
                  └─ Scenario Cards + Compare [RESULT, PREVIEW]
```

**Skills:** Scenario Methodology, Finance Verification.  
**Tools:** existing `what_if` only invokes a different Cockpit driver model; proposed typed `fpa.scenario.preview` must select the plan-based engine and pinned input.  
**Visual UX:** Brent shock slider; before/after EBITDA, OCF, closing cash; `PREVIEW`, `not saved` status, optional Save/Submit with separate rights.  
**Example output:** EBITDA `€120m -> €109m`, OCF `€88m -> €75m`, closing cash `€42m -> €31m`. The interactive mockup uses deliberately simple fictional arithmetic; it is not a real oil sensitivity.  
**Human:** select baseline if necessary; saving/releasing separately authorized.  
**Audit:** baseline hash, change set, scenario engine version, data currency/unit, validation status.  
**Gate:** unresolved Three-Statement P0 findings on balance/source, consolidation and released snapshots.

### 05 — FY2027 annual budgeting cycle — **FP&A Workspace, not chat**

**User entry point:** The user opens **Budgeting & FP&A Workspace** and selects **New / FY2027 Budget Cycle**. This is **not** a Chief of Staff-chat command or a general-purpose workflow-start chat tool.

**Execution mode:** `WORKFLOW`, supported by `DIRECT` financial engines and optional `AI_FUNCTION` guidance. A contextual Chief of Staff panel can explain assumptions, draft commentary and help resolve issues, but it **must not** substitute for the FP&A wizard or authorized Work gates.

**Source alignment:** `auto_ontology/server/work/templates.py::startable()` returns `start_via="fpa_workspace"` for applicable FP&A templates. Its source comments identify the FP&A-specific wizard and state that generic Work-runtime start refuses such workflows. Preserve that boundary. Inspect actual FP&A start functions before implementation; do not introduce generic `work.cycle.start()` through chat.

```text
Budgeting & FP&A Workspace [USER ENTRY POINT]
  ├─ Open fiscal-year budget wizard [WORKSPACE UI]
  ├─ Select entity/BU scope, year, assumptions and owners [FORM]
  ├─ Validate roles, plan versions, business rules [DIRECT checks]
  ├─ Authorized user confirms Start [HUMAN]
  └─ FP&A-specific wizard starts Work/FP&A process [WORKFLOW]
      ├─ Collect business-unit submissions [HUMAN tasks]
      ├─ Calculate targets, budgets, consolidation [DIRECT engines]
      ├─ Reconcile versions, currency, intercompany [VERIFY]
      ├─ Draft review commentary [AI_FUNCTION, optional]
      ├─ Finance/head approval and decision gates [HUMAN]
      ├─ PERSIST outputs, approvals and budget version [FP&A + Work database]
      ├─ PROJECT typed relationships [Ontology / Semantic Layer]
      └─ Publish approved budget [GOVERNED business action]

Contextual Chief of Staff [OPTIONAL SIDEBAR]
  ├─ Explain assumptions, targets and errors [READ]
  ├─ Draft notes [AI_FUNCTION]
  └─ Navigate to actual workspace actions [NAVIGATION]
```

**Skills:** Budgeting Methodology, Finance Verification, Stakeholder Coordination, loaded where useful.  
**Tools:** FP&A workspace wizard and Work runtime; scoped budget plan/targets/variance/three-statement engines; optional read-only explanations. **Do not expose a generic chat tool to start this annual budget cycle.**  
**Visual UX:** actual FP&A workspace with fiscal year, entity/BU grid, owner assignments, assumptions, budget entry, workflow stages, reconciliation and approval panels. An optional AI assistant is contextual, not the main UI.  
**Output & persistence:** active cycle only after authorized Workspace start succeeds; each submission, calculation, decision and approved plan persists in the Work/FP&A database with version and evidence. Ontology/semantic layer links process, entity, KPI, plan, decision and source for discovery; chat is a read-only consumer of the governed result. Otherwise show draft setup or validation state.  
**Human:** start, owner changes, approvals and publication are controlled from the Workspace.  
**Audit:** entry point=`fpa_workspace`, authenticated actor, template/version, entity scope, plan version, Work stages and gate decisions.  
**Existing vs target:** dedicated workspace start boundary already exists; V3 extends it with explanations, checks and cross-surface traceability rather than replacing it with chat orchestration.

### 06 — Ten-slide board presentation (Cowork-like artifact experience)

**Question:** “Prepare a 10-slide Board PowerPoint with October performance, forecast, liquidity and decisions.”  
**Mode:** `DIRECT` + `AI_FUNCTION` + `ARTIFACT` + optional human clarification/review.

```text
Chief of Staff
  ├─ Resolve briefing: audience, scope, slide count
  ├─ Clarify material missing target audience [HUMAN if needed]
  ├─ Load board-storytelling / design / verification skills
  ├─ Retrieve performance, forecast, treasury, Work actions [DIRECT]
  ├─ Exact metric, scope, period and version checks [VERIFY]
  ├─ Produce structured 10-slide storyline [AI_FUNCTION]
  ├─ artifact.presentation.create [ARTIFACT, editable PPTX]
  ├─ artifact.presentation.render [DIRECT, previews]
  ├─ Inspect clipping, financial charts and sources [VERIFY]
  ├─ User review, annotate or revise selected slides [HUMAN]
  └─ Deliver actual PPTX file and version [RESULT]
```

**Skills:** Board Storytelling, Management Reporting, Presentation Design, Finance Verification, optional org Brand/Format skill.  
**Tools:** existing Opus-designed deck pipeline (`server/packs/designed.py`, `server/packs/reports.py`, external deck runner, default `engine="opus"`) plus proposed Chief of Staff-facing `artifact.presentation.create/render/revise/verify`. `packs/deck.py`/python-pptx supplies the source-grounded deck/input and verification; it is **not** the default AI authoring engine.  
**Visual UX:** short audience selector (Board/CFO/Operations), slides displayed beside the conversation, editable storyline and per-slide source list, Approve/Revise actions, version history and download.  
**Output:** real editable `.pptx` with native elements and slide-level metric references, not a screenshot; a revised deck must be a new version.  
**Human:** do not force questions if user provided sufficient brief. Formal external publish requires a distinct authorized action.  
**Audit:** artifact hash, source snapshot IDs, slide source refs, generated output URI, validations, review events, revision diff.  
**Current vs target:** Opus 5.5 designed-deck workflow already exists, defaults to `opus`, queues the external runner, checks numeric presence and stores deck files. Chief of Staff tool integration, concrete runner model-ID attestation, semantic financial verification, guaranteed requested slide count, rich review/revision UX and source-linked Execution Tree are proposed. The HTML is a mock, not a produced PPTX.

### 07 — Performance dashboard and Analyze popup

**User action:** open Performance Dashboard, click Analyze on EBITDA.  
**Mode:** `DIRECT`; optional `AI_FUNCTION` after click; no Chief of Staff needed for dashboard load.

```text
Dashboard UI opens
  ├─ Get authorization and KPI data [DIRECT]
  ├─ Render interactive cards, donut and waterfall [UI]
  └─ User clicks Analyze
      ├─ Load valid cached AI insight if available [DIRECT]
      ├─ Generate contextual explanation only if requested/needed [AI_FUNCTION]
      └─ Popup: AI Insights / Structure / Evidence [RESULT]
```

**Skills:** none for initial direct read; optional finance commentary skill.  
**Tools:** existing dashboard providers, insight APIs, existing tiles/Analyze.  
**Visual UX:** compact executive KPI cards, 2×4 analytical tiles as prior FP&A UX preference, contextual popups and explicit AI labels.  
**Output:** fast dashboard even during LLM outage; additional explanation only when AI service available.  
**Human:** click Analyze, Ask Follow-up or Investigate; no compulsory chat action.  
**Audit:** data scope, tile/comparator/version and insight reference; no fake agent trace.  
**Current vs target:** substantial dashboard machinery exists; harmonized outputs/AI source handling remain under review.

### 08 — Forecast model quality and risk diagnostics

**Question:** “Why is our production forecasting model less accurate since September?”  
**Mode:** `DIRECT` model-risk reads + conditional `AGENT` if ordinary diagnostic checks cannot answer.

```text
Chief of Staff
  ├─ forecast.model_passport [DIRECT]
  ├─ Backtest/holdout/interval evidence [DIRECT]
  ├─ Point-in-time/feature/calibration checks [VERIFY]
  ├─ Model Investigator [AGENT, only if needed]
  └─ Model Quality Panel and risk actions [RESULT]
```

**Skills:** Model Evaluation, Backtesting Methodology and Point-in-Time Validity.  
**Tools:** proposed `forecast.quality`, `forecast.monitoring`, `forecast.model_passport`, `forecast.compare`; existing Predictive backend has many underlying records.  
**Visual UX:** modelpassport, WAPE/bias, rolling-origin chart, interval support counts, risks/limitations; `n/a` not shown as `pass`.  
**Example output:** WAPE `11.8%` and calibration origins `6` are illustrative; do not treat the synthetic WAPE as a real result.  
**Human:** ask permission if proposing a model deployment, not for passive diagnostic read.  
**Audit:** data as-of, model version, evaluation slice/horizon, thresholds, responsible reviewer.  
**Gate:** Predictive Engine P0/P1 evidence and official run integrity reviewed independently.

### 09 — Contract and invoice investigation (Document Intelligence)

**Question:** “Compare recent supplier invoices with contracts and explain unusual cost changes.”  
**Mode:** `DIRECT` parser + bounded `AI_FUNCTION` extraction + deterministic comparison; agent only if extensive further investigation.

```text
Scope and document access [VERIFY]
  ├─ Search and read authorized contract/invoice passages [DIRECT]
  ├─ Document parsing [DIRECT]
  ├─ Structured clause/line extraction [AI_FUNCTION when needed]
  ├─ Invoice/PO/contract matching [DIRECT FINANCE ENGINE]
  ├─ Page-level evidence and number checks [VERIFY]
  └─ Evidence-linked exceptions [RESULT]
```

**Skills:** Document Evidence, Procure-to-Pay Methodology.  
**Tools:** existing `knowledge.search` and `knowledge.fetch_evidence`, proposed `document.extract`, `invoice.contract.compare`.  
**Visual UX:** side-by-side passages; source pages; exception table; low-confidence lines for human review.  
**Output:** contract price/period discrepancies with exactly cited source and quantified impact; never fabricate missing data.  
**Human:** select document batch if materially ambiguous, request human review for uncertain extraction.  
**Audit:** document ID/version/page, parsing implementation, model version, owner and approvals.  
**OSS candidates:** Docling (MIT code; model weights separately licensed), MarkItDown (MIT), Unstructured (Apache-2.0), only after sandbox evaluation.

### 10 — User memory and personal weekly CFO briefing

**Question:** “Every Monday, give me a concise briefing focused on Upstream EBITDA and liquidity. Remember that preference.”  
**Mode:** `MEMORY` (governed preference action) + `WORKFLOW` recurring task + `AI_FUNCTION` drafting.

```text
Chief of Staff
  ├─ Classify preference, scope and schedule [DIRECT]
  ├─ Memory proposed as PERSONAL, not BUSINESS [VERIFY]
  ├─ Ask user to keep or discard preference [HUMAN consent]
  ├─ Existing personal memory store [WRITE only if approved]
  ├─ Separately propose scheduled delivery [WORKFLOW + user approval]
  ├─ Each run: read fresh finance data and source versions [DIRECT]
  ├─ Draft concise update [AI_FUNCTION]
  └─ Briefing + memory references and source citations [RESULT]
```

**Skills:** Executive Briefing, Personalization Policy, Finance Verification.  
**Tools:** existing `memory.read`, `remember` proposal and per-user memory; proposed `briefing.compose`, `automation.schedule` and safer memory controls.  
**Visual UX:** memory review modal, scope label `Personal`, Save / Don't Save; user edit/revoke controls; schedule preview and current summary.  
**Output:** authorized, source-linked briefing honoring preferred topics/format; memory contains no stale EBITDA figures.  
**Human:** explicit consent to store preference **and separate consent to schedule**, no automatic opt-in.  
**Audit:** memory ID/version, consent, action rights, schedule, deletion/revocation and retrieval provenance.  
**Current vs target:** personal/business stores exist; end-to-end preference control/retention/scheduler contract must be built.

---

### Entry point versus execution mode — user-facing rule

**ENTRY POINT** is where the person starts and manages a job. **EXECUTION MODE** is the backend technique used for a step. These are two independent dimensions.

| Primary user task | Correct primary entry point | Typical execution | Chief of Staff |
|---|---|---|---|
| Read approved Predictive forecast | Predictive Workspace, Forecast widget or chat | DIRECT read of stored run | Explain, no automatic new ML run |
| **Create a new Predictive forecast** | **Predictive Intelligence Workspace** | Governed model and DIRECT prediction run; Predictive DB owns the result | Contextual help only |
| **Calculate or release financial forecast / Latest Estimate** | **FP&A Forecast Workspace (W02 governs release)** | DIRECT Three-Statement calculation; WORKFLOW for approvals; FP&A DB owns the version | Optional read/explanation, not process owner |
| EBITDA variance drilldown | Performance Dashboard / Analyze, optionally chat | DIRECT + AI_FUNCTION | Explain or investigate |
| Root-cause investigation | Chief of Staff / Investigation Workspace | AGENT with DIRECT capabilities | Coordinate inquiry |
| Brent scenario | Scenario Workspace, optionally read-only chat preview | DIRECT simulation | Explain or navigate |
| **Start/manage annual budget** | **Budgeting & FP&A Workspace** | **WORKFLOW + DIRECT + human approval; results persist in Work/FP&A DB and are linked semantically** | **Optional contextual assistant; never start by chat** |
| Board PPTX | Chief of Staff, Reports or Artifact Workspace | ARTIFACT + DIRECT + AI_FUNCTION | Coordinate existing Opus 5.5 runner |
| Performance dashboard | Performance Dashboard | DIRECT, optional AI_FUNCTION on Analyze | Optional |
| Forecast model diagnostics | Predictive Workspace or Chief of Staff | DIRECT; conditional AGENT | Explain model quality |
| Contract/invoice exceptions | Document/Finance Investigation Workspace | DIRECT + AI_FUNCTION; optional AGENT | Investigate evidence |
| Weekly briefing | Personal Settings / Automations, optionally proposed in chat | MEMORY + WORKFLOW + DIRECT | Explain and prepare; obtain consent |

**Invariant:** A structured business process with its own governed Workspace must not be made dependent on a freeform chat command. The standalone V3 HTML mock is chat-centered; its Budget Journey 05 is **illustrative and needs an FP&A Workspace-first UI correction** before being used as implementation reference.

## 4. UI specification and navigation

### 4.1 Interactive prototype layout

```text
+--------------------+--------------------------+----------------------------+-------------------------+
| EXPERIENCE NAV     | CHIEF OF STAFF CHAT      | RESULT / WORKSPACE         | EXECUTION TREE          |
| 01 Forecast        | User question            | Output / Audit / Memory /  | Actual engine steps     |
| 02 Variance        | Chief response           | Architecture tabs          | Real agent nodes only   |
| ...                | Skills and tool context  | Chart, scenario, PPT, docs | Click step → inspector  |
| 10 Personal Memory | Quick follow-ups         | Interactive consent/action | Timing, scope, evidence |
+--------------------+--------------------------+----------------------------+-------------------------+
```

HTML interaction coverage includes ten navigation choices, fake source/summary data, dynamic representative trees, click-to-inspect steps, scenario shock slider, budget human confirmation, deck audience selector/review, dashboard popup, audit event tab and memory consent. **No live financial data, LLM calls, real workflow, real PPTX or durable user memory.**

### 4.2 Core product UX rules

- Keep existing dashboard design language and interactive widgets, contextual Analyze popups, Workspaces and Chat.
- The Execution Tree shows only steps **actually recorded**; skills loaded as instruction context do not pretend to be independently executed specialist-agents.
- AI labels appear only when AI was used, with evidence and model/version as appropriate.
- Every number includes applicable currency/unit, entity/scope, period, comparator, data and model version.
- The user must see `DRAFT`, `PREVIEW`, `APPROVED`, `OFFICIAL`, `PUBLISHED`, `STALE`, `FAILED`, `WAITING_FOR_USER` honestly.
- A dashboard should remain usable without an LLM.
- For `Human Interaction`, prefer one essential natural question. Multiple choice only if useful; no mandatory four-choice rule.
- PowerPoint outputs must be genuinely editable PPTX with slide-level citations and available as real files; a visual mock is not a generated deliverable.

## 5. Skills, tools and capability contracts

**Skill:** a versioned instruction/methodology; no implicit permission to act.  
**Tool:** a callable adapter that an agent can use within allowed context.  
**Capability:** registered, typed, governed product function.  
**Engine:** numeric or domain execution implementation.  
**Agent:** optional bounded LLM investigator, never the default for a simple data read.

Proposed schema (not current API):

```yaml
id: fpa.statements.read
version: "1.0.0"
owner_module: budgeting_fpa
mode: DIRECT
effect: READ_ONLY
input:
  plan_version_id: required
  fiscal_period: required
  server_user_context: required
permissions:
  - tenant
  - plan_scope
  - entity_bu_scope
  - source_entitlement
verification:
  - version_consistency
  - source_completeness
  - opening_balance
  - intercompany_eliminations
  - currency_policy
  - bs_and_cash_reconciliation
output:
  - typed_financial_values
  - exact_metric_and_unit
  - source_snapshot_ref
  - verification_status
  - evidence_refs
```

Skills should be loaded from approved `skill_id`, `version`, `hash` into a controlled read-only context. Keep `sidekick/only_tools.py` default-deny for Deep Agents built-in subagent, shell and ungoverned filesystem tools. **Do not enable general file access merely for skills**; create a special approved skill-text capability with version checks.

## 6. User Memory & Personalization — mandatory roadmap workstream

### Existing assets

The repository already contains `memory_personal` (user-scoped), `memory_business` (tenant-scoped), `personal.py` memory application methods, `memory.read`, and a Sidekick `remember` proposal that creates personal memory only when the user presses Keep. This is a real foundation worth reusing. It has **not** been validated here for complete erasure, retention or sensitive-information rules.

### Types and ownership

| Memory class | Sample | Owner | Can supply official financial numbers? |
|---|---|---|---|
| Personal preferences | Language, format, favorite KPI, preferred briefing, theme | User, per tenant context | No |
| Temporary working context | Current dashboard filters, conversation, pending interrupt | Execution/run | No |
| User-approved episodic context | Previously confirmed preference or work approach | User | No |
| Business SOP/policy | Approved reporting standards and methods | Tenant admin | No; governance context only |
| Document knowledge | Contracts and source passages | Authorized document store | Evidence with version, not ledger actual |
| Business artifacts | Actual GL, approved budget, forecast, scenario publication | Finance/ERP data stores | Yes, only after source/version checks |

**Critical principle:** Memory determines how to help the user, not what the cash balance or EBITDA is. Numeric finance claims must always be freshly resolved or explicitly pinned from authoritative stores.

### Memory lifecycle

```text
User states preference
  → classify sensitivity and memory scope
  → present clear preview and optional edit
  → user explicitly chooses Keep / Don't Save
  → scope and privacy authorization checks
  → store preference with source/consent/version
  → selectively retrieve for relevant future tasks
  → make its influence inspectable
  → user may correct, disable, export or delete
  → stop retrieval of revoked memory
```

Technical requirements: user/tenant isolation, no cross-account leakage, admin-governed business SOP, opt-in durable personal memory, sensitive category protection, TTL and retention rules, deletion semantics and backup reconciliation, source and version refs, consent receipt, usage logs that redact private content. Use separate consent for recurring messages. Never store internal account secrets or unrestricted company documents as personal memories.

### User memory acceptance suite

`MEM-01` consent needed, `MEM-02` other employee cannot read memory, `MEM-03` cross-tenant isolation, `MEM-04` revoke blocks retrieval, `MEM-05` delete/export works under policy, `MEM-06` no financial values from memory, `MEM-07` business SOP admin-gated, `MEM-08` schedule separately approved, `MEM-09` relevant preference only, `MEM-10` correction/version applied on resumed tasks.

### Product memory vs ChatGPT memory

This GitHub file records a project decision. It does **not** enable or create ChatGPT account memory; Frontier Finance user memory is its own separately governed product functionality.

## 7. Human interaction, audit and observability

### 7.1 Human-interaction manager

Support `QUESTION`, `CHOICE`, `INPUT`, `REVIEW`, `CONSENT`, `APPROVAL` with `WAITING_FOR_USER` durable state, exact `run_id`, authorized actor, expiry and idempotent resume. Use LangGraph interrupts and existing Postgres checkpointer; the Work engine remains authoritative for budget/finance approvals. Distinguish approval to *create a draft* from approval to *publish*.

### 7.2 Audit versus telemetry

| Concern | Audited source of truth | Operational observability |
|---|---|---|
| What happened, who did it, under which policy? | Append-only or transactional audit/event ledger | Correlated traces, status and errors |
| Did user explicitly consent to personal memory? | Signed/attributed consent event | UI telemetry without sensitive text |
| Was budget or forecast officially released? | Work/finance approved version | Span linking to business artifact |
| How long did model/engine run? | Only if needed for official audit | OTel timers, MLflow spans |
| What did LLM cost? | Budget records where applicable | Actual provider tokens or clearly marked estimated costs |
| Which document or PPTX was produced? | Artifact ID and hash, source refs, actor | Render/spell/clip and failure diagnostics |

**Never confuse:** LangGraph checkpoint (technical resume), business approval (official process), audit (who/what), trace (diagnostic execution) and personal memory (approved preference). They have different owners, lifecycles and retention.

### Canonical event contract — proposed

```json
{
  "event_id": "<id>",
  "run_id": "<run>",
  "trace_id": "<trace>",
  "parent_node_id": "<parent-node>",
  "node_id": "<node>",
  "tenant_id": "<tenant>",
  "actor_id": "<authenticated-user>",
  "event_type": "CAPABILITY_COMPLETED",
  "capability_id": "fpa.statements.read",
  "capability_version": "1.0",
  "execution_mode": "DIRECT",
  "scope_ref": "<authorized-scope>",
  "skill_refs": ["<approved-skill-version/hash>"],
  "input_hash": "<hash>",
  "source_refs": ["<source-version>"],
  "result_ref": "<result-version>",
  "policy_decision": "allowed",
  "verification_status": "PASS",
  "duration_ms": "<measured>",
  "tokens": null,
  "tokens_estimated": false,
  "artifact_refs": []
}
```

Audited material side effects must fail closed if the required event/decision cannot be committed transactionally; use a transaction/outbox where services differ. Best-effort OTel/MLflow export failures must usually not block harmless reads, but emit health alarms/counters. Limit telemetry payloads, mask source rows, protect prompts and memory, and apply role-based access.

### Verification

Verify tuple `{metric, entity, period, comparator, unit, version, value, source}` for material financial claims. A bare numeric-membership check is insufficient. Reverify any AI-corrected final answer and label unknown evidence `NOT_MEASURED` rather than `PASS`. The Execution Tree displays true results and refusal/failure states.

### Observability KPIs

Correct capability/mode selection; tool authorization denials; source/version parity; financial reconciliation failures; duration p50/p95; token cost (observed vs estimated); questions per task; resume success; memory consent/revocation; artifact render validity; skill version performance; model drift; cross-tenant security tests (zero tolerance).

## 7.3 Long-running tasks, cross-screen navigation and completion notifications — REQUIRED

**User experience:** A user starts a long investigation or Opus 5.5 deck, navigates to another Frontier Finance screen or another conversation, and the work **continues independently of the original chat component**. When finished, a top-level notification appears. Clicking it deep-links to the **original conversation, actual result and (if relevant) the artifact**. After browser refresh, close or new login, an unread in-app notification and task result are still available. Browser/OS push notification is optional and requires browser support and consent; never promise OS notification without subscription.

**Existing code reuse, independently inspected:**
- `server/chat/router.py` decouples ordinary text-to-SQL runs from the HTTP SSE request, persists answers and offers `/chat/watch`. Its active slots and SSE buffers are process-local and are **not** general job durability across process restart.
- `server/chat/sidekick_chat.py::_stream` uses a daemon thread inside the API process. Current Chief of Staff long runs are **not guaranteed to survive API restarts**; migrate long-running executions to durable workers/checkpoints.
- `server/packs/designed.py` already queues Opus decks, tracks status, supports runner idempotency/reattach and persists produced PPTX. Extend its run metadata and link to source conversation, instead of building a second deck queue.
- `server/exports.py` already persists personal `export_file` records and creates Work download tasks; files appear in Spaces → Exports. Currently file records do **not** have `conversation_id`, `origin_message_id` or `run_id`.
- `frontend/components/chatPage/ChatView.tsx` remembers a recently opened conversation and resumes live streams; this does not provide a global completion Notification Center.
- `frontend/components/packs/ReportsView.tsx` polls the deck queue when that view is open, but cannot alert the user when they are elsewhere.

### Required durable lifecycle

```text
REQUESTED → QUEUED → RUNNING ──────→ COMPLETED_VERIFIED → NOTIFY
                      ├→ WAITING_FOR_USER → notify for input, resume same run
                      ├→ NEEDS_REVIEW → notify for review, no 'ready' claim
                      ├→ FAILED / TIMED_OUT → notify with retry/status
                      └→ CANCELLED / DENIED → record final event
```

Do not equate `QUEUED`, an accepted HTTP 202, the report scheduler's enqueued `done`, or a deck returned as `needs_review` with `COMPLETED_VERIFIED`. A deck is "Presentation ready" only after an actual file is durably stored and passes count/editability/financial-source checks.

**Proposed persistence contracts, mapped to existing stores rather than duplicate files:**

| Record | Required fields | Responsibility |
|---|---|---|
| `task_run` | `run_id`, `tenant_id`, `actor_id`, `conversation_id`, `origin_message_id`, `kind`, `mode`, `status`, `progress`, `started_at`, `completed_at`, `worker_job_ref`, `result_ref`, `trace_id`, `error_code` | Durable task registry, linked to Sidekick, Work, Opus queues |
| `task_event` | `event_id`, `run_id`, `type`, `timestamp`, `node_id`, `visibility`, redacted summary | Audit and truthful Execution Tree |
| `user_notification` | `id`, `tenant_id`, `user_id`, `run_id`, `conversation_id`, `artifact_id?`, `kind`, `safe_preview`, `status`, `created_at`, `read_at`, `dedupe_key`, `target_route` | Notification Center, unread state |
| `notification_preference` | In-app, optional browser push/email consent, quiet hours, categories | Per-user preferences, distinct from financial data |
| `artifact_link` | `artifact_id`, `file_ref`, `tenant_id`, `owner_id`, `conversation_id`, `origin_message_id`, `run_id`, `version`, `parent_artifact_id`, `format`, `title`, `status`, `sha256`, `source_refs`, `retention_policy` | One metadata index referencing existing `export_file`/`pack_report_file` storage |

**Reliable notification delivery:** Write terminal task status, a durable audit event, and an outbox notification in an appropriate transaction. Deduplicate on `(run_id, terminal_event_type, recipient_id)`. Delivery/retries must never cause duplicate in-app notifications or business actions. Notifications must not be created solely from browser SSE frames. The unread count and history come from the backend.

**Global UI:** A small header notification bell (unread count) and dropdown/inbox with "Ready", "Needs input", "Needs review" and "Failed". If user is browsing another app screen, show a non-blocking in-app toast and update bell. If browser was closed, show the unread item at next login; optional browser push is only sent when opted in and technically available. Each notification opens the original conversation and scrolls to the relevant result/step/artifact. Keep an Activity view with queued/running tasks, honest steps and cancel if safe. Do not invent progress percentages.

**Security:** Verify tenant, actor, conversation ownership and source permissions at task start **and at result retrieval/download**. If permissions are revoked while task runs, deny or redact delivery appropriately. Exclude sensitive source figures from browser lock-screen previews. Restarts, two browsers, double clicks, cancel/retry and pending human input must be idempotent.

## 7.4 Conversation-scoped artifacts and persistent artifact history — REQUIRED

**User experience:** Within **every conversation**, show an **Artifacts** tab/drawer containing all generated presentations, documents, spreadsheets and exports **for that conversation**, including original and revised versions, queue status, preview and download. Users must recover files after navigating away, refresh, browser restart and later login. The existing global **Spaces → Exports** and Work download tasks remain available.

**Views:**
1. **Conversation > Artifacts:** All / PowerPoint / Documents / Spreadsheets / Other; title, format, version, created, source/as-of, status, file size, Preview, Download, Revise, Open originating message. Show queued items but never a Download until bytes exist.
2. **All My Artifacts / Exports:** existing cross-conversation library; add source-conversation reference and consistent version history. Reuse the same file ID and access rules.
3. **Message artifact card:** embedded below the exact assistant response that created it, sharing the same artifact identity as the tab and Exports.

**Proposed API contract** (paths illustrative; map to actual frontend URL and existing tenant middleware):
- `GET /chat/conversations/{conversation_id}/artifacts` — paginated, strict ownership/scope, includes versions/status and links to authorized downloads.
- `GET /chat/conversations/{conversation_id}/runs` — persisted job statuses, latest visible step, run IDs.
- `GET /chat/notifications` and `PATCH /chat/notifications/{id}/read` — scoped unread notification center.
- `GET /artifacts/{artifact_id}/download` — owner/tenant and currently authorized source/retention check; no raw storage URL bypass.
- `POST /artifacts/{artifact_id}/revise` — permission check and new artifact version, preserving old version.

**"Update slide 4":** Resolve the selected artifact/version from the active conversation or explicit artifact card; do **not** choose the newest file from some unrelated conversation. Retain parent artifact ID, version, source snapshot and revision diff. Files physically remain in the existing file store, while the conversation artifact index is relational metadata. If a file cannot be saved durably, surface `SAVE_FAILED` instead of pretending it can be recovered.

**Retention and deletion:** Explicitly define effects of conversation deletion, archival, revoked user/source permission, organization retention, legal hold and artifact deletion. Do not silently erase approved board decks on chat deletion, nor retain unauthorized downloads. Deletion and export changes are audited.

### Three UI acceptance journeys

- **Long investigation:** start "Investigate Upstream profitability", navigate to Performance Dashboard, task continues; bell shows "Investigation complete"; click opens the original conversation and investigation evidence.
- **Opus board deck:** start "Make 10-slide Board PowerPoint", navigate to Budgeting; on real verified PPTX completion, bell shows "Presentation ready"; click opens originating conversation > Artifacts with file/version/preview/download. If the check fails, notification states "Needs review", never "Ready".
- **Artifact history:** reopen a conversation after three days; Artifacts tab lists `Board-Oct-v1.pptx`, `Board-Oct-v2.pptx`, `Board-Oct-summary.pdf`, linked to originating message; download and revise follow current rights.

## 8. Artifact Service and real PowerPoint authoring

```text
Understand request
  → Resolve required audience and report scope
  → Read authorized finance evidence
  → Independent source/tie-out verification
  → Storyline and per-slide structured content
  → Compose editable native PPTX slides
  → Render and inspect layout
  → Validate every material value and chart
  → Human review/revise selected slides
  → Persist artifact, version, source map and audit
  → Deliver actual PPTX file
```

**Primary AI PowerPoint authoring engine: Claude Opus 5.5**. It is already configured as default in `server/packs/designed.py` (`DesignRequest.engine="opus"`) and the report schedule in `server/packs/reports.py`. Designed decks go to an authenticated external runner as `agent="claude", mode="direct"`. **SlidePoise** remains an alternative. `server/packs/deck.py`/python-pptx creates deterministic source material and parses/checks PPTX; chat-export remains a separate basic function.

**Required integration:** expose existing Opus runner through governed Chief of Staff `artifact.presentation.create`, `.render`, `.verify`, `.revise`; add human review. Store concrete runtime provider model ID/version, prompt/skill hashes, input snapshot and file hash. Validate exactly the requested slide count, native editability, layouts/charts and metric+period+version finance provenance. The existing numeric membership check cannot establish semantic correctness. A `needs_review` deck is not verified; a scheduled run marked done after queueing is not a verified finished deck. Preserve queued-job idempotency, tenant/owner access and source checks; avoid unrestricted agent filesystem/shell.

## 9. Open-source reuse & license-checked repo shortlist

License labels below are based on the public upstream license/repository descriptions checked on 20 November 2026. They are **not** full legal due diligence for subdependencies, model weights, datasets or enterprise features. Pin versions and retain notices.

| Repository | Verified license | Role | Decision |
|---|---|---|---|
| [langchain-ai/deepagents](https://github.com/langchain-ai/deepagents) | MIT | Existing agent runtime, SkillsMiddleware and subagent patterns | **Reuse; existing** |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | MIT | DAG, checkpoint, pause/resume and state | **Reuse; existing** |
| [thesysdev/openui](https://github.com/thesysdev/openui) | MIT | Streaming generative UI, React, interaction cards | **Reuse/evaluate exact packages** |
| [mlflow/mlflow](https://github.com/mlflow/mlflow) | Apache-2.0 | Existing ML + GenAI tracing/evals | **Reuse; existing** |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | Apache-2.0 | Cross-service spans and metrics | **Add instrumentation** |
| [scanny/python-pptx](https://github.com/scanny/python-pptx) | MIT | Deterministic source deck, PPTX parsing and verification | **Supporting library; Opus 5.5 is primary AI deck author** |
| [gitbrent/PptxGenJS](https://github.com/gitbrent/PptxGenJS) | MIT | Optional TS slides and chart generation | Evaluate later, not duplicate now |
| [docling-project/docling](https://github.com/docling-project/docling) | MIT code; model licenses separate | Document processing and tables | Pilot in sandbox |
| [microsoft/markitdown](https://github.com/microsoft/markitdown) | MIT | Lightweight Office/document ingestion | Optional, sandbox privileged I/O |
| [Unstructured-IO/unstructured](https://github.com/Unstructured-IO/unstructured) | Apache-2.0 | Alternative ETL/document parsing | Evaluate only if needed |
| [plotly/plotly.js](https://github.com/plotly/plotly.js) | MIT | Optional analytical charts | Prefer existing chart widgets first |
| [langfuse/langfuse](https://github.com/langfuse/langfuse) | MIT core; `ee` exceptions | Optional alternative AI observability UI | Not initially required; legal review for EE |
| [microsoft/autogen](https://github.com/microsoft/autogen) | Repo lists multiple licenses; archived/unmaintained | Another multiagent framework | **Do not adopt** |

Verified upstream license pages: [Deep Agents](https://github.com/langchain-ai/deepagents), [LangGraph](https://github.com/langchain-ai/langgraph/blob/main/LICENSE), [OpenUI](https://github.com/thesysdev/openui/blob/main/LICENSE), [MLflow](https://github.com/mlflow/mlflow/blob/master/LICENSE.txt), [OpenTelemetry](https://github.com/open-telemetry/opentelemetry-python/blob/main/LICENSE), [python-pptx](https://github.com/scanny/python-pptx/blob/master/LICENSE), [PptxGenJS](https://github.com/gitbrent/PptxGenJS/blob/master/LICENSE), [Docling](https://github.com/docling-project/docling), [MarkItDown](https://github.com/microsoft/markitdown/blob/main/LICENSE), [Unstructured](https://github.com/Unstructured-IO/unstructured), [Langfuse exceptions](https://github.com/langfuse/langfuse/blob/main/LICENSE).

**Claude Cowork is a UX inspiration, not a code dependency**: combine conversation and long work, allow clarifying questions, visible progress, document/deck creation, revision and review, but use Frontier Finance's own engines and strict financial policies. Source: [Anthropic explanation, Sept 16 2026](https://claude.com/resources/articles/cowork-is-now-claude).

## 10. Current-code implementation map

| Target | Existing code | Change |
|---|---|---|
| Agent runtime | `auto_ontology/harness/sidekick/agent.py` | Mode-aware routing, questions, resumed state and versioned evidence |
| Agent delegation | `sidekick/team.py`, `sidekick/crew.py` | Conditional invocation, structured outputs, full dependency planning |
| Tool safety | `sidekick/only_tools.py` | Preserve deny-by-default, add scoped skill reader without general filesystem |
| Tools/Capabilities | `sidekick/tools.py`, `sidekick/capabilities.py` | Typed finance tools and artifact interaction |
| Gateway | `auto_ontology/harness/gateway.py` | Object-level scope, side effect, audit event/outbox |
| Skills | `server/packs/library.py`, module skill files | Approved, on-demand, pinned version/hash |
| **User Memory** | `server/ecl_dashboard/personal.py`, `sidekick/proposals.py` | Consent receipt, edit/delete/export, context selection, TTL |
| State | `harness/state.py`, Postgres checkpointer | Durable human interrupts, resume and idempotency |
| Observability | `sidekick/trace.py`, MLflow | Parent-child Execution Tree, OTel, evals, privacy |
| Artifact Engine | Opus 5.5 via `server/packs/designed.py` and reports runner; `deck.py` as deterministic source/validator | Expose existing Opus engine to Chief of Staff with review, revision, precise model provenance and semantic finance checks |
| UI | `frontend/components/chatPage/AgentWorkspace.tsx`, dashboard widgets | Full Execution Tree, approval cards, personal memory and slide preview |
| Work | Existing Work engine and W01–W07 templates | Reuse business approvals, no shadow agent approval state |

## 11. Roadmap — user memory is explicitly included

| Phase | Priority | Deliverables | Acceptance |
|---|---|---|---|
| **R0 — Finance & audit safety baseline** | P0 | Close critical Variance/Predictive/Three-Statement issues; canonical event IDs; baseline permissions and source/version contracts | Independently executed financial/role regressions; audit for material writes |
| **R1 — Typed finance capabilities** | P0 | Forecast resolver/read/quality, FP&A statements, variance, scenario, shared scoped Gateway tools | Same metric/version values in UI, chat and Work; no unauthorized data |
| **R1a — Modular access (required)** | **P0** | Freeze 9 business module IDs; user-module assignments; CFO/Admin all-enabled-module exceptions; effective access across UI/API/Agent/Company Brain; access migration | Ordinary users default deny after migration, CFO/Admin exceptions correct, tenant/role/sensitive-data/approval isolation passes |
| **R1b — Company Brain Business Truth** | **P0/P1** | Governed KPI/business object schema, certified object resolver, module publication events, idempotent projections and versioned evidence | Agents resolve authorized certified business truth, stale/unauthorized objects denied, no contradictory official values |
| **R1c — Product Metrics / Telemetry separation** | **P1** | **Separate production databases/stores** for product analytics and OTel/MLflow observability; isolated pilot schemas only as transitional deployment; independent retention and roles | Raw telemetry not indexed as business facts; product usage, technical spans and mandatory finance audit remain independently governed |
| **R2 — User Memory & Personalization** | **P0/P1 explicit workstream** | Audit existing personal/business memory; consent UX; edit/revoke/export/delete; profile preferences; contextual retrieval; policy, TTL | MEM-01…MEM-10; per-user tenant isolation; memory never financial source of truth |
| **R3 — Human Interaction & LangGraph resume** | P1 | Question/choice/review/approval cards, persisted WAITING_FOR_USER, exact-run resume, durable cross-screen tasks and notification center, no arbitrary 4-option rule | No duplicate actions; correct actor and source; meaningful questions only |
| **R4 — Cowork-like artifacts** | P1 | Boarddeck Brief → story → native editable PPTX → render → QA → revise → delivery and **conversation artifact history**, followed by Word/PDF | Actual file exists; source-tied values; editable and reviewed deck |
| **R5 — Audit, Traces & Observability** | P1 | Full event DAG, Execution Inspector, notification outbox and delivery metrics, OTel+MLflow, privacy-safe traces, run/cost/quality dashboard | Mandatory audit and correlation, measured performance and verified redaction |
| **R6 — Deep Agents efficiency** | P1 | On-demand skills, capability-based tool resolver, conditional investigators, dependency DAG, evals | 100+ tests of tool selection/accuracy/latency/cost; no needless subagents |
| **R7 — Production pilot and expansion** | P2 | 10 experiences integrated, cross-screen completion and conversation artifacts, role-based access, threat and regression testing, rollout/admin docs | All P0/P1 gates actually executed; no falsely claimed features |

**Important sequencing:** R0 includes required audit-event semantics immediately; module rights and Company Brain certified business truth (R1a/R1b) are foundational to further AI integration, and should be built before exposing new cross-module agent tools. R1c isolates product metrics/telemetry; R5 expands full observability, **not** mandatory finance audit. Personal user memory remains a separate R2 product capability and cannot replace Company Brain.

### R2. User Memory acceptance checklist

1. **MEM-01** explicit user consent before durable personal memory save; Save/Don't Save remain distinct.
2. **MEM-02** personal preference is never visible to a different user, even in the same tenant.
3. **MEM-03** strict tenant separation for personal context and business memories.
4. **MEM-04** user can review/edit/disable/delete/export; revoked memory stops being retrieved.
5. **MEM-05** use memory only for preference/context, never for EBITDA, cash balances, forecast prices or official figures.
6. **MEM-06** business SOP/tenant-wide memories require admin approval/versioning.
7. **MEM-07** sensitive personal data is not automatically retained; retention, access and erasure policy exists.
8. **MEM-08** weekly briefing/notification scheduling has separate explicit user authorization.
9. **MEM-09** agent execution includes non-sensitive `memory_id/version` provenance when materially used.
10. **MEM-10** changed preferences apply to new runs/resumptions under a documented snapshot rule, without silently rewriting old reports.

## 11.1 Implementation handoff and mandatory eval gate

The specification describes the target experience, but is **not by itself a ready-to-merge Claude implementation task**. For each vertical slice Claude must inspect the current code and deliver an EXISTING/PARTIAL/MISSING inventory, exact typed contracts, schema/migration and permission changes, worker/callback lifecycle, UI integration, test fixtures, test outcomes and rollback notes.

**Evaluation companion:** [Chief of Staff V3 Evaluation & Release-Gate Test Plan](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md). This contains six test tiers, cases for **all ten journeys**, and **15 dedicated Opus 5.5 presentation tests**. Tests must be executed, versioned and logged with exact command, pass/fail/skip, git commit, expected/actual, source/fixture hash, provider model ID (not only app-level opus label), costs and trace IDs; otherwise state NOT RUN.

**Presentation delivery gate:** For a ten-slide board deck, the existing Opus runner must return a genuine, editable, versioned PPTX with **exactly ten slides**, documented source/metric/period/version refs, validated chart figures, successful render/layout QA and correct user review/ownership. A deck that is merely queued or needs_review is not READY.

## 12. Testing and rollout requirements

| Suite | Key case |
|---|---|
| Finance | Source reconciliation and matching official version/period/units across all surfaces |
| Agent | Direct reads don't invoke specialist; investigators have only allowed tools |
| Security | No builtin filesystem/shell or untracked subagents; user/entity/BU/tenant scope tests |
| Human | Essential clarification, decision card, same-run resume, idempotent Keep/Discard |
| Artifact | Native editable PPTX exists; slide data/evidence refs; re-render and revision |
| Audit | Critical side effect fails closed if mandatory audit event cannot commit |
| Observability | Trace correlation, metrics, real vs estimated tokens, redaction |
| Memory | Consent, isolation, revoke, delete/export, policy and no official finance source |
| UI | Ten scenarios, interactive controls, accessibility and no fictitious execution status |

Execute the tests in the actual deployed environment with known expected fixtures. This architecture review **did not execute finance backend, agent integration, database, worker or end-to-end production tests**.

## 13. Scope and truth-status ledger

| Item | Status confirmed by static source review |
|---|---|
| Deep Agents runtime + restricted tool boundary | Existing |
| Capability Gateway, read tools and partial traces | Existing |
| LangGraph checkpoint and approval/Keep-Discard path | Existing |
| Personal and tenant/business memory storage | Existing, privacy lifecycle requires further review |
| Opus 5.5 designed PPTX runner and reports schedule | Existing code; external host model identity not independently attested |
| Unified four-mode capability router | Proposed/partial |
| Shared typed finance tools covering all modules | Proposed/partial |
| Safe progressive-disclosure skills | Proposed |
| Full Execution Tree for engines, AI, workflows and artifacts | Proposed |
| Chief of Staff-integrated Opus authoring, revision and human review | Proposed/partial; reuse existing runner |
| Ten interactive HTML experience mock screens | **Built as standalone UX prototype**, not production integration |
| Runtime model / finance / E2E tests for this proposal | Not performed |

**Closing architectural principle:** Skills instruct; tools execute governed capabilities; finance engines calculate; Work owns business approvals; memory personalizes with user consent; agents investigate hard questions only when justified; audit proves authorization; traces explain execution; OpenUI makes results usable.
