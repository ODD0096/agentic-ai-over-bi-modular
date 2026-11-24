# Frontier Finance — Step 04: Project Creation & Work Assignment

**Implementation specification + independent critical review — v1.0**  
**Date:** 12 November 2026  
**Repository:** `ayoubse/Agentic-AI-over-BI`  
**Reference commit reviewed:** `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f` (`main`)  
**Status:** DESIGN READY WITH MANDATORY SECURITY/CUTOVER CONDITIONS; **not implemented or runtime-verified in this task**  
**Next separate deliverable:** Step 05, Financial Baseline Processing (not implemented here)

---

## 0. Executive decisions

1. **Projects are for executing business processes and preserving evidence, not analytics dashboards.** No "Project Mission Control". Analytics belong in the Widget Library and analytical dashboards; Projects deep-link to the relevant governed widget with project scope.
2. **One canonical Project Space** for all modules, extending the existing Work project's model and `/projects` routes. A historical `fpa_workspace` is a compatibility/source reference, not a second project type or new source of truth.
3. **One guided creation wizard:** Type → Scope & period → People & agents → Deadlines → Review & create. Reuse existing FP&A planning and Work process runtime; consolidate presentation, not reimplement financial and workflow services.
4. **Work templates remain versioned, executable contracts.** W01 remains six stages and gates G1–G6. Analyze Performance and Define Financial Targets become detailed execution inside stage 1 in subsequent steps; do **not** quietly change W01's published templates here.
5. **Humans remain accountable.** Rule-based eligible candidate selection is authoritative; AI may explain, suggest follow-up work, and prepare a draft, not assign itself approval or bypass role, scope, SoD or reviewer controls.
6. **Head of FP&A** is the module-wide business super-approver, subject to tenant scope, SoD and non-overridable technical/financial hard controls.
7. **Closed projects open Audit & Outcomes first.** All decisions, agent activity, versions and downstream references must be reconstructible. Append-only audit entries are not edited or deleted.
8. **Legacy Budgeting & FP&A frontend is deprecated,** including its wizard, workspace panel, and planning-oriented project navigation after verified replacement. Keep the finance engines, plan records, W01–W07, old project IDs, audit, services and compatibility APIs until dependency migration is proven.
9. **Dagster owns data asset execution.** Work Runtime owns business processes, tasks, gates, decisions and human/agent coordination. Do not use Dagster as the project lifecycle controller.
10. **No new third-party UI dependencies for step 4 by default:** dnd-kit, React Flow, RJSF already occur in `frontend/package.json`. Reuse before adding an alternative.

### Scope boundary

**IN:** project template discovery, creation, role/scope validation, eligibility, assignment plan, AI planning proposals, lifecycle states, Project Space, active/closed audit experience, APIs, migration, admin requirements, tests.  
**OUT:** writing/seed data; detailed Financial Baseline and Target calculation logic; new widget-rendering contracts; arbitrary custom visual workflow editor; redesign of Task Cockpit; full parallel budget-owner execution; workflow runtime replacement; Dagster installation.

---

## 1. Verified repository inventory

> **Evidence classification:** `CODE PRESENT` means source inspected, not an independently successful production or database runtime check. `REPO TEST CLAIM` reflects project documents; testing must be repeated for release. `PROPOSED` is a new requirement.

| Area | Source | Observed capability / limitation | State |
|---|---|---|---|
| Core Project list/detail | `frontend/components/work/Projects.tsx`, `frontend/app/projects/[id]/page.tsx` | Project and process links, work items, decisions | CODE PRESENT |
| Universal process wizard | `frontend/components/work/NewWorkflowWizard.tsx` | Starts published processes, 4-stage wizard for generic Work | CODE PRESENT |
| FP&A wizard | `frontend/components/fpa/Wizard.tsx` | Five steps; creates W01–W07 workspaces using `/fpa/workspaces/plan` and `/fpa/workspaces` | CODE PRESENT |
| Project-backed FP&A workspace | `auto_ontology/server/fpa/workspaces.py` | Server validates planning request; creates project + process + `fpa_workspace` transactionally | CODE PRESENT |
| FP&A data and role scopes | `auto_ontology/server/fpa/scope.py`; `workspaces.py::_covers` | Role/scope candidate checks; **identified scope-granularity risk** | CODE PRESENT + REVIEW FINDING |
| Work permissions | `auto_ontology/server/work/permissions.py` | Server-side `work_role` grants; `head_fpa` override/approval rights; admin cannot self-grant | CODE PRESENT |
| Work runtime | `auto_ontology/server/work/runtime.py` | Immutable template pinning, sequential activation, assignment resolution, outbox, incident creation | CODE PRESENT |
| Published process templates | `auto_ontology/server/work/templates.py` | Graph validation, immutable published versions; `WAIT_EVENT`, `PARALLEL_SPLIT/JOIN`, `SUBPROCESS` not yet supported | CODE PRESENT |
| Annual Budget W01 | `modules/budgeting_fpa/processes/W01_annual_budget.yaml` | Six stages, G1–G6, defined human roles and controls | CODE PRESENT |
| W01 stage 1 form | `modules/budgeting_fpa/forms/w01-scope.schema.json` | Only flags `targets_confirmed`, `owners_confirmed`, free-text `definitions`; **not a full target model** | CODE PRESENT + REPLACEMENT REQUIRED LATER |
| Agents/work preparation | `auto_ontology/server/work/prework.py` | Governed read/prepare evidence packages; not general arbitrary AI staffing | CODE PRESENT |
| Workflow gate review | `auto_ontology/server/work/gate_review.py` | Post-human approval independent check, hard controls, append-only review | CODE PRESENT |
| Work ledger | `auto_ontology/server/work/store.py` | Hash-chained `work_event`; decision manifests; `work_assignment`, agent runs, outbox | CODE PRESENT |
| Project audit API | `auto_ontology/server/work/home.py`, `router.py` | Project detail and global/item audit APIs; unified closed-project dossier **not proven** | PARTIAL |
| Existing FP&A project panel | `frontend/components/fpa/WorkspacePanel.tsx` | Stage/gate display and links pointing to legacy planning routes | TO DEPRECATE |
| FP&A data readiness in wizard | `workspaces.py::_readiness` | `len(data.read(...)) > 0`; **not sufficient evidence of complete, certified financial data** | PARTIAL |
| Scheduling | `workspaces.py::_business_days` | Weekends only, no country holiday calendar | PARTIAL |
| Agent suggestions in wizard | `workspaces.py::create` accepts optional accepted suggestions | The `plan` method **does not itself create AI-authored suggested tasks** | PARTIAL |
| Test evidence | `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`, `docs/work/STATUS.md` | Documents claim working demos/tests as of Nov 2026; no tests executed here | REPO TEST CLAIM |

### Confirmed pre-existing dependencies

