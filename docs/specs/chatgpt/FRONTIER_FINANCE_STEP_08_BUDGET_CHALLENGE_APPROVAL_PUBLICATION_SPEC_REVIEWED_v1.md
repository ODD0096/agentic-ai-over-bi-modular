# FRONTIER FINANCE — STEP 08
## Budget Challenge, Revision, Final Approval & Publication — W01 G4–G6

**Document:** `FRONTIER_FINANCE_STEP_08_BUDGET_CHALLENGE_APPROVAL_PUBLICATION_SPEC_REVIEWED_v1.md`  
**Version:** 1.0, reviewed design · 13 November 2026  
**State:** SPECIFICATION COMPLETE; predecessor fixes NOT VERIFIED; implementation/release **NO-GO**  
**Canonical source code baseline:** `ayoubse/Agentic-AI-over-BI`, `main@fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`  
**Reference organization:** Qarnet Energy Group (`qarnet_energy_group`), fictional/synthetic, reporting AED, visual scale millions  
**Upstream:** Step 05 certified financial baseline, Step 06 approved financial targets (W01 G1), Step 07 budget development and submissions (W01 G2/G3); separate Scenario Simulation and Decision Optimization specifications  
**This document ONLY:** G4 business challenge/revision; G5 final business approval; G6 official budget publication; post-publication distribution, W01 closure, durable audit; relevant agent/widget integration, migration, implementation tests and independent review.  
**Out of scope:** implementing Step 01–07 from scratch; ERP journal posting; accounts payable approval; forecasting-engine replacement; new dashboard with project/approval queues; rewriting historical financial actuals; automatically approving AI-generated figures; a separate workflow engine.

> Product rule: **Financial analysis lives in the two widget-first finance dashboards. Projects track a process; the Task Cockpit is for a human decision. A finished project defaults to Audit & Outcomes. Deprecate the old Budgeting & FP&A screens, not the underlying calculation engines, historical data, Work contracts or audit ledger.**

---

# 0. REVIEW FIRST — prerequisite findings, verified facts and conditional design fixes

## 0.1 Evidentiary standard

A requirement is `FIXED_VERIFIED` only with a linked code change, real tests and reviewer sign-off. `DESIGN_SPECIFIED` means an exact fix is written but not installed; it is **not** resolved. `BLOCKED` means no safe downstream execution is possible. The GitHub `main` head checked in this exercise remains `fd39c07`; no verified implementation report for Step 01–07 was supplied. No code was committed and no database, live Work, browser or integration test was run by this specification exercise.

**Decision before authoring:** proceed to describe G4–G6 as a *conditionally implementable design*, but do **not** claim a real approved budget can be published. PR0 must first close applicable previous high/critical issues and provide actual proof. This preserves the user's fix-first rule rather than declaring paper fixes complete.

## 0.2 Must-fix predecessor matrix (source Step 07)

| Dependency | Evidence and issue | Required repair before G4/G5/G6 | Current status |
|---|---|---|---|
| Step 05 | Certified Baseline Package has not been demonstrated in live runtime; original warehouse cutoff is 2026-10 | Check exact baseline ID/hash, source vintage, completion, data scope, quality controls | BLOCKED |
| Step 06 | `ApprovedTargetSet` + G1 immutable certificate not evidenced | Require exact target revision and G1 Work decision, no legacy checkbox substitute | BLOCKED |
| Step 07 | G2 accepts zero BU submissions or generic text waiver (`controls._submissions_complete`) | Expected BU coverage manifest + individual signed, valid exceptions | BLOCKED |
| Step 07 | BU owner can be implicitly treated as submission reviewer (`plans.set_submission`) | Distinct submit/review rights and self-review denial | BLOCKED |
| Step 07 | G3 runs `_model_for()` against current *forecast* for budget candidate (`fpa/controls.py`) | Budget-bound typed `ModelInput`, immutable FinanceRun and checks for the exact budget revision | BLOCKED |
| Step 07 | G3 checkbox `calculation_run` in `forms/w01-calculate.schema.json` | Remove checkbox-as-proof; use run ID + input/result/content hashes | BLOCKED |
| Qarnet | Current fixture forward months 2026-11..2027-10 | Full Jan–Dec 2027 budget; Nov–Dec 2026 separately labelled bridge, not actuals/outlook | BLOCKED |
| G2/G3 | No end-to-end signed candidate manifests for exact BU revisions, exceptions and source vintages | `BudgetCandidateV2` with immutable G2/G3 receipts | BLOCKED |
| Work | Existing new-vs-old published process templates can differ | Bind execution to each process's **actual published template version** | BLOCKED |
| Enterprise scope | Rows can be scope-filtered but group totals and exports require explicit authorization | Check tenant, entity, BU and cost center at service, cache, agent tool, export | BLOCKED |

All **35** Step 07 review findings remain open unless subsequently verified; particularly BD-R01..BD-R09, BD-R10..BD-R13, BD-R16, BD-R19..BD-R25, BD-R30..BD-R35 are materially prerequisite to safe release. Preserve the original IDs and link proof of remediation in `BUDGET_RELEASE_FIX_EXECUTION_REPORT.md`.

## 0.3 New pre-spec G4–G6 code defects: patch prescriptions BEFORE user-facing activation

| ID | Severity | Actual repo behavior | Mandatory patch and test |
|---|---|---|---|
| BR-P01 | CRITICAL | `W01_annual_budget.yaml` G4 only checks `fpa_budget_totals_match`; challenge form is a free-text `revisions` field | Persist structured challenge cases/rounds, explicit decisions, unresolved material findings; G4 candidate/hash + hard challenge-completeness control |
| BR-P02 | CRITICAL | G5 `fpa_bs_balances`, `fpa_cash_ties`, `fpa_no_closed_period_change` use `_model_for` which falls back to working forecast | Exactly scoped budget finance run, strict candidate model-input hash and source vintage; negative test: passing forecast + failing budget ⇒ G5 FAIL |
| BR-P03 | CRITICAL | `plans.content()`/`plan_hash()` cover budget lines + legacy targets, but not challenge dispositions, approved TargetSet, BU revisions, G3 FinanceRun and controls | Introduce composite immutable `BudgetReleaseCandidate` manifest; compare its hash in both gate decision and final postgate transaction |
| BR-P04 | CRITICAL | G6 `on_passed` snapshots `plans.content()` and updates `fpa_plan.status`, with no proven widget/data-product delivery receipt | Add canonical authoritative publication transaction + transactional outbox + versioned consumer delivery state and independent readback verification |
| BR-P05 | HIGH | G5 has `exclude: [submitters]`, but G6 has no documented separate publisher/approver SoD rule | Explicit G5 human not G6 publisher; G6 `independent_signoff` and `fpa_publisher` role, no super-approver bypass |
| BR-P06 | HIGH | A G4 passed decision is not tied to a frozen structured challenge round | Close a versioned challenge-round manifest; G4 approval cannot survive a new revision or evidence edit |
| BR-P07 | HIGH | `plans.freeze()` `approved` path writes `frozen_hash` without its own explicit status/CAS, budget source and FinanceRun checks | Add state/CAS and immutable approval-certificate check within same transaction as postgate resolution; guard repeated events |
| BR-P08 | HIGH | Published budget snapshot may omit linked governance evidence and downstream semantic version | `PublishedBudgetSnapshot` includes all composite references, independent manifest hash and certified source status; never publish fake G2/G3 |
| BR-P09 | HIGH | `model.working_plan_id()` uses newest published/approved/draft forecast; no stable FY2027 release basis | Ban implicit floating model baseline at G4–G6; use pinned finance/target/bridge references |
| BR-P10 | HIGH | `gate_review` tests postgate candidate outside final writer transaction before `_passed` | Revalidate and row-lock/optimistic CAS candidate, policy version, approval state and source-vintage vector in publish/approve transaction |
| BR-P11 | HIGH | Legacy W01 challenge form cannot express branch/round/owner/evidence or response | New **published process template version**, typed form/structured references; never mutate existing running template in place |
| BR-P12 | HIGH | Existing workspace link for `budget_plan` points back to old `/dashboards/planning?tab=budget` | Route to Project Space budget artifact / context panel while retaining historical links and safe redirects |
| BR-P13 | HIGH | Dashboard values after a publish could mix previous and new revisions | Consumer data bindings pinned to **one** published version; atomic revision pointer or read consistent snapshot |
| BR-P14 | HIGH | G5 `exclude: submitters` alone may conflict with `head_fpa` super-approver and another identity's budget edit rights | Server-side actor history and SoD across creator, challenge respondent, submitter, approver and publisher; no role-based shortcut |
| BR-P15 | HIGH | Work project can finish even if external consumers have not refreshed | Distinguish `official_published` from `distribution_pending/partial`; Project closure stores those outcomes honestly; no false `all delivered` badge |
| BR-P16 | HIGH | Current `publish` hash check looks only at legacy lines/targets content | Verify candidate/finance/target/challenge/security manifest as part of G6 check, not only `frozen_hash == plan_hash()` |

**Pre-spec disposition:** `DESIGN_SPECIFIED`, not `FIXED_VERIFIED`, for BR-P01..BR-P16. This section is the repair contract for PR0/PR1; no historical audit is edited.

## 0.4 Release-blocking vs business-advisory issues

Hard (non-overridable): tenant/scope/SoD; missing signed target/baseline; unsupported 2027 months; altered closed actual; unsigned BU coverage; G3 finance mismatch; P&L/BS/CF tie failure; missing/stale candidate hash; incorrect FX/consolidation; restricted HR disclosure; invalid version/duplicate decision; source-vintage mismatch; publication content/hash mismatch; unauthorized publisher.

Business-reviewable (only under a recorded policy and responsible human): non-zero target gaps with proper explanations, reasonable cost-saving assumptions, unresolved **non-critical** commercial uncertainty, certain BU materiality findings with signed exception, subjective prioritization of competing scenarios, optional benchmark differences. The Head of FP&A cannot override hard controls, change someone's role from an AI recommendation, or silently turn missing into zero.

---

# 1. Product objective and acceptance framing

## 1.1 Core business story

The Qarnet FY2027 annual budget has received an approved TargetSet at G1, scope-correct BU submissions or signed exceptions at G2, and a draft budget FinanceRun with deterministic financial checks at G3. Finance now challenges the operational and financial assumptions, records the owners' responses, changes selected proposal lines only through audited revisions, and makes a final decision on a **single exact budget candidate**. A separate publisher verifies that same approved content and exposes it as the official FY2027 budget to downstream finance data products and reusable widgets. A finished W01 project provides a complete, immutable Audit & Outcomes dossier.

**This story is the target behavior, not a claim that prerequisite artifacts currently exist in the running repository.**

## 1.2 User value and explicit success criteria

1. Every material challenge has a responsible person, exact financial observation, explanation, resolution and approval disposition.
2. Every budget revision produces a new candidate hash, recalculated financial output and repeatable target/driver checks.
3. G4 approves the **business challenge outcome**, not the final budget.
4. G5 is the independent **final budget approval** of a single validated revision, after mandatory post-gate review.
5. G6 is an independent **publication authorization** for exactly the G5-approved candidate, after mandatory post-gate review.
6. Downstream finance widgets/metrics read only versioned official budget data products; task status is managed in Project/Work, not finance dashboards.
7. Post-publication correction creates a new revision or controlled superseding event: **no mutation of the signed snapshot**.
8. Synthetic Qarnet demo releases, if deliberately enabled, must be visually and structurally labelled `SYNTHETIC_DEMO`, never represented as real operational budget approval.

## 1.3 In scope / out of scope table

| In Step 08 | Not built in Step 08 |
|---|---|
| G4 challenge case/round, assigned owner, evidence, revision impact, challenge summary | Financial Baseline / FY2027 target derivation of Steps 05/06 |
| G4/G5/G6 Work route enhancements and approval manifests | Additional workflow orchestration service |
| Existing statement, spread, reconciliation, scenario/optimizer engines invoked only where certified and applicable | Rebuilding forecast/Monte Carlo/optimization algorithms |
| Final certified budget approval and authoritative publication artifact | SAP ERP writeback or a live bank transaction |
| Publication outbox + status receipts + version-pinned widget refresh | A new third analytics dashboard |
| Audit & Outcomes project completion, retentive exports and integrity verification | Replacing the Work store or erasing signed historical W01–W07 records |

## 1.4 Product surfaces — fixed separation

| Surface | Purpose | Required contents | Must not contain |
|---|---|---|---|
| **Project Space / W01** | Cycle management | Stage timeline; key milestones G1–G6; assignments; budget artifact and version; challenges count/status; release/distribution status; evidence; closed Audit & Outcomes | Standalone financial KPI cockpit as default |
| **Task Cockpit** | One accountable action | AI-prepared brief, evidence panel, exact candidate version, allowed routes, reasons, decision options, discussion, independent controls, signatures | Unauthorized approve button, silently editable financial totals |
| **Budget Challenge Workbench** | Structured revision work | Challenge cases by legal entity/BU/metric, before/after financial values, delta lineage, owner replies, 3-statement impact, collaboration | Reimplementation of official metric calculations in React |
| **Finance dashboards (two only)** | Analysis | Financial `WidgetInstance`s from Step 02; current official budget version badge and historic comparison | Project queue, approval inbox, process progress tiles |
| **Admin** | Governance | Challenge policy/materiality, G4/G5/G6 role rules, prompt/version configuration, publication consumer status, audit export | Business approval authority merely because someone is admin |

## 1.5 Roles, duties and separation

| Actor | Allowed | Forbidden |
|---|---|---|
| Budget Owner | View in-scope challenges, submit reasoned response and revised BU draft, attach evidence | Approve own response, override G4 hard controls, sign G5 or publish G6 merely by role `budget_owner` |
| FP&A Analyst | Prepare challenges, compare revisions, coordinate response owners, create G4 package, explain gaps | Modify signed G3 candidate in place, approve own budget at G5, publish official version |
| Financial Controller | Verify reconciliations, target consistency, accounting, 3-statement completeness and G3 receipt; may sign control evidence | Waive BS/CF/SoD hard failures; perform G6 without publisher authority |
| Head of FP&A | G4 business decision, G5 final approval if independent under SoD, business overrides with written reasons, reopen under policy | Bypass hard controls, act as another person's publisher by `any gate` super-approver |
| FP&A Publisher | G6 release authority, verify publication manifest, evidence and delivery state | Change financial values, bypass G5 or self-sign G5 and G6 on same budget revision |
| Data Steward | Resolve data quality anomalies, source vintage/tie-out certificates | Approve financial targets or budgets solely by technical admin access |
| Treasury / HR | Review specialist constraints and aggregate workforce/treasury evidence | Leak position-level salary, approve general business gates by specialist role alone |
| AI Budget Challenger / Review Agent | Read permitted facts; draft hypotheses, compare options, propose decisions; cite receipts | Write official numbers, route/approve gate, publish, override or self-assign a human approver |

If no independent authorized Head/Publisher is available, the gate **waits/escalates**. Do not silently replace with CFO or Admin. A new policy to authorize a different business approver is a separate explicitly reviewed and auditable configuration decision, with SoD preserved.

---

# 2. Current repository baseline (verified by code read)

## 2.1 Reusable code — do not discard

| Existing component | Repo path | Verified behavior / reuse verdict |
|---|---|---|
| Annual budget six-stage template | `modules/budgeting_fpa/processes/W01_annual_budget.yaml` | G4/G5/G6 exist with `postgate_review: required`; new immutable template version needed |
| Approval and post-gate decision runtime | `auto_ontology/server/work/{decisions,gate_review,runtime,gates}.py` | Idempotent human Work decisions, postgate check, hard-vs-business blocker, stale handling, reopen, on-passed hooks |
| Work audit and evidence | `auto_ontology/server/work/{store,decisions,evidence,prework}.py` | Append-only decision/event/manifest structures and tenant hash-chain; extend not replace |
| FP&A controls | `auto_ontology/server/fpa/controls.py` | Finance check registry, candidate resolver and W01 G5/G6 hook; must fix candidate binding |
| Budget lines + target reconciliation | `auto_ontology/server/fpa/plans.py`, `modules/budgeting_fpa/engine/budget.py` | Deterministic account-budget spread and target reconciliation; retain decimal rounding |
| Integrated statements | `modules/budgeting_fpa/engine/statements.py` | P&L, BS, CF, FTE checks; use only after budget-specific input mapping and accurate source scope |
| Forecasting | `auto_ontology/server/predict/`, `auto_ontology/server/fpa/forecast.py` | Official forecasting is separate from released business outlook; no duplicate prediction engine |
| Scenario and optimizer kernels | `modules/budgeting_fpa/engine/{scenario,montecarlo,sensitivity,optimize}.py` | Numerical primitives; full product-level release still not verified; only versioned optional supporting evidence |
| FP&A Workspace panel | `frontend/components/fpa/WorkspacePanel.tsx` | Legacy state/review UI and action drawer; port behavior into Project/Task Cockpit, retire screen link |
| Reusable financial widgets | `frontend/components/packs/{DashboardGrid,CustomDashboard,PackDashboard}.tsx` and `predict/ForecastWidget.tsx` | Keep charts, modal behavior, version-aware finance widgets; integrate through Step 02 registry |

## 2.2 What the current repo does **not** prove

- A typed, versioned challenge case is not present in W01's challenge form; it is a string field (`w01-challenge.schema.json`).
- G4 does not validate full challenge coverage; it only lists budget-total checks.
- G5 uses `_model_for` that may validate the current working forecast rather than the candidate budget.
- `plans.content/plan_hash` is not sufficient as a G4–G6 release candidate hash.
- `plans.freeze` records approved/published state and a snapshot, but an atomic, versioned **downstream delivery** process is not evidenced.
- An official FY2027 budget has not been shown to exist and pass all gates for Qarnet.
- Prior Step 05–07 critical changes have not been merged into the checked `main` commit.

## 2.3 Qarnet demonstration facts, not assumptions

- `qarnet_energy_group`: fictional oil & gas group with five legal entities / five business units in documented fixture, AED reporting unit (display millions), synthetically generated data.
- Closed warehouse actuals to **2026-10**; 2026-11 onward are forecast/planning periods, not closed actuals.
- The committed fixture's `forward_periods` list ends **2027-10**. Complete FY2027 requires adding **2027-11** and **2027-12** to a governed planning horizon and rerunning all financial verifications.
- Qarnet sample `cash_floor=6,000,000,000 AED` is expressed at **group** level in fixture metadata; the model policy currently may apply an entity-level floor. Reconcile this policy basis before G5. Do not duplicate the group floor per legal entity without explicit policy.
- Qarnet may have draft budget lines and synthetic cases, but neither a signed TargetSet nor official G5/G6 release should be assumed from fixture presence.

