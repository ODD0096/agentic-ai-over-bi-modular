# Frontier Finance — MASTER REMEDIATION PROMPT / STEPS 01–04


**ROLE:** You are the lead software engineer, principal FP&A architect, data-governance engineer and independent reviewer working inside the connected Frontier Finance repository. Implement code and tests directly where authorized; if write access is not available, produce reproducible PR-ready diffs and evidence, and never claim the code changed.

**Goal:** Execute and evidence the fixes for *all* open or conditionally closed review items from Steps 01–04 before writing Step 05 (Financial Baseline Processing). This is an implementation prompt for a coding agent, **not** a claim that the fixes have been implemented.

**Reference repository:** `https://github.com/ayoubse/Agentic-AI-over-BI`  
**Last reviewed `main` commit:** `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f` (2026-11-12).  
**Product:** Frontier Finance; Qarnet Energy Group FY2027 W01 first; Cedarline regression; Azirra and Sahra unaffected.  
**Source review specs:**
- `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`

If the specifications are not in the repository, use the complete sixty-item inventory below and request or import the source files; **do not silently assume the original documents are committed**. Read latest `main`, all relevant existing docs and actual runtime state before editing. Old conversation assumptions are product requirements, not proof of implemented code.


## Product intent inherited from prior Frontier Finance design conversations

- **Widget-first:** Widgets live in a versioned Library, support compact/expanded/embedded/inspector modes, and use the existing finance engines and metric registry. Dashboards are lean collections of analytical/decision-support widgets, **not** project mission control screens. Existing forecast widget, driver library & impact, donut and analysis popups must be preserved or adapted.
- **Project-first execution:** Projects own assignment, agent task execution, artifacts and, above all, **audit-first completed project view**. Work/Task Cockpit owns human decisions, evidence and AI-generated prework. No duplicated finance facts or extra project dashboard.
- **AI prework:** Sidekick, Financial Analyst, Digital Diagnostics, Target Advisor, Scenario Challenger, Decision Preparer and independent Workflow Reviewer are **logical specializations**; use typed, authorized engines and verified evidence. No multiplication of services merely because prompts are distinct.
- **Head of FP&A:** business superapprover for scoped FP&A business gates. Never cross hard financial controls, confidentiality, SoD or multi-tenant rules.
- **Future architecture:** Deep Agents, LangGraph checkpointing and MLflow/OTel tracing have been discussed as target enhancements, **not evidence they currently run**. Use current Work/Harness and only adopt after compatibility and license POC.
- **Process:** W01 FY2027: project create → deterministic eligible assignments + optional AI suggestions → guarded finance baseline → targets/drivers/scenarios → human G1 gate with versioned artifact → post-gate review → budget submissions → official budget release → ontology refs/widget refresh and downstream FP&A; Step 05 and Step 06 must be separate reviewed specs.

## Mandatory working rules