- UI package versions shown in `frontend/package.json`: `@dnd-kit/core` 6.3.1, `@dnd-kit/sortable` 10.0.0, `@rjsf/core` 5.24.12, `@xyflow/react` 12.8.2.
- Existing FP&A client uses `/fpa/workspaces/templates`, `/fpa/workspaces/plan`, `/fpa/workspaces`, `/fpa/workspaces/{id}`.
- Generic Work client uses `/projects`, `/processes`, `/processes/startable`, `/work/items`, `/work/items/{id}/context`, `/work/items/{id}/decision-package` and relevant decision/audit routes.
- The W01 template uses legacy `module_id: budgeting_fpa`. No code-level module-ID migration is authorized in this step.

---

## 2. Product information architecture

### 2.1 Main navigation

```text
Home                   Personal priorities (not project control)
Dashboards             Analytics & decisions, assembled from Widget Library
Widget Library         Discover, preview and place governed analytics
Projects               All projects, create, active work and completed audit
Work                   Tasks and Task Cockpit
AI Sidekick             Investigate, explain and prepare (not formal approval)
Data & Ontology        Sources, Finance Data Products, ontology and lineage
Admin                  Roles, process templates, agents, prompts and monitoring
```

**No Project Mission Control.** Project health is allowed *within the Project Space*, not as an analytical dashboard. Deep links from Projects to analytical widgets retain tenant/entity/fiscal/version context but cannot grant new permissions.

### 2.2 Project list

- Tabs: **Active**, **Completed**, **All**; user-level search and filters for process, year, organisation, owner, status.
- Project cards show: name, business process, fiscal year, scope, owner, stage, due date, current blocker count. No financial KPIs in the card.
- Primary CTA: **Create Project**.
- On completed cards: final outcome, completed date, button **View Audit**.
- Scope-aware list based on real project/process relationship and Work/data permissions.
- `No active projects` empty state must not silently hide historical completed projects.

### 2.3 Active Project Space

Only four top-level tabs:

| Tab | Content | Main action |
|---|---|---|
| `Overview` | Goal; process version; scope; current stage; next milestone; blockers; most relevant deliverable | Open current work / view governed analysis |
| `Work & People` | Human accountable owner per step, RACI hints, assigned agents, current work items, delegation history, deadlines | Open Task Cockpit / authorized reassignment |
| `Artifacts & Evidence` | Versioned baseline/target/budget links, data product references, document references, quality/evidence status | Open appropriate analytical widget / inspect provenance |
| `Activity & Audit` | Chronological human/agent/system events, gate status and audit references | Inspect event or export where permitted |

Limit overview to process information; no duplicated financial KPI dashboard or broad always-open agent-run log.

### 2.4 Completed Project Space

Default tab is **Audit & Outcomes**, not Overview. Other tabs become archived read-only versions of Work & People and Artifacts & Evidence.

- **Final outcome**: official published artifact reference, exact version/hash, status, effective timestamp, approval chain.
- **Timeline**: project creation → source binding/data readiness → agent preparation → human task submissions → gate decisions → post-gate reviews → financial publication → downstream handover → completion.
- **Decision diff**: proposal vs revision vs approved version, including who sent it back and rationale.
- **Execution provenance**: agent ID/version/prompt hash/model/tool policy/input hashes, tool result/evidence links. No sensitive raw prompt payload in audit logs.
- **Failures and overrides**: blocked gates, accepted business advisories, non-overridable hard failures, retries and rework loops.
- **Exports**: policy-gated immutable manifest, redaction and export event; internal ledger and evidence remain authoritative.
- **Links**: the precise dashboards/widgets and downstream budget processes that consumed the published artifact. If no actual consumer events exist, show `No downstream usage recorded`.
- **Lifecycle**: completed Project Space must be read-only except independent follow-up/authorized reopen actions producing new events and version references; no silent historical edits.

---

## 3. Detailed five-screen creation storyboard

### P4-01: Projects — start

**Persona:** Head of FP&A or FP&A Analyst with `fpa:workspace:create`, within valid tenant/FP&A scope.  
**Entry:** `/projects` → `Create Project`.

- Display available published W01–W07 templates that caller can start, their business outcome, stage count and gated nature.
- Display **Create Annual Budget FY2027** for Qarnet when tenant, template, roles and cutoff permit it.
- Do not offer unpublished templates or unauthorized processes as actionable.
- Choosing W01 opens **one** canonical Wizard; never an additional nested FP&A wizard.
- Use `fpa_workspace` creation service behind an adapter initially; no double creation via generic `/projects` + `/processes` plus FP&A again.
- Distinguish `Not authorized`, `Not configured`, `Missing eligible roles` and `Data not ready`.

**Acceptance:** selecting the template must not write to the database or trigger agent work.

### P4-02: Wizard Step 1 — Type, goal & naming

Fields:

| Field | Type | Validation |
|---|---|---|
| Process template | immutable published version | Explicit W01 identifier and version/hash shown |
| Project name | text | Required 3–120 chars, unique where policy demands; default `Annual Budget FY2027` |
| Business goal | text | Optional concise objective; content classified as user-supplied, not verified evidence |
| Fiscal year | year | FY2027 for first use case |
| Priority | enum | Valid priority set |
| Project creator | server identity | Never client spoofable |
| Project lead | selected eligible human | **NEW:** tenant membership, proper role and scope; default Head of FP&A where available. The current FP&A create service assigns the creator, so support for a distinct lead requires backend changes. |

Show: six-stage W01 line, deliverable = immutable approved **budget** after G6; clarify stage 1 target approval is only an intermediate output.

**Failure:** draft on changed template → require re-planning, not silent version drift.

### P4-03: Wizard Step 2 — Scope & period

Fields:

- Organisation resolved server-side (`qarnet_energy_group` for demo); never trust a client-supplied tenant identity.
- Group / legal entities / BU / relevant cost center scope, filtered to caller permissions.
- Fiscal period start and end, FY2027 planning horizon.
- Last closed actuals cutoff (documented fixture: 2026-10); available closed periods only.
- Currency and units from tenant Finance data contract, not free text.
- Optional reference artifact version(s), with server-side visibility checks.
- Current data readiness: source, required entity, latest validation, freshness, data product version, status, blocker reason.

**Critical improvement:** wizard readiness is NOT established by at least one row per entity. Require a separate readiness-contract check for the required reporting grain, closed-period coverage, data quality and certified status when available. During Step 4, add the interface and honest statuses; detailed baseline logic lives in Step 5. **Differentiate project creation readiness from financial approval readiness:** valid roles, tenant, scope, a closed cutoff and minimally available required source entities are prerequisites to starting the current W01 runtime; missing formal certification may allow a clearly marked `Data review required` project under an explicitly configured non-production/policy path, but must block baseline sign-off and target approval until Step 5 controls pass. In production do not silently downgrade an existing W01 hard control.

Possible statuses: `VERIFIED_READY`, `PARTIAL`, `MISSING`, `STALE`, `NOT_VERIFIED`, `BLOCKED`.

