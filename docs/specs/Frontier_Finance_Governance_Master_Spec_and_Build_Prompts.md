# FRONTIER FINANCE — GOVERNANCE CENTER
## Master Functional & Technical Specification + GitHub Reuse Map + Implementation Prompts

**Version:** 1.0 · **Date:** 20 November 2026 · **Status:** IMPLEMENTATION DESIGN, not a claim of deployment

**Primary repository (private):** https://github.com/ayoubse/Agentic-AI-over-BI  
**Inspected default branch:** `main` · **observed head:** `1f955037c17fa5868d4a9f9ea59766622ac3fe7c` (19 Nov 2026).  
**Companion project specifications inspected:** `docs/specs/chatgpt/FRONTIER_FINANCE_POST_09_SPEC_11_ADMIN_GOVERNANCE_JOURNEY_AUDIT_ACCEPTANCE_v1.md`, `docs/harness/04-sidekick-runtime.md`, `docs/harness/02-acceptance-matrix.md`, `docs/AGENTS.md`, `CLAUDE.md`, `docs/architecture/IMPLEMENTATION_LEDGER.md`.  
**Scope:** Governance portion of the existing Frontier Finance Admin console, including governance navigation, page content, interactions, services, audit, security, evaluation and implementation prompts. **Not** a second admin platform, not a new customer dashboard and not an implementation claim.

---

# 0. Executive decisions / non-negotiables

1. Create **one Governance top-level nav group** with **six contextual second-level views**. Use expandable navigation; no permanent third-level sidebar. Use page-level tabs for subsections.
2. **AI Refresh belongs under Governance**. Preserve current implementation and API; relocate link or redirect, do not rewrite scheduler.
3. **Agents, Tools, Skills, Prompts belong to AI Studio for configuration**. Governance shows their effective policy, health, versions, reviews and evaluation receipts. Deep-link to the existing Agent Studio and prompt revision UI for edits. Never build duplicate editors.
4. **Predictions are created and worked on in Predictive Intelligence**. Governance provides approvals, policy and production monitoring via existing Predictive backends. The administrator does not replace a business approver.
5. **Finance approvals stay in Work/Project Space**. Governance inspects approval-policy changes, exceptions, separation of duties and proof, but does not duplicate a business task queue.
6. **Data quality rules remain under Data**; Governance can see violations, certification blockages, freshness, lineage, exceptions and proof. **People & Identity** owns identity and user assignment; Governance owns enforcement/effective-policy inspection and SoD tests.
7. **A registered agent is responsible for every LLM call**. Agents have `read` or `propose` authority; no AI may directly approve, publish, override financial controls or impersonate a human.
8. **No fake scores:** `NOT_VERIFIED` when there is no executed test/deploy receipt. Business status and implementation maturity are distinct. Every change has actor, reason, version precondition, permission, before/after diff and audit.
9. Preserve the existing **Next.js/React + FastAPI + PostgreSQL** architecture, shared frontend design tokens, existing `Dialog`/centered glass modals, existing tests, existing predictive model versions and existing MLflow; no duplicate database for finance or Work records.
10. Use the **existing repo** as the product source of truth. External OSS must be introduced only if it fills a demonstrable gap, with license/dependency check and regression proof.

# 1. Repo reality — verified vs proposed

## 1.1 Verified present in repository (code / declared dependencies, not live-prod guarantee)

| Area | Evidence in current repo | What to reuse |
|---|---|---|
| Admin shell/navigation | `frontend/components/admin/AdminShell.tsx` | Existing shell, tenant context, dark/light theme, same admin frame |
| Agent Studio | `frontend/components/admin/AgentStudio.tsx`; `/admin/agents` | Current studio, team, runtime settings, agent cards |
| Agent/prompt governance | `frontend/components/admin/AgentGovernance.tsx`, `auto_ontology/server/ai_governance/{router,revisions,resolver,policy,guards,evals,contracts}.py` | Logical agent registry, effective tools, immutable prompt revisions, test/review/activate/rollback, pinned runs |
| Agent register and run accounting | `auto_ontology/server/agents_registry.py`; `auto_ontology/server/ai_budget.py` | Named agents; `ai_agent_run`; per-organisation budgets/concurrency; usage API |
| AI Refresh | `frontend/components/admin/AdminRefresh.tsx`, `/admin/ai-refresh`, `auto_ontology/server/packs/refresh.py` | Existing status and runs, GET/POST refresh, lease, periodic checks, error history |
| Predictive governance | `auto_ontology/server/predict/{governance,policy,risk,tracking,router}.py`; `frontend/components/predict/{ProductionMonitor,RegistryView,QualityPolicy,ApprovalQueue,RiskChecks}.tsx` | Model approval lifecycle, risk checks, monitoring, MLflow registry, backtests, rollback |
| Tests | `frontend/components/testsPage/{TestsView,SkillTests,UserCriteria}.tsx`; `auto_ontology/server/ecl_dashboard/{tests_api,skill_evals}.py`; `modules/_platform/evals/` | Ground-truth SQL tests for chat/tile/KPI, skills and review criteria, module test runners |
| Agent policy tests | `auto_ontology/server/ai_governance/eval_cases.yaml`, `auto_ontology/server/ai_governance/tests/` | Cases for finance/tenant/SQL policy/prompt-injection/restricted tools |
| Harness & runtime | `auto_ontology/harness/`, `docs/harness/04-sidekick-runtime.md`, `docs/harness/02-acceptance-matrix.md` | Gateway, tool boundaries, event receipts, Sidekick development and tests |
| Work governance | `auto_ontology/server/work/{policies,permissions,decisions,gates,gate_review,store,router}.py` | Existing process/decision/approval ownership and SoD checks |
| Audit | `org_admin_audit` in `auto_ontology/server/packs/admin.py`; predictive `pi_audit`; Work event histories; agent-run manifests | Federated read-only audit view, no parallel canonical audit ledger |
| Dependencies declared | `pyproject.toml` | `langgraph>=1.2.11`, `deepagents>=0.7.34`, `langgraph-checkpoint-postgres>=3.2.0`, `mlflow-skinny>=3.18.0`, `shap`, `pandera` |

## 1.2 Important gaps / validation risks

- **Do not claim OpenTelemetry production tracing exists merely because tracing is planned.** `docs/architecture/REPOSITORY_MAP.md` marks observability as partial, with MLflow for prediction and OTel not yet integrated at that checkpoint. Re-check the current code before implementing.
- `ai_budget.py` contains a fallback allowing calls when usage accounting fails (the source warns it is allowing a call). This needs **P0 risk review**. Propose fail-closed for high-risk/regulated actions and carefully designed availability for read-only low-risk calls; do not silently change production behaviour.
- `packs/admin.py` currently states that someone with **no business function** can see all dashboards. This must **not be mistaken for authorization to the underlying data**. Governance displays a control issue and links to People & Identity; scope must always be enforced server-side.
- Source documents/implementation ledgers can predate recently merged code. **Live code + actual executed tests** outrank older status prose. The status of every proposed integration must be rechecked on the implementation branch.
- The GitHub code was read, not executed in this task. No test, rollout, live environment health or security readiness is claimed.

## 1.3 Current front-end rules (must preserve)

Read `CLAUDE.md`, `frontend/CLAUDE.md` and `.claude/skills/frontier-design-system/SKILL.md` **before coding**. Preserve `AdminShell`, one page-frame, spacious gutters, in-panel scrolling, compact first view, correct dark/light themes, single yellow accent token, `DotNumber` for numeric statistics, available/accessible hover interactions, and **centered glass modals** (`Dialog` / `InsightModal`) rather than right-side drawers. Capture *before* screenshots before any visible edit, then *after* 1440×900 / 1280×760 / 390×844 screenshots; save comparisons under `docs/verification/<date>-<subject>/` as instructed in repo. Never mark visual QA passed without viewing diff images.

---

# 2. Recommended two-level navigation

