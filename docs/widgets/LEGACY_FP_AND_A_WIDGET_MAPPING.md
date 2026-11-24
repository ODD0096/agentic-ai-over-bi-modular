# Legacy Budgeting & FP&A tiles → canonical widgets (Step 02 S2-A)

**Generated** by `python -m auto_ontology.server.widgets.migration` from the code (`fpa/tiles.py` TILES and the
KPI rows parsed from its BUILD functions; the SQL pack tiles of `packs/content/` and `modules/*/dashboards/`).
Do not edit by hand. Evidence: [`legacy_alias_map.json`](evidence/legacy_alias_map.json).

Key: `module:provider:legacy_dashboard:tile[:kpi row]` (tile ids repeat across dashboards, so the key is
namespaced; S02-R-03). A composite `kpis` tile is split into one FIN-01 instance per KPI row.

Counts: MAPPED 12, MAPPED_CORRECTED 1, MAPPED_SPLIT 17, PACK_TILE_UNCHANGED 148, RESERVED 11

## Legacy FP&A provider tiles

| Alias key | Legacy tile | Type | → Widget | Default config | State |
|---|---|---|---|---|---|
| `budgeting_fpa:fpa:fpa-overview:kpis:revenue_fy` | Headline figures · revenue_fy | kpis | FIN-01 | kpi=revenue_fy, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:fpa-overview:kpis:ebitda_fy` | Headline figures · ebitda_fy | kpis | FIN-01 | kpi=ebitda_fy, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:fpa-overview:kpis:ebitda_period` | Headline figures · ebitda_period | kpis | FIN-01 | kpi=ebitda_period, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:fpa-overview:kpis:available` | Headline figures · available | kpis | FIN-01 | kpi=available, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:fpa-overview:revenue_path` | Revenue: actual, forecast and budget | line | FIN-02 | view=revenue_path, period=ytd | MAPPED |
| `budgeting_fpa:fpa:fpa-overview:ebitda_by_unit` | EBITDA by business unit | columns | FIN-04 | view=ebitda_by_unit, period=ytd | MAPPED |
| `budgeting_fpa:fpa:fpa-overview:budget_use` | Where the budget stands | donut | CTRL-01 | — | RESERVED |
| `budgeting_fpa:fpa:fpa-overview:available_by_unit` | Budget still available by business unit | bars | FIN-04 | view=available_by_unit, period=ytd | MAPPED |
| `budgeting_fpa:fpa:planning:kpis:revenue_fy` | Headline figures · revenue_fy | kpis | FIN-01 | kpi=revenue_fy, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:planning:kpis:ebitda_fy` | Headline figures · ebitda_fy | kpis | FIN-01 | kpi=ebitda_fy, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:planning:kpis:ebitda_margin` | Headline figures · ebitda_margin | kpis | FIN-01 | kpi=ebitda_margin, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:planning:kpis:min_cash` | Headline figures · min_cash | kpis | FIN-01 | kpi=min_cash, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:planning:kpis:target_gap` | Headline figures · target_gap | kpis | FIN-01 | kpi=target_gap, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:planning:revenue_path` | Revenue: actual, forecast and budget | line | FIN-02 | view=revenue_path | MAPPED |
| `budgeting_fpa:fpa:planning:ebitda_path` | EBITDA: actual and forecast | line | FIN-02 | view=ebitda_path | MAPPED |
| `budgeting_fpa:fpa:planning:cash_path` | Closing cash against the minimum cash policy | line | FIN-02 | view=cash_path | MAPPED |
| `budgeting_fpa:fpa:planning:target_gaps` | Budget proposal by business unit | columns | PLAN-05 | — | RESERVED |
| `budgeting_fpa:fpa:planning:scenario_ebitda` | EBITDA over the next 12 months, each saved scenario | bars | PLAN-03 | — | MAPPED_CORRECTED |
| `budgeting_fpa:fpa:budget-control:kpis:approved` | Headline figures · approved | kpis | FIN-01 | kpi=approved, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:budget-control:kpis:committed` | Headline figures · committed | kpis | FIN-01 | kpi=committed, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:budget-control:kpis:available` | Headline figures · available | kpis | FIN-01 | kpi=available, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:budget-control:kpis:booked` | Headline figures · booked | kpis | FIN-01 | kpi=booked, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:budget-control:budget_use` | Where the budget stands | donut | CTRL-01 | — | RESERVED |
| `budgeting_fpa:fpa:budget-control:available_by_unit` | Budget still available by business unit | bars | FIN-04 | view=available_by_unit, period=ytd | MAPPED |
| `budgeting_fpa:fpa:budget-control:utilisation` | Budget used by budget code | bars | CTRL-01 | — | RESERVED |
| `budgeting_fpa:fpa:budget-control:exceptions` | Budget codes that need attention | table | CTRL-02 | — | RESERVED |
| `budgeting_fpa:fpa:actuals-variance:kpis:revenue_period` | Headline figures · revenue_period | kpis | FIN-01 | kpi=revenue_period, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:actuals-variance:kpis:ebitda_period` | Headline figures · ebitda_period | kpis | FIN-01 | kpi=ebitda_period, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:actuals-variance:kpis:open_cases` | Headline figures · open_cases | kpis | FIN-01 | kpi=open_cases, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:actuals-variance:kpis:reconciled` | Headline figures · reconciled | kpis | FIN-01 | kpi=reconciled, period=ytd | MAPPED_SPLIT |
| `budgeting_fpa:fpa:actuals-variance:revenue_months` | Revenue by month: actual, budget and last year | line | FIN-02 | view=revenue_months, period=ytd | MAPPED |
| `budgeting_fpa:fpa:actuals-variance:ebitda_months` | EBITDA by month: actual and budget | line | FIN-02 | view=ebitda_months, period=ytd | MAPPED |
| `budgeting_fpa:fpa:actuals-variance:ebitda_bridge` | EBITDA: from budget to actual | waterfall | FIN-03 | view=ebitda_bridge, period=ytd | MAPPED |
| `budgeting_fpa:fpa:actuals-variance:ebitda_by_unit` | EBITDA by business unit | columns | FIN-04 | view=ebitda_by_unit, period=ytd | MAPPED |
| `budgeting_fpa:fpa:actuals-variance:open_cases` | Open material variances | table | FIN-03 | view=open_cases, period=ytd | MAPPED |
| `budgeting_fpa:fpa:peer-benchmarking:kpis:peers` | Headline figures · peers | kpis | PEER-01 | — | RESERVED |
| `budgeting_fpa:fpa:peer-benchmarking:kpis:reviewed` | Headline figures · reviewed | kpis | PEER-01 | — | RESERVED |
| `budgeting_fpa:fpa:peer-benchmarking:kpis:kpis_ok` | Headline figures · kpis_ok | kpis | PEER-01 | — | RESERVED |
| `budgeting_fpa:fpa:peer-benchmarking:kpis:peer_year` | Headline figures · peer_year | kpis | PEER-01 | — | RESERVED |
| `budgeting_fpa:fpa:peer-benchmarking:vs_median` | Our KPIs against the peer median | bars | PEER-01 | — | RESERVED |
| `budgeting_fpa:fpa:peer-benchmarking:kpi_table` | KPIs, the peer median and our rank | table | PEER-01 | — | RESERVED |

