# Financial Forecasting Engine (three-statement) — functional description

**Module:** Budgeting & FP&A · **Where you see it:** Dashboards → Forecast & Outlook and Financial Statements, Scenario
Planning, the FP&A overview, the WS5 Forecast / Latest Estimate workspace and the W02 forecast cycle · **Owner:** Head of FP&A

## 1. What it is for

The Financial Forecasting Engine answers: *what do the P&L, the balance sheet and the cash flow look like for the coming
months, does the group stay within its cash and funding limits, and what did we release as the official outlook?* It
rolls each legal entity forward month by month from its closed balance sheet and consolidates the group.

## 2. The data it uses

| Data | Notes |
|---|---|
| Closed actuals | P&L and balance sheet of the closed months, per entity |
| Opening balance sheet | each entity's balance sheet at the cutoff (last closed month); it must balance |
| Forward drivers | revenue (or volume × price), cost of sales %, other Opex, DSO / DIO / DPO days, inflation, scheduled repayments |
| Workforce plan | opening FTE, hires, exits, transfers, cost per FTE, benefits and bonus % |
| Capex plan | additions per entity and month |
| Treasury and accounting policies | minimum cash, facility limit and rate, debt rate, tax rate, depreciation rate, dividends, cash pool |
| Intercompany eliminations | balanced rules that remove intercompany revenue/cost, receivables/payables and flows from the group |
| Predictive inputs | approved model forecasts of drivers, where the forecast cycle selects them |

## 3. What it calculates

Per entity and month:
- **P&L:** revenue, cost of sales, personnel, other Opex (with inflation), depreciation, interest, tax; gross profit,
  EBITDA, EBIT, profit before tax, net profit; margins from totals, never averaged.
- **Working capital:** receivables from DSO, inventory from DIO, payables from DPO on purchases.
- **Cash flow:** collections, supplier payments, payroll, Opex, interest, tax → cash from operations; capex; repayments,
  dividends; the cash pool; facility draws and repayments to keep the cash floor; any **unfunded shortfall** is shown,
  never plugged.
- **Balance sheet** rolled forward and checked.

**Group:** the sum of the entities minus the intercompany eliminations and the cash-pool balances; subtotals and ratios
recalculated.

**Checks on every run:** the balance sheet balances, cash ties to the cash flow, FTE rolls forward, and no closed month
changed. **Headline KPIs:** revenue, EBITDA and net profit for the year, EBITDA margin, closing cash, lowest closing cash,
facility at year end, peak unfunded shortfall.

## 4. Governance — the W02 forecast cycle

Fix the historical cutoff (**G1** cutoff and data freshness) → compare baseline and candidate models (**G2** model policy)
→ calculate the scenarios (**G3** completeness and ties) → **G4 release the outlook** (Head of FP&A / CFO) → monitor
outcomes against actuals (**G5**). Every gate has a named decider and a post-gate review; nothing is released by an agent.

## 5. What you see

Monthly P&L, balance sheet and cash flow (actual months left of the cutoff, forecast months right), the forward totals,
the checks, the KPIs, scenario comparisons, and the released outlook with its status.

## 6. Agreed definitions (owner, 22 November 2026)

| Topic | Definition |
|---|---|
| Exchange rates | P&L at the month's average rate, balance sheet at the closing rate |
| Opening balances | a missing opening line is named, never read as zero |
| Released outlook | a released outlook keeps the inputs and policies it was released with; new actuals make a new working outlook |

## 7. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| An elimination larger than the counterparty's balance is accepted | group payables can be understated | to be scheduled (FF-V-00-N1, found in M0) |

## 8. Release notes

### M6 FF-FF-11 — Corvane on the engine · 25 November 2026 · *in review*
- **Corvane** now feeds the engine: its ledger postings (P&L by entity, cost centre and account), headcount, capex and
  exchange rates, and a monthly balance sheet derived from them (SYNTHETIC, like all Corvane data: receivables,
  inventory and payables from fixed days, PP&E from capex and depreciation, a term loan, equity from profit, cash as the
  balancing line). The plan runs *verified*: revenue over the next 12 months USD 34,609 m once the Predictive revenue
  forecast is applied. Corvane's existing dashboards are unchanged.
- **Limitation:** Corvane pays no dividends in this data, so Upstream's cash builds up (USD 25 bn at October 2026).

### M6 FF-FF-09 — Used by the WS5 forecast workspace · 25 November 2026 · *released*
- The WS5 workspace reads its own forecast version from this engine on each of its six screens, and the CFO's
  approval publishes and pins it; see [the WS5 document](FORECAST_WORKSPACE_WS5.md). Now running for Qarnet and Cedarline.

### M6 FF-FF-08 — The Chief of Staff reads the financial plan · 25 November 2026 · *released*
- **New:** the Chief of Staff and the Forecasting agent can read the financial plan the dashboards show — which version
  and why, its KPIs, statements or engine checks — for your own FP&A scope (one of your entities if your scope is not
  group-wide). Each answer names the version, its input fingerprint and whether the result is verified, incomplete or
  failed a check; a failed result gives no KPI figure. It reads only: saving or releasing a plan stays with people.
- Listed in Admin → Agents → Tools as "Financial plan".

### M6 FF-FF-07 — A forecast names its predictive input; the right version is shown · 25 November 2026 · *released*
- **Changed:** a draft forecast names the official Predictive run it is built on (run, model version, data as-of and
  the plan driver it feeds), or a person declares that it is built without one. The forecast cycle's model-policy check
  (G2) passes on that link for this forecast only — no longer because some official run exists.
