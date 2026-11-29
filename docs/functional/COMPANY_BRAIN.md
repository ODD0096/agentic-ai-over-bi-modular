# Company Brain — certified business facts — functional description

For finance users and anyone who asks the Chief of Staff a question. Design: `docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md`;
technical evidence: `docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

One governed place where approved business figures can be found — by people and by AI agents — with where each came
from, which version it is, who approved it and whether it still holds. It is not a second ledger: every fact points
back to the record in its owning module.

## 2. What it holds today

**Accepted variance cases** (Budgeting & FP&A, WS4): when the Head of FP&A accepts a case at gate G1, the case becomes a
certified fact — the variance (USD m), entity, P&L line, month, budget version, the commentary, the drivers marked
supported or unexplained, the case revision, a fingerprint of the source figures and who accepted it.

**Approved forecasts** (Predictive Intelligence): each prediction's current approved forecast, one fact per month — the
forecast value with its 80% and 95% range, the model version, the run it came from, who approved the model and where
it was published. A forecast becomes certified once its run is published to the organisation's warehouse; until then
it reads as pending, without a value. It is a model forecast, not the released business outlook (Latest Estimate).

**The released outlook** (Budgeting & FP&A, WS5 or W02): once the CFO releases a Latest Estimate, its P&L, balance
sheet and cash flow — for the group and each legal entity, every forward month — become certified facts, with the
version, the cutoff, who approved it and when. They are written only from the version's pinned input, so they are
exactly the released figures; you read group figures with a group-wide FP&A scope and an entity's with that entity.

## 3. How a fact reads

| Status | Meaning |
|---|---|
| **CERTIFIED** | accepted at G1 and the source figures are still the ones it was accepted on |
| **STALE** | the source has moved on since (e.g. a late posting wrote a new revision of the case): shown with the new revision and the current figure beside the accepted one, never as current; it needs acceptance again |
| **PROJECTION_PENDING** | accepted, but not yet written to the Brain (the approval itself stands); it is written on the next read |
| **CONFLICT** | the figure stored in the Brain differs from its source at the same version (a fault, not a business change): neither figure is shown as certified until an administrator reprocesses it (Admin → Brain outbox) |

On a screen that shows a figure which may be a certified fact, two more answers are possible: **Not approved** (a
working figure, e.g. an open case or a draft forecast version — nothing to certify) and **Not confirmed** (you have no
access to the certified fact, so the screen does not claim it).

Drafts (open cases) are not Brain facts. The Chief of Staff's variance agent reads both and labels them: "Accepted
variance (gate G1)" or "Open variance case (draft, not accepted)". Agents may draft commentary for a person; they never
accept.

### Every fact is a typed business object

Each certified fact comes in one of three shapes, the same for every screen, agent and the Chief of Staff:

| Object | What it is |
|---|---|
| **VarianceResult** | One accepted variance case: the variance, actual and budget, the case revision, the commentary and the reasons |
| **PredictiveForecastRun** | One month of an approved model's official run: the value, its 80% and 95% range, the model version and the run. It is marked as *not* the business outlook |
| **OfficialOutlook** | One P&L, balance sheet or cash flow line of the released Latest Estimate, with the plan version it belongs to |

All three are built from the same four parts:
- **KPI:** the metric, its name, its exact unit and the module that owns it.
- **Entity:** the group, a legal entity, or the forecast's own scope.
- **Period:** the month, with its first and last day.
- **Approval:** who approved it, at which control (WS4 G1, model production deployment, WS5 release) and the source
  record.

An outlook line also carries its **FinancialForecastVersion**: the plan and the hash of the input it was released on.

A record that does not fit its shape is not certified. It is recorded as rejected and never shown as a Brain fact.

### How an approval reaches the Brain

Approving a record does not write the Brain fact directly. It writes an *event* in the same step as the approval and
its audit entry: accepting a variance case, releasing an outlook, publishing an official forecast run. The Brain
turns the event into facts:

- **Once per version.** The same approved version gives one event, and its facts are written once, however often it
  is processed.
- **Checked against the source.** The event carries a fingerprint of the approved figures. If the source has changed
  by the time it is processed, nothing is certified from it; the new version brings its own event.
- **Failures show.** A projection that fails is tried again, then marked failed with its reason. Until then the
  facts read as *pending*, never as certified.
- **Reprocessing.** An administrator sees the events per state and can process them again with a reason. Nothing is
  written twice.

## 4. Controls

- **Access before existence:** a person without the owning module (Budgeting & FP&A) sees no fact — no value, no count,
  no title; a fact asked for by id answers "not found".
- **Only approved records:** nothing is certified without its approval (G1); projecting the same approval twice
  changes nothing.
- Every projection is an audit event.

## 5. Where you see it

The same certified fact — the same value and the same version — on every surface that shows it (M7 B-05):

- **WS4 Variance & Commentary**: each case in the worklist carries its state beside *Closed*/*Open* (Certified, Not
  current, Certification pending, Conflict); an opened case says it under the figures, with the version and who
  approved it.
- **WS5 Forecast / Latest Estimate**: under the version line, *EBITDA, horizon* says whether the forward EBITDA shown is
  the released outlook's certified figure (the sum of its certified forward months) — or *Not approved* for a working
  version.
- **Performance & Variance dashboard**: the *Variance commentary* card lists the certified WS4 variances first, with
  their accepted commentary, revision and approver; one that is not current or in conflict shows its state and no
  figure. The source's driver commentary follows.
- **The Chief of Staff** (tools *Read the Company Brain* and *Read the variances*): it receives a value only for a
  certified fact; for any other state it receives the state and its explanation (a stale fact's last certified value
  as history), so it cannot quote one as current. Reading the plan, it is told whether the figures are the certified
  outlook.
- The API `GET /api/brain/facts`.

## 6. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| Budgets are not certified yet | only accepted variances, approved model forecasts and the released outlook are in the Brain | M7 (budget versions) |
| A forecast is certified when published, not separately reviewed for the Brain | the model approval and the publication are the controls | owner decision |
| No search across modules yet | facts are read by kind | M7 |
| The Executive Overview's *EBITDA forecast, FY* and "vs forecast" read the forecast versions in the organisation's warehouse (`plan_version`), not the WS5 released outlook | that KPI can differ from the certified outlook WS5 shows; it is not marked certified | owner decision: which forecast the executive dashboard shows (recorded with B-05) |
| The source's driver commentary on the Performance dashboard is not a Brain fact | it keeps its own *Accepted* status from the source system, below the certified WS4 variances | M8 WS4 (driver commentary through WS4) |
| Every change in the source makes a fact STALE, also an immaterial one | around close, small late postings ask for acceptance again | owner decision: keep a fact certified below materiality? |

## 7. Release notes

### M7 B-05 — One certified figure on every screen · 27 November 2026 · *in review*

- WS4, WS5, the Performance & Variance dashboard and the Chief of Staff now check the figure they show against the
  Company Brain and say the same thing about it: *Certified* (same value, same version, with the approver) or why not —
  *Not current*, *Certification pending*, *Conflict*, *Not approved*, *Not confirmed*.
- A new state, **Conflict**: when the Brain and its source disagree at the same version, neither figure is presented
  as certified.
- The released outlook now also reads *Certification pending* (released, not yet in the Brain) and *Not current*
  (re-pinned after its certification) instead of simply not appearing.
- The Chief of Staff no longer receives a value for a fact that is not certified.
- **Corvane, 27 Nov:** Upstream operating cost, October 2026, −53.21 USD m, version `76733ab1…`, approved by
  Noor Haldane — the same on WS4, the Performance dashboard and the Chief of Staff. The released Latest Estimate
  November 2026 (2): forward EBITDA 18,717.6 USD m *Certified* on WS5 (version `1107a38a4bc7`, approved by
  Adrian Vossberg); the earlier draft version reads *Not approved*. Screenshots:
  `docs/verification/2026-11-27-b05-certified-states/`.

### M7 B-02 — Approvals reach the Brain through a checked event · 26 November 2026 · *in review*

- An accepted variance case, a released outlook and a published official forecast now reach the Brain through an
  event written with the approval itself. Each event is checked against a fingerprint of the approved figures and
  projected once.
- A failure is retried and then shown with its reason. A changed source is not certified. An earlier forecast run is
  marked as superseded.
- Administrators can see the events per state and process them again with a reason; this is recorded in the audit
  trail.
- **Corvane, 26 Nov:** 18 events projected (16 forecast runs, 1 outlook, 1 variance case) and 9 earlier forecast runs
  marked as superseded. None failed.

### M7 B-01 — Every fact has an exact shape · 26 November 2026 · *in review*

- Every certified fact is now served as a typed business object: VarianceResult, PredictiveForecastRun or
  OfficialOutlook. Each has the same parts: KPI, entity, period, approval, plus the plan version for an outlook.
  Version, metric, unit and status are exact.
- A record is checked against its shape before it is certified. One that does not fit is rejected and recorded,
  never shown.
- **On 26 Nov:** all 3,223 facts already stored met their shape (1 variance, 102 forecast months, 3,120 outlook
  lines).
- The eight shapes are published as one contract that agents and screens read.

### M7 B-03 — The Chief of Staff looks in the Brain first · 26 November 2026 · *in review*
- **New:** the Chief of Staff (and its agents) read certified facts directly — accepted variances, approved forecasts
  and the released outlook, one fact or filtered by period, entity and metric — with their certification and source.
  The Brain's own rules apply: a fact you may not read is not found. Listed in Admin → Agents → Tools as "Company Brain".

### M6 FF-FF-10 — The released outlook in Company Brain · 25 November 2026 · *in review*
- **New:** the released Latest Estimate's statements are certified facts (group and entity, by month), the same figures
  as the forecast screens and the WS5 workspace. Measured on Qarnet: 1,872 facts; group revenue over the horizon in the
  Brain, the plan's KPI and the WS5 screen are the same (AED 106,766.3 m).

### M5 FF-FF-01 — Variance facts follow your scope · 25 November 2026 · *released*
- **Changed:** you read the accepted variance cases of the entities in your FP&A scope only; without an FP&A scope,
  none (an administrator included).

### M4 FF-PF-12 — Approved forecasts in Company Brain · 25 November 2026 · *released*
- **New:** each prediction's current approved forecast is a Company Brain fact per month, certified once its run is in
  the warehouse, pending without a value until then. The Chief of Staff's forecast answers point to these facts.
- **Measured on Corvane:** all 9 approved forecasts, 99 monthly facts, all certified.
- **Access:** as in FF-PF-11, someone with a narrower FP&A scope gets no forecast fact.

### M2 FF-V-09 — The first certified facts · 22 November 2026 · *released*
- **New:** an accepted variance case (G1) becomes a certified Company Brain fact, read by the Chief of Staff's variance
  agent and the API, with CERTIFIED / STALE / PROJECTION_PENDING and access by module.
- **Business review** (CFO / Head of FP&A perspective): the right line between draft and certified truth. Applied: a
  STALE fact is always given with its current figure, so an agent never quotes it as current. For an owner decision:
  should a change below materiality keep a fact certified?