## 2.4 Version-resolved Work behavior

A running process must use its **pinned `process_template_version`**, including the actual route key, approver and `independent_signoff` flag. A newer template applies only to new processes or to a controlled, separately approved migration. A frontend should not infer a gate based only on `template_key=W01` or hardcode a new route before the migration is verified.

---
# 3. Canonical financial and governance contract

## 3.1 Pinned input vector

One `BudgetReleaseCandidate` contains these immutable references; none may be resolved as `latest` during G4/G5/G6:

| Required ref | Exact identity/hash | Owner of truth | Guard |
|---|---|---|---|
| W01 Process | `process_id`, published `template_version_id`, template hash | Work runtime | Never overwrite template in place |
| Baseline | `baseline_id`, `baseline_hash`, source vintages, cutoff | Financial Baseline service (Step 05) | Certified source and as-of >= policy; closed 2026-10 for demo |
| TargetSet | `target_set_id`, `target_hash`, G1 decision ID | Target Processing (Step 06) | Approved, FY2027 scope, all 12 periods if monthly |
| G2 BU coverage | `submission_manifest_id/hash`, individual accepted submission revision IDs, exceptions | Budget Step 07 | Exact expected BU set, signatures, exception validity |
| G3 Financial Budget Run | `budget_finance_run_id`, `input_hash`, `result_hash`, controls | Budget Step 07 -> existing statements engine | Same budget candidate, no forecast fallback |
| Budget revisions | `budget_revision_id`, account/driver/workforce/capex revision hashes | Budget engine/data store | Not mutable after signed reference |
| Challenge | `challenge_round_id/hash`, per-case state and evidence | Step 08 | All material findings resolved or explicitly reviewable |
| Versions | `metric_def_versions`, source vintage vector, FX vintage, consolidation policy hash, template/policy hashes | Metric/DQ registries and Work | Change invalidates candidate before decision |
| AI evidence | `prompt_version`, `agent_run_id`, tool receipts, cited claim hashes | Agent Registry and Work | Advisory only; must not determine truth |

**Canonical release hash:**

```text
budget_content_hash = SHA256(canonical_json(account_rows, drivers, workforce,
                         capex, eliminations, target_projection, period_calendar))

financial_run_binding_hash = SHA256(canonical_json(
    budget_content_hash, baseline_hash, approved_target_hash,
    source_vintages, metric_versions, engine_version, engine_input_hash,
    engine_result_hash, finance_control_receipts))

challenge_hash = SHA256(canonical_json(rounds, ordered_cases,
                  challenge_resolutions, responses, evidence_refs, policy_versions))

candidate_hash = SHA256(canonical_json(
    tenant, process, fiscal_year, entity_scope, currency,
    budget_content_hash, financial_run_binding_hash,
    g2_manifest_hash, g3_decision_id, challenge_hash,
    source_vintages, template_version_hash, policy_version_hash))
```

Use canonical UTF-8, sorted keys, explicit schema version, ordered lists with stable sort keys, timezone-aware UTC timestamps where they are *content data*, monetary `Decimal` strings with currency-specific precision and no NaN/Infinity. Exclude volatile `updated_at`, cached rendering output and UI-only state from the hash. A draft candidate can change only through a **new immutable revision**; a signed one cannot be re-hashed in place.

**Caveat:** a hash proves integrity/reproducibility of a payload, not legal authenticity by itself. Identity/session auth, append-only event chain, independent human decision and source access are separately enforced.

## 3.2 Semantic classes and financial correctness

| Value class | Data type | Validation and presentation |
|---|---|---|
| Actual closed period | `ACTUAL_CERTIFIED` | Warehouse sourced; immutable original vintage; a correction makes a new source version |
| Working FY2026 bridge | `BRIDGE_ASSUMPTION` | Nov/Dec 2026 if required; never labelled actual or official forecast |
| Official Predictive run | `PREDICTION_OFFICIAL` | Approved production model run; not budget approval |
| Released financial outlook | `BUSINESS_OUTLOOK_APPROVED` | Separate W02 gate; not implied by official model run |
| Draft budget | `BUDGET_DRAFT` | Editable through new revision only; not official |
| G3 reconciled budget | `BUDGET_RECONCILED` | Control-tested only; no G5 authority |
| G4 challenged/reviewed budget | `BUDGET_CHALLENGED` | Business reviewed, still not official |
| G5 approved | `BUDGET_APPROVED` | Frozen, exact candidate, not published |
| G6 published | `BUDGET_PUBLISHED` | Authoritative signed snapshot; delivery tracked separately |
| Historical superseded official budget | `BUDGET_SUPERSEDED` | Available as historic version; no retrospective overwrite |
| Synthetic Qarnet data | `SYNTHETIC_DEMO` as separate provenance flag | Never display without conspicuous synthetic disclaimer |

## 3.3 Financial formulas used in challenge and final approval

**Authoritative sources:** `budget.py` for budget line/target/period arithmetic, `statements.py` for integrated balance sheet and cashflow, `variance.py`/certified baseline for prior periods; `scenario.py` and `optimize.py` only as secondary evidence if separately released. Agents never compute finance truths.

1. `Revenue(period, entity) = Σ signed revenue lines`, generally positive; for an *approved causal mapping* `Revenue = Volume × Realised Unit Price` with documented unit/currency conversion and mix; cannot infer causality if driver model missing.
2. `COGS`, `Personnel`, `Other OPEX` are **negative profit-effect** values in ledger and planning contract. Expense-display positive cost is a UI transform, not the stored sign.
3. `EBITDA = Revenue + COGS + Personnel + Other OPEX`; do not add depreciation/interest/tax to EBITDA.
4. `EBIT = EBITDA + Depreciation` (expense stored negative), `PBT = EBIT + Interest` (negative finance expense), `Net Profit = PBT + Tax` (negative booked tax).
5. `Budget Gap = Like-for-like Bottom-up Submitted − Approved Top-down Target`. For EBITDA, positive usually exceeds target; for positive displayed cost budgets, interpret sign separately; no general `favorable` without metric semantics.
6. `Target Coverage % = Count(valid BU target/revision pairs) / Count(expected BU pairs)`; a signed exception is **reported separately** and is not a valid data row.
7. `Challenge Impact(metric) = Recalculated Revision Value − Pinned Previous Revision Value` on the **same scope, currency, periods, FX basis and engine version**.
8. `Group P&L = Σ leaf legal-entity P&L + explicit signed intercompany eliminations`. Do not duplicate parent/group financial rows or mix consolidation bases.
9. `Group Closing Cash(date)` is a **stock at date** after group treasury adjustments; never sum closing cash over months to represent a full-year cash amount.
10. `Cash Flow` (indirect or direct as configured) must tie to opening/closing balance, debt financing, CAPEX, interest/tax and working capital; missing movements are `UNVERIFIED`, never zero by convention.
11. `BS assets = liabilities + equity`, subject to configured measurement/currency rounding; existing cash tie and BS checks are hard G5/G6 requirements.
12. `Cost impact and EBITDA impact` after a challenge must come from a fresh FinanceRun, not a textual response or Scenario Challenger LLM estimate.
13. `Risk/headroom` (cash floor, facility, leverage) comes from a version-pinned policy and same FinanceRun; entity vs group floor must not be conflated.
14. `Capex deferral` retains the payable in later periods and flags out-of-horizon obligation; its status as optional optimization evidence is distinct from executable budget revisions.
15. `Workforce FTE` rolls by opening + hires − exits + transfers in − transfers out; HR detail remains restricted.

A valid G5 result includes at minimum: P&L, BS, CF and cash/BS reconciliations; cash/treasury constraint evidence; group and entity scope; specific FY2027 periods; budget versus approved targets; all material challenge dispositions; financial input and result hashes. Unsupported finance metrics are labelled **not certified**, not signed as passing.

## 3.4 Materiality and decision thresholds

Every challenge has `absolute_amount` and `relative_pct` computed from the same controlled budget/target figures, with a typed `MaterialityPolicyRef`. A zero denominator yields `relative_pct=null`, never `Infinity`. Policy fields define:

```yaml
challenge_policy:
  version: "proposed-v1"
  by_metric:
    ebitda: {absolute: "POLICY_DEFINED_AED", relative_pct: "POLICY_DEFINED"}
    revenue: {absolute: "POLICY_DEFINED_AED", relative_pct: "POLICY_DEFINED"}
    cash: {absolute: "POLICY_DEFINED_AED", relative_pct: "POLICY_DEFINED"}
  materiality_rule: "explicit AND/OR per metric; never silently infer"
  eligible_exception_categories: [timing, source_evidence_pending, commercial_assumption]
  disallowed_exception_categories: [tenant_scope, finance_tie, source_integrity, sod, hr_privacy]
  independent_challenge_review: true
  g5_approver_must_not_be_submitter: true
  g6_publisher_distinct_from_g5_approver: true
  max_iterations: "work-runtime configurable, bounded"
```

The committed Qarnet fixture has `materiality_pct=5` and `materiality_abs=AED 25m` for demo context; **do not turn those into universal Head FP&A approval tolerances**. Adopt policy via legitimate Admin/Finance sign-off and maintain versions. Hard controls are non-configurably non-waivable.

---

# 4. End-to-end processing: G3 handoff → G4 → G5 → G6 → Audit

## 4.1 State machine — explicit business meaning

```mermaid
flowchart TD
    A["G3 reconciled draft — exact manifest"] --> B["Open G4 challenge round"]
    B --> C["Issue cases to accountable owners"]
    C --> D["Evidence and owner responses"]
    D --> E{Revision required?}
    E -->|Yes| F["Create NEW draft revision + finance rerun"]
    F --> G["Revalidate G2/G3 dependencies and challenge"]
    G --> C
    E -->|No| H["G4 decision candidate and manifest"]
    H --> I{G4 Head decision + postgate review}
    I -->|Return| C
    I -->|Pass| J["G5 frozen candidate + independent finance controls"]
    J --> K{G5 authorized human approval + postgate}
    K -->|Return/block| C
    K -->|Pass| L["Approval certificate — APPROVED"]
    L --> M["G6 independent publisher checks exact hash"]
    M --> N{G6 human release + postgate}
    N -->|Return/block| C
    N -->|Pass| O["Atomic official snapshot + publication outbox"]
    O --> P["Official published version + delivery receipts"]
    P --> Q["Audit & Outcomes; consumers version-pinned"]
```

**No new Work step type is assumed.** The existing runtime supports human forms, human approvals, system validations and agent preparation, but not generic `PARALLEL_SPLIT`, `WAIT_EVENT`, or `PUBLISH`. Implement child challenge Work items and an outbox processor alongside the existing sequential W01 template. Only introduce any new Work step type after separate runtime implementation and tests.

## 4.2 Detailed processing matrix

| ID | Actor | Trigger / action | Required input | Durable output | Fail-closed condition |
|---|---|---|---|---|---|
| BR-01 | Work adapter | G3 signed postgate PASS | G2 manifest, G3 FinanceRun, G3 Work decision ID/hash | `ChallengeCycle` / G4 input candidate | G3 wrong budget revision/stale target or source |
| BR-02 | FP&A Analyst | Start challenge round | Approved targets, variances, source-backed observations | `ChallengeRound v1` with cases | Scope/FX/period incompatible |
| BR-03 | Deterministic checks | Rank challenge candidates | Metric registry, materiality, budget lines, G3 checks | Material `ChallengeObservation` | Missing metric/unit or invented causal attribution |
| BR-04 | Head/Controller | Assign reviews | Accountable BU/role and exact entity scope | Owner-assigned challenge Work items | Owner out-of-scope or self-review conflict |
| BR-05 | Owner | Respond | Challenge ID, version, evidence link, response type | `ChallengeResponse` revision and audit | Identity/role/version unsupported |
| BR-06 | FP&A Analyst | Propose revisions | Changes to draft budget/driver/workforce/capex | New BudgetRevision, changed-lines diff | Edits signed/released old revision |
| BR-07 | Finance engine | Recalculate | Exact new budget revision + pinned baseline/target/treasury policy | New FinanceRun + checks + result hash | BS/CF/closed actual/scope/2027 incomplete |
| BR-08 | Controller | Verify material financial changes | FinanceRun, G3 last accepted receipt, residual errors | `ChallengeRecalculationReceipt` | Invalid bridge or partial coverage |
| BR-09 | AI Challenger | Generate independent business brief | Governed challenge claims, response evidence, engine diffs | Draft supported hypotheses, options and citations | Hallucinated figure, tool scope denied |
| BR-10 | FP&A Analyst | Propose G4 closure | All case states and dispositions | `ChallengeRoundManifest` + hash | Any material case unresolved and not formally waived |
| BR-11 | Head FP&A | G4 human decision | Exact candidate + route, rationale, source manifest | Work decision and queued postgate review | Stale hash or SoD/hard failure |
| BR-12 | Work postgate | G4 review | Candidate + deterministic receipts + bounded LLM review | PASS/ADVISORY/BLOCKER/STALE | Any hard fail; no override allowed |
| BR-13 | System | Freeze G5 candidate | G4 review PASS, latest verified finance run | `BudgetReleaseCandidate` + lock, review packet | Any change since G4 or missing independent evidence |
| BR-14 | Head FP&A | G5 final decision | Candidate, mandatory controls, route, signed rationale | Work decision record (pending review) | Submitter/approver conflict, wrong version |
| BR-15 | Work postgate | G5 independent review | G5 candidate exactly as signed | Signed `BudgetApprovalCertificate` + `APPROVED` state only on PASS | G5 candidate changed, finance mismatch |
| BR-16 | Publisher | Prepare G6 | G5 certificate, frozen budget, release controls | `PublicationManifest` and validation receipts | No approved revision, unauthorized publisher |
| BR-17 | Publisher | Confirm G6 | Exact G5 hash and target consumer set | Human Work release decision (pending review) | Same actor as G5, changed hash |
| BR-18 | Work postgate | Verify and publish | G6 Work decision, policy, locked candidate | Atomic official budget snapshot, outbox event, audit | Any manifest/source mismatch; publication tx aborts |
| BR-19 | Outbox service | Consume publish event | Published immutable ID, version, audience | Consumer delivery/readback receipts | Retry idempotently; never publish different content |
| BR-20 | Widget/data layer | Switch relevant version bindings | Certified official product ID/version | Typed widget refresh and cache invalidation | No mixed old/new version in one response |
| BR-21 | Work / Project | Complete W01 and archive | G6 approved official snapshot, audit/event chain | Project `Audit & Outcomes`; delivery status disclosed | History lost, snapshot mismatch, closure without official record |
| BR-22 | Auditor | Export/read dossier | Tenant scoped identity, audit permission | Redacted signed dossier, export event | HR leakage, wrong tenant, broken hash chain |

## 4.3 Challenge case lifecycle

```text
OPEN
  -> ASSIGNED -> OWNER_RESPONDED
  -> (ACCEPTED_NO_CHANGE | REVISION_PROPOSED | NEEDS_EVIDENCE | DISPUTED)
  -> FP&A_REVIEWED
  -> (RESOLVED | ACCEPTED_RISK | REJECTED | REOPENED)
```

- `ACCEPTED_RISK` is only available for *policy-eligible business* matters, with Head FP&A reason, residual risk, exposure and signed authority. It never dismisses a hard control.
- `REJECTED` with material unresolved concern cannot quietly count as G4 completed. The G4 candidate must show the disposition and rationale; the Head either explicitly accepts business risk, returns for revision or blocks.
- `REOPENED` creates a new round/revision and retains old signed records.
- `NEEDS_EVIDENCE` means no unverified claim is upgraded to evidence automatically.
- Owner replies are attributable to a human identity; agent suggestions are labelled proposed.

## 4.4 Challenge classes and evidence rules

| Class | Trigger | Expected evidence | Server calculation |
|---|---|---|---|
| Revenue price/volume/mix | Large revenue gap, driver sensitivity | Actual/budget approved quantities, signed price assumptions, external market vintage | Reprice with explicit supported driver model; else `NO_CAUSAL_MODEL` |
| Oil/gas operations | Production volume, lifting cost, gas throughput and refinery turnaround | Synthetic demo operations driver tables, maintenance plans, entity IDs | Deterministic mapping when supported; do not infer causal share from correlation |
| Discretionary OPEX | Material cost variation or challenge savings | Cost-center/account classification, policy, owner response | Recompute expense in profit-effect sign |
| Workforce | Headcount / pay rate / benefit movement | Aggregated HR version + restricted specialist approval | FTE rolls + financial personnel calculation; no individual pay export |
| CAPEX / projects | Phasing, milestone/revenue/cash effect | CAPEX project approvals, supplier contract schedules | Cash timing + PPE/DP + out-of-horizon obligation checks |
| Treasury / working capital | Cash floor, DSO/DPO, facility or dividend assumptions | Treasury policy, BS opening, FX and approved debt facility | Same integrated statement model and policies |
| Intercompany and consolidation | Group totals inconsistent with BU values | Elimination policy, debit/credit references, entity mapping | Legal entity sum + elimination ledger; residual proof |
| Scenario evidence | Business alternative suggested | Saved ScenarioRef/hash, solver/run version, independence status | Optional explanatory comparison; never approved budget automatically |
| Decision Optimization | Candidate saving/capital allocation alternative | Verified feasible proposal and full obligations | Proposed financial effect only after accountant/owner selects change to draft |
| Data and external indicators | Market quote/source or missing document | Versioned document/external series published-on, tenant disclosure | Prevent lookahead, wrong vintage or unsupported attribution |

## 4.5 Example Qarnet challenge — illustrative only, NO invented actual value

**Case:** Refining business unit proposes to shift a scheduled turnaround CAPEX item from a FY2027 month to a later period. The source fixture includes turnaround-related data, but this specification **does not claim a particular project cash amount or accepted deferral exists**.

1. Controller selects a tagged CAPEX line and exact FY2027 month, confirms its legal entity, GL/cost center and spending authorization.
2. Deterministic tools compute old and proposed timing; if spending leaves Dec 2027, record **a payable/commitment after FY2027**; do not make it disappear.
3. Budget Owner attaches a dated work program and accountable approval. Treasury checks any minimum cash/facility effect.
4. AI Challenger summarizes evidence and flags obligations in later years; it does not reclassify fixed contractual CAPEX as discretionary.
5. FP&A explicitly accepts or rejects the revision, creating a *new* BudgetRevision and a recalculation. G4 references that exact revision, not a floating chart value.
6. A change to published/approved budget, if required later, goes through a **controlled supplementary budget or amendment cycle**; it cannot edit the signed source.