- `NOT_VERIFIED` is not displayed as `READY`.
- A data waiver must be authorized, explicit and audited, and must not bypass hard controls or create fabricated data. A missing certification alone is not proof that all source records are missing: show `NOT_VERIFIED` separately from `MISSING`, and define whether this blocks *project initiation* or only *financial processing*. The status decision must be a server-side policy rather than an LLM judgment.
- Prevent cross-entity scope leaks: a business-unit-only grant may not authorize the entire multi-entity project.
- Any changes to entity scope invalidate all people/agent suggestions and financial readiness previews.

### P4-04: Wizard Step 3 — People, responsibilities & AI plan

**Primary layout**: left = six W01 stages with collapsible steps and human owner; right = **AI Plan Assistant** suggestion summary and detected conflicts. Do not show an interactive graph by default.

Human roles in first use case:

| Role | Responsibilities | Constraints |
|---|---|---|
| Head of FP&A | Project/business accountable; G1, G2, G4, G5; may approve/override business gates | Valid tenant/entity scope; SoD; hard controls always enforced |
| FP&A Analyst | Stage 1 scope prep, stage 2 submission coordination, stage 3 calculations, stage 4 challenge | May start project; cannot approve own protected gate by role spoofing |
| Financial Controller | Financial consistency and G3 | Separate financial signoff where template requires |
| Budget Owner | Downstream BU submissions/feasibility review | BU-scoped; **current W01 collect step is analyst-owned**, so individual owner tasks need a later, explicit process extension |
| Data Steward | Readiness exception task if required | Data-specific scope; no official target approval authority |
| FP&A Publisher | G6 publication verification | Must meet role/scope and applicable separation rules |

**System-owned assignment logic, reused from `workspaces.py::plan`:**

1. Enumerate tenant members currently holding required role.
2. Filter by exact project data scope, not a partial overlap.
3. Apply SoD exclusion for starter/submitters/deciders per template.
4. Consider BU ownership evidence and open workload as *tie-breakers*, never as authority grants.
5. Show candidate names, roles, scoped eligibility, open workload, why suggested, conflicts, verified-at.
6. Let the authorized creator select among **eligible** people and explicitly accept the plan.
7. Re-evaluate every role and FP&A data scope on creation and again at step activation.
8. If no eligible person: block, show missing role or scope, suggest an Admin action outside the wizard.

**AI planning suggestions (new integration from Step 3 Agent Registry):**

- Identify missing supporting tasks (e.g. confirm source readiness, obtain strategic targets, request BU assumptions, prepare evidence).
- Propose only `draft` tasks: title, purpose, role (not arbitrary individual), dependencies, expected evidence, deadline suggestion, source refs, risk level, agent capability.
- Rank by expected value and deduplicate against existing W01 steps and current tasks.
- AI may explain which capability can prepare the task; it may not replace a human approver or allocate a role without the eligibility resolver.
- The AI planner must be optional: if unavailable, existing deterministic wizard still works.
- Accepted extra tasks become actual Work items only on successful, authorized creation; preserve `suggested_by`, `accepted_by`, source refs and idempotency key.
- **Do not claim automatic AI task generation already exists:** the repo supports creation from `accepted_suggestions`, but the planner itself does not generate them in `plan`.

**Agent assignments:**

| Logical capability (Step 3) | Suggested time | Authority | Trigger |
|---|---|---|---|
| Sidekick Coordinator | On user request to plan or investigate | Read / propose | Optional, no silent business modifications |
| Financial Analyst | When controlled baseline available | Read / analyze / propose | Step 5 processing |
| Digital Diagnostics Analyst | When financial variance exists | Read / propose | Step 5 processing |
| Target Advisor | After eligible baseline package | Read / propose | Step 6 target processing |
| Decision Preparer | Once human decision item exists | Read / propose | Existing `AUTO_PREPARE` policy |
| Workflow Review Agent | After a gate decision | Read / verify / propose findings | Existing post-gate engine |
| Data Quality Assistant | On a validated data exception | Read / propose corrective action | Data Management/Work integration |

Capability deployment, tool versions and prompt hashes come from the Step 3 registry. The Project Wizard does not define or deploy new agent services.

### P4-05: Wizard Step 4 — Deadlines & dependency review

- Show a compact stage-level timeline first; expand individual steps as needed.
- Show sequential W01 dependencies, stages G1–G6, proposed due dates and chosen assignees.
- Existing service uses Monday–Friday and no holiday calendar; explicitly label **working days only; holidays not yet considered**.
- Display time zone (tenant-local) and convert to timezone-aware server timestamps; do not infer calendars from browser locale.
- Enforce `successor_due >= predecessor_due` for sequential W01; allow explicit authorized changes with reason.
- Show `target_end_at`, predicted completion according to stage durations, blockers, non-working-day notes.
- Do not present predictive completion dates as guaranteed. AI suggestions are advisory only.
- If team workload exceeds an advisory threshold, show warning not a silent reassignment.
- Step-level ownership remains planned; Work Runtime creates real human item/assignment when that step activates.

### P4-06: Wizard Step 5 — Review & create

Review manifest:

```yaml
project:
  name: Annual Budget FY2027
  tenant: qarnet_energy_group   # resolved from auth, server-side
  template_key: W01
  template_version_ref: <published version ref>
  scope: <authorized entity list>
  fiscal_year: 2027
  cutoff: 2026-10
  lead: <authorized human ref>
  planned_owners: <step-by-step eligible human refs>
  due_dates: <validated dates>
  readiness_refs: <quality / source refs>
  accepted_ai_task_proposals: <approved proposals or []>
  creation_idempotency_key: <client-generated UUID>
  request_hash: <server-calculated canonical payload hash>
```

**UI must explain before commit:** creates a Project, pins the process definition, creates or links an FP&A artifact, stores owner/due plans, and activates the first Work step. Does not approve targets or publish a budget.

On `Create`:

1. Re-read actor identity/tenant, membership, roles, scope and live FP&A permissions.
2. Re-read current published process version (explicit pin). If stale, return a conflict and re-plan.
3. Recompute eligible assignments and SoD against current state.
4. Check reference artifact availability, business period and the two distinct readiness policies (project-start prerequisites vs formal financial baseline/target certification).
5. Verify payload hash against idempotency key: same key + same payload = same project; same key + changed payload = `409 CONFLICT`.
6. Within **one database transaction**, create or link versioned financial artifact; create Work Project + Process + FP&A workspace compatibility reference; save accepted owner/agent plan, materialize only authorized accepted extra tasks; emit auditable events and outbox work.
7. Commit; then wake Work Runtime to activate the first human step and optional pre-work.
8. Redirect to canonical `/projects/{project_id}` Active Project Space.

Error states:

- `403 ACCESS_DENIED` invalid current role/scope.
- `409 TEMPLATE_CHANGED` published version changed since plan.
- `409 SCOPE_CHANGED` an assignee lost legal entity or BU scope.
- `409 IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY` replay collision.
- `422 DATA_NOT_READY` when required project-start data is unavailable or existing template hard prerequisites fail; `NOT_VERIFIED` formal financial certification must be surfaced and gated at later financial steps according to the policy.
- `422 INVALID_ASSIGNMENT` missing human, SoD violation or role mismatch.
- `503 PREP_UNAVAILABLE` AI advisor unavailable **must not** stop deterministic wizard unless the task policy explicitly requires pre-work as a control.

**Success response** includes canonical `project_id`, `process_id`, compatibility `workspace_id` and exact pinned template version; never two projects for one click/retry.

---

## 4. Exact W01 workflow preserved

| W01 stage | Human stage owner (template) | Gate & approver | Expected artifact |
|---|---|---|---|
| 1. Set scope & targets | FP&A Analyst | G1: Head of FP&A; hard cutoff check | Scope/targets confirmation; future detailed baseline + target package |
| 2. Collect submissions | FP&A Analyst | G2: Head of FP&A | Budget submissions and accepted exceptions |
| 3. Calculate & reconcile | FP&A Analyst | G3: Financial Controller | Calculated and reconciled budget |
| 4. Challenge & revise | FP&A Analyst | G4: Head of FP&A | Reviewed consolidated proposal |
| 5. Head approval | Gate only | G5: Head of FP&A; excludes submitters | Approved candidate pending publication verification |
| 6. Publish | Gate only | G6: FP&A Publisher | Immutable approved published budget |

**Read this carefully:** the current W01 form for stage 1 has only two boolean confirmations and one free-text assumptions field. It does not persist a structured baseline or an `ApprovedTargetSet` by itself. Those require explicit financial backend contracts in Steps 5 and 6; Step 4 supplies only project links and review prerequisites. No fake implemented claims.

**Later planned improvement (NOT executed in Step 4):** formalize Stage 1 sub-activities `Analyze → Define → Review` as tasks/artifacts and introduce actual BU owner input tasks. Current generic Work template validator explicitly refuses `PARALLEL_SPLIT`, `JOIN`, `SUBPROCESS`, `WAIT_EVENT`, `PUBLISH`; do not write unsupported YAML and label it live.

---

## 5. Product UX specifics, states and interactions

### 5.1 Projects list

- Status pills: Draft planning *(if persisted)*, Active, Awaiting Human, Awaiting Agent Prep, Blocked, In Review, Completed, Cancelled. **Do not conflate work item `readiness` with process status**.
- Process stage bar as compact visual reference, not full business KPI dashboard.
- Search by project name and template; sort by next due date/recent activity.
- Hide restricted projects entirely (404 on direct access), even if their names are known.

### 5.2 Work & People tab

Use a role-first matrix with the following columns: Stage/Task, Human Accountable, AI Preparing, Due, State, Latest Evidence, Action.

- Every human task has exactly one accountable owner or a role queue; agency doesn't substitute for accountability.
- Task assignments record former owner, incoming owner, reason, actor, event and timestamp.
- Clicking an active task opens existing Task Cockpit as an overlay; no duplicate project-embedded decision form.
- AI work state is a compact status, with detailed run in drawer when clicked.
- Assign/reassign requires server validation. Role admins do not implicitly gain decision authority.
- The Head of FP&A may cover business gates with explicit policy and audit, not an unauthorized cross-tenant or SoD override.

### 5.3 Artifacts & Evidence tab

- Show only references: `financial_baseline`, `target_package`, `budget_plan`, `scenario_run`, `forecast_release`, `review_manifest`, `document_version`, `data_product_version` as applicable.
- Every link exposes status (draft/submitted/approved/published), owner, version, source freshness and applicable permissions.
- Unavailable or not-yet-created artifacts render a labeled empty state, never fabricated summary.
- Deep-link to the appropriate Widget Registry placement with pinned scope and artifact refs.
- Baseline/Target screens themselves are specified separately; no duplicate UI/data calculations now.

### 5.4 Audit timeline

- Default grouping: Business decisions and major events; toggles for all events, agent runs, technical data references.
- Each event: date/time, actor type (human/agent/system), real actor identity, action, affected artifact, before/after status, linked evidence and correlation ID.
- Trace `work_event` chain and supporting decision manifests; show validation state (verified/failed/unavailable), not a blanket green check.
- Use server-side pagination/keyset and source ACL at every read.
- Restrict audit export by `audit:export` and data classification. Show `Export requested/created` in audit.

### 5.5 No financial KPI crowding

Do not display Revenue/EBITDA/OPEX mini-dashboard in Projects. Instead show one concise `Analyze Performance` link if valid. Decision Cockpit may embed 1–2 relevant governed widgets, but the Project Space is not their owner.

---

## 6. API contracts and changes

### 6.1 Existing endpoints — retain during migration

```text
GET    /projects
POST   /projects
GET    /projects/{project_id}
GET    /processes/startable
POST   /processes
GET    /processes/{process_id}
GET    /work/items?project_id=...
GET    /work/items/{item_id}/context
POST   /work/items/{item_id}/prepare
GET    /work/items/{item_id}/decision-package
GET    /work/items/{item_id}/audit
POST   /fpa/workspaces/plan
POST   /fpa/workspaces
GET    /fpa/workspaces/{ws_id}
```

These are backend router paths, typically proxied under `/api`; preserve the frontend gateway's existing routing convention. This is not a claim that all endpoints have schema-typed responses yet.

### 6.2 Proposed canonical facade endpoints (new)

| Endpoint | Request | Response / purpose |
|---|---|---|
| `GET /projects/templates?business_domain=fpa` | Current server identity | Available published templates, start eligibility |
| `POST /projects/plan` | Template, goal, scope, dates, explicit planned owners | Read-only plan, candidates, warnings, readiness, hash |
| `POST /projects/create-from-template` | Frozen plan, accepted optional AI drafts, idempotency key | Project/process/workspace refs; atomic adapter |
| `GET /projects/{id}/space` | Authenticated project ID | Overview and tab permissions, stage status, references |
| `GET /projects/{id}/people` | Project ID | Human owner plan, current assignment, delegated/agent work |
| `GET /projects/{id}/artifacts` | Project ID | Authorized versioned artifacts and evidence links |
| `GET /projects/{id}/timeline?cursor=...` | Filters, page size | Unified, paginated audit events with provenance |
| `GET /projects/{id}/audit-dossier` | Auth + export policy | Redaction-aware signed/hashed dossier reference |
| `POST /projects/{id}/archive` | Expected version, reason, idempotency key | Closed state only when process and artifact conditions pass |
| `POST /projects/{id}/reopen-request` | Reason and target reference | New audited request; no mutation of old events |
| `POST /projects/plan/ai-suggest` | Frozen read-only planning context | Non-binding proposed extra tasks with source refs |

**Do not implement duplicate orchestration in these handlers.** A facade should call `fpa.workspaces` for compatibility until the future process-agnostic project composition layer replaces it. No endpoint may accept client-supplied `tenant_id` as authority.

