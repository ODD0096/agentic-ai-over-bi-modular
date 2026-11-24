# Specifications — the sources requirements come from

## Latest owner decisions and engineering status — 21 November 2026

**Required handoff for Claude Code:** [Harness V3.1 technical upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) · [current ROADMAP](../../ROADMAP.md) · [Company Brain/modular access](../architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) · [evaluation gates](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md) · [technical documentation index](../architecture/README.md).

The master outline and historical specifications below remain the **original requirements baseline**, but **later explicit product-owner decisions supersede conflicting older target assumptions**: no chat-first annual budgeting; modular Workspaces and Work-owned approvals; certified Company Brain with approved forecast/variance values and scoped reads; explicit module entitlements with CFO/Admin exceptions; no physical DB per business module; four execution modes and an **upcoming** Deep Agents/LangGraph Harness V3.1 **upgrade**, retaining the current runtime; use existing **Opus 5.5** deck runner. Build **Variance Engine** then **Predictive** and **FP&A Forecasting** correctness before extending agent autonomy. The V3 specification is not evidence that new features have passed tests.


Leading source, in this order:

1. **[Master outline](Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md)** (17 Nov 2026) — the target
   architecture, the 9-module / 52-feature catalogue, the Chief of Staff, agent sandboxes, security, IaC and the phased
   roadmap. Where another document disagrees, the outline wins unless the owner decides otherwise.
2. **[Implementation mandate](Frontier_Finance_Claude_Code_Master_Implementation_Prompt.md)** — how the outline is built:
   vertical slices, evidence, the design-system pipeline, security invariants, the ledger.
3. **[`chatgpt/`](chatgpt/)** — the earlier step and engine specifications written with ChatGPT (12–13 Nov 2026). They
   detail parts of the outline; the existing contracts in `docs/*/*_CONTRACT.md` cite them by file name.

| File in `chatgpt/` | Subject (from its title) |
|---|---|
| `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md` | Step 01 — data foundation |
| `FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md` | Step 02 — widget registry and library |
| `FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md` | Step 03 — agent registry and prompt library |
| `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md` | Step 04 — project creation and work assignment |
| `FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md` | Step 05 — financial baseline |
| `FRONTIER_FINANCE_STEP_06_TARGET_PROCESSING_SPEC_REVIEWED_v1.md` | Step 06 — targets |
| `FRONTIER_FINANCE_STEP_07_BUDGET_DEVELOPMENT_SUBMISSION_PROCESSING_SPEC_REVIEWED_v1.md` | Step 07 — budget development and submission |
| `FRONTIER_FINANCE_STEP_08_BUDGET_CHALLENGE_APPROVAL_PUBLICATION_SPEC_REVIEWED_v1.md` | Step 08 — budget challenge, approval, publication |
| `FRONTIER_FINANCE_STEP_09_WIDGET_FIRST_FINANCE_DASHBOARDS_SEMANTIC_CONSUMPTION_SPEC_REVIEWED_v1.md` | Step 09 — widget-first finance dashboards |
| `FRONTIER_FINANCE_POST_09_SPEC_10_PROJECT_SPACE_PROCESS_STEPS_AI_COWORK_v1.md` | Spec 10 — project space, process steps, AI co-work (the `(1)` copy is byte-identical) |
| `FRONTIER_FINANCE_POST_09_SPEC_11_ADMIN_GOVERNANCE_JOURNEY_AUDIT_ACCEPTANCE_v1.md` | Spec 11 — admin governance, journey audit, acceptance |
| `FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md` | Engine 01 — scenario simulation |
| `FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md` | Engine 02 — decision optimization |
| `FRONTIER_FINANCE_DATA_INTEGRATION_MANAGEMENT_SPEC_v1.1.md` | Data integration and management |
| `FRONTIER_FINANCE_PLANNING_PERFORMANCE_DASHBOARDS_DETAILED_BLUEPRINT_V1 (1).md` | Planning & Performance dashboards blueprint |
| `FRONTIER_FINANCE_ENGINE_REUSE_AND_GAP_IMPLEMENTATION_PROMPTS.md` | Prompts: engine reuse and gaps |
| `FRONTIER_FINANCE_MASTER_FIX_PROMPT_REVIEWS_STEPS_01_04.md` | Prompt: fixes from the reviews of steps 01–04 |
| `FRONTIER_FINANCE_ONE_SHOT_FIX_PROMPT_AND_ENGINE_GAPS.md` | Prompt: one-shot fix and engine gaps |
| `FRONTIER_FINANCE_IMPLEMENTATIE_PR01_FAIL_CLOSED_PATCH.md` | Prompt: PR01 fail-closed patch |

## Review batches (18 Nov 2026)

Evidence-first review prompts per area of the outline; each asks for a live demo, failure cases, saved screenshots and a
Dutch summary. `ALL_REVIEW_PROMPTS.md` holds all 23; separate files so far:

| File | Batch |
|---|---|
| `B00_reality_baseline_and_evidence_foundation.md` | B00 — reality baseline and evidence foundation |
| `B01_unified_ui_design_system_navigation_and_visual_qa.md` | B01 — unified UI, design system, navigation, visual QA |
| `B03_budgeting_and_fp_a_six_features_seven_dashboards.md` | B03 — Budgeting & FP&A: six features, seven dashboards |
| `B13_chief_of_staff_deep_agents_langgraph_memory_and_automation.md` | B13 — Chief of Staff, Deep Agents, LangGraph, memory |
| `B14_agent_sandbox_runtime_policies_and_artifact_exchange.md` | B14 — agent sandbox runtime, policies, artifact exchange |

They refer to `00_REVIEW_PROTOCOL.md` (the shared protocol), which is not in this folder yet.

How the outline maps to code: [`../architecture/REQUIREMENT_TRACEABILITY.md`](../architecture/REQUIREMENT_TRACEABILITY.md)
(status per section) and [`../architecture/REPOSITORY_MAP.md`](../architecture/REPOSITORY_MAP.md) (where each part of the
outline's target tree lives today).
