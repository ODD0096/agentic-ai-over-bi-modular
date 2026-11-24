# Agent registry contract (Frontier Finance Step 03)

Spec: `FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md` (§3, §5, §6, §8). Remediation rows
S03-A3-01…18. Branch `feat/pp-agents`. This document describes what is built; what is not built is marked
**NOT DONE**.

> **V3.1 engineering note (21 November 2026):** the [planned Harness V3.1 upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) **retains** the named-agent registry, budget and audit for every LLM invocation. `AI_FUNCTION` is a **registered bounded LLM operation**, not necessarily an autonomous Deep Agents loop. `DIRECT` financial engines do not need an LLM; module Workflows remain owned by the Work Engine. Company Brain-first discovery and user/module permissions must be enforced by policy, not inferred from an agent prompt. This note records a **target**, not a shipped change; [ROADMAP.md](../../ROADMAP.md) prioritizes Variance/Forecasting before broad AI runtime expansion.


## 1. One registry, two levels

| Level | What it is | Where |
| --- | --- | --- |
| Runtime agents | Every model call is recorded as a run of a named agent in `ai_agent_run` (unchanged owner rule of 12 Nov 2026) | `auto_ontology/server/agents_registry.py` `PLATFORM`, `module_agents()` |
| Logical agents (new) | The accountable specialisation: role, prompt bundle, declared capabilities, permitted invocation origins, output schema, status | `agents_registry.CATALOG` (`LogicalAgent`) |

There is no second registry, worker or store. A logical agent names the runtime agent keys that carry it out
(`aliases`); historic keys are never rewritten (`resolve_name`).

## 2. The catalog

| Stable id | Status | Phase | Aliases (legacy runtime keys) | Runtime adapter | Output schema |
| --- | --- | --- | --- | --- | --- |
| `ff.sidekick.coordinator` | draft | P0 (adapter only) | `chat_assistant` | harness chat turn (adapter only) | `ff.sidekick.CoordinatorResult.v1` |
| `ff.fpa.financial_analyst` | **active** | P0 | `budgeting_fpa.finance_review`, `budgeting_fpa/finance_review`, `finance_review` | none yet → health *Not configured* (profile + evals; runtime with the Step 05 baseline APIs) | `ff.fpa.BaselineFinding.v1` |
| `ff.fpa.diagnostics` | draft | P0 | — | none | `ff.fpa.DiagnosticsResult.v1` |
| `ff.fpa.target_advisor` | draft | P0 | — | none; Step 06 §10.3 text drafted by `POST /api/targets/v1/agents/prompt-drafts` (not active) | `ff.fpa.TargetAdvice.v1` |
| `ff.fpa.scenario_challenger` | draft | P1 | — | none | `ff.fpa.ScenarioChallenge.v1` |
| `ff.work.decision_preparer` | **active** | P0 | `work_preparer`, `budgeting_fpa.work_preparer`, `budgeting_fpa/work_preparer`, `operations.work_preparer`, `credit_risk.work_preparer` | `work/prework.py` | `ff.work.DecisionPackage.v1` = `prework.PackageOut` |
| `ff.work.workflow_reviewer` | **active** | P0 | `gate_reviewer`, `budgeting_fpa.workflow_review`, `budgeting_fpa/workflow_review`, `postgate_review` | `work/gate_review.py` | `ff.work.ReviewOut.v1` = `gate_review.ReviewOut` |
| `ff.widget.composer` | draft | P1 | — | none (after Step 02) | `ff.widget.WidgetDraft.v1` |
| `ff.data.quality_assistant` | draft | P1 | — | none | `ff.data.QualityFinding.v1` |
| `ff.audit.narrator` | draft | P2 | — | none | `ff.audit.ProjectNarrative.v1` |

`budgeting_fpa.peer_analyst` has no logical owner yet: `LEGACY_HANDLERS` keeps it resolvable (fpa/peers.py), as the spec
defers it to the peer process release. The legacy FP&A presentation agents (`finance_review`, `peer_analyst`) stay
`deprecated` while `FF_LEGACY_FPA_UI` is off (`fpa/legacy.py`, commit 9ad524af); `work_preparer` and `workflow_review`
stay active (W01–W07 run on them). Module id `budgeting_fpa` is unchanged.

Each `LogicalAgent` carries: `allowed_origins`, `authority` (read / propose only), `prompt_layers`
(`(layer, key)`; `{module}` = the module of the work), `capabilities` (declared handler ids), `model_profile`,
`decision_critical`, `candidate_prompts` (shipped v1 files not yet in the runtime bundle), `execution_policy`.

**Validation** (`validate_catalog`, `validate_agent_definition`): a duplicate id or alias is refused with a collision
report (AR-02); an authority other than read/propose, or a capability whose name approves, publishes, overrides,
freezes, books, writes, deletes, transfers, grants, certifies or releases, is refused (AR-05); unknown origins and
statuses are refused.

**Health** (Admin, `ai_governance/router.py::_health`): `ready` only when the agent is active, switched on for the
organisation, its module is on, it has a runtime adapter, its bundle resolves and its declared tools have deployed
handlers; otherwise `not_configured` with the reasons (spec §7.2: never shown "Active" without a runtime).

## 3. Invocation contracts

