> Since 20 Nov 2026 the FP&A cockpit is the **cockpit part** of Budgeting & FP&A (one module, one engine): its
> dashboards are `modules/budgeting_fpa/dashboards/fpa-*.yaml` (`part: cockpit`), its contract
> `data/contract.cockpit.yaml`, Corvane's binding `data/bindings/corvane_energy_group.yaml` (`parts: [cockpit]`), its
> engine `auto_ontology/server/fpa/cockpit/` and its agent `budgeting_fpa.scenario_agent`. Paths below that still say
> `modules/fpa_cockpit/` mean those.

# FP&A cockpit

Eight finance dashboards for an integrated group, on one warehouse, one data contract and one forecast engine. Built
for the fictional Corvane Energy Group from the owner's reference screens and technical documentation (17 Nov 2026;
screen inventory in `docs/v3-corvane/SCREENS.md`).

| Dashboard | Reads (contract entities) |
|---|---|
| Executive Overview | gl_line, plan_line, plan_version, capex_monthly, production_monthly, asset, change_request, process_task |
| Peer Comparison | gl_line, gl_account, below_ebitda (the income statement to net income, and the Sankey of where the revenue goes) |
| Performance & Variance | gl_line, plan_line, variance_commentary, flagged_posting, production_monthly |
| Forecast & Outlook | plan_line, gl_line, approved_forecast, model_candidate, backtest_origin, driver_sensitivity, price_case, capex_monthly |
| Scenario Planning | market_price; the planner (`/api/fpa-cockpit/planner`): stated driver formulas on finance's latest estimate or budget, with a **model check** beside them — the Group EBITDA driver model run with the same driver moves over the months both cover (the approved, deployed model of Predictive Studio when there is one, else the demo model, labelled not approved; `scenario.model_check`). Never stored as a version |
| Budget Control | budget_code, gl_line (controllable accounts), afe, afe_cost_monthly, commitment_document, change_request, contingency_pool, cost_move |
| Cycle & Process Control | process_task, change_request, variance_commentary, plan_version, afe |
| Data & Configuration | data_load, mapping_rule, change_request, doa_rule, flagged_posting |

Below EBITDA (owner, 19 Nov 2026): `erp_fin.below_ebitda` holds each entity's monthly depreciation and amortisation,
finance costs and income tax, generated with the warehouse (no random draws; EBITDA untouched). It is kept per entity,
so under a region filter Peer Comparison stops at EBITDA and says so. The Sankey tile type (`sankey`, rows source,
target, value, kind) is drawn by `Sankey` in `frontend/components/packs/charts.tsx`.

Forecast data (owner, 20 Nov 2026):
- every monthly estimate of the year is a plan version (LE-01..LE-10): the closed months' actuals and, for the open
  months, the budget moved towards what LE-09 knew; Forecast & Outlook draws them as the forecast track record;
- the years before the ERP carry named events (LEGACY_EVENTS in the generator: the 2022 price spike, the 2023 dip, an
  August 2023 outage, a November 2023 turnaround), so the engine is trained on a history that moved;
- thirteen forecasts instead of eight: Group net income, Capital expenditure, Free cash flow, Refinery throughput and
  Gas plant throughput were added as rows of `forecast_series` (no engine code changed). After a generator change run
  the engine again: `python -m auto_ontology.server.fpa.cockpit.forecasting --tenant corvane_energy_group`.
- the October variance commentary adds up, per entity and P&L line, to the month's variance (the last driver of each
  line takes what the named drivers leave); each driver carries its `pl_line`.

Rules kept:
- Every figure is a row or a derivation stated on the tile (`how`).
- What the data cannot fill says "Not connected yet": the reforecast trigger and the full-year P10–P90 range.
- The AI acceptance rate (Data & Configuration) is read from the flagged postings a person settled: `resolution`
  Suggestion accepted or Overridden, with `resolved_by` and, for an override, `resolution_reason` (review, 19 Nov 2026).
- Forecasts are filtered out under a region filter, because the engine forecasts the group and the entities, not regions.

Setup for Corvane:
1. `dev_tools/gen_corvane_fpa.py --reset --split [--loads-until YYYY-MM-DD]` builds the warehouse and its source
   databases. The closed months stay anchored to October; the daily source loads run up to `--loads-until` (default
   today) and open process steps are planned from that day, so rerun it on the morning of a demo.
2. `scripts/corvane_app_setup.py` creates the accounts, the organisation and the connections.
3. `python -m auto_ontology.server.fpa.cockpit.forecasting --tenant corvane_energy_group` runs the forecast engine, which fills `predictive.model_candidate`, `backtest_origin`, `driver_sensitivity` and `price_case`.

## Layout: back to PackDashboard (owner decision, 18 Nov 2026)

On 18 Nov 2026 the owner asked for the platform's own look back: the dashboards render in PackDashboard (ECL layout)
again, with the data, tiles and figures of the cockpit work kept. The cockpit look below is switched off, not deleted:
adding `layout: cockpit` to `module.yaml` brings it back.

### The cockpit (owner decision, 17 Nov 2026, switched off 18 Nov 2026)

The product owner ordered a new look for these dashboards on 17 Nov 2026: the cockpit of the reference build
(`docs/v3-corvane/reference/photo-01..18.webp`). This overrides, for this module only, the standing rule that default
dashboards use PackDashboard's ECL layout.

- `module.yaml` carries `layout: cockpit`. The API passes it on every dashboard of the module (catalog and dashboard
  responses, `auto_ontology/server/packs/dashboards.py`); `/dashboards/<id>` and `/dashboards` render
  `frontend/components/fpaCockpit/` (CockpitDashboard, CockpitAll) when it is set.
- **Deprecated, not deleted:** the generic PackDashboard / AllDashboards rendering (ECL layout) stays in the code and
  still serves every other module. Removing `layout: cockpit` here brings it back for these dashboards unchanged.
- Tiles marked `detail: true` are drawn only inside a card's pop-up (monthly LE table, LE by entity and region,
  forecast candidates, series, drivers, back-test and lineage per metric, the burn-down series per budget code, the
  change-request lines, the budget split, the cycle Gantt). The AI refresh worker does not analyse them; the pop-up
  shows the stored analysis of the card that opened it, read with `stored_only=true` (never written on open).
- Two contract entities feed the forecast detail: `metric_series` (the monthly history of each forecast metric) and
  `driver_series` (the monthly history of each driver), bound for Corvane onto `fpa_series.*`, `mkt.*`.
- Not connected yet in this data: Connected databases, Agent registry and Thresholds and drivers (Data &
  Configuration), driver lag, the prior forecast series, and the attribution of a budget overrun.