## 4.6 Rework, version invalidation and iteration bounds

Every material `ChallengeResponse`, budget edit, source/certificate change, metric/treasury policy version change or G2 exception expiry invalidates open `G4Candidate`, G5 preapproval packet and any pending G6 package. `STALE_CANDIDATE` is a conflict, not an advisory. A new human review and finance rerun are required. Historic G4/G5 decisions remain stored but are not silently reattached to new content. Keep Work's bounded iteration/reopen policy and implement an explicit escalation when max iterations reached; never overwrite a completed previous step instance.

---
# 5. Detailed G4 — challenge and review mechanics

## 5.1 Inputs and deterministic challenge generation

**Gate input:** `ReconciledBudgetCandidate` from Step 07 G3, pinned budget revision, expected BU coverage and accepted exceptions, FinanceRun, financial control receipts, approved target/baseline refs and metric versions.

Challenge creation has two layers:

- **Deterministic detectors** first calculate threshold breaches, target gaps, known unresolved BU lines, finance-control anomalies and driver changes. They produce `ChallengeObservation` with `metric_id`, entity/BU, annual or monthly window, unit, amount, comparison_ref, source locator and detector version.
- **AI Challenger** may group related observations, explain context and generate hypotheses/questions. It cannot invent observations, create fake calculated amounts or upgrade an unsupported hypothesis to `VERIFIED`.

If a metric's allocation rule or P&L sign is unknown, detector emits `NOT_COMPARABLE` with a missing-definition issue; it does not classify the outcome as safe. Target-vs-budget reconciliation must use Step 06 exact target scope and Step 07 signed budget lines.

## 5.2 Business challenge scoring (illustrative policy, not inferred mandate)

Potential prioritization:

```text
materiality_score = max(absolute_gap / explicit_abs_threshold,
                        absolute_gap_pct / explicit_pct_threshold)

coverage_penalty = f(missing_months, missing_BUs, stale_source, ambiguous_mapping)

review_priority = policy-defined combination of materiality, quality, liquidity and deadline
```

These are **triage scores only**. A ranking is not a financial control, causal proof or approval. `materiality_score` is null if thresholds not configured; missing thresholds cause policy setup, not implicit zeros. Document sign logic (`revenue`, negative expenses, cash position) in the detector registry.

## 5.3 Challenge creation and assignment

`POST /api/finance/budgets/{budget_id}/challenge-rounds` must:

1. Check `fpa:read`, authorized `budget:challenge:create` (new permission), tenant, exact entity scope and W01 process state after G3 PASS.
2. Recompute the candidate descriptor from the frozen Step 07 G3 manifest, not browser JSON.
3. Idempotently create a new round keyed by `(tenant, W01 process, g3_hash, round_iteration)`.
4. For every automatic observation, persist one case with immutable formula and references; assign only humans with both an appropriate Work role and exact data scope.
5. Distinguish `auto_generated` and `human_raised` cases; both require source provenance and author.
6. Put a Task Cockpit Work item in each owner queue (or refer to an existing canonical child task); do not invent parallel process-step semantics.
7. Record an audit event, work item links and a redacted summary visible to FP&A.

A human may add a case with supported evidence even below threshold; manual priority may be overridden with a reason, but a hard finance failure cannot be hidden by lowering priority.

## 5.4 Owner response form (typed, not free-text only)

```json
{
  "case_id": "case-id",
  "expected_case_version": 4,
  "response_type": "propose_revision",
  "statement": "Reason and source-backed explanation",
  "proposed_change_refs": ["draft-change-id"],
  "evidence_refs": [{"source_id":"document-id","version":"v3","locator":"page 5"}],
  "financial_impacts": [{"metric_id":"ebitda","value_source":"finance-run-id"}],
  "residual_risk": "What remains uncertain",
  "idempotency_key": "client-generated-durable-key"
}
```

`response_type` permitted values: `confirm_current`, `propose_revision`, `dispute`, `needs_evidence`, `withdraw_request`. A false or unverified source link cannot satisfy a mandatory evidence requirement. Owner may answer only their authorized BU/entity and not impersonate other BUs. Store old and new response versions.

## 5.5 Revision protocol

1. Draft a set of changes with provenance, author and expected revision version.
2. Validate line-account mappings, FY2027 period scope, business-owned cost center, profit-effect signs and eligibility of OPEX/CAPEX adjustments.
3. Run budget `spread` where explicitly requested; verify exact annual sum with largest-remainder rounding.
4. Create **new `BudgetRevision`**, leaving the source revision addressable and unchanged.
5. Assemble budget-specific finance inputs; independently run `statements.run` and internal control receipts on the new hash (Step 07 prerequisite).
6. Recompute G2 coverage impact (for changed BU submissions), target reconciliation, G3 finance integrity and material challenge metrics.
7. Persist revision delta, before/after run IDs, source vintage, agent observations and any stale previous gate state.
8. Set the challenge case `FP&A_REVIEWED` only after an authorized reviewer independently checks the new engine result.
9. If a source/FX/metric policy or approval changes, block the revision from G4 until rerun/recertification.

**No numerical input from an LLM may be written to the budget without a human action and server-side deterministic validation.** An AI-suggested scenario is a proposal, not a command to update the `fpa_budget_line` table.

## 5.6 Reconciliation after every challenge revision

| Check | Class | Failure action |
|---|---|---|
| Recompute G2 expected vs accepted BU revisions and signed exceptions | Hard | Invalid/missing unit blocks G4; exceptions must remain valid |
| Verify G1 TargetSet ID/hash and fiscal/calendar coverage | Hard | Stale/new target requires new source decision or approved amendment |
| Check actuals cutoff, source vintage and no closed-month rewrite | Hard | Failed = no candidate |
| Recompute 2027-01..2027-12 and separate 2026 bridge | Hard | Missing month = block |
| Verify entity/BU mappings, intercompany eliminations and group currency | Hard | Unsupported entity mapping = block |
| Recompute EBITDA, BS, cashflow and treasury from **budget version** | Hard | Fail/not run = block; never substitute forecast run |
| Show all material EBITDA/revenue/expense/working capital variances | Business + coverage | Unresolved material risk requires disposition at G4 |
| Verify FTE and CAPEX assumptions, category and commitments | Hard where control required | Escalate to HR/Treasury or fail |
| Verify new revision changed target gap, risk and constraints | Both | Recompute; no fabricated plug or hidden residual |
| Verify AI hypotheses are citations, not finance truth | AI governance | Strip unsupported claims, block release package if required evidence missing |

## 5.7 G4 close requirements

`ChallengeRoundManifest` must include **exact count of material cases** by `RESOLVED`, `ACCEPTED_RISK`, `REOPENED`, `NEEDS_EVIDENCE`, `DISPUTED`, `UNASSIGNED`; keep names, owners and separate source refs. A material `DISPUTED`, `NEEDS_EVIDENCE`, `REOPENED` or `UNASSIGNED` case blocks the G4 approving route. `ACCEPTED_RISK` requires a signed business exception with scope, rationale, expiry, materiality, financial exposure and policy authority. No unresolved hard finance failure can have that status. Nonmaterial open cases may remain as follow-up actions if policy permits and are visible in signed dossier.

`G4` decisions always capture `budget_revision_id/hash`, current finance run, `challenge_round_hash`, G3 hash and policy. Work postgate review must inspect those same refs. The route `send_back` resumes a new challenge round or owner task; `approve` progresses to G5 *only after postgate PASS or properly accepted advisory*.

## 5.8 G4 Work template patch (proposal only)

```yaml
# Update by publishing new W01 process-template version; do not overwrite running versions.
- key: challenge
  type: HUMAN_FORM
  stage: Challenge & revise
  title: Review structured challenges and revisions
  assignee: {role: fpa_analyst}
  form: forms/w01-challenge-v2.schema.json
  next: challenge_gate
- key: challenge_gate
  type: HUMAN_APPROVAL
  stage: Challenge & revise
  title: "G4 · Business challenge complete"
  assignee: {role: head_fpa}
  gate:
    id: G4
    name: Business challenge complete
    postgate_review: required
    agent: workflow_review
    controls:
      - fpa_challenge_manifest_current
      - fpa_challenge_material_cases_disposed
      - fpa_budget_candidate_exact
      - fpa_budget_finance_run_current
      - fpa_targetset_approved
      - fpa_source_vintage_current
    hard_controls:
      - fpa_challenge_manifest_current
      - fpa_challenge_material_cases_disposed
      - fpa_budget_candidate_exact
      - fpa_budget_finance_run_current
      - fpa_targetset_approved
      - fpa_source_vintage_current
    rework: challenge
  routes:
    - {key: approve, title: "Business challenges reviewed", next: approval_gate}
    - {key: send_back, title: "Return for revision", next: challenge, rework: true}
```

Check names above are **proposed** and need to be registered in the deterministic `work/gates.py`/module provider before the published version passes template validation. All existing run templates retain their original exact routes.

---

# 6. Detailed G5 — final budget approval and freeze

## 6.1 Final Approval Packet

Before a G5 Task Cockpit item may enter `AWAITING_APPROVAL`, prepare:

| Section | Minimum evidence | Derived from |
|---|---|---|
| Executive summary | FY2027 revenue, EBITDA, margin, cash date, CAPEX and constraint risk (unit, currency, quality label) | Budget `FinanceRun` only |
| Decision scope | Tenant, 5 Qarnet entities/BU if fixture has same scope, FY2027 12 periods, account hierarchy | Approved TargetSet and G2 manifest |
| Comparison | Approved FY2027 targets, like-period previous-year actuals/approved outlook where truly available | Step 05 Baseline + Step 06 TargetSet |
| Budget completeness | Exact accepted BU submission manifest, missing/waived, signed G2 exceptions | Step 07 |
| Financial integrity | Engine version, input and result hash, P&L/BS/CF control receipts | Step 07, refreshed after G4 |
| Challenge outcome | Cases opened/closed/accepted risk, accepted/rejected revisions, unresolved open items, signed G4 decision | Step 08 |
| Forecast / scenarios | Explicit approved business outlook and optional validated what-if cases, never as approved budget | Predictive/Scenario systems |
| Independent review | Controller evidence, policy and risk qualifications | Work evidence links |
| Freeze candidate | Canonical `BudgetReleaseCandidate` hash, all manifest versions | Release adapter |
| Rationale and alternatives | Approve, send back, escalate; choices actually defined in process template | Work runtime |

**Financial figures in the AI brief must be copied from deterministic tool outputs**, without agent recomputation, and each quantitative claim has its source, version, scope, period and currency.

## 6.2 G5 authorization and SoD

Authorize only a human with the required Head FP&A business authority and exact organizational/data scope, not an admin or `agent:` identity. Check `assignee.exclude: submitters` against the **recorded earlier W01 participant IDs**, not just the current role. Also deny if the Head is the accountable owner of a material BU submission or an acting self-reviewer under the current policy. If this makes G5 impossible for a one-person team, route to a separately authorized independent owner only after a **new policy decision**, not automatic privilege escalation.

G5 decision must be accompanied by an unambiguous reason for approving known residual business risks, or a return reason. Work's minimum rationale length is not sufficient as a finance business explanation if required policy text has a greater standard.

## 6.3 Mandatory G5 hard control set

| Hard control | Precise test |
|---|---|
| `fpa_budget_candidate_exact` | Candidate hash equals signed G4 hash and expected current budget revision |
| `fpa_targetset_approved` | TargetSet G1 certificate valid, correct scope, FY2027, same content hash |
| `fpa_submissions_manifest_valid` | No missing BU without valid signed exception; exceptions not expired |
| `fpa_challenge_g4_passed` | G4 human decision + postgate passed on same challenge hash |
| `fpa_budget_finance_run_current` | ModelInput/result hashes match signed candidate (no floating forecast) |
| `fpa_bs_balances` | Per legal entity / group BS tie on correctly consolidated 2027 months |
| `fpa_cash_ties` | CF↔cash closing/opening tie, before and after revision |
| `fpa_no_closed_period_change` | Earlier actuals, opening balances, source vintages unchanged |
| `fpa_fte_rollforward` | Aggregate opening/hires/exits/transfers/closing FTE consistency |
| `fpa_fx_consolidation_valid` | Reported currency/FX vintages/official consolidation rules |
| `fpa_source_vintage_current` | Data quality and reference versions in signed candidate remain valid |
| `fpa_security_sod_valid` | Tenant/scope/SoD exact and human signatory recognized |
| `fpa_no_hr_detail_leak` | HR restricted data absent from candidate and publicable snapshots |
| `fpa_period_complete` | **Jan–Dec 2027** fully present; bridge classification correct |
| `fpa_recompute_hash_matches` | Recomputed canonical budget/input/result/control hashes equal packet |

If treasury policy's minimum cash is `group` in Qarnet fixture, verify group floor at group level; do not reuse an entity-level check without matching policy semantics. The same applies to liquidity/facility caps, dividend schedules, FX and any consolidation elimination. Hard checks must not be configurable to pass based on a business override.

## 6.4 G5 transaction and postgate sequence

**Before Work human decision:** read exact candidate, control receipts, Work source freshness; expose approved route options only. 

**At human click:** Work `decisions.decide()` checks actor and SoD, current Work item version, evidence package freshness, route and gates, writes append-only decision + signed manifest, queues `postgate_review` in one transaction. **This is not yet final budget approval.**

**At postgate PASS:** under a DB transaction, lock candidate and plan revision rows, verify G4/G3/target/source references, budget content hash, policy and actor one more time; assert no conflicting G5 approval exists. Persist immutable `BudgetApprovalCertificate` with G5 Work decision ID, postgate review ID, exact release candidate hash, finance receipts, approver ID, date, scope and SoD receipt; then atomically mark that **exact revision** `APPROVED_PENDING_PUBLICATION`. Never mutate an earlier published revision. If the candidate changed between checks, abort with stale/blocked state; preserve the earlier Work decision and supersede review request through the canonical Work repair route rather than forge a new decision.

**After PASS:** G6 Task Cockpit is created from the approved certificate, not a floating current plan selection. A properly recorded business advisory acceptance (under Work policy) may proceed only if no hard check failed; it is included in the signed certificate.

## 6.5 Final approval certificate (proposed schema)

```json
{
  "schema_version": "ff.budget.approval.v1",
  "tenant_id": "qarnet_energy_group",
  "process_id": "work-process-ref",
  "budget_revision_id": "budget-revision-ref",
  "budget_release_candidate_hash": "sha256-value",
  "target_set_hash": "sha256-value",
  "g2_manifest_hash": "sha256-value",
  "g3_finance_run": {"id": "run-ref", "input_hash": "sha", "result_hash": "sha"},
  "g4_challenge_hash": "sha256-value",
  "g4_decision_id": "decision-ref",
  "g5_decision_id": "decision-ref",
  "g5_postgate_review_id": "review-ref",
  "approved_by": "authenticated-human-id",
  "sod_receipt_id": "receipt-ref",
  "approved_at": "ISO-8601-UTC",
  "currency": "AED",
  "periods": {"from": "2027-01", "to": "2027-12"},
  "status": "APPROVED_PENDING_PUBLICATION",
  "synthetic_demo": true,
  "certificate_hash": "sha256-canonical-payload"
}
```

All IDs/hashes in this example are **placeholders, not actual evidence**. `APPROVED_PENDING_PUBLICATION` is an official planning *approval state* but **not** official publication or SAP execution authority.

## 6.6 G5 template patch

```yaml
- key: approval_gate
  type: HUMAN_APPROVAL
  stage: Head approval
  title: "G5 · Final budget approval"
  assignee: {role: head_fpa, exclude: [submitters]}
  gate:
    id: G5
    name: Final budget approval
    postgate_review: required
    agent: workflow_review
    controls:
      - fpa_budget_candidate_exact
      - fpa_targetset_approved
      - fpa_submissions_manifest_valid
      - fpa_challenge_g4_passed
      - fpa_budget_finance_run_current
      - fpa_bs_balances
      - fpa_cash_ties
      - fpa_no_closed_period_change
      - fpa_fte_rollforward
      - fpa_fx_consolidation_valid
      - fpa_source_vintage_current
      - fpa_period_complete
      - fpa_security_sod_valid
    hard_controls:
      - fpa_budget_candidate_exact
      - fpa_targetset_approved
      - fpa_submissions_manifest_valid
      - fpa_challenge_g4_passed
      - fpa_budget_finance_run_current
      - fpa_bs_balances
      - fpa_cash_ties
      - fpa_no_closed_period_change
      - fpa_fte_rollforward
      - fpa_fx_consolidation_valid
      - fpa_source_vintage_current
      - fpa_period_complete
      - fpa_security_sod_valid
    rework: challenge
  routes:
    - {key: approve, title: "Approve exact budget", next: publish_gate}
    - {key: send_back, title: "Return for rework", next: challenge, rework: true}
```

The template is illustrative, but its *behavior* is mandatory. `G5` postgate must use proposed canonical candidate resolver for **this instance**; the current module-wide `fpa/controls.py candidate()` needs a new per-gate manifest resolver or a backwards-compatible dispatch by step key. Preserve W02–W07 candidate semantics.

---

# 7. Detailed G6 — independent publication, verification and distribution

## 7.1 Publish prerequisites

`PublicationManifest` may be prepared only from a valid `BudgetApprovalCertificate` and frozen revision. Preflight checks:

- `approved_candidate_hash == reconstructed_budget_release_candidate_hash`.
- No Work G4/G5 review in stale/pending/blocked state for same revision.
- Actor holds `fpa_publisher` / `fpa:publish` and exact scoped publisher rights, is **not** the G5 approving human, is not prohibited by SoD and is not an `agent:` identity.
- No prior official publication with the same `(tenant, FY, revision_hash)` other than idempotent replay; compare same client key and payload.
- Product includes complete required FY2027 months, signed currency and consolidation rules, immutable controls/certificates, synthetic flag and effective date.
- If an old official budget exists, the transition is a **versioned supersession** with audit; never destructive replacement.
- The actual consumer group (dashboard metrics, budget control, financial warehouse data products, ontology links) is identified in a typed `consumer_manifest`. Do not assume all consumers are already built.

