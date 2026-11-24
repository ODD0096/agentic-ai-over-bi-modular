# Widget parity report — legacy FP&A tiles vs widget adapters (Step 02 S2-C, WL-T09/T10, §13.2)

Run: 13 Nov 2026 (evidence `generated_at` 2026-11-12T20:40Z), branch `feat/pp-widgets`, on the stack's real warehouses
`qarnet_energy_group` and `cedarline_group` (read-only, through the FP&A binding) with the two organisations' `fpa_*`
plan rows copied by SELECT from the live `platform_store` into a throw-away database (the legacy variance view writes
its cases on read, so it never runs against the live store). Actuals cutoff of both: **2026-10**.

Command (exit 0):

```bash
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432 WIDGET_PARITY_OUT=docs/widgets/evidence \
  ~/tools/auto-ontology/.venv/bin/python -m pytest auto_ontology/server/widgets/tests/test_parity.py -q
# 6 passed
```

Evidence: [`evidence/parity_<tenant>_<reader>.json`](evidence/) (per alias: status of both sides, rows compared,
numeric differences, presentation differences, metric versions, cutoff).

## Method

For every legacy tile mapped MAPPED or MAPPED_SPLIT ([mapping](LEGACY_FP_AND_A_WIDGET_MAPPING.md): 13 tiles + 17 KPI
rows = **30 aliases**), the legacy tile is computed the way the old dashboard did (`fpa/tiles.tiles`, same reader, same
period and filters) and the canonical widget through the registry (`execute.evaluate`, published revision 1, the alias'
default configuration). **Equal** = same row count and, row by row, identical values in every field the legacy tile
had (exact equality; both sides are the same engine's figures rounded to the cent — the adapter only adds
`value_class`), or the same "nothing to show" outcome (legacy empty ↔ widget NOT_READY / EMPTY / ACCESS_DENIED).
Text-only fields (`sub`, `label` of a KPI) are compared separately as *presentation differences* and do not fail parity.

Readers: **head** = Head of FP&A with group scope (`fpa_scope all`); **bu** = Head of FP&A role limited to the first
business unit (`fpa_scope bu`).

## Results

| Tenant | Reader | Compared | Equal | With figures | Without figures (status, reason) |
|---|---|---|---|---|---|
| Qarnet Energy Group | head | 30 | **30** | 29 | `actuals-variance:open_cases` EMPTY (no open variance case) |
| Qarnet Energy Group | bu | 30 | **30** | 21 | 6 forecast KPIs + `ebitda_path`, `cash_path` NOT_READY (group statements need group scope); `open_cases` EMPTY |
| Cedarline Group | head | 30 | **30** | 30 | — |
| Cedarline Group | bu | 30 | **30** | 22 | 6 forecast KPIs + `ebitda_path`, `cash_path` NOT_READY (group scope) |

**120 of 120 comparisons equal; 102 of them with figures.** Numeric differences: **none**.

Presentation differences (values equal, label text differs between two legacy dashboards that showed the same
figure — the reason the alias key is namespaced and dedup needed proof):

- `fpa-overview:kpis:available` label "Budget still available" vs budget-control "Still available";
- `fpa-overview:kpis:revenue_fy`, `ebitda_fy` sub-line "… · independent of the period" vs planning's months only.

Deduplication groups proven equal by these runs (seven: `revenue_fy`, `ebitda_fy`, `ebitda_period`, `available`,
`revenue_path`, `ebitda_by_unit`, `available_by_unit` each shown on two legacy dashboards → one canonical configuration).

## Metric registry reconciliation (S02-R-07)

`test_kpi_reconciles_with_the_metric_registry` (passed): FIN-01 `revenue_period` and `ebitda_period` (year to date,
group reader) recomputed by the metric registry (`metrics/compiler.compile_sql`, version in force, read-only) equal the
finance-view figure within 0.01 for both organisations; `control_status.state = PASS`, the registry version is in the
result's evidence. A difference would be recorded as `METRIC_DISCREPANCY` (a discrepancy record for the Finance owner),
never hidden. Not run for narrowed scopes (said as a limitation).

## Forecasts (S02-R-04, WL-T11/T12)

`test_qarnet_has_no_official_forecast` (passed): FIN-02 `official_forecast` for Qarnet is **NOT_READY** — "No approved
forecast for this organisation: there is no official forecast run in Predictive Intelligence." No curve is drawn. The
working forecast versions of both organisations are `draft`: every forecast series and KPI is labelled **DRAFT**, never
OFFICIAL_FORECAST (12 QUALIFIED results in each head run).

## Not verified / not done

- Azirra and Sahra: their dashboards are SQL packs (state PACK_TILE_UNCHANGED); no adapter wraps them in Step 02, so no
  parity is claimed. Regression of their code paths: `auto_ontology/server/packs/tests` (see the security report).
- Parity is per reader scope and default period (`ytd`, planning `next12`); other periods (`month`, `qtd`, `year`) are
  served by the same call but were not each compared — NOT VERIFIED.
- The legacy UI is off (`FF_LEGACY_FPA_UI` unset); parity is between computations, not screenshots.