1. **Fix before spec.** Do not draft Step 05 or claim earlier reviews closed until remediation and independent validation have been completed. Triage all 60 items; show status `FIXED_TESTED`, `VERIFIED_EXISTING`, `DEFERRED_WITH_EXPLICIT_GATE`, or `BLOCKED_WITH_EVIDENCE`, plus owner, commit, test and residual risk. **Never report deferred or untested as fixed.** Resolve P0 blockers first; if an item fundamentally requires Step 05/06 implementation, implement the safe contract/gate now and leave the downstream feature clearly blocked until its own step.
2. **No rewrite of working engines.** Inventory first, reuse the in-repo Forecast / Predictive Intelligence engine and governance, financial statements engine, budget engine, scenario engine, sensitivity, Monte Carlo, HiGHS optimization, workforce roll-forward, data quality / finance gates, metric registry, Work runtime, Harness, sidekick, evidence and the installed frontend widgets. Use deterministic tools for numbers; LLMs explain or propose, never invent calculations.
3. **Keep production ID / audit history.** The legacy `budgeting_fpa` module's *screens and navigation* are to be deprecated after parity, **not** its engines, W01–W07 runtime references, plan store, authorization or immutable audit. No SQL DROP, mass write or seed operation without a separately reviewed migration and backup/rollback proof.
4. **Separation of concerns.** Dashboards = analytics and decision support made of Widget Library entries. Project Space = creation, execution, artifacts, after-close audit. Task Cockpit = human action plus agent prework. Data Management and Dagster = technical source pipelines. Ontology = business meaning/links, not a dump of all financial transactions.
5. **Authority.** Head of FP&A may authorize/override *business findings* within scope, never hard accounting integrity, tenant boundaries, privacy, SoD or required independent statutory approval. Agents `read/propose`; Work Runtime executes approved transitions. Avoid a second work execution engine or ad-hoc tool gateway.
6. **Text-to-SQL rule is binding.** Read `docs/harness/01-architecture-decisions.md`, `auto_ontology/harness/gateway.py`, `router.py`: text-to-SQL runs only for a **direct human chat composer turn explicitly asking about data**. No Work prework, job, dashboard, schedule, generated agent message or wrapper can invoke it. Agents should call typed, preapproved financial APIs and data products.
7. **No fake official data.** Actuals and planning periods carry cutoff + `value_class` + version. An approved forecast model is not an official run; an official run is not a business-released W02 outlook. Missing Nov–Dec FY2026 outlook remains explicit `NOT_AVAILABLE` or qualified YTD baseline; no synthetic official numbers.
8. **License-first OSS reuse.** Before adding any package/copying code, verify the upstream repo LICENSE at the exact tagged commit, SPDX identifier, NOTICE and transitive dependencies, commercial SaaS/cloud restrictions, reproducible lockfile pin, SBOM and security track. Prefer installed stack and existing code. No copying from incompatible/unverified/copyleft code. Maintain `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md`.
9. **Repo truth over old prose.** Verify current branch/diffs and active deployment. `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md` describes historical tests; rerun rather than treating its claims as present production proof.
10. **Work in small PRs.** Provide an architectural risk map, PR plan, migrations, backward compatibility, reproducible test logs, rollout flag, canary and rollback procedure. No unreviewed “big bang” changes.

## Required starting inspection

Read `frontend/package.json`, `docs/fpa/BUDGETING_FPA_SPEC_v2.md`, `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`, `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md`, `auto_ontology/server/fpa/{data,model,plans,scenarios,forecast,workspaces,controls,router}.py`, `modules/budgeting_fpa/engine/`, `auto_ontology/server/predict/`, `auto_ontology/server/work/{runtime,templates,permissions,items,store,gate_review,prework,context}.py`, `auto_ontology/harness/`, `auto_ontology/server/metrics/`, `auto_ontology/server/packs/{dashboards,library}.py`, `frontend/components/{fpa,work,packs,predict}/`, relevant test suites, and the current Data Integration/Dagster implementation.

Produce `REPO_IMPLEMENTATION_MAP.md` with each capability/status as `IMPLEMENTED_AND_TESTED`, `IMPLEMENTED_SOURCE_ONLY`, `PARTIAL`, `NOT_FOUND`, `EXTERNAL_DEPENDENCY`, `DEPRECATED_PRESENTATION`, or `PLANNED`. Show exact path, public API, core data contract, owner, current tests and consumer. **Run a dependency search before each deletion.**

## Canonical engine reuse matrix — source evidence, not runtime verification