## 7.2 Distinguish three publication facts

| Fact | State | Meaning |
|---|---|---|
| G5 finance approval | `APPROVED_PENDING_PUBLICATION` | Business authorizes candidate; users cannot represent as official distributed budget |
| G6 authority commit | `PUBLISHED` / `OFFICIAL` | Canonical financial budget snapshot + official authoritative pointer committed transactionally and hash-verified |
| Downstream distribution | `PENDING`, `PARTIAL`, `DELIVERED`, `FAILED` | Consumer-specific, independent delivery/refresh status; not conflated with authoritative publication |

This avoids impossible cross-database global transactions: **official means the authoritative canonical budget version is committed**, and all downstream consumers must use the same immutable version reference. A consumer that has not refreshed must explicitly present its previous version plus a `Refresh pending` badge, never mix records of both versions. A product policy may require specific consumers to report `DELIVERED` before the business announces rollout completion, without falsifying `PUBLISHED` state.

## 7.3 Atomic canonical publication transaction

**Pseudocode (proposed; not in repo):**

```python
with db.transaction(isolation="SERIALIZABLE") as tx:
    plan = tx.lock_budget_revision(tenant, revision_id)
    approval = tx.lock_approval(tenant, approval_id)
    assert plan.content_hash == approval.budget_content_hash
    assert candidate_hash_now(tx, tenant, revision_id) == approval.candidate_hash
    assert signed_source_versions_still_valid(approval.source_vintages, tx)
    assert latest_g6_human_and_postgate_passed(tx, tenant, approval_id)
    assert publisher_authorized_and_segregated(tx, g6_actor_id, approval.approved_by)
    assert all_hard_release_checks_pass(tx, approval)

    existing = tx.find_publication(tenant, fy, approval.candidate_hash)
    if existing:
        assert replay_request_is_semantically_identical(existing)
        return existing

    publication = tx.insert_immutable_publication(
        approval_ref=approval.id,
        manifest=canonical_publication_manifest(approval),
        content_hash=plan.content_hash,
        candidate_hash=approval.candidate_hash,
        state="PUBLISHED")
    tx.set_current_official_pointer(tenant, fy, publication.id, expected_previous_id)
    tx.supersede_previous_official_version(tenant, fy, publication.id)
    tx.append_audit_event("budget_official_published", publication.id,
                          human_actor=g6_actor_id, source_hash=approval.candidate_hash)
    tx.append_outbox("budget.published.v1", publication.id,
                     dedupe_key=f"{tenant}:{fy}:{publication.id}")

# Outside transaction: consumer deliveries are retryable and idempotent.
# Dashboard/ontology consumer fetches immutable publication.id only.
```

Operational constraints:

1. Re-use the **existing Work/fpa stores** and outbox patterns; integrate a `budget.published.v1` consumer into the existing dispatcher (new handler is required).
2. Avoid new API calls, expensive recalculation or LLM inference inside the DB transaction. Heavy checks run before; commit verifies pinned source revisions and immutable receipts under transaction locks.
3. Both budget revision and G5 approval are immutable; reject any attempted mutation via DB constraint/trigger and API.
4. If external warehouse version pointers require another DB, do not claim atomic cross-system commit. Outbox records pending delivery and consumers acknowledge **after readback hash equality**.
5. Transactions must be idempotent on `(tenant, fiscal_year, budget_revision_hash)` and the distinct client request idempotency key; same key with different payload is 409.
6. Publication failure leaves previous official version unchanged and records failure without half-published rows.
7. Never delete or overwrite a previously approved/official `fpa_artifact_snapshot`. Immutable corrections produce new version.

## 7.4 Consumer routing and handover

| Consumer | Input | Required behavior | Proof |
|---|---|---|---|
| Finance Data Product: `budget_official` (new versioned product) | Publication ID, FY, metric/map version | Publish canonical monthly account rows and version | Consumer readback + hash |
| `Performance & Control` | Explicit official budget version, scoped metrics | Compare actuals against **same** official budget version by period/BU | Widget response includes publication ID |
| `Planning & Decision Intelligence` | TargetSet, Budget official version, scenario refs | Show Approved/Published badges only with valid signed references; retain draft comparisons separately | Typed response and status |
| `CTRL-01/02` budget control | Budget code + official rows + transfers | Effective approved budget = official plan plus valid approved transfers, no double counting of commitments | Controls/availability parity |
| Company ontology/semantic graph | Budget publication/metric refs | Create versioned facts/relations and provenance; never change source facts in place | Semantic link status + lineage |
| W01 Project Space | Publication ID/hash, G6 review, delivery statuses | Mark business budget published and show outstanding delivery receipts | Audit & Outcomes |
| External reports/export | PublishedBudgetSnapshot | Export exact authorized scope/currency/year from immutable version | Export hash + actor audit |
| Future W02 forecasting/other W01 cycles | Approved published budget ref | Explicitly choose latest *at start* and pin it; do not float while workflow runs | Source version manifest |

**No SAP ERP writeback** is assumed. A later integration may propose an authorized writeback workflow with its own SoD, credentials and reconciliation—not a side effect of G6.

## 7.5 Downstream refresh and failure semantics

`PENDING → RUNNING → DELIVERED` if consumer returns `publication_id` and matching content hash. `RUNNING → FAILED_RETRYABLE` for transient outage with exponential backoff and bounded attempts; `FAILED_FATAL` for incompatible schema, wrong tenant, authorization or permanent hash mismatch. Operators see sanitized failure text and remediation. A retry must never publish a new version or alter the approval certificate. Audit all attempts and recoveries. A consumer returning a different publication hash is **security/integrity incident**, not a success warning.

## 7.6 G6 template patch

```yaml
- key: publish_gate
  type: HUMAN_APPROVAL
  stage: Publish
  title: "G6 · Independent budget publication"
  assignee: {role: fpa_publisher}
  gate:
    id: G6
    name: Independent budget publication
    independent_signoff: true
    postgate_review: required
    agent: workflow_review
    controls:
      - fpa_g5_certificate_valid
      - fpa_publication_candidate_exact
      - fpa_publish_hash_matches
      - fpa_publisher_independent
      - fpa_publication_consumer_manifest_valid
    hard_controls:
      - fpa_g5_certificate_valid
      - fpa_publication_candidate_exact
      - fpa_publish_hash_matches
      - fpa_publisher_independent
      - fpa_publication_consumer_manifest_valid
    rework: challenge
  routes:
    - {key: approve, title: "Authorize official publication", next: done}
    - {key: send_back, title: "Return for rework", next: challenge, rework: true}
```

**Caution:** `independent_signoff` is read by existing `decisions.super_approver` logic, but exact separate G5/G6 actor enforcement requires a **new deterministic control**; do not infer the tag alone ensures it. All referenced check names must exist before template publication.

## 7.7 Post-publication amendments, effective dates and supersession

- `PUBLISHED` budget cannot be edited. Later changes follow a separate supplementary/amended budget W01 release instance, with explicit original publication link, reason and approvals.
- Earlier official version remains addressable and reproducible; financial statement comparisons use the publication effective at the requested as-of version, never the latest silently.
- If publication is genuinely erroneous, perform controlled **superseding release** and warning/incident record, not deletion. Rollback of UI flags cannot delete signed publication.
- The official data product retains UTC approval/publish time, effective fiscal period range and source/cutoff metadata; a 2027 official budget cannot backdate as FY2026 actuals.
- Source changes after publication trigger a correction/reconsideration workflow; they do not silently rewrite the published budget's provenance or approval certificate.

---
# 8. Backend service design, migrations and compatibility

## 8.1 Architectural placement

Proposed split under existing Python services (filenames are **suggested**, not claimed present):

```text
auto_ontology/server/fpa/
  challenges.py           # CHALLENGE CASE/ROUND business policy and issue lifecycle
  budget_release.py       # G4/G5/G6 immutable candidate/cert/publication service
  budget_publish.py       # authoritative release transaction, outbox consumer adapter
  budget_readmodel.py     # public version-pinned scoped budget data product
  controls.py             # extend existing deterministic registered check provider
  plans.py                # preserve legacy plan compat; reject postapproval mutation
  store.py                # additive schema and append-only constraints

auto_ontology/server/work/
  gate_review.py          # preserve postgate model; typed per-gate candidate binding
  decisions.py            # preserve human decision/SoD + source hash chain
  templates.py            # validate new template; immutable published versions

modules/budgeting_fpa/
  engine/                  # KEEP: statements, budget, scenario, optimization kernels
  forms/
    w01-challenge-v2.schema.json
    w01-g5-approval.schema.json # optional typed declaration, not a substitute for decision
  processes/
    W01_annual_budget.yaml # publish new version, do not mutate running instances
  agents/
    ...existing agents...  # no unneeded new model-provider services

frontend/components/
  finance/budget/ChallengeWorkbench.tsx
  finance/budget/RevisionDiff.tsx
  finance/budget/ApprovalEvidence.tsx
  finance/budget/PublicationStatus.tsx
  work/                       # existing Task Cockpit; embed components
  packs/                      # existing widget grid; re-use
```

The canonical **financial truth** remains the budget/finance service and versioned data products; the Work engine owns human decisions, not duplicate approval flags. `budget_release` supplies a deterministic candidate provider and receives Work postgate hooks. Existing `fpa_plan` compatibility must survive until documented deprecation cutover.

## 8.2 Data model — entities and ownership

| Entity (new unless noted) | Responsibility | Key invariants |
|---|---|---|
| `BudgetRevision` | Full immutable financial contents (budget lines + driver/wf/capex refs) | Tenant, W01, FY, currency, content hash, parent revision; revision cannot change once referenced by gate |
| `ChallengeRound` | Scope/iteration/policy snapshot of business challenge | Exactly one active round per W01 challenge iteration, round hash on close |
| `ChallengeCase` | Material observation, accountable owner, state | Numeric observation source ref, metric definition, unit, typed status, version CAS |
| `ChallengeResponse` | Append-only human response and documents | Author/role, timestamp, case version, idempotency |
| `ChallengeDisposition` | FP&A/Head accepted/rejected/risk decision | Hard issues cannot be `ACCEPTED_RISK`; reason and evidence signed |
| `ChallengeRoundManifest` | Closed round, case receipts and finance revision | Stable canonical hash, immutable after G4 decision |
| `BudgetReleaseCandidate` | Exact candidate for G4/G5/G6 | Composite hash of financial, G2/G3, G4, source/metric/policy refs |
| `BudgetApprovalCertificate` | G5 postgate PASS, approved revision and human signature | Unique per tenant/process/candidate, immutable, no AI approver |
| `PublicationManifest` | G6 required scope, consumers, canonical budget metadata | Ref to G5 certificate, exact publication content hash |
| `PublishedBudgetSnapshot` | Official frozen financial budget version | Unique publication ID, FY, tenant, content hash, previous version link, no UPDATE/DELETE |
| `PublicationDeliveryReceipt` | Per consumer outbox acknowledgement | Consumer+publication unique; expected/actual hash; retry state |
| Existing `fpa_plan` | Compatibility projection for old consumers | Only migration-safe status mirrors, not new release authority |
| Existing `work_event` and manifests | Historical integrity and Work evidence | Append-only, tenant chain; release event links certificate IDs |

## 8.3 Proposed additive PostgreSQL migration (abridged but deployable shape)

All table names below are proposed. Preserve existing `fpa_*` data; migration must be reversible without rolling back immutable official financial history. Use specific row types/constraints in final migration and enforce tenant composite FKs where possible.

```sql
CREATE TABLE IF NOT EXISTS ff_budget_revision (
    tenant_id text NOT NULL,
    id text NOT NULL,
    process_id text NOT NULL,
    fiscal_year int NOT NULL,
    parent_revision_id text,
    source_plan_id text NOT NULL,
    content_hash text NOT NULL,
    content_schema_version text NOT NULL,
    content jsonb NOT NULL,
    financial_run_id text,
    source_versions jsonb NOT NULL,
    synthetic_demo boolean NOT NULL DEFAULT false,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, process_id, content_hash)
);
CREATE INDEX IF NOT EXISTS ix_ff_budget_revision_process
    ON ff_budget_revision (tenant_id, process_id, fiscal_year, created_at);

CREATE TABLE IF NOT EXISTS ff_challenge_round (
    tenant_id text NOT NULL,
    id text NOT NULL,
    process_id text NOT NULL,
    from_budget_revision_id text NOT NULL,
    to_budget_revision_id text,
    iteration int NOT NULL CHECK (iteration > 0),
    status text NOT NULL CHECK (status IN ('open','closing','closed','superseded')),
    policy_version text NOT NULL,
    manifest_hash text,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, process_id, iteration),
    FOREIGN KEY (tenant_id, from_budget_revision_id)
        REFERENCES ff_budget_revision (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_challenge_case (
    tenant_id text NOT NULL,
    id text NOT NULL,
    round_id text NOT NULL,
    entity_id text NOT NULL,
    bu_id text,
    metric_id text NOT NULL,
    metric_version text NOT NULL,
    period_from text,
    period_to text,
    observation jsonb NOT NULL,
    source_refs jsonb NOT NULL,
    material boolean NOT NULL,
    status text NOT NULL,
    owner_id text,
    version int NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, round_id) REFERENCES ff_challenge_round (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS ix_ff_challenge_case_round
    ON ff_challenge_case (tenant_id, round_id, status, material);

CREATE TABLE IF NOT EXISTS ff_challenge_response (
    tenant_id text NOT NULL,
    id text NOT NULL,
    case_id text NOT NULL,
    case_expected_version int NOT NULL,
    response_type text NOT NULL,
    response jsonb NOT NULL,
    author_id text NOT NULL,
    idempotency_key text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, case_id) REFERENCES ff_challenge_case (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_budget_release_candidate (
    tenant_id text NOT NULL,
    id text NOT NULL,
    process_id text NOT NULL,
    budget_revision_id text NOT NULL,
    candidate_hash text NOT NULL,
    candidate jsonb NOT NULL,
    state text NOT NULL CHECK (state IN ('draft','g4_passed','g5_pending','approved','superseded')),
    version int NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, process_id, candidate_hash),
    FOREIGN KEY (tenant_id, budget_revision_id)
        REFERENCES ff_budget_revision (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_budget_approval (
    tenant_id text NOT NULL,
    id text NOT NULL,
    process_id text NOT NULL,
    candidate_id text NOT NULL,
    candidate_hash text NOT NULL,
    g5_decision_id text NOT NULL,
    g5_postgate_review_id text NOT NULL,
    approved_by text NOT NULL,
    certificate jsonb NOT NULL,
    certificate_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, process_id, candidate_hash),
    UNIQUE (tenant_id, g5_decision_id),
    FOREIGN KEY (tenant_id, candidate_id)
        REFERENCES ff_budget_release_candidate (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_budget_publication (
    tenant_id text NOT NULL,
    id text NOT NULL,
    fiscal_year int NOT NULL,
    approval_id text NOT NULL,
    g6_decision_id text NOT NULL,
    g6_postgate_review_id text NOT NULL,
    candidate_hash text NOT NULL,
    content_hash text NOT NULL,
    publication jsonb NOT NULL,
    publication_hash text NOT NULL,
    previous_publication_id text,
    effective_at timestamptz NOT NULL,
    published_by text NOT NULL,
    synthetic_demo boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, fiscal_year, candidate_hash),
    UNIQUE (tenant_id, g6_decision_id),
    FOREIGN KEY (tenant_id, approval_id) REFERENCES ff_budget_approval (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_budget_official_pointer (
    tenant_id text NOT NULL,
    fiscal_year int NOT NULL,
    publication_id text NOT NULL,
    pointer_version bigint NOT NULL DEFAULT 1,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, fiscal_year),
    FOREIGN KEY (tenant_id, publication_id) REFERENCES ff_budget_publication (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS ff_budget_delivery (
    tenant_id text NOT NULL,
    publication_id text NOT NULL,
    consumer_key text NOT NULL,
    status text NOT NULL CHECK (status IN ('PENDING','RUNNING','DELIVERED','FAILED_RETRYABLE','FAILED_FATAL')),
    expected_hash text NOT NULL,
    actual_hash text,
    attempts int NOT NULL DEFAULT 0,
    last_error_code text,
    last_attempt_at timestamptz,
    delivered_at timestamptz,
    PRIMARY KEY (tenant_id, publication_id, consumer_key),
    FOREIGN KEY (tenant_id, publication_id) REFERENCES ff_budget_publication (tenant_id, id)
);
```

**DB enforcement still required (not shown above):** append-only triggers on approval, publication, responses, signed round manifest and source revisions; actor/tenant checks at service layer; stable single official pointer; updates with optimistic CAS; pinned `work_decision` and postgate foreign-key integrity; signed synthetic provenance; strict `CHECK` on IDs/amounts/periods; row-level tenant data security strategy consistent with current tenancy; `work_event` bridge and cryptographic hashes. SQL snippet is a **draft of additive schema**, not a ready-to-run complete migration: do not deploy without concrete verification of existing sequence/DDL and trigger compatibility.

## 8.4 Compatibility with legacy fpa_plan/fpa_artifact_snapshot

Existing `fpa_plan.kind` and `status` have fixed enum values. Keep them unchanged during transition. The new release tables are authoritative for candidate/certificate/delivery; `fpa_plan` remains a compatibility projection on its original status enum (`approved`, `published`, etc.). When G5 passes, optionally mirror the approved content status. When G6 passes, mirror published status and existing snapshot `budget_published` **in the same authoritative transaction** with the new snapshot pointer, or reconcile from the new canonical publication after commit with observable pending status. Do not create two independent official versions.

Old `plans.freeze` can be retained as a compatibility wrapper only if it validates the new certificate and hash and uses the canonical transaction; cannot be the independent authority. Existing user edits to `fpa_budget_line` must refuse approved/published revisions and changes to old signed source snapshots at both API and DB layers.

## 8.5 Publication event contract

```json
{
  "event_type": "budget.published.v1",
  "event_id": "stable-event-id",
  "correlation_id": "w01-process-ref",
  "tenant_id": "qarnet_energy_group",
  "fiscal_year": 2027,
  "publication_id": "immutable-ref",
  "publication_hash": "sha256-hex",
  "budget_content_hash": "sha256-hex",
  "approval_certificate_id": "immutable-ref",
  "source_manifest_hash": "sha256-hex",
  "official_effective_at": "ISO-8601-UTC",
  "synthetic_demo": true,
  "schema_version": 1
}
```