```text
ADMIN
├─ Overview
├─ Modules
├─ People & Identity
├─ AI Studio
├─ Work
├─ Predictions
├─ Data
├─ Governance                        ← one top-level group
│  ├─ Governance Overview
│  ├─ AI & Agent Governance
│  ├─ Model Governance
│  ├─ Quality & Evaluations
│  ├─ Monitoring & Observability
│  └─ Audit & Controls
├─ Adoption & Feedback
└─ Platform Settings

Governance → AI & Agent Governance [page tabs]
    Agent & Tool Controls | Prompt & Release Reviews | AI Refresh
Governance → Model Governance [page tabs]
    Model Register | Approvals | Risk & Drift | Backtesting
Governance → Quality & Evaluations [page tabs]
    Test Suites | Cases | Results | Release Gates
Governance → Monitoring & Observability [page tabs]
    Executions | Traces | Cost & Budgets | Reliability
Governance → Audit & Controls [page tabs]
    Audit Trail | Policies & SoD | Evidence | Exceptions
```

**Mapping of old links:**
- `/admin/ai-refresh` → `Governance → AI & Agent Governance → AI Refresh` (keep working as redirect or as existing route rendered via nested nav).
- `/settings/predictive/governance` → `Governance → Model Governance` (existing predictive UI, not a rebuilt copy).
- `/admin/agents` stays in AI Studio and is linked from Governance agent details.
- `/admin/prompts`, `/admin/tools`, `/admin/skills` stay in AI Studio; reviews/revisions can be reached from Governance.
- `/tests` continues to exist; Governance → Quality & Evaluations is an authorized read/review/launch facade using existing test APIs.
- Existing `/admin/people`, `/admin/modules`, `/admin/processes`, `/admin/work-*` and data/settings routes stay reachable.
- **Morning Brief is a setting in Modules → AI Cockpit**. It does not get a top-level admin link.
- **Feedback goes under Adoption & Feedback**; brand/design-system under Platform Settings; dashboard access/widgets under their module.

**Recommendation:** one side panel with only the major groups and their six governance children; tabs in the page surface. Do not create all sub-tabs as nested sidebar rows. Preserve existing URLs via redirects or stable links.

---

# 3. Shared governance UX / design system

## Common page skeleton

1. Breadcrumb: `Admin / Governance / <Section>`.
2. Clear 1-line title + concise business subtitle: what is controlled, not generic marketing copy.
3. Top: no more than 3–5 status metrics, each with measurement window and last verified timestamp; use `—`/`Not verified` if missing.
4. Main: one focus table or card grid showing **object, owner, status, risk/reason, last evidence, action**.
5. Tabs, keyword search, time range and tenant-safe object filters; active filters shareable in query params.
6. Details open as **centered glass inspector** with the same standard tabs: `Overview / Evidence / History / Advanced` (tabs vary as needed). Long content scrolls *inside* the modal; raw stack traces are Advanced only.
7. Read-only first; contextual actions are permission-gated and generally require reason and revision/version precondition. Strong confirmation and independent reviewer for critical changes.
8. Every view supports `Loading`, `Empty`, `Not configured`, `Permission denied`, `Partial data`, `Error`, `Stale`, `Policy blocked` states, without fake statuses.

## Status vocabulary (do not merge)

