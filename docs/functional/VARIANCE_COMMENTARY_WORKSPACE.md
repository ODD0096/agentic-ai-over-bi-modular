# WS4 Variance & Commentary workspace — functional description

For FP&A analysts, budget owners and the Head of FP&A. Technical evidence: `docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

Every month, after the actuals are accepted, every **material** variance against the budget needs accepted
commentary before the interval is approved. WS4 is where that happens: a worklist of the material variances, the
detail and drivers of each, a draft commentary, the budget owner's input and the Head of FP&A's acceptance (gate G1).

## 2. The data it uses

The same ledger, budget version and drivers as the Performance & Variance dashboard (one source, read through the
module's shared definitions; see [Variance Engine](VARIANCE_ENGINE.md)). Nothing is copied into a second ledger.

## 3. What it calculates

**A variance case** is one legal entity's P&L line in the last closed month against the budget version (e.g. *Corvane
Upstream · Operating cost*: actual −507.1, budget −453.9, variance **−53.2** USD m, October 2026).

**Material** means above the organisation's materiality on **both** counts — the amount (Admin → Modules,
*Materiality (USD m)*, default 5) **and** the share of the line's budget (*Materiality (% of budget)*, default 5 %). Each
case says why, e.g. *"USD 53.2 m > USD 5 m and 11.7% of budget > 5%"*. A line without a budget is not a case (no
variance against 0). The worklist says how many lines it tested ("2 material of 10 entity × P&L lines tested").

**Versions.** A case is read again every time the worklist opens. When its source figures change (a late posting, a new
budget version), a **new revision** is stored; the earlier ones are kept and cannot be changed. An explanation written
against an earlier revision is kept and the case is marked **"explained against earlier figures"** — never silently
carried onto the new figures.

**The review of a case** (open it from the worklist):
1. **Drivers.** The case's measured drivers are the entity's cost centres for that P&L line, from the variance tree;
   they add up to the case (Upstream operating cost: −21.3 −17.0 −10.3 −5.9 +1.3 = −53.2). The analyst marks each one
   **supported** or **unexplained**; an unexplained driver needs a note.
2. **Commentary.** The analyst writes what changed, why, whether it is temporary or structural, the full-year effect
   and the action, with its sources (the marked driver rows).
3. **Budget owner.** The analyst may ask a named budget owner a question; only that person answers.
4. **Acceptance (G1).** The Head of FP&A accepts or returns it with a reason.

## 4. What you see

| Where | What |
|---|---|
| Performance & Variance dashboard, below the cards | **Variance worklist**: entity · line, actual, budget, variance, why material, state (and revision) |
| Work → a WS4 step | the same worklist in the step's context |
| A case (click its row) | figures and why material, drivers with supported/unexplained and notes, commentary, budget owner's question and answer, acceptance, revisions |

## 5. Controls

- Nobody changes a figure here: the case's figures come from the ledger and the budget version.
- Each step is the person's own: the screen shows only the steps the person may take, and the server checks them again
  (FP&A analysts and others who may explain variances: reasons and commentary; the asked budget owner: the answer; the
  Head of FP&A: accept or return). The Head of FP&A never accepts their own commentary.
- G1 is refused while there is no commentary, an unexplained driver has no note, the asked owner has not answered, or
  the commentary explains earlier figures (the case was revised since).
- Every step needs the case's current version (two people cannot overwrite each other) and is an audit event; agents
  never accept.
- Revisions are append-only; every new case and every revision is an event in the audit trail.
- Who may see the worklist: whoever may open the Performance & Variance dashboard.

## 6. Agreed definitions

Materiality: absolute **and** percentage, configurable per organisation (owner decision 22 November 2026).

## 7. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| WS4 is not a startable workspace in the wizard (for any organisation; the wizard knows W01–W07) | the review runs on the case from the worklist; a WS4 run's steps show the worklist when one exists | WS4 workspace start (later step) |
| An AI draft of the commentary is not offered on this screen yet | the analyst writes it (the Chief of Staff can draft one in chat) | later |
| The KPI "Material variances" counts driver commentary items (a finer grain than entity × line) | 12 on the KPI against 2 in the worklist; the worklist says so | later (one count) |

## 8. Release notes

### M7 B-05 — The worklist says whether a variance is certified · 27 November 2026 · *in review*

- Each case shows its Company Brain state beside its review state: *Certified* (the accepted variance, same value and
  version as the Brain), *Not current* (the figures changed after acceptance), *Certification pending* or *Conflict*. An
  opened case says it under the figures, with the version and who approved it. Details: `COMPANY_BRAIN.md`.

### M2 FF-V-09 — Accepted cases in Company Brain · 22 November 2026 · *released*
- An accepted case (G1) becomes a certified [Company Brain](COMPANY_BRAIN.md) fact; the Chief of Staff's variance agent
  reads accepted cases as accepted and open ones as drafts, and never accepts.

### M2 FF-V-08b — The case review · 22 November 2026 · *released* (PR #30)
- **New:** open a case from the worklist and review it: mark each driver (cost centre) **supported** or
  **unexplained** with a note, write the commentary with its sources, ask a budget owner, and the Head of FP&A
  **accepts (G1)** or returns it with a reason. Each person sees only their own steps.
- **Controls:** no acceptance of one's own commentary, none with an unexplained driver without a note, an unanswered
  owner question, or commentary of earlier figures; versioned and audited steps.
- **Business review** (CFO / Head of FP&A perspective): applied — the budget owner can be asked before the commentary is
  written; sources are listed by name. Recorded: prefill the owner of a cost centre (needs owners in the data).

### M2 FF-V-08a — Versioned variance cases and the worklist · 22 November 2026 · *released* (PR #29)
- **New:** the variance worklist (below the Performance & Variance dashboard and in WS4 steps). October 2026: **2
  material of 10** entity × P&L lines — Corvane Upstream operating cost −53.2 and Refining & Marketing operating cost
  −13.5 — each with why it is material (amount **and** share of budget).
- **New:** cases are versioned; a change in the source figures writes a new revision and marks an earlier explanation
  as against earlier figures.
- **Business review** (CFO / Head of FP&A perspective): the right grain to start a review from; applied — the worklist
  says how many lines it tested and how it relates to the KPI's commentary count. Recorded: one count on the KPI and the
  worklist (FF-V-08b).
