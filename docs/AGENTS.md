# Agents: every LLM function is a registered agent

Owner decision, 12 Nov 2026: every LLM function that runs, in the background or in front of a person, is called an
**agent**, is registered, is listed per organisation in **Admin → Agents**, and every one of its runs is visible in the
audit trails — to ordinary users too, not only administrators.

## How it works

| Piece | Where |
| --- | --- |
| The registry (platform agents + module agents) | `auto_ontology/server/agents_registry.py`, `modules/<m>/agents/*.yaml` |
| Recording every run | the AI gate in `auto_ontology/server/ai_budget.py` (langchain clients) and `modules/_platform/providers` (SDK calls) write one `ai_agent_run` row per model call |
| Attribution | the `ai_budget.for_tenant(..., agent=, subject=)` block, else the module agent the provider was given (`_id`), else the platform agent whose code made the call (call stack); else `unregistered`, shown as a defect |
| Who it acted for | the signed-in person of the request (middleware), empty for scheduled runs |
| Admin → Agents | `/admin/agents`, API `GET /api/admin/agents` (administrators of the organisation) |
| Audit trails for every member | `GET /api/agents/runs?subject_id=`; merged into the work item audit trail (`/api/work/items/{id}/audit`) as `agent_run` events |

Agents read or propose. Nothing that accepts, approves, publishes or changes a figure is an agent's.

## Default agents (every organisation)

Chat assistant · Data question analyst · Evidence assistant · Tile analyst · Dashboard refresh agent ·
Suggestion agent · Report writer · Dashboard builder · Automation agent · Translator · Brand agent ·
Ontology builder · PII detector · Predictive discovery agent · Skill evaluator · Work preparer · Gate reviewer.

## Agents per organisation (the reference tenants)

| Organisation | Modules | Module agents (on top of the 17 platform agents) |
| --- | --- | --- |
| Azirra Basin Energy (`demo_mena_energy_001`) | executive, operations, commercial, supply_chain, hse | executive.tile_analyst, operations.tile_analyst, operations.work_preparer, commercial.tile_analyst, supply_chain.tile_analyst, hse.tile_analyst |
| Sahra Gulf Bank (`sahra_gulf_bank`) | credit_risk | credit_risk.tile_analyst, credit_risk.page_writer, credit_risk.report_writer, credit_risk.work_preparer |
| Cedarline Group (`cedarline_group`) | budgeting_fpa | budgeting_fpa.work_preparer, budgeting_fpa.workflow_review, budgeting_fpa.finance_review, budgeting_fpa.peer_analyst |
| Qarnet Energy Group (`qarnet_energy_group`) | budgeting_fpa | budgeting_fpa.work_preparer, budgeting_fpa.workflow_review, budgeting_fpa.finance_review, budgeting_fpa.peer_analyst |
| Corvane Energy Group (`corvane_energy_group`) | budgeting_fpa, cockpit part (and others) | budgeting_fpa.scenario_agent — Scenario Planning's chat: answers questions about the what-if on the screen (`POST /api/fpa-cockpit/planner/chat`), beside a card of the planner's own figures; read and propose only, every figure checked against the what-if's rows |

The table follows the tenants' `modules`; Admin → Agents always reads it live.

Admin → Agents is the **Agent Studio** (`frontend/components/admin/AgentStudio.tsx`): the functional agents with the
Chief of Staff on top (with its specialists and, per module switched on, that module's agents — which it calls too:
`team.module_members` gives each one whose own tools the harness can do (`MODULE_TOOLS`: facts and tile rows → the
definitions, data and metric reads; approved forecasts; the planner's what-if; documents) its registry role as brief,
its module's skills and its declared model; its runs are recorded under its own registry id; the setting
`sidekick.module_agents` switches it off), the module agents per module, the tools, the skills
and the **plugins**. An administrator may edit a
Chief of Staff specialist — on or off, at most five skills from the library, its tools (only narrowed, never
extended) and the organisation's own instructions — through the audited settings `team.<id>` / `team.<id>.skills` /
`.tools` / `.instructions` (`harness/sidekick/settings.py`); the runtime runs it as set (`team.effective`). The
plugins (`harness/sidekick/plugins.py`) are the outside systems agents could work with (Microsoft 365, market data,
ERP, BI): connected only where the platform reaches them today; any other is requested (`plugins.requested`).
Every agent, the Chief of Staff included, also has **how it runs** (`harness/sidekick/runtime.py`, settings
`agent.<id>.model` / `.effort` / `.hosting` / `.daily_cost_usd` / `.plugins_off`): its model (Claude Opus, Sonnet or
Haiku 5.5 through the platform's model gateway, sent as the chat box's model pick), its effort, its hosting (only a
host the platform calls can be chosen; Anthropic API, Microsoft Foundry on Azure, Amazon Bedrock, Google Vertex AI,
Azure OpenAI and self-hosted are requested through `hosting.requested`), a daily cost limit in dollars (estimated from
its runs today; at the limit it is not called and the lead is told why) and the connected plugins it may use (one
switched off takes its tools away). Each run records the model it ran on.

## Default and module agents

Admin → Agents splits them: **default agents** (every organisation) and **module agents** (grouped per module, with
whether the module is on). Admin → Modules shows each module's agents in its card. A module agent runs where its
module's work runs: `tile_analyst` / `finance_review` for the module's tile analyses, `report_writer` for its decks,
`page_writer` for canvas pages, `work_preparer` and `workflow_review` for its work items and gates
(`agents_registry.MODULE_ROLES`). `peer_analyst` writes comparability notes on a peer basket (Peer
Benchmarking → Peer review → "Ask the peer analyst"; `POST /api/fpa/peers/baskets/{id}/notes`), stored in the
append-only `fpa_peer_proposal`, every note checked against the cited facts. It decides nothing: the reviewer records
every review and membership with their own reason ("Use in review" only copies a note into the form).

## Logical agents, prompt revisions and pinned runs (Step 03)

On top of the runtime agents above, the registry holds the ten **logical agents** of Frontier Finance
(`agents_registry.CATALOG`: `ff.work.decision_preparer`, `ff.work.workflow_reviewer`, `ff.fpa.financial_analyst`
active; seven draft profiles). Work pre-work and the post-gate review run on a prompt bundle from the one resolver
(`ai_governance.resolver`), pinned per run and recorded with every model call in `ai_agent_run`
(`logical_agent`, `invocation_origin`, `prompt_bundle_hash`, `prompt_revisions`); older runs read `LEGACY_UNPINNED`.
An organisation's prompt wording is an immutable, reviewed revision (four-eyes for decision-critical prompts).
Contract: [`agents/AGENT_REGISTRY_CONTRACT.md`](agents/AGENT_REGISTRY_CONTRACT.md); pinning and migration:
[`agents/AGENT_PROMPT_POLICY_MIGRATION.md`](agents/AGENT_PROMPT_POLICY_MIGRATION.md); test evidence:
[`agents/STEP03_TEST_REPORT.md`](agents/STEP03_TEST_REPORT.md).
