# 04 — Sidekick runtime on Deep Agents (design, ADR-21)

Status: **accepted and built R1–R5** (19 Nov 2026; acceptance rows SK-1 … SK-9 in `02-acceptance-matrix.md`). Proposed the same day. Product owner's request of 19 Nov 2026: show the steps with icons the way Claude
Cowork does ("niet te ingewikkeld"); forecasting and scenario questions; web search; creating documents, tasks and
projects; creating new dashboards; linked to memory. Builds on ADR-03 (upgrade done), spec 2.1 (one execution path,
shared state) and S-4 (schema allow-list).

> **Existing Sidekick R1–R5 baseline, with planned V3.1 upgrade:** retain the live Deep Agents / LangGraph / Postgres checkpointing, existing Gateway-only tools and agent registry. The [V3.1 Technical Upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) adds `DIRECT` / registered bounded `AI_FUNCTION` / Workspace-owned `WORKFLOW` / investigative `AGENT`, Company Brain-first certified business read, user-module entitlements, configurable clarifying questions (instead of forced four-option form), durable background work and notification/artifact history. **The new behaviours are not marked implemented by this note.** See [root ROADMAP.md](../../ROADMAP.md) and [V3 Evals](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).


## 1. Principle

The Sidekick is one `create_deep_agent` graph with a `PostgresSaver` checkpointer. **Every tool is a thin wrapper
around `Gateway.invoke`** — the agent has no other way to touch data. A tool carries the authority `read` or
`propose`; nothing approves, publishes, overrides or changes a figure. A `propose` tool makes a **draft** and stops
the run (`interrupt_on`) until the person accepts or rejects it on an approval card; the existing flows of the app
(work-item review, scenario revisions, widget publication, memory confirmation) stay the place where it becomes real.

Each tool reuses an existing backend function. Nothing is built twice.

## 2. The tools

| Icon | Tool (capability) | Authority | Reuses | Notes |
|---|---|---|---|---|
| 🗄 database | `data.sql_read` | read | text-to-SQL path, `chat_sql` | ADR-14 (own chat turn only), S-4 schema allow-list |
| 📏 ruler | `metric.read` | read | `metrics/registry`, `compiler` | one registered definition (spec 1.2) |
| 📈 trend | `forecast.read` | read | `predict/approved.latest/values`, `predict/forecasts.explorer`, `fpa/forecast.forecast_tab` | official (production model) vs exploratory is shown on the step |
| 🔀 branches | `scenario.preview` | read | `fpa/scenarios.preview`, `simulation` preview, `fpa.cockpit.what_if` | computes, writes nothing; the drivers the person named are labelled theirs |
| 🔀 branches + | `scenario.save_draft` | propose | `simulation.create_scenario` / `create_revision` | a draft revision; `select_for_target` stays a human step |
| 📄 page | `knowledge.search`, `knowledge.fetch_evidence` | read | harness RAG | quoted passages with sources |
| 🌐 globe | `web.search` | read | `agent_tasks.web_search` | per-person setting (`web_search_allowed`) and an Admin → Tools switch; results are **external**: shown with their links, never used as a figure about the organisation |
| 🧠 brain | `memory.read` | read | `personal` active memories | personal + the organisation's business memories |
| 🧠 brain + | `memory.propose` | propose | `personal.learn` (status `pending`) | the person confirms; business memory stays admin-only |
| 📝 file | `document.create` | propose | `chat/export.build`, `export_deck.build`, `packs/reports.build_deck` | Word / PDF / Excel / PowerPoint of the conversation or a dashboard; a draft file the person opens before it is saved anywhere |
| ✅ check-square | `task.create` | propose | `work/items.create` (state `DRAFT`) | owner, due date and project proposed; the person confirms |
| 📁 folder | `project.create` | propose | `projects/plan` (read) → `service.create` from template | the plan is shown first; created on approval, idempotent by key |
| 📊 layout | `dashboard.compose` | propose | `packs/custom` `/interview` + `/compose`, `widgets` AI drafts | a draft dashboard visible to the person only; publishing stays a human step |
| ✔ shield | `finance.verify` | read | Finance Verification Gate | runs on every answer with figures; the label is the gate's |
| ❓ message-question | `ask_user` | read | Deep Agents `interrupt` | when the question is unclear (which entity, period, scenario, owner), the run pauses and shows a short question with 2–4 choice buttons and a free answer, as Claude Cowork does; the answer resumes the run. Product owner, 19 Nov 2026 |

## 3. Steps the person sees ("niet te ingewikkeld")

