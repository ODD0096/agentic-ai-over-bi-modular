# The metric registry (spec 1.2)

A metric is defined **once**, versioned and approved, and every surface reads that one definition: the dashboard
cards, the chat's "what is X" answers, the verification gate and (spec 1.1) the chat's vocabulary. Closes D2, D9 and
D10 of the [11 Nov 2026 review](../review/2026-11-11-product-review.md).

## Where a definition lives

| What | Where |
|---|---|
| Version 1 of every metric (shipped) | `modules/<module>/metrics.yaml`, over the module's data contract |
| How an organisation's tables feed the contract | `modules/<module>/data/bindings/<tenant>.yaml` (unchanged) |
| Later versions (proposed, approved, retired) | Postgres tables `metric`, `metric_version` (Alembic `5d2f8a1c7e40`) |
| The code | `auto_ontology/server/metrics/` |

A definition is written against the **contract**, never against an organisation's tables, so every organisation that
binds the module gets the same metric (product rule 3). Example (`modules/executive/metrics.yaml`):

```yaml
revenue:
  name: Revenue
  synonyms: [sales, turnover, …, الإيرادات]
  entity: revenue_allocation_monthly
  expression: sum(allocated_revenue_usd)
  time_column: revenue_month
  time_basis: flow            # flow: rows dated in the period; snapshot: the last date on or before its end
  period_dates: month_start   # how one row's date stands for its period
  unit: currency
  currency: USD
  dimensions:
    division: {column: division_id, via: {entity: field, key: field_id}}
  decided: Product owner decision, 9 Nov 2026 …
  shown_on: [executive/kpis/Revenue]
```

The expression grammar is small on purpose: the entity's own columns, numbers, arithmetic, `sum`, `count`, `avg`,
`min`, `max` (with `FILTER (WHERE …)`), `nullif`, `coalesce`, `abs`, `round`; a `where` condition on the same columns;
or a `formula` of other registered metrics (`revenue - operating_cost`). No subquery, no other table, no other
function (`definition.py`). A shipped definition may be `status: draft` (LTIF): it is vocabulary, never a figure, until
an administrator approves it.

## Versions and approval

* Admin → Data → **Metrics** lists every metric with its definition in force, its version, its owner (from the
  organisation's own glossary when it names one) and the conflicts below.
* An organisation administrator proposes a change with a reason: it is stored as a **draft** and used nowhere.
* An administrator approves or turns it down. The approval mode is the organisation's forecast approval setting
  (Admin → Predictions): *administrator* — one administrator may decide alone; *separated* — someone other than the
  person who proposed it (four eyes). Enforced in `store.decide`, not in the screen.
* On approval the new version is in force from that moment; the version it replaces becomes `retired` and stays
  readable with a field-by-field diff. Nothing is deleted or rewritten. The first proposal writes the shipped
  version 1 into the history, so the history starts at what the organisation actually used.
* Without the tables (not migrated) or the database, the shipped definitions are in force and the screen says so.

## What reads the registry

* **Dashboard cards**: a tile's SQL may read `{{metric:<id>}}` (this period) and `{{metric_prev:<id>}}` (the previous
  period). The engine replaces them with the definition in force, with the dashboard's filters for the dimensions the
  metric has (`packs/dashboards.py::_with_metrics`). Switched in this spec: the KPI strips of Executive (production,
  revenue, operating costs, operating margin, margin rate, TRIR), Field & well (oil, gas), Supply chain (crude in
  tanks), HSE (TRIR, recordable injuries, worked hours) and Credit risk (ECL, coverage, stage 2 and 3 shares,
  outstanding). Pipeline loss and unplanned downtime stay hand-written: their division filter needs a two-step join
  the registry cannot express yet.
* **Glossary**: `pack_meta` replaces the glossary row of every registered metric with the registry's definition, so
  tile pop-ups, analyses and the chat read one definition.
* **Chat**: "what is revenue" answers from the registry, naming the warehouse table it reads.
* **Verification gate**: `harness/measures.load` generates its measure definitions from the metrics in force that are
  a plain `sum(<column>)` or `count(*)` of one entity (`metrics/measures.py`). `harness/measures/<tenant>.json` is the
  same output for the shipped definitions (`python -m auto_ontology.server.metrics.measures`); a test fails when it is
  stale.

## The compiler

`compiler.compile_sql(org, metric, start=, end=, dimensions=[…], filters={…})` returns one read-only statement:
`WITH <the binding's CTEs> SELECT [dimensions,] value FROM <entity> …`. Filter values are quoted, dimensions are
checked against the metric, a draft or unknown metric is refused. `compiler.period_bounds` reads `2026-10`, `2026-Q3`,
`2026` and `a..b`.

## Conflicts

`conflicts.find(org)` compares the registry with every other source and reports, never resolves:

| Kind | Example found on 12 Nov 2026 |
|---|---|
| `glossary` | Energy **revenue**: the glossary (`demo_meta.metric_definition`, certified, owner Hala Nasser) says `SUM(erp_finance.commercial_invoice.amount_usd)`; the registry uses the monthly allocation (owner decision of 9 Nov 2026). Waiting on the owner: see `docs/review/PHASE-1A-STATUS.md`. |
| `tile_tag` | The Commercial card "Gas revenue" is tagged `revenue` but sums sales-gas invoices; "Margin rate" and "Recordable injuries" carry a neighbouring metric's tag; "Unplanned shut-in days" is tagged `unplanned_downtime` but counts well-days. |
| `missing_card`, `measure_file`, `module_definitions`, `invalid_definition` | none today |

## Tests

`auto_ontology/server/metrics/tests/`: definitions and the compiler; the measure file is generated output; conflicts;
versions in a throw-away database (draft unused, approval puts it in force, the old version stays, separated mode
refuses the proposer, the gate follows the approved version); against the live warehouses, every registered metric's
compiled SQL equals the card that shows it, per organisation, unfiltered and with a filter; the chat's definition of
revenue names the dashboard's table.