- **Which version you see:** the released outlook of the current fiscal year (or later); otherwise the newest draft,
  with the reason shown. An older year's released outlook is no longer shown as the current forecast.

### M6 FF-FF-06 — Always the current figures, and a plain status · 25 November 2026 · *released*
- **Changed:** the plan is recalculated whenever anything it uses changes (a driver, a setting, an intercompany rule, a
  newly closed month), instead of showing the previous result for up to a minute.
- **Status on every result:** *verified*, *incomplete actuals* (a closed month without rows for an entity, named) or
  *engine check failed*. When a check fails, the overview and the forecast screen show no KPI figure, only which check
  failed.

### M6 FF-FF-05 — Currencies translated, workforce costs weighted by planned staff · 25 November 2026 · *released*
- **Currencies:** an entity's amounts in another currency than the company's reporting currency are translated before
  they are added to the group — P&L at the month's average rate, balances at the month's closing rate, from the
  exchange rates you load. A missing rate stops the plan and names the currency and month.
- **Workforce:** each department's cost per FTE now counts with the staff it is planned to have that month (hires,
  exits, transfers), so a new department that hires is no longer almost ignored in the entity's average cost.
- **Today:** Cedarline (EUR) and Qarnet (AED) keep every amount in their reporting currency: no figure changes there.

### M5 FF-FF-04 — A released outlook keeps its figures · 25 November 2026 · *released*
- **Changed:** when the Head of FP&A releases an outlook (forecast cycle, gate G4), its exact input — actuals to the
  cutoff, drivers, workforce, capex, intercompany rules and treasury policies — is kept with its fingerprint. That
  version is read from it from then on: a later closed month, a tax-rate change or a new driver value never changes
  it; they change the working version. An approved or published version released before this change is kept at its
  first read after this release (said in the record).

### M5 FF-FF-03 — The group plan is net of intercompany · 25 November 2026 · *released*
- **New:** the organisation's intercompany elimination rules (an internal sale with its cost, a receivable with its
  payable, …) are kept in Admin → Modules, each change with a reason and in the audit trail. The plan applies them, so
  group revenue, balances and cash flows are net of internal trade; an unbalanced rule is refused when saved.
- **Declared, not assumed:** a group of several entities gets no plan until it has rules, or a named person has
  certified that its entities do not trade with each other.
- **Today:** no screen changes; Cedarline and Qarnet have the module switched off and Corvane does not use this engine.
  Before switching it on for a group, its intercompany position must be declared.

### M5 FF-FF-02 — An incomplete opening balance sheet stops the plan · 25 November 2026 · *released*
- **Changed:** every balance-sheet line of every entity must be in the opening balance sheet at the cutoff. A line
  that is zero is loaded as a row of 0; a line an entity does not have can be declared not applicable for that entity
  (Admin → Modules → planning). Otherwise the plan stops and names the entity and lines, instead of reading 0 — so
  missing receivables and payables can no longer make the balance sheet look balanced.
- **Today:** Cedarline and Qarnet have complete opening balance sheets (no change); Corvane does not use this engine.

### M5 FF-FF-01 — Group figures need a group-wide scope · 25 November 2026 · *released*
- **Changed:** the plan's group figures are shown only to people whose FP&A scope covers the whole organisation.
  Someone limited to an entity, business unit or cost centre now sees, on the FP&A overview, "This shows group figures"
  instead of group revenue, EBITDA and the cash line, and keeps their own open budget submissions. Scenarios (list,
  preview, save, sensitivity, Monte Carlo, comparison) and the Chief of Staff's what-if refuse with the same reason;
  the drivers page hides the group EBITDA effect.
- **Company Brain:** accepted variance cases are served for the reader's own entities only; without an FP&A scope, none.
- **Today:** nobody's screen changes; every Corvane FP&A user has a group-wide scope.

### M0 FF-V-00 — Independent test baseline · 22 November 2026 · *released*
- Nothing changed on screen. Hand-calculated statements for a fictional two-entity group (P&L, balance sheet, cash flow,
  intercompany) now check the engine automatically; the engine's own arithmetic, balance-sheet check, eliminations and
  release audit event are correct.
- Proven with exact figures, on the real FP&A store: a Retail-only reader sees group revenue; missing opening balances
  load as 0; a released outlook changes after a settings change. Found new: an elimination larger than the balance is
  accepted. All stay open for M5/M6.
- Agreed definitions recorded (§6).

## 9. M7 Scenario-to-Target integration (product direction · 22 Nov 2026)

**No engine or release-status change is implied.** Financial outputs selected across multiple metrics in **Scenario Planning** must come from the **same frozen Three-Statement Engine run** and respect flow, stock, ratio, cutoff, consolidation, FX and scope semantics. The existing **Forecast & Outlook** dashboard continues to own released/latest-estimate outlooks; a Predictive model run and a hypothetical simulation are not released outlooks. The **Annual Target Recommendation Report** is a proposed M7 draft report that attaches evidence to the existing `pp_targets_fy` target process. It is neither a G4 forecast release nor a target G1/budget approval. Dashboard and Workspace remain distinct.

Documentation: [Cross-dashboard M7 map](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md) · [M7 Metrics Inventory](../scenario/M7_METRIC_FORECAST_INVENTORY.md) · [M7 Product Contract](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md). The open TS-P0 and other engine review findings still take precedence.
