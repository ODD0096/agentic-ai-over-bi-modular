# Frontier Finance — Budgeting & FP&A Workspaces: Visual & Functional Blueprint V3.1

**Product decision:** Adopt the four user-provided workspace screenshots (21 Nov 2026) as the **visual/interaction reference** for the Budgeting & FP&A module.  
**Status:** SCREENSHOT-GROUNDED PRODUCT BLUEPRINT + REPOSITORY CODE REVIEW. This document does **not** claim the full financial screens, integrations, gates or Company Brain writeback have passed e2e tests.  
**Master architecture:** [Company Brain as Business Truth](../architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) · [Chief of Staff Harness V3](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) · [Eval Plan](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

### Agent Harness V3.1 implementation handoff

The **nine photographed Workspaces are the UI and Work execution owners**, not nine chat agents. The [planned Harness V3.1 implementation contract](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) extends contextual AI help, approved skills/tool routing, human questions and real Execution Trees **without** converting WS1–WS9 stages into autonomous agents. Launch/approve/revise flows stay in the FP&A Wizard and Work Engine. **WS4 Variance & Commentary** and **WS5 Forecast / Latest Estimate** are the first engine-connected user journeys in the [current roadmap](../../ROADMAP.md). Once approved, certified variance/forecast values and evidence become discoverable in Company Brain only to permitted module/entity users; CFO/Org Admin module visibility does not grant automatic approval. This is a **build target**, not proof the forms and publication adapters are implemented.


## 1. The screens establish the interaction model

The screenshots depict **one module-specific workflow catalogue** and a **New Workspace wizard**, not a generic free-form agent chat. Preserve the design vocabulary:

- **Cards:** dark neutral horizontal process rows, short labels, numbered screen cards, restrained gold/yellow accent used only for required gate/milestone and current interaction; no rainbow dashboard.
- **Row header:** workflow title, frequency and count of *screens* and *approval gates*. Show **TRIGGER**, **FREQUENCY**, **OUTCOME** above an ordered horizontal timeline. Show active instance count only from real authorized backend data, not static badges.
- **Screen card:** display number like `2.3`, stage title, **one accountable role** (or explicit group/assigned person when grounded), and a small capability/area label (e.g., Planning & Forecasting, Variance & Commentary, Data & Configuration). Screen card is not automatically an autonomous agent.
- **Gate card:** separate visually distinguished **G1/G2 milestone** after its corresponding approval screen, using yellow highlight; formal authorized human approve/return/reject transitions live on the original step. Yellow is not a claim the gate passed.
- **Agent support:** a subtler label or inspector such as `AI prepared` when the backend actually used AI to prefill/analyze, never replace the human assignment or give the agent approval authority.
- **Flow:** click a row to expand the workflow map and click a screen to open its actual Workspace form with input, relevant KPIs, sources, approval/evidence and decision history; click gate to inspect formal outcome and who decided it.
- **Statuses:** distinguish `Not started`, `Active`, `Waiting for user`, `Needs rework`, `Blocked`, `Approved pending publication`, `Published/Completed` based on real process & artifact states.
- **Responsive:** landscape scrolling within the *process timeline* is acceptable on desktop while keeping row header and controls visible; do not force a wide page-level horizontal scroll or reduce all cards to illegible text. On mobile use a vertical step timeline.

### Source references

The user submitted four screenshot references in chat:
1. **Workflow catalogue (upper workflows):** Targets & Assumptions, Annual Budget, Interval Close.
2. **Workflow catalogue (middle workflows):** Interval Close, Variance & Commentary, Forecast / Latest Estimate.
3. **New Workspace dialog:** catalogue grid of nine workflows and five-step creation progress.
4. **Workflow catalogue (lower workflows):** Scenario & Decision Support, Management Reporting, In-year Budget Changes.

Reference images are attached to the conversation; they are **not committed binary screenshot files** to the repository by this documentation task. The detailed steps below have been cross-checked against `modules/budgeting_fpa/processes/WS01...WS09_*.yaml` on `main`.

## 2. The nine canonical FP&A Workspace types (not nine separate applications)

The screenshot shows **nine reusable workspace/process types**, each an instantiated workflow within the **one Budgeting & FP&A business module**. Keep the source **template keys `WS1..WS9`** and business module `budgeting_fpa`. The separate W01..W07 *Work process* identifiers and the project-level W01 style MUST NOT silently be merged by name or confused with `WS01...WS09` physical filenames.

| Template | Workflow | Cadence / trigger | Screens | Human approval gates | Governed output |
|---|---|---|---:|---|---|
| WS1 (`WS01`) | **Targets & Assumptions** | Annual; budget calendar start; mid-year refresh optional | 4 | G1 — CFO approve and lock | Locked targets and assumptions |
| WS2 (`WS02`) | **Annual Budget** | Annual; **targets locked** | 7 | G1 — BU-head unit approval; G2 — CFO approve and lock | Approved locked budget and ERP upload file |
| WS3 (`WS03`) | **Interval Close** | Monthly; ERP period close | 5 | G1 — actuals accepted (Controller); G2 — interval approved (Head FP&A) | Accepted actuals and approved/locked interval |
| WS4 (`WS04`) | **Variance & Commentary** | Monthly; actuals accepted | 5 | G1 — Head FP&A accepts commentary | Accepted commentary for each material variance |
| WS5 (`WS05`) | **Forecast / Latest Estimate** | Monthly roll; full reforecast quarterly/on trigger; approved interval | 6 | G1 — CFO approve and publish | Published financial forecast version |
| WS6 (`WS06`) | **Scenario & Decision Support** | On demand; management request | 4 | G1 — CFO approval before sharing | Approved scenario and decision note |
| WS7 (`WS07`) | **Management Reporting** | Monthly/quarterly/annual; approved interval and forecast published | 5 | G1 — CFO approve and release | Released management pack |
| WS8 (`WS08`) | **In-year Budget Changes** | On demand; budget-owner request | 4 | G1 — CFO/DoA approval | Approved change and ERP upload file |
| WS9 (`WS09`) | **Year-end Carryover** | Annual; year-end calendar | 3 | G1 — CFO approve | Approved carryover to next-year budget |

**Screens vs gates:** Counts above are from YAML human stages. A `G1` milestone is a *visual marker* for one human approval stage, **not an extra business screen**. A `HUMAN_DECISION` branch such as WS2 submission review or WS5 reforecast trigger is **not** a formal human approval gate. `Active` counts in screenshot are illustrative and must be queried.

## 3. Exact workflow screens, responsible roles and decision markers

**WS1 — Targets & Assumptions (4 screens; 1 gate):**
`1.1 Assumption register` (FP&A Analyst) → `1.2 Planning approach` (Head of FP&A) → `1.3 Target cascade` (Head of FP&A) → `1.4 Approve targets` (CFO) → **G1 Approve and lock**.
Business rule: mandatory assumptions have owner/source; locked changes require a new governed version.

**WS2 — Annual Budget (7 screens; 2 gates):**
`2.1 Cycle set-up` (Head FP&A) → `2.2 Budget entry` (Budget Owner) → `2.3 Submission review` (FP&A Analyst; accept/return **decision**) → `2.4 Consolidation` (Head FP&A) → `2.5 Business unit review` (named Business Unit Head) → **G1 Unit approved** → `2.6 Version comparison` (Head FP&A) → `2.7 Approve and lock` (CFO) → **G2 Approve and lock / ERP file**.
Business rule: completeness and HR cost controls before acceptance; separate independently logged board approval if policy requires it.

**WS3 — Interval Close (5 screens; 2 gates):**
`3.1 Load and validate` (Financial Controller) → `3.2 Data exceptions` (Financial Controller) → `3.3 Management adjustments` (Financial Controller) → `3.4 Accept actuals` (Financial Controller, different actor if starter excluded) → **G1 Actuals accepted** → `3.5 Approve interval` (Head FP&A) → **G2 Interval approved / locked**.
Business rule: reconciliation breaks above tolerance block acceptance; reopening locked period needs a separate governed approval.

**WS4 — Variance & Commentary (5 screens; 1 gate):**
`4.1 Variance worklist` (FP&A Analyst) → `4.2 Variance detail` (FP&A Analyst) → `4.3 Draft commentary` (FP&A Analyst; agent assistance optional) → `4.4 Budget owner input` (Budget Owner) → `4.5 Accept commentary` (Head FP&A) → **G1 Accepted**.
Business rule: every material variance needs source-linked commentary; accepted commentary feeds WS5 / WS7.

**WS5 — Forecast / Latest Estimate (6 screens; 1 gate):**
`5.1 Rolling update` (FP&A Analyst; bounded planning agent preparation) → `5.2 Driver adjustment` (FP&A Analyst) → `5.3 Owner input` (Budget Owner) → `5.4 Forecast bridge` (Head FP&A) → `5.5 Reforecast trigger` (Head FP&A; yes/no **decision**, can return to drivers) → `5.6 Publish forecast` (CFO) → **G1 Approve and publish**.
Business rule: historical forecast versions remain read-only and comparable; unexplained material residuals block publication. This is the **FP&A business Latest Estimate**, not simply an official Predictive model run.

**WS6 — Scenario & Decision Support (4 screens; 1 gate):**
`6.1 Define decision` (Head FP&A, contextual Chief of Staff helps) → `6.2 Set drivers` (FP&A Analyst) → `6.3 Compare scenarios` (Head FP&A) → `6.4 Decision note` (CFO) → **G1 Approve before sharing**.
Business rule: scenario preview never overwrites official forecast; only approved scenarios are shared externally.

**WS7 — Management Reporting (5 screens; 1 gate):**
`7.1 Assemble pack` (FP&A Analyst; reporting agent preparation) → `7.2 Pre-review` (FP&A Analyst) → `7.3 Executive summary` (Head FP&A) → `7.4 Review comments` (Reviewer) → `7.5 Approve and release` (CFO) → **G1 Release**.
Business rule: use locked actuals, published forecasts and accepted commentary; released pack is immutable, corrections become new artifact versions. The existing **Opus 5.5** runner can be reused for designed board/management PPTX; it is not the source of the finance values.

**WS8 — In-year Budget Changes (4 screens; 1 gate):**
`8.1 Change request` (Budget Owner) → `8.2 Eligibility and funds check` (FP&A Analyst) → `8.3 Justification` (FP&A Analyst; agent may draft) → `8.4 DoA approval` (CFO in current YAML) → **G1 Approved / ERP upload file**.
Business rule: DoA routing should vary by type/amount/entity; current YAML uses CFO and needs proper DoA policy implementation for conditional cases.

**WS9 — Year-end Carryover (3 screens; 1 gate):**
`9.1 Carryover candidates` (FP&A Analyst) → `9.2 Owner review` (Budget Owner; confirm/withdraw **decision**) → `9.3 Approve carryover` (CFO) → **G1 Approved / posts to next-year budget version**.
Business rule: only eligible lines under documented carryover policy, kept separately identifiable from the original next-year budget.

**Source role mapping:** screenshots say **FP&A Manager**, while code often uses `head_fpa`; screenshot labels such as `Chief of Staff` denote contextual help, not the accountable approver. Screenshots for WS7 say `FP&A Manager, CFO` for release while current YAML's `HUMAN_APPROVAL` assigns `cfo`. Treat this as **role display/policy reconciliation to validate**, not evidence that two signatures already exist.

## 4. New Workspace wizard — five-step reference

The user screenshot shows:

`1 Workflow → 2 Scope and period → 3 Team → 4 Calendar and approvals → 5 Review and create`

**Preserve this user-friendly wording and interaction** in the Budgeting & FP&A module. The existing `frontend/components/fpa/Wizard.tsx` implements a five-step pattern with current wording `Type`, `Scope & period`, `Steps & people`, `Deadlines`, `Review`; `frontend/components/projects/ProjectWizard.tsx` also has a five-step process. The **generic** `frontend/components/work/NewWorkflowWizard.tsx` has only **four** steps and delegates FP&A-specific workflows to the dedicated wizard. Do not introduce a second independent FP&A wizard or force a generic Work wizard on FP&A users.

| Step (screenshot label) | Required fields / behavior | Backend assurance |
|---|---|---|
| **1 Workflow** | Nine cards with cadence, title and outcome; permission-filtered | List only tenant-enabled, authorized, available/published templates |
| **2 Scope and period** | Fiscal year, legal entities, BU scope, closed actuals period, currency where relevant | Server verifies tenant/entity/BU and data/period availability; scopes cannot expand from browser values |
| **3 Team** | Process owner, named BU heads, reviewers and authorized approvers; optional AI preparation by stage | Resolve real people/roles, role segregation, availability and current role assignment |
| **4 Calendar and approvals** | Deadlines, recurring cadence, gate sequence G1/G2, reminders and what happens after rejection | Compute working-day dates and policy; no phantom auto-approval |
| **5 Review and create** | Complete summary, validation/readiness, explicit creation confirmation | Idempotent server create, pinned template version and source scope, durable process + workspace record + audit |

The selected card's highlight is only **selection**. The workflow is not created until the explicit final action succeeds.

## 5. Workspace body after creation — make steps actionable

The current YAML files have authentic step names, role assignments, decision/approval routes and `work_preparer` hooks, but many `HUMAN_FORM` schemas contain **only `notes: What was done`**. This is **not yet the complete finance screen set**. The design requires module-specific content for each screen:

- **Top workspace header:** template, instance ID, fiscal year, entities, owners, current step, due date, status, verified source version, action history, assigned-to-me and cross-screen notifications.
- **Step timeline:** the screenshot's numbered cards, gating milestones and rework paths; click opens an in-place working panel, not another general-purpose chatbot.
- **Main business content:** existing FP&A widgets: editable tabular planning, drivers, forecast/actuals comparisons, reconciling statements, waterfall, scenario what-if, required inputs and evidence. Do not replace working widgets with generic AI cards.
- **Contextual assistant:** optional AI preparation/explanation for a stage, exact AI badge on generated text; no approval/lock/publication by agent.
- **Action rail:** Save draft, Recalculate, Submit, Accept/Return with reason, Approve (only if authorized), History, Evidence and linked artifacts; buttons derive from the actual stage, role and data state.
- **Results and versions:** input → calculated → reconciled → reviewed → approved → published are **financial control states**, not the same thing as the process step count. The UI must not imply the YAML stage alone certifies financial correctness.
- **Company Brain panel:** show `Published to Company Brain`, `Pending projection`, or `Stale`, exact business object ID, entity/KPI/period/version/source and permissions. Only approved, source-verified business facts become certified Company Brain truth, unless a different explicitly modeled draft visibility state exists.

### Workflow dependency chain

```mermaid
flowchart TD
    WS1["WS1 Targets & Assumptions"] -->|"Targets locked"| WS2["WS2 Annual Budget"]
    WS2 -->|"Locked budget"| WS3["WS3 Interval Close"]
    WS3 -->|"Actuals accepted"| WS4["WS4 Variance & Commentary"]
    WS3 -->|"Interval approved"| WS5["WS5 Forecast / Latest Estimate"]
    WS4 -->|"Accepted variance commentary"| WS5
    WS5 -->|"Published financial outlook"| WS7["WS7 Management Reporting"]
    WS4 -->|"Accepted commentary"| WS7
    WS3 -->|"Approved actuals"| WS7
    WS6["WS6 Scenario & Decision Support"] -.->|"Optional business request"| WS5
    WS8["WS8 In-year Budget Changes"] -.->|"Approved change, versioned"| WS2
    WS9["WS9 Year-end Carryover"] -.->|"Governed next-year addition"| WS2
```

**Nuance:** this is an informative inter-workspace business dependency map, not a claim the current runtime automatically starts all downstream workflows. E.g. **monthly Interval Close is recurring**, not literally one completion after the annual budget; its source budget version is the relevant approved baseline.

## 6. Backend ownership, publication and Company Brain

```mermaid
flowchart TD
    ACT["User in FP&A Workspace"] --> AUTH["Effective user module + BU/entity/action scope"]
    AUTH --> RUN["FP&A Workspace + Work Engine"]
    RUN --> INPUT["Scoped user inputs, reviews and approvals"]
    INPUT --> ENGINES["Direct financial engines: Budget, Variance, Three-Statement, Scenario"]
    ENGINES --> CONTROL["Independent financial controls and human gate"]
    CONTROL -->|"Draft or failed"| DRAFT["Save scoped draft / needs rework in FP&A/Work state"]
    CONTROL -->|"Approved and publish action"| DOMAIN["Persist versioned source results and audit/outbox"]
    DOMAIN --> PROJECT["Governed Company Brain projector"]
    PROJECT --> BRAIN["Company Brain: certified business objects and KPI values"]
    BRAIN --> READ["Authorized dashboards, other modules and Chief of Staff"]
    RUN -.-> ASSIST["Optional AI Function / specialist Agent"]
    ASSIST -.-> CONTROL
```

**Canonical boundary:** This is a **Workspace-owned workflow**. The actual values/calculations, decisions and immutable source records persist in FP&A/Work domain tables or logical schemas; the **Company Brain is the certified business truth and serving/discovery layer** with approved facts, values, identity and source lineage. The agent never needs general raw SQL for a previously approved budget/forecast; it uses Company Brain scoped reads. **No one physical database per business module is required.** The workflow is invisible to a user without the `budgeting_fpa` module entitlement (except automatic enabled-module entry for CFO/Org Admin, still constrained by object/data rights and SoD).

## 7. Source-code mapping, verified vs proposed

| Concern | Existing in repository | Status / gap |
|---|---|---|
| Nine workspace template types | `modules/budgeting_fpa/processes/WS01...WS09_*.yaml` | **EXISTING templates** with names, roles, transitions and gates |
| Creation wizard | `frontend/components/fpa/Wizard.tsx`, `frontend/components/projects/ProjectWizard.tsx` | **EXISTING**, 5 steps; harmonize labels/entry and screen reference |
| Workflow catalogue in Work | `frontend/components/fpa/Wizard.tsx::WorkflowsCatalogue` | **EXISTING**; source list and click behavior, visual refinement proposed |
| Separate generic Work wizard | `frontend/components/work/NewWorkflowWizard.tsx` | **EXISTING**, 4 steps, delegates `start_via=fpa_workspace` |
| Workspace context and controls | `frontend/components/fpa/WorkspacePanel.tsx` | **PARTIAL**: stage status and controls, actual business views may be linked to dashboards |
| Workflow persistence and approvals | `auto_ontology/server/work/{store,runtime,templates,decisions}.py` | **EXISTING** generic durable state, gates and audit; finance controls require full integration |
| Step forms | `frontend/components/work/StepForm.tsx` + YAML `form` | **PARTIAL**: many source forms only have generic `notes` |
| Financial source & result stores | `auto_ontology/server/fpa/`, `modules/budgeting_fpa/engine/` | **PARTIAL**: several independently reviewed P0 control/correctness issues |
| AI preparation | `preparation.agent=work_preparer` in templates | **SPECIFIED / runtime integration requires proof**; do not claim all nine are autonomous agents |
| Company Brain certified publication | `auto_ontology/semantic`, metrics, emerging ontology APIs | **TARGET**: consistent approved object/value publication, PENDING/STALE, permission enforcement |
| Opus 5.5 management deck | `auto_ontology/server/packs/designed.py`, `reports.py` | **EXISTING runner integration**; improve workflow linking/verified artifacts/lineage |

### Risks to resolve instead of hiding

1. **`WS01..WS09` vs `W01..W07` vs project `W01` key collisions:** keep stable IDs and make the namespace explicit in all contracts and UI. The screenshot's workflow labels identify Workspace templates, not automatically the older W01–W07 process identifiers.
2. **Screenshot role-name mismatch:** FP&A Manager versus `head_fpa`; Management Reporting approval `FP&A Manager / CFO` versus code `cfo` sole assignment. Choose an approved display/SoD policy before claiming parity.
3. **Generic notes forms:** the YAML screen title does not mean users can actually edit all forecast/budget figures there. Each stage needs its own finance-specific input/action contract and test.
4. **No registered checks listed for template gates:** source comments explicitly warn that gate controls are not registered. A clicked Approve is not proof of reconciled finance data; hard controls and data readiness must be enforced.
5. **Process vs financial publication:** WORKFLOW completed, human approved, financial version locked, ERP upload prepared and Company Brain certified are distinct statuses.
6. **Template count may not equal active instances:** badges from the screenshot are presentation references, never hard-code `1 active` / `2 active`.
7. **Cross-module access:** CFO/Org Admin automatically access tenant-enabled module UI; ordinary users require assignment; source classification/entity scope and approval rights are separate checks.

## 8. Acceptance tests — required for implementation

| ID | Acceptance condition |
|---|---|
| FPWS-01 | All nine cards render the exact template keys, cadences, screens, gates and outcomes from authorized versioned catalogue |
| FPWS-02 | Five wizard steps match visual reference and real plan data, without creating a project/workflow before final confirmation |
| FPWS-03 | An ordinary user without `budgeting_fpa` grant sees none of this module, its catalog metadata or Company Brain outputs |
| FPWS-04 | CFO and Org Admin see enabled FP&A module without individual grant; class/SoD/data/action rights remain enforced |
| FPWS-05 | A server-side workflow create pins template version, scope, owners, deadlines and audit; double-click/retry creates one run |
| FPWS-06 | A stage uses a real field-level module finance input schema, not merely notes; data saved and restored after refresh |
| FPWS-07 | UI gate markers and status derive from persisted Work approval and finance control results; no fabricated green/approved state |
| FPWS-08 | Gate rejects/returns with reason and creates a consistent rework path; retained audit and prior versions |
| FPWS-09 | Prior and subsequent stages show correct owner/current/completed/blocked, including when no role holder exists |
| FPWS-10 | `WS3→WS4/WS5→WS7` dependencies use correct locked actuals, released forecast and accepted commentary; no automatic unsupported cross-start |
| FPWS-11 | An approved and published WS5 financial outlook is a certified Company Brain business object/value with exact source plan/run, period, KPI, entity and ACL |
| FPWS-12 | An unassigned user cannot discover or retrieve approved forecast names/values/edge refs via Company Brain, Chat, Dashboard or documents |
| FPWS-13 | An authorized agent reads the approved WS5 forecast from Company Brain without launching a new predictive model or business cycle |
| FPWS-14 | Scenario preview and annual budget draft stay visibly draft/unpublished and do not overwrite approved Company Brain values |
| FPWS-15 | Dashboard and Workspace show exact same official value/version/status as Company Brain; conflicts block certification |
| FPWS-16 | Management Reporting generated deck is linked to correct workspace/run, uses existing Opus 5.5 runner, and is ready only after native PPTX and finance checks |
| FPWS-17 | A long-running workflow/agent produces an authenticated notification, survives screen navigation/reload and opens original Workspace step |
| FPWS-18 | Responsive timeline and wizard support keyboard, screen reader, active/focus states, desktop/tablet/mobile and no hidden approval controls |
| FPWS-19 | Identical wording and UI status `screens`, `gates`, `active` match real source state rather than static screenshot values |
| FPWS-20 | Regression ensures a Workspace process is not forcibly started via a generic Chief of Staff chat tool |

**Status:** Proposed acceptance IDs, **not executed tests**. Implement independently in `modules/budgeting_fpa/.../tests`, Work authorization tests and frontend Playwright. Record actual command, commit, fixture and pass/fail evidence.

## 9. Product decision and next engineering slice

**Keep** the photographed modular process map and wizard as the Budgeting & FP&A Workspace user experience. **Reuse** the nine existing template definitions and current FP&A wizard/Work runtime. **Prioritize** a working vertical slice for `WS5 Forecast / Latest Estimate` (existing approved forecast → Company Brain → role-filtered retrieval) and `WS2 Annual Budget` (wizard → assigned owner → real step input → approval and source-backed certified budget), rather than polishing a process-catalogue mock disconnected from engine and permissions.

This document is a functional and visual reference. It does **not** modify application runtime, alter security grants or introduce new production database tables.