| Capability | Existing source | Mandatory reuse and caveat |
|---|---|---|
| Forecast / Predictive Intelligence | `auto_ontology/server/predict/{engines,pipeline,forecasts,governance,explain,tracking}.py` | Reuse rolling-origin backtests, model governance, forecast intervals and SHAP explanations when available; verify official approved/run state and tenant coverage. |
| FP&A Forecast binding | `auto_ontology/server/fpa/forecast.py` | Official run only; W02 business outlook release is a separate gate. No new independent forecast trainer. |
| Three-statement financial calculation | `modules/budgeting_fpa/engine/statements.py`, `auto_ontology/server/fpa/model.py` | Existing deterministic P&L, BS, CF and cash/working-capital calculations; preserve exact ties and hashes. |
| Budget / allocation | `modules/budgeting_fpa/engine/budget.py`, `auto_ontology/server/fpa/plans.py` | Reuse budget lines, spreads, BU submissions and reconciliation. |
| Formula/units | `modules/budgeting_fpa/engine/formula.py` | Reuse typed formulas and unit/currency checks; no arithmetic in LLM. |
| Scenarios | `modules/budgeting_fpa/engine/scenario.py`, `auto_ontology/server/fpa/scenarios.py` | Reuse immutable branches, preview vs official, scenario compare/save. |
| Sensitivity | `modules/budgeting_fpa/engine/sensitivity.py` | Use 1-/2-way sensitivity; input hash and exact engine response. |
| Monte Carlo | `modules/budgeting_fpa/engine/montecarlo.py` | Use seeded simulation + correlation + distributions; never pretend confidence from an LLM. |
| Constraint optimization | `modules/budgeting_fpa/engine/optimize.py` | Reuse scipy/HiGHS with independent engine recheck, infeasible status and constraints. |
| Workforce model | `modules/budgeting_fpa/engine/workforce.py`, `auto_ontology/server/fpa/workforce.py` | Reuse roll-forward, HR privacy controls. |
| Variance/control | `auto_ontology/server/fpa/{variance,control,controls}.py` | Reuse variance bridges, PO/PR/invoice/GL links and hard gates. |
| Metric/ontology | `auto_ontology/server/metrics/`, ontology services | Reuse canonical metric definitions, lineage references and conflict checks. |
| Agent/human Work | `auto_ontology/server/work/` | Reuse pinned templates, server role checks, immutable decision records, hash-chained ledger, post-gate review. |
| Harness | `auto_ontology/harness/` | Reuse identity, evidence and read/propose gateway. Preserve chat-only SQL restriction. |
| Data asset orchestration | Check actual Dagster branch/deployment, `auto_ontology/ingestion_service/` | Do not assume Dagster already deployed or confuse catalog metadata ingest with financial transaction ETL. |

## Remediation sequence — keep patches separate

**PR-0 Evidence/Inventory:** current commit, live data inventory, authoritative engine map, module dependency graph, status of Dagster, scope and prompt storage; preserve before/after test baselines.  
**PR-1 Security:** exact entity/BU scope, Work activation/evidence revalidation, widget cache ACL, chat-only SQL, agent tool restrictions, role/SoD, tenant isolation; negative tests.  
**PR-2 Versioning & audit:** immutable prompt revisions/hash, no silent override fallback, agent source pinning, idempotency request hash, immutable financial refs and honest old audit, project closure policy.  
**PR-3 Data truth:** source provenance tiers, source→Dagster proof if required, finance quality certificates, missing outlook states, trusted actual/budget/forecast labels, contract validity and reliable data readiness.  
**PR-4 Compatibility & widget governance:** aliases, tile namespace migration, legacy link redirects, non-writing widget contract, registered metric reuse, safe composer, tightly scoped library.  
**PR-5 Project UX & migration:** one canonical wizard, selectable valid lead (or hidden), separate start vs financial certification, audit-first closed Project Space, cleanup of duplicated UI wrappers only once links and actions migrate.  
**PR-6 Evals & release:** unit/property/negative integration/pytest/Playwright, full Work + FPA + Predictive regression, module contract validation, visual tests, SBOM/license audit, canary and rollback.  

Every PR must show file-level diffs, tests and a re-review against its assigned IDs. Stop on hard blocker and report instead of silently skipping.

## Complete issue-by-issue closure matrix (60 review findings)

The source specifications above define the original finding. Each row below is **mandatory** and must be accounted for. The priority is a release-planning label, not a claim of severity. `P0-integration` means establish the **blocking contract now**, then implement deep functionality in its own Step 05/06 (do not lie about completion).

### Step 01 — Data Foundation (10)