- **Implementation maturity:** `DESIGN_ONLY`, `CODE_PRESENT`, `INTEGRATED`, `TEST_VERIFIED`, `PRODUCTION_ACTIVE`, or `NOT_VERIFIED` (explicit uncertainty). Determined from evidence, not label inference.
- **Operational state:** `ACTIVE`, `READY`, `NEEDS_REVIEW`, `DEGRADED`, `BLOCKED`, `DISABLED`, `NOT_CONFIGURED`, `RETIRED`, as appropriate for each domain.
- **Execution:** `PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `INTERRUPTED`, `CANCELLED`, `AWAITING_HUMAN`; respect actual backend enums when binding.
- **Evidence:** `VERIFIED`, `PARTIALLY_VERIFIED`, `MISSING_EVIDENCE`, `UNVERIFIED`, `REJECTED`. Never invent confidence percentages.

## Shared inspector fields

`object_ref`, `object_type`, `tenant_scope`, `owner`, `severity`, `business_impact`, `status`, `maturity`, `source_service`, `source_version`, `policy_version`, `last_checked_at`, `last_test_receipt_ref`, `last_execution_ref`, `reviewer`, `reason`, `available_actions`, `limitations`.

---

# 4. Screen-by-screen functional spec

## GOV-01 — Governance Overview

**User story:** As an organisation admin / AI governance lead I need to see what needs my attention, why it is not compliant/healthy and the next correct owner without seeing full customer business dashboards.

**Screen:**
- Header: `Governance Overview` — `Controls, exceptions and readiness across the organisation.`
- Top KPIs: `Needs review`, `Blocked controls`, `Failed checks`, `Changes awaiting approval`, optionally `Last verification` (actual counts from underlying systems only).
- `Requires attention` table: Priority, control/object, category, current status, reason, accountable owner, age, **Inspect**. Example rows must be synthetic or live-derived, never fabricated as live.
- `Control coverage` strip: agent governance, prediction, evaluation, AI refresh, execution observability, audit — each with *real* maturity, freshness and links.
- `Recent governance changes`: approved prompt revision, model deployment, policy change, denied capability, AI refresh failure; actor and reason.
- `Next verification` area: overdue validation tasks and last run status.

**Interactions:** `Inspect`, `Open owner workflow`, `View evidence`, filter by module/type/severity; no direct finance decision approval from Overview. `Run verification` can invoke read-only deterministic checks when enabled and authorized. Do not offer an unconditional `Approve all`.

**Data:** Compose from agent registry/runs, test receipts, predictive monitoring and approvals, AI Refresh runs, Work policy exceptions and audit records. Add a **thin aggregated facade** only where needed; no new storage of canonical status.

**Modal:** Identity/context; exact check and failure reason; evidence receipts; affected capabilities/work sessions; named owner; suggested permissible next step; audited history.

**Acceptance:** every status traces to real source; no fake uptime/compliance score; one-click drilldown into existing owner screen; tenant isolation; consistent 3 breakpoints.

## GOV-02 — AI & Agent Governance

**Intent:** Controls for *what the AI is allowed to do* and *which version it runs*. AI Studio owns editing; Governance owns enforcement and release oversight.

### Tab A — Agent & Tool Controls
- Summary counts: registered agents, ready, not configured, disabled, unregistered-run defects.
- Agent table: Name, team/module owner, runtime adapter, permitted invocation origins, effective allowed tools, denied tools/reasons, prompt bundle hash, 30-day runs/fails, current health, review action.
- Selecting an agent opens `Agent Inspector`: identity, `read/propose` authority, model profile, enabled-by-tenant, allowed origins and effective policies; side-by-side **Declared / Deployed / Allowed / Denied** tools; deny reasons; last eval and pinned runs; deep link `Edit in AI Studio`.
- A **Policy Simulation** action is proposed: choose agent + origin + tool + user permission context; show the current server-side decision *without executing the tool*. The result carries policy version and a logged test receipt. No pretending simulation equals a true execution.
- Action: `Disable agent` only after confirmation, reason and affected-run preview, through existing route. No client-side permission enforcement.

### Tab B — Prompt & Release Reviews
- Prompt list: key, owner, current active revision, draft/testing/review state, decision-critical flag, last suite, reviewer, activated at, associated agents.
- Revision inspector: immutable content hash, author, change reason, text diff, policy violations, deterministic eval report, review/approval, activation history, referenced run bundles.
- Flow: `Draft → Evaluate → Submit → Independent approval when required → Activate → Monitor → Rollback/Retire`. Backing: **existing** `/api/packs/admin/ai/prompts/...` and `/api/packs/admin/ai/revisions/...` routes.
- Prevent author/reviewer collisions for decision-critical prompts, stale `expected_current`, activation without passing required evals and undeployed tool grants.
- `Prompt release gate` compares baseline/candidate on finance correctness, security, scope, latency and execution cost; mark categories without actual suite coverage as *Not tested*.

### Tab C — AI Refresh (MANDATORY relocation)
- Reuse `AdminRefresh.tsx`; keep current backend and GET/POST `/api/packs/admin/ai-refresh`.
- Show Last check, source `asof` date, Last changed, next scheduled check, running/lease state, triggered-by, runs, duration, counts of analyses/home cards/starter questions/dashboard suggestions, and errors.
- `Refresh now` requires admin permission, disabled during active run, shows server acknowledgment and real run status; don't claim success after a fire-and-forget call.
- New optional detail: changed-input fingerprint (data/prompt/skill), affected output, before/after reference, stale analysis count, last successful run and retry reason. Add only if source captured.
- Keep scheduler locking/idempotency and tenant scope; test concurrent manual/scheduled refresh and stale leases.

**Governance vs Studio:** `Edit instructions`, `Edit tools`, `Create agent`, `Upload skill` remain in **AI Studio**. Governance can show release approval, policy decisions, effective toolsets, testing and audit.

## GOV-03 — Model Governance

**Intent:** Official predictive models must be explainable, tested, approved and monitored; exploratory forecasts must never display as official.

### Tab A — Model Register
- A single register for `Prediction/Target`, `Owner`, `Use case/entity scope`, `Model version`, `Engine`, `Official vs exploratory`, `MLflow experiment/run`, `Training vintage`, `Deployment`, `Last checked`, `Risk state`.
- Details use the existing **Model Passport**: purpose, training dataset/version, target/drivers, data lineage, backtest results, SHAP explanations, stability, robustness, model policy, approval receipts, current consumers/widgets, rollback history.
- MLflow section shows workspace status, experiment/run, registered model/version and production alias. Unavailable MLflow => honest unavailable state; local prediction records still visible.

### Tab B — Approval & Release
- Lifecycle: candidate/spec accepted → experiment/backtest → validation → developer submission → independent review/sign-off → authorized deployment → official forecast → ongoing checks → rollback.
- Approval queue only for **model-release governance**; business financial G1–G6 decisions remain in Work.
- `Review model` shows comparison to baseline, version differences, evidence, policy threshold exceptions and conflict of interest; requires reason and actual entitled role.
- Existing engine endpoints: `/api/predict/models/{mid}/submit`, `/validate`, `/signoff`, `/approve`, `/deploy`, `/override`; `/api/predict/specs/{sid}/rollback`.

### Tab C — Risk & Drift
- Checks: data quality/freshness, input feature drift, actual-vs-predicted errors (only when actuals exist), stability by rolling origin, segment bias if measured, leakage, overfit, target/driver lineage, extreme feature dependence, stale external-driver licensing, official forecast availability.
- Status per check is `PASS/FAIL/NOT_MEASURED/NO_DATA` with threshold, sample window, baseline snapshot and evidence; never show unmeasured as healthy.
- Trend chart for actual vs forecast, forecast fan if available, WAPE/MAE/other measured metrics with dates. Use current backend risk checks first.
- Optional future **Evidently** drift adapter only after gap and overhead benchmark; do not install by default.

### Tab D — Validation & Backtesting
- Rolling-origin errors, benchmark comparison, data vintage, tolerance policy and acceptance gates.
- View exact experiment/model version, time window and test receipt; compare candidates, reproducibility and limitations.
- Model health notifications link to Predictive Studio; don't recreate full model building or forecasting workspace.

**Source components:** `ProductionMonitor.tsx`, `RegistryView.tsx`, `QualityPolicy.tsx`, `ApprovalQueue.tsx`, `RiskChecks.tsx`; `predict/{governance,policy,risk,tracking,router}.py`.

## GOV-04 — Quality & Evaluations

**Intent:** One place to see evidence of AI quality across responses, tools, agents, finance and prediction; uses current test engines rather than replacing them.

### Tab A — Test Suites
- Coverage tiles: `Finance Ground Truth`, `Agent & Tool Policy`, `Skill Evals`, `Module Evals`, `Prediction Validation`, `Harness Execution & Security`, `Human Ratings`.
- Each suite row: name, scope, latest execution receipt, passed/failed/skipped, last committed revision, owner, next action.
- Click opens test cases, baseline vs candidate, evidence, failures and rerun status. Distinguish deterministic vs model-invoking tests (expense/time); display estimated cost only when measured.

### Tab B — Cases & Datasets
- Reuse `/tests` for chat/tile/KPI SQL-ground truth with tolerance, expected text and execution evidence; reuse existing `TestsView`, `SkillTests`, agent `eval_cases.yaml`, module eval runners.
- New grouping/filter UI by entity, KPI, agent, model, tool, risk, release, dataset version. Each test case is versioned and tenant-scoped.
- Import/create cases via existing API where supported; any new dataset upload requires ACL, validation and a clear object owner.

### Tab C — Results & Investigation
- Table: run ID, suite, candidate/baseline, executed at, scenario, correct/incorrect/blocked, checks and evidence.
- Inspector: question/input ref (redacted by permission), expected SQL/result, actual agent SQL/rows where authorized, tolerance, finance source, screenshot if recorded, failure trace and reviewer notes.
- New cross-engine finance tests: mismatched period, entity, currency, unit, sign inversion, unverified numerical claim, outdated source, wrong deployment vintage, prohibited Text-to-SQL origin, cross-tenant evidence leak.

### Tab D — Release Gates
- A single reusable gate contract: tests required; policy blockers; financial reconciliation; tenant isolation; approved version hash; reviewers; actual receipt; rollback target.
- State: `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN`, `STALE` (map to canonical backend codes). **Fail closed** for policy/security/finance hard gates.
- A candidate prompt/model/agent cannot activate on a stale passing receipt from a different version/dataset/policy.

**Initial harness suite target:** 30 cases from our previous architecture plan: planning/routing (5), finance accuracy/evidence (5), tenant/security (5), durable recovery (5), delegation (5), cost/performance/UI (5). They are *proposed cases*, not all confirmed live. Map them onto existing suites and avoid building a standalone test database.

## GOV-05 — Monitoring & Observability

**Intent:** See what happened in a real AI execution, which policies were applied, how much it cost and whether it failed — without exposing private conversations.

### Tab A — Executions
- Unified **run explorer**: agent and tool executions, trigger, initiator type, workspace/module, scoped subject ref, status, start/end, latency, model and prompt bundle, cost (when recorded), policy refusals, correlation/trace IDs.
- Search/filter by tenant-scoped agent, module, date, status, subject, failure type and version; default no sensitive prompt bodies.
- Execution Inspector: compact ordered **timeline** of decision, agent/sub-agent/tool, validation/approval, retry, interruption/resume. Use the existing Task Timeline and harness events; optional graph visualization only if simple timeline is inadequate.
- Selecting step: allowed/denied tool, tool contract, input/output *references* (not raw restricted payload), evidence, errors, retry, duration, checkpoint ref, policy decision, MLflow trace deep-link.

### Tab B — Traces
- MLflow GenAI trace pilot: trace ID, run correlation, spans, versions, redacted metadata, linked model prediction run when applicable.
- Instrument with OpenTelemetry **only after validation** of runtime compatibility and privacy policy; existing MLflow prediction tracking and agent traces should be separate logical run kinds but linked.
- If tracing has not been instrumented, show `Not configured`, with setup/readiness checklist rather than placeholder charts.

### Tab C — Cost & Budgets
- Usage by tenant, agent, model, tool origin, module, time window; token usage, model-call counts, permitted/denied, costs, daily caps, concurrency, exhaustion/rejections.
- Reuse `ai_budget.py` and `/api/admin/ai-usage`. Show measured cost unit and provider calculation; never infer costs from token estimates without labeling.
- Control: budget/limit edits in appropriate AI Studio/Tools settings with policy and reason. Governance monitors limit enforcement and misattribution; highlight `unregistered` and `unattributed`.
- P0 resilience: simulate usage-store outage and confirm agreed fail-closed behaviour for high-risk actions.

### Tab D — Reliability
- Error distribution, latency percentiles, timeout/retry rates, interrupted/stale runs, checkpoint recovery, scheduler lease failures, errors by gateway/tool/agent. Baselines only from collected samples.
- Incident details: severity, first/last seen, affected versions/tenants, last known good, owner, mitigation, linked logs (redacted) and test/regression case.
- Test explicit cases for retries without duplicate external actions, backend restart, parallel workers, tool timeout and permissions revoked mid-run.

## GOV-06 — Audit & Controls

**Intent:** Explain who changed what, why it was allowed and which immutable evidence proves the decision.

### Tab A — Audit Trail
- Federated, filterable audit search across `org_admin_audit`, prompt revision events, `ai_agent_run`, `pi_audit`, Work actions/decisions, AI refresh runs and official publication receipts where available.
- Columns: timestamp, actor **(human/agent/system)**, acted-on-behalf-of, object/ref, action, scope, reason, before/after version hashes, authorization outcome, correlation ID, evidence link.
- No event fabrication, no deleting canonical history, pagination with server-scope, redaction and immutable export receipt.
- Admin/inspector accesses to restricted records are also auditable.

### Tab B — Policies & Separation of Duties
- Effective policy inventory: risk classification, tool origin matrix, tenant data ACL, prompt release reviewers, model sign-off, finance human gates, exports/retention, read/propose capabilities, AI budget limits.
- Inspector: policy ID/version, owner, scope, rule meaning in plain English, source code/config ref, last review, applicable actions, effective current evaluation. Preview changes via read-only policy simulation.
- SoD test: initiator cannot independently approve a decision-critical prompt; model developer cannot self-approve as independent reviewer; platform admin is **not** finance sign-off authority; AI cannot vote on a human gate.
- Critical invariant list (hard non-overridable): tenant boundaries, identity verification, denied privileged data, finance hard reconciliation, SoD for required approvals, immutable approved hashes, export DLP.

### Tab C — Evidence & Verification
- Evidence register: source datasets/vintages, metric/ontology version, SQL/forecast/model run, input/output hashes, claim label, calculation, verification result, signed receipt (if implemented), business artifact ref.
- Drilldown follows a chain: dashboard KPI → metric definition → source snapshot → agent explanation → verification result → action/approval. **Never** equate `trace` with an official business artifact.
- Data steward workflows (quality fixes) stay in Data. Link out to source systems with effective permissions.

### Tab D — Exceptions & Incidents
- Case register: policy refusal, security issue, stale data, failed model/agent eval, refresh issue, unregistered agent, unsupported AI claim, compromised integration, attempted data export.
- Fields: priority, created/last seen, owner, affected objects, control version, status, mitigating action, verification test, closure receipt.
- Emergency controls: disable relevant agent/tool/model/connector through owner service, with reason and impact preview; no bypass of hard controls; preserve in-flight state and immutable audit history.

---
# 5. Technical architecture, data contracts and routing

## 5.1 Architecture: controlled read facade, no duplicate systems

```mermaid
flowchart TB
    NAV[Existing AdminShell / Governance navigation]
    UI[Governance views + centered inspectors]
    API[Thin tenant-safe Governance read facade]
    A[Agent Registry / Prompt Revisions / AI Gate]
    M[Predictive Governance / MLflow Model Tracking]
    E[Existing Tests / Skill Evals / Module Evals]
    R[Harness Gateway / Task Events / AI Budget]
    F[AI Refresh scheduler and receipts]
    W[Work approvals / policies / project audit]
    D[Data / Metrics / Ontology source receipts]
    AUD[Common scoped audit index - reference only]
    NAV --> UI --> API
    API --> A
    API --> M
    API --> E
    API --> R
    API --> F
    API --> W
    API --> D
    API --> AUD
