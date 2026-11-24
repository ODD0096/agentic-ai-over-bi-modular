# Seed runbook (NEG-DEMO, offline)

Everything runs locally with the repository's Python (`~/tools/auto-ontology/.venv/bin/python`: duckdb 1.5.5,
pyarrow 25, openpyxl, PyYAML). No Docker, Postgres, network, application, agent or UI is involved.
Runtime data is written to `data_demo/nerava/runtime/NEG-DEMO/<profile>/` (git-ignored) or `--runtime <dir>` /
`$NERAVA_RUNTIME`. Each profile root carries a `.neg-demo-tenant` marker.

## Commands

```bash
PY=~/tools/auto-ontology/.venv/bin/python
$PY -m data_demo.nerava.cli sources                                   # registry + contracts + paths
$PY -m data_demo.nerava.cli --profile demo seed --seed 20261113 --as-of 2026-11-13   # base stage of all 9 sources
$PY -m data_demo.nerava.cli --profile demo ingest --all               # raw batches + canonical build
$PY -m data_demo.nerava.cli --profile demo publish --stage incremental   # D-1 entries + late revisions
$PY -m data_demo.nerava.cli --profile demo ingest --all               # incremental batches + rebuild
$PY -m data_demo.nerava.cli --profile demo validate --report reports/validation.json
$PY -m data_demo.nerava.cli --profile demo inspect --source SRC-ERP --table bseg --limit 10
$PY -m data_demo.nerava.cli --profile demo reconcile --period 2026-10 --scope upstream
$PY -m data_demo.nerava.cli --profile demo scenario --id OCT_2026_EBITDA
$PY -m data_demo.nerava.cli --profile demo scenario --id BRENT_DECKS_2027
$PY -m data_demo.nerava.cli --profile demo metrics --period 2026-10
$PY -m data_demo.nerava.cli --profile demo inject --case duplicate_vendor_invoice   # then: inject --revert duplicate_vendor_invoice
$PY -m data_demo.nerava.cli --profile demo ingest --all --downtime SRC-JV   # simulate an unavailable source
$PY -m data_demo.nerava.cli --profile demo ingest --source SRC-MKT --full   # full re-extraction of one source
$PY -m data_demo.nerava.cli --profile demo pipeline                    # all of the above in one go (seed..validate)
$PY -m data_demo.nerava.cli --profile demo reset --tenant NEG-DEMO --confirm-demo-only
$PY -m pytest data_demo/nerava/tests -q                                # tiny profile, ~45 s
```

`seed` is resumable/idempotent: re-running with identical parameters reports "already seeded" (use `--force` to
re-publish); `seed --source SRC-HR` publishes one source only. `ingest` removes interrupted (manifest-less) batches
first and creates no batch when a source has not changed. The canonical warehouse is rebuilt from raw on every
`ingest`/`build` (atomic replace).

## Profiles and determinism

| Profile | History | Wells | AFEs | PO split | Direct-invoice split | Positions | Strategic |
|---|---|---|---|---|---|---|---|
| tiny | 2025-07 → 2026-11-12 | 10 | 40 | 1 | 1 | 3,000 | – |
| demo | 2024-01 → 2026-11-12 | 100 | 150 | 2 | 2 | 3,000 | 2028–2030 |
| load | 2024-01 → 2026-11-12 | 300 | 600 | 6 | 8 | 3,000 | 2028–2030 |

All profiles include October 2026 and fixture A. Randomness is a hash of (seed, keys), so field operations and costs are
identical across profiles; the calibration is solved per profile (values in `generator_manifest.json`). Same
parameters ⇒ same keys and control totals (`control_totals.fingerprint`, tested). Daily facts run to D-1
(2026-11-12); October 2026 is the last closed period; November is open; plans cover 2024/2025–2027 (+2028–2030 working
strategic plan in demo/load).

## Measured volumes (seed 20261113, as-of 2026-11-13)

Measured on this machine (Apple silicon, Python 3.12). "World" = in-memory generation; on-disk runs are full `pipeline`.

| Source / table | tiny | demo | load |
|---|---|---|---|
| ERP bkpf / bseg | 6,916 / 15,892 | 21,487 / 48,953 | 56,188 / 122,210 |
| ERP tb_balances / plan_lines | 4,507 / 20,969 | 9,663 / 35,324 | 9,853 / 44,698 |
| PROC purchase_orders / goods_receipts / vendor_invoices | 191 / 648 / 1,302 | 895 / 3,869 / 6,322 | 3,561 / 18,057 / 26,677 |
| CAPEX afes / eac_versions / carryover cand. / alloc. | 40 / 265 / 14 / 4 | 149 / 1,103 / 35 / 7 | 589 / 4,338 / 155 / 18 |
| COMM liftings / sales_invoices / stock_daily | 314 / 1,082 / 5,500 | 698 / 2,330 / 11,517 | 698 / 2,330 / 11,517 |
| PROD field days / well days / meter readings / well downtime | 2,500 / 5,000 / 5,000 / 195 | 5,235 / 104,700 / 104,700 / 4,049 | 5,235 / 314,100 / 314,100 / 12,267 |
| HR drops (incl. revised) / positions / payroll rows | 17 / 3,000 / 850 | 35 / 3,000 / 1,750 | 35 / 3,000 / 1,750 |
| JV packages / JIB lines | 32 / 193 | 68 / 393 | 68 / 393 |
| MKT trading days / FX points / decks (generated) | 771 / 3,855 / 11 | 771 / 3,855 / 12 | 771 / 3,855 / 12 |
| DOC documents | 110 | 276 | 716 |
| World build (s) / peak RSS (MB) | 0.8 / 176 | 1.7 / 374 | 3.4 / 755 |
| Full pipeline wall time (s) | ~8 | 15.3–15.6 | not run on disk |
| On-disk footprint | ~53 MB | ~87 MB | not run on disk |

Demo pipeline breakdown: world 1.6 s, seed base 4.7 s, ingest base 3.9 s, publish incremental 1.3 s, ingest
incremental 0.3 s, canonical 2.4 s, validate 0.9 s; peak RSS 1.19 GB. Market series are generated from 2023-12 for
every profile; snapshot files are published from the month before the history start.

## Reset guard

`reset` deletes only `<runtime>/NEG-DEMO/<profile>` and only if `--tenant NEG-DEMO` and `--confirm-demo-only` are
given and the directory carries a matching `.neg-demo-tenant` marker; anything else is refused (tested).
`seed` refuses to adopt a non-empty directory without the marker.

## Known gaps (honest list)

- **Host disk**: during this build the machine had only ~120–280 MB free. Tiny (tests) and one demo `pipeline` run
  completed on disk; the six DQ injections were verified on tiny (tests) and five of them on demo — the sixth
  (stale_commodity_deck) stopped with DuckDB "No space left on device"; **the load profile was measured in memory only**
  (row counts, world-build time, RSS) — its on-disk ingest/canonical/validate time is not measured.
- Royalty/PSA entitlement mechanics are not modelled (entitlement = WI share). Statutory IFRS, tax and real GL
  posting are out of scope. Inventory is tracked in volume only (no inventory valuation or unrealised-profit elimination).
- Forecast (LE) rows are synthetic perturbations of plan/actuals, not a forecasting model. Variance commentary is
  template text. Scenario cash tax is a flat 12% of EBITDA.
- `load` keeps 3,000 positions (payroll scale is fixed) and scales transactions instead (wells, AFEs, POs, invoices).
- The functional reference ("Northstar FP&A" V3 transcription) was not available as a file; requirements come from
  the written brief.
