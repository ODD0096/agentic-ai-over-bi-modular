# Executive Overview V5 — audit and visualization consolidation (18 Nov 2026)

Input: the owner's V5 redesign brief and the "Smart Visualization Consolidation" addendum, with nine screenshots of
an earlier dark build (Upstream, Field A–D, LE-08, Aug-27). Target: Corvane's **Executive Overview** in this app
(`modules/fpa_cockpit/dashboards/fpa-executive.yaml`, drawn by `frontend/components/packs/PackDashboard.tsx`), in our
design system (light glass, yellow accent, ECL Narrator layout).

## 1. What the dashboard is today

| Tile | Type | Source (Corvane warehouse) |
|---|---|---|
| KPI row: EBITDA, Revenue, Opex, EBITDA vs budget, EBITDA LE FY, Capex, Decisions waiting | kpis | `gl`, `pl` + `plan_version`, `capex_monthly`, `change_request` |
| EBITDA by month (actual, budget, LE) | line | `gl`, `pl` |
| EBITDA from budget to latest estimate, by P&L line | waterfall | `pl` |
| EBITDA vs budget by entity | bars | `gl`, `pl`, `legal_entity` |
| Variance by entity and month | heatmap | `gl`, `pl` |
| Production against plan | table | `production_monthly`, `asset` |
| Close cycle | table | `process_task` (warehouse rows, B03 finding F4) |

Every tile has ✦ Analyse, which opens the shared glass pop-up (chart, AI Insights, recommended actions, evidence).

## 2. What Corvane's data can carry (no invented figures)

| V5 element | In Corvane's data? | How |
|---|---|---|
| EBITDA budget / actual YTD / vs budget / LE FY | yes | `gl`, `pl`, `plan_version` |
| Revenue LE FY | yes | `pl` (LE version, Revenue) |
| Capex YTD vs budget | yes | `capex_monthly`; AFEs in `capex.afe`, `afe_cost_monthly` |
| Decisions waiting | yes, but scope differs | `change_request` pending; Work items for "my approvals" |
| **Operating cash flow** | **no** | no cash or balance-sheet accounts in `gl_account` (P&L only, revenue → G&A) |
| Income statement: revenue, gross profit, EBITDA | yes | `pl` lines; gross profit = revenue + cost of sales |
| **Income statement: net profit** | **no** | no D&A, interest or tax accounts |
| **Balance sheet** (cash, receivables, inventory, payables) | **no** | no balance-sheet data |
| **Cash flow statement** | **no** | — |
| Weekly executive brief | partly | Morning brief agent (per person, grounded); no weekly management brief agent yet |
| EBITDA bridge by driver (price / volume / lifting cost / FX / other) | partly | today by P&L line; price/volume split needs `market_price_monthly` × `production_monthly` (a derivation to state on its face) |
| Performance by asset (revenue, EBITDA, opex, capex, volume) | partly | volume (`production_monthly`), capex (`capex.afe` per asset); revenue/EBITDA/opex per asset only where cost centres map to assets |
| Top variance drivers | yes | P&L lines vs budget, `operating_event.lost_volume`, `variance_commentary` |
| Risks and opportunities | partly | `price_case` (Brent cases → FY EBITDA vs base: a **scenario downside**, not an expected impact), `operating_event` |
| Month-end process status | yes | `process_task` (not Work items: F4) |
| Operational KPIs: production vs plan, capex vs AFE | yes | `production_monthly`, `capex.afe` |
| Lifting cost per boe | derivable | lifting opex ÷ upstream volume (unit conversion stated on its face) |
| **Break-even Brent** | **no** | — |

The four "no" rows stay labelled empty slots unless the owner decides to add those datasets to Corvane's warehouse.

## 3. Visualization consolidation matrix

| Existing component | Purpose | Similar / overlapping | Recommendation | Target component | UX gain | Must keep |
|---|---|---|---|---|---|---|
| KPI row (7 cards) | headline figures | the KPI pop-ups | **Reuse component** | KPI strip → one **Metric Explorer** pop-up per metric | one pattern for all KPI pop-ups, metric-specific content | every KPI, unit, comparison, version label |
| EBITDA by month (line) | trend vs budget and LE | Revenue/Opex trends in pop-ups | **Combine** into Metric Explorer (Trend tab) | Metric Explorer | one trend view for every metric, vs Budget / Forecast / Prior year, Monthly / Cumulative | actuals cut-off ("Actuals through Oct-26"), dashed forecast |
| EBITDA bridge (waterfall) | reconciliation budget → LE | Top variance drivers | **Reuse logic, keep separate** | Driver bridge + driver ranking share filters and drill-downs | bridge explains reconciliation, ranking explains contribution: different questions | reconciliation check (0 difference) |
| EBITDA vs budget by entity (bars) | where the gap sits | heatmap by entity × month | **Combine** | Performance heatmap (entity or asset × metric), entity view as a tab | one dimensional view instead of two | entity totals |
| Variance by entity and month (heatmap) | when the gap arose | — | **Keep, reuse** | Performance heatmap (month tab) | clickable cells filter the pop-up | % basis, favourable = green |
| Production against plan (table) | volume vs plan | Operational KPIs strip | **Move**: headline into Operational KPIs, table into the asset pop-up | Operational KPI strip + Metric Explorer (Breakdown) | strip stays one line | per-asset units |
| Close cycle (table) | open steps | Month-end process status | **Replace** with the 4-stage status tiles | Process status (Actuals, Variance, Forecast, Pack) | blockers visible at a glance | link to Cycle & Process Control |
| (new) Three statements | IS / BS / CF summary | Metric Explorer | **Keep separate**, own workspace | Financial Statement Workspace | statements need their own table/chart layout | — (BS/CF are data gaps) |
| (new) Weekly brief | Performance / Outlook / Decisions | Morning brief | **Reuse** the brief agent pattern | Brief tile with accept flow | — | draft status, acceptance by a named person |
| (new) Risks & opportunities | exposure at stake | Scenario Planning | **Keep separate** | Risk list → pop-up with scenario, mitigation, owner | — | label scenario downside as such |
| Analyse pop-up (all tiles) | explanation | — | **One framework, metric-specific config** | Analytical workspace modal (tabs left 2/3, Key insight / Recommended action / Evidence right 1/3) | context-specific insights, no repeated generic bullets | AI Insights grounded on the tile's rows |

Kept separate on purpose: the bridge and the driver ranking (different questions), the asset heatmap (a specialised
view, not a KPI table), risks (exposure ≠ variance), process status (workflow, not a chart).

## 4. Conflicts with standing rules (owner decision needed)

1. **Layout.** V5 asks for a 12-column, one-screen grid (KPI row, 6/3/3, 4 × 3, ops strip). The hard rule in
   `CLAUDE.md` (12 Nov 2026) says every default dashboard uses the ECL Narrator layout: KPI row + 3-across cards.
   Proposal: keep PackDashboard (toggle bar, header, KPI row, ✦ Analyse, glass pop-up) and let a dashboard declare
   column spans on a 12-column grid, so the Executive Overview gets the V5 arrangement inside the same shell.
2. **Theme.** V5 describes a dark charcoal look; our design system is light frosted glass (dark is a toggle). The
   build follows our design system.
3. **Data gaps.** Operating cash flow, balance sheet, cash flow statement, net profit and break-even Brent are not in
   Corvane's data. Either they stay labelled empty slots, or the owner decides to add those datasets to Corvane's
   warehouse (a new seeded source, recorded as a decision).