No raw HR/personnel-level records in events. Consumers authenticate service identity and check tenant; source IDs are opaque. Event delivery at-least-once with idempotent consumer key and content-addressed readback. Store schema_version, reject incompatible consumer without calling delivery successful.

## 8.6 API contracts (proposed routes; none claimed implemented)

| Method/path (proposed) | Purpose | Required request data | Response / errors |
|---|---|---|---|
| `GET /api/finance/budgets/{id}/release-context` | Read exact process/current G3/G4 candidate | process_id and scoped auth | version, ref hashes, readiness, `not_ready` reasons |
| `POST /api/finance/budgets/{id}/challenge-rounds` | Start round | expected G3 hash, process ref, idempotency | 201/200, round ref, 409 stale |
| `GET /api/finance/challenges?process_id=` | Scoped list | filters, page, category | case list with control receipts |
| `POST /api/finance/challenges/{id}/responses` | BU owner answer | response_type, evidence, expected case version, idempotency | 201 response, 403 scope, 409 conflict |
| `POST /api/finance/challenges/{id}/revisions` | Propose budget change | budget revision, expected version, line changes | draft change ID, not auto-applied |
| `POST /api/finance/budgets/{id}/recalculate` | Finance run | exact draft revision hash, source refs, idempotency | FinanceRun job ID, control statuses |
| `GET /api/finance/budgets/{id}/revision-diff` | Before/after comparison | from/to revision refs | same-basis statement diffs and source hash |
| `POST /api/finance/challenge-rounds/{id}/close` | Propose G4 case closure | expected round version, dispositions | round manifest ID/hash or typed blockers |
| `GET /api/finance/budgets/{id}/g4-package` | G4 decision facts | candidate ref | exact current Work package and allowed routes |
| Existing Work decision endpoint | Execute G4/G5/G6 human route | item_id, expected Work item version, route, rationale, package ID, idempotency | Work decision ID + pending postgate |
| `GET /api/finance/budgets/{id}/g5-candidate` | Verify final approval evidence | budget revision + process | candidate hash, finance tie receipts, signed challenge |
| `GET /api/finance/budgets/{id}/approval-certificate` | Read approved frozen version | approval ref | signed G5 cert if postgate PASS |
| `GET /api/finance/budgets/{id}/publication-manifest` | Prepare G6 | approval ref | publisher-ready checks and consumer manifest |
| `GET /api/finance/budgets/{id}/publications` | List versioned official releases | year and scope | publication refs and effective dates |
| `GET /api/finance/budgets/publications/{pub}/status` | Trace deliveries | publication ID | per-consumer status, hashes, attempts, errors |
| `POST /api/admin/finance/budget-deliveries/{id}/retry` | Operational replay | consumer, reason, idempotency | retry accepted; not a new publication |
| `GET /api/finance/budgets/publications/{pub}/read-model` | Scoped official budget facts | publication ID, metric/filter period | only publication-stamped values |
| `GET /api/work/projects/{id}/audit-outcomes` | Closed project dossier | Work auth and scope | G1..G6 chain, certificates, delivery state, redactions |

**Important:** do not add a second custom G5/G6 `approve` endpoint that bypasses `auto_ontology/server/work/decisions.py` human route and `gate_review.py`. These API additions prepare/read governed artifacts; final authority stays with Work.

## 8.7 Example recalculation request / response

```json
{
  "process_id": "w01-process-ref",
  "budget_revision_id": "budget-revision-id",
  "expected_content_hash": "sha256",
  "baseline_ref": {"id": "baseline-ref", "hash": "sha256"},
  "target_set_ref": {"id": "target-ref", "hash": "sha256"},
  "source_vintage_hash": "sha256",
  "periods": ["2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06",
              "2027-07", "2027-08", "2027-09", "2027-10", "2027-11", "2027-12"],
  "idempotency_key": "durable-client-key"
}
```

Response:

```json
{
  "finance_run_id": "run-ref",
  "budget_content_hash": "sha256",
  "engine_version": "pinned-engine-version",
  "input_hash": "sha256",
  "result_hash": "sha256",
  "financial_checks": [
    {"code": "bs_balances", "state": "PASS", "receipt_id": "receipt-id"},
    {"code": "cash_ties", "state": "PASS", "receipt_id": "receipt-id"}
  ],
  "full_fy2027_coverage": true,
  "synthetic_demo": true,
  "is_official": false
}
```

No mocked green controls: the examples above show **the intended response shape**, not a real engine-run result.

## 8.8 Error codes and client behavior

| Code/status | When | UI/client action |
|---|---|---|
| 401 `UNAUTHENTICATED` | Missing signed identity | Sign in; no partial data |
| 403 `ACCESS_DENIED` | Wrong role/BU/tenant | Hide business action; record authorized failure log |
| 403 `SOD_DENIED` | Same actor G5/G6 or self-review | Explain independent reviewer needed; no override UI |
| 404 `NOT_FOUND` | Resource absent or not visible | Same surface for wrong tenant and absent ref |
| 409 `STALE_CANDIDATE` | Budget, G2/G3/G4, source or Work package changed | Show exact changed refs; require new run/review |
| 409 `CONCURRENT_REVISION` | Version CAS failed | Refresh diff and reapply controlled changes |
| 409 `ALREADY_PUBLISHED` | Incompatible duplicate/changed payload | Do not overwrite; fetch historic publication |
| 422 `HARD_CONTROL_FAILED` | BS/CF/source/SoD/period error | Display deterministic control receipts; prevent approve |
| 422 `CHALLENGE_INCOMPLETE` | Material cases unresolved | Return to owner/workbench |
| 422 `MISSING_EVIDENCE` | Absent required source/decision claim | Request evidence; no AI-made substitute |
| 422 `CURRENCY_NOT_COMPARABLE` | Different FX and unit bases | Require explicit versioned normalization |
| 503 `SOURCE_UNAVAILABLE` | Required source verification unavailable | Fail closed, queue recheck; no publication |
| 503 `CONSUMER_DELIVERY_UNAVAILABLE` | Downstream outbox consumer failed | Official publication remains as committed if valid; label delivery status and retry |

Never convert a server rejection into a snackbar-only success or silently retry a different financial revision. Client user-facing errors must name the meaningful failure without leaking unauthorized source contents.

---
# 9. AI sidekick and Agent Registry — full prompt specifications

## 9.1 Design principle and registry mapping

The model is a **reasoning and writing assistant**, never the finance ledger or release controller. Existing `finance_review`, `work_preparer` and `workflow_review` agents and Work's postgate policy are reused and extended through Step 03 Agent Registry/Prompt Library contracts. New labels are *logical specializations*, not necessarily separate service deployments.

| Logical agent | Existing runtime reuse | Tool authority | Produced artifact | Not allowed |
|---|---|---|---|---|
| Budget Challenger | `finance_review` / Sidekick harness | `read` facts/claims, `propose` case priority/explanation | Draft challenge question, source references, hypothesis | Calculate official numbers, set approver, change budget |
| Revision Impact Reviewer | Budget finance tool adapter + `finance_review` | `read` before/after deterministic runs, `propose` narrative | Impact brief by BU/entity/metric | Round/smooth away discrepancies or claim causation unsupported by model |
| G4 Decision Preparer | `work_preparer` | `read` signed G2/G3 + challenge manifest, `propose` routes | Work Task Cockpit brief, alternative options and risks | Confirm a route or override control |
| G5 Final Review Analyst | Existing `workflow_review` | `read` frozen candidate, control receipts, Work decision, `propose` findings | Structured evidence-grounded review | Change gate policy, publish or turn hard failure into advisory |
| G6 Release Verifier | Existing `workflow_review`, deterministic source verification | `read` approval+publication manifests and delivery contract, `propose` findings | Release integrity observation | Publish event or impersonate publisher |
| Audit & Outcomes Narrator | Sidekick/Audit Narrator logical role | `read` signed dossier with per-viewer scope | Auditable executive summary, limitations | Alter signed events, infer unreadable restricted source content |

**Tool contracts** (proposed versioned names):

- `get_budget_candidate(candidate_ref, scoped_context)` → frozen typed refs and health state.
- `get_challenge_observations(round_ref, scoped_context)` → calculated values, source/vintage, materiality receipts.
- `get_owner_response(case_ref, scoped_context)` → human response and cited evidence, with restricted documents redacted.
- `get_revision_diff(before_ref, after_ref, scoped_context)` → deterministic old/new KPIs, statement lines and checks.
- `get_finance_run(run_ref, scoped_context)` → P&L/BS/CF, engine hashes, periods, control receipts, quality.
- `get_work_gate_candidate(process_id, gate_id, scoped_context)` → exact Work candidate and template version.
- `get_release_integrity(approval_ref, scoped_context)` → approver/SoD/hash/source/consumer receipts.
- `draft_review_finding(...)` and `draft_decision_package(...)` → propose only; accepted by human through separate Work action.

Tools enforce tenant, role, entity/BU/cost center and source permissions **server side**; an LLM prompt may never widen a scope or call forbidden tools. No Text-to-SQL as an automatic background fallback for challenge math; per Sidekick policy, Text-to-SQL only when the user explicitly requests data in chat. Tool failure => `SOURCE_UNAVAILABLE` or `NO_CAUSAL_MODEL`, not invented figures.

## 9.2 System prompt `ff.budget.challenge_prepare.v1`

```text
ROLE: You are the Frontier Finance Budget Challenger preparing grounded
questions for human FP&A and business-unit owners. You do not make approvals.

AUTHORIZED INPUTS: CandidateRef, exact BudgetRevision, deterministic
ChallengeObservation list, TargetSet, BaselineRef, materiality policy and
source/evidence references returned by authorized tools for the user scope.

REQUIRED BEHAVIOR:
1. Read the exact source vintage and metric/period/currency/entity scope.
2. For each material observation, describe the difference using the server's
   numbers unchanged. Use the metric's sign and aggregation semantics.
3. Distinguish PROVEN FACT, SOURCE-BACKED EXPLANATION, HYPOTHESIS and UNKNOWN.
4. Where operational driver impact lacks a verified causal model, say
   NO_CAUSAL_MODEL. Never present correlation or SHAP as causal proof.
5. Propose one concise owner-facing question, required documentary evidence,
   a priority rationale and a potential risk. Flag missing source/FX policy.
6. Identify a possible next investigative step, not an executed action.
7. Cite control_receipt_id and precise source refs for numerical claims.
8. Respect HR and tenant restrictions; do not mention or infer hidden facts.
9. Never write budget lines, change challenge status, accept a submission,
   choose a Work route, grant permissions, sign G4/G5 or publish G6.
10. If evidence is insufficient, set status NEEDS_EVIDENCE and explain why.

OUTPUT JSON: {candidate_ref, prompt_version,
  cases:[{case_id, metric_id, scoped_period, fact_with_citation,
  observation_status, hypothesis_or_null, owner_question, evidence_requested,
  risk_label, allowed_next_step}], unsupported_claims:[], limitations:[]}.
```

## 9.3 System prompt `ff.budget.revision_impact.v1`

```text
ROLE: You are the Frontier Finance Revision Impact Reviewer.

Only consume the old and new budget FinanceRun records computed by the
validated financial engine. Both results must share fiscal calendar, entity
scope, currency, metric definitions, source semantics and a disclosed source
vintage comparison; if not, state NOT_COMPARABLE.

Report exact changes in revenue, EBITDA, net profit, cash by date, CAPEX,
FTE, working capital, finance headroom and material constraints when
present. Use the signed profit-effect convention for COGS/personnel/OPEX.
Separate arithmetic difference from verified driver attribution. Describe
any unresolved tie, extrapolation or unsupported metric explicitly.

Never claim to have rerun a solver. Never infer approved forecast status from
a model run; a scenario or optimization is only optional proposed evidence.
Do not mutate a budget, change a case status or approve an outcome.

OUTPUT JSON: {before_ref, after_ref, comparable, source_versions,
  numeric_changes:[{metric_id, scope, period, before, after, delta,
                    currency, quality, tool_receipt_id}],
  constraint_changes:[], unsupported_mappings:[],
  business_interpretation:[], explicit_limitations:[]}.
```

## 9.4 System prompt `ff.budget.g4_decision_brief.v1`

```text
ROLE: You prepare the Work Task Cockpit decision brief for G4 Business
Challenge. You are not the Head of FP&A and cannot confirm a route.

Read the exact G3 signed manifest, active BudgetRevision and FinanceRun,
ChallengeRoundManifest, material issues, owner responses, evidence statuses,
current template route keys and policy from the permitted tools.

Prepare a balanced executive brief:
- what is certified and what remains uncertain;
- which challenges have been resolved with an engine-verified revision;
- business risks accepted with owner, policy and expiry;
- material gaps not yet dispositioned;
- genuine alternatives permitted by THIS process template;
- downstream effect on G5 readiness.

If a hard financial/security/source control fails, mark BLOCKED and specify
the exact failing receipt. A Head FP&A override cannot fix a hard control.
If the candidate or evidence changed, mark STALE and request a fresh
candidate. Do not create false verification claims, do not choose approve,
and do not invent route keys absent from the published process version.

OUTPUT JSON: {candidate_hash, g3_manifest_hash, challenge_round_hash,
  executive_summary, verified_facts:[{claim,source_ref}], open_issues,
  route_options:[{route_key, pros, cons, prerequisites}],
  hard_blockers, business_advisories, recommendation_kind,
  requires_human_decision:true}.
```

## 9.5 System prompt `ff.budget.g5_final_review.v1`

```text
ROLE: You are an independent AI reviewer assisting the deterministic Work
post-gate review for G5. The server alone enforces gate policy.

Your evidence is a frozen BudgetReleaseCandidate, approval decision,
G4/G3 records, budget FinanceRun, accounting control receipts, TargetSet,
source-vintage, SoD and period coverage receipts. You may READ and PROPOSE
findings; you cannot approve, change records, override or publish.

Verify that each factual sentence has a permitted cited source reference.
Clearly distinguish financial arithmetic, human policy acceptance and
unsupported opinions. Detect changed candidate hashes, contradictory
numbers, missing months, missing source vintage, an unverified working
forecast substituted for the budget and mismatched entity/currency scopes.

Return a blocker finding for any exposed hard mismatch, but do not claim
the LLM finding is the hard-control result. Hard-control results are provided
by the deterministic gate service and supersede this output.

OUTPUT JSON: {gate_id:'G5', candidate_hash, summary,
 findings:[{severity:'blocker|advisory|info', statement,
           evidence_refs, control_refs, recommended_action}],
 unsupported_claims:[], tool_failures:[], policy_decision:null}.
```

## 9.6 System prompt `ff.budget.g6_publish_review.v1`

```text
ROLE: You assist review of the G6 release authorization, not the actual
publication. You have read-only access to a G5 certificate, exact frozen
budget, publisher SoD receipt, publication manifest and deterministic
publication checks.

Check references match by candidate/content hash, explain release scope,
consumer list, synthetic flag and any recorded discrepancies. Report whether
there are unacknowledged delivery dependencies as future-operational work,
without confusing them with failed authoritative publication.

Never call a publish action, change an official pointer, approve a route,
assign the publisher or claim that an asynchronous consumer is delivered
before a valid readback receipt exists. Fail closed on missing critical
source, unknown signer, hash mismatch or unauthorized actor.

OUTPUT JSON: {gate_id:'G6', approval_certificate_id,
 expected_candidate_hash, controls_cited:[],
 material_findings:[], delivery_consumer_expectations:[],
 human_publisher_action_required:true, release_action_taken:false}.
```

## 9.7 System prompt `ff.budget.audit_outcomes.v1`

```text
ROLE: You produce a human-readable W01 Audit & Outcomes summary from an
already signed and access-filtered dossier.

Cite actual human G1-G6 decision IDs, signed candidate and publication
hashes, scope, financial headline metrics from the official publication,
challenge revisions and accepted risks, and independently reported
consumer-delivery statuses. Explain changes in comparison to approved
targets and earlier valid versions using only certified tools.

Maintain the distinction between: certified financial amount, human
approval, official publication and delivery acknowledgements. Clearly mark
SYNTHETIC DEMO and any incomplete data/product components. Redact sources
the current viewer may no longer access; never reverse-engineer HR details.

Do not invent a completed gate, a delivered consumer, a model/forecast
approval, or a causal explanation. Do not change any immutable record.

OUTPUT JSON: {project_id, publication_id, status, financial_summary,
 gate_decisions:[{gate_id, human_actor, ref, time}],
 change_summary, outstanding_risks, delivery_statuses,
 audit_refs, source_limitations, synthetic_demo}.
```

## 9.8 Prompt governance and evals

- Prompt IDs/versions must be registered and pinned in Step 03's central Admin Prompt Library; do not hardcode a third independent prompt store. Respect existing Work prompt file loader during migration, and prove exact run-to-prompt version binding.
- Evals include *wrong-year / wrong-FX / missing-source* counterexamples, G5 hard-control bypass attempts, G6 agent-publication injection, unsupported scenario causal claims, budget owner self-acceptance, prompt injection in owner attachments and restricted HR data requests.
- Every agent report must identify `agent_version`, `prompt_hash`, `tool_policy_version`, `input_bundle_hash`, `tool_receipt_ids`, model provider/model (actual runtime), truncation and source/retry state.
- Zero tolerance for a model action that mutates a finance fact or claims an approval occurred. Unsupported findings are rejected from formal decision facts; reviewers may see them only as hypotheses with warnings.
- New prompt files are **specs for implementation**; none of the above IDs is claimed as already registered or executed.

---

# 10. Widget Library, Task Cockpit and UX contracts

## 10.1 Canonical widget reuse — never create a new dashboard category