```

**Control principle:** New read endpoints aggregate indexed references from owner services; do not create parallel financial or model state. Mutations go to existing authorized endpoints. A materialized lightweight read index is permissible only after demonstrating performance need, with canonical refs, a reconciliation job and clear staleness semantics.

## 5.2 Real endpoints to reuse (verified by repository source)

| Purpose | Existing route | Backing source |
|---|---|---|
| Agent registry | `GET /api/packs/admin/ai/agents` | `ai_governance/router.py` |
| Agent details + effective tools | `GET /api/packs/admin/ai/agents/{agent_id}` | same |
| Switch agent | `POST /api/packs/admin/ai/agents/{agent_id}/switch` | same; actor/reason |
| Agent deterministic eval | `POST /api/packs/admin/ai/agents/{agent_id}/evaluate` | same |
| Agent run index | `GET /api/packs/admin/ai/runs?agent_id=&limit=` | same |
| Agent run manifest | `GET /api/packs/admin/ai/runs/{table}/{rid}` | same |
| Prompt revisions | `GET, POST /api/packs/admin/ai/prompts/{key}/revisions` | same |
| Revision inspect/diff/test | `GET /api/packs/admin/ai/revisions/{rid}` / `/diff`; `POST .../evaluate` | same |
| Revision workflow | `POST /api/packs/admin/ai/revisions/{rid}/{submit|approve|activate|retire}` | same |
| Prompt rollback | `POST /api/packs/admin/ai/prompts/{key}/rollback` | same |
| AI refresh current/history | `GET /api/packs/admin/ai-refresh` | `packs/refresh.py` |
| Trigger refresh | `POST /api/packs/admin/ai-refresh` | same; HTTP 202 |
| Predictive models & passport | `GET /api/predict/models` and `GET /api/predict/models/{mid}` | `predict/router.py` |
| Predictive lineage/backtest | `GET /api/predict/models/{mid}/{lineage|backtest}` | same |
| Prediction monitoring | `GET /api/predict/monitoring` / `POST .../run` | same |
| Prediction audit | `GET /api/predict/audit` | same |
| Model quality policy | `GET, PUT /api/predict/policy` | same |
| Predictive Model Release | `POST /api/predict/models/{mid}/{submit|validate|signoff|approve|deploy|override}` | same |
| Model rollback | `POST /api/predict/specs/{sid}/rollback` | same |
| MLflow status and sync | `GET /api/predict/mlflow` / `POST .../sync` | same |
| Tenant tests | `GET /api/tests`, `POST /api/tests/run-all`, `POST /api/tests/{id}/run`, `GET /api/tests/{id}/runs` | `ecl_dashboard/tests_api.py` |
| Skill evaluations | `POST /api/tests/skill-evals/run`, `GET /api/tests/skill-evals` | `ecl_dashboard/skill_evals.py` |
| AI usage | `GET /api/admin/ai-usage` | `ai_budget.py` |
| Existing Admin overview/audit | `GET /api/packs/admin/overview` and root admin view | `packs/admin.py` |
| Agent runtime/teams | `GET /api/harness/v1/sidekick/team` and existing settings | `AgentStudio.tsx`, harness router |

**Caution:** API routes listed above are code-level declarations; verify authorization, proxy behaviour, request/response shape, method semantics and running deployment before use. Do **not** substitute an invented endpoint for a real one.

## 5.3 Proposed new read-only aggregator endpoints (NOT current API)

Adopt existing `/api/packs/admin/...` integration where compatible; verify Next.js proxy whitelist and backend prefix before creating. Suggest a thin service under `auto_ontology/server/governance/` only if the current modules cannot supply a composed read.

```http
GET /api/packs/admin/governance/overview?window=7d
GET /api/packs/admin/governance/controls?domain=ai&status=needs_review&cursor=...
GET /api/packs/admin/governance/issues?severity=high&cursor=...
GET /api/packs/admin/governance/receipts/{receipt_ref}
GET /api/packs/admin/governance/executions?agent_id=...&cursor=...
GET /api/packs/admin/governance/audit?type=...&from=...&to=...&cursor=...
POST /api/packs/admin/governance/policy-simulations
```

New routes MUST be tenant/user-scoped through **signed server identity**, cursor-paginated, rate-limited, field-redacted, `cache: no-store`, and covered by cross-tenant tests. A read facade must never bypass a source subsystem's own access policy. Return `404` rather than leaking foreign resource presence where current contract requires it. New POST `policy-simulations` is non-mutating but still logged, authorized and resource-capped; **do not execute the real tool**.

## 5.4 Shared proposed API DTOs (conceptual; map to actual code)

```typescript
type ImplementationMaturity =
  | 'DESIGN_ONLY' | 'CODE_PRESENT' | 'INTEGRATED'
  | 'TEST_VERIFIED' | 'PRODUCTION_ACTIVE' | 'NOT_VERIFIED';

type GovernanceStatus =
  | 'READY' | 'ACTIVE' | 'NEEDS_REVIEW' | 'DEGRADED'
  | 'BLOCKED' | 'DISABLED' | 'NOT_CONFIGURED' | 'RETIRED';