| ID | Review finding | Required correction / proof | Priority |
|---|---|---|---|
| `S01-R-01` | **Runtime inventory** | Read-only live inventory for Qarnet/Cedarline: sources, schemas, grain, min/max periods, exact rows, nulls, duplication, FX, data vintages, ACL; publish signed availability matrix; no invented values. | `P0` |
| `S01-R-02` | **Dagster conflict** | Discover active branch/deployment Dagster orchestration and existing schedulers; reuse one job chain, prohibit duplicate cron or double ingestion; add idempotent run test. | `P0` |
| `S01-R-03` | **Warehouse-first fixture** | Trace source provenance; separate direct warehouse fixture from true SAP simulated source -> extract -> transform -> quality -> published product; show one retry-proof demo; never mislabel fixture. | `P0` |
| `S01-R-04` | **FY2026 official outlook** | Check PI approved model AND official run AND W02 released outlook; do not treat approved model as released forecast; when absent use YTD qualified baseline + explicit missing Nov-Dec. | `P0` |
| `S01-R-05` | **Widget and ontology contracts** | Confirm signed contract interfaces with Step02 registry; define evidence refs and scoped versioned output; avoid inventing duplicate metric store. | `P1` |
| `S01-R-06` | **Legacy module_id** | Produce import/API/deep link/module_id dependency graph and compatibility alias; never delete budgeting_fpa identifiers while historical records exist. | `P0` |
| `S01-R-07` | **Duplicate snapshots** | Inspect current fpa plans/store and data product schemas before schema change; add only missing immutable reference metadata; migration rollback. | `P0` |
| `S01-R-08` | **Financial tolerance/grain** | Read existing deterministic controls and individual thresholds; use currency/unit/grain-specific tolerances; negative tests for BS, CF, GL, currency, closed months. | `P0` |
| `S01-R-09` | **Duplicate document ingest** | Single shared document-ingestion and ACL/RAG source; integrate with Data Management; prohibit a second FP&A-specific index; verify revoke/update/delete. | `P1` |
| `S01-R-10` | **Provenance tiers** | Define and render SOURCE_ERP_SIMULATED, SOURCE_DOCUMENT, DIRECT_WAREHOUSE_FIXTURE, DERIVED_VALIDATED, APPROVED_FINANCE, UNVERIFIED; demo badges truthful. | `P0` |

### Step 02 — Widget Registry (16)

| ID | Review finding | Required correction / proof | Priority |
|---|---|---|---|
| `S02-R-01` | **Breaking module deprecation** | Alias and staged retirement preserving historic workflows and audit; integration test W01–W07. | `P0` |
| `S02-R-02` | **Cache and share leaks** | Per-read authorization + scope/entitlement/source-version cache partition; HR/BU and cross-tenant regression negative cases. | `P0` |
| `S02-R-03` | **Duplicate tile IDs** | Namespace old dashboard/tile IDs during import; deduplicate only after semantic parity and stable redirect map. | `P0` |
| `S02-R-04` | **Forecast hallucination** | No official forecast if PI official run and W02 outlook release missing; render NOT_READY, not fabricated. | `P0` |
| `S02-R-05` | **Mixed temporal semantics** | Require value_class, cutoff, period_basis, fiscal calendar, data/metric/model version for each series; parity tests. | `P0` |
| `S02-R-06` | **Uncontrolled widget writes** | Read-only/preview widget contracts; mutations delegated to guarded Finance/Work actions, tested deny. | `P0` |
| `S02-R-07` | **Second metric authority** | Widget can refer to registered metric IDs only; no local formula override; automated reconciliation with registry. | `P0` |
| `S02-R-08` | **Overbuilding** | Deliver registry + limited P0 adapters only; no premature new dashboards. | `P1` |
| `S02-R-09` | **Workbook functional loss** | Inventory every action in FpaWorkbench and routes; replace actions before screens cut over; parity/e2e trace. | `P0` |
| `S02-R-10` | **Unofficial widget facts** | No mutable widget-fact store; widget result has exact authoritative dataset/plan/engine refs and evidence; tests. | `P0` |
| `S02-R-11` | **AI arbitrary execution** | Widget Composer draft-only; schemas, allowlisted providers, approved metrics; no raw SQL or autonomous publish. | `P0` |
| `S02-R-12` | **Broken historic links** | Typed query redirect preserving filters/artifact refs/versions and access; E2E on old shared links. | `P0` |
| `S02-R-13` | **Layout triggers compute** | Separate placement/layout update from calculation and cache invalidation; tests on drag/resize. | `P1` |
| `S02-R-14` | **Dagster != certified** | Require independent finance quality/reconciliation and provenance gate before Certified Data Product. | `P0` |
| `S02-R-15` | **Actual retirement path** | Feature-flag + M5 physical UI retirement gate after migration parity, audit and rollback; do not leave two official nav branches. | `P1` |
| `S02-R-16` | **Widget overcrowding** | Dashboard default max 4 KPI + 1 main + 1 AI + 2 supporting; inspectors for depth; responsive UI QA. | `P1` |

