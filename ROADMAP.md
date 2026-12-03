# Frontier Finance — Product & Engineering Roadmap V3.1

**Date:** 21 November 2026  
**Status:** **PROPOSED CANONICAL PRIORITIZATION** — approved *design direction* from product discussion; task completion and executed tests must be tracked separately. No application code or financial dataset has been changed or tested merely by publishing this roadmap.  
**Primary owner scope:** the existing `budgeting_fpa` module, with shared Company Brain, Work, security, and UI platform components.  
**Recommended build order:** **(1) Variance Engine → (2) Predictive Forecasting Engine → (3) FP&A Three-Statement / Latest Estimate Forecasting Engine** → certified Company Brain read/publish → fully working FP&A Workspace journeys → Chief of Staff and broader platform expansion.

## 0. Why this roadmap, which previous roadmap exists, and how to track delivery

The repository **already has a roadmap**: [11 November product review roadmap and executable specs](docs/review/ROADMAP-AND-SPECS.md) (seven generic phases, security→analyst→harness→product→platform→ontology→proactive). It reflects an older baseline and a different initial priority. **Preserve it as a historical review/remediation plan** and do not delete its security findings. The [Implementation Ledger](docs/architecture/IMPLEMENTATION_LEDGER.md) records prior delivery evidence; the [Requirement Traceability](docs/architecture/REQUIREMENT_TRACEABILITY.md) distinguishes existing, partial, and proposed functions.

This **root `ROADMAP.md`** is the recommended *single current engineering priority index*. Detailed sources stay in their own documents; do **not** maintain two competing defect lists:

- [Variance Engine independent review — 20 Nov 2026](docs/reviews/2026-11-20T1655Z-variance-engine-review.md): **8 P0 + 11 P1**, status OPEN at review time.
- [Predictive Forecasting Engine independent review — 20 Nov 2026](docs/reviews/2026-11-20-predictive-forecasting-engine-review.md): **2 P0 + 8 P1 + 3 P2**, status OPEN at review time.
- [Financial Planning / Three-Statement independent review — 20 Nov 2026](docs/reviews/2026-11-20-financial-planning-three-statement-engine-review.md): **4 P0 + 8 P1**, status OPEN at review time.
- [Budgeting & FP&A nine-Workspace blueprint](docs/product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md): nine sourced WS1–WS9 workflows, real wizard and stage-to-finance-content gaps, 20 **proposed** FPWS evals.
- [Company Brain / Modular Platform / User Access ADR](docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md): **certified Company Brain business truth**, explicitly assigned business modules for ordinary users, CFO / Org Admin module-level exception, dedicated product-analytics and telemetry stores.
- [Chief of Staff Harness V3](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) and [V3 eval plan](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

The reviewed defects were observed through **static source inspection and independent arithmetic reasoning**, not a fresh database/integration run. An open review item can be reclassified as already fixed **only with a current-code diff and executed regression evidence**. Never claim all work is missing simply because the 20 November review is OPEN.

### Rules for Claude and engineering agents

- **First action for a slice:** read `CLAUDE.md`, `frontend/CLAUDE.md` if touching frontend, the exact source files, most recent reviews and existing test fixtures; identify **EXISTING / PARTIAL / MISSING** by file and function.
- Work **one vertical slice per branch/PR** with clear owner module and input/output contracts. Do not rewrite the stack or copy finance logic into an LLM, React component or Company Brain projector.
- Write independent numerical goldens and negative authorization cases **before** asserting a finance fix; add both unit and real SQL/DB or API tests where relevant.
- Keep official approvals/publishing behind the owning **module Workspace/Work Engine**, not a chat tool. Budgeting FP&A processes are sourced from existing `WS01…WS09` YAML; formal W02 finance release is distinct from a Predictive run.
- Business facts are ultimately discoverable via **Company Brain as the canonical certified enterprise business serving/knowledge layer**; original computations, transaction evidence and source-version hashes remain in module-owned logical schemas/stores. No separate physical DB for each business module is required.
- Enforce tenant, user→module grant, entity/BU and object classification across APIs, dashboards, documents, Company Brain and agents. CFO and Org Admin get automatic access to **tenant-enabled modules**, **not** approval/PII/SoD bypass.
- Every PR reports the exact git revision, tests actually run, passed/failed/skipped/not run, independent fixture expected values, data/source version and screenshots where a UI changed. **If not executed, mark NOT RUN.**
- For visual changes, follow `CLAUDE.md`: before/after screenshots at approved viewports and review of diffs. Do not replace existing dashboard/Workspace widgets with ungrounded AI mock tiles.
- Do **not** mark P0/P1 closed based on an updated plan, a passing mock, an LLM assertion or an unchanged cached snapshot.
- Some user decisions in the older 11 November roadmap have changed (e.g. current visual tokens; Company Brain priority). When guidance conflicts, consult the latest explicit owner decision in current docs and the actual source.

## 1. Roadmap at a glance

| Order / milestone | Business outcome | Workstreams | Quality gate before promoting status |
|---|---|---|---|
| **M0 — Baseline & financial goldens** | A reproducible baseline for November reviews | Independent fixture across 2 legal entities, 2 regions, mixed oil/gas units, 3 comparisons, forecast vintages, permissions; audit current failing tests | Recorded current main SHA, setup/readiness, reproducible SQL + Python + UI baselines |
| **M1 — Variance Engine P0** | **Correct, scoped and reconciled EBITDA variance** everywhere | Close **VE-P0-01…08** in source-owning packages, not only in UI | All 8 verified fixes with numerical, missing-data, region and group↔Upstream negative cases |
| **M2 — Variance Engine P1 + WS4** | **Explained and reviewable variance** | Close VE-P1-01…11; shared result contract, materiality, evidence, commentary cases, WS4 stages | One source/version across dashboard + engine + variance workspace; approved commentary persisted and auditable |
| **M3 — Predictive Forecasting P0** | **Correct production/price forecasting inputs and model provenance** | Close **PF-P0-01/02**; work on train/serve and PIT contracts | No cross-spec model run; independent daily→monthly target goldens |
| **M4 — Predictive Forecasting P1/P2** | **Approved, reproducible and observable Predictive forecast runs** | Close PF-P1-01…08; P2 recovery/security/tests as risk requires | Validated backtests/risk/calibration, true publication state, scoped run/values and monitoring; repeated eval evidence |
| **M5 — FP&A Financial Forecast / Three-Statement P0** | **Credible Latest Estimate & financial statements** | Close **TS-P0-01…04**, not just ML predictions | No scope leaks, missing BS lines, uneliminated IC or mutable released outlook; independent two-entity 3-statement goldens |
| **M6 — FP&A Forecast P1 + WS5** | **Workspace-driven W02 controlled release** | Close TS-P1-01…08; W02 review/release, official version resolver, FP&A consumes pinned predictive inputs | Stored immutable Approved/Published Outlook with P&L/BS/CF, audit and stable source hash across dashboard/workspace |
| **M7 — Company Brain finance truth & access** | **One authorized place to find approved variances and forecasts** | Typed fact/value read API, approved version projection, source lineage, default-deny module grants + CFO/Admin exceptions | Same scoped values in Brain, Dashboard, WS4, WS5 and Chief of Staff; denied user learns no object/value/existence |
| **M8 — Full FP&A workspace product** | **Nine connected Workspace journeys** | Rich per-step finance inputs, gates/rework, stage progress, actuals close, scenario, annual budget, reports | `FPWS-01..20` executed; dependency gates and real widgets, no generic-note-only critical steps |
| **M9 — Chief of Staff / Artifact delivery** | **Verified AI investigations and real outputs** | DIRECT/AI_FUNCTION/WORKFLOW/AGENT, Company Brain-first tools, Opus 5.5, background tasks, notifications, per-conversation artifacts, personal memory opt-in | 10 journeys eval, financial grounding, PPTX verification, no unauthorized actions, durable resume |
| **M10 — Broader modular rollout** | **All enabled finance modules benefit from shared truth** | Implement contracts for Treasury, R2R, P2P, Revenue, Cost, Risk and Industry, module-by-module | No new module bypasses auth, Brain certification or finance controls; product metrics/telemetry kept separate |

**Strict prioritization:** M0→M1→M2→M3→M4→M5→M6 is the primary product development sequence. **Security and Company Brain contract design (M7 foundation)** start *in parallel with M0/M1*, because exposing new finance output to agents or other users without authorization is not permitted. M7 certification of an approved financial result depends on the relevant M1–M6 verification. UI polish and AI narratives must not delay P0 finance correctness.

### Harness V3.1 upgrade integration checkpoint (cross-cutting)

**Engineering contract:** [Agent Harness V3.1 technical implementation plan](docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md). **This is a planned upgrade, not a new framework and not a completed milestone.**

- While **M0–M2 Variance** and **M3–M6 Forecasting** are being fixed, implement only minimal **H0 baseline**, **H1 module authorization/Company Brain contracts** and typed **H2 verified finance read interfaces** as needed; avoid adding autonomous LLM complexity before the underlying values are correct.
- Once trusted numeric outputs and approval flows exist, implement **H3 mode/skills selection**, **H4 human collaboration**, **H5 background runs + conversation artifact index/Opus 5.5**, **H6 memory, observability and evaluation**, and **H7 pilot**.
- This includes **ten user experiences** and the screenshot-grounded WS1–WS9 FP&A Workspace processes. The workflows remain owned by Workspaces, not by chat.
- **Status 27 Nov 2026:** H0 inventory done (FF-B-01); H1 delivered with M7 (B-01 typed objects, B-04 module access); H2 partly (`brain.read`, `fpa.plan.read`, `variance.read`). **H3 started: FF-H3-01** — DIRECT answers for certified Company Brain figures (no model) and WORKFLOW pointers to the Workspace / Work (COS-05D); FF-H3-02: AI_FUNCTION — a draft commentary on one certified variance in one bounded call of the Variance & Commentary Agent (no tools, figures checked, fail closed). FF-H3-03: skills selected per task, pinned to the SHA-256 of their text and recorded per run (`name@version`). FF-H3-04: DIRECT reads of the plan's full-year KPIs (`fpa.plan.read`, with B-05 certification) and the dashboard variance result (`variance.read`, labelled working figures). Open in H3: organisation skills as candidates, the lead's own skills. **H4 started: FF-H4-01** — contextual questions (one choice, several, typed) with a question id; an answer is applied once (a replay returns the stored result), a closed question is refused, every answer recorded (`sidekick_answer`). FF-H4-02: approve/release/publish in chat lists the person's own Work decisions (read capability `work.decisions.read`, only Work's `decide` action), each deep-linked to the Work decision screen; the Chief of Staff decides nothing. FF-H4-03: a question about a period, entity or version the person already named is refused in code (`known.py`). Open in H4: a paused run's deep link to its Workspace; structured, server-validated screen context. **H5 started: FF-H5-01** — a Chief of Staff run survives the listener leaving (stored once, then announced: ready only when stored, waiting, failed) and the bell (in-app notification inbox over `work_notification`, with where each opens). Open in H5: the per-conversation Artifacts tab, the Opus PPTX lifecycle as an artifact with versions, recovery after a backend restart. Evidence: Implementation Ledger.
- **Do not infer `COMPLETE` from a new doc or empty API**: use the Implementation Ledger, real DB tests and V3 eval plan for each release.


### Why Variance first