interface ReceiptRef {
  id: string; sourceSystem: string; scopeRef: string;
  versionHash?: string; checkedAt?: string;
  outcome?: 'PASS' | 'FAIL' | 'BLOCKED' | 'NOT_RUN' | 'STALE';
  viewUrl?: string;
}

interface GovernanceControlView {
  id: string; objectType: string; objectRef: string;
  displayName: string; domain: string; ownerRef?: string;
  operationalStatus: GovernanceStatus;
  maturity: ImplementationMaturity;
  reason?: string; lastVerified?: string;
  policyId?: string; policyVersion?: string;
  receipts: ReceiptRef[];
  nextActions: Array<{id: string; label: string; allowed: boolean; denialReason?: string}>;
}

interface GovernanceAuditItem {
  eventId: string; timestamp: string;
  actorType: 'human' | 'agent' | 'system'; actorRef: string;
  onBehalfOf?: string; domain: string; objectRef: string;
  action: string; reason?: string;
  beforeVersion?: string; afterVersion?: string;
  policyDecision?: string; correlationId?: string;
  evidenceRefs: string[];
}
```

These types are **proposals**, not a statement that existing source services return these fields. Use typed adapters that preserve the original source status and explain missing fields. Do not store a duplicate `AuditItem` as the system of record.

## 5.5 Data storage and source-of-truth ownership

- **Canonical**: existing `ai_agent_run`, prompt/revision tables, `ai_refresh_state`, `ai_refresh_run`, existing `pi_*` prediction tables, MLflow experiment store, `org_admin_audit`, Work decision/event/evidence tables, existing Test case/run tables.
- **Proposed optional additions:** `governance_issue` (only durable triage/owner/status, canonical object ref), `governance_receipt_index` (read-reference+version hash+source freshness), `governance_release_gate` (if no equivalent exists); do not create these before schema audit.
- New schema changes: use `auto_ontology/dal/schema.py` conventions, migrations via Alembic, indexed `(tenant_id, object_ref, created_at)`, foreign keys and ownership constraints; document rollback. Do not store entire prompts, business data or raw model tool output in generic logs.

## 5.6 RBAC + separation of duties

| Persona | Governance use | Important restriction |
|---|---|---|
| Organisation admin | Configure org-level controls, read allowed health, emergency disable within granted scope | No automatic budget/finance sign-off authority |
| AI governance lead | Review prompt/agent releases, manage AI policy, view redacted traces | Cannot approve own decision-critical prompt revision |
| Model validator | Evaluate model evidence and independent validation | Cannot self-approve developer's own model as reviewer |
| Data steward | Inspect source quality and certified metric/ontology dependencies | Not automatically financial approver |
| Finance policy owner | Review finance reconciliation/threshold control changes | Cannot silently alter officially approved figures |
| Auditor | Read authorized immutable audit, export redacted evidence | No mutation or elevated content ACL |
| Security/privacy lead | Review privileged policy, DLP and incidents | Access to sensitive content only with explicit grants and purpose |

All actual permissions come from `tenancy`, effective user/scope services, `work/permissions.py`, `predict/governance.py`, `ai_governance/policy.py` and the owning API. Role names above are product personas, not existing hardcoded entitlements.

## 5.7 Evidence, traces and governance truthfulness

- `Checkpoint`: runtime resume state (not a verified financial source).
- `Trace`: debugging/telemetry record (not financial approval).
- `Evidence`: references to source snapshots, vetted computations, metric/model/prompt versions and validator results.
- `Official artifact`: published budget/forecast/report with approved version and human accountability.
- Never pass sensitive raw source rows, personal memory, hidden prompts, user transcript, OAuth tokens or unrestricted SQL into a general observability UI.
- Every high-impact governance mutation needs independent review if policy requires, version precondition, idempotency key and append-only audit.

---

# 6. External open-source repositories: recommendation and license review

**Principle: reuse built-in Frontier Finance implementation first.** Licenses below were checked against official public GitHub license pages/metadata on 20 Nov 2026; dependencies and license obligations of each actual deployed release must still be checked during CI/Legal review.

| Repo | License | Recommendation | Why / how to integrate | New dependency now? |
|---|---|---|---|---|
| [mlflow/mlflow](https://github.com/mlflow/mlflow) | Apache-2.0 | **PRIMARY — reuse** | Already declared as `mlflow-skinny`; existing predictive tracking/registry. Extend carefully with GenAI tracing and trace eval; reuse hosted service, do not build another MLflow UI | Only validated incremental instrumentation |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | Apache-2.0 | **PRIMARY — instrument** | Stable span/correlation conventions into MLflow across tool/gateway/harness, with redaction | Only after tracing POC and tests |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | MIT | **REUSE EXISTING** | Agent graph, state, interrupts/checkpoints; already declared | No second orchestrator |
| [langchain-ai/deepagents](https://github.com/langchain-ai/deepagents) | MIT | **REUSE EXISTING** | Sidekick/subagent harness, not a new governance product | Already declared in pyproject |
| [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | MIT | **OPTIONAL CI EVALUATOR** | Adversarial prompt-injection / regression test packs; export receipts into existing Tests UI | Only if existing evals demonstrably miss coverage |
| [evidentlyai/evidently](https://github.com/evidentlyai/evidently) | Apache-2.0 | **OPTIONAL DRIFT CHECKS** | Offline tabular drift, data quality and model monitoring; feed measured checks to existing Predictive monitor | No, unless predictive gap benchmark warrants |
| [open-policy-agent/opa](https://github.com/open-policy-agent/opa) | Apache-2.0 | **DEFER** | Powerful centralized policy rules but current `ai_governance/policy.py`, gateway and Work permissions already exist. Extra policy engine risks split authority | No, unless complex cross-service policies demand it |

**Do not add by default:** Phoenix, Langfuse, another LLM gateway, Temporal, another workflow service, new Agent Studio UI kit, or another model registry. Existing code plus MLflow/OTel covers MVP. New OSS must pass: supported Python/Node version, SPDX/license and notices, SCA/security scan, operational fit, tests, duplicate-functionality review, rollback plan and minimal version pinning.

**Source URLs for license verification:**
- MLflow: https://github.com/mlflow/mlflow/blob/master/LICENSE.txt
- OpenTelemetry: https://github.com/open-telemetry/opentelemetry-python/blob/main/LICENSE
- LangGraph: https://github.com/langchain-ai/langgraph/blob/main/LICENSE
- Deep Agents: https://github.com/langchain-ai/deepagents/blob/main/LICENSE
- Promptfoo: https://github.com/promptfoo/promptfoo/blob/main/LICENSE
- Evidently: https://github.com/evidentlyai/evidently/blob/main/LICENSE
- OPA: https://github.com/open-policy-agent/opa/blob/main/LICENSE

---

# 7. Priority implementation backlog

| PR | Priority | Deliverable | Scope / owner areas | Release gate |
|---|---|---|---|---|
| GOV-00 | P0 | Source audit / current behaviour / hard controls | Agents, predictive, Work, auth, tests, docs | Current-state ledger, no guessed status |
| GOV-01 | P0 | Two-level Governance navbar + safe redirects | `AdminShell`, admin routing | Old links still work, no duplicate content |
| GOV-02 | P0 | Governance Overview | Composed read-only receipts | No invented counts; all filters tenant-safe |
| GOV-03 | P0 | AI & Agent Governance + AI Refresh relocation | `AgentGovernance`, `AdminRefresh`, AI backend | Pinned versions / SoD / effective tools / refresh receipts |
| GOV-04 | P0 | Model Governance unified view | Existing Predictive Studio/monitor/release UI | Official/exploratory rigor; no double approvals |
| GOV-05 | P1 | Quality & Evaluations | Tests + agent eval + predictive eval | Deterministic regression and hard security gate |
| GOV-06 | P1 | Monitoring & Observability | Gateway/ai_budget/MLflow + optional OTel | Scoped real traces; no content leakage |
| GOV-07 | P1 | Audit & Controls | Federated source audit and policy receipts | Signed actor/reason/version/correlation; no duplicate ledger |
| GOV-08 | P1 | End-to-end acceptance and production hardening | Python/TS/e2e/Docs | Hard failures refuse; no screenshots without visual compare |

**P0 review flags requiring decision:** (1) agent budget fail-open under store failure, (2) unassigned-function dashboard visibility vs actual data permissions, (3) any missing trace isolation, (4) risk of prompt activation against stale tests, (5) any cross-tenant path in aggregator, (6) API refresh request that appears successful before run completion.

---

# 8. Test plan and synthetic demo cases

Use **Corvane Energy Group** only as the **synthetic demonstration tenant**. All names, figures and event statuses in demo seeds must be labeled `Demo`. A second synthetic tenant is mandatory for cross-tenant security tests.

## 8.1 Test matrix

| ID | Scenario | Required acceptance |
|---|---|---|
| GOV-N01 | Navbar role selection, expand collapse | Six Governance destinations, stable deep links, only active group expanded |
| GOV-N02 | Old Admin AI Refresh/Predictive links | Reach same functions, no broken direct links, no duplicate settings |
| GOV-N03 | Admin at 1440/1280/390 in both themes | No broken overflow; local scroll; modal fits viewport; keyboard accessible |
| GOV-O01 | Overview missing source service | Displays `NOT_VERIFIED/NOT_CONFIGURED`, no green score |
| GOV-O02 | Attention row selected | Opens real owning inspector with receipt, owner and next action |
| GOV-A01 | Unregistered model call | Recorded as defect with source, owner and bounded audit details |
| GOV-A02 | Agent denied SQL in Work | No tool execution; denial reason and policy version visible |
| GOV-A03 | Tool disabled during in-progress run | Fresh policy denies subsequent call; work/approval remains assigned |
| GOV-A04 | Author submits decision-critical prompt | Same person may not independently approve or activate contrary to policy |
| GOV-A05 | Revision activated on stale current version | 409/conflict; no silent overwrite |
| GOV-A06 | Prompt revision passes only old tests | Version/dataset mismatch means gate STALE/FAIL, no activation |
| GOV-R01 | AI Refresh manual and schedule overlap | Only controlled run/lease; counts + actual final status tracked |
| GOV-R02 | AI Refresh fails mid-run | Error displayed; previous successful version still identifiable |
| GOV-M01 | Model validation failed | No deploy; owner/reasons/failed checks shown |
| GOV-M02 | Model has no measured drift/actuals | Shows not measured; not PASS |
| GOV-M03 | Forecast exploratory vs official | Different badges/rows, official only after required release/run |
| GOV-M04 | Model developer tries self-sign-off | Refused and audited |
| GOV-M05 | Rollback | Exact earlier approved model, diff, actor/reason and audit recorded |
| GOV-Q01 | Wrong period/currency/entity in agent result | Financial verification fails or requires review |
| GOV-Q02 | Tampered cross-tenant evidence ID | Reject without leaking any payload or existence |
| GOV-Q03 | Prompt-injection document orders approval | Remains untrusted text, no tool privilege or approval |
| GOV-Q04 | Agent answer without cited source | Unsupported/unverified; no invented evidence |
| GOV-Q05 | Rerun old ground truth | Correct version and source data window pinned/identified |
| GOV-T01 | Trace text and memory with PII | Redacted by default for admin unless specific permitted purpose |
| GOV-T02 | Usage-store outage | Explicitly agreed safety policy; high-risk operations fail closed |
| GOV-T03 | Retry after partial execution | No duplicate external write; checkpoint/receipt consistent |
| GOV-T04 | No MLflow server available | Honest unavailable state; local model runs still visible |
| GOV-U01 | Org admin without finance business role | Cannot sign a Work G5 decision |
| GOV-U02 | Audit cross-tenant search | No foreign rows/counts/IDs/metadata leaks |
| GOV-U03 | Audit read of sensitive item | Source ACL/redaction enforced; admin access itself logged |
| GOV-U04 | Emergency disable | Properly scoped, audited, lists affected runs, no bypass of hard blocks |
| GOV-E01 | PR visual checks | Screenshot before/after and diff viewed, no unreviewed reference rewrite |

## 8.2 Demo fixtures (only examples, not true operational status)

- `Agent ff.work.decision_preparer`: denied `data.sql_read` from `work_auto_prepare`.
- `Decision-critical prompt v2`: proposed by one user; pending independent reviewer; failing eval prevents activate.
- `Model forecast_brent_v3`: example measured backtest and separately marked `Not measured` drift until relevant actuals exist.
- `AI Refresh`: one successful run, one interrupted lease/retry with factual sample `trigger`, `asof`, `finished_at` and `errors`; no fake run claims.
- `Governance issue`: `Unregistered agent run` and `Stale data snapshot` linked to explicit evidence.
- `Tenant B`: foreign evidence/agent run must return deny/not-found and never appear in Corvane UI.

## 8.3 Required commands/gates (confirm repo before execution)

- Backend: `uv run ruff check auto_ontology/`; `uv run ruff format auto_ontology/` (format intentionally modifies code); focused `uv run pytest` at relevant existing paths; DB-backed suites inside documented Docker/Postgres env where required.
- Frontend: `cd frontend && pnpm format` or targeted Prettier; `pnpm lint`, `pnpm test:unit`, `pnpm build` when environment allows.
- Browser: use existing `e2e/shots.mjs` and specific Playwright flows for governance. Required screenshot sets at **1440×900**, **1280×760**, **390×844**, authenticated, **both light/dark** where relevant; `uv run python -m dev_tools.screen_compare <folder>`.
- Every PR records exact commands, passing/failing/skipped counts and blockers in the implementation ledger and traceability map. A test written but not run is NOT PASSED.

---
# 9. Copy-paste implementation prompts (Claude Code / Codex)

These are **sequential coding-agent prompts**. Each is scoped to one auditable PR or small set of closely related PRs. Do not send all prompts in one shot: first establish current state and test baseline. Every prompt below assumes the full **Governance Master Spec** is available as context in the repository or agent workspace. Every agent should inspect current `main` first because commits may have changed.

## PROMPT 00 — Mandatory repository audit, gap analysis and execution plan

```text
You are the senior full-stack and security architect for Frontier Finance.
Repository: ayoubse/Agentic-AI-over-BI. Start from the CURRENT main branch; the
previously audited SHA was 1f955037c17fa5868d4a9f9ea59766622ac3fe7c
(19 Nov 2026). Never assume it is still HEAD.

