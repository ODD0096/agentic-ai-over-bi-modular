# Frontier Finance — AI Workspaces Roadmap

**Created:** 2026-11-15  
**Status:** deferred product backlog, not implemented.  
**Product decisions:** [AI_WORKSPACE_DECISIONS_2026-11-15.md](AI_WORKSPACE_DECISIONS_2026-11-15.md).  
**Existing Work implementation and open items:** [STATUS.md](STATUS.md), [ADR-WORK.md](ADR-WORK.md).

## Relation to the new canonical Frontier Finance and Harness V3.1 roadmaps

This **15 November deferred-workstream backlog** is preserved. The **current build priority** is the [root ROADMAP.md](../../ROADMAP.md), with Variance/Forecasting engine trust and Company Brain module access before advanced autonomy. The [Agent Harness V3.1 Technical Upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) provides mode resolution, authorized skills/tools, human review and durable tasks, but it does **not** take ownership of structured Workspace workflows away from Work. SOP-generated templates must be reviewed and published by an authorized person; personal AI autonomy requires explicit opt-in. Treat W-R01/W-R02/W-R03 as proposals until their own tests run.


## W-R01 · SOP-to-Workflow Generator (#04)

**User outcome:** Process owner imports a governing SOP, Word procedure or checklist and receives a reviewable **draft process template**.

**Experience:** Admin Process Studio → Import SOP → Extract steps and controls with source citations → Editable process graph/forms/roles → Simulate → Validate policies/segregation of duties → Human Publish as a new immutable template version.

**Reuse:** existing harness document retrieval + ACLs, Company Brain, process template/form contracts and Admin Process Studio.

**Security & quality:** source text cannot grant permissions, unrecognized steps cannot publish, missing controls are flagged, no silent automatic publication.

**Acceptance:** a process owner can trace each generated step to a passage, amend it, run a simulation, and explicitly approve publication. Existing published versions stay immutable.

**Priority:** after stable Process Workspace and baseline process-template UX.

## W-R02 · Predictive Process Management (#07)

**User outcome:** Finance leads see which process cycles are likely to miss milestones and get explainable suggestions to prevent delays.

**Experience:** Process Workspace → Deadline risk, dependency map, at-risk steps, suggested actions; Home shows personal cross-process alerts.

**Method:** begin with deterministic SLA rules and historical process-event trends; evaluate backtested predictions only after sufficient history and quality checks. Inputs may include event logs, delays, workload signals, dependencies and process retries.

**Security & quality:** never confuse forecasts with facts; avoid intrusive employee profiling; do not automatically reassign human owners or approve finance decisions.

**Acceptance:** every warning is attributable to available events and assumptions; measure lead time, precision, false positives and overrides across cycles.

**Priority:** after the Work event ledger and process analytics have stable historical data.

## W-R03 · Personal AI Autonomy Settings (#09)

**User outcome:** Clear, governed controls for what AI can prepare, recommend and execute on behalf of a user or process.

**Experience:** Agent Settings / Admin Work Policies with context-sensitive visibility in the Process Workspace. Modes: `Assist`, `Prepare`, `Propose`, `Execute within approved limits`. The exact UI options are a design choice, not permission-granting toggles.

**Runtime:** permissions scoped to role, agent/playbook, process instance, capability and action; policy precedence, budgets, idempotency, approvals, server-side audit and segregation of duties.

**Security & quality:** model instructions never override a denial; formal financial approvals and sensitive transactions require proper authority, and only authorized executions can have side effects.

**Acceptance:** tests demonstrate denied execution before side effects, versioned policy changes and safe defaults, including untrusted document content.

**Priority:** basic visibility/settings earlier; broader execution autonomy only after the gateway and verification infrastructure are hardened.

## Sequencing and dependencies (illustrative)

1. First extend the existing **Process Workspace** with contextual Sidekick, investigation cases, collaboration, decisions, evidence and improvement.
2. Stabilize harness-to-Work contracts, decision/evidence verification, policy boundaries and end-to-end tests.
3. Ship safe basic autonomy settings (W-R03); defer expanded execution permissions.
4. Implement governed SOP-to-workflow draft generation and human simulation/publish (W-R01).
5. Introduce predictive cycle-risk warnings once trustworthy historical event data is sufficient (W-R02).

## Not deferred: decisions outside this roadmap

- **#01** Outcome-Based Workflows → central Sidekick Harness + existing typed Work runtime.
- **#02** Investigation Cases → Diagnostic Skill + existing Diagnostics engine; stand-alone agent conditional; no background text-to-SQL per ADR-14.
- **#03** Process Twin → Ontology for semantic relations; Work runtime for status/events.
- **#05, #06, #08, #12** → Process Workspace features.
- **#10** Generative Task Interfaces → separate exploratory UX topic; retain OpenUI/OIU.
- **#11** Finance Agent Playbooks → Agent Settings.

This document records user-requested roadmap additions; it does not imply a release date, a completed build or a technical platform upgrade.
