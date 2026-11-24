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
| The FP&A overview shows group plan figures to a reader of one business unit | a Retail-only budget owner sees group revenue and EBITDA | M5 (TS-P0-01) |
| A missing opening balance line is read as 0 | the opening balance sheet can look balanced while receivables and payables are missing | M5 (TS-P0-02) |
| The plan never applies intercompany elimination rules | group revenue is overstated by intercompany sales (cash-pool balances are eliminated) | M5 (TS-P0-03) |
| A released outlook is recalculated from current settings and actuals | after a tax-rate change or a new closed month the "released" figures change | M5 (TS-P0-04) |
| Entity amounts are added without translating their currency | a EUR entity is added as if it were USD | M6 (TS-P1-01) |
| An elimination larger than the counterparty's balance is accepted | group payables can be understated | to be scheduled (FF-V-00-N1, found in M0) |

## 8. Release notes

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
