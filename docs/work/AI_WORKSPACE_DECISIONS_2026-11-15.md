# Frontier Finance — AI Workspace & Harness Decisions

**Date:** 2026-11-15  
**Status:** product decisions + design proposal; not an assertion of implementation.  
**Basis:** `docs/work/HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md`, `docs/work/ADR-WORK.md`, `docs/work/STATUS.md`, `docs/harness/README.md`, `docs/harness/01-architecture-decisions.md`.

## Preserve the existing Work platform

The current repository already contains Home, a Work board, a focused decision Cockpit, Projects & Processes, a typed Work runtime, evidence/decisions, role policies and Admin Process Studio. The new **Process Workspace** extends those surfaces, not a parallel task manager, audit ledger, approval mechanism or process runtime.

Architectural invariants: human owners retain accountability during AI preparation; decisions require server-side permissions, evidence and segregation of duties; process versions are immutable after publication. Work currently uses a deterministic typed PostgreSQL runtime. A Temporal/Flowable POC remains open for production-scale customer-configured processes. Deep Agents/LangGraph harness expansion is a proposed/partially staged direction, not a confirmed Work-runtime replacement.

**Critical ADR-14:** text-to-SQL only runs for a signed-in user's own explicit chat data-question. It is prohibited in proactive, background, scheduled or agent work. Diagnostics preparation must use allowed, certified data/facts, approved forecasts, ontology definitions and approved analytical capabilities, not background text-to-SQL.

## Decisions on twelve ideas

| Idea | Placement / decision |
|---|---|
| **01 Outcome-Based Workflows** | Accepted. Build from the central **harness**: goal → context & planning → allowed capability execution → financial verification → work artifact → human decision. The Work runtime remains process authority. |
| **02 AI Investigation Cases** | Challenge agent-first thinking. A durable **Investigation Case** belongs to Work. Start with a reusable **Diagnostic Skill** invoking existing Digital Diagnostics, ontology and verification engines. Introduce a dedicated Diagnostic Agent only if long-running delegation, parallel work, separate context/permissions and independent evaluation justify it. Never bypass ADR-14. |
| **03 Living Process Twin** | The **Ontology owns semantic definitions and links** across processes, tasks, people, KPIs, decisions, assets and evidence. Runtime state, status, assignments, SLA and events remain in Work/process stores. A twin is a read model combining ontology + events + metrics, not a second execution engine. |
| **04 SOP-to-Workflow Generator** | Defer to [AI Workspaces Roadmap](ROADMAP_AI_WORKSPACES.md): governed draft templates from SOPs, review/simulation and explicit publish; no automatic authority from document text. |
| **05 AI Collaboration Negotiator** | Process Workspace: requested inputs, dependencies, responses, accountability, conflict resolution. Sending messages requires permitted action/policy. |
| **06 Intelligent Approval Gate** | Process Workspace using the existing **Cockpit** and decision/evidence services; pre-review with risks, changed assumptions, missing evidence, and policy exceptions; formal approval stays human. |
| **07 Predictive Process Management** | Defer to [roadmap](ROADMAP_AI_WORKSPACES.md). |
| **08 Decision Memory & Commitments** | Process Workspace: decision owner, rationale, evidence manifest, planned financial outcome, follow-up and actual realized impact. |
| **09 Personal AI Autonomy Settings** | Defer to [roadmap](ROADMAP_AI_WORKSPACES.md). Govern via server-side role/process/action policies, not client toggles alone. |
| **10 Generative Task Interfaces** | Reserve for dedicated UX exploration. Preserve existing OpenUI/OIU components and interactive widgets; no new UI stack selected. |
| **11 Finance Agent Playbooks** | **Agent Settings**: versioned skills/playbooks, tool rights, context, evaluation, budgets, oversight. Process templates reference approved playbook versions. |
| **12 AI Process Improvement Advisor** | Process Workspace: bottlenecks, rework, SLA trends, root-cause evidence and reviewable improvements to process design. |

## Process Workspace — user model

**A Process Workspace is a home for one concrete process instance**, e.g. a specific Monthly Business Review or Rolling Forecast. It is distinct from:
- **Home**: personal cross-process priorities.
- **Work board**: cross-process task triage.
- **Cockpit**: focused decision / approval overlay.
- **Admin Process Studio**: process template / policy configuration.

Use one compact desktop screen, not several vertically stacked dashboards. Header: process goal, owner, entity, period, stage, status, deadline, blocker and version. Body: tabs or a small navigation rail:

1. **Overview** — AI-prepared state-of-work, KPI effects, risks, blocked dependencies and suggested next human decisions.
2. **Work & Collaboration** — human and agent work listed side-by-side while preserving human ownership; requests across Finance and Operations, input and follow-ups.
3. **Investigations** — durable cases: material variance, hypotheses, diagnostic skill/engine results, evidence, conclusion, uncertainty and next action.
4. **Decisions** — proposals, simulations, exception risks and pointers to the existing decision Cockpit.
5. **Evidence & Documents** — ACL-respecting source links, versions, claim-level verification, relevant SOPs and audit history.
6. **Improve** — process KPIs, bottlenecks, measured effect of previous actions and proposed improvements.

Place the contextual **Personal AI Sidekick** in a collapsible drawer / split view scoped to the current process and work item. Reuse existing cards, drawers and centered decision pop-ups. Avoid a new generic chatbot or duplicated approvals.

## Diagnostic architecture recommendation (#02)

`Investigation Case (Work)` → `Diagnostic Skill (procedure)` → `Digital Diagnostics + approved governed capabilities (calculations)` → `Evidence / Finance Verification` → `Recommendation` → `Human Review`.

A separate agent is optional only when its capabilities, autonomy bounds, background delegation and distinct evaluation justify the operational complexity. The ontology supplies business meaning; it must not become the authoritative process event store.

## Roles

- **FP&A Manager / Process Owner**: outcome, progress, exceptions, AI-prepared work and approvals.
- **Controller / Analyst**: diagnostics, reconciliations, data evidence, commentary and scenarios.
- **Business Contributor**: scoped input requests, dependencies, deadlines and review feedback.
- **CFO / Approver**: evidence-grounded decisions via Cockpit, with human responsibility.
- **Personal Sidekick**: prepares, coordinates, explains and proposes under policies; no business ownership.
- **Process Admin**: templates, permissions and process settings via existing Admin tools.

## First UX scenario

**Monthly Business Review**: launch process → harness proposes an outcome-based plan → allowed sources are attached → diagnostic skills investigate material exceptions → assigned colleagues provide input → commentary/scenarios are consolidated → manager reviews via Cockpit → decisions/commitments are logged → process improvement suggestions appear after completion.

**Next design focus:** the Process Workspace layout, role-specific default views, AI interactions, investigation cards, collaborations, decisions and centered pop-ups. **Generative Task Interfaces (#10)** will be explored separately afterward.

**Deferred backlog:** [ROADMAP_AI_WORKSPACES.md](ROADMAP_AI_WORKSPACES.md).