### Step 03 — Agent Registry & Prompt Library (18)

| ID | Review finding | Required correction / proof | Priority |
|---|---|---|---|
| `S03-A3-01` | **Prompt override not used by Work** | Make one effective prompt resolver and instrument real Work invocation; approval/pin tests. | `P0` |
| `S03-A3-02` | **Direct Work provider bypass** | Keep stable providers but enforce server-owned context/policy, capability action allowlist and event tracing; do not pretend Gateway used. | `P0` |
| `S03-A3-03` | **Chat-only Text-to-SQL** | Enforce origin = direct human chat data question; refuse Work, background, scheduled, widgets and wrapper agents; negative API tests. | `P0` |
| `S03-A3-04` | **LLM approval** | All agents read/propose only; Work Runtime and human are sole approval authorities. | `P0` |
| `S03-A3-05` | **Legacy ID coupling** | Keep module ID and candidates/gates stable; reversible adapters, historical audit unchanged. | `P0` |
| `S03-A3-06` | **Mutable prompt versions** | Immutable revisions with content hash, signed publication, migration snapshot, LEGACY_UNPINNED when unknown. | `P0` |
| `S03-A3-07` | **Silent prompt fallback** | For critical pinned run, resolver outage => unavailable/retry, never silently default to another prompt. | `P0` |
| `S03-A3-08` | **Manifest tools not enforced** | Intersect declared, deployed, origin-permitted and user-scope tools; deny missing handler; per-tool policy tests. | `P0` |
| `S03-A3-09` | **Wrong eval case types** | Add evaluator adapter for engine/review cases; preserve legacy figure/analysis; run representative test suite. | `P0` |
| `S03-A3-10` | **AI fabricated finance output** | NEEDS_DATA/ABSTAIN when sources missing, tool results only, never finance arithmetic in prompt. | `P0` |
| `S03-A3-11` | **Head admin bypass** | Use specific FP&A superapprover within tenant with fixed hard control/SoD denial and reasons; verify negative cases. | `P0` |
| `S03-A3-12` | **Parallel agent runtime duplication** | Reuse Work + Harness; any new Deep Agents/LangGraph checkpointing requires isolated POC and migration decision. | `P1` |
| `S03-A3-13` | **Ten workers overbuilt** | Logical roles/agents in registry, activate only safe P0; draft status for others. | `P1` |
| `S03-A3-14` | **Statuses diverge** | Define typed adapter statuses mapped to Work/Agent/Gateway; no extra work state machine. | `P1` |
| `S03-A3-15` | **Self-approved critical prompt** | Four-eyes for decision-critical prompts; author != publisher; rollback and test evidences. | `P0` |
| `S03-A3-16` | **Task Cockpit too dense** | 1 brief, up to 5 facts, 1–2 widget previews, real routes, deferred drawers; accessibility. | `P1` |
| `S03-A3-17` | **AI duplicate metrics** | Widget refs to governed metric registry only; no unverified formula, raw SQL or autonomous publication. | `P0` |
| `S03-A3-18` | **Unreproducible older prompts** | Label historical run LEGACY_UNPINNED without inventing exact prompt; audit references preserved. | `P0` |