## Repeated legacy tile ids (collisions resolved by the namespaced key)

- `available_by_unit` on fpa-overview, budget-control
- `budget_use` on fpa-overview, budget-control
- `ebitda_by_unit` on fpa-overview, actuals-variance
- `kpis` on fpa-overview, planning, budget-control, actuals-variance, peer-benchmarking
- `revenue_path` on fpa-overview, planning

## Deduplicated to one canonical configuration (equivalence proven by the parity tests)

- FIN-01 {"kpi": "revenue_fy"} ← `budgeting_fpa:fpa:fpa-overview:kpis:revenue_fy`, `budgeting_fpa:fpa:planning:kpis:revenue_fy`
- FIN-01 {"kpi": "ebitda_fy"} ← `budgeting_fpa:fpa:fpa-overview:kpis:ebitda_fy`, `budgeting_fpa:fpa:planning:kpis:ebitda_fy`
- FIN-01 {"kpi": "ebitda_period"} ← `budgeting_fpa:fpa:fpa-overview:kpis:ebitda_period`, `budgeting_fpa:fpa:actuals-variance:kpis:ebitda_period`
- FIN-01 {"kpi": "available"} ← `budgeting_fpa:fpa:fpa-overview:kpis:available`, `budgeting_fpa:fpa:budget-control:kpis:available`
- FIN-02 {"view": "revenue_path"} ← `budgeting_fpa:fpa:fpa-overview:revenue_path`, `budgeting_fpa:fpa:planning:revenue_path`
- FIN-04 {"view": "ebitda_by_unit"} ← `budgeting_fpa:fpa:fpa-overview:ebitda_by_unit`, `budgeting_fpa:fpa:actuals-variance:ebitda_by_unit`
- FIN-04 {"view": "available_by_unit"} ← `budgeting_fpa:fpa:fpa-overview:available_by_unit`, `budgeting_fpa:fpa:budget-control:available_by_unit`

## SQL pack tiles (kept unchanged in P0)