### 6.3 Plan response proposal

```json
{
  "template": {"id": "fpa_w01_annual_budget", "version_ref": "ptv-...", "hash": "sha256..."},
  "project": {"name": "Annual Budget FY2027", "fiscal_year": 2027, "scope": ["entity-ref"]},
  "actuals_cutoff": "2026-10",
  "readiness": [{"data_need": "pl_actual", "state": "NOT_VERIFIED", "reason": "Runtime data product check required"}],
  "stages": [{"id": "scope", "role": "fpa_analyst", "eligible_humans": [], "suggested_owner": null,
    "suggestion_basis": [], "warnings": []}],
  "agent_suggestions": [],
  "blocking_errors": [],
  "advisory_warnings": [],
  "plan_hash": "sha256...",
  "ready_to_create": false
}
```

*Example response shape only; placeholder IDs and statuses are not actual Qarnet runtime values.*

### 6.4 API invariants

- Mutations use `expected_version` or `If-Match` plus idempotency key where relevant.
- All authoritative identity/scope/permissions resolved on server, not from the request body.
- `process_template_version_id` pinned at creation; no automatic swap of a running process.
- Atomic transaction for project/process/workspace/artifact refs; outbox after commit.
- Cross-tenant IDs return 404 (not error body with foreign project metadata).
- Auditable state transitions with correlation ID and stable actor origin.
- Dates stored timezone-aware; explicit display in tenant timezone.
- Bounded pagination and size for event history and plan responses.
- Internal API docs distinguish a `proposal` (agent) from `valid action` (server policy).

---

## 7. Proposed database extensions — only if needed

**Reuse** `work_project`, `process_instance`, `process_template_version`, `process_step_instance`, `work_item`, `work_assignment`, `agent_work_run`, `work_event`, `decision_record`, `decision_evidence_manifest`, `work_outbox`, `fpa_workspace`, `fpa_plan`.

New tables should be introduced only for missing behavior:

| Optional table | Purpose | Key constraints |
|---|---|---|
| `project_plan_revision` | Immutable snapshot of wizard plans and their validation outcomes | `tenant_id, project_id, rev`, hash; append-only |
| `project_assignment_intent` | Immutable pre-start owner/deadline plan where `process_instance.setup._plan` is insufficient | `tenant_id, process_id, step_key, revision`; planned vs activated distinct |
| `project_ai_suggestion` | Proposed extra tasks, evidence and acceptance decision | `tenant_id, plan_hash, proposal_id`; status draft/accepted/rejected |
| `project_artifact_link` | Generic project→artifact refs with type, version and ACL scope | Unique identity/version + tenant; no copied figures |
| `project_lifecycle_event` **not preferred** | Only if `work_event` cannot express closure/reopen semantics | Prefer existing append-only Work ledger |
| `project_audit_export` | Export manifest refs, redaction policy and export receipt | Immutable reference + auditor access |

No new generalized event sourcing database or second process state store in this step. Migrations need reversible, tenant-safe DDL and a read-only backfill dry-run before writing.

### State model

- Process: existing `running`, `suspended`, `completed` per Work Runtime; preserve precise runtime semantics.
- Project: `active`, `completed`, `cancelled` (proposed formal transitions), computed readiness statuses separately.
- Task: existing Work item states; pre-work `queued`, `preparing`, `ready`, failed/unavailable as applicable.
- Artifact: actual finance artifact status; do **not** infer approved from process completed.

**Closure policy proposal:** project closes only when every required process is terminal, mandatory artifacts exist with correct versions, required post-gate reviews are resolved, and an auditable outcome manifest is attached. A project containing a suspended process remains open/blocked, not `Completed`.

---

## 8. Authorization, privacy, SoD and AI roles

### 8.1 Minimal persona view

| Persona | Scope/rights in Step 4 | Can't do |
|---|---|---|
| Head of FP&A | Create project, see FP&A project scope, assign within policy, review/approve/override business gates | Circumvent hard controls, tenant boundaries, SoD |
| FP&A Analyst | Start W01 if granted, prepare work and select eligible owners | Formally approve a protected Head gate without Head grant |
| Financial Controller | G3 financial reviewer; inspect relevant finance evidence | Approve non-assigned business gate absent Head authority |
| Budget Owner | Own BU-scoped work, comment/submit within delegated scope | Access unrelated BU/HR restricted data |
| Data Steward | Work on data exceptions and readiness | Modify approved financial target/budget as side effect |
| Platform Admin | Configure users/roles/templates and inspect operational health | Automatically approve business decisions merely by being Admin |
| AI Agents | Read and propose within delegated owner's current data ACL and tool policy | Create self-authorized human approval, mutate financial actuals |

### 8.2 Head of FP&A authority

Server checks existing grants: `fpa:gate:approve:any`, `fpa:gate:override:business`, `fpa:gate:reopen:any`, `fpa:release:authorize`. Every override records the specific finding, rationale, actor, artifact version and review outcome; cannot override a hard gate control or valid SoD.

### 8.3 Mandatory tenant/role/data-scope recomputation

- Candidate generation: exact entity/BU scope and requested grain.
- Creation: recompute after any concurrent role/scope changes.
- Step activation: recompute; don't use stale wizard suggestion as automatic grant.
- Evidence read: per user/agent delegated human, rechecked at access time.
- Export: role + data scope + classification checked on every file.
- Agent planning receives only candidate names/scopes needed for legitimate workflow, not full HR details or protected personal data.

### 8.4 AI pre-work assignment distinction

`work_assignment.actor_type` may contain humans/agents, but `work_item.human_owner_id` remains the accountable human. A proposed `agent_responsible_for_prework` field identifies a capability/profile, not a human approver. Use existing `agent_work_run` for execution and `work_event` for provenance.

---

## 9. Process designer and Admin responsibilities

### 9.1 Admin → Project & Work Management

| View | Required details | Actions |
|---|---|---|
| Template Catalog | W01–W07 templates, versions, publication state, process graph, startable roles | Preview, simulate, publish version |
| Assignment Policies | Role pools, data scopes, exclusion rules, BU ownership, load warnings | Grant/revoke roles via admin rules, test eligibility |
| Project Monitor | Active/blocked/completed counts, unresolved work items, unavailable reviewers | Investigate, authorized reassign/escalation |
| Agent Work | Agent capability, mode, work queues, failed pre-work, runs, prompt/tool versions | Retry per policy, inspect evidence, disable capability |
| Audit & Exports | Ledger validity, version manifests, exported dossiers, authorization failures | Export if authorized, inspect incident, no record deletion |
| Data Readiness link | Dagster asset run refs, data product readiness and issues | Open Data Operations; do not execute pipeline directly in Work Admin |

### 9.2 Process visualization decision