### Step 04 — Project Creation & Work Assignment (16)

| ID | Review finding | Required correction / proof | Priority |
|---|---|---|---|
| `S04-R4-01` | **Partial-scope assignment** | Use exact per-step entity/BU/cost-center scope; recheck plan, create, activation, evidence read, role changes; negative tests. | `P0` |
| `S04-R4-02` | **Data rows != readiness** | Separate row availability from certified quality; plan endpoint returns explicit NOT_VERIFIED; no fake green. | `P0` |
| `S04-R4-03` | **W01 checkbox targets** | Do not approve checkbox as approved targetset; integrate versioned baseline/target artifact in Step05/06, gate before official target approval. | `P0-integration` |
| `S04-R4-04` | **Two wizards** | One canonical project wizard + legacy facade, single atomic create, query/deep-link redirect, rollback. | `P0` |
| `S04-R4-05` | **Idempotency collision** | Canonical sanitized request hash persisted with idempotency key; same key different body => 409 no write. | `P0` |
| `S04-R4-06` | **Project completed false claims** | Separate process complete, project closure, approved/published financial artifact; verify gate reviews and outputs before completed label. | `P0` |
| `S04-R4-07` | **Regional calendar limits** | Show Mon–Fri/no holidays accurately, normalize date/timezone; regional calendars later if product demands. | `P1` |
| `S04-R4-08` | **AI project suggestions not present** | Explicit P1 optional AI draft task suggestions, role/scope gate, accept/reject audit, dedup; do not imply existing. | `P1` |
| `S04-R4-09` | **Agent execution identity drift** | Pin profile/prompt hashes, owner and evidence refs; revalidate tenant/scope at execution; invalidate stale prep after role changes. | `P0` |
| `S04-R4-10` | **No parallel BU execution** | Document unsupported PARALLEL/JOINS; no claims of parallel W01 collect; require scoped future Work runtime design/POC. | `P1` |
| `S04-R4-11` | **Premature visual workflow tooling** | Reuse installed @xyflow/react, @dnd-kit and RJSF; no BPMN editor/library without license review. | `P1` |
| `S04-R4-12` | **Incomplete historic timeline** | Audit-first Project Space uses only existing event/decision/evidence refs; missing intervals labelled; no fabricated events. | `P0` |
| `S04-R4-13` | **Old links break** | Keep WorkspacePanel deep links and old actions alive until widget/analytics route parity tested; read-only new Project Space first. | `P0` |
| `S04-R4-14` | **Project lead = creator** | Either implement separate authorized project_lead with validation/audit, or hide picker; never false ownership. | `P0` |
| `S04-R4-15` | **Create vs finance certification** | Permit governed project initiation under start policy but block official baseline/targets until certification; test states and no bypass. | `P0` |
| `S04-R4-16` | **No runtime evidence** | Run live DB, pytest, browser tests against target deployment; attach commit/commands/logs and review report. | `P0` |

## Required implementation constraints and acceptance evidence

### Finance and engine provenance
- For each metric and scenario emit `tenant_id`, `entity_scope`, optional `business_unit_id`, `fiscal_period`, `currency`, `scale`, `value_class`, `source_record_or_artifact_ref`, `source_version_hash`, `metric_definition_version`, `engine_name/version`, `calculation_run_id`, `model_run_id` (only when applicable), `approval_state`, `as_of`, `cutoff`, `verified_at`, `quality_control_refs`, `evidence_ref`.
- Never mix actuals through 2026-10 with future FY2026 observations as though both were actual; source period ranges and vintage must be explicit.
- If an engine exists but its demo has no approved model/run or source coverage, report **`ENGINE_AVAILABLE_DATA_NOT_READY`** instead of creating a replacement engine.
- Run numeric parity to independent baseline, currency/cross-entity reconciliation and invariants; no double rounding of monetary figures.