These tiles are SQL over each organisation's own warehouse (metric tokens compiled by the metric
registry). They are not FP&A tiles and keep rendering through `PackDashboard`; wrapping them as
registry definitions is NOT DONE in Step 02 (out of P0 scope).

| Alias key | Title | Type | State |
|---|---|---|---|
| `budgeting_fpa:sql:fpa-budget-control:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:burn` | Budget burn-down | burn_down | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:afe_register` | AFE register | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:projects` | Project cost vs progress | project_progress | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:commitments` | Commitments by budget line · PRs and POs | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:requests` | Budget change requests pending | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:pool` | Contingency pool | contingency_pool | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:moves` | Cost moves between projects | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:carryover` | Year-end carryover candidates | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:burn_monthly` | Remaining budget per code by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:doa` | Delegation of authority | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:cr_lines` | Budget change requests, lines | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:codes` | Budget codes · actual, commitments and available | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-budget-control:budget_split` | Budget by entity, region, spend type and code | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:active` | Active cycles | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:bottlenecks` | Approval bottlenecks | paired_bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:ageing` | Exception ageing | columns | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:due` | Steps due or overdue | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:commentary` | Variance commentary | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:afe_cycles` | AFE cycles | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:versions` | Plan versions | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-cycle:gantt` | Cycles over their span | cycle_timeline | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:integrations` | Integration health | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:records` | Records loaded per day | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:success` | Load success by source | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:mapping` | Mapping coverage | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:freshness` | Data freshness by source | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-data:failures` | Failed loads | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:statements` | The three statements, summary | statements | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:trend` | EBITDA by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:bridge` | Budget to forecast, FY | waterfall | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:by_entity` | EBITDA vs budget by entity | dumbbell | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:drivers` | EBITDA vs budget by P&L line | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:risks` | Risks and opportunities | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:heat` | Performance by entity | heatmap | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:heat_month` | Variance by entity and month | heatmap | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:og` | Production against plan | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:cycle` | Open processes | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:ops` | Operational KPIs | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:m_ebitda` | EBITDA by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:m_revenue` | Revenue by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:m_opex` | Opex by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:m_capex` | Capex by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:stmt_months` | The three statements · monthly breakdown | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:ops_multiples` | Operational KPIs by month | small_multiples | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_prod` | Upstream production by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_ref` | Refinery throughput by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_gas` | Gas plant throughput by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_price` | Brent against the price deck | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_crack` | 3-2-1 crack against plan | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_uptime` | Uptime by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_flaring` | Flaring by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_inventory` | Inventory by month (estimated) | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:op_afe` | AFE spend by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-executive:drivers_ai` | Driver analysis · EBITDA | driver_analysis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_hit` | Forecast accuracy · estimate against actual | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:py_month` | Forecast against last year | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:outlook` | Forecast trajectory · EBITDA | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:metrics` | Forecasts by metric | forecast_table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:explorer` | Forecast detail | metric_explorer | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:explorer_detail` | Forecast block · drivers and back-test | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:track` | Forecast track record | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:bridge` | Forecast revision bridge | waterfall_cols | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:by_metric` | Predictive outlook by metric | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:sensitivity` | Forecast sensitivity | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:price_cases` | Forecast at three Brent prices | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:drivers_ai` | Driver analysis · EBITDA | driver_analysis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:accuracy` | Model health & governance | model_health | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:accuracy_origins` | Back-test WAPE by origin · Group EBITDA | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:phasing` | Capex phasing | columns | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_split` | Forecast for the year, actual plus the open months | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_bridge` | Forecast vs budget, full year | waterfall_cols | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_month` | Forecast by month | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_entity` | Forecast by entity | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:le_region` | Forecast by region | bars | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_candidates` | Forecast candidates per metric | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_series` | Forecast detail series | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_drivers` | Forecast drivers per metric | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_driver_series` | Driver series per metric | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_backtest` | Back-test per metric | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-forecast:fd_lineage` | Forecast lineage per metric | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:tree` | Variance tree | tree | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:decomp` | Last month, budget to actual | waterfall_cols | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:drivers` | EBITDA vs budget by driver | waterfall_cols | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:trend` | EBITDA by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:anom` | Anomalies and misclassification | exceptions | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:unit` | Lifting cost per field | bullet | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:commentary` | Variance commentary | commentary | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:investigation` | Variance Investigation · Upstream EBITDA | variance_investigation | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:trend_full` | EBITDA by month · detail | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-performance:drivers_ai` | Driver analysis · EBITDA | driver_analysis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-scenarios:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-scenarios:planner` | What-if · the year by metric, segment and region | scenario_planner | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-scenarios:bridge` | What-if · Group EBITDA, next 12 months | scenario_bridge | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-scenarios:scenario` | What-if on the driver model · Group EBITDA | scenario | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:flow` | Where the revenue goes | sankey | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:peers` | Against each peer, by quarter | heatmap | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:statement` | Income statement against budget, prior year and forecast | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:by_entity` | Net income by entity | table | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:net_month` | EBITDA and net income by month | line | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:benchmarks` | Industry benchmarks, last complete quarter | boxplot | PACK_TILE_UNCHANGED |
| `budgeting_fpa:sql:fpa-statements:peer_lines` | Peer statements, by quarter | table | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:revenue_bridge` | Revenue bridge | waterfall | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:price_vs_benchmark` | Realized crude price against the benchmark | line | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:product_mix` | Revenue by product | stacked | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:counterparties` | Revenue by counterparty | bars | PACK_TILE_UNCHANGED |
| `commercial:sql:commercial:contracts` | Crude term contracts in force | table | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:kpis` | Headline figures | kpis | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:stages` | Exposure by stage | donut | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:products` | High risk products | pairbars | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:countries` | ECL by country | columns | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:sectors` | Sector distribution | radar | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:migrations` | Stage migrations | pairbars | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:exposures` | Largest stage 2/3 exposures | exposures | PACK_TILE_UNCHANGED |
| `credit_risk:sql:credit-risk:trend` | ECL trend | line | PACK_TILE_UNCHANGED |
| `executive:sql:executive:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `executive:sql:executive:margin_trend` | Revenue, operating costs and margin | line | PACK_TILE_UNCHANGED |
| `executive:sql:executive:margin_by_division` | Operating margin by division | bars | PACK_TILE_UNCHANGED |
| `executive:sql:executive:margin_bridge` | Operating margin bridge | waterfall | PACK_TILE_UNCHANGED |
| `executive:sql:executive:field_scorecard` | Field scorecard | table | PACK_TILE_UNCHANGED |
| `hse:sql:hse:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `hse:sql:hse:trir_trend` | TRIR, rolling 12 months | line | PACK_TILE_UNCHANGED |
| `hse:sql:hse:emissions` | Modelled emissions by source | stacked | PACK_TILE_UNCHANGED |
| `hse:sql:hse:flaring` | Routine and non-routine flaring | line | PACK_TILE_UNCHANGED |
| `hse:sql:hse:events_by_type` | Safety events by type | table | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:decline` | Oil production by field | line | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:uptime_heatmap` | Well uptime by field and month | heatmap | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:decliners` | Largest well declines | bars | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:downtime_pareto` | Well downtime by cause | pareto | PACK_TILE_UNCHANGED |
| `operations:sql:field-well:well_watchlist` | Lowest uptime wells | table | PACK_TILE_UNCHANGED |
| `operations:sql:gas-processing:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `operations:sql:gas-processing:capacity` | Inlet against available compressor capacity | line | PACK_TILE_UNCHANGED |
| `operations:sql:gas-processing:balance` | Plant gas balance | balance | PACK_TILE_UNCHANGED |
| `operations:sql:gas-processing:vibration` | Compressor vibration | line | PACK_TILE_UNCHANGED |
| `operations:sql:gas-processing:compressor_events` | Compressor events | events | PACK_TILE_UNCHANGED |
| `supply_chain:sql:supply-chain:kpis` |  | kpis | PACK_TILE_UNCHANGED |
| `supply_chain:sql:supply-chain:tanks` | Crude in terminal tanks | line | PACK_TILE_UNCHANGED |
| `supply_chain:sql:supply-chain:delays` | Cargo delays | bars | PACK_TILE_UNCHANGED |
| `supply_chain:sql:supply-chain:pipelines` | Pipeline balance | table | PACK_TILE_UNCHANGED |
| `supply_chain:sql:supply-chain:suppliers` | Least reliable suppliers | bars | PACK_TILE_UNCHANGED |

## Consumers and routes

Legacy routes `/dashboards/planning`, `/dashboards/budget-control`, `/dashboards/actuals-variance` and
`/dashboards/peer-benchmarking` stay as they are (the `LegacyFpaGate` retired notice while
`FF_LEGACY_FPA_UI` is off; the old screens with it on). Redirects that carry a legacy link's filters to
the canonical widget (S02-R-12) are NOT DONE in Step 02: the canonical destination of each tile is this
map; the redirect itself belongs with the new dashboard pages (Step 08). Personal dashboards that hold
FP&A tiles are mapped in shadow mode by `POST /api/widgets/migrations/legacy-import` (no change to them).
Consumer inventory of the legacy module: `docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md`.
