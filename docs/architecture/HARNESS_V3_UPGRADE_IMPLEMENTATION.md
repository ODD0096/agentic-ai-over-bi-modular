# Frontier Finance — Agent Harness V3.1 Upgrade: Technical Implementation Contract

**Decision date:** 21 November 2026  
**Lifecycle:** **PLANNED UPGRADE; NOT YET COMPLETELY IMPLEMENTED**. This contract is not a test report. Existing Deep Agents / LangGraph and Sidekick functionality remain in use.  
**Primary roadmap:** [Root ROADMAP.md](../../ROADMAP.md) (**Variance P0 → Predictive P0 → FP&A Financial Forecast P0**, with Company Brain, audit and access controls in parallel).  
**Product journeys:** [Chief of Staff V3: 10 experiences](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) · [Workspace blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md) · [Company Brain and module access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) · [Evaluation plan](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

## 1. Executive technical decision — upgrade, not rebuild

**Existing to retain:** the FastAPI backend, module-owned business Workspaces, direct financial engines, versioned metric registry, Work Engine, Deep Agents + LangGraph, Postgres checkpointer, Capability Gateway, structured tool restriction, AI agent registry, OpenUI-supported UI, existing Personal and Business Memory stores, MLflow, Work audit, and the existing **Claude Opus 5.5 Designed Deck runner**.

**What V3.1 upgrades:** mode selection, authorized Company Brain-first discovery, typed finance reads/simulations, dynamically selected approved skills/tools, unconstrained but relevant contextual human questions, durable long-running work and screen changes, actual execution provenance, per-conversation artifact history, controlled Opus deck revisions, observability and evals, consented personalization, and module-level user grants.

**Non-goals:** no separate agent platform; no one physical DB per module; no independent financial calculations in the LLM; no automatic Work-cycle start through free-form chat; no bypass of `OnlyTheseTools` to give generic shell/filesystem access; no second approval engine, no replacement of the existing Opus 5.5 PPTX runner, no claiming that a catalogued capability is already deployed.

### 1.1 What changed from Harness V2

| Dimension | V2 and observed code foundation | V3.1 target | Current label |
|---|---|---|---|
| Runtime | Deep Agents and LangGraph checkpointing in `harness/sidekick/agent.py` | Retain, add explicit bounded execution modes, dynamic approved context and durable work | EXISTING → EXTEND |
| User interaction | `ask_user` fixed four-choice style (max questions) and Keep/Discard proposals | One focused question when essential; choices, free text, review, approval, pause/resume tied to exact run | PARTIAL → EXTEND |
| Tool security | Gateway + `OnlyTheseTools`; agent receives only allowlisted tools | Effective tenant + **module** + entity/BU/classification + action scopes; per-run tool resolution; mandatory audit | PARTIAL → EXTEND |
| Financial data | `forecast.read` Predictive, `scenario.preview` Cockpit, other backend paths | Typed Variance, Predictive/FP&A forecast distinction, Three-Statement reads, status/version and proof across surfaces | PARTIAL → EXTEND |
| Company knowledge | Ontology, metrics, RAG and catalog paths exist | Company Brain is unified **certified business truth** resolver for every authorized agent | PARTIAL → EXTEND |
| Work | Dedicated Work/FP&A workflow runtime and approval gates | Workspaces own structured processes; approval records and results published to Brain | EXISTING → INTEGRATE |
| Deliverables | Chat exports and existing PPTX/Designed Deck paths | Genuine editable Opus 5.5 decks, source verification, review/revise, per-conversation artifact index | PARTIAL → EXTEND |
| Jobs | Checkpoint/streaming and some jobs; some in API process | Durable worker with task registry, notification outbox, idempotent recovery and deep links | TARGET |
| Tracing | Sidekick run steps/trace and MLflow components | Actual execution graph, per-node source/permissions/cost/latency, privacy-safe OTel + independent business audit | PARTIAL → EXTEND |
| User memory | `memory_personal`, `memory_business`, Keep/Discard | Explicit opt-in, edit/delete/export/expiry, per-user + tenant scope; not business data source | EXISTING → EXTEND |
| Access | Tenant modules, Admin assignment settings and Work roles | Ordinary users assigned enabled modules; CFO/Org Admin see all enabled modules, not approval/PII bypass | TARGET + MIGRATION |

These statuses reflect code/document **inspection**, not newly executed integration tests.

## 2. Shared runtime and ownership map

```mermaid
flowchart TB
    subgraph SURFACE["Independent Experience Entry Points"]
      DASH["Performance dashboards and Analyze"]
      WORKSPACE["Budgeting, Forecasting, Scenario and other Workspaces"]
      CHAT["Chief of Staff and contextual AI"]
      REPORTS["Reports / artifact library"]
      ADMIN["Admin / module grants / controls"]
    end
    subgraph APP["Application and Authorization"]
      API["Module APIs / BFF and backend identity"]
      CAP["Capability Registry / Gateway"]
      HAR["Agent Harness: mode selection, tools, skills, state and verification"]
      WORK["Work Engine: steps, approvals, workflow state"]
      POLICY["Tenant + module + object + action + SoD policy"]
    end
    subgraph BUSINESS["Business Execution"]
      ENG["Variance / Predictive / FP&A / Scenario engines"]
      AIF["Bounded AI Function"]
      AG["Deep Agents for investigations"]
      DECK["Existing Opus 5.5 PPTX runner + artifact verification"]
    end
    subgraph TRUTH["Certified Enterprise Business Truth"]
      BRAIN["Company Brain: object and metric resolver, approved facts, relationships and evidence"]
      RECORD[("Module schemas: actuals, plans, runs, workflow source records")]
      ART[("Artifact file store + conversation index")]
    end
    subgraph OPS["Separate Platform Operations"]
      AUD[("Mandatory business audit / outbox")]
      TLM[("Telemetry + OTel + MLflow database")]
      USG[("Product metrics database")]
      BG[("Durable task registry + notifications")]
    end
    DASH --> API
    WORKSPACE --> API
    REPORTS --> API
    ADMIN --> POLICY
    CHAT --> HAR
    API --> POLICY
    API --> ENG
    API --> WORK
    HAR --> POLICY
    HAR --> BRAIN
    HAR --> CAP
    CAP --> ENG
    CAP --> AIF
    CAP --> AG
    CAP --> DECK
    WORK --> ENG
    WORK --> RECORD
    ENG --> RECORD
    RECORD -->|"audited publish, idempotent projection"| BRAIN
    DECK --> ART
    ART --> CHAT
    API --> BRAIN
    HAR --> BG
    BG --> CHAT
    CAP -.-> AUD
    WORK -.-> AUD
    HAR -.-> TLM
    API -.-> USG
```

**The diagram is logical.** Direct dashboard/Workspace operations use authorized module APIs and do not pass through an LLM agent. The Gateway governs **agent-invoked** capabilities; shared API/policy contracts must still protect all entry points. Work state, finance values, semantic identity, checkpoints, notifications, and artifact files have distinct owners.

## 3. The four execution modes are not four user apps

| Execution type | When | Example | What NOT to do |
|---|---|---|---|
| `DIRECT` | Existing typed read, arithmetic or deterministic engine call | Read approved forecast, calculate EBITDA variance, scenario preview | Do not start autonomous agent just to fetch a KPI |
| `AI_FUNCTION` | One bounded registered LLM operation for explanation/extraction | Draft verified variance commentary / model quality summary | Do not allow free tool loop or invent numeric facts |
| `WORKFLOW` | Durable, staged, role-owned business process | WS2 Annual Budget, WS4 Variance Commentary, WS5 Latest Estimate | Do not start/approve/publish a structured process by freeform chat shortcut |
| `AGENT` | Open-ended investigation requiring uncertain next steps | Profitability decline across operational, contract and ledger evidence | Do not grant unrestricted SQL, tool access, approval or shell |

**Agent registry compatibility:** Existing `CLAUDE.md` requires every *LLM function*, including bounded `AI_FUNCTION`, to have a registered named agent/model operation and governance trace. **Registration does not imply a self-directed `AGENT` execution loop.** Keep registry/AI-budget hooks for every LLM invocation.

**Execution mode vs product entry point:** the user may act in a Dashboard, Workspace, Chief of Staff, Reports or Admin. The chosen **execution mode** is an implementation detail for a substep, not a reason to move the user into chat.

## 4. Harness components and contracts to implement

### 4.1 Understand, authorize and plan

Input context is server-validated: `tenant_id`, authenticated `user_id`, `module_id` grant, entity/BU, period, metric ID, comparator, approved/version policy, source/as-of, current UI location, conversation and run identities. User-supplied IDs are hints, never authority.

Proposed intent output:

```yaml
entry_point: performance_dashboard | fpa_workspace | predictive_workspace | chat
task_type: forecast_read | variance_explain | investigative | scenario_preview | artifact_authoring
execution_mode: DIRECT | AI_FUNCTION | WORKFLOW | AGENT
entity_scope: authorized_entity_ids
metric_id: canonical_metric_id
period: normalized_period
comparison: budget | prior_year | released_outlook | none
requested_business_action: READ | CALCULATE | DRAFT | SAVE | APPROVE | PUBLISH
required_skills: [approved_skill_ref_and_version]
allowed_capabilities: [typed_capability_id]
source_version_policy: latest_certified | explicit_version | as_of
run_id: persisted_server_run_id
```

**Target contract, not the current API schema.** Determine specific names from module registry and current Pydantic contracts before coding.

### 4.2 Company Brain-first data discovery

For any business knowledge question, a scoped agent should use:
- `brain.catalog.search`: only objects in effective tenant/module/classification scope;
- `brain.object.resolve`: certified business object, exact identity, state, source and version;
- `brain.metric.resolve`: right KPI/period/unit/comparator/version, **approved numeric values** or guarded value reference;
- `brain.relations.traverse`: bounded, filtered relationships; denied nodes do not leak even their existence;
- `brain.evidence.read`: permitted source evidence and document passages.

Those tools are **proposed interface names**; ontology/metrics/RAG already exist but a unified certified business resolver is not yet fully implemented.

**Source of truth interpretation:** Company Brain owns certified enterprise business meaning, facts and approved-value discovery. Actual source transactions, ML runs, Work decisions and source hashes remain durably stored in their owner module's schema/tables. Approved values can be safely materialized in Company Brain with provenance; **no one physical database per module**. Raw product analytics and technical traces belong to separate platform stores, not unrestricted Company Brain RAG.

### 4.3 Tool selection, skills and financial verification

- Skills are approved, **version-pinned instruction packages**, not executable privilege. Resolve only required skills for the task; do not reopen arbitrary Deep Agents filesystem/shell/task builtin access denied by `sidekick/only_tools.py`.
- Tools are allowlisted, registered and enforced by Gateway with strict input models, user/module/object scopes, timeout, budget, side-effect policy and result provenance. Different users see different tools based on entitlements.
- Preserve the existing no-background-text-to-SQL rule: arbitrary SQL generation is allowed only in the signed-in person's legitimate chat data turn. Background schedulers, tile refresh and agent-scheduled tasks must use registered, verified reads/metrics.
- Verification separates source completeness, GL/financial arithmetic, driver bridge tie-out, unit, entity/period/comparison, version/certification, evidence support and review status. A numeric residual is not proof of causality. Never turn missing data into zero.
- Material side-effect auditing is **fail closed** if ledger/outbox cannot record; best-effort telemetry failure does not block a safe read. Generic agent tools remain `read` or `propose`; governed business write/approve/release actions are controlled by owning module/Work APIs and authorized human gates, not by silently broadening `Gateway.invoke` policy.
- `DIRECT` and registered `AI_FUNCTION` outputs must be displayed as themselves in the Execution Tree, **not** fictional autonomous agent work.

### 4.4 Durable human collaboration

Replace fixed forced four-choice questions with **contextual UI**: one concise question if necessary, text field, single/multi-choice as appropriate, short review and approval actions, optional rework reason, explicit save/consent and bounded follow-up. A question is NOT required if entity, period and version are determined from authorized context.

Use persisted exact-run pause/resume with server-validated identity; never lose the task on screen navigation. A user clicking approval still triggers an actual module Work decision, not an LLM's implied approval. Replayed interrupts are idempotent and audited.

### 4.5 Durable jobs, notification inbox and artifacts per conversation

Proposed persisted references:
`task_run_id`, `tenant_id`, `owner_user_id`, `conversation_id`, `origin_message_id`, `parent_run_id`, `workflow_instance_id?`, `status`, `checkpoint_ref`, `created_at`, `updated_at`, `finish_event_id`.
Separate `artifact_id`, `version`, `parent_artifact_id`, file metadata, source/verification snapshots, `conversation_id` link, and per-recipient durable notification/outbox.

A long-running task must survive navigation/browser reload and worker restart or recover with an explicit failure. Complete only when output actually exists, passes relevant checks and is retrievable by an authorized user. The bell/notification opens the **original conversation** and originating artifact/run. Each conversation has its own **Artifacts** tab; global Exports remains. `NEEDS_REVIEW`, `WAITING_FOR_USER`, `FAILED` and `READY` are distinct states. System push is opt-in and optional; persistent in-app notifications are required.

### 4.6 Real PPTX: retain Opus 5.5

The current Designed Deck runner is already configured to select **Claude Opus 5.5** by default, with SlidePoise as an alternative and python-pptx support for deterministic decks/verification. V3 does **not** replace this engine.

Proposed flow: authorized briefing → Company Brain source/version resolution → finance verification → slide outline → Opus deck runner → real native PPTX → slide count/editability/layout/source-value checks → human preview/revision → versioned artifact file → conversation index → notification. **Chat transcript export is not equivalent** to the designed Board deck.

### 4.7 Memory, audit, monitoring and evaluation

- Extend existing per-user personal memory with opt-in, Keep/Discard, edit/delete/export, TTL, and per-tenant user isolation. Company Brain business facts, Work approval and personal memory remain separate.
- Store a durable human/material **business audit** and an independent technical execution trace. Correlation IDs allow one Execution Tree to show *actual* nodes, costs, latency, checks, actor and source versions, without exposing secrets or cross-module data.
- Use MLflow for model/AI experiment/evaluation and OpenTelemetry for cross-service traces; telemetry and **product usage analytics** are separate production datastores from business Company Brain and mandatory audit.
- Build a deterministic and measured eval suite: finance goldens, scope/tenant/module negative tests, correct mode selection, resume/retry/idempotency, no hallucinated finance figures, real Opus artifacts and UI snapshots.

## 5. Module-first ownership — the CFO and Admin exceptions

Retain **nine catalogued business modules** from `modules/_platform/catalogue.yaml` (52 catalogued features). Every module owns its capability manifest, UI Workspaces, relevant business workflows, finance calculation contracts and domain source records. Shared Harness, Work, data, Company Brain, BI and Predictive services are horizontal capabilities, **not** a waiver of business entitlements.

- Normal user: explicit one-or-more **tenant-enabled module grants**; deny by default for unassigned modules after reviewed migration.
- CFO: automatically has all **tenant-enabled module entries**, but not protected HR rows, unconditional approvals or system admin rights.
- Org Admin: automatically has all tenant-enabled module entries and administration functions; not automatic business gate approval or classified-data access.
- All: tenant boundary + entity/BU + object/classification + action permissions + SoD enforced server-side for UI, APIs, document RAG, graph traversal, agent tools, notifications and downloads.

**Source gap:** `packs/admin.py::person_has_module` currently has a permissive no-limit fallback; CFO's module-level exception needs explicit implementation and migration. Do not treat this target as deployed access control.

## 6. Existing-code implementation map — exact places to inspect

| Concern | Existing paths | Upgrade action |
|---|---|---|
| Entry and mode routing | `auto_ontology/harness/intent.py`, `router.py`, `runtime.py`, `sidekick/agent.py` | Explicit mode resolver for each request, keep deterministic fast paths |
| Chief of Staff | `auto_ontology/harness/sidekick/agent.py`, `team.py`, `crew.py` | Conditional Deep Agents/delegation, version/context aware |
| Skills/tools policy | `sidekick/tools.py`, `sidekick/only_tools.py`, `server/packs/library.py` | Approved skill resolver and minimum tools, preserve Gateway-only access |
| Gateway | `auto_ontology/harness/gateway.py`, `contracts.py`, `identity.py` | Effective module and object permissions, typed finance tools, audit semantics |
| Finance module | `auto_ontology/server/fpa/variance.py`, `model.py`, `forecast.py`, `scenarios.py` | Correct P0/P1 outcomes, typed versions and checks |
| Predictive | `auto_ontology/server/predict/forecasts.py`, `dataset.py`, `risk.py`, `store.py` | P0/P1 fixes, approved vs published lifecycle and source values |
| Modularity | `modules/_platform/catalogue.yaml`, `contract.py`, `registry.py`, `modules/budgeting_fpa/` | Keep 9 business module IDs, no duplicate module app or physical database requirement |
| Workspaces | `frontend/components/fpa/Wizard.tsx`, `WorkspacePanel.tsx`, `modules/budgeting_fpa/processes/WS01…WS09` | Workspace-owned business entry, real forms, review/gates |
| Work Engine | `auto_ontology/server/work/store.py`, `runtime.py`, `decisions.py`, `templates.py` | Reuse process state, task/user approval and existing outbox |
| Company Brain | `auto_ontology/semantic/`, `server/metrics/`, `harness/rag/` | Certified business fact/object resolver and guarded read tools |
| Agent registry / eval | `server/agents_registry.py`, `server/ai_governance/`, `modules/_platform/evals/` | Register bounded AI functions and agent runs; version policy + quality evaluation |
| Personal memory | `server/ecl_dashboard/personal.py`, `sidekick/proposals.py` | Consent, user lifecycle and contextual search |
| PPTX | `server/packs/designed.py`, `deck.py`, `reports.py` | Existing Opus 5.5 runner → verified editable artifact and revision service |
| Execution trace | `sidekick/steps.py`, `trace.py`, `harness/state.py` | Actual node tree, OTel, audit linkage and task persistence |
| UI | `frontend/components/chatPage/AgentWorkspace.tsx`, shared dashboard/analysis components | Cross-screen tasks, flexible question cards, true Execution Inspector, conversation artifacts and notification bell |

**Current code may have changed after source inspection**. Reopen the actual `main` file, interfaces and tests at implementation time.

## 7. Cross-cutting contracts, without duplicate service state

| Data and state | Authoritative owner |
|---|---|
| Business semantic meaning, certified objects and visible official values | **Company Brain / Ontology** with source-version/provenance |
| Draft plans, GL/ERP records, model artifacts/runs and underlying numeric evidence | Module source records in existing logical schemas/warehouse |
| Work approvals, role-owned processes, human gate decisions | Work Engine |
| Agent checkpoints and investigative steps | Agent Harness / LangGraph |
| Conversations and message links | Chat Service |
| Artifact file bytes, metadata, versions, conversation index | Artifact / Export services |
| User settings and consented preferences | Per-user personal memory service |
| Operational job registry, in-app notifications/outbox | Durable task/notification service |
| Business event audit / approval receipts | Mandatory audit ledger |
| Usage funnels, technical traces / MLflow | **Separate product analytics / telemetry stores** |

**Consistency:** use stable IDs, typed outputs, versioned source hashes and durable events/outbox. Never create a second unlocked official forecast in memory or an AI summary. An approved forecast must be discoverable via authorized Company Brain numeric fact reads; a denied user cannot learn even its existence.

## 8. Implementation sequencing — engine-first with a safe harness baseline

**Root priority must be preserved:** [ROADMAP.md](../../ROADMAP.md). Harden variance and forecasting first, with shared identity/audit/semantic contracts in parallel. Then complete the broader runtime experiences.

| Harness slice | Depends on | Build | Release proof |
|---|---|---|---|
| **H0 — Baseline & inventory** | None, in parallel with M0 | Pin existing gateway, Deep Agents, Work, memory, artifacts and current tests | Exact code SHA, current behaviour, tests and known blockers |
| **H1 — Effective authorization & Brain contracts** | Company Brain/module security M0/M7 foundation | Typed object/metric discovery, scoped module entitlements and policy guard | Denied module not discoverable; CFO/Admin visible only within limits |
| **H2 — Finance capability read layer** | Variance M1–M2, Predictive M3–M4, Financial M5–M6 | `variance.read`, forecasts, quality, statements, scenario typed calls (names proposed) | Same exact certified KPI/entity/period/unit/version as Workspace/dashboard |
| **H3 — Mode and skills upgrade** | H1–H2, keep default fast path | Resolve DIRECT/AI_FUNCTION/WORKFLOW/AGENT; approved skills and minimum tools | No agent for simple read; actual agent only when investigation needs it |
| **H4 — Human collaboration & process integration** | Work Engine and FP&A WS templates | Flexible questions, review, context, exact-run resume, process Workspace deep-links | Correct actor, no shadow approvals or generic-chat budget start |
| **H5 — Durable task and artifact delivery** | H3–H4, current Opus runner | Worker persistence, bell, origin chat, Artifact tabs, editable PPTX lifecycle | Browser/backend restart, no false Ready, verified file + version |
| **H6 — Memory & quality observability** | H0–H5 can be parallel in slices | Consent/management, audit/OTel/MLflow + versioned eval suite | No personal/cross-tenant leaks, exact trace and cost, executed evals |
| **H7 — Pilot & rollout** | M7 trusted business facts, H1–H6 gates | Ten journeys, rollout flags, access migration, negative tests, performance | Real end-to-end evidence and rollback plan |

**Prioritization nuance:** H0 and H1 are **immediate cross-cutting foundations** for Variance/Forecasting and must not be deferred to M9. Broad agent functionality remains downstream of finance P0 fixes.

## 9. Ten user journeys mapped to entry points and mode

| # | User request / experience | Correct starting surface | Typical implementation |
|---|---|---|---|
| 1 | Latest official **production** prediction | Predictive Workspace, Forecast widget or chat | `DIRECT` authorized certified Predictive run read |
| 2 | EBITDA variance vs budget | Performance Dashboard / WS4 / chat | `DIRECT` variance, optional bounded `AI_FUNCTION` |
| 3 | Profit down despite production up | Chief of Staff / Investigation Workspace | Investigative `AGENT` with governed tools |
| 4 | Brent −10% downside | Scenario Workspace | `DIRECT` simulation, draft until explicit save/approval |
| 5 | Start FY2027 budget cycle | **Budgeting & FP&A Workspace (WS2 wizard)** | **WORKFLOW**, user inputs and formal approvals |
| 6 | 10-slide CFO board PPTX | Chat / Reports / Artifact Workspace | Existing **Opus 5.5** deck runner; verified native artifact |
| 7 | Analyze EBITDA dashboard tile | Dashboard `✦ Analyse` popup | `DIRECT` metric, optional `AI_FUNCTION` commentary |
| 8 | Why model accuracy fell | Predictive Diagnostics Workspace | `DIRECT` quality, optional bounded `AGENT` |
| 9 | Contract vs invoice cost discrepancy | Document / Finance Workspace | Scoped document evidence + `AI_FUNCTION`, optional `AGENT` |
| 10 | Remember briefing preferences / weekly CFO summary | Personal settings, automation / contextual chat | Consent **MEMORY** + governed **WORKFLOW** + fresh finance reads |

**Forecast vs budgeting:** new Predictive model runs are initiated by Predictive Workspace; financial Latest Estimate and W02 approval are in FP&A Workspace (WS5). The Chief of Staff reads and explains official versions through Company Brain; it is not an alternative system of record.

## 10. Required evals, release gates and no fake PASS

Source: [V3 evaluation test plan](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md), [FP&A Workspace blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md), independent finance engine reviews, plus module eval runner.

1. **Financial golden results**: current Variance/Predictive/Three-Statement P0 and P1 fixes with truly independent numeric baselines and negative cases.
2. **Routing regression**: one known read stays DIRECT (no hidden agent); bounded commentary uses registered AI_FUNCTION; complex investigation executes allowed agent; structured workflow starts only in owning Workspace.
3. **Tool and skills security**: approved skill can be used without granting arbitrary tool/filesystem; all tools enforce real user/tenant/module and data scope; no background generated SQL from untrusted instructions.
4. **Brain permissions**: ordinary unassigned user sees no denied module object/name/count/citation; CFO and Org Admin can use all tenant-enabled module entry points but not protected classifications/approval shortcuts.
5. **Human and Work**: pause/resume/actor/SoD, rework, idempotency, rejection and permanent audit.
6. **Long jobs**: `BG-01..14` including navigation, browser/process restart, bell and original-chat deep links.
7. **Artifacts**: `ART-CONV-01..12` and `PPT-OP-01..15`; check native editable PPTX file actually exists and exact verified financial content.
8. **Memory**: `MEM-01..10` with consent, edit/revoke, per-user/tenant separation and no business-truth overwrites.
9. **Company Brain / module rights**: `MOD-01..12`, `BRAIN-01..19`, `FCST-01..18`, `WRES-01..15` executed with real DB/API fixtures.
10. **Observability**: raw telemetry isolated, source/ref metadata redacted, evaluation logs reproducible and cost/latency measured, not made up.

**Hard release gates:** no permission leak, misleading official/approved status, missing finance proof, side-effect without recorded audit, non-reproducible released outlook, wrong module ownership, or false finished notification.

Suggested commands are in the [root Roadmap](../../ROADMAP.md), `CLAUDE.md` and `docs/harness/02-acceptance-matrix.md`. A status is **PASS only after a real executed command with evidence**. The historic V2 harness test report must not be presented as a V3 qualification.

## 11. Source precedence and documentation maintenance

**Latest user architecture decisions (V3.1) govern the proposed target:** this implementation contract; [Company Brain/access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md); [Chief of Staff journeys](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md); [eval gates](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md); [root priority roadmap](../../ROADMAP.md). The large EN/NL [Agent Capability Architecture](AGENT_CAPABILITY_ARCHITECTURE.md) remains the detailed functional source, and older [V2.1 Harness spec](../harness/SPEC-v2.1-sidekick-harness-rag.md) and [9 Nov architecture decisions](../harness/01-architecture-decisions.md) remain **immutable historical evidence** of what was approved and implemented then. Do not overwrite historical verification to imply the newer V3 target passed old tests.

**Implementation truth still comes from current source and executed tests.** Where a proposed API name or route conflicts with the current code, first inspect and map it; do not invent a shortcut. Every new slice updates [Implementation Ledger](IMPLEMENTATION_LEDGER.md) and [Requirement Traceability](REQUIREMENT_TRACEABILITY.md) with actual tested evidence.

**Owner-relevant visual reference:** retain dashboard widgets and documented UI patterns, distinguish AI-prepared content, yellow formal gate milestones and the five-step FP&A Workspace wizard. Never force a business workspace process into a chat-first experience.