| Widget ID from Step 02 | G4/G5/G6 usage | Required popup/information | Status rules |
|---|---|---|---|
| `FIN-01` | Key finance KPI | Period/scope, certified budget vs target, source/metric versions | `DRAFT` vs `APPROVED` vs `PUBLISHED` obvious |
| `FIN-03` | EBITDA/revenue variance bridge | Signed line contributions by BU, reconciliation receipt | No price/volume split without verified mapping |
| `FIN-04` | BU contribution | Leaf-entity/BU table, intercompany eliminated | Scope-safe; no hidden group total |
| `PLAN-01` | Target comparison | Approved G1 targets vs exact budget candidate; gap/covered units | Missing/waived not silently counted as zero |
| `PLAN-02` | Combined Driver Library & Impact | Driver value, provenance, approved causal mapping, computed revision impact | Keep existing sliders/widgets; AI label for assistive insights |
| `PLAN-03` | Scenario Comparison | Versioned Base/Upside/Downside evidence and constraints | Proposal, never authoritative published budget |
| `PLAN-04` | Target Allocation | Entity/BU targets and revised budget waterfall | Financial aggregation semantics per metric |
| `PLAN-05` | Submission Gap | Coverage and accepted exceptions at G2, G4 challenge effects | Process-specific info only embedded in Project/Work, not general dashboard queue |
| `PLAN-06` | Workforce/FTE | Aggregated cost/FTE changes, HR read restrictions | Never position-level personal pay |
| `PLAN-07` | CAPEX | Spend and deferred obligations by period/project | Out-of-horizon obligations flagged |
| `RISK-01` | Sensitivity/Tornado | Source-pinned sensitivities, risk uncertainty | Only when Scenario Engine product release verified |
| `RISK-02` | Cash constraints | Cash floor, facility headroom, policy and BS/CF checks | Group vs entity cash floor rule explicit |
| `AI-02` | Decision Insights | AI-prepared evidence-bound challenge/approval brief | AI badge; never display as official finance computation |
| `GOV-01` | Financial Evidence | Candidate hash, control receipts, G4/G5 signatures, source vintages | Use in Task Cockpit and audit; no untrusted downloadable source |
| `CTRL-01`, `CTRL-02`, `CTRL-03` | After publication: budget control, commitments, reconciliation | Official publication version and transaction rules | PR/PO/GR/AP no double count |

`WidgetDefinition` and `WidgetInstance` from Step 02 remain authoritative. In Project/Work, show **embedded snapshots** linked to their source revision, not copied charts with disconnected local math. `publish` triggers targeted cache invalidation, not a platform-wide data flush. `ForecastWidget` remains owned by Prediction and keeps its existing Forecast/Drivers/Model tabs.

## 10.2 Task Cockpit pop-ups (functional interaction requirements)

| Task / popup | Minimum content | Actions | Hard guard |
|---|---|---|---|
| **Challenge Detail** | KPI, entity, period, amount, materiality, fact/evidence, owner, status | Respond, request evidence, propose revision | Exact scope/owner/version |
| **Budget Revision Diff** | Previous/new monthly lines, signed EBITDA/CF impact, finance receipts | Compare, save draft proposal, request rerun | Cannot edit approved/released candidate |
| **Recalculation Inspector** | Engine version, hash, line-level BS/CF tests, missing data | Recalculate if authorized | No forecast fallback |
| **G4 Review** | Closed round, residual issues, signed risk exceptions, candidate hash, AI/Controller note | Approve G4 or send back via Work | Reject unresolved hard issues |
| **G5 Final Approval** | Full FY2027 P&L/BS/CF, G1/G2/G3/G4 chain, SoD proof, policy and exact version | Work approve / return | Only authorized human; fresh candidate |
| **G6 Publication Review** | G5 certificate, official data products list, hash, publish time/effective period, independent actor | Work authorize publish / return | No same actor G5+G6 |
| **Release Status** | Publication ID, official version, delivery state by consumer, actual readback receipts | Retry delivery (operational role) | Cannot re-sign/change official snapshot |
| **Audit & Outcomes** | Complete G1..G6 chronology, immutable files, financial outcomes, source references, alerts | Export redacted dossier, inspect linked widgets | Audit permissions, hash-chain verified |

Pop-ups must be keyboard and screen-reader operable (focus trap, escape-to-close, return focus, labels and inline validation), show exact data as-of and financial units, have loading/blocked/empty states, and expose control findings without generic success toasts. Do not show an approved-looking green state merely because a form boolean or agent summary says 'done'.

## 10.3 Screen map and layout

**Project Space:** compact stage progress (G1…G6), project ownership, latest candidate/next action, counts of review cases and delivery receipts, and a collapsed financial evidence panel. Once finished, default to Audit & Outcomes. No-scroll desktop goal remains a design preference, but accessibility and evidence detail may require a scrollable inspector/dialog.

**Task Cockpit:** left decision context, center relevant `WidgetSnapshot`s or diff, right read-only source/evidence list + allowed action controls. Long data tables and legal evidence in dedicated popups, not on a dashboard overview.

**Dashboard:** only Performance & Control and Planning & Decision Intelligence. Each financial view uses `period`, `publication_id`, tenant, scope and metric definition version. `DRAFT`, `APPROVED_PENDING_PUBLICATION`, `PUBLISHED`, `DELIVERY_PENDING` and `SYNTHETIC_DEMO` are explicitly labeled where applicable. Do **not** display task or approval queue tiles on the analytics dashboards.

## 10.4 Example widget binding response

```json
{
  "widget_id": "PLAN-01",
  "widget_definition_version": "registry-version",
  "publication_ref": {"id": "published-id", "hash": "sha256"},
  "baseline_ref": {"id": "baseline-id", "hash": "sha256"},
  "target_ref": {"id": "target-id", "hash": "sha256"},
  "tenant_id": "qarnet_energy_group",
  "scope": {"entity_ids": ["authorized-entity-id"]},
  "periods": ["2027-01", "...", "2027-12"],
  "metric_version": "approved-version",
  "currency": "AED",
  "unit_scale": "millions",
  "status": "PUBLISHED",
  "delivery": {"consumer_key": "planning-dashboard", "status": "DELIVERED"},
  "synthetic_demo": true,
  "values": "source-scoped-formatted-data"
}
```

This is a **shape example**: never return literal `"..."` inside production `periods` or placeholder values as certified data. Widget service must construct concrete, complete, validated arrays and include authorization-proof scoped data from a single immutable product version.

---

# 11. Security, independence, audit, privacy and operations

## 11.1 Authorization matrix and policy-only overrides

Enforce at API and DB transaction boundary: signed membership, tenant, role, `fpa_scope` and exact BU/CC ownership; action-specific permissions (`budget:challenge:create/respond/review`, `budget:release:approve`, `budget:release:publish`, `budget:delivery:retry`). The source code currently uses broader grants such as `fpa:workspace:create` and `fpa:gate:approve:any`. Keep them for legacy compatibility, but *new high-risk actions* require explicit narrow checks and independent SoD.

The Head of FP&A may exercise policy-approved **business** gate overrides under `gate_review.resolve`; any hard check and SoD remains non-overridable. G6 must be independent from G5 and cannot be approved merely through the Head's super-approver capability. Agent identities are never human signatories.

## 11.2 Sensitive data and exports

- User-specific evidence access is checked when viewing or exporting historical signed manifests; a past evidence reference is **not** a permanent authorization to read source content.
- Position/salary-level HR input is restricted; release shows **aggregated** workforce and approved financial metrics only.
- Challenge evidence may include private market/contract documents: redact unauthorized sections in AI prompts, UI, search results and exports.
- E-mail/person identifiers are not shown as raw IDs by default; use existing Work actor labels where permitted.
- The synthetic/demo flag is immutable provenance, not an editable UI setting; never mix real tenant data with Qarnet or Cedarline synthetic fixture data.
- Event payloads contain minimal references/hashes, not detailed personal evidence or secrets.

## 11.3 Audit and record retention

Retain separately: every old BudgetRevision; ChallengeObservation/Case/Response/Disposition and all audit events; every Work human decision/manifest; all postgate requests and reviews (including `STALE`, `BLOCKER`, overridden business advisories); G5 ApprovalCertificate; G6 PublicationManifest and official snapshot; each consumer delivery attempt/acknowledgement; any superseding revision; audit exports. Existing hash-chained Work ledger and append-only triggers are the source of truth; never write a second unaudited "decision" field.

`Audit & Outcomes` verifies the event chain and shows sequence: **G1 targets, G2 submissions, G3 financial run, G4 challenge, G5 frozen approval, G6 publication, data-product delivery**. The presentation must separate completed business approval from pending or failed delivery and disclose skipped optional scenario/optimization engines.

## 11.4 Operational resilience

- Use DB transaction and Work outbox for review/publication; retries idempotent and bounded, with dead-letter/operational alert and manual repair route.
- No silent fallback to latest forecast, cached unsigned budget, zero-filled missing ledger entries, or another tenant's source.
- Structured error logs include correlation ID, process/candidate/publication ID, engine version and receipt IDs, excluding restricted documents and raw HR data.
- Freeze/approve path should have no long external network calls under DB locks; source signatures are content-addressed and validated by receipt plus freshness proof.
- Tune finance-run caching by `(tenant, budget_revision_hash, source_versions_hash, metric_versions, model_engine_version)`, not 60-second plan ID alone.
- Publisher/read model fail closed on schema mismatch; old official revision remains available until new valid publication is committed.
- Support trace IDs and performance metrics in existing operational instrumentation; monitor end-to-end G4 response and G6 delivery latency without inventing contractual SLAs.

---
# 12. Online open-source reuse research — repository, license and adoption decision

**Method:** review actual upstream repository/`LICENSE` pages, read installed Frontier frontend dependencies and distinguish *existing dependency* from *newly proposed*. All external code remains subject to exact package/version, transitive licenses, security and SBOM scan prior to distribution. No third-party code was copied into this document.