- Stage line: reuse `frontend/components/work/Stages.tsx`, 6 stages and G1–G6. No need for a heavy workflow-canvas editor in Step 4.
- Optional read-only process graph: use existing `@xyflow/react` when stage dependencies become sufficiently complex.
- Process **editing** remains in existing `frontend/components/work/admin/ProcessStudio.tsx` and server-validated published templates, not a new BPMN runtime.
- All current unsupported Work step types remain unsupported; visualizing a graph does not implement its execution semantics.

---

## 10. External open-source reuse and license due diligence

**Research date:** 12 November 2026. License based on the public repository LICENSE or official vendor site; transitive package and pinned release audit required before shipping. A library's license does not imply its paid templates/examples are redistributable.

| Repository | Verified license | Technical use | Repo dependency? | Decision |
|---|---|---|---|---|
| https://github.com/rjsf-team/react-jsonschema-form | Apache-2.0 | Guided scope forms and typed schema validation UI | **ALREADY** `@rjsf/core` | **REUSE**; keep server validations and required notices |
| https://github.com/clauderic/dnd-kit | MIT | Reordering optional task proposals and list items, keyboard accessible | **ALREADY** `@dnd-kit/core`, sortable | **REUSE** selectively; no drag-to-approve |
| https://github.com/xyflow/xyflow | MIT | Optional read-only stage dependency flow | **ALREADY** `@xyflow/react` | **REUSE** only if needed; keep visible attribution by default |
| https://github.com/bigcalendar/react-big-calendar | MIT | Later workload calendar if needed | No | **DEFER**; current stage list and due dates sufficient |
| https://github.com/temporalio/sdk-python | MIT | Durable long-running Work orchestration POC | No | **DEFER** pending Work scale/ADR decision; not Dagster replacement |
| https://github.com/bpmn-io/bpmn-js | Custom bpmn.io license, watermark must remain visible | BPMN diagram UI | No | **NOT FOR STEP 4**; not drop-in MIT; no current BPMN requirement |
| https://github.com/dagster-io/dagster | Apache-2.0 | Technical data assets and quality runs | Design dependency from Step 1 | **KEEP DATA PLANE ONLY**; project workflow stays Work |

**License obligations:** MIT copyright/license notices; Apache-2.0 license and applicable NOTICE/change notices; bpmn.io visibly retained watermark if ever selected; no copied paid Pro examples; record exact package versions, source commit and dependency SBOM at adoption. No copying of external source was performed as part of writing this specification.

### Why we should not install a new project-management suite

The repository already has a Work runtime, wizard, rjsf, process graph rendering components, assignment history, event ledger and audit. Replacing them with a generic task board would discard tenant/scope controls and break existing gate semantics. Reuse building blocks, not a second authoritative backend.

---

## 11. Legacy Budgeting & FP&A deprecation plan

**Product intention:** the **old FP&A module screens are deprecated**; the finance capabilities and persisted records are not indiscriminately deleted.

| Legacy surface | Replacement | Cutover rule |
|---|---|---|
| `frontend/components/fpa/Wizard.tsx` | Canonical Project Wizard | Functional parity of scope, role suggestions, atomic creation, retries verified |
| `frontend/components/fpa/WorkspacePanel.tsx` | Project Space stage/history and Task Cockpit | Every gate/review/override action reachable with same authority and audit |
| `/dashboards/planning?tab=...` links embedded in WorkspacePanel | Widget-first analytics routes with artifact context | All deep links and permission checks tested; no broken redirects |
| FP&A-only project cards/navigation branches in `Projects.tsx` | Generic Project list + Project Space | Existing project IDs and pending W01–W07 workflows still open correctly |
| Existing FP&A planning screens | Widget Library / new analytical views (later step) | **Not deleted in Step 4**; replace in future dashboard step with signed-off parity |
| `/fpa/workspaces/*` | Compatibility adapter behind project facade | Retire only after all live Work/FPA dependencies migrated |
| `module_id=budgeting_fpa` in pinned processes | Stable legacy alias or later explicit module migration | **Must retain** for historical templates, gate policy, audit and provider registry |
| `fpa_plan`, `fpa_workspace`, `fpa_*` data | Preserved system of record or explicit migrations | Zero loss, hashes and references verified |

### Flags and deployment sequence

1. Implement read-only new Project Space against current canonical data.
2. Implement unified planning facade while legacy wizard remains functional behind a flag.
3. Test identity/permission/role/scope parity and atomic create before toggling new wizard.
4. Route new creates to unified wizard for a test tenant; existing in-flight instances use pinned templates and remain unaffected.
5. Verify audit and artifact parity; migrate deep links/entry points; keep compatibility endpoints.
6. Mark legacy screens hidden/deprecated; remove frontend components in a **separate, post-cutover cleanup PR** after positive evidence. Do not delete database source of truth.
7. Have rollback switch for UI and read paths. A rollback must never erase created projects or decisions.

**No direct mass deletion** of `modules/budgeting_fpa/`, `auto_ontology/server/fpa/`, Work tables, process definitions, services or seed fixtures. Business implementation remains until a formally specified alternative preserves behavior.

---

## 12. Testing and acceptance criteria

### 12.1 Proposed server & integration tests (to write/run)

| ID | Test | Required outcome |
|---|---|---|
| P4-T01 | Template catalog per tenant | Only enabled published templates appear |
| P4-T02 | Unauthorized creator | 403, no writes |
| P4-T03 | Missing FP&A data scope | Block, no leak |
| P4-T04 | BU grant vs multi-entity project | Reject unrelated entities, never partial-overlap authorization |
| P4-T05 | Closed cutoff check | Open-month cutoff rejected |
| P4-T06 | Empty row-count readiness | Not ready; not a false verified state |
| P4-T07 | Rows exist, bad reconciliation | Formal financial approval `BLOCKED` or `NOT_VERIFIED`, not certified READY; project creation handled per explicit start policy |
| P4-T08 | No authorized role holder | Explicit blocker; no hidden auto-assignment |
| P4-T09 | Workload tie-break | Suggests among authorized eligible users only |
| P4-T10 | SoD excludes submitter | Invalid owner excluded or replaced by queue per policy |
| P4-T11 | Role revoked after plan | Revalidation blocks create or step activation |
| P4-T12 | Scope revoked after plan | Revalidation blocks owner assignment |
| P4-T13 | AI planner unavailable | Deterministic wizard works; AI warning shown |
| P4-T14 | Malicious AI proposal | Unknown role, protected action or fabricated data rejected |
| P4-T15 | Agent proposes project task | No Work item until human acceptance and create commit |
| P4-T16 | Double-click create | One project/process/workspace |
| P4-T17 | Idempotency same payload | Replay returns same references |
| P4-T18 | Same key, different payload | 409, no silent replay |
| P4-T19 | Create transaction failure | Zero partial project/process/artifact rows |
| P4-T20 | Template changed after plan | Re-plan required; pinned version immutable |
| P4-T21 | Calendar weekdays | Correct weekday arithmetic; holidays explicitly unhandled |
| P4-T22 | Deadline inversions | Hard blocker or validated adjustment |
| P4-T23 | Agent pre-work starts | Accountable human owner remains unchanged |
| P4-T24 | Wrong role attempts approval | Blocked by Work permission gate |
| P4-T25 | Head of FP&A override | Business override reason and ledger; hard controls fail closed |
| P4-T26 | Disabled Work LLM provider | Step/task remains visible; no fabricated success |
| P4-T27 | Cross-tenant project fetch | 404 without data leakage |
| P4-T28 | Closed project default route | Audit & Outcomes shown; no mutating controls |
| P4-T29 | Project event pagination | Ordered, complete, access-controlled timeline |
| P4-T30 | Ledger integrity | Hash chain verifies, corrupted chain is surfaced |
| P4-T31 | Artifact relation | Correct version/hash, no duplicated finance facts |
| P4-T32 | Audit export permissions | Authorized export redacted; unauthorized denied and logged |
| P4-T33 | Work event reconciliation | Human, agent, system events distinguishable |
| P4-T34 | Closure with suspended process | Closure rejected, project stays active/blocked |
| P4-T35 | Completed W01 vs published budget | No false completion when required G6 release missing |
| P4-T36 | Old project deep link | Redirects or renders with exact same references |
| P4-T37 | Old active W01 instance | Continues under pinned legacy template with same gate rules |
| P4-T38 | Old UI deprecation flag off/on | No regressions or duplicate routes |
| P4-T39 | Admin role self-grant | Forbidden |
| P4-T40 | Project page at 375px | Accessible with no horizontal overflow, keyboard/focus valid |
| P4-T41 | Creator differs from project lead | Selected lead is validated and persisted; current creator-as-owner default is not silently presented as independent selection |
| P4-T42 | Source records exist, certification pending | Project-start policy is explicit; financial sign-off remains blocked until verified |