- **Origins** (§6.2): `user_chat_data_turn`, `user_chat_turn`, `explicit_owner_request`, `work_auto_prepare`,
  `post_gate_review`, `widget_action`, `scheduled_refresh`, `background`, `data_steward_task`,
  `completed_project_request`. Harness origins map onto them (`policy.origin_of`); a harness chat turn is a *data*
  turn only when the gateway's own turn record says so.
- **Envelope** (§5.2, `policy.invocation`): built on the server. A client may send only `work_item_ref` and `reason`;
  any tenant, user, role, version or hash field is refused (`InvocationRefused`), not dropped.
- **Result** (§5.3, `ai_governance/contracts.py`): `AgentResult`; the typed outputs per agent; one status map
  `STATUS_MAP` / `FROM_HARNESS` onto the Harness `CapabilityResult.status` and Work's run and package states — no
  second state machine (S03-A3-14). `denied`, `not_configured`, `timeout`, `blocked` never read as success.

## 4. Tool policy (S03-A3-08, ADR-14)

`ai_governance/policy.py`: a tool runs only when **declared by the agent ∩ served by a deployed handler
(`DEPLOYED_HANDLERS`, or registered in the Harness Gateway) ∩ permitted for the origin (`ORIGIN_MATRIX`) ∩ in the
caller's scope** (organisation switch, permissions). Unknown agent, undeclared tool, undeployed handler: denied and
recorded in the append-only `agent_tool_denial` (AR-03, AR-06). A module YAML `tools:` entry is mapped to a handler by
`MANIFEST_TOOL_HANDLERS`; an unmapped name is `not_configured`, never a grant.

- `text_to_sql` (`data.sql_read`) is permitted from `user_chat_data_turn` only. It is declared by no Work, widget or
  analyst agent. `policy.gateway_invoke` applies the agent policy first and then the gateway's own checks
  (identity, chat-only turn, org switch, input, bounds); with the agent policy patched open, the gateway still refuses
  every machine origin (test `test_ar25_the_gateway_refuses_sql_to_every_machine_origin…`).
- Work pre-work and the gate review do not call the gateway (spec §2.4): they assemble evidence with server-side
  readers, each of which now runs only when the policy allows it for the run's origin (`prework.tools_for`,
  `gate_review.READERS`). The effective tool set and the refusals are written into the run's `steps`.
- Propose through the gateway stays off (`allow_propose=False`); registering a propose capability is refused (AR-07).

## 5. Admin API (all under `/api/packs/admin/ai/`, organisation administrators, relayed by the existing packs proxy)

| Method and route | Purpose |
| --- | --- |
| `GET /packs/admin/ai/agents` | Registry with health, effective tools, effective bundle hash, runs (30 days) |
| `GET /packs/admin/ai/agents/{agent_id}` | Detail: layers, tools per origin, eval cases, last eval, pinned runs |
| `POST /packs/admin/ai/agents/{agent_id}/switch` | Switch an agent off/on for the organisation (reason) |
| `POST /packs/admin/ai/agents/{agent_id}/evaluate` | Run the agent's deterministic eval suite |
| `GET /packs/admin/ai/runs?agent_id=` | Model calls and Work run manifests with their pinned bundle hash |
| `GET /packs/admin/ai/runs/{table}/{id}` | One run's manifest (hashes and revision ids; 404 for another organisation) |
| `GET /packs/admin/ai/prompts/{key}/revisions` | Revisions, transitions, test reports, active alias |
| `POST /packs/admin/ai/prompts/{key}/revisions` | New immutable draft |
| `POST /packs/admin/ai/prompts/{key}/rollback` | Previous active approved revision (or shipped) |
| `POST /packs/admin/ai/prompts-migrate` | Snapshot legacy overrides (dry run first) |
| `GET /packs/admin/ai/revisions/{id}` · `/diff?against=` | One revision, unified diff |
| `POST /packs/admin/ai/revisions/{id}/evaluate · submit · approve · activate · retire` | Lifecycle (reason; CAS on activate) |

Frontend: Admin → Agents (`/admin/agents`, "Agent registry" tab: `components/admin/AgentGovernance.tsx`
`AgentRegistry`, `PinnedRuns`) and Admin → Prompts (`/admin/prompts`: `PromptRevisions`, `MigrateOverrides`). Details,
diffs and run manifests open as centered glass pop-ups (`fpa/ui` `Dialog`); lists scroll inside their own box.

## 6. NOT DONE (Step 03 scope, recorded honestly)

- `ff.fpa.*`, `ff.widget.composer`, `ff.data.quality_assistant`, `ff.audit.narrator`, `ff.sidekick.coordinator` have
  profiles, prompts and deterministic evals only; **no runtime invocation** (spec §12: later steps).
- **No agent-revision table** (`agent_revision`): agent definitions are versioned in code (`LogicalAgent.version`);
  the prompt side is fully revisioned. Agent clone / revision / activate APIs (§8.3) are NOT DONE.
- Organisation cost budgets per agent: the existing AI gate (`ai_budget`) applies; no per-agent budget table.
- Evaluation Lab (§7.1) beyond "run the deterministic suite" and per-revision reports: NOT DONE. LLM-judged cases are
  listed (`agent_llm`) but not run in CI.
- Canary activation flag `FRONTIER_AGENT_REGISTRY_ENABLED` (§11.2): NOT DONE — the resolver is always on; rollback is
  per prompt (alias) instead.
- Browser screenshots of the Admin screens: NOT DONE here (the integrator screenshots).
