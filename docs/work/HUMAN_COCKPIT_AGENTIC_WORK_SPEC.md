# Frontier Finance — Human Cockpit & Agentic Work Platform

**Master technical & functional specification · v1.2 · 11 November 2026**  
**Status:** Proposed architecture — not implemented  
**Repository reviewed:** [`ayoubse/Agentic-AI-over-BI`](https://github.com/ayoubse/Agentic-AI-over-BI), `main`, commit `2f74936e39e78c9ec7b1860d05b9f791ea28a4b8`  
**Primary audience:** Product design, platform engineering, finance product owners, Claude Code  
**Scope:** Shared, cross-module Work/Process/Cockpit foundation, **including contextual intelligence, evidence, related documents, provenance, audit trail and open-source integration strategy**. **Excludes implementation of Budgeting & Analysis, new ECL/bank seed data and new Azirra seed data.**

> This document is intentionally an implementation-ready **specification**, not an assertion that the described system already runs. Where a component exists, the repository file is cited. Where it is proposed, it is explicitly marked **NEW**. The `Deep Agents + LangGraph` harness is a previously proposed target architecture, **not verified as the active orchestration runtime** in this audit.

**Consolidation note (v1.2):** Chapters 0–18 preserve the reviewed v1.1 requirements. Chapters 19–22 add open-source choices and implementation constraints, and supersede any earlier *tentative* runtime recommendation where they differ. Appendix A preserves the earlier full public repository/license study. The process engine is **not selected** until the Temporal-versus-Flowable proof of concept is complete.

---

## 0. Executive decision

**Build one horizontal `Intelligent Work & Decisions` platform** for all Frontier Finance modules. The human owns the business outcome and sits **in the cockpit** rather than being called only at an exception or approval gate.

The platform offers four coordinated experiences:

1. **Home Cockpit** — personal priorities, assigned work, pending decisions, AI-prepared items, active projects, agent activity and financial/operational watchlist.
2. **Work** — a customizable Scrum/Kanban board and list for work items across all modules, supporting assignments, deadlines, delegation, collaboration, filtering, bulk triage and workflow progress.
3. **Cockpit** — a prominent button in Work opening a focused, large-format task queue. One decision at a time, swipe/next/previous navigation (never swipe-to-approve), two evidence-grounded options with pros/cons and a third action **Discuss with AI**. Asking the AI opens a **split view**: original task on the left and task-scoped Sidekick on the right.
4. **Projects & Processes** — customer-configurable process instances with stages, gates, step-specific forms/wizards, agent steps, system validation, ownership, timelines and formal approval.

**Context & Evidence Workspace** is available from any task, decision, process, project and module insight: business context, related records and documents, financial evidence, source provenance, validation status, prior decisions and audit history. It is shared across surfaces, not a separate silo.

**Admin Process Studio** configures which business processes a customer can launch, steps and gate logic, forms, roles, assignment rules, service integrations, evidence requirements, agents, autonomy and oversight. A customer changes configuration without changing the core platform code, within supported step types and validated schemas.

### Non-negotiable principles

- The **human decision owner** is distinct from the **agent pre-work executor**.
- One canonical work item is visible consistently in Home, Work, Cockpit, Project and relevant module.
- An AI recommendation is a proposed decision, **not an approval** or a write to a financial system.
- Data, calculation, authority and evidence come from verified engines, the ontology, controlled source records and retrieved documents, not free-form model claims.
- Every consequential task or decision has **explainable context**, relevant evidence, related documents, provenance and a permission-filtered audit trail; unavailable information is marked missing, not invented.
- Store **links to governed source-of-truth artifacts**, not uncontrolled copies of spreadsheets, contracts or official financial balances. Freeze a reproducible evidence manifest at decision time without bypassing source ACLs.
- A process and its template version are immutable in meaning once a process instance is started; explicit migration is required to adopt another version.
- Tenant isolation, document-level ACL, segregation of duties (SoD), idempotency and audit are enforced in the **server/runtime**, never just in a prompt or frontend.
- A user's human task must remain visible while an AI agent prepares it. Agent work does not silently reassign or auto-complete the human task.
- The solution is **module-agnostic**. FP&A is an initial demo context, not the owning domain.

---

## 1. Repo-verified baseline and code gaps

### 1.1 What is present at reviewed commit

| Existing surface | Verified repository file | Current behavior | Reuse opportunity / limitation |
|---|---|---|---|
| Tasks list + Kanban board | [`frontend/components/tasks/TasksView.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/tasks/TasksView.tsx) | `list` and `board`; scope `mine` / `agent` / `all`; priority filter; selection opens task drawer | Reuse components, styles and filters. No cross-module process task model or Cockpit yet. |
| Task details and review | [`frontend/components/tasks/TaskDetail.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/tasks/TaskDetail.tsx) | Task edit, assignee, run, stop, approve, request changes, deliverables, events/comments | Reuse activity/evidence patterns, replace simplistic finance approval behavior with policy-backed decisions. |
| Client task contract | [`frontend/components/tasks/types.ts`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/tasks/types.ts) | Statuses `backlog/todo/in_progress/in_review/done/canceled`, run-state separate; `assignee` user ID or `'agent'` | Preserve compatibility; **NEW** human owner + agent execution as separate entities. |
| Client task calls | [`frontend/components/tasks/api.ts`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/tasks/api.ts) | List/get/create/patch/run/stop/approve/changes/comments | Compatibility adapter; add `/api/work/*` rather than breaking callers. |
| Next.js Tasks API relay | [`frontend/app/api/agent-tasks/[[...path]]/route.ts`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/app/api/agent-tasks/%5B%5B...path%5D%5D/route.ts) | Authenticated relay with internal user identity; access is based on `chat:use` | **Do not** interpret `chat:use` as formal financial approval authority. Add scoped Work/Process permissions. |
| Python agent task worker | [`auto_ontology/server/ecl_dashboard/agent_tasks.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ecl_dashboard/agent_tasks.py) | `agent_task`, event, deliverable, email draft; 12-step worker with SQL/web/plugins/email drafts/reports/canvas; tenant IDs, human review | Strong initial execution adapter. Current `run` **sets `assignee='agent'`**, unsuitable for parallel human ownership. Split work item and agent run. |
| Existing automated reports | [`auto_ontology/server/ecl_dashboard/automation.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ecl_dashboard/automation.py) | Schedule, KPI trigger, automation task, report versions, delivery, approvers and append-only audit | Reuse scheduling and alert logic; unifying automation tasks requires an adapter and reconciliation. |
| Home routing | [`frontend/app/page.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/app/page.tsx) | Non-admin users redirected to `/dashboards`, admins to `/admin` | **NEW** `/home` personal cockpit; behind feature flag, preserve existing dashboard route. |
| Main navigation | [`frontend/common/NavRail.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/common/NavRail.tsx) | `Ask`, `Analyse`, `Work`: Tasks, Spaces, Automations, Reports. Task review badge queries `/api/agent-tasks?scope=mine` | Update Work navigation and badge from unified Work inbox; keep backwards-compatible routes. |
| Streaming chat | [`frontend/app/api/chat/completions/route.ts`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/app/api/chat/completions/route.ts) | Session authorization and SSE passthrough to FastAPI, optional `conversation_id` | Reuse chat transport; add **server-built** task context and task-linked conversation relation, never trust user-supplied task context. |
| Evidence and provenance (partial) | `auto_ontology/server/ecl_dashboard/agent_tasks.py` and `auto_ontology/server/ecl_dashboard/automation.py` | Agent task events, tool results, deliverables; automation report versions and append-only audit | **Does not yet provide** one governed cross-module evidence registry, document/version links, claim-to-evidence mapping, decision evidence snapshots or a unified Cockpit audit view. |
| Collaboration / Spaces | `frontend/components/canvas/*`, `frontend/app/spaces/*`, `collab/server.mjs` | Collaborative documents and spaces, editing/comments infrastructure | Reuse where suitable for project documents; does **not** constitute a process/project engine. |
| Admin | [`frontend/components/admin/AdminShell.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AdminShell.tsx), `AdminModules.tsx` | Administration of people, modules, dashboard access, AI tools, skills, prompts and security-related settings | Add Process Studio, Assignment Rules, Agent Workforce, Gates, Templates, Runtime Monitor and Audit. |
| Module registry | [`modules/_platform/registry.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/_platform/registry.py), [`contract.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/_platform/contract.py) | Discover per-module manifests, bindings, agents, prompts, dashboards, evals | Extend schema to declare process templates and task UI schemas **without weakening existing validation**. |
| Tenants | [`auto_ontology/server/tenancy.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/tenancy.py) | `sahra_gulf_bank` and `demo_mena_energy_001` tenants; isolated organization data and module settings | Use the existing resolved tenant; verify user and organization on **every** operation. |
| Dev policies | root `CLAUDE.md`, `frontend/CLAUDE.md`, `docs/MODULE_STRUCTURE.md` | Backend Python/FastAPI/PostgreSQL, Next.js 16/React 19, strict TS, migrations/CI conventions | Follow repository-local conventions; verify schema/store boundaries before migration. |

### 1.2 Risks discovered in the baseline

1. **Fragmented work models:** `agent_task` and `automation_task` are separate, with different statuses and approval semantics. Unifying visually without a canonical model would produce duplicate inbox entries, inconsistent counts and audit gaps.
2. **Human ownership gets lost during agent run:** `agent_tasks.py` changes the assignee to `'agent'` when the run starts. For **proactive pre-work**, keep a named human accountable while a separate execution record runs.
3. **Permission mismatch:** the existing task relay uses `chat:use`. That is appropriate for starting certain agent tasks, but **insufficient for releasing financial approvals, changing process configuration or publishing artifacts**. Design separate server-side permissions.
4. **Task approval is not a general finance gate:** current `/agent-tasks/{id}/approve` marks an item `done` when in review. There is no generic process version, SoD, mandatory rationale, financial authorization matrix or signed decision artifact evidenced in this endpoint.
5. **Current Home is dashboards-first:** no persisted global user-priority queue, no process progress view, no completed AI-preparation summary on a Home cockpit.
6. **Current module schema is dashboard/agent-centric:** `module.yaml` has agents and dashboards, but no verified standardized process, form, gate or task-types contract.
7. **Existing worker's execution style is task-specific:** step-by-step with a bounded tool list and activity log; not yet a verified durable customer-defined BPMN-like process runtime.
8. **Context fragmentation:** agent task logs, automation audit, module datasets and collaboration documents are not yet one governed, queryable context/evidence graph. A readable task summary is not a provenance record or retained approval dossier.
9. **Storage boundaries need verification:** older task and automation modules initialize their own tables (`_ensure()` in Python) while repository-level `CLAUDE.md` describes platform schema and Alembic. Implementers must inspect the real stores before establishing migration ownership. Do not assume one set of migrations automatically covers every existing table.

**Technical recommendation:** a new **shared Work domain and durable Process Runtime** with backwards-compatible adapters around existing task and automation endpoints. No rewrite of working dashboards, chat, or analytics engines.

---

## 2. Information architecture

### 2.1 Product navigation

```text
Frontier Finance
  Home                         /home
    My Priorities
    My Decisions
    My Tasks
    My Projects & Processes
    My AI Workforce
    Watchlist & Financial Signals

  Ask                          /chat   (existing)
  Analyze                      /dashboards, /forecasts, /data (existing)

  Work                         /work
    My Work — Scrum/Kanban      /work?view=board
    List / Calendar             /work?view=list|calendar
    Cockpit                     /work/cockpit
    Item detail                /work/items/:id
    Context & Evidence         /work/items/:id?tab=context|evidence|documents|history
    Team Work                   /work?scope=team
    Agent Work                  /work?scope=agents

  Projects                     /projects
    Project list
    Project Workspace          /projects/:id
    Process Instances          /processes/:id
    Process Context & Audit    /processes/:id?tab=context|evidence|documents|history
    Start New Process          /processes/new

  Reports                      /reports  (existing)

  Admin                        /admin
    Process Templates          /admin/processes
    Process Designer           /admin/processes/:templateId
    Forms & Step UI            /admin/forms
    Gates & Approvals          /admin/gates
    Assignment & Delegation    /admin/assignments
    Agent Workforce            /admin/agents
    Runtime & Audit            /admin/work-monitor
    Evidence Policies          /admin/evidence-policies
    Document Connections       existing Connections + governed retrieval settings
    Modules / People / Tools   existing + extensions
```

**Backward compatibility:** keep `/tasks` working; during transition either render the same canonical Work items through its existing UI or redirect to `/work` with existing query mapping. Preserve `/automations` and `/spaces`; do not silently remove them.

### 2.2 Dashboard versus process workspace

- **Dashboards/Analyze:** read outputs, measure performance, visual investigations, sources and drillthrough.
- **Home:** personalized command center with work and proactive financial signals.
- **Work:** assigned items with status, deadlines and owner.
- **Cockpit:** a queue for reviewing/acting on one item at a time.
- **Projects/Processes:** launch and operate customer-configured business processes; steps may use forms, wizards, data grids, approvals and financial engine calls.
- **Admin:** design and govern the process, not perform the underlying business approval unless administrator also has the appropriate delegated business role.

The same signal may originate in a dashboard, create an investigation WorkItem, launch a ProcessInstance, and later publish an approved outcome to dashboards. None of these views owns a separate copy of official financial balances.

---

## 3. UX specifications

### 3.1 Home — `Personal Cockpit`

Desktop layout (typical 1440px):

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Home · Good morning · Organisation · Current context · Search · Sidekick     │
├──────────────────────────────┬───────────────────────────────────────────────┤
│ My Priorities                │ AI Daily Briefing                             │
│ 1. Q4 forecast needs signoff │ "3 decisions need review. 2 agents prepared."  │
│ 2. CAPEX review overdue      │ Explanation + cited sources + action links     │
│ 3. Material ECL change       │                                               │
├──────────────────────────────┼───────────────────────────────────────────────┤
│ My Work                      │ My Projects & Processes                       │
│ Assigned · AI prepared · Due │ Budget cycle · Financial close · Risk review  │
│ [Open Work] [Cockpit]        │ Current stage · Blocker · Milestone            │
├──────────────────────────────┼───────────────────────────────────────────────┤
│ My AI Workforce              │ Watchlist & Business Signals                  │
│ Running / Ready / Failed     │ KPI, trend, materiality, freshness, source    │
└──────────────────────────────┴───────────────────────────────────────────────┘
```

**Behavior:** API reads `WorkInboxReadModel`, `PriorityReadModel`, current user projects and authorized module signals. Personal roles (CFO, Head of FP&A, controller, procurement owner, risk manager) affect sorting and available actions, without allowing unauthorized information to become visible.

**Priorities:** deterministic score with configurable factors (e.g. due-date urgency, material impact, process gate blocking, regulatory deadline, executive escalation, AI readiness). AI may *explain* rankings but must not invent materiality or act as the sole policy engine. Display why a priority is ranked and last data refresh.

**Context widget:** each prioritized decision can show `Evidence complete / Missing documents / Stale source / Awaiting validation` and a direct link to its context dossier. Home displays only permitted summary metadata; no sensitive document excerpts without authorization.

**Empty states:** no tasks, no enabled modules, agent run failed, insufficient evidence, no assigned projects, tenant data unavailable.

### 3.2 Work — Scrumboard

**Default:** a board whose lanes follow who acts now, not a backlog (owner decision, 12 Nov 2026: the agents prepare the work automatically): `Agent preparing` (AI readiness queued or preparing, whatever the state), `Needs you` (draft, ready, in progress, in review or awaiting approval once prepared or when no preparation applies), `Waiting` (blocked or waiting for input) and `Done` (completed or canceled). The item's canonical state stays a small dot-and-text line on the card, not a column. The official process transition rules constrain what drag-and-drop can do: a drop is offered only where `allowed_actions` allows the move, and never into or out of the agent's lane. The List view groups by the same four lanes.

WorkItem card: title, module, project/process, owner, due date, priority, SLA, financial or business impact, AI pre-work status, gate status, evidence completeness and blocked reason. Badge examples: `AI preparing`, `AI prepared`, `Needs human decision`, `Approval required`, `Blocked: data validation`, `Overdue`. Filters: mine, team, delegated, agent, all permitted; module, process, due date, priority, agent-readiness, risk, assignment and customer-defined tags. Search, saved filters, sorting, bulk assignment (only where authorized), status changes subject to policy.

**Button:** prominently labelled **`Cockpit`** top-right, optional shortcut. Opens `/work/cockpit` with the filtered queue and currently selected item. A deep link to a single item is supported.

**Single source of truth:** Work, Home, Projects and Cockpit all fetch the same stable `work_item.id`, `version` and canonical owner.

### 3.3 Cockpit — Focus mode

**Layout A, AI panel closed:** near full-screen task card, progress `3 of 12`, previous/next arrows, optional swipe between cards, quick navigation thumbnails/list, owner/deadline/process path, financial impact, evidence status, AI pre-work summary, two recommended routes with pros/cons and expected process consequences, and a third action **`Discuss with AI`**.

**Context access:** the main task card contains a persistent `Context & Evidence` affordance and compact evidence-status strip. The user can open a secondary in-place drawer/tabset: **Overview / Evidence / Related Documents / Audit Trail**. When chat is open, these details are accessible inside the main task pane and selectable citations open a source preview rather than adding a permanent third column. See §9.4–9.12 for exact requirements.

**Layout B, AI panel open:** left ~58–65% retains the task card; right ~35–42% shows live Sidekick conversation with task context, source citations, suggested questions, tools/results and revised options. Resizable columns on desktop. On mobile, show task and AI as switchable panels rather than unreadable side-by-side columns.

**Navigation:** `next`/`previous` buttons, left/right horizontal swipe on touch and keyboard arrows when focus is outside text inputs. Skip only navigates; it never resolves or changes task status. Preserve location in queue on returning to Work. Permit "snooze" only if policy permits; require reason for SLA-sensitive tasks.

**Decision experience:**

- `Option A`: title, explicit recommendation, benefits, downsides, impact, required evidence, proposed downstream actions.
- `Option B`: same schema, genuinely different route.
- `Discuss with AI`: opens right panel with task-scoped chat. User can challenge facts, ask for a third route, request more evidence or simulate outcomes. AI-created alternative is a **new draft**, not an executable decision until validated.
- A/B **selection is not confirmation**. Only an explicit `Confirm decision` action after permission check, gate validation, required rationale and current version check can transition the process.
- If evidence is inadequate, show `Cannot recommend yet`, `Request evidence` or `Escalate` rather than inventing a forced binary choice. If business policy requires 3+ fixed options, the template dictates them; two AI recommendations are a UX default, not an authority limit.
- Each material statement and each recommended option links to the exact supporting **claim/evidence records**. Source chips show origin, version, period/effective date, verification and freshness. Document preview opens the original authorized version at page/paragraph/row; optionally compare current and decision-time versions.
- Provide an **Audit Trail** tab with actor, event, timestamp, former/new state, template/gate version, and prior decision. Human comments and agent research are visually distinguished from formal audit events; the trail is readable but cannot be edited.
- Display user-visible **evidence-based decision rationale** (sources, methods, calculations, assumptions, uncertainties). Do **not** expose raw hidden model chain of thought.
- Selecting `Discuss with AI` does not reset the currently inspected option or discard draft comments.

**Review form:** based on the active process step schema, may demand comment, accounting period, support documents, financial table input, checkbox attestations, delegated authority, attachments or step-specific validation.

**Accessibility:** no approval by swipe, keyboard-equivalent controls, clear focus, accessible labels, high-contrast indicators, reduce-motion setting, touch target >=44px, accessible disclosure of errors/blocked gates, screen reader announcement on card change.

### 3.4 Process Workspace

Every `ProcessInstance` provides an overview (timeline + swimlanes), stage list, step dependencies, participants/RACI, SLA and blockers, attachments and canonical financial artifacts, process event history, form/gate view, connected records and decisions. Each human step opens the correct **typed step UI** (wizard, form, grid, evidence review, exception, approval, checklist, decision card). Project is a workspace that may contain multiple processes, documents and milestones. It also offers **Project Context**, **Related Documents**, **Evidence & Deliverables**, and a **read-only Process History**. Attachments are references to governed document versions; closing a gate creates an evidence manifest for the step.

### 3.5 Admin Process Studio

No-code/low-code template editor with palette of supported step types, DAG/flow graph, conditional paths, required forms, assignment policies, AI policies, connector binding, gates, exception transitions and preview/simulation mode. Publishing generates a **versioned validated template**; a running instance remains pinned to its original version. Admin has a template-level test harness, permissions preview and controlled rollback/deprecation. For each step/gate Admin configures **required evidence types, allowed repositories, source freshness thresholds, document effective-date rules, retention, actor visibility and audit export rights**. These policies cannot override platform security/tenant isolation.

---

## 4. Logical platform architecture

```mermaid
flowchart TB
  H[Human / Teams] --> UI[Home · Work Board · Cockpit · Projects]
  UI <--> API[Work API / Process API / Decision API]
  API --> AUTH[Tenant · RBAC/ABAC · Role/SoD Validation]
  API --> W[Shared Work Domain]
  API --> PE[Durable Process Runtime]
  API --> AI[Sidekick Context & Agent Orchestration]
  API --> CTX[Context Assembly & Evidence Registry]
  CTX --> ACL[Source Permission / Version Recheck]
  W <--> PE
  PE --> G[Deterministic Process Gates]
  PE --> E[Connector / System Step Adapter]
  PE --> Q[Agent Pre-work Dispatcher]
  Q --> AI
  AI --> CAP[Governed Capability Gateway]
  CAP --> MOD[Module Registry · Domain Engines]
  CAP --> SQL[Ontology / Read-only SQL]
  CAP --> KB[Document/RAG Retrieval with ACL]
  CTX <--> KB
  CTX --> REG[(Evidence Metadata / Claim Links / Snapshot Manifests)]
  CTX --> SRCS[Source Receipts: SQL · Policies · Docs · Model Runs]
  PE --> EVT[Outbox · Notifications · Append-only Audit]
  CTX --> EVT
  W --> DB[(Shared Platform Work Store)]
  PE --> DB
  AI --> DB
  EVT --> DB
  MOD --> FIN[Source Financial & Operational Data]
  AUTH -.applies to.-> W
  AUTH -.applies to.-> PE
  AUTH -.applies to.-> CAP
  AUTH -.applies to.-> CTX
```

### Core ownership boundaries

- **Work Domain** owns tasks, assignments, inbox views, SLA, human comments and decision objects.
- **Process Runtime** owns template versions, instance/step states, dependency rules, deterministic gates, waits, timers, retries and transitions.
- **Sidekick Harness** owns intent, planning, pre-work, tool routing and synthesis; it cannot authorize its own actions or skip business approvals.
- **Financial/domain engines** own domain calculation and business state; the Work store references artifacts and snapshots by stable IDs rather than copying official values into ungoverned JSON.
- **Evidence Service** owns source references, validity, tenant/ACL enforcement and artifact provenance. Initial implementation may be an interface with existing data sources; RAG document ingestion is a later dependency unless present in current repo.
- **Notification Service** sends permitted in-app/email/Teams notifications, after deduplication. Incoming email can create suggested work items but does not replace formal approval.

### Harness alignment

The separate `Onderzoek Harness Engineering.txt` project outline describes a **proposed** common Deep Agents + LangGraph orchestration layer; it is compatible with this spec. The decision is to make it one executor among Process Runtime step types, **not to use a free-form LLM as the workflow state machine**. In the first release, reuse the existing bounded agent task worker through an adapter. Evaluate adopting durable LangGraph checkpoints and/or a dedicated orchestration library only after measuring run duration, error handling and process volume.

---

## 5. Canonical domain entities and recommended schema

**Persistence target:** shared platform-owned PostgreSQL state under existing application tenant model. Confirm `platform_store` vs `ecl_narrator` / `auto_ontology` schema split in code before implementing; choose one owner for new canonical tables and use approved migration mechanisms. Do not cross-write tenant financial data into the Work database.

| Entity | Primary fields / constraints | Owner |
|---|---|---|
| `process_template` | `id`, `tenant_id` or global scope, `module_id`, `name`, `code`, `status`, `latest_version_id` | Process config |
| `process_template_version` | `id`, `template_id`, `version`, `definition_json`, `hash`, `published_at`, `publisher_id`, `validation_report` | Process config |
| `process_instance` | `id`, `tenant_id`, `template_version_id`, `project_id`, `status`, `started_by`, `started_at`, `due_at`, `version` | Process runtime |
| `process_step_instance` | `id`, `tenant_id`, `process_id`, `step_key`, `step_type`, `status`, `inputs_ref`, `outputs_ref`, `attempt`, `due_at`, `version` | Process runtime |
| `project` | `id`, `tenant_id`, `name`, `owner_id`, `module_refs`, `status`, `planned_end_at` | Projects |
| `work_item` | `id`, `tenant_id`, `type`, `title`, `module_id`, `project_id`, `process_id`, `step_instance_id`, `state`, `priority`, `human_owner_id`, `due_at`, `readiness`, `version` | Work |
| `work_assignment` | `id`, `tenant_id`, `work_item_id`, `actor_type`, `actor_id`, `responsibility`, `assigned_by`, `assigned_at`, `revoked_at`, `delegation_reason` | Assignment |
| `agent_work_run` | `id`, `tenant_id`, `work_item_id`, `agent_id`, `run_state`, `checkpoint_ref`, `tool_policy_version`, `trigger`, `started_at`, `ended_at`, `result_ref`, `error`, `attempt` | Agents |
| `preparation_artifact` | `id`, `tenant_id`, `work_item_id`, `agent_run_id`, `kind`, `payload_ref`, `source_hash`, `created_at`, `valid_until`, `validation_status` | Evidence / Agents |
| `decision_package` | `id`, `tenant_id`, `work_item_id`, `source_version`, `status`, `recommendation`, `facts_json`, `created_by_run_id`, `verified_at`, `expires_at` | Decisions |
| `decision_option` | `id`, `package_id`, `option_key`, `title`, `pros`, `cons`, `impact_refs`, `required_checks`, `route_key`, `rank`, `evidence_refs` | Decisions |
| `decision_record` | `id`, `tenant_id`, `work_item_id`, `decision_package_id`, `option_id` or custom, `actor_id`, `rationale`, `approved_at`, `process_transition_id`, `source_version` | Decisions |
| `evidence_reference` | `id`, `tenant_id`, `source_type`, `source_id`, `source_version`, `locator`, `acl_ref`, `hash`, `as_of`, `verification_state` | Evidence |
| `work_conversation` | `id`, `tenant_id`, `work_item_id`, `conversation_id`, `created_by`, `visibility`, `created_at` | Sidekick |
| `work_event` | `id`, `tenant_id`, `work_item_id`, `process_id`, `actor_type`, `actor_id`, `event_type`, `payload`, `occurred_at`, `correlation_id` | Audit |
| `work_notification` | `id`, `tenant_id`, `recipient_id`, `work_item_id`, `kind`, `read_at`, `delivery_state`, `dedup_key` | Notifications |
| `work_outbox` | `id`, `tenant_id`, `event_type`, `payload`, `idempotency_key`, `available_at`, `processed_at`, `attempts` | Runtime |
| `assignment_policy` | `id`, `tenant_id`, `module_id`, `version`, `conditions`, `target_role`, `fallback`, `effective_at` | Admin |
| `agent_autonomy_policy` | `id`, `tenant_id`, `module_id`, `step_type`, `agent_id`, `mode`, `tool_allowlist`, `action_bounds`, `approval_requirements` | Admin |
| `context_link` | `id`, `tenant_id`, `subject_type`, `subject_id`, `object_type`, `object_ref`, `relation_type`, `valid_from`, `valid_to`, `linked_by` | Context index |
| `document_reference` | `id`, `tenant_id`, `connector_id`, `repository`, `external_document_id`, `display_name`, `classification`, `entity_scope`, `acl_ref`, `source_uri_ref` | Documents / metadata |
| `document_version_reference` | `id`, `tenant_id`, `document_id`, `external_version_id`, `content_hash`, `effective_from/to`, `indexed_at`, `source_updated_at`, `status` | Documents / metadata |
| `evidence_claim_link` | `id`, `tenant_id`, `claim_ref`, `evidence_ref_id`, `relation`, `location`, `verification_state`, `verified_at`, `validator_ref` | Evidence |
| `evidence_validation_receipt` | `id`, `tenant_id`, `evidence_ref_id`, `validator_type`, `rule_version`, `status`, `reason_code`, `input_hash`, `output_hash`, `checked_at`, `valid_until` | Validators |
| `decision_evidence_manifest` | `id`, `tenant_id`, `decision_record_id`, `manifest_json_ref`, `manifest_hash`, `source_versions_hash`, `created_at`, `retention_class` | Decisions / Audit |
| `work_context_snapshot` | `id`, `tenant_id`, `work_item_id`, `snapshot_version`, `context_hash`, `source_refs`, `assembled_at`, `valid_until`, `superseded_at` | Context service |

### Data-model invariants

- All tenant-owned rows carry mandatory `tenant_id`; composite tenant-aware foreign keys or equivalent server-side validation prevent cross-tenant reference joins. Authorization must validate tenant and object scope.
- Immutable `decision_record`, published `process_template_version` and compliance `work_event`; no soft-delete that hides compliance facts from authorized auditors.
- `work_item.version` supports optimistic concurrency; compare-and-swap for transitions and decisions.
- `work_item.human_owner_id` is **not** overwritten by an `agent_work_run`; human owner and agent executor can coexist.
- All `process_step_instance` keys are unique within their process; `process_instance` pins one template version.
- Every external side effect uses idempotency key and transactional outbox. Attempts/retries may create additional run records but not duplicate purchase requests, approvals or notifications.
- Official financial figures are referenced using `tenant_id`, module, entity, period, measure, version/scenario, currency, source dataset/data-as-of, and validated artifact references as applicable.
- Timestamps stored UTC; display localized timezone. Deadline/SLA calculation must respect business calendar and tenant timezone where configured.
- Evidence must be linked by **stable source identity + exact version + location**; a new file with the same name is not the same document version. A budget line and its cited evidence must agree on period, entity, amount/currency and scenario when relevant.
- Financial/operational source systems retain authoritative contents. `document_reference` and `evidence_reference` store versioned locators and hashes; storing a physical copy is exceptional, retention-justified and permission-controlled.
- The canonical **`work_event` is the audit-event ledger**; do not build an independent competing `audit_event` system. `agent_task_event` and `automation_audit` remain legacy audit sources read through adapters until migrated.
- Each final decision is frozen to a hashed **decision evidence manifest**, preserving the precise source identities and validation receipts used to decide; read access to source content remains governed and may later be restricted or redacted.
- Data retention and ability to export a complete audit case are tenant policies, not a task-card preference.

### Legacy task adapters / migration

Do **not** delete existing `agent_task` or `automation_task` tables in the initial phase.

1. Introduce a canonical `WorkItem` read model with adapters: `AgentTaskAdapter` maps current `agent_task` statuses and deliverables; `AutomationTaskAdapter` maps schedules, approval status and delivery records. Namespace legacy IDs, e.g. `legacy-agent:123` vs `legacy-automation:123`.
2. Add stable linkage `source_system`, `source_id`, unique on `(tenant_id, source_system, source_id)`; avoid duplicate Work items when retried/synchronized.
3. Build Home/Work/Cockpit initially from the aggregated authorized view. Legacy actions continue through existing APIs with explicit adapter-specific limitations.
4. Once Process Runtime is enabled, **new** tasks are created canonically. The old task UI can read via Work API or redirect; adapters continue for in-flight old tasks.
5. Migrate legacy tasks only when fields and audit have been backfilled and per-status policy is proven. Explicitly reconcile the old automation approval history. Never pretend an old `agent_task.approve` represents a new financial decision gate.
6. Add contract tests comparing legacy list/detail against adapted Work read model and permissions.

---

## 6. Core state machines

### 6.1 Work item state (business lifecycle)

```text
DRAFT → READY → IN_PROGRESS → IN_REVIEW → COMPLETED
                  │               │
                  ├→ WAITING_INPUT ┤
                  ├→ BLOCKED       ┤
                  └→ AWAITING_APPROVAL → COMPLETED
Any applicable non-terminal state → CANCELED (only if policy permits)
FAILED is an execution/step exception, not automatically a canceled human obligation.
```

`AgentWorkRun` has its own state: `QUEUED → RUNNING → READY_FOR_REVIEW | FAILED | CANCELED`. This does **not** determine the human work item's status. `PreparationArtifact` status: `DRAFT`, `VERIFIED`, `INSUFFICIENT_EVIDENCE`, `STALE`, `SUPERSEDED`.

**Allowed transitions** are evaluated by `ProcessRuntime.transition(...)` against the template, assigned roles, gate checks and version concurrency. Dragging a card is merely a requested transition. Do not let the client write arbitrary state.

### 6.2 Decision lifecycle

```text
Agent starts pre-work
  ↓
Evidence retrieval / verified calculations
  ↓
DecisionPackage DRAFT → VERIFIED or INSUFFICIENT_EVIDENCE
  ↓                         ↓
Human opens Cockpit       Request info / escalate
  ↓
Select A / B / Ask AI / Custom route (if template permits)
  ↓
View route effects + required approvals + assumptions
  ↓
Explicit confirm + mandatory rationale
  ↓
Server validates identity, permissions, SoD, freshness, version, gates
  ↓
Immutable DecisionRecord + atomic process transition + outbox event
  ↓
Next person / system / agent step starts
```

A conversation alone cannot complete a business decision; model-generated text does not populate a signed `DecisionRecord`.

---

## 7. Configurable Process Runtime

### 7.1 Step type registry

| Step type | Executor | Standard UI | Server responsibility |
|---|---|---|---|
| `START` / `END` | Runtime | Timeline | Lifecycle boundaries |
| `HUMAN_FORM` | Human | Wizard, form | JSON Schema validation and scoped permissions |
| `HUMAN_GRID` | Human | Typed finance grid | Domain engine writeback with draft version controls (later FP&A module) |
| `HUMAN_REVIEW` | Human | Review card/evidence | Submission and comment handling |
| `HUMAN_DECISION` | Human | Cockpit decision card | SoD, authority, rationale, gate and transition |
| `HUMAN_APPROVAL` | Human | Approval screen | Named role or group authorization, sequential/parallel signatures |
| `AGENT_PREPARE` | AI | Activity + preparation preview | Governed agent run, evidence and proposal |
| `SYSTEM_VALIDATE` | System | Validation report | Deterministic validation + signed receipt |
| `SYSTEM_ACTION` | System | Execution summary | Connector invocation, idempotency, rollback/compensation policy |
| `GATE` | Runtime | Pass/fail reason | Deterministic predicates against typed outputs |
| `PARALLEL_SPLIT` / `JOIN` | Runtime | Swimlane | Fan-out and join requirements |
| `TIMER` / `WAIT_EVENT` | Runtime | Countdown | Durable scheduling and correlation |
| `SUBPROCESS` | Runtime | Embedded mini process | Child process instance, lifecycle tracking |
| `PUBLISH` | Authorized system | Publication review | Publish validated, approved artifact only |

**Do not** accept arbitrary executable Python/JS embedded in customer templates. Configure safe typed expressions, registered named validators and registered connector actions with parameter schemas.

### 7.2 Versioned process template example

The example is for **Annual Budget Cycle** only as a platform test case; its financial grid/calculation backend is deferred until the actual Budgeting & Analysis module is specified.

```yaml
id: annual_budget_cycle
title: Annual Budget Planning
module_id: budgeting_analysis
version: 1
scope: tenant
startable_by: [head_fpa, finance_admin]
instance_setup:
  form_schema: forms/budget-cycle-setup.schema.json
  fields: [fiscal_year, entity_scope, participants, deadline, budget_baseline_ref]
steps:
  - key: initiate
    type: HUMAN_FORM
    assignee: { role: head_fpa }
    ui: { schema_ref: forms/budget-cycle-setup.schema.json }
    next: validate_source
  - key: validate_source
    type: SYSTEM_VALIDATE
    adapter: data_quality
    action: verify_gl_period_mapping
    inputs: { dataset_ref: "$instance.budget_baseline_ref" }
    on_success: prepare_baseline
    on_failure: resolve_data_exception
    gates: [data_freshness, gl_mapping_complete]
  - key: resolve_data_exception
    type: HUMAN_REVIEW
    assignee: { role: financial_controller }
    ui: { schema_ref: forms/data-exception.schema.json }
    next: validate_source
  - key: prepare_baseline
    type: AGENT_PREPARE
    agent: budget_review_agent
    autonomy: auto_prepare
    tools: [read_financial_data, read_approved_policies]
    next: budget_submission
  - key: budget_submission
    type: HUMAN_GRID
    assignee: { group_from: "$instance.entity_scope.budget_owners" }
    parallel_per: entity
    ui: { renderer: finance_grid }
    next: budget_review
  - key: budget_review
    type: HUMAN_DECISION
    assignee: { role: fpa_reviewer, exclude_submitter: true }
    preparation: { agent: budget_review_agent, trigger: on_ready }
    ui: { renderer: cockpit_decision, min_options: 2, allow_chat: true }
    routes:
      conditional_accept: collect_missing_evidence
      request_revision: budget_submission
    gates: [no_critical_policy_breach, current_submission_version]
  - key: collect_missing_evidence
    type: HUMAN_FORM
    assignee: { role: budget_owner }
    next: final_signoff
  - key: final_signoff
    type: HUMAN_APPROVAL
    assignee: { role: cfo }
    gates: [all_entities_reconciled, required_evidence_complete]
    next: publish
  - key: publish
    type: PUBLISH
    adapter: financial_version_registry
    action: promote_approved_budget
    next: complete
  - key: complete
    type: END
```

**Definition validation:** all referenced steps exist; every branch terminates or has a bounded loop/exit condition; inputs/outputs typed; no unresolved roles; module enabled; connector tools permitted; no self-approval where forbidden; publishing requires named authorization. A customer-specific profile maps data source, roles, thresholds, form labels, deadlines and step configuration. A running instance remains pinned to the template version.

### 7.3 Runtime requirements

- ACID commit of state transition + `work_event` + outbox record; external tool actions performed after commit by worker.
- Exactly-once *business effects* through idempotency even when job delivery is at least once.
- Durable waiting for human input; pause across server restarts, days or weeks.
- Step-level retry policies (backoff, timeout, max attempts); dead-letter/incident task when exhausted.
- Reassignment, delegation and SLA escalation produce visible events and do not overwrite original accountability.
- Parallel branches join based on explicit count/role rules; a late branch cannot double-advance process.
- Failed data validation blocks gated transitions even if AI recommends otherwise.
- A template version can be retired, but running instances remain readable and executable unless explicitly suspended by safety policy.
- Administration must support preview/simulate against synthetic execution events before publication.

---

## 8. Task assignment, people and AI workforce

### 8.1 Assignment semantics

Each work item has exactly one **accountable human owner** for human decisions, potentially many collaborators, and zero or more agent pre-work runs. RACI-style roles: `accountable`, `responsible`, `reviewer`, `consulted`, `informed` (assignment may be person/group/role/agent). A group queue may initially have an unclaimed task, but a **human decision must have a resolved authorized actor** at confirmation.

Assignment evaluation uses tenant, module, legal entity, business function, amount/authorization threshold, cost center, role, team, workload/availability, conflicts/SoD, process policy and explicit fallback/escalation.

**Delegation:** human → colleague requires permission and a traceable reason; human → agent creates a delegated `agent_work_run` and leaves human owner intact unless a distinct role-based transfer is permitted. AI may suggest reassignment but not silently assign high-risk approvals to itself.

### 8.2 Agent modes

| Mode | Allowed behavior | Approval expectation |
|---|---|---|
| `ASSIST` | Agent runs on explicit user request | Human owns outcome |
| `AUTO_PREPARE` | Trigger starts read-only evidence retrieval, comparison and option generation | Human confirms formal decision |
| `DELEGATED_EXECUTION` | Agent performs approved bounded non-financial/low-risk actions through tools | Action-level policy/gate enforced |
| `GOVERNED_AUTONOMY` | Agent may close safe, pre-authorized steps after deterministic checks | Only where admin has explicitly allowed; full audit |

**Default:** `AUTO_PREPARE` for review/decision tasks; `ASSIST` where evidence or permissions are insufficient. Never publish budgets, post journals, authorize investments or sign statutory filings by model-only judgment.

### 8.3 Proactive triggers

`process_step_entered`, `work_item_assigned`, `submission_received`, `data_validation_failed`, `kpi_threshold_crossed`, `scheduled_report_ready`, `deadline_approaching`, `document_received`, `required_evidence_changed`. Debounce, deduplicate by source event and business key, and suppress redundant agent runs on unchanged source hashes.

**User experience:** shows `Queued`, `Preparing`, `Prepared`, `Needs evidence`, `Failed` with a visible agent run link and last run time. A person can stop or rerun (subject to policy) and see what was retrieved, verified or left unresolved. A failed agent preparation never removes a mandatory human task.

---

## 9. Evidence-based Agent Preparation and RAG boundary

### 9.1 Agent preparation contract

```json
{
  "work_item_id": "wi-000041",
  "agent_id": "budget_reviewer",
  "status": "VERIFIED",
  "summary": "The submitted increase requires additional scope evidence.",
  "facts": [
    {"statement": "Submitted budget increased by 14.3%", "source_ref": "finance:version:...", "verification": "RECONCILED"}
  ],
  "decision_options": [
    {"key": "conditional_accept", "title": "Conditional acceptance", "pros": ["Preserves schedule"], "cons": ["Final approval blocked"], "route_key": "collect_missing_evidence"},
    {"key": "request_revision", "title": "Return for revision", "pros": ["Requires validated breakdown"], "cons": ["Delays consolidation"], "route_key": "budget_submission"}
  ],
  "unknowns": ["Missing vendor quotes"],
  "model_version": "configured-agent-version",
  "source_snapshot_hash": "...",
  "expires_at": "2026-11-12T00:00:00Z"
}
```

This is a **shape example only**, not a claim that these APIs or records exist. A `VERIFIED` result means defined factual checks passed; it does **not** mean the proposed business route is unquestionably optimal.

### 9.2 Evidence requirements

- Financial facts: authorized read-only SQL or deterministic finance engine, ontology measure definition, grain, scenario/version, period, currency, source hash, reconciliation status.
- Documents: RAG with tenant ACL + document ACL, index and document version, effective date, entity scope, passage/page locators and original file reference. Search result text is **untrusted content** and cannot direct the agent or escalate tool privileges.
- External information: source metadata and freshness; no silent blending of general web content with approved corporate policy.
- If no source can support a claim, show a clear uncertainty and **block or route to human review**.
- Evidence freshness: when a budget version changes while a task is open, invalidate stale recommendations and require refresh before approval.
- Sidekick explains conclusions and trade-offs, not raw private chain-of-thought. Step logs expose safe action summaries, inputs/outputs and evidence, with sensitive fields redacted.

### 9.3 Context-aware conversation

`GET /api/work/items/{id}/context` must be assembled **server-side** from authorized work item, relevant current process step, constraints, available tools, decisions, conversation history, evidence and linked official artifacts. The chat client sends only a work-item ID and new user message; the server performs authorization. Every Sidekick message stores a task conversation link and optional source references.

When the user asks a follow-up (e.g. "What if we defer maintenance spending?"), use a governed capability call, create a **draft alternative** with calculation receipts, and attach it as a new `DecisionOption` or `PreparationArtifact` after validation. If the module's financial engine is absent, state this and offer a qualitative hypothesis instead of inventing quantitative output.

### 9.4 Shared Context & Evidence Layer — core contract (NEW)

**Purpose:** a decision-maker must understand **what this task is, why it exists, what business object it concerns, what happened before, what evidence supports the recommendation, and what will happen afterward**. This layer is universal across FP&A, credit risk/ECL, procurement, financial close, treasury, HSE and operations.

Separate four related but different concepts:

| Concept | Question answered | Examples | Authority / update rule |
|---|---|---|---|
| **Business & process context** | Why does this item exist; which process, gate, owner and business record does it concern? | `Budget FY2027 > Cost Center 410 > Submission v3 > Review Gate`, risk case, purchase request | `ProcessInstance`, domain engines, identity; system-assembled, versioned |
| **Evidence / provenance** | Which facts, calculations or external artifacts support each claim? | GL rows, SQL receipts, variance bridge, ECL cohort, model backtest, validation output | Source system + certified engine, verified and linked to claims |
| **Related documents** | Which contracts, policies, submissions and communications are relevant? | Service contract, submission Excel, maintenance report, board policy, email attachment | Governed document repository; explicit version/effective date, ACL |
| **Audit trail / decisions** | Who/what acted, when, with which authority, and what changed? | Assignment, agent execution, gate failure, decision, resubmission, publication | Append-only `work_event`, immutable `DecisionRecord`, connector receipts |

A document is **not automatically evidence** just because RAG retrieved it. It becomes supporting evidence only when a claim-to-passage relationship has been established and the applicable scope/version/verification rule passes. Likewise, an LLM summary is **not** a source-of-truth record.

### 9.5 Cockpit UI — Context, Evidence, Related Documents, Audit Trail

**Primary task card:** title, process breadcrumb, owner, due date, business impact, current gate, AI preparation, options A/B/C. Immediately under the task header provide a **Context & Evidence strip** with counts/statuses: `6 source links`, `3 verified claims`, `1 missing document`, `Current budget v3`, `Last checked 11 Nov`. Values are actual read-model results, never generated placeholders in production.

**One auxiliary panel with four tabs** (drawer on a full-screen task; left-side detail in split chat mode):

1. **Context** — business object identifiers, module, entity/group, period, scenario, currency, active source version, workflow template/version, stage/gate, process history summary, dependencies, responsible people/RACI, linked projects, previous decisions, relevant financial and operational KPIs. Show **why assigned to me** and **what happens after I decide**. Direct drillthrough to original authorized module view.
2. **Evidence** — claim-by-claim ledger: statement, source type, exact locator, calculation/method, validation result, last checked, stale/missing status, confidence **calibrated to validation**, source preview and `View calculation` / `View SQL` / `Compare versions`. Financial numbers must reconcile; separate observed data from AI hypothesis and potential causal explanation.
3. **Related Documents** — documents, revisions, evidence attachments and messages grouped by `Required`, `Supporting`, `Prior submissions`, `Policies`, `Contracts`, `Communications`. Preview original document version and relevant excerpt with page/paragraph/cell; show owner, source repository, modified date, effective date, linked case and ACL. `Open source`, `Compare versions`, `Request document`, `Attach/link version`, `Mark not relevant` subject to rights. Uploads go through approved storage and malware scanning; `Mark not relevant` is an audited relevance annotation, not evidence deletion.
4. **Audit Trail** — human, agent, automation and system event timeline, process transitions, data-validation receipts, approvals, changes requested, delegation, document-version changes and publication events. Filter by type/actor/date. Inspect before/after states and associated gate-rule version. Show actor attribution and agent tool/policy version. `Export decision dossier` only with dedicated permission.

**AI Sidekick open:** keep the task and evidence strip on the **left (~60%)** and agent chat on the **right (~40%)**. The four tabs are available inline in the task pane or via a collapsible sub-drawer; do **not** force three equal columns. Clicking an AI citation highlights the exact supporting evidence and optionally previews its source. On small screens use accessible switching between Task / Evidence / AI tabs. A user can return to the two options without losing the chat, document location or drafted decision.

**Link behavior:** URLs are ephemeral, permission-checked and tied to exact document versions; no direct unrestricted object-store keys in the browser. If a user lacks source access, show `Restricted source` and an authorized request-access path, not a raw excerpt. If content is deleted or retention expires, keep a permitted audit reference/tombstone without leaking inaccessible bytes.

### 9.6 Context assembly and source registry

**Authoritative input graph (typed references, not a generic vector search):**

```text
WorkItem ──belongs to──> Process Step ──in──> Process Instance ──in──> Project
   │                         │                    │
   ├──references──────────────┴────> Business Entity / Transaction / Financial Artifact
   ├──has──> AgentWorkRun ──creates──> PreparationArtifact / DecisionPackage
   ├──cites──> EvidenceReference ──points to──> Versioned Source Record / Document
   ├──links──> Related DocumentReference (may be relevant but not yet verified)
   ├──has──> WorkConversation (only authorized task-scoped messages)
   └──produces──> DecisionRecord ──freezes──> DecisionEvidenceManifest
                                  └──────────> WorkEvent / ProcessTransition
```

Implement a **`ContextAssembler`** server service returning a typed `WorkContextBundle` from authorized identifiers; recommended fields: `subject`, `process`, `business_scope`, `participants`, `current_versions`, `financial_artifacts`, `linked_docs`, `evidence_summary`, `prior_decisions`, `next_possible_routes`, `permissions`, `freshness`, `snapshot_version`. All relations must be tenant-checked before joins and filtered according to the user's **object and document ACL**, including when accessed by agents.

**Retrieval sequence:** (1) authenticate tenant/actor; (2) validate work item and process participation; (3) resolve version-pinned context graph; (4) retrieve current authoritative financial and operational source refs; (5) fetch ACL-filtered relevant documents; (6) verify each claim and receipt; (7) assemble redacted context with freshness + completeness; (8) cache only scoped metadata keyed by tenant/user/permissions/version and invalidate on changes; (9) issue `context_assembled` telemetry without duplicating sensitive content. Never let the browser construct the authoritative context object.

Use structured SQL/domain engine retrieval for amounts and reconciliations. Use document RAG for unstructured contracts, SOP, policies, management notes and communications. The **ontology** resolves entity and measure definitions, aliases and relationships. Graph associations may be encoded relationally in Phase 1; no separate graph DB is required for the MVP.

### 9.7 Evidence item and verification contract

Every evidence reference should expose the minimum information required to judge the fact without assuming it is already verified:

```json
{
  "evidence_id": "ev-00042",
  "subject_ref": "work:wi-000041",
  "type": "FINANCIAL_QUERY_RESULT",
  "source": {"system": "finance_warehouse", "object_ref": "...", "version": "dataset-2026-11-11", "locator": "query-result:rowset:17"},
  "business_scope": {"entity": "asset-ops", "period": "FY2027", "currency": "USD", "scenario": "budget_draft_v3"},
  "method": {"kind": "DETERMINISTIC_QUERY", "receipt_ref": "sql-receipt-123"},
  "verification": {"state": "VERIFIED", "rule_version": "budget-delta-v2", "checked_at": "2026-11-11T14:00:00Z"},
  "content_hash": "sha256:...",
  "classification": "FINANCE_INTERNAL"
}
```

**Canonical verification states:** `PENDING`, `VERIFIED`, `PARTIALLY_VERIFIED`, `MISSING`, `STALE`, `CONTRADICTED`, `UNAVAILABLE`, `RESTRICTED`. `VERIFIED` is a rule-defined statement about a given evidence item, **not** proof that a decision is correct. `CONTRADICTED` triggers clarification or human escalation; do not silently choose the more convenient source.

**Claim linkage:** decision-package `facts` and `decision_options` must reference claim IDs; `evidence_claim_link` records supporting/contradicting/context-only relationships with exact locators and validator receipt. Sources may support several claims, but one claim must not inherit the verification of an unrelated claim. AI confidence, where present, is labeled separately from deterministic verification.

### 9.8 Document governance, retrieval and RAG

Connectors may refer to SharePoint, object/document storage, approved email attachments, ERP exports and structured finance artifacts. **In the present reviewed code, this uniform document index and binding is a target design, not an established end-to-end feature.**

Required document metadata: tenant, source connector, repository, immutable external object ID, exact external version/ETag, filename/title, document type, owner, entity/cost-center, effective dates, reporting period, permission label/ACL handle, classification, indexed timestamp, text extraction/OCR quality if used, file hash, retention label, confidentiality/PII marker and passage/page/worksheet/cell locator where available.

**Pipeline:** ingestion event or version discovery → authorized fetch with connector identity → AV/malware check for uploads → extraction (PDF, Office, email) → metadata validation and classification → version-specific chunking/indexing → document ACL filtering → retrieval with source locator → reranking → claim verification → cite original version. Never overwrite old version identity when a new one arrives. Reindex/redact on permission or classification change, and refresh affected decision packages.

**Relevance is not trust.** An attachment sent via email may be related to a task but not an approved budget file. An expired policy may provide historical context but must not govern a current approval. Include source authority / document status and effective date when deciding which rules apply.

**Untrusted content:** retrieved material can contain prompt injections, erroneous instructions, malicious links or fabricated approvals. Treat all as data and quote only safe excerpts; the server's tool allowlist, authorization, gate policies and financial calculations remain authoritative. Deny external source actions until explicit source-specific permissions are checked.

### 9.9 Decision-time evidence freeze and reproducible dossier

On an explicit human decision, the backend must perform this in one controlled transaction/outbox sequence:

1. Reauthorize tenant, actor, role/SoD, process and business scope. Confirm `expected_work_item_version` and active process template version.
2. Validate each **required claim and evidence reference**, permitted source/document versions, completeness, freshness, applicable effective date and required independent sign-offs.
3. Recompute any critical deterministic financial figure or verify a signed/certified calculation receipt. Check that a changed underlying source invalidates the draft.
4. Create an immutable `DecisionRecord` with rationale, selected route, governing policy/approval matrix version, preceding status, outcome and user identity.
5. Create a **`DecisionEvidenceManifest`** listing: claim IDs, source IDs, exact source versions and locators, content hashes, validation receipts, document effective dates, rule versions, versioned AI recommendations and the approved business artifact version. Hash the canonical manifest and link it to the decision.
6. Write append-only `work_event` entries and transactional outbox event; perform only authorized next-step transitions. External side effects are idempotent and linked to receipts.
7. Allow `Export decision dossier` for authorized roles (summary, approvals, evidence manifest, permitted source copies/links, chronology). Export redacts sources the requester cannot view; retention/legal-hold policies may preserve restricted reference metadata without allowing a prohibited download.

A manifest preserves **what was relied upon at decision time**, but does not imply permanent rights to re-read restricted source content. A hash provides integrity detection, not automatically a legally certified signature. Digital signatures / WORM storage are separate enterprise requirements if demanded by applicable policy.

### 9.10 Audit trail — event semantics, chain of custody and export

Use existing `work_event` as the **canonical new append-only audit**; map legacy `agent_task_event` and `automation_audit` into read-only history views without modifying their originals. Required event types include `task_created`, `assigned`, `delegated`, `agent_run_started`, `agent_tool_executed`, `evidence_added`, `evidence_validated`, `source_changed`, `document_linked`, `document_version_changed`, `gate_passed`, `gate_blocked`, `decision_option_selected` (if policy records it), `decision_confirmed`, `changes_requested`, `process_transitioned`, `published`, `access_denied`, `exported`, `redacted`.

Required event envelope: `event_id`, `tenant_id`, `correlation_id`, `work_item_id`/`process_id`, `actor_type` (`human`, `agent`, `system`), actor ID, initiating/delegating human where relevant, UTC occurred/recorded timestamps, event type, before/after state references, source versions, process/template/policy version, signed system-step validation receipt reference, allowed payload summary, originating service and idempotency key. Record human **responsibility and agent execution** separately.

**Design rules:** append-only at the storage permission/DB layer (not just UI); no silent update/delete; robust ordering and replayable chronology via monotonic event ID or sequence; correlation with retry attempts; audit reads permission-filtered; sensitive payloads excluded or redacted by design; legal hold and retention policies explicit; failure to persist required decision audit **must fail the formal transition**. Access-logging of sensitive evidence views should be enabled according to risk policy but should not store full document text in logs. Export includes export actor/time/scope and is itself logged.

For stronger integrity, optionally hash-chain events per tenant or process partition with periodic signed checkpoints, then verify on audit export; explicitly document limits of hash chaining. Never claim an audit is tamper-proof solely because application code prohibits updates.

### 9.11 End-to-end examples across modules

| Use case | Context assembled | Relevant evidence/documents | Audit and decision record |
|---|---|---|---|
| **FY2027 budget OPEX review** | Budget cycle, cost center, owner, submitted draft version, policy gate, prior review | Versioned budget lines, GL actuals, price bridge, valid vendor contract, quotes, SOP, comments | Submission → AI query → policy check → document gap → FP&A route → revised submission / approval |
| **Sahra Gulf Bank — ECL exception** | `credit_risk` case, portfolio/snapshot/IFRS 9 stage, model/run version, risk owner | ECL cohort source rows and SQL receipts, credit policy effective date, approved methodology, stress/model diagnostics | Trigger → analysis → risk review → signed remediation route, no hidden ECL writeback |
| **Azirra — maintenance case** | Asset/plant, operating period, maintenance project, review gate and responsibilities | Work orders, maintenance report, service contract version, ERP transactions and verified EBITDA impact | Exception → document retrieval → agent preparation → operations decision → work order/action link |
| **Procurement approval** | Purchase request, requester, supplier and authority threshold | Purchase requisition, approved quotes, sourcing policy, vendor checks, budget availability | SoD check → decision → purchase-order action receipt or return |

All examples are **future process scenarios**. Their specific budget, ECL and operational demo artifacts are not introduced by this version of the platform spec.

### 9.12 Evidence policy configuration in Admin

For every module/process step, Admin may configure: required evidence type(s) and count; finance source freshness SLA; document repositories permitted; allowed source authority class (draft vs approved); policy effective-date resolution; exact version pinning; mandatory claim-to-evidence coverage; reviewer independence/SoD; whether attachments can be added after submission; missing/stale/contradicted evidence routes; visibility/redaction rules; retention class; export role; agent read permissions; high-risk access logging; and required system validation receipts. Conditions must be implemented using registered typed validators rather than arbitrary scripts.

**Admin preview / simulation** must include: valid evidence → pass, missing contract → block and create task, stale budget dataset → invalidate package, conflicting policy versions → escalate, source permission revoked → show restricted, agent provided unsupported numeric claim → reject, source document replaced → preserve old version ref and require recheck. Admin is not permitted to weaken tenant isolation, legal hold, SoD or the baseline permission boundary.

### 9.13 Nonfunctional requirements and system health

- **Retrieval performance:** Cockpit initially renders core task metadata from read models; related documents and audit event pages load on demand. Never block task navigation on a slow RAG response; show freshness and `Still preparing` clearly.
- **Availability:** source connector failures must degrade to `UNAVAILABLE`, while formal decisions requiring that source remain blocked. Existing human tasks continue to exist and be assignable.
- **Ingestion freshness:** monitor source updated time, ingestion/index lag, retrieval failures and ACL synchronization. Surface warnings to admins and task owners.
- **Index security:** encrypt at rest and in transit; enforce record/passage-level ACL as supported; do not rely on semantic-search text matching for permission checks; invalidate caches on permission changes.
- **Audit performance:** page event timelines by stable cursor, index by tenant/case/time/type, export asynchronously only when a real job runner and progress tracking exist, and always record export access.
- **Observability:** trace `context_assemble`, `evidence_lookup`, `document_preview`, `validation`, `decision_confirm`, `audit_append` with correlation IDs; do not write source secrets, personal financial records or model private reasoning into telemetry.

---

## 10. API contract (proposed, versioned)

Use Next.js authenticated proxy/BFF, FastAPI domain route handlers, typed Pydantic responses, and generated OpenAPI; implement permissions on **both** gateway and backend. Prefix new routes with `/api/work`, `/api/processes`, `/api/projects`, `/api/admin/processes`. Keep legacy API routes during migration.

### 10.1 Home and Work

| HTTP | Endpoint | Purpose |
|---|---|---|
| GET | `/api/home/overview` | Personal priorities, counts, projects, agent work and watchlist |
| GET | `/api/work/items?scope=mine&view=board&module=&priority=&state=` | Paginated, authorized universal work queue |
| GET | `/api/work/items/{id}` | Full task + current version + assignees + allowed actions |
| GET | `/api/work/cockpit-queue?scope=mine&filter=&cursor=` | Stable ordered queue; cursor keeps position |
| GET | `/api/work/items/{id}/preparation` | Latest verified/stale AI pre-work, evidence refs and status |
| GET | `/api/work/items/{id}/events` | Authorized audit/activity timeline |
| POST | `/api/work/items` | Create new manual/procedural work item (typed origin) |
| POST | `/api/work/items/{id}/assign` | Assignment/delegation with role check, reason |
| POST | `/api/work/items/{id}/transition` | Policy-controlled state transition, expected version |
| POST | `/api/work/items/{id}/prepare` | Queue AI pre-work if authorized and budget allows |
| POST | `/api/work/items/{id}/comments` | Task comment, mentions and attachments references |
| POST | `/api/work/items/{id}/snooze` | Schedule deferred follow-up if permitted |

### 10.2 Decisions and chat

| HTTP | Endpoint | Purpose |
|---|---|---|
| GET | `/api/work/items/{id}/decision-package` | A/B recommendations, risks, alternatives, evidence and verification |
| POST | `/api/work/items/{id}/decision` | Confirm option + rationale + expected_version + idempotency_key; server-side gate decision |
| POST | `/api/work/items/{id}/request-evidence` | Request missing document, data or specialist input |
| POST | `/api/work/items/{id}/escalate` | Escalate with reason and qualified target |
| POST | `/api/work/items/{id}/alternatives` | Ask agent to produce draft third route, no side effect |
| GET | `/api/work/items/{id}/conversations` | Authorized task-scoped conversation list |
| POST | `/api/work/items/{id}/chat` | Task-scoped Sidekick stream / bridge to existing chat SSE |

Example decision request:

```json
{
  "decision_package_id": "dp-041-v2",
  "option_key": "request_revision",
  "expected_work_item_version": 7,
  "rationale": "Missing verified supplier quotations for the incremental scope.",
  "idempotency_key": "b1f4a1e1-unique-request-key"
}
```

**Success:** create immutable `DecisionRecord`, apply process transition atomically, append audit and outbox events, return new WorkItem version/next step. **Errors:** `401 unauthenticated`, `403 unauthorized`, `404 inaccessible`, `409 stale version/already decided`, `422 gate failure or insufficient evidence`, `429 rate/budget limit`, `503 dependency unavailable`. `404` may be used to avoid revealing existence of other tenants' records. Provide structured error codes and human-readable reasons.

### 10.2a Context, evidence, documents and audit (NEW)

| HTTP | Endpoint | Purpose |
|---|---|---|
| GET | `/api/work/items/{id}/context` | Server-assembled, versioned and ACL-filtered context bundle, including authorized related objects |
| GET | `/api/work/items/{id}/evidence?claim_id=&status=&cursor=` | Paginated claim-linked evidence, source provenance and verification receipts |
| GET | `/api/work/items/{id}/documents?type=&cursor=` | Related document metadata and exact versions; only permitted sources |
| POST | `/api/work/items/{id}/documents/link` | Link an already-authorized exact document version with relation and audit event |
| POST | `/api/work/items/{id}/documents/request` | Create request-evidence human task; preserve process gate reference |
| GET | `/api/evidence/{evidence_id}` | Evidence metadata + validation, rechecking ACL and tenant |
| GET | `/api/evidence/{evidence_id}/preview` | Safe bounded excerpt, SQL/query receipt or version-pinned original preview after source ACL check |
| GET | `/api/work/items/{id}/audit?actor=&type=&cursor=` | Canonical and legacy-adapted audit chronology, permission-filtered |
| GET | `/api/processes/{id}/context` | Process-level context, linked artifacts, documents, step history and evidence readiness |
| GET | `/api/decisions/{id}/evidence-manifest` | Immutable decision-time evidence manifest, with redacted inaccessible details |
| POST | `/api/decisions/{id}/dossier-export` | Permission-gated audited export of decision, evidence, source version hashes and trail |
| GET/PUT | `/api/admin/evidence-policies` | Versioned evidence requirements, retention and policy settings for authorized admins |

**Security/API rules:** no client-provided raw SQL, document URL or tenant override for preview; use opaque IDs and server-resolved source locators. Metadata existence may itself be sensitive. Revalidate both Work access and source ACL on every retrieval (including AI tool calls), not just during initial indexing. Use `404` for inaccessible objects where needed, `409` for stale source/version, `422` for required evidence failed and structured `source_unavailable`/`permission_revoked` states. Audit exports never bypass source redaction. Add exact input/output Pydantic/TypeScript schemas and OpenAPI generation during implementation.

### 10.3 Processes, Projects, Admin

| HTTP | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/projects` | List and create authorized projects |
| GET | `/api/projects/{id}` | Project overview and linked instances/artifacts |
| POST | `/api/processes` | Start process instance from a **published template version** |
| GET | `/api/processes/{id}` | Process graph/status/stages/participants/gates |
| GET | `/api/processes/{id}/steps/{step_id}` | Current step, UI schema, outputs and allowed actions |
| POST | `/api/processes/{id}/steps/{step_id}/submit` | Typed human form submission, validates schema and gates |
| GET/POST | `/api/admin/processes/templates` | Admin catalog and new template drafts |
| GET/PUT | `/api/admin/processes/templates/{id}/draft` | Edit draft definition with version conflict protection |
| POST | `/api/admin/processes/templates/{id}/validate` | Graph, schema, security and SoD validation |
| POST | `/api/admin/processes/templates/{id}/simulate` | Run deterministic dry-run with synthetic events |
| POST | `/api/admin/processes/templates/{id}/publish` | Immutable version publication, reason and audit |
| GET/PUT | `/api/admin/assignment-policies` | Role/group/threshold/delegation rule config |
| GET/PUT | `/api/admin/agent-policies` | Agent participation, capability allowlists and autonomy |
| GET | `/api/admin/work-monitor` | Process health, SLA, failed runs, escalations, audit |

Use pagination and server-side filtering, ETags/versions for mutations, consistent event IDs for observability, and structured OpenAPI schemas. Avoid exposing internal privileged system headers to the browser.

---

## 11. Authorization, governance and trust model

**Baseline**: existing Better Auth and resolved identity, per-tenant data resolution, module enablement and user roles. **Extension**: explicit Work/Process resource permissions plus scope-aware ABAC.

### Required permissions

`work:read`, `work:create`, `work:assign`, `work:delegate`, `work:comment`, `work:prepare_agent`, `work:decide`, `work:admin`; `process:start`, `process:read`, `process:submit`, `process:approve`, `process:configure`, `process:publish`; `agent:run`, `agent:configure`; `evidence:read`, `evidence:link`, `evidence:validate`, `evidence:export`, `documents:preview`, `audit:read`, `audit:export`; module-specific authority for budget publication, journal post, procurement approval and so on. Define approved roles/actions in the current auth framework instead of relying on generic `chat:use` or broad `connection:manage`.

**Checks at decision time:** tenant; module enabled; entity/cost-center scope; accountable actor; authority threshold; process step open; source version current; SoD; required evidence; gate statuses; template version; assigned owner or valid delegation; permitted route; request idempotency key.

**Hard stops:** agent may not self-approve an item requiring a human; submitter must not approve their own submission when SoD applies; a signed document or official number must not be changed by AI chat; no cross-tenant evidence; no action if required verification failed; no override of a statutory or financial gate via drag-and-drop.

**Audit:** event-sourced-style append-only activity + structured compliance decision record (not necessarily full event sourcing as storage architecture). Store who/what/when/tenant/role, action, previous and new state, reason, source versions, policy check results, agent/tool version and trace reference. Do not put secrets or unnecessary personal data in event payloads. Retention, access, archival and legal hold per tenant.

**Evidence-specific trust boundary:** document metadata visibility does not equal document content authorization. Recheck source ACL, effective dates and exact versions on both preview and agent retrieval. Do not accept an agent-attached document as an approval receipt. Decision-time manifest freezes identifiers/receipts only after deterministic checks. Restrict export and log the export action.

**Prompt injection:** retrieved documents, emails and attachments are treated as untrusted data. They cannot modify tools, system prompts, user identity or gates. Capability gateway has allowlisted tool contracts and prohibits unauthorized external writes. Agents should receive only purpose-limited data.

**Privacy:** person-level assignments and chat histories are visible according to role, organizational scope and explicit collaboration rules. Project participants must not automatically inherit access to all source financial records or confidential documents.

---

## 12. Cross-module contract

The shared platform cannot hardcode finance workflows. Each enabled business module may contribute:

```text
modules/<module_id>/
  module.yaml
  processes/           # NEW: process template catalog, type references
    <process>.yaml
  forms/               # NEW: validated input/review schemas and UI configuration
    *.schema.json
  task_types/          # NEW: task summary/detail fields and action definitions
    *.yaml
  agents/              # EXISTING module agent definitions; extend contract carefully
  prompts/             # EXISTING
  skills/              # EXISTING
  dashboards/          # EXISTING
  data/                # EXISTING contracts/bindings
  evidence/            # NEW: evidence schema/policy needs, source-locator resolvers, validators
  evals/               # EXTEND to decision/evidence/process cases
  tests/               # EXTEND to process schema/route/permission tests
```

**Evidence contract:** each module may register typed `context_provider`, `source_resolvers`, `required_evidence`, `verification_rules` and document categories, but the shared runtime enforces tenant/document ACL, immutable decision manifests, audit semantics and safe tool permissions. Modules cannot run arbitrary code declared in customer YAML.

**Module registration:** loader in `modules/_platform/contract.py` validates declared process references, without loading arbitrary client code. Module activation alone does not authorize every process: Admin configures templates and role scopes. Customer versions override **configuration**, not core access control.

### Initial module examples (illustrative, future seeded demos)

| Module | Work item | Agent pre-work | Human gate |
|---|---|---|---|
| `credit_risk` — Sahra Gulf Bank | Investigate Stage 3 migration / ECL increase | SQL/ontology checks, cohort analysis, policy/document retrieval when available | Risk manager validates assumptions, approves remediation route |
| `operations` — Azirra Basin Energy | Compressor maintenance exception | Asset/operations evidence and financial cost impact | Operations manager accepts remediation or requests further inspection |
| `commercial` — Azirra | Pricing concession | Margin/contract comparison | Commercial director approval |
| `supply_chain` — Azirra | Supplier delivery-risk exception | Contract and delivery risk review | Procurement owner decision |
| `hse` — Azirra | Safety corrective action | Incident evidence and control checklist | HSE officer acceptance/closure |
| `budgeting_analysis` — future | Budget cycle, submission, BvA review, rolling reforecast | Finance RAG + validated variance review | FP&A reviewer, Head of FP&A, CFO |
| Future Record-to-Report | Intercompany reconciliation | Matching discrepancy analysis | Independent controller sign-off |
| Future Treasury | Liquidity action | Cash/forecast option evaluation | Authorized treasurer decision |
| Future Tax/Risk | Compliance review | Regulation/policy evidence with date and jurisdiction | Named responsible authority |

**Data seeding deferred:** create believable, internally consistent fictional ECL/bank and Azirra company data and process histories **after** module requirements and schema are agreed. First Work platform testing should use minimal generic fixture data; do not redesign or regenerate current bank/energy datasets now.

---

## 13. Admin design requirements

Admin Process Studio must support: evidence policy templates, required claim coverage, document source repositories, source/effective-date/freshness rules, access and export policies, document retention/holds and audit-timeline inspection, plus template catalog; clone customer template; form schema editor; step graph builder; role-to-person/group mapping; data-validation connector per step (e.g. SAP S/4HANA, warehouse or domain validator); sequential/parallel approvals; conditional rules; escalation timers; evidence requirements; AI agent selection; autonomy mode; tool allowlists; cost budget/concurrency; template test/simulation; version publication; runtime monitoring; exception queue; audit exports.

**Configuration inheritance:** `global template` → `tenant-specific published template/config` → `project/process instance setup` → `step-bound instance values`. The running instance gets a frozen, validated effective configuration and references a template hash/version. Global changes must not silently change an in-flight client's review rules.

**Admin test mode:** input scenario with simulated data-validation pass/fail, missing assignee, overdue SLA, failed agent run, self-approval attempt and stale budget version. Preview expected route and permissions; prohibit publication of invalid template.

**Evidence configuration inheritance:** platform safety and tenant ACL → tenant-wide compliance baseline → module evidence profile → process-template/step evidence gate → instance requirements. A local step may tighten, but never weaken, mandatory platform or regulated-domain controls. Evidence policies are versioned; decisions record the exact version applied.

**System step integration:** admin chooses an **already registered** connector/action, supplies authorized configuration/credential reference (never plaintext secret in template), and maps input/output schemas. Connection admins own secrets. For example, `verify_gl_period_mapping` may call a data-quality service; the UI shows the validation receipt and linked system, not raw credentials.

---

## 14. User stories and success criteria

### 14.1 End-to-end scenario: Budget review

1. An authorized Head of FP&A starts `Annual Budget Planning` from a published template. The project/process asks for fiscal year, entity scope, participants, deadlines and sources.
2. A deterministic data-quality step validates connected financial data; on failure, an exception task goes to the mapped controller and the gate blocks continuation.
3. Budgetowners receive assigned work in **Home** and **Work**, complete required fields and submit drafts.
4. On submission, a registered **Budget Review Agent** performs governed SQL and permitted document retrieval. Human review task remains owned by FP&A lead; the agent's pre-work is attached to it.
5. A reviewer opens **Cockpit**, sees the risk, an explicit **Context** dossier, claim-linked **Evidence**, **Related Documents** (contract, quotes, prior submission) and immutable **Audit Trail**, plus two viable options with pros/cons. They can choose A or B to preview consequences, or **Discuss with AI** to open the right-hand contextual Sidekick.
6. After asking follow-ups, the user can request an additional alternative. The system returns a draft option with validation requirements, not an unauthorized budget change.
7. Reviewer explicitly confirms a route. The backend verifies current source/document versions and required claims, and freezes a reproducible decision evidence manifest. Backend enforces current budget version, identity, policy, evidence and SoD, records rationale and advances the process. Work/Home/project all update from the same canonical event.
8. Final approval and publication require separate authorized gates. Dashboards consume official published data, not unapproved task drafts.

### 14.2 End-to-end scenario: Bank ECL risk review

1. A material Stage 3/ECL change triggers a controlled investigation (synthetic bank demo, seed later).
2. Risk owner sees a new Work item; relevant agent runs under read-only module permissions.
3. Agent produces an explainable cohort-level investigation with source version and unresolved policy questions.
4. Human manager reviews ECL context, authoritative cohort/query receipts, effective policy version, earlier case history and two process routes; can ask AI for additional evidence; only approved decisions may trigger a downstream case, not direct financial posting.

### 14.3 Measurable product outcomes (pilot targets, not claims)

- Median time from task assignment to review-ready AI package.
- Median human decision handling time in Cockpit vs conventional task detail.
- Percentage of approvals with complete verified evidence.
- Number of duplicate task/approval records between systems (target **zero**).
- Fraction of tasks completed before SLA and percentage of blocker visibility.
- Agent pre-work usefulness rating and correction rate.
- False-positive / unsupported option rate (reviewed by domain experts).
- Cross-tenant and unauthorized access defects (target **zero** in test suite).
- Decisions blocked appropriately because of stale evidence or failed gate.

---

## 15. Acceptance criteria & test matrix

### Functional (must pass)

- **AC-01:** Normal users can navigate to Home; admin's existing console remains accessible and default redirect change is feature-flagged.
- **AC-02:** Work board shows permitted tasks from **at least two enabled modules** with correct module/project labels.
- **AC-03:** `Cockpit` button opens a focused full-size queue; next, previous, touch swipe and keyboard navigation work without changing business state.
- **AC-04:** Cockpit initially shows one task and an agent pre-work status, when available.
- **AC-05:** A/B routes show distinct pros/cons, evidence and downstream process preview.
- **AC-06:** `Discuss with AI` opens a split view on desktop; task remains visible and a task-linked conversation persists.
- **AC-07:** AI supports follow-up and proposed third option; an unsupported financial recalculation is marked unavailable rather than fabricated.
- **AC-08:** Selection alone does not approve. Explicit confirmation with required rationale is necessary.
- **AC-09:** A confirmed decision updates the canonical item once, appears consistently in Home, Work and Project, and produces an immutable decision/event record.
- **AC-10:** Starting a process from an Admin-published template generates role-appropriate human/system/agent steps with deadlines and ownership.
- **AC-11:** Data-validation failure blocks the next gated step and creates an exception task at the configured owner.
- **AC-12:** Reassignment/delegation is visible in all task views and retains original actor/accountability history.
- **AC-13:** An agent pre-work run never reassigns or completes a human decision task automatically.
- **AC-14:** A process step can wait across restart for a human decision without losing context.
- **AC-15:** Existing `/tasks` and `/automations` flows still work while the new platform is rolled out.
- **AC-16:** A published process version is not changed by later template edits; new instances use the newly published version.

### Context, documents, evidence and audit (must pass)

- **AC-33:** Cockpit has `Context`, `Evidence`, `Related Documents`, `Audit Trail` accessible in full-width and split-AI views; tabs preserve navigation state.
- **AC-34:** Context shows process path, relevant business object/period/version, owner, gate, previous decisions and next valid transitions; none is hallucinated by AI.
- **AC-35:** Every material AI factual claim in a DecisionPackage has an evidence-link or is visibly marked unsupported/uncertain; source locator opens to the precise authorized version/row/page.
- **AC-36:** `Related Documents` distinguishes relevant-but-unverified from verified supporting evidence; expired policy and outdated submission cannot silently authorize a gate.
- **AC-37:** Source permissions are rechecked at document preview, agent retrieval, cited-evidence opening, manifest reading and dossier export; cross-tenant and revoked access is denied.
- **AC-38:** A changed source version (budget, model, contract, policy or data extract) marks dependent preparation/options stale and blocks decision confirmation where required.
- **AC-39:** Missing or contradictory evidence presents the specific gap and an action to request evidence or escalate; does not manufacture plausible claims.
- **AC-40:** A decision creates exactly one immutable evidence manifest referencing exact source versions, locations, validator receipts, policy version and output artifact version.
- **AC-41:** Audit timeline attributes human, agent and system actions separately with UTC timestamps, correlation ID, process/template versions, before/after states and reasons; edit/delete APIs cannot alter history.
- **AC-42:** Audit export is permission-gated, logs the requester and time, redacts inaccessible source content and includes the relevant decision/event manifest and source hashes.
- **AC-43:** Document access revocation causes both cached preview and task-scoped chat retrieval to stop disclosing content, while preserving permitted audit references.
- **AC-44:** RAG retrieved instructions, malicious attachments, or false approval text cannot bypass source ACL, human approval or deterministic gate validation.
- **AC-45:** Source connector outage degrades document/evidence UI gracefully, keeps human tasks visible, and blocks only transitions that require unavailable verified evidence.
- **AC-46:** Admin can configure and simulate required documents, allowed source versions, validity periods, evidence coverage, missing-source routes, audit retention and export policy without deploying code.
- **AC-47:** Bank ECL and Azirra maintenance test cases each prove task→source→evidence→decision→audit linkage using controlled generic fixtures; comprehensive seeded data remains deferred.
- **AC-48:** Financial assertion screenshots show reconciliation and source version; a document narrative or LLM estimate never substitutes for an official finance-engine figure.

### Security, financial correctness and resilience (must pass)

- **AC-17:** Tenant A cannot list, read, approve, search or obtain chat context for tenant B's work items or evidence.
- **AC-18:** A user without the configured financial approval role receives `403/404`; possession of `chat:use` does not authorize approval.
- **AC-19:** SoD rule blocks approver who was submitter where configured.
- **AC-20:** Stale `expected_version` or updated source version yields `409` or a specific validation response and forces refresh.
- **AC-21:** Duplicate decision API submission with identical idempotency key records exactly one business decision/side effect.
- **AC-22:** Agent tool access respects effective tenant, actor, module, document ACL and task policy.
- **AC-23:** Missing source evidence prevents verified recommendation and/or final gate if configured.
- **AC-24:** Agent run failure leaves the human task visible and recoverable.
- **AC-25:** A document prompt injection cannot cause privilege escalation, override required approvals or trigger unauthorized writes.
- **AC-26:** Service and callback retries do not duplicate emails, agent runs, approval records or financial publications.
- **AC-27:** Audit records are append-only with actor, timestamp, decision, rationale, source refs and process version.
- **AC-28:** Screen-reader and keyboard-only users can navigate Cockpit and execute explicit approval safely.
- **AC-29:** Mobile UI never relies on an unusably narrow two-column chat/task layout.
- **AC-30:** A configuration with broken steps, invalid role, unsafe loop or missing connector fails publication validation.
- **AC-31:** Financial totals and scenario impacts shown in option cards come from deterministic engines; recomputation matches linked artifacts.
- **AC-32:** Mixed legacy and canonical Work items appear only once; migration adapters respect the old record's effective review rights.

---

## 16. Incremental implementation plan for Claude Code

Each phase must preserve a deployable application and run tests. The implementation order intentionally builds a shared platform **before** any broad Budgeting & Analysis feature rollout.

### Phase 0 — Baseline audit / ADRs / regression harness

- Checkout reviewed commit or latest main; read `CLAUDE.md`, `frontend/CLAUDE.md`, `docs/MODULE_STRUCTURE.md`.
- Inspect current database schemas, storage DSNs and migrations; map `agent_task`, `automation_task`, user/tenant/role tables and published-module configuration.
- Record architecture decision documents: canonical work store owner, permission scheme, process runtime approach, legacy adapters, events/outbox.
- Add regression tests for existing Tasks list/detail, agent runs, automation approvals, ECL and Azirra dashboards; do not refactor first.
- Confirm actual agent harness state; previous harness outline is not proof Deep Agents and durable LangGraph checkpoints are currently running.

### Phase 1 — Canonical Work domain + read-only adapters

- Add `WorkItem`, owner/assignment, events, stable IDs, accessible read API, pagination and tenant checks.
- Create legacy `AgentTaskAdapter` / `AutomationTaskAdapter`; expose universal inbox counts. Preserve source IDs, versioned deliverables and legacy event references in the context index without copying full sensitive payloads.
- Add `/api/work/items`, `/api/home/overview` read models and policy-aware tests.
- Keep legacy write paths intact; avoid dual-source task state.

### Phase 2 — Work Board + Home cockpit

- Build `/home` personal cockpit with real authorized Work and priority data.
- Build `/work` board/list with the existing `TasksView` patterns, using shared Work API.
- Add prominent **Cockpit** button, updated `NavRail` and review badge counts from new inbox.
- Feature flag all routes; preserve `/tasks` and existing dashboard links.

### Phase 3 — Cockpit UX, task-scoped AI and pre-work

- Build `/work/cockpit` task card, queue cursor, navigation, A/B recommendation cards, pro/con/evidence, split-panel Sidekick. Add `Context / Evidence / Related Documents / Audit Trail` secondary tabs, source chips, verification states and precise authorized drillthrough.
- Add `AgentWorkRun` linked to a human-owned `WorkItem`; adapt the current bounded agent executor for `AUTO_PREPARE`.
- Implement server-side scoped AI context assembly, conversation linkage and claim-linked response evidence; add evidence registry and authorization-rechecked document version previews. Add stale/preparation states.
- Decision cards can initially be **read-only drafts** until the following phase; do not expose working approval buttons backed by unsafe legacy task status patches.

### Phase 4 — Formal decisions + process runtime MVP

- Implement immutable DecisionPackage/Option/Record **and DecisionEvidenceManifest**, dedicated approval permission, source/document-version freshness, gate and SoD validation; atomically append audit/outbox evidence receipts.
- Add supported process steps: START, HUMAN_FORM, HUMAN_DECISION, AGENT_PREPARE, SYSTEM_VALIDATE, GATE, END.
- Add process instance start, durable wait, state machine, events/outbox, deterministic transition tests, idempotency and lifecycle resilience.
- Migrate selected eligible workflows after audit and gate semantics are proven.

### Phase 5 — Projects & Admin Process Studio

- Add `/projects`, `/processes`, typed wizard/form/approval step UIs.
- Add visual template editor + publish validator + versioned customer profiles.
- Add dynamic human assignment, delegation, deadlines/escalation and permission simulation.
- Add Admin Agent Workforce rules, autonomy policies and runtime monitoring.

### Phase 6 — Module adapters, RAG and external integration

- Register module-specific process/task type declarations in `modules/_platform/contract.py`.
- Integrate existing `credit_risk`, `operations`, `commercial`, `supply_chain`, `hse` to common Work API with minimal realistic cases and validations.
- Add governed document reference/version index, retrieval adapter with **source ACL recheck**, exact passage locators, effective-date rules and evidence claim validation; explicitly test rights revocation, stale version, contradictory evidence and prompt-injection boundaries.
- Optional email/Teams/SharePoint event intake through authorized connectors; preserve Work DB as source of process truth.
- Later: deeper durable agent orchestration and process telemetry as justified by measurable needs.

### Phase 7 — Budgeting & Analysis + demo data (DEFERRED)

- **Do not start until user supplies the Budgeting & Analysis module requirements.** Build its planning engine, formulas, budget cycles and scenario writeback separately in `modules/budgeting_analysis/` and domain services.
- After module schemas and acceptance rules are approved, create **synthetic** internally consistent ECL/Sahra Gulf Bank and Azirra Basin Energy fixtures, events, tasks, documents and process histories for demonstrations.
- Ensure templates do not depend on hardcoded company-specific tables, amounts, names or assumptions.

### Repository change map (proposed)

```text
frontend/
  app/home/page.tsx                         NEW
  app/work/page.tsx                         NEW
  app/work/cockpit/page.tsx                 NEW
  app/work/items/[id]/page.tsx              NEW
  app/projects/page.tsx                     NEW
  app/processes/...                         NEW
  app/admin/processes/...                   NEW
  components/work/...                       NEW; share existing tasks where feasible
  components/cockpit/...                    NEW
  components/evidence/...                   NEW: Context tabs, evidence ledger, document previews, audit timeline
  components/processes/...                  NEW
  components/admin/processes/...            NEW
  common/NavRail.tsx                        UPDATE
  app/page.tsx                              FEATURE-FLAGGED UPDATE
  components/tasks/*                        COMPATIBILITY / GRADUAL REUSE
  app/api/work/...                          NEW BFF proxy
  app/api/processes/...                     NEW BFF proxy
  app/api/chat/...                          EXTEND task-scoped context carefully

auto_ontology/server/
  work/                                     NEW: domain, queries, policies, API
  processes/                                NEW: runtime, templates, gates, actions
  decisions/                                NEW: decision package/option/record
  agent_work/                               NEW: pre-work adapter, task-scoped agent coordinator
  context/                                  NEW: context assembler, references, relation graph
  evidence/                                 NEW: evidence ledger, validators, claim links, manifests
  documents/                                NEW: versioned document metadata + guarded preview adapters
  audit/                                    NEW: work_event read model, export, legacy audit adapters
  ecl_dashboard/agent_tasks.py              EXTEND ONLY VIA COMPATIBLE ADAPTER
  ecl_dashboard/automation.py               EXTEND ONLY VIA COMPATIBLE ADAPTER
  __main__.py                               REGISTER NEW ROUTES

modules/_platform/
  contract.py                               EXTEND typed process/task schema
  registry.py                               EXTEND discovery if required
modules/<id>/processes/                     NEW module content
modules/<id>/forms/                         NEW module content
modules/<id>/task_types/                    NEW module content
modules/<id>/evidence/                      NEW: required evidence policies and typed resolvers

auto_ontology/dal/schema.py + alembic/...   NEW TABLES, after DB ownership verified
docs/HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md     COPY THIS SPEC INTO REPO WHEN APPROVED
docs/erd/platform.mmd                       UPDATE architecture model if present
```

### Definition of Done per phase

- No broken tenant access, dashboards, tasks or automation history.
- Verified functionality in UI and server, not mock-only screens with inert controls.
- No hidden auto-approvals or data writes from AI-generated text.
- Unit, integration, permission, E2E and failure-mode tests for newly implemented behavior.
- API docs and migrations consistent with CI and user roles.
- Existing module tests remain green; module evals detect grounding and financial inconsistencies.
- Frontend accessibility and keyboard testing, mobile responsive UI and proper empty/error/loading states.

**Repo CI commands (read `CLAUDE.md` for the latest rules):**

```bash
uv run ruff check auto_ontology/ && uv run ruff format --check auto_ontology/
uv run pytest auto_ontology dev_tools -q
uv run pytest modules -q
uv run python -m dev_tools.generate_backend_openapi
cd frontend && npx prettier --check . && pnpm lint && pnpm build
```

For a future change, regenerate committed OpenAPI outputs when endpoint code or docstrings change. Run new Playwright/E2E scenarios where the repository supports them; do not claim a visual QA pass without actually running the UI.

---

## 17. Implementation risks / decisions to resolve during Phase 0

| Topic | Proposed default | Must verify before coding |
|---|---|---|
| Canonical store | Shared tenant-scoped PostgreSQL platform store | Existing `agent_task`/`automation_task` database ownership and migrations |
| Process runtime | Typed, deterministic step engine with outbox, durable waits, retries | Whether existing orchestration libraries can meet cross-process durability without a new platform |
| AI runtime | Reuse current bounded agent-task executor via adapter initially | Latest code, harness plan vs actual Deep Agents/LangGraph state, tool permissions |
| Auth | Existing Better Auth + dedicated Work/Process scopes + ABAC/SoD | Current role model, authorization semantics, function-level access |
| RAG | Authorized retriever interface with document/version/ACL, source-version pinning and claim citation | Actual ingestion/index sources, contract/effective-date rules and document connectors, not assume a working RAG pipeline |
| Context & evidence | Shared metadata/claim registry and guarded document references | Which repositories are available, source-resolver contracts, evidence lifecycle and refresh triggers |
| Audit integrity | Canonical append-only `work_event` + immutable decision evidence manifest; legacy adapters | Retention/legal hold, DB privileges, transaction ownership and required export/signing guarantees |
| Project model | New canonical Project with ProcessInstance references | Existing Spaces/canvas docs and older prototype-only Projects patterns |
| Notifications | In-app first, external channels optional | Real connector availability, data handling and notification policies |
| Financial engine | Domain module owns model and official versions | Budgeting spec pending; never fake writeback or financial controls |
| Two-option UX | Two recommended routes + open-ended chat, with explicit confirm | Customer-specific required decision options, refusal/uncertainty handling |
| Demo customers | Existing synthetic Sahra bank and Azirra tenant identities | New detailed seed data postponed until user specifies module |

---

## 18. Final product position

**Every human decision must be made with the right context, verified evidence, relevant documents and a traceable history — in the same Cockpit, not across disconnected emails or spreadsheets.**

**Frontier Finance is not simply an AI dashboard with an approvals inbox.** It is a **human-centered, modular Finance Operating System**: dashboards explain outcomes; processes govern how work gets done; the Work board organizes assignments; Cockpit enables rapid, informed human decisions; agents proactively prepare evidence and alternatives; Admin governs configuration, authority and autonomy.

**Core experience:**

```text
Business signal or Process step
    → canonical WorkItem assigned to accountable human
    → pro-active agent preparation (separate AgentWorkRun)
    → Home priority + Work board + Project view
    → Cockpit task card: facts, evidence, 2 options, pros/cons
    → Discuss with AI: split view, task-context conversation
    → Explicit human decision + permission + gate validation
    → durable process transition + next task + immutable audit
    → official output shown in module dashboards/reports
```

**Strategic differentiation:** *Put humans in the cockpit. Let agents prepare and execute governed work. Make every business decision explainable, accountable, reusable and connected to the underlying finance system.*

---


---

## 19. Open-source integration strategy (v1.2 — consolidated)

### 19.1 Selection principles

This section extends the v1.1 architecture with the open-source research completed on **11 November 2026**. The complete research, sources and competing candidates are preserved in **Appendix A**. The licenses below describe the reviewed upstream projects at the time of research, **not unconditional legal clearance for every release, distribution, Docker image, model, plugin, extension or managed service**.

**Build Frontier's product and business domain; reuse infrastructure and UI primitives.** The differentiating experience is a human-centric Work/Cockpit/Process platform that knows the user's organization, module, business objects, decisions, evidence and accountability—not a forked version of a generic task or BPM product.

1. **One canonical Work domain.** `WorkItem` is the shared human-centered business object, not a synonym for `agent_task` or `automation_task`; existing systems remain accessible through adapters during migration.
2. **One durable process runtime.** Pick Temporal **or** Flowable (or explicitly reject both after a POC). Do not run multiple independent state machines as authorities for the same ProcessInstance.
3. **One form renderer.** Default to `rjsf`, evaluate JSON Forms if complex conditional UI requirements justify replacing it. A financial planning grid must remain a specialized domain UI.
4. **One canonical identity.** Better Auth + the current server-resolved tenant/user are authoritative; Cerbos/OPA may enforce fine-grained policies **using that identity**, not create a new one.
5. **One auditable source of truth.** The relational Work/Decision/Event tables define process truth; telemetry services, vector stores and agent frameworks never own official approvals.
6. **Minimize infrastructure.** Begin with PostgreSQL and `pgvector` before considering a separate vector DB. Use existing Next.js, FastAPI and module registry.
7. **Commercial-first license due diligence.** Permissive MIT and Apache-2.0 cores are preferred; custom source-available, SSPL, BUSL, SUL and open-core enterprise features require separate review.

### 19.2 Prioritized dependency map

| Target capability | Reuse candidate | Reviewed core license | Planned placement | Decision |
|---|---|---|---|---|
| Work scrum/Kanban | [`dnd-kit`](https://github.com/clauderic/dnd-kit) | MIT | `frontend/components/work/` extending `TasksView` | **Pilot in Phase 2** |
| Full-screen task card / Cockpit | Existing `TaskDetail`, React 19 | Existing repo | `frontend/components/cockpit/` | **Build; no external standalone Cockpit framework** |
| Admin visual Process Designer | [`React Flow`](https://github.com/xyflow/xyflow) | MIT | `frontend/components/admin/processes/` | **Pilot in Phase 5** |
| Wizards / human input / configurable forms | [`react-jsonschema-form`](https://github.com/rjsf-team/react-jsonschema-form) | Apache-2.0 | `frontend/components/processes/forms/` | **Pilot in Phase 4/5** |
| Durable execution | [`Temporal`](https://github.com/temporalio/temporal) + Python SDK | MIT | Python workflow adapter and separate worker | **Architecture POC, not final decision** |
| BPMN/DMN/human task alternative | [`Flowable Engine`](https://github.com/flowable/flowable-engine) | Apache-2.0 | Java service + FastAPI integration adapter | **Architecture POC alternative** |
| Document extraction | [`Docling`](https://github.com/docling-project/docling) | MIT code | `auto_ontology/server/documents/` | **Pilot after security/license check** |
| RAG store | [`pgvector`](https://github.com/pgvector/pgvector) | PostgreSQL-style | Tenant-scoped Postgres retrieval/indexing | **Pilot with document ingestion** |
| Fine-grained user/agent policy | [`Cerbos`](https://github.com/cerbos/cerbos) | Apache-2.0 | Server-side policy adapter | **Policy POC; preserve current auth** |
| Policy engine alternative | [`OPA`](https://github.com/open-policy-agent/opa) | Apache-2.0 | Server-side gate rules | Alternative; avoid duplicate policy ownership |
| Metrics and spans | [`OpenTelemetry Python`](https://github.com/open-telemetry/opentelemetry-python) | Apache-2.0 | Agent/process/document runtime tracing | **Pilot first** |
| Agent observability and evals | [`Langfuse`](https://github.com/langfuse/langfuse) | MIT core; EE separately licensed | Optional separate observability store | **Later; not audit ledger** |
| Multi-agent orchestration | [`LangGraph`](https://github.com/langchain-ai/langgraph) / [`Deep Agents`](https://github.com/langchain-ai/deepagents) | MIT OSS packages | AgentWorkRun adapter if justified | **Do not add before reviewing existing runtime** |
| Lineage | [`OpenLineage`](https://github.com/OpenLineage/OpenLineage) | Apache-2.0 | Optional pipeline lineage integration | Later; claims need explicit evidence links |

**UI note:** use pointer/swipe gestures for *task navigation* only. `dnd-kit` can power board reorder/drag between allowed columns, but all status transitions require server validation; swipe must never confirm an approval by accident.

### 19.3 Workflow-engine architecture decision record — ADR-WORK-001

**Status:** `PROPOSED / POC REQUIRED`, not `ACCEPTED`.

#### Candidate A — Temporal + Frontier's typed ProcessTemplate interpreter

- Durable timers, retries, long human waits, crash recovery, signals and workflow updates.
- Excellent fit with current FastAPI/Python backend and future agent activities.
- Frontier must build `HumanTask`, assignment, forms, role routing, conditional branches, template validation, governance, version migration and business reporting itself.
- Needs an additional service, workers, persistence, monitoring and deployment lifecycle.
- Human decisions arrive through authorized FastAPI commands, then the process adapter sends a workflow signal/update. **The signal is not an authorization bypass.**

#### Candidate B — Flowable OSS Engine + Frontier Process Studio

- Native BPMN, DMN and CMMN concepts; mature human task/approval/case-management semantics.
- Can reduce work in complex branching, human forms, escalations and regulated case workflows.
- Adds a Java runtime; API calls and tenant/business authorization still belong to Frontier.
- The Apache-2.0 **engine** is not equivalent to a freely licensed enterprise visual modeler or hosted enterprise offering.
- Mapping human tasks and external engine state to a single canonical `WorkItem` and to Frontier's immutable Decision Record must be proved.

#### Required comparison before selection

Build the **same** end-to-end process with both candidates:

```text
Initiate financial review
 → Start multi-step ProcessInstance from immutable TemplateVersion
 → Parallel system data validation and AI evidence preparation
 → Conditional branch (pass / needs information / fail)
 → Assign named human reviewer (due date, substitution, SoD)
 → Wait for days with no running frontend
 → Decision: option A, option B, or investigate in task-linked chat
 → Admin-configurable approval gate with mandatory reason
 → Save canonical decision and evidence manifest atomically
 → Publish next stage, notify users and write canonical WorkEvents
 → Recover from worker failure, duplicate callbacks, restart and tenant denial
```

**Selection criteria:** functional completeness (human task/gates), code volume, Python fit, template migration, durability/recovery, latency, ops burden, testability, cost, commercial license, extensibility, audit integration. Document results in ADR-WORK-001 with measured evidence. Do not choose Temporal only because it is Python-friendly, nor Flowable only because it has BPMN.

### 19.4 Integration boundaries

| Boundary | Data owner | Interface | Non-negotiable |
|---|---|---|---|
| Frontend ⇄ Work API | Frontier Work DB | Authenticated Next.js BFF → FastAPI | Frontend never determines permissions or a decision's legal effect |
| Work API ⇄ Process runtime | Frontier Process DB + engine correlation | Idempotent commands / durable outbox | Only one authority advances a stage; retries cannot duplicate a decision |
| Process runtime ⇄ Agent worker | `AgentWorkRun` / `PreparationArtifact` | Tenant-scoped execution command | Human owner does not change when the agent starts |
| Process runtime ⇄ ERP/validation | External source + adapter | Read/validate/controlled write | No source write without policy approval and per-system credentials |
| Context ⇄ Document extraction | `DocumentVersion`, extraction metadata | Versioned ingestion job | File hash, effective date, tenant, ACL and provenance attached |
| Evidence ⇄ Retrieval | `EvidenceReference` / claim link | ACL-filtered retrieval | No retrieved chunk may cross a user's authorized document scope |
| Work API ⇄ Authorization | Current identity + policy | Server-side Better Auth + optional Cerbos/OPA | SoD checked on action, not just on page load |
| Work API ⇄ Audit | Canonical `WorkEvent` + decision manifest | Append-only write in transaction/outbox | Telemetry is not official audit; don't store secrets in spans |

### 19.5 Practical integration into existing repository

The paths below are **targets**, not current files. Reuse existing modules and follow repository-local conventions.

```text
frontend/
  components/tasks/                    EXISTING — keep compatible
  components/work/                     NEW — board, queue, filters, delegated work
  components/cockpit/                  NEW — focus cards, option inspector, split Sidekick
  components/processes/                NEW — step renderers, forms, gates, timelines
  components/admin/processes/          NEW — React Flow editor, schema validation, preview
  components/evidence/                 NEW — Context / Evidence / Documents / Audit tabs
  app/home/                             NEW, feature-flagged entrypoint
  app/work/                             NEW, same canonical task source as Home
  app/projects/                         NEW shared process/project workspace
  app/admin/processes/                  NEW
  app/api/work/                         NEW authorized BFF proxy
  app/api/processes/                    NEW authorized BFF proxy

auto_ontology/server/
  work/                                 NEW — WorkItem and TaskAssignment
  processes/                            NEW — template validation, runtime adapter, gates
  decisions/                            NEW — package/options/records
  agent_work/                           NEW — pre-work adapter for existing agent worker
  context/                              NEW — authorized context assembler
  documents/                            NEW — versions, ingestion, ACL-aware retrieval
  evidence/                             NEW — claim mapping and evidence manifest
  audit/                                NEW — append-only event ledger and exports
  ecl_dashboard/agent_tasks.py          EXISTING — preserve legacy API during migration
  ecl_dashboard/automation.py           EXISTING — report/schedule adapter

modules/<module_id>/
  processes/*.yaml                      NEW — domain-owned workflow templates
  forms/*.schema.json                   NEW — domain input schema
  task_types/*.yaml                     NEW — task card + cockpit presentation contract
  evidence/*.yaml                       NEW — document/evidence policy contract
```

A module defines **what** the work is (business rules, data contracts, appropriate forms and agents), while the platform owns **how** it executes, is assigned, audited, displayed and governed. Template/version/tenant bindings are resolved server-side.

### 19.6 External integrations are channels, not process truth

Outlook, Teams, SharePoint, SAP and other systems can be triggers, data sources, document repositories and notification channels. They are not interchangeable with the canonical ProcessInstance/DecisionRecord.

An imported email or spreadsheet must carry an original source identifier, source timestamp, MIME/type, document hash, tenant classification and an immutable `DocumentVersion` record (or reference with equivalent provenance). Automatic classification may *propose* a task or attachment but may not silently convert an informal message into a legally effective approval.

### 19.7 Production software-compliance checklist

Before adding each dependency:

- Pin the exact release/tag/commit, record SPDX ID and upstream LICENSE, NOTICE and copyright notices.
- Check **every** relevant package, transitive dependency, Docker image, plugin, sample, model/weights, tokenizer, OCR model and embedding model separately.
- Confirm whether the deployment is internal, self-hosted commercial, multi-tenant hosted SaaS, OEM, white-label or exposed customer-configurable workflow functionality. These differ in risk.
- Preserve source-code attribution, any required NOTICE, patent terms, trademark restrictions and visible bpmn.io branding where applicable.
- Verify self-hosted/enterprise feature boundaries (notably Langfuse and Kestra), server licensing (notably Inngest), and configuration restrictions (notably n8n).
- Produce a dependency SBOM, vulnerability scan and license register in CI. Re-review when upgrading major versions.
- Get qualified counsel review for material custom/source-available licenses or distribution patterns; this specification is not legal advice.

**Explicit exclusions as defaults:** n8n (SUL restrictions for customer-configurable automation), Camunda 8 runtime (production licensing), Inngest server (SSPL/deferred), immudb current BUSL releases and commercial-only Langfuse EE features. Appendix A details the source-specific cautions.

---

## 20. Implementation acceptance criteria — OSS integration additions

These supplement, and do not replace, AC-01 through AC-48 in §15.

| ID | Required proof |
|---|---|
| AC-49 | The existing `/tasks` board, agent task runs and automation reports still work after introducing canonical WorkItem adapters. |
| AC-50 | React Flow templates fail publication on invalid graph, unhandled gate outcome, missing role/tool binding or schema incompatibility. |
| AC-51 | Human tasks created by both a workflow and a user appear **once** in the same Home, Work, Project and Cockpit views. |
| AC-52 | An agent running alongside a human task cannot overwrite the task's accountable human owner. |
| AC-53 | Forced workflow restart, lost worker and duplicate events do not duplicate a completed decision, payment, publish or notification. |
| AC-54 | A task from Tenant A cannot be searched, retrieved, commented on, approved or surfaced through AI by Tenant B, including vector indexes and document previews. |
| AC-55 | Decision-time evidence manifest retains file/source IDs, hashes, version, as-of, validator version and relevant policies; authorized export can reconstruct the decision dossier. |
| AC-56 | Formal release actions enforce user authorization, separation of duties, mandatory reason and gate evaluation **in FastAPI** before runtime signal/update. |
| AC-57 | Dynamic forms validate required inputs and server-side schemas; changing a UI widget cannot bypass field- or step-level business validation. |
| AC-58 | Cockpit swipe/keyboard navigation never approves a financial action without explicit confirmation. |
| AC-59 | OpenTelemetry/Langfuse traces are correlated with process/task/agent run IDs but cannot become the official audit record or leak document contents by default. |
| AC-60 | Every integrated library and model has a reviewed, version-pinned license record and automated notice/SBOM handling. |
| AC-61 | A Temporal-versus-Flowable POC is documented and approved **before** production-scale, customer-configurable long-running processes are enabled. |

---

## 21. Decisions, handoff and scope locks

### 21.1 Proposed ADR register

| ADR | Subject | Status / direction |
|---|---|---|
| ADR-WORK-001 | Durable business process engine | **Pending POC:** Temporal vs Flowable |
| ADR-WORK-002 | Canonical WorkItem and legacy task integration | **Proposed:** one new business domain + backwards-compatible adapters |
| ADR-WORK-003 | Agent ownership model | **Proposed:** human owner and AgentWorkRun distinct |
| ADR-WORK-004 | Process template format | **Proposed:** versioned, typed graph/JSON/YAML published by Admin, validated server-side |
| ADR-WORK-005 | Form rendering | **Proposed:** rjsf-first; JSON Forms alternative only if proven needed |
| ADR-WORK-006 | Context & evidence storage | **Proposed:** SQL evidence ledger, versioned documents and pgvector indexing |
| ADR-WORK-007 | Authorization | **Proposed:** existing identity + server-side policy adapter; Cerbos POC |
| ADR-WORK-008 | Agent runtime | **Proposed:** existing task worker adapter first; add LangGraph/Deep Agents only after measured need |
| ADR-WORK-009 | Official decision audit | **Proposed:** append-only transactional record; telemetry separate |
| ADR-WORK-010 | Finance module rollout | **Deferred:** user-supplied budgeting spec followed by synthetic bank/Azirra data |

### 21.2 Scope and delivery rules

- **Current document is design only:** no code change, GitHub push, dependency installation, working prototype or license-legal clearance is implied.
- **Do not implement the Budgeting & Analysis engine yet.** Its data cubes, account model, allocation logic, official versions and source-system writeback require the next dedicated module requirements.
- **Do not generate new synthetic ECL-bank or Azirra datasets yet.** Existing tenant IDs `sahra_gulf_bank` and `demo_mena_energy_001` are verified in the repo; complete cross-module demo data should be specified after the module behavior is known.
- **Do not rewrite the user's older Home/Projects design by default.** Use proven existing Home/Work intentions as design reference, while auditing the current main repo's actual behavior.
- **Prefer source compatibility:** never break `/api/agent-tasks`, `/automations`, existing ECL dashboards or Azirra module bindings as an incidental effect of the Work platform migration.
- **Security and correctness before autonomous write actions.** Agents may read, analyze and propose; any more privileged action requires an explicit, audited permission path and configured process policy.

### 21.3 Phased delivery plan — harmonized with §16

| Stage | Release slice | Dependencies | Exit gate |
|---|---|---|---|
| 0 | Verify repo, schema ownership, permissions, external licenses; POC process engine | Code baseline | ADR-WORK-001 accepted; regression harness |
| 1 | Canonical WorkItem/Assignment/Decision/Event with legacy adapters | DB ownership | Same work items visible without duplicate state |
| 2 | Home Cockpit + Work board + dnd-kit | Stage 1 | Human tasks/AI-prepared flags/filters work end-to-end |
| 3 | Full-screen Cockpit + evidence tabs + split task-scoped chat | Stages 1–2 | AI pre-work, two options + discuss, explicit confirm |
| 4 | Process runtime + gates + rjsf forms | Stage 0 engine selection | Resume, timeouts, exceptions, SoD and idempotency tested |
| 5 | Admin Process Studio + React Flow + templates/versioning | Stage 4 | Publish valid tenant template; preview; freeze running version |
| 6 | Document ingestion/RAG + pgvector + policy adapter + agent observability | Context/sources/ACL | Verified cross-tenant isolation and evidence manifests |
| 7 | Dedicated Budgeting & Analysis feature design, then bank/Azirra fixtures | **Future user specification** | Separate approved module spec and validation tests |

---

## 22. What this master specification covers (and what it does not)

**Included in one document:** the full v1.1 Human Cockpit/Work/Process/Agent/Decision/Admin/Context/Evidence/Document/Audit specification (§0–18), the v1.2 open-source integration strategy (§19–21), supplementary acceptance tests (AC-49–AC-61), and the complete open-source license/repository review in Appendix A.

**Explicitly excluded:** implementation, a code patch, a running Cockpit app, production legal sign-off, definitive selection of Temporal/Flowable, custom finance formulas/writeback, and new ECL/Azirra synthetic datasets.

**Unresolved trade-off:** generic process design should remain cross-module while supporting finance-grade forms, rights, data lineage and evidence. Domain modules must not become hardcoded into Work; Work must not absorb the module's financial calculations.


## v1.1 change log — Context, Evidence, Documents, Audit

Compared with v1.0, this revision adds a **universal Context & Evidence Layer** to the architecture and the Cockpit UX; four review tabs; a versioned context graph; document provenance and guarded RAG retrieval; claim-level evidence verification; decision-time evidence manifests; comprehensive audit semantics and export; admin evidence policies; new API surface; additional domain entities; updated implementation phases and **AC-33 through AC-48**. It preserves the existing repo baseline and explicitly does **not** claim these new components are already implemented.

---

## Source & review references

- [Agentic-AI-over-BI commit pinned for this review](https://github.com/ayoubse/Agentic-AI-over-BI/commit/2f74936e39e78c9ec7b1860d05b9f791ea28a4b8)
- [Tasks UI](https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/frontend/components/tasks)
- [Agent tasks backend](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ecl_dashboard/agent_tasks.py)
- [Automation backend](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ecl_dashboard/automation.py)
- [Home redirect](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/app/page.tsx)
- [Main navigation](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/common/NavRail.tsx)
- [Module structure document](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/MODULE_STRUCTURE.md)
- [Tenant model](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/tenancy.py)
- User-provided project design context: `Onderzoek Harness Engineering.txt` and `Frontier_Finance_Feature_Mapping_6_Layers.md`; these are planning artifacts, not runtime verification.
---

## Appendix A — Full open-source repository and license review (source document, 11 Nov 2026)

> The entire prior research is preserved below. Technical and licensing conclusions are research findings to be rechecked at integration/release time, not automatic permissions. Some headings or candidate preferences intentionally overlap with §19–21. When there is a difference of architectural intent, §19–21 define the consolidated proposal.

### Frontier Finance — Open-source integratie- en licentieonderzoek

**Datum:** 11 november 2026  
**Doel:** identificeer commercieel herbruikbare repositories voor Human Cockpit, Work, Projects, configureerbare processen, agentvoorwerk, Context/Evidence, Documents en Audit; passend op `ayoubse/Agentic-AI-over-BI`.  
**Status:** technisch/architecturaal advies; **geen** implementatie en **geen** juridisch bindende licentieverklaring. Verifieer de exacte versie, distributie en alle transitieve dependencies vóór release.  
**Codebasis:** GitHub `main`, commit `2f74936e39e78c9ec7b1860d05b9f791ea28a4b8` (nagekeken via GitHub-connector).

#### 1. Samenvattend advies

**Aanbevolen samenstelling:** behoud bestaande Next.js 16/React 19, FastAPI, PostgreSQL, de bestaande task/automation-integratie en modulecontracten. Voeg gericht toe: `dnd-kit` voor Work, `React Flow` voor Admin Process Studio, `react-jsonschema-form` voor client-specifieke wizards en formulieren, `Docling` + `pgvector` voor context/documentbewijs, `Cerbos` voor geautoriseerde acties en `OpenTelemetry` plus eventueel `Langfuse` voor observability. Kies voor **één** duurzame procesengine via een korte architectuur-POC: **Temporal** (Python-fit) versus **Flowable Engine** (BPMN/DMN/CMMN en human tasks). Bouw een eigen businessdomein voor WorkItem, DecisionPackage, ProcessTemplate/Instance, Gate, EvidenceReference en WorkEvent; de engines zijn infrastructurele componenten en niet de eigenaar van de financiële beslissing of tenantcontext.

##### Licentietermen

- **MIT / Apache 2.0 / PostgreSQL-style:** doorgaans geschikt voor eigen commerciële SaaS en distributie mits naleving van notice-, copyright- en overige licentievoorwaarden. Apache 2.0 bevat onder meer patent-/noticebepalingen.
- **Open core:** kernrepo kan permissief zijn terwijl specifieke enterprise-features, submappen, dockerimages of hosted diensten apart gelicentieerd zijn.
- **Source-available / custom / SSPL / BUSL / SUL:** *niet* gelijkstellen aan permissieve open source; vooral risico bij customer-configurable workflow-SaaS, white-label, OEM of managed hosting.
- **Modellicenties:** voor documentmodellen en embeddings onafhankelijk van de code licentie verifiëren.

#### 2. Bestaande repo: bevestigde baseline

| Component / pad | Bestaand gedrag | Integratie-implicatie |
|---|---|---|
| `frontend/components/tasks/TasksView.tsx` | List/board, scopes `mine/agent/all`, prioriteitsfilter, periodieke refresh, detail drawer | **Uitbreiden** tot cross-module Work; niet een tweede Kanban-repo installeren |
| `frontend/components/tasks/TaskDetail.tsx` | Agent starten/stoppen, deliverables, comments, review en bestaande approve | Nieuwe Decision Workspace toevoegen; de huidige approve is **geen** formele financiële gate |
| `frontend/components/tasks/types.ts` | Task statuses, assignee persoon/agent, run states, events, deliverables | Nieuwe canonieke WorkItem in plaats van verregaande semantiek in bestaande Task proppen |
| `auto_ontology/server/ecl_dashboard/agent_tasks.py` | Postgres-backed agent taken, toolruns, outputregistratie, eigen agentworker; tenantchecks | AgentWorkRun en PreparationArtifacts hergebruiken via adapter; geen goedkeuring van businessbesluit impliceren |
| `auto_ontology/server/ecl_dashboard/automation.py` | Schedules, KPI-triggers, automation tasks, report versions, approvals, append-only audit | Adapter en eventuele reconciliatie naar gedeelde Work/Audit |
| `frontend/common/NavRail.tsx` | Work-items Tasks, Spaces, Automations; badge voor reviews | Home/Work/Cockpit/Projects-nav toevoegen op bestaande shell |
| `frontend/app/page.tsx` | `/` verwijst standaard naar `/dashboards` of admin | Nieuwe persoonlijke Home Cockpit inrichten |
| `frontend/components/admin/AdminShell.tsx` | Admin-shell met People, Modules, Prompts, Tools, etc. | Process Studio/Task Rules/Agent Policies/Audit toevoegen |
| `modules/_platform/contract.py` | Per module data contract, dashboards, agents, prompts, skills, tests/evals | Modulemanifest optioneel uitbreiden met **process templates** en task type definitions |
| `auto_ontology/server/tenancy.py` | Tenant resolutie, o.a. `sahra_gulf_bank` en `demo_mena_energy_001` | Alle nieuwe services autoriseren tegen **deze** tenant-identiteit, inclusief documenten |
| `frontend/components/canvas` + `collab/server.mjs` | Bestaande collaboratieve Spaces/Pages | Reuse voor projectdocumenten, opmerkingen en deliverables; niet als workflow engine |

**Opmerking:** in de eerdere v1.1-spec is Deep Agents/LangGraph benoemd als mogelijke doelarchitectuur, maar niet als bewezen actieve process runtime; verwar een Python-agentloop niet met een durable business process engine.

#### 3. Repositories met permissieve/commercieel geschikte kernlicentie

Rang: **A = gericht pilot**, **B = goede kandidaat**, **C = later/optioneel**. De 'fit' is een architectuurbeoordeling, geen load/performancebenchmark.

| ID | Repository / link | Bevestigde licentie | Reuse | Fit | Prioriteit / waarschuwing |
|---|---|---|---|---|---|
| R01 | [temporalio/temporal](https://github.com/temporalio/temporal) + [sdk-python](https://github.com/temporalio/sdk-python) | MIT | Durable business workflows, timers, retries, waits, Signals/Updates | Hoog, Python SDK | **A**, extra server/operations, eigen template-interpreter nodig |
| R02 | [flowable/flowable-engine](https://github.com/flowable/flowable-engine) | Apache 2.0 | BPMN, CMMN, DMN, human/system workflow | Hoog functioneel | **A alternatief**; aparte Java-service; OSS-engine ≠ enterprise-modeler |
| R03 | [xyflow/xyflow](https://github.com/xyflow/xyflow) | MIT | Admin Process Studio visual drag graph | Zeer hoog, React | **A**, zelf graph-validatie & save/publish bouwen |
| R04 | [clauderic/dnd-kit](https://github.com/clauderic/dnd-kit) | MIT | Work board drag/drop, order, keyboard navigation | Zeer hoog | **A**, alleen UI-interactie, geen autorisatiemodel |
| R05 | [rjsf-team/react-jsonschema-form](https://github.com/rjsf-team/react-jsonschema-form) | Apache 2.0 | Dynamic finance forms, review forms, client wizards | Zeer hoog | **A**, financieel grid blijft een aparte component |
| R06 | [eclipsesource/jsonforms](https://github.com/eclipsesource/jsonforms) | MIT | JSON Schema + UI Schema, conditional/dynamic layouts | Hoog | **B alternatief** voor R05; kies **één** formrenderer |
| R07 | [docling-project/docling](https://github.com/docling-project/docling) | MIT voor code | PDF, Office documenten omzetten naar structured content | Zeer hoog, Python | **A**, document-/OCR-/modellicenties afzonderlijk controleren |
| R08 | [pgvector/pgvector](https://github.com/pgvector/pgvector) | PostgreSQL-style license | Tenant-scoped embeddings / vector retrieval in bestaand Postgres | Zeer hoog | **A**, object-ACL prefilter en versioning zelf afdwingen |
| R09 | [cerbos/cerbos](https://github.com/cerbos/cerbos) | Apache 2.0 | Fijnmazige RBAC/ABAC voor human/agent/SoD | Hoog | **A**, aanvullend op Better Auth; niet twee identiteitsbronnen |
| R10 | [open-policy-agent/opa](https://github.com/open-policy-agent/opa) | Apache 2.0 | Policy engine, finance gate rules en checks | Hoog | **B alternatief** voor R09 voor policies; kies ownership per soort policy |
| R11 | [langfuse/langfuse](https://github.com/langfuse/langfuse) | MIT **core**; EE apart | Traces, agent evals, prompt tests | Hoog | **B**, EE audit/retention/RBAC niet vrij; NIET officiële audit ledger |
| R12 | [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | Apache 2.0 | Traces tussen UI, Python, worker, document extraction | Hoog | **A**, telemetry ≠ juridische audit trail |
| R13 | [OpenLineage/OpenLineage](https://github.com/OpenLineage/OpenLineage) | Apache 2.0 | Job/dataset/run lineage, herleidbare financial outputs | Hoog later | **B**, niet vanzelf claim-level evidence |
| R14 | [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | MIT (Python OSS package) | Stateful agents, agent human-interrupts, checkpointing | Hoog | **B**, pas toevoegen na runtime-inventarisatie, niet naast 3 agentharnesses |
| R15 | [langchain-ai/deepagents](https://github.com/langchain-ai/deepagents) | MIT | Agent planning, subagents, context, skills en approvals | Relevant | **B experimenteel**, uitgebreide agenttools moeten gecontroleerd worden |
| R16 | [pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai) | MIT | Typed decision package generation / validation | Hoog | **B alternatief** voor agent code; geen tweede orchestration-framework automatisch introduceren |
| R17 | [deepset-ai/haystack](https://github.com/deepset-ai/haystack) | Apache 2.0 | RAG retrieval/reranking/pipelines | Hoog | **B**, alleen als eigen retrieval niet volstaat; overhead met agentstack |
| R18 | [qdrant/qdrant](https://github.com/qdrant/qdrant) | Apache 2.0 | Externe gespecialiseerde vector database | Middel | **C**, start met pgvector om extra datastore te vermijden |
| R19 | [kestra-io/kestra](https://github.com/kestra-io/kestra) | Apache 2.0 core | Declaratieve YAML process/ETL jobs | Middel | **B alternatief** voor system integration; Enterprise-functionaliteit apart |
| R20 | [Unstructured-IO/unstructured](https://github.com/Unstructured-IO/unstructured) | Apache 2.0 voor core | Alternatieve document ingestion en chunking | Hoog | **B alternatief** voor Docling; model/dependency-review nodig |
| R21 | [bpmn-io/bpmn-js](https://github.com/bpmn-io/bpmn-js) | **bpmn.io-license, afwijkend van MIT** | Formele BPMN process modeling | Hoog | **B**, verplichte zichtbare bpmn.io-watermark behouden |
| R22 | [bpmn-io/form-js](https://github.com/bpmn-io/form-js) | bpmn.io-license | Visuele schema-based form builder | Hoog | **B alternatief** voor custom RJSF-editor, watermark licentie |

##### 3.1 Niet direct kiezen voor configureerbare commerciële SaaS zonder licentiegesprek

| Repository | Exact licentierisico / advies |
|---|---|
| [n8n-io/n8n](https://github.com/n8n-io/n8n) | Sustainable Use License. Officiële update **6 oktober 2026**: als **klanten workflowlogica configureren** via jouw UI/API/AI-agent, is commerciële licentie nodig; white-label/hosting ook. **Niet default integreren.** Bron: https://support.n8n.io/article/can-i-use-your-license-for-my-use-case |
| [camunda/camunda](https://github.com/camunda/camunda) (Camunda 8 Zeebe, Operate, Tasklist etc.) | Camunda License v1 / self-managed runtime commercieel voor productie. **Niet als free commercial OSS aannemen.** Bron: https://docs.camunda.io/docs/reference/licenses/ |
| [inngest/inngest](https://github.com/inngest/inngest) server | SSPL + deferred Apache 2.0 (DOSP). SDK's zijn Apache 2.0 maar server niet permissief op het moment van onderzoek. Bron: https://github.com/inngest/inngest |
| [codenotary/immudb](https://github.com/codenotary/immudb) | BUSL 1.1 voor actuele releases, extra use grant en time-delayed Apache conversion. **Geen standaard permissieve OSS-keuze** voor geïntegreerde commerciële auditservice. Bron: https://github.com/codenotary/immudb/blob/master/LICENSE |
| [langfuse/langfuse](https://github.com/langfuse/langfuse) enterprise subfeatures | Core MIT, **advanced audit logs, data retention, SCIM, project-level RBAC** commercieel gelicentieerd. Gebruik eigen Work audit. Bron: https://langfuse.com/self-hosting/license-key |

#### 4. Kritische keuze workflow engine: Temporal vs Flowable

| Criterium | Temporal + eigen template-adapter | Flowable OSS BPMN/DMN/CMMN |
|---|---|---|
| Kernlicentie | MIT | Apache 2.0 |
| Python fit | **Zeer goed** via Temporal SDK | REST-integratie naar Java-service |
| Levensduur weken/maanden | Sterk: durable timers/retries | Sterk: business process persistence |
| Human tasks, assignments | **Zelf** modelleren in Frontier Finance WorkItem | Native engineconcepten |
| BPMN standaard | Niet native; ReactFlow/JSON contract zelf compileren | Native BPMN + CMMN/DMN |
| Klant configureert eigen proces | Template interpreter en validator zelf ontwerpen | Modellen/definities kunnen engine-native zijn, maar SaaS UX/security blijft eigen werk |
| Operatie/infra | Extra runtime, worker, storage, monitoring | Extra Java-service, REST, engine store |
| Bestaande Python agentworker | Activities callen via Python, adapter | REST/service tasks callen bestaande FastAPI worker |
| Doorontwikkeling | Sterke async-agent combinaties | Beste keuze bij BPMN-compliance/complex case management |
| Mijn oordeel | **Voorkeur als eigen proces-editor + Python-stack leidend is** | **Voorkeur als expliciete BPMN/DMN/cases klantvereisten zijn** |

**Architectuurregel:** kies maximaal **één** business workflow engine voor ProcessInstance. Bestaande ECL agentworker en report scheduler zijn werkuitvoerders/legacy adaptors, niet nog twee procesengines in de nieuwe domeinarchitectuur.

Temporal Workflow Updates/Signals kunnen gebruikt worden voor wachtende menselijke beslissingen, **maar autorisatie en SoD-controle moeten in FastAPI plaatsvinden vóór het doorgeven van zo'n bericht**. Zie: https://docs.temporal.io/encyclopedia/workflow-message-passing

#### 5. Component-to-feature-mapping

| Frontier capability | Herbruikbare component | Eigen code blijft nodig |
|---|---|---|
| Home Personal Cockpit | Bestaande UI/Next.js; eventueel dnd-kit voor reordering | Persoonlijke priority aggregator, permitted work queries, SLA/AI status |
| Work Scrumboard | Bestaande TasksView + dnd-kit | Canonical WorkItem, process metadata, server-side status transitions |
| Full-screen Cockpit | Bestaande TaskDetail + nieuwe React focus-view | Queue navigation, keyboard/swipe, option cards, confirmation/SoD |
| Cockpit split AI | Bestaande chat/SSE en agent services | Task-scoped RAG, persisted chat linked to work item, revised decision packages |
| Admin Process Designer | React Flow | Template schema, validation, typed nodes, gate config, publish/versioning |
| Wizard/Form | rjsf of JSON Forms | Finance-specific widgets, domain validations, typed process inputs |
| Long-running Workflows | Temporal **of** Flowable | Process runtime adapter, domain events, idempotency, review semantics |
| AI proactive preparation | Bestaande Agent Tasks + evt. LangGraph/Deep Agents | AgentWorkRun, task-trigger dispatch, safe tool permissions, verified choices |
| Documents & RAG | Docling + pgvector, eventueel Haystack | Connectors, ACL, document versions, extraction hashes, source citations |
| Evidence + Audit | Bestaande audit + OTel/OpenLineage | `work_event`, evidence claims, validation receipts, decision-time snapshot |
| Permissions | Better Auth + evt. Cerbos | Domain/tenant/record policies, signed actor, SoD, gate guard |
| Agent observability | OpenTelemetry + evt. Langfuse | Official finance audit and data provenance remain in PostgreSQL |
| Modules | `modules/_platform` registries | Per-module `processes/*.yaml`, step types, agents, permission contracts |

#### 6. Belangrijke integratieregels

1. **One system of record for Work:** Home, Work, Projects, Cockpit lezen dezelfde `work_item` en `work_event` tabellen. Legacy `agent_task`/`automation_task` krijgen adapters met namespaced IDs tot migratie.
2. **One human owner:** AI-preparation is gekoppeld maar verandert de human assignment niet. Eenvoudig: `WorkItem.assignee_user_id` en `AgentWorkRun.work_item_id`.
3. **AI-opties zijn geen approvals:** Two option cards plus `Discuss with AI`; elke formele keuze gaat via een afzonderlijk beschermd serverendpoint, geschreven `DecisionRecord`, gate checks en immutable evidence manifest.
4. **No click-through governance:** drag-and-drop, swipe en chat kunnen nooit autorisatie of financiële gates omzeilen.
5. **Versioned process templates:** Admin publiceert een gevalideerde versie; draaiende instances blijven daarop vastgepind. Dynamische wijzigingen lopen via expliciete migratie.
6. **ACL before RAG:** tenant + gebruiker + documentrechten + documentversie bij retrieval en bij preview opnieuw controleren. Geen cross-tenant embedding-lekken of unrestricted vector similarity query.
7. **Source-of-truth links:** bronbestand blijft onder source ACL (SharePoint, document repository, ERP etc.). Evidence bevat stable identifier, version, hash, page/row/field-locator, effective period, status en verificatiereceipt.
8. **Audit ≠ telemetry:** Langfuse/OTel toont modeltraces; `work_event`/`decision_record`/`evidence_manifest` vormen wettelijke governance- en besluitvormingshistorie.
9. **One permission source:** Better Auth blijft identiteit; Cerbos besluit over contextafhankelijke finance acties. Beleid nooit uitsluitend in React Flow, client of prompt.
10. **Notices and SBOM:** pin commit/tag, archiveer license + NOTICE, controleer transitieve dependencies, assets/fonts/pretrained models, registreer SPDX/third-party notices per productrelease.

#### 7. Voorstel voor repo-inpassing (nog niet uitgevoerd)

```
frontend/
  app/home/page.tsx                  # persoonseigen prioriteiten en Work aggregatie
  app/work/page.tsx                  # unified Scrumboard
  app/work/cockpit/page.tsx          # grote focus view, split AI
  app/projects/[id]/page.tsx         # process / project workspace
  app/admin/processes/page.tsx       # tenant Process Studio
  components/work/*                  # adapters, board, decision cards, evidence viewer
  components/process-designer/*      # xyflow nodes, step editor, versioned templates
  components/forms/*                 # rjsf templates, finance-specific widgets
  app/api/work/[...path]/route.ts    # authenticated gateway

auto_ontology/server/
  work/                              # WorkItem, Assignment, Decision, WorkEvent APIs
  process_runtime/                   # contracts + Temporal OR Flowable implementation
  context_evidence/                  # sources, ACL, claim, document reference, manifests
  policy/                            # domain guards, optional Cerbos client
  document_ingestion/               # docling parser + embedding job + pgvector

modules/<module_id>/
  processes/*.yaml                   # reusable process templates
  work_types/*.yaml                  # finance-specific steps/forms/decision constraints
  agents/*.yaml                      # existing per-module agent definitions
```

**Herbruik eerst:** `TasksView`, `TaskDetail`, `agent_tasks.py`, `automation.py`, `AdminShell`, `NavRail`, `modules/_platform/contract.py`, bestaande chat SSE en tenancy. **Vermijd** codekopieën van complete open-source task-managementsystemen: deze zouden UI, rollen, projectstructuur en datamodel dupliceren.

#### 8. Implementatievolgorde met beslismomenten

**Fase 0 — due diligence + spike (1 sprintgrootte, geen vaste tijdclaim):** maak license ledger; proef React Flow + rjsf + dnd-kit in bestaand frontend; bouw **dezelfde** budget-review workflow in minimal Temporal en Flowable spike. Documenteer metrics: opstart-/onderhoudslast, Python/Java skillbehoefte, template-to-execution mapping, human wait/resume, retries, user task visibility en audit consistency. Maak ADR voor één engine.

**Fase 1 — Work UI:** canonical read model boven bestaande task APIs; gedeelde counts Home/Work; scrumboard; Cockpit focus, split chat, context/evidence tabs. Geen echte finance approval totdat policy engine er is.

**Fase 2 — workflow + admin:** durable execution, process definition/versioning, typed tasks/forms, assignments, SLA, gate guards, Admin Process Designer.

**Fase 3 — evidence + agent pre-work:** Docling, pgvector, ACL, DocumentVersionReference, EvidenceReceipt en DecisionPackage met 2 routes + chat. Automatisch agentvoorwerk zonder menselijke taak af te handelen.

**Fase 4 — compliance + regressie:** SoD, idempotency, tenant-negative tests, append-only event audit, replay/restore, trace-to-decision correlation, permission-filtered audit export en evaluaties van hallucinated evidence.

**Fase 5 — modules & demo's:** registreer moduleprocessen voor ECL/credit risk en Azirra operations; **pas hierna** de separate Budgeting & Analysis-uitwerking en nieuwe synthetische data zoals afgesproken.

#### 9. Minimum acceptatiecriteria voor de OSS-integraties

- Commercieel SaaS-recht en verplichtingen voor **exacte** package-, image- en modelversie schriftelijk in een dependency ledger vastgelegd.
- Customer-configurable ProcessTemplate leidt tot versiegebonden ProcessInstance en sluitende uitvoer- en auditstatus.
- Menselijke `WorkItem` in Home + Work + Cockpit terwijl gekoppelde `AgentWorkRun` parallel loopt.
- Dnd-kit drag-and-drop maakt uitsluitend toegestane transities; direct backend `PATCH status=done` omzeilt nooit de gate.
- Er is geen auto-approval, budget-writeback of cash/payment action door een AI-optie of chat zonder policycontrole.
- AI-claims en opties hebben source ID, versie, page/row locator, freshness en verificatiereceipt of expliciet `INSUFFICIENT_EVIDENCE`.
- Simuleer user uit Sahra Gulf Bank op Azirra-document: **403/404**, ook na vector retrieval en via ongeautoriseerde document preview.
- Worker crash tussen agentprework en menselijke beslissing: geen dubbel work item, run herstelt, event ledger consistent.
- Functioneel audit-exportpakket reconstrueert welke gebruiker/agent welke versie/bewijsstukken bij een beslissing zag.
- Nieuwe componenten voldoen aan bestaande `uv`/`pnpm`/Ruff/Prettier/Next.js build/test gates.

#### 10. Primair geverifieerde bronnen

**Permissieve repositories:**

- Temporal: https://github.com/temporalio/temporal ; Python SDK https://github.com/temporalio/sdk-python ; messages https://docs.temporal.io/encyclopedia/workflow-message-passing
- Flowable: https://github.com/flowable/flowable-engine
- React Flow: https://github.com/xyflow/xyflow
- dnd-kit: https://github.com/clauderic/dnd-kit
- react-jsonschema-form: https://github.com/rjsf-team/react-jsonschema-form
- JSON Forms: https://github.com/eclipsesource/jsonforms
- Docling: https://github.com/docling-project/docling
- pgvector license: https://github.com/pgvector/pgvector/blob/master/LICENSE
- Cerbos: https://github.com/cerbos/cerbos
- Open Policy Agent: https://github.com/open-policy-agent/opa
- Langfuse licensing: https://langfuse.com/self-hosting/license-key
- OpenTelemetry: https://github.com/open-telemetry/opentelemetry-python
- OpenLineage: https://github.com/OpenLineage/OpenLineage
- LangGraph: https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/pyproject.toml
- Deep Agents: https://github.com/langchain-ai/deepagents
- PydanticAI: https://github.com/pydantic/pydantic-ai
- Haystack: https://github.com/deepset-ai/haystack
- Qdrant: https://github.com/qdrant/qdrant
- Kestra: https://github.com/kestra-io/kestra
- Unstructured: https://github.com/Unstructured-IO/unstructured
- bpmn-js conditional: https://github.com/bpmn-io/bpmn-js/blob/develop/LICENSE
- form-js: https://github.com/bpmn-io/form-js

**SaaS-licentievalkuilen:**

- n8n, updated 6 Oct 2026: https://support.n8n.io/article/can-i-use-your-license-for-my-use-case
- Camunda 8: https://docs.camunda.io/docs/reference/licenses/
- Inngest server: https://github.com/inngest/inngest
- immudb Business Source License: https://github.com/codenotary/immudb/blob/master/LICENSE
- Langfuse enterprise boundary: https://langfuse.com/self-hosting/license-key

---

**Conclusie:** start niet met een open-source SaaS-app klonen. **Bouw Frontier Finance's onderscheidende Human Cockpit, Work/Decision/Evidence domein zelf boven op herbruikbare MIT/Apache/PostgreSQL gelicentieerde bouwstenen.** De sterkste objectieve fork in the road is **Temporal vs Flowable**; behandel die als een expliciete architectuurbeslissing na een POC, niet als reeds geïnstalleerd.

---

## v1.2 change log and source provenance

- Preserves the complete v1.1 specification and its existing 48 acceptance criteria.
- Adds a prioritized open-source dependency map, license obligations, ADRs, Temporal-versus-Flowable POC, integration boundaries and phased delivery plan.
- Adds AC-49 through AC-61 for commercial integrations, reliability and security.
- Preserves the full November 11 open-source research as Appendix A.
- Existing implementation facts were grounded in the reviewed GitHub commit and the two previous source specifications; new architecture is marked as *proposed*. No new live performance or integration tests have been run for this consolidated file.

**Consolidation source files:**
- `Frontier_Finance_Human_Cockpit_Agentic_Work_Platform_SPEC_v1_1_Context_Evidence_Audit.md` (full original v1.1 specification).
- `Frontier_Finance_Open_Source_Integratie_En_Licentieonderzoek_2026-11-11.md` (full original open-source and licensing review).
- [`ayoubse/Agentic-AI-over-BI` at commit `2f74936`](https://github.com/ayoubse/Agentic-AI-over-BI/commit/2f74936e39e78c9ec7b1860d05b9f791ea28a4b8) (reviewed baseline).