### 12.2 Release proof required

- Unit tests for deterministic eligibility and Work Runtime still pass.
- Integration tests against disposable PostgreSQL, including one Qarnet and one Cedarline project, with real tenant roles and scope cases.
- Browser test for five wizard steps and active/closed Project Spaces.
- End-to-end dry-run W01 creation → first human work item → pre-work → a valid G1 approval/rework in a sandbox, without inventing target calculations.
- Ledger and artifact reference integrity verified.
- Feature parity matrix from legacy FP&A wizard to canonical wizard complete.
- Screenshots at desktop and mobile widths; popup focus return and keyboard access tested.
- Regression: generic non-FP&A Work templates and Tasks continue to work.
- External dependencies: lockfile, version, license, transitive notices, SBOM entry.

**Never mark these tests PASS based solely on existence of tests in the repository.** Capture command, environment, commit and output when executed.

---

## 13. Implementation tasks, deliverables and ownership

| Slice | Priority | Concrete changes | Owner |
|---|---|---|---|
| P4-A Audit & contracts | P0 | Baseline existing routes/DB, scope bug reproduction, validated API schemas, compatibility matrix | Backend + security |
| P4-B Canonical planning facade | P0 | Read-only plan → create adapter, pinned version, readiness statuses, idempotency payload-hash handling | Backend |
| P4-C Identity and assignment | P0 | Entity-granular access, role/SoD checks at plan/create/activation, assignment audit | Backend + security |
| P4-D Unified Wizard | P0 | Five-step UI, RJSF reuse, draft optional AI suggestions, conflicts/deadlines, review and create | Frontend |
| P4-E Active Project Space | P0 | Overview, Work & People, Artifacts & Evidence, Activity & Audit; Task Cockpit deep links | Frontend + backend |
| P4-F Closed Audit & Outcomes | P0 | Project lifecycle, read-only historical views, timeline, ledger/manifest linkage and policy export | Backend + frontend |
| P4-G Agent planning adapter | P1 | Step 3 Agent Registry draft task suggestions, evidence, dedup, explicit acceptance | AI + backend |
| P4-H Cutover | P0 | Flags, redirect/deprecate old wizard and WorkspacePanel, maintain legacy active instances | Full stack |
| P4-I Tests | P0 | 42 cases, real DB integration, Playwright, security regressions | QA/security |

The first development PR should fix P4-C scope validation before opening a unified multi-entity project wizard to customers. AI planning is not a blocker for the deterministic P0 path. The new project lead-selection contract must be implemented and tested rather than implied by existing project creation.

---

## 14. Critical review — findings, severity, action

### R4-01 — CRITICAL: multi-entity role scope allows partial overlap

**Evidence:** `workspaces.py::_covers` returns true for any overlap with a BU's legal entity in the requested scope, though the project might contain multiple entities. `runtime.resolve_assignee` revalidates Work-role membership but does not itself recheck the person's current FP&A data scope.  
**Risk:** a BU-scoped user could be suggested/assigned work with a broader project scope, and a previously authorized owner could lose data scope before executing.  
**Required:** exact per-step data scope, explicit `allowed_entities`, scope revalidation at *plan + create + step activation + evidence access*. For BU tasks, scope is BU-limited even if parent project covers Group. Add T04 and T12.  
**Status:** OPEN; blocks broad customer release.

### R4-02 — HIGH: data readiness currently tests only non-empty entities

**Evidence:** `_readiness` marks required entity present when `len(data.read())>0`.  
**Risk:** a project can be created with stale, partial, unreconciled data and give a false sense of correctness.  
**Required:** readiness interface and honest `NOT_VERIFIED` statuses now; full financial coverage and certification checks in Step 5. No green READY until proofs exist.  
**Status:** OPEN; hard readiness claims blocked.

### R4-03 — HIGH: W01 stage-1 scope form lacks structured targets

**Evidence:** `w01-scope.schema.json` only has two confirmation booleans, a definitions textarea and note.  
**Risk:** Head G1 could approve a checkbox without reviewing the full proposed financial target set.  
**Required:** Steps 5 and 6 define versioned baseline/target artifacts and gate G1 version binding. Step 4 only creates links and work.  
**Status:** DESIGN DEFERRED TO STEP 5/6, with explicit dependency.

### R4-04 — HIGH: legacy FP&A wizard and generic Work wizard overlap

**Evidence:** `Wizard.tsx`, `NewWorkflowWizard.tsx`, and `Projects.tsx` include special `budgeting_fpa` handling.  
**Risk:** double project creation, inconsistent paths and abandonment of old deep links.  
**Required:** canonical UI with compatibility facade, one transactional create call, route map, rollback.  
**Status:** OPEN.

### R4-05 — HIGH: same idempotency key with mutated payload

**Evidence:** `workspaces.py::create` returns the existing `fpa_workspace` for a repeated key without verifying the body is unchanged.  
**Risk:** a changed project plan may appear successfully created although original parameters were used.  
**Required:** hash and compare a canonical, authorization-scrubbed creation payload; 409 on collision.  
**Status:** OPEN.

### R4-06 — HIGH: project `completed` != complete financial artifact