1. Uses closed actuals and known budget/forecast comparisons, so independent goldens are straightforward.
2. Immediately improves the Performance Dashboard, digital diagnostics, WS4 Variance & Commentary and AI commentary quality.
3. Finds input data, scope, version, metric/unit and reconciliation defects that would otherwise corrupt a financial forecast.
4. Gives a reusable finance-verification contract and early Company Brain `VarianceResult` object design.
5. Delivers an end-to-end value slice before building additional agent orchestration.

### Why both types of Forecasting must follow

**Predictive Forecasting** produces model-run values (production, prices and other drivers) and owns model governance. **FP&A Financial Forecasting** takes approved, scoped predictive inputs and the versioned financial plan, runs the Three-Statement Engine, uses W02 human gates, and releases the business **Official Outlook**. They are distinct outputs with different approval status and version identifiers.

## 2. Milestone M0 — Reproducible baseline and acceptance data (PR 0)

**Goal:** one Corvane/Qarnet-style synthetic, **no-real-company** multi-entity fixture with independently calculated expected values, not formulas copied from the production code. Verify existing behavior before editing.

**Required fixtures:**
- Entity E1 Upstream, E2 downstream/other; two regions, assets with **incompatible physical units** to expose illegal summation.
- Oct/Nov closed actuals, year budget, prior year and two different forecast versions (published and draft); explicit **missing comparator**, genuine source zero and absent opening BS lines.
- GL/cost center/asset drilldowns, revenue/OpEx/price/volume/FX, intercompany transaction and elimination, two currencies and owner/role scopes.
- Predictive specs A/B with different target units, daily average cases (10+20 should be **15** when averaging equally weighted daily observations, not 30), stock/flow semantics, varying day counts and a partial month.
- Available-at/released-at timestamps for calendar cutoff tests; ML driver future shock; missing model-risk measurements.
- FP&A plan with frozen cutoff; subsequent policy/actuals change to prove released outlook remains unchanged; W02 approval audit trail.
- Users: BU-only analyst, group FP&A, unrelated module user, CFO, Org Admin, revoked user and two tenants. CFO/Admin module exception does not grant privileged classification or automatic approval.

**Outputs:** fixture manifest with schema/units, independent golden expected JSON, DB/warehouse seed path, affected code inventory, baseline suite pass/fail/skip report (no fabricated numbers), reviewed screenshots for all affected user surfaces.

**Acceptance:** reproducible on disposable test database; no access to production data. Record hash and commit for the fixture. Mark unreproducible P0s as `NEEDS_INVESTIGATION` with evidence, not closed.

**Status (22 Nov 2026): `FF-V-00` TEST_VERIFIED for the M0 scope** — fixture v1.5.1 and goldens in `dev_tools/fixtures/ff_v00/`, throw-away PostgreSQL seed, baseline recorded; P0 findings reproduced and still OPEN. **Owner decision (22 Nov 2026):** 'Actual vs Forecast' compares with the last approved forecast, shown to users as 'Last Approved Forecast (Sept)' (implements VE-P1-01 in M2). Methods A1–A8 and closed-by-default module access (Q1) decided by delegation, following best practice and this roadmap ([owner decisions](docs/verification/2026-11-22-ff-v00-baseline/OWNER_DECISIONS.md)). Open items and evidence: [FF-V-00 verification](docs/verification/2026-11-22-ff-v00-baseline/README.md) and the Implementation Ledger.

## 3. Milestone M1 — Variance Engine P0 (first real feature work)

**Owning module:** `budgeting_fpa`. **Do not** construct a new standalone generic variance app; unify the existing ledger and cockpit paths.

