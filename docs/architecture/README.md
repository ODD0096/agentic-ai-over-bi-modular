# Frontier Finance — Technical Architecture & Engineering Documentation

**Current architecture decision:** **V3.1 target (21 November 2026)**.  
**Important status:** a documented target is **not** evidence of a deployed implementation. Always inspect current source and the test ledger.  
**Build priority:** [root ROADMAP.md](../../ROADMAP.md): Variance Engine → Predictive Forecasting Engine → FP&A Three-Statement / Latest Estimate; module permissions, Company Brain contracts and finance audit in parallel.

## Start here — for new contributors and Claude Code

| Read order | Document | Purpose / status |
|---:|---|---|
| 1 | [Root README](../../README.md) | Product, what currently exists, planned Harness V3.1 and quick start |
| 2 | [Root ROADMAP.md](../../ROADMAP.md) | **Current priority and release gates**; supersedes order in older dated product review roadmap |
| 3 | [Harness V3.1 technical upgrade contract](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) | **Planned** runtime, mode selection, skills, Gateway, context, human UI, notifications, artifacts, eval, owner/paths |
| 4 | [Company Brain / modular platform and access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) | **Approved target architecture** for certified enterprise business truth; nine modules; normal-user grants; CFO/Admin exceptions |
| 5 | [Chief of Staff V3 experiences and roadmap](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) | Ten requests, detailed user journeys, screenshots/mock references, APIs and phase plans |
| 6 | [Harness V3 evaluation and release gates](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md) | **Proposed tests**; not executed just because documented |
| 7 | [Agent & Capability Architecture (English)](AGENT_CAPABILITY_ARCHITECTURE.md) · [Nederlands](AGENT_CAPABILITY_ARCHITECTURE_NL.md) | Detailed business capabilities, engines, workflows, ontology and eight Harness capabilities |
| 8 | [Budgeting & FP&A nine Workspace blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md) | Real source-derived WS1–WS9 cards, stage roles, five-step wizard, G1/G2 controls and evals |
| 9 | [Repository map](REPOSITORY_MAP.md) | Current source code vs logical target, not a mass-migration proposal |
| 10 | [Requirement traceability](REQUIREMENT_TRACEABILITY.md) · [Implementation Ledger](IMPLEMENTATION_LEDGER.md) | What is existing/partial/missing; actual executed test evidence, never guessed |
| 11 | [FF-B-01 / H0 baseline inventory](FF_B_01_H0_BASELINE_INVENTORY.md) · [FF-V-00 evidence](../verification/2026-11-22-ff-v00-baseline/README.md) | M0 finance goldens and the authorization inventory handed to FF-B-01 / H0 (`dev_tools/fixtures/ff_v00/`) |
| 12 | [Functional documentation per engine](../functional/README.md) | For finance users: Variance, Predictive Forecasting and Financial Forecasting engines, with release notes per release; updated in the same change as the engine |

## Technical responsibility map

```mermaid
flowchart LR
    UI["Dashboard / Workspace / Chief of Staff / Reports"] --> API["Module APIs + authorized capabilities"]
    CHAT["Chief of Staff / AI components"] --> HAR["Harness V3.1 planned upgrade"]
    HAR --> BRAIN["Company Brain / certified values"]
    HAR --> G["Capability Gateway"]
    API --> ENG["Finance / Predictive engines"]
    G --> ENG
    ENG --> SRC[("Domain source records / Work approvals")]
    SRC -->|"approved versioned publication"| BRAIN
    API --> BRAIN
    UI --> WORK["Workspaces own business workflow start and human gates"]
```

**Separation of concerns:**
- Dashboard = **monitor/explain**; no LLM required for a normal tile.
- Workspace = **calculate, collaborate, approve and release** through owning business module/Work Engine.
- Chief of Staff = **read/explain/investigate/delegate** within user entitlements; **not** the business-process or financial truth owner.
- Company Brain / Ontology = **single authorized, certified business discovery/serving layer** including approved forecasts and values; underlying module schemas hold original source records.
- Harness = shared **AI execution infrastructure** (Deep Agents/LangGraph + Gateway, bounded AI functions, skills, evaluation, audit/state).
- Separate production databases for **product analytics** and **raw telemetry**, independent of the business brain and finance audit.

## Engine correctness and prioritization