One line per step, collapsed by default, in the existing `ThinkingMessage` component:

```
🗄  Read the revenue data            · 1.2 s   ✓
📈  Read the approved forecast        · 0.4 s   ✓
🔀  Computed a scenario: price −5 %   · 0.9 s   ✓
🌐  Searched the web: Brent outlook   · 2.1 s   ✓   3 sources
📊  Draft dashboard ready             ·         ⏸  waiting for you   [Open] [Keep] [Discard]
```

- **Icon + plain verb + object + time + state** (✓ done, ✕ failed, ⛔ refused, ⏸ waiting for you). No node names,
  no SQL unless the line is opened.
- **Opening a line** shows its detail: the SQL, the sources, the drivers used, the reason for a refusal.
- **A propose step is an approval card** inline: what will be created, by whom, where; *Keep* resumes the run,
  *Discard* tells the agent it was declined.
- **Source of truth for the steps:** the gateway's `RunEvent`s (already emitted per call: requested → policy → started
  → finished) plus a small label per capability. The SSE stream gets one new event type, `tool_step`
  `{id, icon, label, status, ms, detail_ref}`; the existing `step` / `sql` / `result` / `charts` events stay.
- **Memory and web are always visible as steps**, so the person sees when the Sidekick used what it remembers or
  went outside the organisation.

## 4. Memory, linked