**Status (22 Nov 2026):** `FF-V-01` RELEASED to main (PR #22: VE-P0-01/-05/-06; [evidence](docs/verification/2026-11-22-ff-v01-scope-units/README.md)). `FF-V-02` RELEASED to main (PR #23: VE-P0-03/-04/-07; [evidence](docs/verification/2026-11-22-ff-v02-comparators/README.md)). `FF-V-03` RELEASED to main (PR #24: VE-P0-02/-08; [evidence](docs/verification/2026-11-22-ff-v03-checks/README.md)). `FF-V-04` RELEASED to main (PR #25; [evidence](docs/verification/2026-11-22-ff-v04-contract/README.md)) — **M1 complete**. M2: `FF-V-05` RELEASED (PR #26, VE-P1-01/-03; [evidence](docs/verification/2026-11-22-ff-v05-comparison/README.md)); `FF-V-06` RELEASED (PR #27; [evidence](docs/verification/2026-11-22-ff-v06-drivers/README.md)); `FF-V-07` RELEASED (PR #28; [evidence](docs/verification/2026-11-22-ff-v07-ai-integrity/README.md)); `FF-V-08a` RELEASED (PR #29; [evidence](docs/verification/2026-11-22-ff-v08a-variance-cases/README.md)); `FF-V-08b` RELEASED (PR #30; [evidence](docs/verification/2026-11-22-ff-v08b-case-review/README.md)); `FF-V-09` RELEASED (PR #31) — **M2 complete**; recorded for later: WS4 as a startable workspace, one material count on the KPI and the worklist, VE-P1-10; next FF-V-07 AI integrity, FF-V-08 WS4 workflow (+ VE-P1-05 case revisions), FF-V-09 Company Brain. Release notes for users: [Variance Engine](docs/functional/VARIANCE_ENGINE.md).

**M3 status (23 Nov 2026):** **complete** — `FF-PF-01` (PR #32), `FF-PF-02` (PR #33), `FF-PF-03` (PR #34); open as data contract: production-day weighting.

**M4 status (25 Nov 2026): complete** — PF-P1-01…08 and PF-P2-01…03 closed by `FF-PF-04`…`FF-PF-17` (PRs #35–#46 and the FF-PF-15/16/17 branches); exit chain executed on Corvane (run 43 from the Forecasts screen → published and reconciled → CERTIFIED Company Brain fact). Owner decisions taken as the safe option, reversible: interval calibration (draft PR #38) not adopted; a narrower FP&A scope reads no company forecast, model roles included. Evidence: IMPLEMENTATION_LEDGER "M4 PF-P2-03 … M4 closing".

### Small, dependency-ordered PR slices

| Slice | Review IDs | Work and exact starting files | Definition of done |
|---|---|---|---|
| **V-01 — Scope & unit truth** | VE-P0-01, -05, -06 | `modules/budgeting_fpa/dashboards/fpa-performance.yaml`, `dev_tools/gen_corvane_fpa.py`, `frontend/components/packs/VarianceInvestigation.tsx` | No mixing Upstream and Refining/gas/retail units; region/entity/field filters apply everywhere; KPI scope = investigation scope |
| **V-02 — Comparator & coverage truth** | VE-P0-03, -04, -07 | `fpa-performance.yaml`, `frontend/components/packs/charts.tsx` | No fallback from missing Forecast/Prior to Budget; top GL accounts rerank by chosen comparator; missing plan/source stays missing, not zero |
| **V-03 — SQL pack partition & validation** | VE-P0-02, -08 | `auto_ontology/server/packs/dashboards.py`, `fpa-performance.yaml`, `VarianceInvestigation.tsx` | Ledger/cockpit bindings isolated by module part; source coverage, independent GL tie, driver arithmetic, evidence support separately graded |
| **V-04 — Consolidated variance API contract** | P0 integration exit, proposed new result shape | `auto_ontology/server/fpa/variance.py`, `modules/budgeting_fpa/engine/budget.py`, `module.yaml`, existing pack API | Stable metric/entity/region/asset/period/comp/version/unit/sign/coverage/residual/evidence result. Single calculation truth across direct reads, dashboard and WS4 |

**M1 exit:**
- Exact money/volume arithmetic from independent fixtures; all eight P0 scenarios and negative variants verified.
- Group, BU, region, field, three comparators, no-data and two-module-part tests.
- No silent NULL→zero, no mixed physical units, no false "Calculation reconciled" or fake causality.
- Deterministic engine output tied to real source version, not LLM narrative.
- No role can reach a broader result by drilldown, API or an agent's scoped tool.
- Baseline vs new snapshots of actual cockpit/Analyze popup at required viewports.

## 4. Milestone M2 — Variance P1 + digital diagnostics + WS4

| Slice | Review IDs | Outcome |
|---|---|---|
| **V-05 — Comparison governance** | VE-P1-01, -03, -05 | Explicit *published* comparison version, versioned materiality policy, immutable variance-case revisions on source changes |
| **V-06 — Data completeness and measures** | VE-P1-02, -07, -08, -10 | Unavailable inflation shown as unavailable; production-day weighting; drivers measured vs residual labeled; portable tenant source bindings |
| **V-07 — AI integrity and coverage** | VE-P1-04, -06 | Do not label seeded anomaly as live AI; stale AI commentary marked stale/invalid for signoff, source/row hash bound |
| **V-08 — Reconciled UI & robust tests** | VE-P1-09, -11 | Fix stale structural test, add executable SQL golden tests and full `Other accounts` tie-out and disclosed display rounding |
| **V-09 — WS4 real business workflow** | WS4 / FPWS-06..10 | Worklist→variance detail→draft commentary→budget owner input→Head FP&A acceptance (G1), real stored evidence and review history |
| **V-10 — Certified variance fact design** | Company Brain contract | Approved evidence-backed VarianceResult and commentary references become discoverable via authorized Company Brain; draft remains draft |

**M2 exit:** an analyst can select a financial KPI → see correctly scoped drivers → mark supported vs unattributed reasons → request human input → submit reviewed commentary → retrieve the same versioned case from WS4/Company Brain/Chief of Staff. No agent approves or makes a ledger posting.

**Company Brain cross-cutting rule:** all values originate in a domain/source record with exact version/provenance; the certified business serving layer can materialize verified values or a governed reference. Without auth, a denied user cannot see even the existence of a restricted variance case.

## 5. Milestones M3–M4 — Predictive Forecasting Engine

**Owning capability:** Predictive Intelligence. UI: **Predictive Workspace**, not a new forecast chatbot. Preserve model catalogue, AutoGluon option, baseline model family, MLflow, candidate comparisons, backtests, governance and Model Passport.

### M3: two P0 defects — ship before reliance on forecast runs

| Slice | Review ID | Required behavior and tests |
|---|---|---|
| **PF-01 — Cross-spec model guard** | PF-P0-01 | Reject `model_version_id` if its spec/metric/target/grain/tenant differs from requested forecast before artifact load, model execution or any DB write; preserve legitimate same-spec exploration |
| **PF-02 — Correct temporal target aggregation** | PF-P0-02 | Distinguish flow SUM, time/observation-weighted AVG, stock EOP and rate normalization. Unit contract + equal/unequal observation count, missing days, leap years and partial-period independently calculated tests |

**Code:** `auto_ontology/server/predict/forecasts.py`, `dataset.py`, `store.py`, `router.py`, relevant `predict/tests/`.

### M4: model validity, approval, monitoring and persistence

| Slice | Review IDs | Goal / exit evidence |
|---|---|---|
| **PF-03 — PIT & train/serve parity** | PF-P1-01, -05, -08 | No future-driver leakage, historical availability cutoff, entity/segment/group aggregation policy, same feature constructor for real run and backtest |
| **PF-04 — Calibration & risk governance** | PF-P1-02, -03, -06 | Interval coverage with adequate sample, explicit NOT_MEASURED/NA policy and per-risk-tier blocking, NaN coverage is not `ok` |
| **PF-05 — Publication consistency and scopes** | PF-P1-04, -07 | Separate model approval, run official, warehouse published, Company Brain certified and FP&A outlook released; retry via durable outbox; enforce entity/BU scoped read |
| **PF-06 — Runtime integrity & quality regressions** | PF-P2-01, -02, -03 | Durable experiment queue, artifact integrity/hash before deserialization, cross-contract golden tests and restart recovery |
| **PF-07 — Workspace / dashboard parity** | Predictive UX and finance connector | Same selected official run/spec/model/version in Predictive Workspace, widgets, authorized direct reads and Company Brain; explicitly show `PENDING_PUBLICATION` and `NOT_MEASURED` |

**Minimum forecast eval grid:** naïve baseline vs ML selection, short/long seasonal histories, h=1/3/6/12, exogenous driver drift/shock, sparse observations, per-day and stock targets, mixed currencies/units, official vs exploratory, authorizer roles, two tenants and disabled/unassigned module users. Record WAPE, bias, coverage and sample counts **from executed runs**. Do not invent an accuracy score or accept a model only because training completed.

**M4 exit:** a permitted user runs a production prediction in the **Predictive Workspace**, quality and approval evidence are recorded, immutable correct values are persisted, and an authorized Company Brain query resolves the genuine approved Predictive business object. A model version being approved is **not** the release of the financial Latest Estimate.

## 6. Milestones M5–M6 — Financial Forecasting / Three-Statement Engine and WS5

**Owning module:** `budgeting_fpa` (Forecast / Latest Estimate Workspace). Predictive forecasts are **inputs/drivers** only when appropriately selected and version-pinned. Do not duplicate the predictive engine or label a simplistic cockpit what-if as a 3-statement financial forecast.

### M5: four P0 correctness / security issues

**M5 status (25 Nov 2026): complete** — `FF-FF-01` scope protection (PR #47), `FF-FF-02` opening balance sheet (PR #48), `FF-FF-03` intercompany (PR #49), `FF-FF-04` immutable released input; the M0 goldens TS-P0-01…04 pass. Open: rules generated from ledger counterparty postings; FF-V-00-N1.

| Slice | Review ID | Required fix and independent proof |
|---|---|---|
| **FF-01 — Scope protection** | TS-P0-01 | No group plan KPIs shown to BU-only roles in FP&A Overview, Scenario and Chat; same rights in Company Brain |
| **FF-02 — Opening BS completeness** | TS-P0-02 | Differentiate missing opening balance rows, certified zero, and not-applicable; missing AR/AP cannot pass BS tie-out just because both missing |
| **FF-03 — Intercompany elimination** | TS-P0-03 | Load governed elimination source into Three-Statement adapter; independent group gross→net P&L/BS/CF tie, or certified no-IC path |
| **FF-04 — Immutable published forecast** | TS-P0-04 | Persist released plan input snapshot, policies, actuals cutoff, source hashes, output values and control receipt; rerunning latest data cannot change a previously approved version |

**Code:** `modules/budgeting_fpa/engine/statements.py` (reuse), `auto_ontology/server/fpa/model.py`, `data.py`, `plans.py`, `controls.py`, `overview.py`, `scenarios.py`, Work W02 templates and tests.

### M6: eight P1 items + a real WS5 user experience

**M6 status (25 Nov 2026): complete on Qarnet and Cedarline** — `FF-FF-05`…`FF-FF-10`; exit walked end to end on Qarnet (WS5 → CFO G1 → pinned published version → the same values in Company Brain). Open: a Predictive driver feeding the version (no model on Qarnet), Corvane ledger mapping (owner: "allemaal").

| Slice | Review IDs | Outcome |
|---|---|---|
| **FF-05 — Currency and workforce** | TS-P1-01, -02 | Reporting/functional FX conversion and monthly weighted workforce rates, or explicit unavailable status |
| **FF-06 — Versioned data/cache and checks** | TS-P1-03, -04, -05 | Cache by immutable input/source hash, coverage contract on actuals; failed hard control blocks certified KPI display |
| **FF-07 — Predictive input / business release integrity** | TS-P1-06, -08 | W02 gate tied to specific predictive spec/run/driver mapping, explicit working vs released plan selectors |
| **FF-08 — Typed Chief of Staff read capabilities** | TS-P1-07 | Authorized `fpa.plan.resolve`, `fpa.statements.read`, `fpa.kpis.read`, `fpa.checks.read`, `fpa.scenario.preview`; no direct chat publication |
| **FF-09 — WS5 Forecast / Latest Estimate** | FPWS / W02 | Existing six screens: Rolling update → Driver adjustment → Owner input → Forecast bridge → Reforecast trigger → Publish forecast (CFO G1); all steps have actual forecast-related views and roles |
| **FF-10 — Certified financial outlook in Company Brain** | BRAIN + FCST | Approved W02 released outlook with P&L/BS/CF, KPI/entity/period/unit/value/version/approval/evidence. Queryable by authorized agent; forbidden users cannot discover it |

**M6 exit demonstration:** User opens the **FP&A Forecast Workspace**, selects a permitted legal-entity scope and cutoff, consumes a versioned Predictive production driver, recalculates all three statements, reviews forecast bridge, obtains the appropriate human CFO/FP&A gate, publishes an immutable official version and finds that version and its values through Company Brain and authorized Dashboard/Chief of Staff — without a different or stale number on each surface.

## 7. Milestone M7 — Company Brain finance facts + modular user authorization

**M7 status (26 Nov 2026): exit evidence on Corvane, slices open** — a certified VarianceResult (WS4 G1) and the released WS5 OfficialOutlook are retrievable by the CFO and FP&A analyst (`brain.read`, B-03, PR #61) and found by no one without an FP&A data scope. B-04 module deny-default (owner decision 26 Nov 2026, "Ja, dicht"; reversible: an administrator can grant everyone again): named people, named functions, the CFO and org admins only; current members granted by name in the transition (10 modules, 6 organisations); enforced on dashboards, module routes, every FP&A read/action, Work steps and evidence, Brain and the agent team. B-01 typed objects: every certified fact is served as a strict VarianceResult / PredictiveForecastRun / OfficialOutlook built from KPI, Entity, Period, Approval (and FinancialForecastVersion), validated before it is certified (`brain/objects.py`, `GET /brain/schemas`); all 3,223 stored facts validate. B-02 outbox: an approval writes a `brain_outbox` event in its own transaction (variance G1, outlook release) or right after publication (forecast runs; a sweep catches up), projected idempotently with an independent source checksum (stale when the source moved on), retried then failed with the reason, superseded runs marked, admin reprocessing with an audited reason (`brain/outbox.py`, `GET /brain/outbox`, `POST /brain/outbox/reprocess`). B-05 one certified fact across surfaces (27 Nov 2026): WS4, WS5, the Performance & Variance dashboard and the Chief of Staff judge the figure they show against the Brain (`brain/consistency.py`) — CERTIFIED with the same value and version, or STALE / PROJECTION_PENDING / CONFLICT / NOT_APPROVED / UNAVAILABLE with no value; the Chief of Staff receives no value for a non-certified fact. Open: per-document RAG, cross-module search and downloads (M9); the Executive Overview's warehouse forecast KPI vs the WS5 released outlook (owner decision).

**This track begins at M0/M1 in parallel, but the official-value certification release gate follows verified financial engine work.**

**Product architecture decisions already made:**
- Company Brain / Ontology = canonical enterprise **certified business knowledge, fact/value and relationship serving layer**, the place agents first look for approved forecasts, budget versions, metric definitions, evidence and sources.
- **Nine business modules** in `modules/_platform/catalogue.yaml`; separate business functionality and logical data ownership **without forcing a separate physical DB per module**. The shared Company Brain can keep authorized certified values with exact source version.
- Ordinary users get explicit assignment(s) to tenant-enabled modules; **CFO and Org Admin** automatically see all tenant-enabled modules **but not restricted PII/data classes or finance approvals**.
- **Product Analytics and OTel/MLflow telemetry are separate production stores**, not part of unrestricted Company Brain business search.

**Slices:**
- **B-01:** source-backed `KPI`, `Entity`, `Period`, `VarianceResult`, `PredictiveForecastRun`, `FinancialForecastVersion`, `OfficialOutlook`, `Approval` object schemas, exact version/metric/unit/status fields.
- **B-02:** publish validated finance events via source DB + audit/outbox, idempotently project into Brain; independent source/version checksum, stale state and reprocessing.
- **B-03:** expose authorized `brain.metric.resolve`, `brain.object.resolve`, `brain.relations.traverse`, `brain.evidence.read` using server-issued module + row/classification rights. Never provide unrestricted raw SQL to agents by default.
- **B-04:** module entitlements and CFO/Admin exceptions enforced consistently through navigation, all APIs, Work, Gateway, Brain, doc RAG, cross-module search and artifact downloads; migration reviewed before enabling deny-default.
- **B-05:** same certified fact, exact value and version across WS4, WS5, performance dashboard and Chief of Staff. A conflict, stale projection or missing approval produces an honest unavailable/stale state.

**Exit:** at least one end-to-end certified **VarianceResult** and one **W02 approved OfficialOutlook** are retrievable by correct users and **undiscoverable** by unauthorized users. Tests `MOD-01..12`, `BRAIN-01..19`, `TEL-01..05` and relevant `FPWS`/`WRES` cases have executed evidence before module rollout.

## 8. Milestone M8 — Budgeting & FP&A Workspace suite

Use the screenshot-backed [nine-Workspace blueprint](docs/product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md), preserving numbered horizontal stage cards, true G1/G2 milestone markers, role/accountability, real instance statuses and the **five-step New Workspace wizard**.

| Workspace | Minimum real business slice |
|---|---|
| WS1 Targets & Assumptions | Assumption register, planning approach, target cascade, CFO lock, source-backed target version |
| WS2 Annual Budget | Cycle setup, budget entry, completeness review, consolidation, BU approval, version comparison, CFO lock, ERP export |
| WS3 Interval Close | Load/validate actuals, exception handling, adjustments, actual acceptance and interval lock |
| **WS4 Variance & Commentary** | **Deliver early with M2**: material variance detection, drivers, evidenced commentary, budget owner input and approval |
| **WS5 Forecast / Latest Estimate** | **Deliver early with M6**: roll, driver adjustments, owner input, bridge, reforecast decision and official publish |
| WS6 Scenario & Decision Support | Controlled scenario baseline, drivers, comparison, approval before sharing |
| WS7 Management Reporting | Published actuals/forecast/commentary, evidence, management pack, human release |
| WS8 In-year Budget Changes | Request, eligibility/funds, justification, DoA gate and ERP export |
| WS9 Year-end Carryover | Eligible lines, owner confirmation, CFO approval and separate next-year version |

Do not confuse YAML workflow templates `WS01…WS09` with general W01–W07 processes or claim that a `notes` form is a complete financial entry screen. They need actual module finance widgets and deterministic stage checks. A chat command never bypasses the Workspace's controlled start/approval.

## 9. Milestones M9–M10 — AI and broader platform expansion (after engine trust)

**M9 Chief of Staff and artifacts**
- Use Deep Agents only for genuine investigations; DIRECT for retrieving known budget/variance/forecast values; AI_FUNCTION for grounded commentary; WORKFLOW owned by the correct Workspace/Work Engine.
- Govern and version skills, typed tools and capability policies; all agents resolve Company Brain business facts subject to user's module grants.
- Use existing **Claude Opus 5.5** designed-deck runner for real editable PPTX, not a second PowerPoint engine; financial sources, slide count, semantic numerical checks, ownership and revisions verified.
- Long tasks survive screen changes/restarts; in-app notification and original-conversation artifact history. User memory opt-in remains separate from certified business facts.
- Evals: ten full experiences, `PPT-OP-01..15`, `BG-01..14`, `ART-CONV-01..12`; audited runs.

**M10 broader modules**
- Extend certified Company Brain contracts and user/module gates to other catalogued modules in business-priority order, such as Cash & Treasury, Record-to-Report, Procure-to-Pay, Cost & Profitability, Revenue, Risk and Oil & Gas Industry Extensions.
- Keep code modular; module-specific Workspace, dashboard, engines, Work stages and API should be owned by its module; shared Company Brain/Harness/telemetry infrastructure is not duplicated.
- Add integration tests and provenance as each module goes live. Do not infer a catalogued feature is production-complete.

## 10. Proposed engineering work board — first tasks to hand to Claude

| Rank | Issue / PR label | Type | Module / files | Must deliver |
|---:|---|---|---|---|
| 01 | `FF-V-00 baseline-goldens` | M0 | `dev_tools`, variance + predictive + statements tests | 2-entity, multi-unit data fixture, independent expected values, actual test baseline |
| 02 | `FF-V-01 scope-units` | M1/P0 | `fpa-performance.yaml`, bindings, Variance Investigation | VE-P0-01/-05/-06 + scoped E2E |
| 03 | `FF-V-02 comparator-coverage` | M1/P0 | SQL cockpit + `charts.tsx` | VE-P0-03/-04/-07 and no-data golden tests |
| 04 | `FF-V-03 multi-part-independent-checks` | M1/P0 | `packs/dashboards.py`, investigations | VE-P0-02/-08, 4 distinct verification statuses |
| 05 | `FF-V-04 unified-contract` | M1/P0 | `fpa/variance.py`, budget engine, typed API | One signed, scoped variance result across ledger/cockpit |
| 06 | `FF-V-05..10 governance-WS4` | M2/P1 | variance case, WS4, commentary, insights | Close 11 P1s, review workflow and source-backed variance fact |
| 07 | `FF-PF-01 cross-spec-guard` | M3/P0 | `predict/forecasts.py` | PF-P0-01 rejection + no-side-effect negative test |
| 08 | `FF-PF-02 aggregation-contract` | M3/P0 | `predict/dataset.py` | PF-P0-02, date/unit weighted-average/stock/flow goldens |
| 09 | `FF-PF-03..07 quality-publication` | M4/P1/P2 | Predictive dataset/engines/risk/governance/monitoring | 8 P1s, model quality gate, scoped release + recovery |
| 10 | `FF-FF-01 scoped-statements` | M5/P0 | `fpa/overview.py`, `model.py`, `scenarios.py` | TS-P0-01 no group/BU leak |
| 11 | `FF-FF-02 opening-BS` | M5/P0 | `fpa/model.py`, `statements.py` | TS-P0-02 missing vs certified zero |
| 12 | `FF-FF-03 consolidation` | M5/P0 | `fpa/model.py`, `statements.py` | TS-P0-03 true IC elimination |
| 13 | `FF-FF-04 immutable-release` | M5/P0 | `fpa/controls.py`, `fpa/model.py`, Work W02 | TS-P0-04 pinned source/result |
| 14 | `FF-FF-05..10 WS5-outlook` | M6/P1 | FP&A forecast WS5 + Predictive connector | 8 P1s, authoritative W02 released outlook via Company Brain |
| **Parallel** | `FF-B-01 auth-and-brain-contract` | M0/M7 | entitlement resolver, metric/object definitions | deny-default plan, CFO/Admin exceptions, API/Brain scope tests |
| **Parallel** | `FF-B-02 publication-outbox` | M2/M7 | Work/domain event publisher, Brain projection | eventual, idempotent, source-versioned certified facts |

No ticket is represented as created in GitHub Issues; these are proposed work-board labels. Split any slice further if it crosses multiple independent ownership boundaries. Work with the actual main branch and review current code before implementation.

## 11. Evaluation strategy and definition of done (all milestones)

### 11.1 Mandatory levels

1. **Deterministic finance goldens:** independent expected numeric values, source completeness, same KPI/entity/period/unit/version/comparator. P0 financial invariants **100% pass** or cannot release.
2. **Scope/authorization negative:** tenant/role/module/BU/classification limits across UI/API/Company Brain/agent; zero critical leaks.
3. **Real integration:** backend API → actual SQL/database fixture → module engine → Work gate → business store → Company Brain projection/read → dashboard/Workspace; mocks alone cannot pass.
4. **Human workflow:** approval actor/SoD, reject/return, idempotency, audit required before material write.
5. **AI evaluation (where appropriate):** source-grounded explanations, proper DIRECT vs agent choice, factuality and no invented causality.
6. **UX and artifacts:** exact screenshots and keyboard/phone regression if UI changed; real editable PPTX content and file access when generated.
7. **Operational recovery:** queue retry, restart, outbox consistency, notifications and persistent artifacts before long-run release.

### 11.2 Existing commands to reuse (illustrative: not executed for this roadmap)

```bash
# Existing module evals
python -m modules._platform.evals.run budgeting_fpa --ci

# Variance module + cockpit
pytest modules/budgeting_fpa/tests/test_cockpit_dashboards.py -q
pytest modules/budgeting_fpa/tests/test_fpa_platform.py -q

# Predictive models, datasets, risk and approvals
pytest auto_ontology/server/predict/tests -q

# Financial Three-Statement and scenario goldens
pytest modules/budgeting_fpa/engine/tests/test_statements.py -q
pytest modules/budgeting_fpa/engine/tests/test_scenario.py -q
pytest modules/budgeting_fpa/tests/test_finance_checks_negative.py -q

# Execution and AI guardrails
pytest auto_ontology/harness/tests/test_sidekick_figure_check.py -q
```

Use the repo's `uv run` environment if required. Integration tests need their actual database/services; if absent report `NOT RUN` or appropriate infrastructure failure, never call it a passed test. Run Playwright E2E from the existing project setup, e.g. `e2e/tests/variance-investigation.spec.ts`, plus new WS4/WS5/forecast tests. Follow the repo screenshot and verification protocol (`CLAUDE.md`).

**Definition of done per slice:**
- Exact review IDs and source contract addressed; no new unauthorized path or financial arithmetic regression.
- Correct DB/SQL and independent fixture tests execute (not merely code inspected).
- Finance controls, version, evidence and source scope displayed honestly.
- Appropriate Workspace/approved-result publication status; no false Company Brain certification.
- CI, actual test counts, screenshots where UI changed, executable steps and evidence attached in [Implementation Ledger](docs/architecture/IMPLEMENTATION_LEDGER.md) and [Requirement Traceability](docs/architecture/REQUIREMENT_TRACEABILITY.md).
- Review statuses updated from OPEN only with proof; owner can reproduce the acceptance cases.
- Implementation is modular and additive: no unnecessary new framework, model, physical module database or second calculation engine.

## 12. Release gates, dependencies and checkpoints

```mermaid
flowchart TD
    GOLD["M0 Independent goldens + current test baseline"] --> VAR0["M1 Variance P0 truth"]
    VAR0 --> VAR1["M2 Variance P1 + WS4"]
    VAR1 --> PRED0["M3 Predictive P0"]
    PRED0 --> PRED1["M4 Predictive governance/quality"]
    PRED1 --> FP0["M5 Financial 3-Statement P0"]
    FP0 --> FP1["M6 W02 + WS5 released outlook"]
    FP1 --> BRAIN["M7 Company Brain certified facts + access"]
    BRAIN --> WORKSP["M8 Complete FP&A Workspace suite"]
    WORKSP --> COS["M9 Chief of Staff + Opus + Background artifacts"]
    COS --> SCALE["M10 Extend modular product"]

    GOLD --> ACCESS["Parallel: module auth + Company Brain read contracts"]
    ACCESS --> VAR1
    ACCESS --> PRED1
    ACCESS --> FP1
    ACCESS --> BRAIN
```

The flowchart shows **release prerequisites**, not that development must be strictly serial. E.g. PF-P0 work can start in parallel with V-07 UI remediation once M0 goldens are frozen; financial integration cannot be **certified** before its upstream finance/data/authorization gates.

### Delivery checkpoints

- **Checkpoint A — Variance trust:** all 8 Variance P0 issues resolved and independently tested; shared financial result contract.
- **Checkpoint B — Variance Workspace usable:** all 11 P1s triaged/closed with evidence, WS4 real notes/input/evidence and approved commentary cases.
- **Checkpoint C — Predictive truth:** PF-P0 2 fixed; model risk, source aggregation, deployment/read scopes and official publication genuinely correct.
- **Checkpoint D — Financial outlook trust:** TS-P0 4 fixed, no group leak, correct two-entity statements, W02 releases immutable version.
- **Checkpoint E — Company Brain & access:** authorized users find approved variance/forecast *values* centrally; denied users receive no object or value; dashboards, Workspaces and agents are coherent.
- **Checkpoint F — FP&A product pilot:** nine processes correctly scoped and versioned; user can execute WS4 and WS5 first, then other Workspaces, without needing chatbot orchestration.
- **Checkpoint G — Chief of Staff & modules:** tool/skill governance, Opus artifacts and durable background notifications with measured eval quality and costs.

**Recommended first 3 deliverables:**
1. **Variance scope and unit integrity** (VE-P0-01, -05, -06), with an independent two-entity/region Upstream fixture and a visible reconciliation report.
2. **Variance comparator and completeness integrity** (VE-P0-03, -04, -07), including `vs Forecast` missing baseline as *unavailable*, not Budget/zero.
3. **Predictive spec/model mismatch + daily average aggregation regression harness** (PF-P0-01/02) **after** the Variance P0 contracts begin settling; keep dedicated engine work separate from broader AI/RAG work.

## 13. Status tracking template (use per milestone)

| Field | Required entry |
|---|---|
| Ticket/slice | e.g. `FF-V-01` |
| Review IDs | Exact `VE-P0-*`, `PF-P0-*`, `TS-P0-*` |
| State | `BACKLOG / IN_PROGRESS / BLOCKED / CODE_COMPLETE / TEST_VERIFIED / RELEASED` |
| Code branch/PR | Link and current tested commit SHA |
| Module owner | e.g. `budgeting_fpa`; shared platform involvement if required |
| Contract | Request/response, metric definition, data version, actor/module/scope, errors |
| Fixtures and independent expected | Immutable test dataset hash, golden values |
| Test evidence | Exact command and passed/failed/skipped counts, DB screenshot or artifact URLs |
| Security/finance gates | Permission/SoD, source completeness, finance reconciliation, official publication |
| Deployment/rollback | Migration/backward compatibility, feature flag, steps |
| Residual risks | Document outstanding P1/P2 and controls, owner acceptance |
| Latest review | Reviewer identity and date |

**Last reviewed:** 21 November 2026. This prioritization is proposed, not a release certificate. Follow current repo source, exact security and finance audits, and executed tests for implementation truth.