### Security and governance negative tests (minimum)
- BU-only user assigned Group-wide step => denied; role revoked between planning and activation => blocked; revoked document ACL during agent run => no disclosure.
- Cross-tenant cache/widget/metrics/forecast/document IDs => denied; sharing a widget never escalates access.
- Same idempotency key with different project payload => 409, one project/process; identical retry => same ID.
- Agent cannot invoke SQL from Work/agent/widget/schedule; only direct human data-question chat turn can use guarded Text-to-SQL.
- No superapprover may override failed balance, cash tie, closed-month, tenant or SoD hard gate; business advisory may be accepted with rationale and audit.
- Changed prompt or evidence after task prepared => invalidated/review re-run; pinned critical prompt loader unavailable => fail closed.
- Completed process with missing publication => project not 'budget published'; archive cannot invent missing publication or timeline.
- Legacy `/dashboards/planning?...` and Work item links either resolve via safe adapter/redirect preserving context or stay accessible until cutover; no 404 surprises.

### Testing and tooling
- `pytest` for `modules/budgeting_fpa/engine/tests`, `modules/budgeting_fpa/tests`, `auto_ontology/server/work/tests`, `auto_ontology/server/metrics/tests`, `auto_ontology/server/predict/tests`, `auto_ontology/harness/tests`, relevant ingestion tests; adjust commands to actual environment and record exit, skip, fail and error counts.
- Frontend typecheck/lint/build and Playwright smoke: wizard, exact-scope owner eligibility, retry key collision, active Project Space, closed audit, widget access, historic links, Head approval with override limits, task stale controls.
- Determine expected baseline vs known pre-existing failures from current regression report. Never mask failures with skips or broad exception handlers; annotate true preexisting failure with reproduction.
- Source/system tests must use synthetic safe fixtures; do not commit real credentials or finance data.
- Include for each release gate: test name, command, commit SHA, tenant/env identifier, timestamp, numeric reconciliation diff, screenshots where useful, role context, and rollback tested.

## Strict STOP/GO contract

Stop and report `NO-GO` if: security scope defect, uncontrolled cross-tenant data, false official forecast, silent prompt fallback, unauthorized agent execute/approve, uncertified finance data labelled certified, unsupported Work step deployed, or legacy cutover without parity/rollback. No Step 05 'approved spec' until these upstream foundation blockers are resolved with recorded evidence. Items truly requiring the future financial algorithm must become explicitly blocked interfaces (not green) and be listed as mandatory dependencies for Step 05/06.

## Required output from coding agent

1. **`REVIEW_CLOSURE_MATRIX_01_04.md`** — 60 rows, old source finding, current evidence, action, PR, commit, test, status, residual risk/owner.
2. **`REPO_ENGINE_CAPABILITY_MAP.md`** — same engine inventory above, exact functions, readiness, consumer and independent numeric tests.
3. **`DATA_SOURCE_READINESS_REPORT.md`** — live Qarnet/Cedarline inventory, cutoff, source vintage, origins and baseline limitations; if no DB access, marked BLOCKED not inferred.
4. **`LEGACY_FPA_DEPRECATION_MAP.md`** — old path/action → new widget/Project/Work destination, consumer, status, rollback and final retirement criterion.
5. **`AGENT_PROMPT_POLICY_MIGRATION.md`** — prompt hashes, pinning, policy enforcement path, existing history labels, four-eyes publication evidence.
6. **`OSS_LICENSE_DECISIONS.md`** — actual exact upstream license links, verified commit/tag, planned integration, notices, SBOM, version pin and security notes.
7. **`REVIEW_FIX_EXECUTION_REPORT.md`** — PR-by-PR commits, tests actually run, browser results, remaining blockers, GO/NO-GO and independent final review.
8. Relevant code/tests/DDL/migrations/flags and screenshots. If you cannot modify repo, return a PR-ready file patch plan; do not say implemented.

**After fixes:** request independent engineering + finance controls review, evaluate all hard blockers and parity gates. Only then proceed to the detailed Step 05 Financial Baseline Processing spec. Keep Step 06 Target Processing as a separate future spec.