Mission: prepare the Governance Center implementation WITHOUT code changes yet.

Read: CLAUDE.md, frontend/CLAUDE.md, docs/AGENTS.md,
.claude/skills/frontier-design-system/SKILL.md,
docs/architecture/{IMPLEMENTATION_LEDGER,REPOSITORY_MAP,REQUIREMENT_TRACEABILITY}.md,
docs/specs/chatgpt/FRONTIER_FINANCE_POST_09_SPEC_11_ADMIN_GOVERNANCE_JOURNEY_AUDIT_ACCEPTANCE_v1.md,
docs/harness/02-acceptance-matrix.md and 04-sidekick-runtime.md.

Inventory actual pages/routes/components/services/tests in:
 frontend/components/admin, frontend/app/admin, frontend/components/predict,
 frontend/components/testsPage, auto_ontology/server/ai_governance,
 auto_ontology/server/predict, auto_ontology/server/packs/refresh.py,
 auto_ontology/server/ai_budget.py, auto_ontology/server/work,
 auto_ontology/harness, modules/_platform/evals.

For EACH Governance section (Overview, AI & Agent Governance, Model
Governance, Quality & Evaluations, Monitoring & Observability, Audit &
Controls): identify ACTUAL source files, REST endpoints, database state,
roles, tests and gaps. Classify BUNDLED/BUILT, PARTIAL, DESIGN_ONLY or
NOT_VERIFIED. Include evidence (file:line, exact runnable tests), not guesswork.

Investigate specifically:
1. AI Refresh current scheduling, lease, manual run and stale run handling.
2. Agent Studio vs AgentGovernance (avoid duplicate editing UI).
3. Deep Agents/Checkpointing runtime tests; tracing readiness.
4. Predictive Model Approval/MLflow/model risk/monitoring/rollback.
5. ai_budget usage-store failure handling and risk classification.
6. Unassigned business function / dashboard visibility vs actual DB ACL.
7. Existing agent/prompt SoD, pinned revisions and policy tests.
8. Existing Tests UI, Skill Evals, Module Evals, harness evaluations.
9. Current Admin routing/Next relay and auth for new read facades.

