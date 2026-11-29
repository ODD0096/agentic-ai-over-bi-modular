# WS5 Forecast / Latest Estimate workspace — functional description

For the FP&A analyst, budget owners, the Head of FP&A and the CFO. Technical evidence:
`docs/architecture/IMPLEMENTATION_LEDGER.md` (M6 FF-FF-09). Engine: [the Financial Forecasting Engine](FINANCIAL_FORECASTING_ENGINE.md).

## 1. What it is for

One monthly (or triggered) round that turns the latest closed month into a released Latest Estimate: actuals rolled
in, drivers reviewed, owners heard, the movement from the last released outlook explained, a decision on whether a
full reforecast is needed, and the CFO's approval — after which that version is the official outlook and never changes.

## 2. How you start it

Work → Projects → **+ New workspace** → **Forecast / Latest Estimate**. The workspace gets its own forecast version
(a draft that starts from the current working drivers, workforce and capex); every screen reads that version.

## 3. The six screens

| Step | Who | What you see (from the three-statement plan, for your FP&A scope) |
|---|---|---|
| Rolling update | FP&A analyst | the last six closed months (group revenue and EBITDA, EBITDA calculated the plan's way) and the forecast KPIs |
| Driver adjustment | FP&A analyst | the drivers the plan reads, recorded changes with who and why, and the predictive input this version uses (an official Predictive run, or a named declaration that it uses none) |
| Owner input | budget owner | the plan for each legal entity in your scope; a business-unit owner is told why no entity figures show |
| Forecast bridge | Head of FP&A | each KPI against the last released outlook, with the change; for a first forecast, said plainly |
| Reforecast trigger (D5) | Head of FP&A | the advice — a full reforecast when an engine check failed or group EBITDA moved more than ±5% from the last released outlook — and the decision, which stays yours |
| Approve and publish (G1) | CFO (not the starter) | the engine checks, the predictive input, and whether the version is ready |

Every screen states the version, the actuals cutoff, the horizon, the status (*verified*, *incomplete actuals* or
*an engine check failed*), the input fingerprint and the amounts' unit (your reporting currency and scale).

## 4. Controls

- Group screens need a group-wide FP&A scope; a budget owner sees only their own entities.
- Each decision and the approval get the independent AI post-gate review; an advisory finding is accepted (or the gate
  sent back) by the Head of FP&A with a reason.
- On the CFO's approval the version is **published** and **pinned**: its exact input is kept with its fingerprint, so
  later actuals, settings or drivers never change it (they change the next working version).

## 5. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| The other workspaces (WS1–WS4, WS6–WS9) are not yet offered by the project wizard | only WS5 starts from + New workspace among them | M8 |
| The reforecast threshold (±5% EBITDA) is a fixed proposal, not yet a setting | you cannot change it in Admin | owner decision, then a setting |

## 6. Release notes

### M7 B-05 — WS5 says whether the forecast shown is the certified outlook · 27 November 2026 · *in review*

- Under the version line: *EBITDA, horizon: Certified* when the forward EBITDA shown is the released outlook's
  certified figure (same input version), with who released it; *Not approved* for a working version; *Not current*,
  *Certification pending* or *Conflict* otherwise. Corvane: Latest Estimate November 2026 (2), 18,717.6 USD m,
  Certified. Details: `COMPANY_BRAIN.md`.

### M6 FF-FF-11 — WS5 on Corvane, with a Predictive driver · 25 November 2026 · *in review*
- **Corvane:** the workspace now runs on Corvane. Its revenue driver can take the official Predictive forecast: on the
  November Latest Estimate the Group revenue forecast (run 39) sets each entity's revenue by month, and the plan's
  revenue equals the forecast.

### M6 FF-FF-10 — Released versions in Company Brain · 25 November 2026 · *released*
- A version the CFO releases here becomes certified Company Brain facts (statements by entity and month).

### M6 FF-FF-09 — The forecast workspace · 25 November 2026 · *released*
- **New:** Forecast / Latest Estimate can be started from + New workspace; each of its six steps shows the forecast
  figures it needs; the CFO's approval publishes and pins the version.
- **Switched on:** Budgeting & FP&A for Qarnet and Cedarline (their intercompany position declared "none": only the
  cash pool, which the plan eliminates — to be confirmed by each controller); the module's workspace templates installed.
- **Demonstrated on Qarnet:** "Latest Estimate · November 2026" walked through by the analyst, the controller, the
  Head of FP&A and the CFO; version `plan-00007` published and pinned.