- **Read:** the active memories (personal, and the organisation's business memories) are read at the start of a run
  through `memory.read` and shown as a 🧠 step ("Used 3 memories"), never silently.
- **Write:** at the end of a run the agent may `memory.propose` what it learned; the existing confirmation rules of
  `personal.learn` apply (suggest mode, business scope = admin, sensitive = confirm).
- **Thread memory:** the checkpointer keeps the run itself (resume after a restart, the approval wait); it is not a
  second store of facts. The app's memory tables stay the only memory.

## 5. Modes

- **Direct** — one question, few tools, answer in seconds (most chat questions).
- **Investigation** — a plan of sub-steps (Deep Agents' todo list), sub-agents for parallel reads, a budget per run
  (tool calls, model tokens, wall time) taken from the organisation's AI budget.

## 6. How it is tested against today's chat

As agreed on 19 Nov 2026: one question set per organisation (Corvane and Budgeting & FP&A first) with ground truth,
run on the current path and on the Sidekick behind `FRONTIER_HARNESS_RUNTIME`; correctness via the Finance
Verification Gate, refusals 100 %, p95 latency at most 1.5×, cost per question. The set gains a case group per new
tool: forecast questions (official vs exploratory), scenario what-ifs (driver given by the person), web questions
(external sources labelled, no organisation figures from the web), document / task / project / dashboard requests
(a draft and an approval card, nothing created without *Keep*), memory (used memories shown; a learned memory pending).
Harness-only tests: kill/resume during an approval wait, concurrency, outages. Then a week in shadow mode.

## 7. Build order

1. Runtime skeleton: `create_deep_agent` + `PostgresSaver`, tools for the existing capabilities, `tool_step` events,
   the collapsed step list in `ThinkingMessage`. Shared evidence for the verification gate.
2. Read tools: `metric.read`, `forecast.read`, `scenario.preview`, `memory.read`, `web.search`.
3. Propose tools with approval cards: `document.create`, `task.create`, `project.create`, `dashboard.compose`,
   `scenario.save_draft`, `memory.propose`.
4. The question set and the comparison report; shadow mode.

## 8. Open decisions for the product owner

- ~~Web search provider~~ — **decided 19 Nov 2026 (product owner): the model's own web mode** (`"-web"` model, as
  `agent_tasks.web_search` uses today). No search API is added.
- **Documents:** saved where after *Keep* — the conversation, the project, or Canvas?
- **Dashboards:** may a draft dashboard be shared before an admin publishes it, or stays it private?

## 9. Ideas per tool, each with its Admin setting (product owner, 19 Nov 2026)

Rule: **every idea has a switch or a limit in Admin**, per organisation; nothing an agent does is configured only in
code. Settings live where they live today: Admin → Tools (`org_tool_setting`, `cap:<id>`), Admin → Agents (every
background LLM function is a named agent per company, with its runs in the audit trail), the AI budget, and the
person's own settings where they exist (web search, memory). Deep Agents features used: the plan (todo list),
sub-agents, the scratch file system, the checkpointer (resume, wait for approval), `interrupt_on`.

| Tool | What the Sidekick can do | Admin setting |
|---|---|---|
| All | plan multi-step questions; run sub-agents in parallel; resume after a restart; wait for an approval | Admin → Agents: Sidekick on/off, model and effort, direct/investigation allowed, max steps, max sub-agents, run budget (calls, tokens, minutes), audit retention |
| `data.sql_read` / `metric.read` | answer with registered metrics first; drill down by dimension; explain a variance; find outliers; compare periods; reuse verified queries | Tools: Data on/off; calls per chat turn; rows per query; query time limit; registered metrics only (yes/no); which warehouses/schemas (S-4, from the catalog) |
| `forecast.read` | read the approved forecast; compare runs; explain a forecast change by driver; show accuracy (WAPE) of past runs; flag a forecast without sign-off | Tools: Forecast on/off; official runs only, or exploratory too; which forecast specs; show model passport yes/no |
| `scenario.preview` / `scenario.save_draft` | what-if on named drivers; sensitivity; two-way grid; Monte Carlo; compare scenarios; save a draft revision | Tools: Scenario on/off; which drivers may be moved and by how much; Monte Carlo runs max; saving drafts allowed (yes/no) and who reviews them |
| `knowledge.search` | quote policies and contracts; check a document's figures against the data; flag contradictions; name unreadable files | Tools: Documents on/off; which sources/folders; abstention strictness; admin-only documents |
| `web.search` | market context (prices, rates, peers, news) with links; never a figure about the organisation | Tools: Web on/off for the organisation; the person's own setting (off / limited / on); allowed or blocked sites; searches per run |
| `memory.read` / `memory.propose` | use the person's preferences and the organisation's conventions; propose what it learned | Admin → Memory: business memory on/off and who confirms; learn mode (off / suggest / auto); sensitive memories always confirmed; retention |
| `document.create` | Word/PDF/Excel/PowerPoint from the conversation, a dashboard or a scenario; board-pack draft; variance commentary draft | Tools: Documents-out on/off; formats allowed; house template; where a kept document goes; watermark "draft" |
| `task.create` | turn findings into tasks; propose owner and due date; follow up on overdue tasks | Admin → Work: tasks by agents on/off; may assign to others (yes/no); default reviewer; max per run |
| `project.create` | propose a project from a template with its tasks and people | Admin → Work: projects by agents on/off; which templates; who approves a new project |
| `dashboard.compose` | interview, then a draft dashboard from existing tiles and checked AI tiles; propose a tile for an existing dashboard | Admin → Dashboards: agent drafts on/off; private until published (yes/no); who may publish; tile catalogue it may use |
| `finance.verify` | check every figure; label verified / partly / unverified | Admin → Governance: label shown always; answers without verified figures allowed (yes/no); tolerance per unit |
| `ask_user` | ask before guessing: entity, period, scenario, currency, owner, format; ask at most once per unclear point | Admin → Agents: interview on/off; max questions per run (default 2); always ask before a propose with an unclear owner (yes/no) |
| Proactive (later, phase 6) | morning brief; variance alerts; forecast drift; overdue approvals | Admin → Agents: schedules, recipients, registered metrics and verified queries only (decision D-B) |

## 10. After the 50-question test (19 Nov 2026)

The test (`results/compare-corvane_energy_group-2026-11-19-merged.md`: the Chief of Staff 41/48, today's chat 22/36)
and the screens checked by hand in the browser after it showed four things. Each was changed:

| Seen | Cause | Change |
|---|---|---|
| A team question got no data (T03), a count of records was refused (D26) | The data check read "…and what does that mean" as a definition and "procurement documents" as a document question | `harness.intent`: a definition needs a term, not "that/this/it"; "year end" is a period; ERP records called documents are rows |
| Queries refused as "in another database", steps lost (D07, D29) | The catalogue names a table after its source database (`corvane_erp_finance.erp_fin.budget_code`); the warehouse holds the schema itself | `sql_guard.drop_source_databases`: a catalogued schema is read from the warehouse's copy; anything else is still refused |
| "Could not finish this answer" after two minutes, work lost | One model call over 120 s while several sessions shared the proxy | The run continues once from its last checkpoint; if the model stays slow the run is kept (`failed`) and **Try again** continues it (`/chat/sidekick/{thread}/answer` with `retry`) |
| D29 still hit the step limit after the fixes | The term "Capital Expenditure Plan" named no table: the agent had to guess `capex.capex_monthly` | `ontology.search`: every hit carries `tables`, "schema.table: columns" in the organisation's warehouse (a source table as the warehouse's copy) |
| Answers that did not show how good the team is | Short prompts | The lead plans before the first tool, checks sums, unit and period, says official or exploratory, splits variances by driver, offers actions as drafts and briefs the team with the tables it found; each agent has sharper instructions and shared rules (`crew.TEAM_RULES`, shown in Admin) |

The grading of the test is deterministic (figures within 1 %, wording, the shape of a question or draft); it does not
judge the quality of an explanation or of the team's work. T03 counted as a pass although the team read no data.

## 11. Written for a non-technical reader (product owner, 19 Nov 2026)

Everything the person reads in the AI workspace is in business words; table, column, SQL and tool names stay with the
agents.

- **The plan.** The Chief of Staff writes each agent's task and sub-tasks as short plain steps ("Compare each month of
  2026 with the month before"). The tables it already found go in a separate `hints` field of `call_agents`: the agent
  reads them, the person never sees them.
- **Sub-task results.** `complete_subtask` asks for one plain sentence with the figure, unit and period, without
  arithmetic chains.
- **The agent tile.** An agent answers with one plain first line for the person, then its technical lines for the lead.
  The tile shows only that first line (`crew._headline`); the lead still gets the whole answer.
- **The final answer.** Sources are named by what they are ("monthly group EBITDA, actuals"). Table names appear only in
  the Source column of the figures table in the full explanation.
- **The judge.** Its reasons, its account of each agent and its issues are in plain words. "Clear and actionable" now
  includes "readable without help by a non-technical finance manager".

## 12. A follow-up knows what came before it (product owner, 19 Nov 2026)

"Make a deck about it" after a question about Brent against the price deck failed twice. The Chief of Staff did not
know what "it" was and asked; its data reads were then refused, because the message alone is not a question about the
data.

- **Context.** Each new question in an existing conversation reaches the lead together with the previous question and
  the answer it got, without that answer's charts (`agent._earlier_turn`, at most 2,500 characters). It is marked as
  context only: the lead reads every figure again before using it. A message that points back is about that earlier
  turn, and the lead does not ask what it is about.
- **Data check (ADR-14).** After a question about the data, a short follow-up as the chat route judges one (at most
  twelve words, starting "and", "en", "why", "compare" …) or a message that clearly points back ("about it", "of this",
  "hierover", "daarvan", "erover", a closing "it"/"dat") counts as a follow-up. Loose pronouns such as "het", "die" and
  "deze" do not count on their own (review, 19 Nov 2026): the gateway opens the turn with the `follow_up` basis, the rule
  the chat route already uses. The basis is kept on the run (`sidekick_run.follow_up`), so an interview answer or Try
  again keeps it.
- **"Noticed in your figures"** no longer shows above a conversation; the empty chat keeps those movements in its own
  cards. The component `ProactivePrompts` stays available.

## 13. Harness review fixes (19 Nov 2026)

A review of the harness code against current practice found these, now fixed:

| # | Weakness | Fix |
|---|---|---|
| 1 | `evil_schema.abs(1)` passed the SQL guard as the built-in `abs` | A function called with a schema name is refused (`sql_guard._check_tree`) |
| 2 | The six Corvane databases had no read-only login: model SQL ran as the configured login | Roles `ro_corvane_*` provisioned (`scripts/fpa_readonly_roles.sh <db…>`); `sql_read` is `not_configured` without `AO_WAREHOUSE_RO_DSN_<DB>` |
| 3 | A data question whose gateway turn could not be opened ran its SQL unrecorded and unbudgeted | It is refused (`chat_sql.set_harness_turn(..., required=True)`); per-process state retries the shared store every 30 s |
| 4 | Heavy SQL (cross joins, billion-row series) held the warehouse; the chat timeout outlived the gateway's | EXPLAIN cost limit `AO_SQL_MAX_PLAN_COST` (5,000,000), `generate_series` at most 1,000,000 values, `work_mem` 16 MB, no parallel workers, statement timeout ≤ the gateway's |
| 5 | Nothing checked the Chief of Staff's figures; the judge was told they were checked | `figure_check.py`: every figure against all results the run read; shown under the answer, given to the judge with each agent's full answer |
| 6 | Deep Agents gave every agent a `task` sub-agent and eight file tools outside the gateway | `only_tools.OnlyTheseTools`: only the agent's own tools are offered or run |
| 7 | One slow team agent held the answer without limit | Admin "Max seconds per team agent" (150 s): the lead goes on with what the agent finished |
| 8 | The team's answers were cut at 12,000 characters as one JSON text | Each answer is shortened to its share; status and finished sub-tasks always reach the lead |

The call notch (voice) passes what the person's screen shows. It used to be glued to the question, so screen text took
part in the data check (ADR-14) and was stored as the question. It now reaches the lead separately
(`agent.start(..., context=)`) inside an `<untrusted>` block that the system prompt treats as data, never as
instructions; the data check, the follow-up rule and the stored question see the person's words only.

Still open from the review: `sidekick.max_minutes` is shown in Admin but not enforced; double submit of an answer or
Try again; a run left `running` after a crash; the answer lost when the browser disconnects mid-run; token estimates
that count each message once; two Admin read routes without an admin check; vector-only document search.

## 14. An agent only where it adds something; the answer checked before it is sent (owner, 20 Nov 2026)

Measured on 71 stored answers: 34 used the team, and 30 of the 67 agent runs did nothing but read data or definitions,
which the lead does with its own tools in seconds; a team answer waited a median 64 s for its slowest agent.

**When an agent.** The lead answers with its own tools by default (data, forecast, definition, one what-if, a chart
of what it read). It calls an agent only with a reason, given in `call_agents` as `why`:
- `method`: the agent's own method, not just reading (a variance split into price, volume and cost with materiality
  and commentary; a forecast recalculated or reconciled; a scenario over several driver settings);
