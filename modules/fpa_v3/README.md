# Budgeting & FP&A V3 (`fpa_v3`)

Planning and performance dashboards computed from an organisation's canonical finance layer — the NEG-DEMO model of
`data_demo/nerava` (see its `docs/DATA_DICTIONARY.md` and `docs/FINANCIAL_LOGIC.md`). The dashboards are provider
dashboards of the platform's dashboard engine (`provider: fpa_v3` → `auto_ontology/server/fpa_v3/tiles.py`, SQL in
`auto_ontology/server/fpa_v3/data.py`), drawn by the shared page (`frontend/components/packs/PackDashboard.tsx`) in the
ECL Narrator layout: toggle bar with "All dashboards" first, title with the organisation, window and version badges,
filters on the right, one KPI row, cards three across with ✦ Analyse and the centred glass pop-up.

- **Binding**: `data/bindings/<tenant>.yaml` names an organisation whose database holds the canonical tables
  (`data/contract.yaml`). Nerava Energy Group (`nerava_energy_group`) is bound. An organisation that switches the
  module on without a binding sees the dashboard with every tile saying it has no data binding (no figures).
- **Agents**: none of its own. ✦ Analyse uses the platform's registered tile analyst (`tile_analyst`), as every
  dashboard does. The executive brief card is computed, not written by a model.
- **Dashboards**: D1 Executive Overview (`executive-overview`). D2–D5 are not built.

## D1 Executive Overview

**Filters**: month (closed months of the latest year; default the last closed month), entity (default the group),
segment, version (default official; "Working versions" switches the budget and the latest estimate to working
versions where they exist). Period control: Month or Year to date (the window of the cards). Currency USD
(reporting currency). All figures are the sum of the entities in scope **before intercompany eliminations**, for
actuals and plans alike; amounts in USD, income sign (management contribution = −signed USD amount).

**Versions** (from `reg_dataset_version`, `fact_period_status`, `reg_close_version`): actuals = GL lines of closed
months (badge: the month's close version and whether its checksum still matches). Budget = the approved, locked budget
of the fiscal year (BUD-2026). Latest estimate (LE) = the latest locked LE whose cutover is on or before the month
(Oct 2026 → LE3-2026, cutover 2026-08); with "Working versions", the working LE (LE4-2026-WRK). Price deck badge =
the LE's deck (`dim_price_deck`).

### KPI row

| KPI | Formula |
|---|---|
| FY approved budget (revenue) | −Σ `fact_plan.amount_usd`, budget version, REV_* lines, 12 months. Revenue is the measure (the mock-up's figure is revenue-like); EBITDA is the measure of every comparison below. |
| EBITDA, year to date | −Σ GL USD on EBITDA lines, Jan..month; vs budget of the same months (gap = actual ÷ budget − 1). |
| EBITDA variance, year to date | actual − budget, same months. |
| EBITDA latest estimate, FY | actual EBITDA Jan..month + LE EBITDA of the months after the month; vs FY budget EBITDA. No LE with a cutover by then → labelled empty. |
| Operating cash flow, year to date | Catalogued OCF metric (`sql/metrics/ocf.sql`): EBITDA + movement of operating working-capital accounts 110100, 110200, 130100, 200100, 200200, 200300, 200400 (opening balances excluded). Note: in the demo data trade payables (200100) rise by ~USD 2.8 bn over Jan–Oct 2026, which drives OCF above EBITDA; shown as the metric defines it. |
| Capex vs AFE budget, year to date | Σ `fact_afe_actual` of capital (not expensed) AFEs, Jan..month, vs Σ `fact_afe_phasing.current_usd` of the same months. |
| Critical risks | unfavourable entity-level materiality breaches of the month + open JV disputes raised by month end + unplanned field outages overlapping the month + in-progress AFEs whose EAC (latest version dated by month end) exceeds the approved AFE (baseline + change orders approved by then) by at least the entity materiality amount (`ref_materiality` MAT-ENT, USD 2m). |
| Decisions awaiting me | labelled empty slot: there is no decision workflow in V3 yet. |

### Cards

1. **Revenue and EBITDA: actual, budget and LE** — by month of the fiscal year: actuals to the month, budget all
   months, LE for the months after the month.
2. **Segment performance** (table) — per segment in scope over the window: EBITDA actual, budget, variance, variance %,
   OCF (catalogued metric), capex (capital AFE actuals) and capex as a share of AFE phasing, and a status.
   **RAG policy**: *Off track* when EBITDA is below budget by more than the segment materiality (`ref_materiality`
   MAT-SEG: more than USD 10m **and** more than 3 % of budget); *Watch* when below budget within materiality; *On
   track* at or above budget.
3. **EBITDA: from budget to actual** (waterfall) — the driver decomposition of FINANCIAL_LOGIC.md §11, computed month by
   month over the window (revenue grouped by month, field profit centre and product; budget FX = the budget deck's
   planning rates for the year). Price + volume/downtime + lifting/intervention + FX + other = actual − budget; a
   residual of USD 1 or more would be shown as "Unexplained", never hidden. Upstream / Oct 2026: 468 → +26, −44, −11,
   −3, −5 → 431 (USD m), the fixture FX-A-OCT2026-UPSTREAM-EBITDA.
4. **Top EBITDA variance drivers** — actual − budget per management line over the window, ranked by size (top 8).
5. **Risks and opportunities with value at stake** (table), each with its record id and how it is valued:
   unplanned outages (deferred gross bbl × WI × the field's budget oil price of that month), unfavourable materiality
   breaches (|variance|), AFE overruns (EAC − approved), open JV disputes (disputed amount), and the 2027 price-deck
   cases (Brent low/high minus base × the working 2027 plan's oil volume, per `ref_scenario_sensitivity`; Brent only,
   OSP/FX deck differences not included).
6. **Finance cycle status** (table) — actuals locked (period status, close version and its checksum check, accepted
   by), variances explained (owner comments vs template drafts; acceptance is not recorded in the data), forecast (the
   LE in use), next year's budget submissions by status, management pack (not recorded). A step without a record
   says "Not recorded"; no date is invented.
7. **Oil & gas performance** (table) — net production boe/d vs the budget's production plan (plan net boe = plan net
   oil + plan gross gas × WI × gas boe factor), refining gross margin USD/bbl (product revenue − crude and product
   cost, over crude intake; no budget intake exists, so no plan figure), capex vs AFE phasing, Brent break-even
   (labelled gap: only the scenario script computes it; nothing is stored).
8. **What changed since last month** (table) — revenue, EBITDA, EBITDA variance vs budget, OCF, capex: this month,
   the month before, the change. Labelled "Draft · computed, not an AI text · not accepted".

### Labelled gaps

Decisions awaiting me (no workflow); Brent break-even (not stored); variance acceptance and the management pack (not
recorded); refining margin plan (no budget intake); intercompany eliminations (figures are before eliminations); AFE
status is the AFE's current status (the register keeps no status history); no per-person data scope in V3 yet (every
member of the organisation sees the group).