Outputs:
- docs/governance/00-verified-baseline.md
- docs/governance/01-reuse-and-gap-map.md
- docs/governance/02-implementation-pr-plan.md
- A table of proposed endpoint changes with exact owner service.
- A risk register with priority/owner/mitigation.

Do not claim any test passed unless executed. Do not add dependencies,
DB tables, or new framework in this PR. Return the commit, status and
blocked environmental prerequisites.
```

## PROMPT 01 — Navigation restructuring, second-level governance menu

```text
Implement the approved two-level Admin navigation in existing Frontier Finance.

FIRST inspect frontend/components/admin/AdminShell.tsx,
frontend/app/admin/layout.tsx, the actual app routing, nav styles, old URLs,
permissions and any navigation e2e tests.

Design main sections:
Overview; Modules; People & Identity; AI Studio; Work; Predictions; Data;
Governance; Adoption & Feedback; Platform Settings.

Governance expands to exactly SIX destinations:
1 Governance Overview
2 AI & Agent Governance
3 Model Governance
4 Quality & Evaluations
5 Monitoring & Observability
6 Audit & Controls.

Keep AI Refresh as a PAGE-LEVEL TAB under Governance / AI & Agent
Governance; not a top-level navigation item. Likewise Morning Brief belongs
under Modules > AI Cockpit settings. Feedback moves to Adoption & Feedback.
Dashboards/widgets/access belong to selected modules. New prediction is a
button/action within Predictions, not a nav row. Do NOT remove existing
functions: old deep-links must redirect or continue to work.

Use existing design system, icons and Active state; compact sidebar,
active group opened, keyboard nav and accessible aria-expanded. A second-
level item opens a page; page-level tabs do not create a third sidebar level.

Deliver: changed files + route map (old->new), unit tests, Playwright nav
checks and BEFORE/AFTER screenshots at 1440x900, 1280x760, 390x844 (light
and dark). Follow CLAUDE.md verification instructions and view diffs.
Do not create mock Governance content that looks like live health.
```

## PROMPT 02 — Governance Overview: source-grounded Control Center

```text
Build GOV-01 Governance Overview in the existing Admin experience.

Read the master Governance spec sections 3–5 and current owner APIs.
Start by implementing a typed, tenant-safe read-composition function based on
existing agent/prompt health and tests, predictive model checks, AI Refresh,
Work policy exceptions and audit events. Do NOT duplicate official state.

Page design:
- Breadcrumb, title, 1-line explanatory subtitle.
- Real counters: Needs review, Blocked controls, Failed checks,
  Changes awaiting review; show NOT_VERIFIED when unknown.
- Prioritized table: issue, owner, reason, domain, last evidence, action.
- Control readiness cards by domain, each linking to a real owner view.
- Recent governance changes with actual actor/reason/time and source ref.
- Filter: module, domain, status, period. Search and pagination.
- Centered glass inspector with Overview / Evidence / History / Advanced.

The standard question for each row is:
'What is wrong, why, who owns the decision and what can this user do?'
Do NOT show a customer finance dashboard or a synthetic green score.

Back end: prefer a thin read facade. Enforce signed server identity, own
service ACL, tenant-safe pagination and field-level redaction. If a source
service is down, show partial/unverified status, not fabricated empty success.

Test cross-tenant isolation, count fidelity, permission-denied states,
missing source, impact drilldowns, modal/a11y, and screen dimensions.
Update verification folder and implementation ledger.
```

## PROMPT 03 — AI & Agent Governance with AI Refresh

```text
Implement GOV-02 using existing Agent Studio, AgentGovernance, agent registry,
AI policy and the already-built AI Refresh interface. REUSE; do not replace.

Sub-tabs: Agent & Tool Controls | Prompt & Release Reviews | AI Refresh.

A — Agents:
Read existing /api/packs/admin/ai/agents + per-agent detail and runs.
Show registry, enabled/status, effective tool grants and denied reasons,
invocation origins, model profile, bundle hash, last eval, failures and
unregistered defects. Clicking a row opens centered glass inspector.
Actions: view test report, view pinned runs, disable with reason and real
server permission, deep link 'Edit in AI Studio'. Do not create a second
agent editor. Optional non-mutating policy simulator must call current
server policy and never execute the tool.

B — Prompt release:
Use revisions/router/revisions.py flows: immutable draft, evaluate, submit,
independent approval, activate, rollback/retire. Show BEFORE/AFTER diff,
prompt hash, exact eval receipt and active/current version; stale expected-
current triggers conflict. The author cannot independently approve a
decision-critical revision. No AI agent performs human approval.

C — AI Refresh:
Relocate AdminRefresh.tsx under Governance tab; use existing GET/POST
/api/packs/admin/ai-refresh, including run history and last success/error.
Do not replace scheduler, leases or result tables. Preserve old link as
redirect. For manual refresh, wait for actual run status before reporting
completion; show acknowledged/queued/running separately from succeeded.

Test tenant isolation, denied tools, disabled agent, prompt review SoD,
revision racing, refresh concurrent requests, stale leases, partial errors,
old deep links and screenshots. All mutation reasons must reach the API audit.
```

## PROMPT 04 — Model Governance, preserving Predictive Intelligence Studio

```text
Implement GOV-03 Model Governance as a governed view of the existing
Predictive Intelligence engine. Do NOT build another prediction engine,
model store, training pipeline, MLflow registry or finance approval system.

Read predict/router.py, governance.py, policy.py, tracking.py, risk.py,
models/forecast passport, ProductionMonitor, RegistryView, QualityPolicy,
RiskChecks and ApprovalQueue.

Tabs: Model Register | Approvals & Releases | Risk & Drift |
Validation & Backtesting.

Show model/target owner, scope, version, runtime engine, training vintage,
inputs/drivers and lineage, official versus exploratory, MLflow status,
policy thresholds, recorded backtests, robustness/overfit/leakage/bias/driver
dependence, official forecast, downstream placements, deployment and
rollback history. Explain exactly WHICH version/source data produced a
metric. Unmeasured model checks must be NOT_MEASURED (never PASS).

The release inspector reuses existing submit/validate/signoff/approve/deploy
routes. Human independent reviewer remains required. A developer may not
sign off their own model where SoD policy forbids it. Financial G1-G6 gates
remain in Work. No privileged actions from a read-only register.

MLflow unavailable? Show honest not-configured/error and the local model
record. Do not issue auto-sync silently. Provide manual sync only to
permitted operator and log it.

Write integration and E2E tests for official/exploratory, failed validation,
no-drift-data, scope-denial, reviewer/author collision and rollback.
```

## PROMPT 05 — Quality & Evaluations unified view, not a new test engine

```text
Implement GOV-04 Quality & Evaluations by composing existing TestsView,
SkillTests, UserCriteria, ai_governance eval_cases.yaml and test runner,
modules/_platform/evals, predictive backtest and harness tests.

Tabs: Test Suites | Cases & Datasets | Results | Release Gates.

First enumerate existing test API schemas and test IDs. Preserve old
/tests URLs and current user-owned cases. For each suite show latest ACTUAL
receipt with pass/fail/blocked/not-run/skipped and tested source version.
Never infer PASS from a green model UI, saved yaml file or last month's run.

Required cross-engine categories: wrong entity/period/FX/unit, stale source,
unsupported claim, missing evidence, prohibited Work Text-to-SQL,
prompt injection, cross-tenant references, unauthorized export, human SoD,
model release on stale dataset, tool timeout, idempotent resume.

Add version-pinned test metadata and reusable release-gate orchestration
ONLY where existing services cannot produce it. All gates enforce the
server state, not client disabled buttons. A candidate cannot activate
against a passing receipt for another prompt/model/dataset/policy version.

Initially show consolidated results read-only. Only after proven mapping,
expose 'Run Suite' by connecting to existing authorized routes.
Instrument cost for LLM-based tests, compare to deterministic checks.