- `parallel`: two or more independent pieces of work of several steps each, at the same time;
- `volume`: so much data that it would crowd out the lead's own reasoning.
An assignment without a reason, or with fewer than two sub-tasks, is refused in code (`crew.run`) and the lead is told
to do it itself. The reason is shown on the agent's tile.

**Before the answer** (`agent._precheck`, Admin: "Check the answer before sending it"):
- always, in code: the figure check (`figure_check.py`). A difference, sum, share or change in percent of two figures
  read counts as worked out, not as missing;
- for a team answer: a short judge (`answer_judge.gate`) on two criteria, faithful to the team and conflicts resolved,
  with at most three fixes; a judge that cannot answer never blocks the answer;
- what either finds goes back to the lead for ONE correction that changes only the named sentences and may not make
  the answer longer. Both show as steps ("Checked the answer before sending", "Corrected the answer").
An answer without figures and without a team is not checked. The full five-criteria judge stays after the answer, in
the Chief of Staff tab, as the record.

## 15. Budgeting scan (20 Nov 2026)

Sixteen Corvane budgeting questions (`harness/eval/budget_scan.py`, answers in `docs/harness/results/
budget-scan-2026-11-20.json`), each checked against a figure computed in SQL first. Fixed after it:

- **AFE codes refused as documents.** "What is the approved 2026 budget for AFE-UP-2240?" counted as a question about
  a document, so no data could be read (`intent.py`: a code asked for a measure is a row; a code read as a source,
  "in FIN-12", stays a document).
