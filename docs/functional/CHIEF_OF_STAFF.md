# Chief of Staff — how a question is answered — functional description

For everyone who asks the Chief of Staff (the AI lead in chat) a question: the CFO, FP&A, controllers and budget
owners. Design: `docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md` §3 and §8 (H3); technical evidence:
`docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

The Chief of Staff answers finance questions in chat. Not every question needs an AI investigation: "what is the
approved forecast for Group EBITDA in December?" has one right answer, the certified figure, and a model adds nothing
but time and risk. "Why is EBITDA below budget?" does need an investigation. And "start the FY2027 budget" is not a
question at all but a governed process, which belongs to its Workspace and the people who own it.

So before any model runs, the Chief of Staff decides **how** the question is answered.

## 2. The four ways a question is answered

| Way | When | What happens | Where you see it |
|---|---|---|---|
| **Direct** | You ask for a certified figure: an approved forecast, the released outlook (Latest Estimate) or an accepted variance, for one metric | The figure is read from the Company Brain and written out as a table — month, value, state, source — with its version and approver. **No AI model runs.** | "Answered directly from the Company Brain · no agent" above the answer |
| **Workflow** | You ask to start, approve, release or publish a governed process (the annual budget, the Latest Estimate, variance commentary) | You get the link to where that is done: the Workspace wizard (start) or Work (approve, release, publish). **Nothing is started or approved from chat.** | "Pointed to the Workspace · no agent" above the answer |
| **AI function** | You ask for a draft commentary on one certified variance ("Draft commentary on the Upstream operating cost variance for October 2026") | The Variance & Commentary Agent writes it in **one call, with no tools**, from the certified variance only: its figures, reasons, the owner's answer and the accepted commentary. Every figure in the draft is checked; a draft with a figure that is not in the variance is **not shown**. Nothing is saved. | "Drafted by the Variance & Commentary Agent · one call, no tools" above the answer |
| **Investigation** | Everything else: a why, a comparison, an explanation, a draft, a follow-up, a question with what is on your screen | The Chief of Staff investigates with its tools and team, as before, and its answer is checked before it is sent | "Answered by the Chief of Staff" |

The choice is made from **your own words**, on the server. It is deliberately narrow: a question that asks why,
compares, explains or needs a draft is never answered directly. When a direct read finds no certified figure that
matches one metric — for example "the forecast for EBITDA" when the Brain holds Group *and* Upstream EBITDA — the
question goes to the investigation, and the answer's details say why. Questions in English and Dutch are recognised.

## 3. What a direct answer contains

- One metric (the one you named; for the released outlook the group, unless you name an entity such as Upstream).
- A month you named ("December 2026", "2026-12"), or every month the Brain holds for it, in order.
- Per month: the value, its state (*Certified*, *Not current*, *Certification pending*, *Conflict* — the Company
  Brain's states), and its `[brain:…]` reference. A figure that is not certified shows its state and **no value**.
- The version and who approved it.
- The sentence "Read directly from the Company Brain's certified facts; no agent was started."

What you may see is what the Company Brain lets you see: your module access and your FP&A data scope apply unchanged.

## 3c. Direct answers from the plan and the variance result

Two more questions are answered directly, without an AI model, from the engine the dashboards use:

| You ask | Read from | You get |
|---|---|---|
| A full-year figure of the plan: EBITDA, EBITDA margin, revenue, net profit, closing or lowest cash ("What is the full-year EBITDA in the plan?") | The three-statement plan the dashboards show, for your FP&A scope (the group, or the entity you name) | The figure for the plan horizon, the plan and why it is the one shown, its status and input fingerprint, and whether the Company Brain certifies it |
| A variance against budget, forecast or prior year, last month or year to date ("What is Upstream EBITDA against budget year to date?") | The Performance & Variance dashboard's variance result, for your access | The line you named (EBITDA and every entity when you name none) against the comparison you named (all three when you name none), each with its reference, the versions compared, and that positive is favourable |

Variance figures here are **working figures, not certified**: a variance is certified once it is accepted in WS4 (ask
for "the accepted variance" to get the certified one). A specific month ("October 2026") or a line the dashboard does
not hold goes to the investigation. The header above the answer names the source: "Answered directly from the plan
engine" or "… from the variance result".

## 3a. What a draft commentary contains

- The draft: three to five sentences — the gap, favourable or unfavourable, what explains it as far as the variance
  records it, and what to watch next. Where no cause is recorded, it says so; it never invents one.
- Under it, from the Company Brain and written in code: actual, budget, variance and the `[brain:…]` reference.
- "A draft only, nothing is saved", with the link to the WS4 Variance worklist, where the case owner records the
  commentary and the reviewer accepts it.
- When the variance you name is not certified (open, not current, in conflict) or not one single variance, the
  Chief of Staff investigates instead and says so.

## 3b. Skills: which instructions an agent follows

A skill is a written method or house style from the library — for Budgeting & FP&A: the house style for FP&A
explanations, the finance verification rules and the benchmark method. A skill is an instruction, never a permission:
it gives an agent no tool and no access.

- **Only what the task needs.** An agent is given a skill only when its task asks for it: a variance question gets the
  FP&A house style (and the verification rules when it asks to check or reconcile), a peer comparison the benchmark
  method. Before, every FP&A agent got all three on every task. A skill without such a condition (a report's house
  style) is always given.
- **Pinned to a version.** Every skill has a version: a fingerprint of its text. A changed skill is a new version.
- **Recorded per answer.** Each answer records the skills its agents followed, as *name@version* — for example
  "Budgeting fpa · budgeting@e3981bbc3821" — so an answer can be traced to the exact instructions behind it.
- Which skills an agent may use is still set in Admin → Agents → the agent → Skills; selection only leaves out the
  ones a task does not need. A direct answer and a workflow pointer follow no skill.

## 3d. When the Chief of Staff asks you something

The Chief of Staff asks only when what decides the answer — the entity, period, version, scenario, owner or format —
is neither in your question nor in the data. It asks **one** short question, shaped to what it needs:

| Shape | When | What you do |
|---|---|---|
| One choice | The answer is one of a few known options (two up to the organisation's maximum, four by default) | Click it, press its number, or type your own |
| Several choices | More than one may apply (which entities, which lines) | Tick them, then **Send**; or type your own |
| Typed answer | Only you can say it: a target, a name, a reason | Type it and press Enter |

**What you named is not asked again.** When your question already names the period ("October 2026", "year to
date"), the entity ("the group", "Upstream") or the version ("against budget"), the Chief of Staff is not allowed to
ask about it: such a question is refused before it reaches you, and the run goes on with what you named. A question
about something you did not name is still asked — only that part. An answer you gave earlier in the run counts as
named. In the steps you see the refused question as "not asked: you already named …".

**Skip** (or Esc) goes on with the first choice, or with the most likely reading, and the answer says what it assumed.

Each question has its own id. Your answer names it, so:
- an answer to a question that is no longer open is refused, never applied to another question;
- the same answer sent twice (a double click, a reconnect) is worked on once: the second time you get the same result
  back and nothing runs again or is stored twice;
- every answer is recorded with the run, with how often it was sent again.

Only the person who started the run can answer it.

## 3e. When you ask to approve, release or publish

"Approve the latest estimate", "Release the budget", "Publish the outlook": the Chief of Staff reads your open
decisions in Work and shows them in the chat — **only the ones Work lets you decide** (your role, the item's owner,
separation of duties) — the ones your question is about first, then the rest, each with its due date and an **Open
the decision** link. The decision itself is made there, on the Work screen, by you, with your choice and a reason.

- Nothing waiting for you: it says so.
- You hold no role in Work that decides: it says that approving is done by the person who holds that role.
- The Chief of Staff never approves, releases or publishes anything: it has no capability that can.
- Starting a process ("Start the FY2027 budget") still links to the Workspace wizard.

## 3f. When you leave before the answer — the bell

You do not have to wait on the chat screen. When you go to another page or close the tab while the Chief of Staff is
working, the run goes on. When it ends you get a notification in the **bell** at the top right, next to your profile
picture:

| You see | When | It opens |
|---|---|---|
| "Your answer is ready: …" | The answer exists and is stored in the conversation | The original conversation, with the answer |
| "The Chief of Staff is waiting for your answer: …" | It needs one answer from you to go on | The original conversation, with the question |
| "The Chief of Staff could not finish: …" | The run failed | The original conversation, where Try again continues it |

"Ready" is said only when the answer is really stored — never for an answer that was not kept. The bell also shows
Work's own notifications (an item assigned to you, a decision waiting); those open the work item. Unread ones have a
yellow dot and are counted on the bell; a click marks one read, **Mark all read** marks them all. Only your own
notifications are shown.

## 4. Controls and governance

- **Admin → Agents → Chief of Staff → settings**: *Answer certified-figure questions directly (no agent)*, on by
  default. Switched off, every question goes to the investigation, as before. The change is audited with a reason,
  like every Chief of Staff setting.
- A direct answer calls no AI model, so it costs nothing and appears in no agent run; its read of the Company Brain is
  recorded like every other tool call.
- A draft commentary is a run of the Variance & Commentary Agent (Admin → Agents → its runs), on the model and within
  the daily cost limit set for that agent there. At its limit, or with its warehouse plugin switched off, the
  question goes to the investigation instead.
- A workflow answer never starts, approves or publishes anything: approvals stay with the named person in Work.
- Every run records the way it was answered.

## 5. Known limitations

| Limitation | What fixes it |
|---|---|
| A draft commentary covers one certified variance; commentary on several variances or a whole month goes to the investigation | Later H3 slice |
| A variance question for a named month goes to the investigation: the dashboard's variance result knows last month and year to date | Variance result by named month |
| The way a question was answered is shown above the answer, not yet as a node in an execution tree | H6 (execution tree and observability) |

## Release notes

### H5 FF-H5-01 — leave the chat; the bell tells you when the answer is ready — 2 Dec 2026 — *in review*

- **New:** a bell in the top bar with your notifications, unread counted, each opening where it belongs.
- **New:** an answer the Chief of Staff finishes after you left the chat is kept in the conversation and announced in
  the bell ("Your answer is ready"); a question it waits on and a run that failed are announced too. Before, an answer
  that finished after you left was not stored in the conversation, and there was no bell.

### H4 FF-H4-03 — what you named is not asked again — 29 Nov 2026 — *released*

- **Changed:** a question about a period, entity or version your words already name is refused in code before it
  reaches you; the run goes on with what you named, or asks only about the rest. Before, this was an instruction the
  model could ignore. Nothing changes on screen when the model already follows it (as for "Make the variance overview
  for the group, year to date, against budget", answered without a question before and after).

### H4 FF-H4-02 — your open decisions in the chat, decided in Work — 29 Nov 2026 — *released*

- **New:** "Approve the latest estimate" now shows the decisions waiting for you in Work, the ones about the latest
  estimate first, each with an **Open the decision** link to the Work screen where you decide. Before: a general
  sentence that approvals are made in Work. Corvane today: nothing is waiting for the CFO, and the answer says so.
- The header reads "Read your decisions in Work · no agent".

### H4 FF-H4-01 — questions shaped to what is needed; an answer is applied once — 29 Nov 2026 — *released*

- **Changed:** the Chief of Staff no longer has to offer exactly four choices. It asks one question as one choice,
  several choices (tick, then Send) or a typed answer. Before, "Make the variance overview" (Corvane, CFO) got four
  combined options ("Last closed month, group", "Year to date, by entity" …) because the question had to fit four.
- **New:** an answer is applied once. A double click or a reconnect returns the same result instead of an error or a
  second run; an answer to a closed question is refused. Every answer is recorded.
- **Setting renamed:** "Multiple-choice answers per question" is now "Most choices per question" (a maximum).

### H3 FF-H3-04 — direct answers from the plan and the variance result — 27 Nov 2026 — *released*

- **New:** "What is the full-year EBITDA in the plan?" (Corvane, CFO) answers 18,717.6 USD m for the plan horizon
  Nov 2026 – Oct 2027, plan-00003 (the released outlook), verified, certified by the Company Brain — in seconds,
  without a model. Before: a 31 s investigation that wrote "18,717,592,310 (currency units as the plan returns them)".
- **New:** "What is Upstream EBITDA against budget year to date?" answers +375.0 USD m against Budget FY26 v4,
  marked as working figures, not certified. Before: a 159 s investigation.

### H3 FF-H3-03 — only the skills a task needs, pinned and recorded — 27 Nov 2026 — *released*

- **Changed:** an agent now follows only the skills its task needs. Example (Corvane): "Why is Upstream operating cost
  over budget in October 2026?" — the Variance & Commentary Agent followed the FP&A house style and the verification
  rules, not the benchmark method it was given before; a draft commentary follows the house style only.
- **New:** every answer records its skills with their version (*name@version*); a changed skill is a new version.
- Nothing changes on screen.

### H3 FF-H3-02 — draft commentary as one bounded AI call — 27 Nov 2026 — *released*

- **New:** "Draft commentary on the accepted variance for Upstream operating cost in October 2026" (Corvane, CFO) is
  written by the Variance & Commentary Agent in one call with no tools, from the certified variance: 507.1 USD m
  actual against 453.9 USD m budget, 53.2 USD m over, by field (Field B 21.3, Field A 17.0, Field C 10.3, Field D 5.9,
  Exploration 1.3 under), cause not recorded yet. Before: an investigation by the Chief of Staff (29 s, a long answer
  with its own tables).
- **New safeguard:** a draft that names a figure the certified variance does not hold is not shown; you see which
  figures were not found.
- Nothing is saved: the commentary is recorded in WS4 by the case owner, as before.

### H3 FF-H3-01 — direct answers for certified figures, workflow pointers — 27 Nov 2026 — *released*

- **New:** a question for a certified figure is answered directly from the Company Brain, without an AI model. Example
  (Corvane, CFO): "What is the approved forecast for Group EBITDA in December 2026?" — before: an investigation by the
  Chief of Staff; now: the certified figure, its version and approver, in about a second.
- **New:** "Start the FY2027 budget" now links to the annual budget wizard (WS2) and "Approve the latest estimate"
  to Work; before, the Chief of Staff tried to help in chat.
- **Fixed:** a Company Brain figure quoted with its unit (for example −53.21 USD m) was reported by the answer check
  as "not found in what was read". It is now recognised; a figure that was not read is still reported.
- **New setting:** *Answer certified-figure questions directly (no agent)* in Admin → Agents.