| Engine | Independent 20 November 2026 review | Reported open findings at review | Current next milestone |
|---|---|---|---|
| Variance | [Variance review](../reviews/2026-11-20T1655Z-variance-engine-review.md) | 8 P0, 11 P1 | M1/M2 — first |
| Predictive Forecasting | [Predictive review](../reviews/2026-11-20-predictive-forecasting-engine-review.md) | 2 P0, 8 P1, 3 P2 | M3/M4 — second |
| Three-Statement FP&A | [Financial Planning review](../reviews/2026-11-20-financial-planning-three-statement-engine-review.md) | 4 P0, 8 P1 | M5/M6 — third |

Those counts come from **dated static reviews**, not newly executed tests or current production incidents. Verify current code/fixtures before closing a finding; record the performed checks and reference commit in the Implementation Ledger.

## Harness V2 legacy documentation: preserve evidence, don't misread as V3 completion

- [Harness documentation index](../harness/README.md) describes *earlier implementation* contracts and how to run the existing Gateway/RAG/Sidekick.
- [V2.1 spec](../harness/SPEC-v2.1-sidekick-harness-rag.md) was supplied verbatim by the product owner and is kept as a **dated historical contract**.
- [Current-state baseline](../harness/00-current-state.md), [architecture decisions](../harness/01-architecture-decisions.md), [acceptance matrix](../harness/02-acceptance-matrix.md), [Sidekick runtime](../harness/04-sidekick-runtime.md) contain dated historical evidence and R1–R5 implementation notes.
- These do **not** imply the planned Company Brain certified-value API, CFO module-wide exception, robust jobs/notifications, conversation artifact index or V3 end-to-end evaluations are deployed.

## Module-owned technical documents

- [Module structure](../MODULE_STRUCTURE.md): module manifests, workspaces, roles, feature/agent/skills configuration and modular ownership.
- [FP&A design](../fpa/DESIGN.md) and [FP&A implementation matrix](../fpa/FEATURE_IMPLEMENTATION_MATRIX.md): current finance code and status.
- [Predictive Intelligence](../PREDICTIVE_INTELLIGENCE.md): model pipeline, governance and read UI; see independent review for blocking correctness.
- [Work roadmap](../work/ROADMAP_AI_WORKSPACES.md) and [Work status](../work/STATUS.md): stage/approval ownership, collaboration and deferred features.
- [Spec index](../specs/README.md): **dated source requirements**, superseded where the owner made newer explicit decisions.
- [Operations index](../operations/README.md): actual deployment/runbooks.

## Required contributor workflow

1. Read `CLAUDE.md`, current roadmap, relevant code and module-specific engine review.
2. Establish the exact baseline and independent finance expected outputs **before** changing algorithms.
3. Fix critical engine correctness and auth, then expose versioned typed capabilities.
4. Add certified Company Brain projection with ACL and evidence checks before broad agent use.
5. Build V3 UX only with real Work/finance inputs and persisted outcomes; no mock “done” or fake approval.
6. Run deterministic + integration + finance scope + browser tests, recording exact commands/output and screenshots where UI changes.
7. Update status in `REQUIREMENT_TRACEABILITY.md` and **executed evidence** in `IMPLEMENTATION_LEDGER.md`. Proposed eval IDs are not PASS.

**No automatic mass refactor or database-per-module migration is implied by these documents.**

## M7 product integration pointers — 22 November 2026 (PRODUCT DIRECTION)

- [M7 — Multi-Metric Scenario & Decision Intelligence](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md): approved M7 feature directions A–G, computation boundaries, governance and release gates.
- [M7 — Registered Metrics & Forecast Eligibility](../scenario/M7_METRIC_FORECAST_INVENTORY.md): 19 FP&A metric IDs, 10 canonical Simulation KPIs, forecast/target semantics and gaps.
- [M7 — Integration across all Budgeting & FP&A dashboards](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md): keep the existing module's dashboards; Forecast & Outlook owns model forecast metrics; Scenario Planning owns simulation/evaluation/monitoring/target-report experiences. Driver Impact is a contextual Explain Drivers drilldown, not a new main screen.
- [M7 — GTM narrative](../product/M7_GTM_DECK_OUTLINE.md): slide-ready business framing with explicit planned-vs-existing labels.

**Not a release announcement:** these documents update design and GTM; existing engine correctness issues and the root roadmap still govern implementation priorities.