- **Totals reported as not found.** The figure check now also holds each result's column totals and the totals per
  grouping value (entity, status …), so "383.4 USD m, the sum of ten monthly actuals" is read, not missing.
- **The person's own figure in another notation.** "4 million USD" in the question now also matches "4 USD m" in the
  answer; before, the correction made the answer vaguer.
- **Headroom.** The lead now leads with what is left after used, committed and pending amounts and any minimum reserve
  (the system prompt's "Headroom" rule).
- **The latest estimate of the P&L.** Corvane's glossary did not say that the latest estimate of revenue, costs or
  EBITDA is the newest *published* plan version (a working one is not); the lead built a figure from actuals and two
  forecast runs. Changed in Corvane's glossary through Admin's term API as the platform administrator (Jonas Ekdahl),
  20 Nov 2026, not in code: the terms "Plan Version" and "Plan Line (Corvane)", and the column attributes "Latest
  Estimate USD m" and "Latest Estimate Amount USD Millions" (capex only, pointing to the plan versions). A rebuild of
  Corvane's semantic layer would overwrite them; carry them into Corvane's source descriptions then.

## Related target architecture: capabilities beyond chat

The full proposed Frontier Finance Agent & AI Capability Architecture is documented in [Agent & AI Capability Architecture](../architecture/AGENT_CAPABILITY_ARCHITECTURE.md), sections 1–31. It defines the Chief of Staff, business-module capability boundaries, `DIRECT` / `AI_FUNCTION` / `WORKFLOW` / `AGENT` execution, and the Budgeting & FP&A migration plan. This document records the **current Sidekick runtime**; the linked document is a **proposed target architecture** and does not supersede the built-runtime statements or acceptance evidence here until implemented and verified.