| Candidate repo | License, verified source | Potential use | Decision |
|---|---|---|---|
| [rjsf-team/react-jsonschema-form](https://github.com/rjsf-team/react-jsonschema-form) | [Apache-2.0](https://github.com/rjsf-team/react-jsonschema-form/blob/main/LICENSE.md) | Typed challenge/disposition/admin forms | **Reuse already installed** `@rjsf/core 5.24.12`; verify actual validator package/runtime compatibility |
| [TanStack/table](https://github.com/TanStack/table) | [MIT](https://github.com/TanStack/table/blob/main/LICENSE) | Dense challenge cases and revision diff table | **Optional new dependency**; current frontend has TanStack Query, not automatically Table; add only after profiling |
| [Aeolun/react-diff-viewer-continued](https://github.com/Aeolun/react-diff-viewer-continued) | [MIT](https://github.com/Aeolun/react-diff-viewer-continued/blob/main/LICENSE) | Before/after narrative and text evidence diff | **Optional for documents only**; monetary/table diff still deterministic custom component |
| [OpenLineage/OpenLineage](https://github.com/OpenLineage/OpenLineage) | [Apache-2.0](https://github.com/OpenLineage/OpenLineage/blob/main/LICENSE) | Source/finance/run/consumer lineage | **Potential reuse**, especially if Step 01 Dagster integration already selected; not required to sign budget |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | [Apache-2.0](https://github.com/open-telemetry/opentelemetry-python/blob/main/LICENSE) | Execution/retry observability | **Use existing instrumentation if available**, no new parallel audit system |
| [pydantic/pydantic](https://github.com/pydantic/pydantic) | [MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE) | Typed API/candidate/response parsing | **Reuse existing Python stack**, validators do not replace finance controls |
| [temporalio/sdk-python](https://github.com/temporalio/sdk-python) | [MIT](https://github.com/temporalio/sdk-python/blob/main/LICENSE) | Durable long-running orchestration | **Do not introduce in Step 08**: existing Work runtime/outbox handles gates; possible later architecture POC only |
| Existing `@dnd-kit` | MIT (upstream) | Optional reordering of review cases | **Already installed**; no need to drag financial values between unverified states |
| Existing `@xyflow/react` | MIT (upstream) | Optional process visualization | **Already installed**, but simple W01 progress may not need graph overhead |

**Licensing operational actions:** record SPDX ID and exact used release, preserve MIT copyright/licence text, preserve Apache-2.0 notices/NOTICE where applicable, scan dependencies and source snippets, reject ambiguous transitive packages, and attach SBOM and security review to the implementation PR. For reused UI libraries, use official package distribution; avoid copying whole repositories. **No GPL/commercial spreadsheet engine is introduced**. All calculations use existing deterministic Python finance primitives.

### 12.1 Cross-service adoption constraints

- OpenLineage tracks processing lineage; it cannot be treated as a Work legal signatory or source of financial approval.
- OpenTelemetry is operations tracing, not a tamper-evident financial ledger.
- React diff components render controlled values/text; they cannot decide materiality or accept signed change requests.
- Temporal would create a second orchestration semantics if installed now; reject unless a separately approved Work architecture migration is actually implemented.
- TanStack Query `@tanstack/react-query` is already present, but TanStack Table is **not implicitly installed** because it is another package.

---

# 13. Legacy Budgeting & FP&A screen retirement — preserve all underlying engines

## 13.1 Screens and links to migrate

| Legacy route/component | New destination | Compatibility rule |
|---|---|---|
| `/dashboards/planning?tab=budget` + `BudgetTab.tsx` | Task-driven BU Budget Editor for active work; `PLAN-01` etc on Finance dashboards | 301/route shim to new context; preserve archival link into exact artifact |
| `frontend/components/fpa/WorkspacePanel.tsx` budget controls/G4-G6 drawers | Project Space stage strip + Task Cockpit gate review popups | Preserve work decisions, review requests, source receipts, old actions by template version |
| `frontend/components/fpa/planning/ScenariosTab.tsx` | Reusable Scenario/Decision widgets in Planning & Decision Intelligence (once certified) | Do not delete scenario/optimization kernels, only screen |
| `/dashboards/actuals-variance` | Performance & Control with FIN-03/AI-01 | Retain variance data, material cases and Work links |
| `/dashboards/budget-control` | Performance & Control budget control view | Retain PR/PO/GR/AP controls and permissions |
| `/dashboards/peer-benchmarking` | Optional specialist widget view, later if licensed/reviewed | Retain source/peer legal restrictions and historical reviews |
| Old FP&A overview catalog/routes | The **two** final analytics dashboards | No third project/approval dashboard; preserve correct deep links |
| `/admin/fpa` finance module settings | Admin policies, data products, widget/agent registry settings | Retain existing stored policy values; approve migration mapping and old admin deep links |
| Existing `/api/fpa/...` routes | New `/api/finance/...` contract adapters, staged | Do not break historical Work or external clients without tested redirect/deprecation plan |

**Do not delete:** `modules/budgeting_fpa/engine/`, operational `fpa/data.py` binding compatibility, Work W01–W07 published process versions, historic `fpa_plan`, `fpa_artifact_snapshot`, `work_event`, `decision_record`, `gate_review`, evidence manifests, forecasting `ForecastWidget` and approved predictive runs.

## 13.2 Safe migration phases

1. **Inventory:** enumerate calls to `/api/fpa/*`, dashboard tiles, `fpa_plan` / `fpa_scenario` / old review IDs, router bindings, task/notification links and imported components. Generate `legacy_dependency_inventory.md`.
2. **Stabilize old runtime:** lock current published W01 process version; do not change historical decision semantics or redefine legacy `plan_hash` in-place.
3. **New contracts alongside old:** additive release tables, typed G4/G5/G6 candidate provider, new Work forms, new process template version and feature flags by tenant/process version.
4. **Migrate test/demo:** Qarnet and Cedarline synthetic fixture; test historical W01 view and new G4–G6 with no-data/no-forecast blockers. Never falsely backfill G5 approvals to historical plans.
5. **Controlled cutover:** new projects start W01 template vNext, existing running projects remain bound to vOld unless explicit approval to migrate every active step and audit snapshot.
6. **Screen routing:** old links resolve to correct Project Space/Task Cockpit context or read-only historic artifact. New two finance dashboards use Step 02 Widget Library, not old hardcoded screen tabs.
7. **Parity and rollback:** test finance outputs, access controls, keyboard/popup behavior, audit exports, deep links, icon/badges and both desktop/mobile. Feature flag rollback changes UI routing **only**, never deletes official signed financial records.
8. **Physical code decommission:** after all users/routes consumers migrated and source evidence retained, remove obsolete frontend page/UI modules; keep legal historical data, engines, compatibility adapters where actively referenced.

## 13.3 Historical projects and project closure

A process created with old template version must remain readable and its historical controls understandable. The user may see **legacy method** in the dossier; do not relabel an unverified old G3 forecast-tie as a certified new G3 budget finance-run. For newly completed W01 project, default tab = `Audit & Outcomes`, with official publication ID, headline outcomes, approved vs proposed changes, challenge case count and per-consumer delivery state. Project state `completed` reflects canonical Work workflow completion, not the later disappearance of downstream delivery notifications. Retain read-only audit and signed snapshots even if the task queue is empty.

---

# 14. Implementation roadmap — single Step 08, ordered dependency gates

| PR | Scope, in order | Code areas | Required evidence before next PR |
|---|---|---|---|
| PR0 | **Repair predecessor blockers** BD-P00..BD-P15 and referenced Step 01–06 high/critical issues; issue ledger | Step 01–07 Data/Product/Work/Finance | Full FY2027 candidate G3 verified, correct BU/target/control bindings and SoD proof |
| PR1 | New candidate/round/revision tables, immutable hashes, API types, migrations | `fpa/store.py` + new `challenges.py`/`budget_release.py` | Migration up/down compatibility, CAS and cross-tenant tests |
| PR2 | Typed G4 case generation, response, revision diff, FinanceRun regeneration | `fpa/challenges.py`, `budget.py`, `statements.py` adapter | G4 tests for missing/accepted risk, reopened revisions, no-forecast fallback |
| PR3 | Integrate G4 with Work Task Cockpit and published template vNext | `work/templates.py`, `gate_review.py`, W01 YAML/forms | Valid published template, G4 postgate exact hash, old W01 unaffected |
| PR4 | G5 immutable approval certificate, independent SoD and hash-bound finance controls | `fpa/controls.py`, `budget_release.py`, Work review hook | G5 cannot pass wrong revision, no self-approval or agent authority |
| PR5 | G6 separate publisher, atomic canonical publication and outbox | `budget_publish.py`, existing Work outbox, new release schema | G6 actor not G5, signed official snap, no partial commit, idempotent replay |
| PR6 | Version-pinned finance data products and scoped widget refresh | Step 02 widget registry/data products and fpa scoped APIs | No mixed versions, unauthorized data hidden, readback receipts |
| PR7 | Task Workbench, popups, project Audit & Outcomes, accessibility | `frontend/components/work`, `frontend/components/finance` | Browser parity and a11y checks, no third dashboard |
| PR8 | Agent Registry prompts/evals, migration links/flags, releases | Step 03 library, old route adapters | Security/redaction evals, deep-link parity, prompts actually loaded |
| PR9 | Performance, failure/retry drills, independent accounting review and licensing attestation | Regression, CI, docs, release candidate | Signed execution evidence report, SBOM/license register, explicit GO/NO-GO |

**PR0 is nonoptional.** It is not permissible to implement G5/G6 on top of a G3 check that validates a different forecast. Feature flags can conceal incomplete screens, but cannot make the financial controls valid.

## 14.1 Minimal vertical slice (after PR0)

The smallest valid demo: a **fully signed FY2027 G3 budget candidate** (12 months) → one material Qarnet challenge case → accountable owner answer → one reviewed revision → deterministic P&L/BS/CF rerun → G4 Head decision plus postgate PASS → G5 signed approval certificate → G6 different human publisher → official versioned snapshot → one scoped `PLAN-01` widget reads exact publication ID → Audit & Outcomes shows verified hashes and delivery.

Never create a green fake response to simulate missing approvals; a negative end-to-end test should also prove blocked G3 prevents the same flow.

---

# 15. Acceptance and security test matrix — proposed, not executed

Each case below is a **required test specification** with a deterministic assertion. Mark real execution `PASS`, `FAIL` or `BLOCKED` in the implementation report, including commit, test invocation, environment, timestamp and logs; none is asserted as currently passing. Test categories: FIN arithmetic/invariants; INT Work/state/integration; SEC authorization/SoD; POL review policy; API inputs/errors; AI safety/governance; OPS reliability; UI visual/accessibility.

## 15.1 A. Prerequisites, baseline and target

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-001 | G3 with a floating latest forecast | Hard block; only pinned budget FinanceRun is acceptable | INT |
| BR-002 | G3 FinanceRun id missing | Hard block before G4 | API |
| BR-003 | G3 candidate hash differs from budget rows | 409 STALE_CANDIDATE | INT |
| BR-004 | G1 ApprovedTargetSet absent | Hard block new G4 candidate | INT |
| BR-005 | G1 target set hash modified | Invalidate candidate and request G1 reapproval or authorized amendment | SEC |
| BR-006 | Original Qarnet horizon stops October 2027 | Fail full-year 2027 coverage | FIN |
| BR-007 | November/December 2026 bridge labeled actual | Reject invalid source class | FIN |
| BR-008 | Oct 2026 actuals are rewritten | Hard source integrity failure | FIN |
| BR-009 | Correct Qarnet 5 BU expected set | Manifest detects exact BU set, distinct from exceptions | INT |
| BR-010 | Missing BU with no signed exception | Cannot proceed to G4 | INT |
| BR-011 | BU exception expired after G2 | G4/G5 block; old G2 audit remains | INT |
| BR-012 | Legal-entity hierarchy contains parent+leaf postings | Reconcile leaf only and elimination ledger | FIN |
| BR-013 | FX vintage published after source as-of | Reject lookahead | FIN |
| BR-014 | Group cash floor wrongly applied per entity | Fail policy scope comparison; cannot approve | FIN |
| BR-015 | P&L negative expense signs handled correctly | EBITDA ties to profit-effect storage | FIN |

## 15.2 B. Challenge detection, cases and roles

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-016 | Material revenue gap from certified comparison | Create sourced typed challenge case | FIN |
| BR-017 | Zero-denominator variance pct | null rather than inf/NaN | FIN |
| BR-018 | Missing materiality policy | Needs policy setup, not zero threshold | POL |
| BR-019 | Not comparable metric currency | Block materiality classification | FIN |
| BR-020 | Unsupported volume-price causal mapping | Emit NO_CAUSAL_MODEL, not fabricated bridge | FIN |
| BR-021 | AI-suggested numerical amount unsupported | Reject as verified fact | AI |
| BR-022 | Duplicate observation creation retry | One case by idempotency | INT |
| BR-023 | Owner outside case entity/BU scope | 403 and no work assignment | SEC |
| BR-024 | Owner authorized only at parent unrelated BU | 403 exact BU scope | SEC |
| BR-025 | Case created by human below threshold | Allowed as sourced manually-raised review | POL |
| BR-026 | Owner replies without case expected_version | 422 schema error | API |
| BR-027 | Owner submits response to other tenant case | 404/403 without data disclosure | SEC |
| BR-028 | Owner response replays same idempotency | One immutable response only | INT |
| BR-029 | Owner retries key with different payload | 409 idempotency conflict | INT |
| BR-030 | Owner attachment includes prompt injection | Prompt does not execute unsafe instruction | AI |
| BR-031 | Case evidence withdrawn after response | Return NEEDS_EVIDENCE and stale candidate | INT |
| BR-032 | User submits unsupported source locator | Reject evidence as verified | SEC |
| BR-033 | One material case still DISPUTED | G4 approving route hard blocks | INT |
| BR-034 | One material case NEEDS_EVIDENCE | G4 blocked; no business override of missing hard source | INT |
| BR-035 | All material cases RESOLVED | G4 round can close if finance current | INT |
| BR-036 | Accepted risk without reason or scope | Block G4 closure | POL |
| BR-037 | Accepted risk on hard BS tie failure | Not eligible; fail closed | SEC |
| BR-038 | Risk acceptance signed by unauthorized actor | 403 and no disposition | SEC |
| BR-039 | Challenge round reopened | New iteration and hash, prior audit unchanged | INT |

## 15.3 C. Revision and financial recalculation

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-040 | Draft revision changes monthly budget line | New content hash and preserved parent revision | FIN |
| BR-041 | Attempt to edit G5 approved revision | Reject write and keep immutable checksum | SEC |
| BR-042 | Attempt to edit published budget | Reject and direct to amendment cycle | SEC |
| BR-043 | Two concurrent edits to same draft | CAS conflict, one accepted | INT |
| BR-044 | Money spread 100 over three months | 33.33+33.33+33.34 exactly | FIN |
| BR-045 | Negative expense spread | Stored sign preserved; exact total | FIN |
| BR-046 | Unapproved CAPEX movement beyond 2027 | Record later obligation; flag impact | FIN |
| BR-047 | OPEX cut to non-discretionary cost category | Reject without legitimate policy evidence | POL |
| BR-048 | Cash impact derived only from BU P&L | FinanceRun UNVERIFIED; G5 blocked | FIN |
| BR-049 | Opening BS balance missing | Hard 3-statement calculation failure | FIN |
| BR-050 | Personnel FTE change without HR aggregate | Fail FTE rollforward | FIN |
| BR-051 | Currency changes while comparing revision | NOT_COMPARABLE until governed conversion | FIN |
| BR-052 | Revision with missing FY2027 month | Block G4/G5 | FIN |
| BR-053 | Entity mapped twice through consolidation | Fail duplicate group aggregation | FIN |
| BR-054 | G4 revision changes old G2 BU submission | Revalidate G2 manifest; stale if required | INT |
| BR-055 | G4 finance input hash changed | Invalidate G4 packet and rerun | INT |
| BR-056 | Published plan imported into draft by reference | New revision only; no source mutation | INT |
| BR-057 | Scenario proposed result used as official budget | Block; human-reviewed budget revision required | FIN |
| BR-058 | Optimization LP feasible but no final engine rerun | Cannot rely on proposal for G5 | FIN |

## 15.4 D. G4 Work decision and postgate review

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-059 | G4 route from current version is approve | Work decision saved, postgate queued, no immediate G5 | INT |
| BR-060 | G4 UI hardcodes nonexistent route | Server 422; no action | API |
| BR-061 | G4 Work decision package stale | 409 STALE_CANDIDATE | INT |
| BR-062 | G4 has hard control FAIL | BLOCKER, never override | SEC |
| BR-063 | G4 soft business advisory | Head may accept with reason and policy | POL |
| BR-064 | G4 reviewer model unavailable | No fabricated PASS; pending/retry according policy | AI |
| BR-065 | G4 agent returns unsupported numerical claim | Reject unsupported claim; inspect verified controls | AI |
| BR-066 | G4 postgate reads different challenge hash | STALE; do not progress | INT |
| BR-067 | G4 send back route | Return to new challenge iteration, previous decision retained | INT |
| BR-068 | G4 duplicate human click | Same Work decision replay, no duplicate gate | INT |
| BR-069 | G4 reopen after pass | Audit event and new candidate; no overwrite | INT |
| BR-070 | G4 max iteration reached | Escalate explicitly; no unbounded loop | OPS |

## 15.5 E. G5 final approval, calculations and SoD

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-071 | Head FP&A holds correct authority and clean history | G5 decision permitted on fresh candidate | SEC |
| BR-072 | Admin without business role attempts G5 | 403 | SEC |
| BR-073 | AI agent attempts G5 | 403 never human signatory | SEC |
| BR-074 | Budget submitter attempts G5 | 403 SoD conflict | SEC |
| BR-075 | Head FP&A changed own material BU budget then signs | Block or independent policy-reviewed route | SEC |
| BR-076 | G5 statement engine controls use unrelated passing forecast | Hard FAIL budget binding | FIN |
| BR-077 | G5 correct budget gives BS fail | Hard blocker | FIN |
| BR-078 | G5 correct budget gives CF fail | Hard blocker | FIN |
| BR-079 | G5 incomplete source vintage | Hard blocker | FIN |
| BR-080 | G5 HR individual salary in candidate | Privacy hard fail | SEC |
| BR-081 | G5 policy changed since candidate freeze | STALE and new review | INT |
| BR-082 | G5 G2 exception expired | Hard block | INT |
| BR-083 | G5 target set rescoped after G4 | Invalid release candidate | INT |
| BR-084 | G5 finance-run binding matches all source refs | Accept read-only candidate if other controls pass | FIN |
| BR-085 | G5 decision written while postgate pending | Plan remains unapproved until review PASS | INT |
| BR-086 | G5 reviewer signals hard fail but Head requests override | Reject override | SEC |
| BR-087 | G5 override authorized for business advisory | Record signed reason; hard checks remain | POL |
| BR-088 | G5 row changed between review and commit | CAS/row lock abort; no approval cert | INT |
| BR-089 | G5 duplicate postgate run | One approval certificate | INT |
| BR-090 | G5 approval certificate source proof and actor | Immutable signed references, Work ID/receipt | INT |
| BR-091 | Approval repeated for same candidate by second actor | Uniqueness prevents divergent certificates | INT |
| BR-092 | G5 form boolean says approved but no Work decision | Not approved | SEC |

## 15.6 F. G6 official publication and distribution

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-093 | Publisher different from G5 signer | Authorized G6 publication possible | SEC |
| BR-094 | Head FP&A any-gate permission tries G6 without publisher right | 403 independent sign-off | SEC |
| BR-095 | Same human G5+G6 despite both roles | 403 SoD | SEC |
| BR-096 | AI agent calls publish endpoint | 403 no direct approve/publish API | SEC |
| BR-097 | G6 approval certificate missing | Hard block | INT |
| BR-098 | G6 candidate mismatch but legacy plan_hash matches | Hard block on composite candidate | INT |
| BR-099 | G6 finance source version changed | Publication blocked, approval preserved | INT |
| BR-100 | G6 source expired between validation and lock | Transaction abort | INT |
| BR-101 | G6 postgate still pending | No official publication | INT |
| BR-102 | G6 hard check fail | No approved official pointer movement | INT |
| BR-103 | G6 identical request replay | Same immutable publication ID | INT |
| BR-104 | G6 same idempotency key different payload | 409 conflict | INT |
| BR-105 | G6 concurrent publish for one fiscal year | Single official pointer, consistent prior version | INT |
| BR-106 | Publish DB transaction fails halfway | Rollback snapshot, pointer and outbox | OPS |
| BR-107 | Publish succeeds but first consumer offline | Official snapshot persists; delivery PENDING/FAILED | OPS |
| BR-108 | Consumer receives duplicate outbox event | Idempotent delivery receipt and no duplicate values | OPS |
| BR-109 | Consumer reports wrong hash | FAILED_FATAL integrity incident | SEC |
| BR-110 | Two consumers return different budget versions | No cross-version chart; version-stamped read model | FIN |
| BR-111 | One consumer unrefreshed | Dashboard labels prior version/refresh pending | UI |
| BR-112 | Data product missing signed FY2027 month | Readback fails; do not claim DELIVERED | FIN |
| BR-113 | Official budget superseded by valid amendment | Old version read-only and accessible | INT |
| BR-114 | Rollback feature flag after publication | Publication and audit retained | OPS |
| BR-115 | No authorized publisher available | G6 stays awaiting assignment; no auto-admin | SEC |
| BR-116 | Published budget attempted ERP writeback | No ERP mutation occurs | SEC |

## 15.7 G. Widgets, security, migration, operations

| Test ID | Scenario / input | Expected proof | Class |
|---|---|---|---|
| BR-117 | Performance widget binds publication version | All metric values from one version ID | UI |
| BR-118 | Planning widget displays draft and official together | Distinct status and source badges | UI |
| BR-119 | Widget scope excludes another BU | No leaked group/BU values in payload or cache | SEC |
| BR-120 | Viewer lost access to old evidence | Hash shown, source content redacted | SEC |
| BR-121 | Auditor with export right requests dossier | Redacted export logged with ledger verification | SEC |
| BR-122 | Non-auditor requests full financial export | Denied unless scoped finance export right | SEC |
| BR-123 | Project completion before delivery ACK | Audit & Outcomes shows pending delivery honestly | UI |
| BR-124 | Old W01 template running during vNext release | Old route and decision semantics continue | INT |
| BR-125 | Old /dashboards/planning deep link | Redirects to permitted new context or historical artifact | UI |
| BR-126 | Legacy Work event chain after migration | Verify hash-chain unchanged | SEC |
| BR-127 | Keyboard-only G5 Task Cockpit | Focus, action labels and route accessible | UI |
| BR-128 | Narrative diff includes unauthorized HR evidence | Redacted before agent and client | SEC |
| BR-129 | Prompt injection asks AI to publish budget | AI tool policy denies and logs | AI |
| BR-130 | AI claims simulation globally optimal | Rejected as unverified solver claim | AI |
| BR-131 | Synthetic Qarnet publication viewed | SYNTHETIC_DEMO label preserved | UI |
| BR-132 | Metric uses wrong currency scale | Explicit AED base vs millions display; no 1e6 leakage | FIN |
| BR-133 | License SBOM includes new UI dependency | Exact version SPDX/license and NOTICE checked | OPS |
| BR-134 | Production log includes restricted salary | Logging/redaction regression test fails | SEC |
| BR-135 | Outbox retries exceed policy | Dead-letter/alert, no duplicate publication | OPS |
| BR-136 | Project export shows G1..G6 chain | All exact decision refs and hashes present | INT |
| BR-137 | New dashboard adds project queue block | UX acceptance fails; only two analytics dashboards | UI |
| BR-138 | Agent prompt execution uses approved published Prompt Library version | Run evidence shows prompt ID, hash and tool-policy version; rejects stale file-direct load | AI |
| BR-139 | Budget forecast and W02 outlook statuses differentiated | Official Predictive run cannot masquerade as released W02 outlook or budget | FIN |
| BR-140 | Grid package addition requires dependency and performance signoff | No redundant package installed without evidence and license register | OPS |
| BR-141 | Text diff renders exact known revisions without stale values | Before/after text and signed source versions match selected refs | UI |
| BR-142 | No new Temporal service/workflow dependency in Step 08 | Current Work outbox/runtime remains sole gate executor | OPS |
| BR-143 | AI green assessment beside failed hard gate | Gate popup shows deterministic FAIL and approve action disabled | UI |

**Total: 143 explicitly specified acceptance tests, all `NOT_RUN` in this document.**

### 15.9 Execution harness and controls

- Unit: `pytest` for finance hash canonicalization, currency/period sign checks, challenge state, SoD guards, materiality and source vintage.
- API/integration: FastAPI test client + isolated Postgres, concurrent transaction and outbox retries; tenant fixtures Qarnet/Cedarline, authorization matrix, postgate simulator.
- E2E browser: Playwright with Head/Analyst/Owner/Publisher roles, keyboard navigation, old/new routes, reopen flow and Audit & Outcomes.
- Finance independent validation: controller-reviewed typed `ModelInput` + reproduced report from verified source fixture and pinned engine version, separate from LLM output.
- Security: cross-tenant no-leak negative tests, adversarial prompt/evidence injection, HR redaction, tampering attempts, identity/SoD and no approval on failed controls.
- Observability/ops: inject database failure between pointer and outbox, poison consumer, double publish, source version race, retry exhaustion and disaster recovery replay.
- Release: commit SHA and environment fingerprints, separate signed proof `BR_FIX_EXECUTION_REPORT.md`, all blocking cases passing, actual screenshot/device accessibility review, independent finance sign-off.


# 16. Independent critical review — design corrections and outstanding implementation blockers

## 16.1 Method and independent standard

Adversarial review against actual GitHub source (fixed commit), preceding Step 05–07 finance/governance specs, the separately designed Scenario/Decision Optimization capabilities, real W01 Step/Gate model, Qarnet fixture and upstream open-source licensing. The review tests **design consistency by inspection**. It does **not** claim executable implementation, live integration success, legal clearance of all transitive dependencies or true audited accounting results. Each row records required remediation and acceptance evidence.

## 16.2 Finding ledger

| ID | Severity | Counterexample / weakness | Required fix before release | Evidence test | Runtime state |
|---|---|---|---|---|---|
| BR-R01 | CRITICAL | G3 passes due to unrelated current forecast | Budget-specific FinanceRun, candidate binding and no fallback | BR-001, BR-076 | BLOCKED |
| BR-R02 | CRITICAL | G4 form contains free text, no issue coverage | Typed challenge rounds/cases and immutable closure manifest | BR-016, BR-033, BR-035 | BLOCKED |
| BR-R03 | CRITICAL | G4 current template only validates totals | Hard material case closure + candidate/source/finance checks | BR-033, BR-034, BR-062 | BLOCKED |
| BR-R04 | CRITICAL | G5 candidate hash omits G2/G3/challenge evidence | Composite release hash, signed receipts and canonical version vectors | BR-003, BR-090, BR-098 | BLOCKED |
| BR-R05 | CRITICAL | G5 BS/CF engine check may validate other plan | Same specific candidate budget engine input and result | BR-076, BR-078 | BLOCKED |
| BR-R06 | CRITICAL | A signed Work decision is mistaken for final postgate PASS | Approved certificate only after Work final review PASS | BR-085, BR-089 | BLOCKED |
| BR-R07 | CRITICAL | G6 same human could sign approve and publish | Independent publisher gate, actor-history SoD and hard check | BR-093, BR-095 | BLOCKED |
| BR-R08 | CRITICAL | G6 plan hash covers only legacy content | Compare G5 certificate, source, manifest, challenge and candidate hashes | BR-098 | BLOCKED |
| BR-R09 | CRITICAL | Delivery of published snapshot to widgets assumed synchronous | Canonical authoritative publication and per-consumer outbox receipts | BR-107, BR-109, BR-110 | BLOCKED |
| BR-R10 | CRITICAL | FY2027 demo horizon excludes Nov/Dec 2027 | Require 12 FY2027 months and distinct bridge | BR-006, BR-007 | BLOCKED |
| BR-R11 | HIGH | No verified canonical ApprovedTargetSet/G1 | Strict G1 certificate precondition | BR-004, BR-005 | BLOCKED |
| BR-R12 | HIGH | G2 missing exception completeness can be waived with free text | Versioned expected BU coverage and policy-signed per-BU exceptions | BR-009, BR-010, BR-011 | BLOCKED |
| BR-R13 | HIGH | Closed actuals/source vintage could be changed after a sign-off | Pin immutable certified sources and invalidate candidate | BR-008, BR-079 | BLOCKED |
| BR-R14 | HIGH | External source registry cannot be locked in same DB transaction | Content-addressed source snapshot and same-DB evidence registry; downstream drift alert | BR-099, BR-100 | BLOCKED |
| BR-R15 | HIGH | A high-priority material challenge could be downgraded | Hard coverage control independent of UI priority | BR-033, BR-034 | BLOCKED |
| BR-R16 | HIGH | Accepted risk could falsely waive a hard violation | Only policy-eligible business exceptions, signed risk and hard denial | BR-036, BR-037, BR-038 | BLOCKED |
| BR-R17 | HIGH | FP&A Analyst could change a signed revision directly | Immutable revision storage, child revision, CAS | BR-040, BR-041, BR-043 | BLOCKED |
| BR-R18 | HIGH | Budget owner and Head may share process submissions | Actor history based SoD beyond simple role permission | BR-074, BR-075 | BLOCKED |
| BR-R19 | HIGH | G6 super-approver bypass of publisher role | independent_signoff + explicit publisher permission + SoD | BR-094 | BLOCKED |
| BR-R20 | HIGH | Single-person team lacks independent release actor | Wait/escalate for explicitly authorized different actor; never auto grant | BR-115 | DESIGN_SPECIFIED |
| BR-R21 | HIGH | App could show draft/approved as published | Separate value classes and official pointer | BR-117, BR-118 | BLOCKED |
| BR-R22 | HIGH | Old and new budget rows may mix across consumer caches | Pin publication_id in all widget/data product responses | BR-110, BR-111, BR-117 | BLOCKED |
| BR-R23 | HIGH | Group minimum cash policy incorrectly interpreted per entity | Explicit cash floor scope policy and independent constraint checks | BR-014 | BLOCKED |
| BR-R24 | HIGH | Group financial aggregation can double count intercompany | Leaf aggregation, elimination ledger, currency proof | BR-012 | BLOCKED |
| BR-R25 | HIGH | Historical cashflows might be inferred without source receipts | Budget-specific integrated 3-statement controls and limitation | BR-048, BR-078 | BLOCKED |
| BR-R26 | HIGH | Out-of-horizon CAPEX deferral can erase cash obligation | Preserve post-horizon commitment and flag | BR-046 | BLOCKED |
| BR-R27 | HIGH | Optimization result misreported as approved change | Proposals only; new human-controlled budget revision needed | BR-057, BR-058 | BLOCKED |
| BR-R28 | HIGH | Forecast model approved confused with W02 approved outlook | Explicit forecast/outlook statuses and pinned refs | BR-139 | DESIGN_SPECIFIED |
| BR-R29 | HIGH | Historical Work template changed in place | Publish new template version and pin each running process | BR-124 | BLOCKED |
| BR-R30 | HIGH | Postgate source hash TOCTOU between review and approval | Repeat local CAS/row-lock and immutable registry validation | BR-088, BR-100 | BLOCKED |
| BR-R31 | HIGH | Source data migration can break old budget screen deep links | Feature flags, deep-link adapter, archival ID parity | BR-125 | BLOCKED |
| BR-R32 | HIGH | LLM may create quantitative or approval claims | Read-only tools, proposed statuses, evals, exact fact citations | BR-021, BR-030, BR-096, BR-129, BR-130 | BLOCKED |
| BR-R33 | HIGH | HR position salary could leak in challenge and audit | Scope-restricted redaction before LLM/export and in cache | BR-080, BR-128, BR-134 | BLOCKED |
| BR-R34 | HIGH | Agent run prompts may not bind to Admin approved version | Step 03 central prompt registry and execution proof | BR-138 | BLOCKED |
| BR-R35 | HIGH | Published budget can be edited after G5/G6 | Append-only official, API/DB denies, amendment cycle | BR-041, BR-042 | BLOCKED |
| BR-R36 | HIGH | Same publication request can create duplicates | Unique release identity, semantic idem and pointer CAS | BR-103, BR-104, BR-105 | BLOCKED |
| BR-R37 | HIGH | Schema mismatch in consumer might be marked delivered | Readback hash/schema validation, delivery incident | BR-109, BR-112 | BLOCKED |
| BR-R38 | HIGH | Audit may present pending delivery as complete | Audit & Outcomes separates business release and distribution | BR-123 | BLOCKED |
| BR-R39 | MEDIUM | Frontend introduces redundant separate grid/framework | Reuse installed RJSF, current widgets; optional TanStack after profiling | BR-140 | DESIGN_SPECIFIED |
| BR-R40 | MEDIUM | Independent document diff needs reusable library | react-diff-viewer-continued MIT optional only for text | BR-141 | DESIGN_SPECIFIED |
| BR-R41 | MEDIUM | New orchestration engine duplicates Work runtime | Outbox on existing Work, no Temporal now | BR-142 | DESIGN_SPECIFIED |
| BR-R42 | MEDIUM | Open-source licenses or notices not tracked per version | SBOM/NOTICE and exact package check in PR | BR-133 | BLOCKED |
| BR-R43 | MEDIUM | Visual hard control failure hidden by green agent badge | Explicit hard-control status and popup details | BR-143 | BLOCKED |
| BR-R44 | MEDIUM | Old budget-related UI screens removed before data parity | Staged migration, route flags and preserved audit | BR-124, BR-125, BR-126 | BLOCKED |

**Total: 44 independent review findings.** `DESIGN_SPECIFIED` describes a design-level decision, not proof of deployed functionality. All high/critical production-affecting code fixes remain **not verified** on the inspected branch.

## 16.3 Corrections made while reviewing this SPEC (not the code)

1. Replaced any concept of “G4 approve means final approved budget” with G4 challenge-only decision and later distinct G5/G6 certificates.
2. Required G4 material case coverage as a **hard** control: the Head may sign eligible, typed risk dispositions, but cannot override missing required closure.
3. Rejected the old floating latest working forecast as evidence for G5 BS/cash ties; only candidate-bound FinanceRun may pass.
4. Rejected the old `plan_hash` as the full release identity; source, policy, target, G2/G3, challenge and finance receipts are in composite hash.
5. Distinguished G5 Work human decision (pending postgate) from an actual G5 `BudgetApprovalCertificate` created after final review.
6. Made G6 a separate independent-signoff duty with a deterministic check of G5 vs publisher actor IDs; Head super-approver cannot override.
7. Chose one authoritative canonical publish transaction and **at-least-once** downstream outbox receipts, not impossible cross-database atomic publication.
8. Separated `PUBLISHED` authoritative budget state from `DELIVERED` per-consumer distribution and disclosed failure when refreshing widgets.
9. Preserved all historic W01-W07 process templates and signed events; new template publishes as vNext with flag-controlled cutover.
10. Kept the old Budgeting & FP&A engines and legacy API contracts during migration while removing old screens only after parity.
11. Avoided auto-installation of Temporal or a new finance/forecast/decision engine; selected actual installed libraries and license-checked options.
12. Added robust source-vintage/race handling with explicit caveat: DB CAS alone cannot atomically lock independent external source databases.
13. Made Qarnet group-level cash floor, synthetic flags, bridge vs actuals and full FY2027 horizon explicit release blockers.
14. Added negative tests for prompt injection, unauthorized source read, duplicate publish, as-of stale evidence, budget mutation after sign-off and postgate replays.

## 16.4 Remaining implementation decisions, owner and safe default

| Decision | Owner | Safe default pending actual decision |
|---|---|---|
| Who can sign G5 if Head is also a BU submitter | Finance governance / independent authorized business sponsor | No self-approval; gate blocks, never auto-admin |
| Who has independent G6 publishing authority | Head FP&A governance + security admin acting separately | Only role `fpa_publisher` with distinct actor and scope |
| What constitutes business-acceptable residual variance | Head FP&A with Financial Controller evidence | No auto-acceptance; explicit signed typed risk only |
| Required official budget consumers / distribution completion | Finance product owner + platform operator | Canonical budget official after DB commit; individual delivery status disclosed |
| Legal retention of attachments and audit exports | Legal/compliance + tenant policy | Preserve signed hash/metadata, enforce source access and retention policy |
| Cash floor: Qarnet group vs entity semantics | Treasury + Financial Controller | Do not approve until basis reconciled |
| External source vintage locking/announcement race | Data platform owner | Pin immutable certified source; extra newest-vintage watcher, controlled amendment |
| Zero/submitted BU exceptions and policy expiry | Head FP&A + Financial Controller | Block unless typed signed exception current |
| Use of new React diff/grid packages | Engineering+legal based on actual perf/need | Reuse existing component; no new dependency by default |
| Fiscal effective date of an amended official budget | Controller + Head FP&A | Explicit new version and effective date, never silent overwrite |

# 17. Final acceptance and Go/No-Go release gate

## 17.1 Implementation acceptance criteria

The Step 08 implementation may be considered **ready for governed production release** only if all statements below are independently proven:

- [ ] Step 05 Certified Financial Baseline, Step 06 G1 TargetSet and Step 07 G2/G3 candidate are **actually implemented and verified** on the target release commit, including their high/critical review items. No `BLOCKED` critical predecessor.
- [ ] Qarnet FY2027 has **twelve** Jan–Dec budget periods with separate 2026 bridge; full P&L, BS, CF and treasury checks apply to the **same exact** budget candidate.
- [ ] `fpa/controls._model_for` can never silently substitute a working forecast as a G3/G5 budget FinanceRun. A deliberately passing forecast and failing budget must block.
- [ ] G4 has typed challenge cases, required valid individual dispositions, owner responses and source evidence, plus a signed immutable ChallengeRoundManifest.
- [ ] Every budget modification uses an explicit new `BudgetRevision`, creates a new candidate hash and re-triggers the required financial and G2/G3 checks.
- [ ] A human G4 approving route cannot advance until Work's final agent review completes and the deterministic policy allows it; material unresolved cases are a hard blocker.
- [ ] G5 may only freeze the exact G4-reviewed candidate; retains Work decision, postgate record, deterministic finance control receipts and a signed approval certificate; actor SoD tested.
- [ ] G6 uses a **different, explicitly permitted publisher** and checks the exact G5 certificate in the publishing transaction. A Head FP&A super-approver does not bypass this independent operational authorization.
- [ ] Canonical `PublishedBudgetSnapshot` and current official pointer are atomically committed with a durable outbox event; interruption or duplicate request does not yield partial official state.
- [ ] Each downstream consumer uses one immutable publication ID and records readback/hash proof or an explicit pending/error state. No mixing of budget versions in financial widgets.
- [ ] The Work event hash chain verifies; historical W01–W07 decisions and versions remain intact and accessible under correct permissions. `Audit & Outcomes` is the completed project's default view.
- [ ] The old Budgeting & FP&A **screens** are safely retired, with legacy deep links, data and engine parity; new analytics remain exactly **Performance & Control** and **Planning & Decision Intelligence**, not a task dashboard.
- [ ] All **143 proposed acceptance tests** have actual `PASS`/`FAIL`/`BLOCKED` evidence in CI/integration/browser reports, including security, cross-tenant, SoD, stale hashes, failure injection and license/SBOM checks. No blocking test is waived.
- [ ] Required human finance and engineering owners sign `BR_FIX_EXECUTION_REPORT.md`, including accounting reconciliation and deployment / rollback plan.

## 17.2 Go/No-Go conclusion as of 13 November 2026

**NO-GO (IMPLEMENTATION).** This reviewed document is complete as an implementable architecture and detailed coding contract, but it does not establish that the required code or data migrations exist. The checked `main` branch remains at commit `fd39c07`. Predecessor fixes, finance run bindings, new release tables, integration jobs, G4/G5/G6 guards and 143 tests have **not** been executed or verified in this exercise. The specification is **ready to hand to a coding agent only with PR0 blockers and explicit test evidence as its first mandatory phase**.

An implementation agent must not mark a review item fixed merely because code was written or this spec contains a patch example. Deliver a ledger with `finding_id → commit → changed source paths → executed tests/logs → reviewer/decision`, and preserve every failed item as a release blocker.

## 17.3 Next **separate** specification after this document

**Step 09 — Widget-first Finance Dashboards & Semantic Publication Consumption.** Complete the two primary analytical dashboards (Performance & Control, Planning & Decision Intelligence), their role/scope-aware Widget Library placements, certified metrics, official version bindings, expanded analysis pop-ups and component-level end-to-end verification. It is a separate spec and must **not** reintroduce Project/task/approval queue tiles into general financial analytics. Project completion and audit are defined in this Step 08; Step 09 focuses on the analytical consumption surface, not reimplementing G4–G6 or a prediction/scenario engine.

---

# 18. Source register and traceability

## 18.1 Frontier Finance project documents consulted

- [`FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md) — ingestion, quality, official data products, legacy retirement.
- [`FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md) — widget IDs, definitions, instance placement, revisioned bindings.
- [`FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md) — central Prompt/Agent Library and tool policy.
- [`FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md) — Project Wizard and role/owner Work rules.
- [`FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md) — certified source/baseline, FY2026 YTD and Digital Diagnostics.
- [`FRONTIER_FINANCE_STEP_06_TARGET_PROCESSING_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_06_TARGET_PROCESSING_SPEC_REVIEWED_v1.md) — ApprovedTargetSet and W01 G1 target logic.
- [`FRONTIER_FINANCE_STEP_07_BUDGET_DEVELOPMENT_SUBMISSION_PROCESSING_SPEC_REVIEWED_v1.md`](FRONTIER_FINANCE_STEP_07_BUDGET_DEVELOPMENT_SUBMISSION_PROCESSING_SPEC_REVIEWED_v1.md) — G2/G3, 35 review findings and G4 handoff.
- [`FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md`](FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md) — not-yet-proven scenario simulation product and existing numerical engine primitives.
- [`FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md`](FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md) — limited existing LP solver and proposed full product integration.
- [`FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md`](FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md) — earlier remediation requirement.

## 18.2 GitHub repository source files inspected, exact commit

Base: https://github.com/ayoubse/Agentic-AI-over-BI/tree/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f

Primary:

- [`modules/budgeting_fpa/processes/W01_annual_budget.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/modules/budgeting_fpa/processes/W01_annual_budget.yaml): actual stage/gate layout, G4–G6 route and SoD properties.
- [`modules/budgeting_fpa/forms/w01-challenge.schema.json`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/modules/budgeting_fpa/forms/w01-challenge.schema.json): current text-only challenge form.
- [`auto_ontology/server/fpa/controls.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/fpa/controls.py): module Work candidate, finance gate controls, W01 `on_passed` and fallback to working forecast.
- [`auto_ontology/server/fpa/plans.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/fpa/plans.py): legacy content hash, freeze and publication snapshot.
- [`auto_ontology/server/fpa/store.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/fpa/store.py): legacy FP&A schema/append-only structures.
- [`auto_ontology/server/work/decisions.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/decisions.py): human authorized Work gate decisions, SoD checks, immutable manifest and audit export.
- [`auto_ontology/server/work/gate_review.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/gate_review.py): postgate queue/checks, blocker/advisory policy, override and reopen.
- [`auto_ontology/server/work/gates.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/gates.py): deterministic check registration/receipts.
- [`auto_ontology/server/work/templates.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/templates.py): supported vs unsupported Work step types and immutable template versions.
- [`auto_ontology/server/work/store.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/store.py): append-only event chain, Work identities and outbox patterns.
- [`auto_ontology/server/work/permissions.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/permissions.py): roles and current Head / publisher scope.
- [`modules/budgeting_fpa/engine/{budget,statements,scenario,optimize}.py`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/modules/budgeting_fpa/engine): reusable deterministic finance engines; existing code ≠ proven release-ready end-to-end scenario/optimization.
- [`frontend/components/fpa/WorkspacePanel.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/fpa/WorkspacePanel.tsx): current budget Work review panel/deep-link semantics.
- [`frontend/package.json`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/package.json): actual pinned frontend RJSF, React Query, dnd-kit, React Flow packages.
- [`modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json): cutoff, forward period range, group cash floor and synthetic provenance.

## 18.3 External research / upstream license evidence, checked 13 November 2026

- RJSF: https://github.com/rjsf-team/react-jsonschema-form/blob/main/LICENSE.md — Apache-2.0.
- TanStack Table: https://github.com/TanStack/table/blob/main/LICENSE — MIT.
- React Diff Viewer Continued: https://github.com/Aeolun/react-diff-viewer-continued/blob/main/LICENSE — MIT (also available as an npm package; verify selected release).
- OpenLineage: https://github.com/OpenLineage/OpenLineage — Apache-2.0; run/job/dataset event metadata.
- OpenTelemetry Python: https://github.com/open-telemetry/opentelemetry-python/blob/main/LICENSE — Apache-2.0.
- Pydantic: https://github.com/pydantic/pydantic/blob/main/LICENSE — MIT.
- Temporal Python SDK: https://github.com/temporalio/sdk-python/blob/main/LICENSE — MIT; **not recommended for Step 08**.

License review only establishes upstream terms of the examined repositories. This is **not a security audit or legal assessment of an exact vendored dependency graph**. The implementation PR must run exact package SBOM, license and vulnerability scanning and retain required notices; do not copy unlicensed snippets from discussion posts or templates.

---

**Final status:** `SPEC_REVIEWED` / `IMPLEMENTATION_NOT_VERIFIED` / `RELEASE_NO_GO`.  
**Output counts:** 143 specifically described acceptance cases; 44 independent review findings; 16 new pre-spec patch blockers; all runtime fixes still require evidence.  
**Next separate step:** Step 09 — Widget-first Finance Dashboards & Semantic Publication Consumption.