**Evidence:** `work_project` has an `active` default; runtime completes a `process_instance`, not necessarily project archive or final artifact verification.  
**Risk:** archived screen could incorrectly label an unfinished budget approved.  
**Required:** explicit close policy with all required process terminal states, gate resolution and published artifact refs.  
**Status:** OPEN.

### R4-07 — MEDIUM: holiday and timezone scheduling missing

**Evidence:** `_business_days` excludes only Saturday/Sunday and wizard's own note says no holiday calendar; runtime stores timezone-aware due timestamps while planned dates may be converted from date-only strings.  
**Required:** show calendar limitation, convert dates explicitly, support regional calendar as a later upgrade.  
**Status:** DOCUMENTED LIMITATION.

### R4-08 — MEDIUM: AI-added task generation not yet implemented

**Evidence:** `create` accepts `accepted_suggestions`, but `plan` generates only deterministic role/owner recommendations.  
**Required:** optional `plan/ai-suggest` in a P1 slice with accepted-proposal log, dedup and policy checks. Never make AI preparer a mandatory create dependency.  
**Status:** PARTIAL.

### R4-09 — HIGH: agent prompt, evidence and person permission context can drift

**Evidence:** Work prework collects data on behalf of human owner, Step 3 found multiple prompt execution paths.  
**Required:** pin agent profile/prompt hashes and source refs; revalidate owner/tenant at execution time; do not reuse stale prework after scope/role changes.  
**Status:** CROSS-STEP 3 DEPENDENCY.

### R4-10 — MEDIUM: process engine lacks parallel business-owner execution

**Evidence:** `templates.LATER` includes parallel split/join and subprocess. Current W01 `collect` is analyst-owned.  
**Required:** Do not claim automatic parallel BU submission orchestration now; plan a specific later Work runtime or subprocess design, with Temporal POC only if justified.  
**Status:** KNOWN LIMITATION, relevant before broader budget submission roll-out.

### R4-11 — MEDIUM: visual workflow tooling can add cost but not capability

**Evidence:** React Flow, RJSF, dnd-kit are already installed; bpmn-js license imposes visible watermark; current Work runtime rejects unsupported step types.  
**Required:** reuse existing UI components and stage line; skip BPMN editor in Step 4.  
**Status:** DECISION MADE.

### R4-12 — MEDIUM: old completed projects may lack a full unified timeline

**Evidence:** Work events and decisions exist, but project-wide audited closure and data/ontology consumption links are not shown as a complete existing implementation.  
**Required:** display only verifiable events and distinguish absent records; no AI-invented timeline entries.  
**Status:** OPEN.

### R4-13 — HIGH: deprecating old screens before analytic links exist

**Evidence:** `WorkspacePanel.tsx` contains hardcoded old planning routes, and financial review actions remain coupled to FP&A surfaces.  
**Required:** preserve compatibility and working links until Widget Library and new analytics are implemented; migrate read-only Project Space first.  
**Status:** CUTOVER GATE REQUIRED.

### R4-14 — HIGH: independently selected project lead is not yet supported by FP&A create

**Evidence:** `workspaces.py::create` writes `work_project.owner_id = s.user_id`, i.e. the creator, regardless of a separate selected lead.  
**Risk:** a wizard that offers a distinct project lead without backend implementation lies to users and corrupts responsibility/accountability.  
**Required:** either implement explicit, authorized lead selection with scope/role validation and persistent responsibility or omit the picker until the API supports it. Record creator and lead separately.  
**Status:** OPEN; test P4-T41.

### R4-15 — HIGH: financial certification vs project-initiation readiness conflation

**Evidence:** `workspaces.py::_readiness` uses non-empty checks; no proven certified baseline.  
**Risk:** treating every `NOT_VERIFIED` result as an irreversible create blocker prevents legitimate data-preparation projects; treating it as `READY` lets financial gates rely on unverified data.  
**Required:** separate start-policy and certification gates, preserve existing W01 requirements, and disallow baseline/target approval until independently verified.  
**Status:** OPEN; test P4-T42.

### R4-16 — HIGH: implementation evidence is absent from this design-only pass

**Evidence:** repository content inspected at `fd39c07`; no live PostgreSQL, frontend Playwright or pytest execution in this task.  
**Required:** run tests in the target deployment and capture actual results before describing Step 4 as implemented.  
**Status:** NOT VERIFIED.

---

## 15. Independent readiness verdict

| Dimension | Verdict | Reason |
|---|---|---|
| Product separation: dashboards vs Projects | **PASS — design** | No Mission Control, clear ownership |
| Fit with existing Work runtime | **PASS WITH CONDITIONS** | Explicitly preserves pinned templates and gates |
| Enterprise data scope | **BLOCKED** | Partial-overlap authorization finding R4-01 |
| Financial readiness/target binding | **BLOCKED / NEXT STEPS** | Start-readiness must be separated from formal certification; nonempty rows and checkbox not enough |
| Wizard migration | **PASS WITH CUTOVER GATE** | Reuse and route compatibility defined |
| AI authority | **PASS — design** | No automated human approval, optional drafts |
| Audit-first completed projects | **PASS — design** | Implementation still required |
| License suitability | **PASS WITH PACKAGE AUDIT** | Prefer already installed MIT/Apache packages |
| Production rollout readiness | **NOT YET** | Tests, DB, scope and cutover proof required |

### Mandatory go/no-go before proceeding to production

- [ ] Scope defect fixed and both unit and role/SoD negative tests green.
- [ ] Project lead and creator ownership semantics either correctly separated or UI selection deferred.
- [ ] Project-start readiness and official financial certification are separately gated and tested.
- [ ] Existing W01–W07 and non-FP&A processes still start and execute.
- [ ] One-create/one-process atomicity and idempotency collision tests pass.
- [ ] Old running projects retain correct versioned gate behavior.
- [ ] Project audit reproduces actual events, with no fabricated data or false Completed state.
- [ ] No legacy UI route removed until destination/redirect and widget navigation verified.
- [ ] Licensing pinned in lockfile and software-bill-of-materials with notices.
- [ ] Runtime integration/browser test evidence saved against specific commit.

**Final judgement:** This specification is appropriate for development in small, testable pull requests; it is **not** a claim that all capabilities are currently operational. The most urgent change before any public cutover is strict authorization for per-entity/per-step assignment and downstream evidence.

---

## 16. Next deliverable (not included here)

**Step 05 — Financial Baseline Processing** will specify exact data contracts/lineage for Qarnet FY2025–FY2026, actuals through 2026-10, P&L/BS/CF and operational driver reconciliation, comparisons vs approved budget, handling missing official forecast, financial calculation methods, AI diagnostics, evidence snapshots, baseline review, APIs, widget integration and tests. **Step 06 — Target Processing** will then specify target proposals, drivers, scenario computation, constraints, allocation, approval G1 binding, versioning and downstream submission handover. These are intentionally kept separate from Step 04.