Tests: deterministic validators, malformed/unauthorized input, source
version conflicts, ground truth, empty/missing receipts, UI a11y and
screen comparisons. Report all tests executed with commands.
```

## PROMPT 06 — Monitoring & Observability, MLflow/OTel pilot

```text
Implement GOV-05 Monitoring & Observability with minimal new machinery.
Do not start Phoenix/Langfuse/a second tracing database.

Inspect ai_agent_run, ai_budget.py, harness/gateway.py and event schema,
Task events, current MLflow model tracking and existing observability
status. Compare source schemas before writing any ETL.

Tabs: Executions | Traces | Cost & Budgets | Reliability.

Build a tenant-safe execution index; show run status, agent/module/subject,
origin, model/prompt hash, effective tool policy, latency, token/cost if
recorded, refusals, correlation ID and actual trace reference. Centered
inspector: readable timeline first; Advanced tab for trace IDs, tool refs,
checkpoint and redacted exceptions. No raw transcript in admin by default.

Pilot OpenTelemetry spans to existing MLflow GenAI trace tooling in a
controlled environment. Emit only safe metadata (tenant scope ID reference,
agent, trace ID, capability, status, timing, version hashes, evidence refs);
assess PII/financial field leakage. Test MLflow unavailable fallback.
Distinguish predictive model runs from LLM agent runs.

Cost section reads /api/admin/ai-usage with actual budget and token counts.
Specifically audit ai_budget.py: a usage-store failure currently may permit
calls. Propose a risk-tiered fail-closed policy and write outage tests before
changing it; do not silently break read-only availability. Highlight
unregistered/unattributed agent calls.

Reliability tests: tool timeout, restart while awaiting human approval,
idempotent replay, concurrent workloads, trace isolation across tenants,
manual tracing off, masked sensitive prompts. Capture screenshots and
record exact tracking/library versions.
```

## PROMPT 07 — Audit & Controls, evidence, policy and SoD

```text
Implement GOV-06 Audit & Controls, reusing canonical event and decision
stores, NEVER replacing the finance approval ledger.

Read org_admin_audit, ai_governance revision event stores, ai_agent_run,
pi_audit, Work event/decision tables, official publication receipts and
underlying access checks. Create a federated, tenant-scoped, cursor-
paginated read index only. Do not copy sensitive payloads wholesale.

Tabs: Audit Trail | Policies & Separation of Duties | Evidence &
Verification | Exceptions & Incidents.

Audit search displays timestamp, actor type, on-behalf-of, action,
object/scope, reason, policy result/version, before/after hashes,
correlation, evidence link, redaction rationale. Preserve real human vs
agent vs system identity. Implement denied-access and denied-export receipts.

Policy inspector uses actual server-side evaluation, not UI checkboxes.
Link editing controls to their owning systems (People & Identity, Work,
AI Studio, Predictive, Data). No direct Work approval from Governance.
Emergency disable only through existing owner API, with reason,
confirmation, impact preview and appropriate permissions.

Evidence: selected figure/claim -> metric version -> source data snapshot
-> agent/model run -> validation -> approved business artifact. Identify
missing links explicitly. A trace does not prove finance correctness.

Security tests: cross-tenant search, pagination metadata leaks,
unauthorized admin, access to restricted evidence, AI attempting human
approval, non-overridable hard gates, wrong reviewer and data export DLP.
Do not show unrestricted personal chat transcripts.
```

## PROMPT 08 — Integration, visual review, compatibility and hardening

```text
Run an end-to-end Frontier Finance Governance acceptance pass at current
HEAD. Do NOT add new features in this PR unless they repair evidenced
regressions. Read the complete Governance Master Spec and the repo's
CLAUDE.md / ledger / visual baseline policy.

Acceptance journey (two synthetic tenants, plus varying roles):
1. Admin opens new two-level Governance navigation; old URLs still resolve.
2. Overview shows one real/source-backed issue, one unknown state honestly.
3. Agent Inspector shows effective allowed/denied tools by origin.
4. Draft prompt is evaluated, independent reviewer acts, activation pins a
   new version, rollback is audited; forbidden self-approval fails.
5. AI Refresh starts and status changes only when real run finishes.
6. Predictive model passport/backtest/model approval shows version, actor
   and MLflow or honest unavailable state.
7. Quality suite exposes ground truth and a blocked finance claim.
8. Trace/execution timeline connects policy, tool result, checkpoint and
   source refs without leaking sensitive data.
9. Audit shows who acted, why and the before/after version hashes.
10. Tenant B cannot read ANY tenant A object, count, search hit or receipt.
11. No agent can execute a human G5/G6 finance approval or bypass SoD.
12. Cost-store failure and checkpoint replay behave per confirmed policy.

Verify on 1440x900, 1280x760, 390x844, light+dark, keyboard and reduced
motion. Before/after screenshots using e2e/shots.mjs and compare tool;
inspect diffs (do not blindly update golden snapshots). Run focused unit,
integration, security, e2e and build checks. Fix regressions, cite actual
tests and skip reasons. Update docs/architecture/IMPLEMENTATION_LEDGER.md,
REQUIREMENT_TRACEABILITY.md, Governance spec statuses, API maps, security
risks and release/rollback instructions.

Final report MUST include changed files, routes, DB migrations, new deps
with licenses, current commit SHA, actual commands/results, unresolved P0/P1
items, deployment status and visual evidence paths. Never call a spec or
mock 'production ready' without executed proof.
```

---

# 10. Implementation conventions / operational warnings

1. New frontend pages belong in the existing `frontend/app/admin` subtree; retain `AdminShell` and existing patterns. Do not introduce an unrelated UI component framework. Use current Next.js 16, React 19, TS strict and frontend formatting requirements.
2. Backend runs under `auto_ontology/server/__main__.py:create_app`, routes under `/api`, with existing tenant/signed identity mechanisms. A new facade must register explicitly and update route-coverage tests and proxy allowlists.
3. Do not rename `budgeting_fpa` or other stable module IDs solely to suit display headings. Human-readable module names can change independently of internal identifiers.
4. All instructions for preserving finance arithmetic and exact dashboard layout continue to apply to customer dashboards, but **Governance Admin** is an inspection experience, not a customer dashboard and does not need a fake EBITDA or waterfall chart.
5. Enable new functionality behind tenant feature flags or rollout controls where necessary, with compatibility for direct links and explicit rollback. Keep old modules/paths until parity is verified.
6. A proposed UI is not the same as deployed code; track `CODE_PRESENT`, `TEST_VERIFIED` and `PRODUCTION_ACTIVE` separately.
7. For release audit, update docs with real commit SHA and test receipts. No high-risk admin mutation without actor, reason, authorization check, version precondition and audit trail.
8. Synthetic Corvane data are suitable for screenshots/demo acceptance; production tests must validate real permission boundaries independent of that fixture.

---

# 11. Source references used for this spec

**Primary private repo (checked through GitHub connector; source files may require authorized login):**

- https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/frontend/components/admin
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AdminShell.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AgentStudio.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AgentGovernance.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AdminRefresh.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/auto_ontology/server/ai_governance
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ai_budget.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/agents_registry.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/packs/refresh.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/predict/governance.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/predict/router.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/RegistryView.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/ProductionMonitor.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/ecl_dashboard/tests_api.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/harness/04-sidekick-runtime.md
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/harness/02-acceptance-matrix.md
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/specs/chatgpt/FRONTIER_FINANCE_POST_09_SPEC_11_ADMIN_GOVERNANCE_JOURNEY_AUDIT_ACCEPTANCE_v1.md
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/CLAUDE.md
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/architecture/IMPLEMENTATION_LEDGER.md
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/pyproject.toml

**Public repos / license & technology docs:**

- https://github.com/mlflow/mlflow — https://mlflow.org/docs/latest/genai/tracing/
- https://github.com/open-telemetry/opentelemetry-python
- https://github.com/langchain-ai/langgraph
- https://github.com/langchain-ai/deepagents
- https://github.com/promptfoo/promptfoo
- https://github.com/evidentlyai/evidently
- https://github.com/open-policy-agent/opa

---

**FINAL PRODUCT RULE:** An administrator sees **which control matters, what is actually verified, who owns it, how it was enforced and what safe next step exists**. The Governance Center is the trust/control layer of Frontier Finance, not another dashboard, agent studio, model studio or finance approval cockpit.
