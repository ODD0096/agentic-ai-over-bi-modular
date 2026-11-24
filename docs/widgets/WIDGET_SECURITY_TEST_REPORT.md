# Widget security and truthfulness test report (Step 02 §13.1, §12; S02-R-02, -06, -10, -11)

Run: 13 Nov 2026, branch `feat/pp-widgets`, PostgreSQL of the stack (127.0.0.1:55432) with **throw-away databases only**
(`widgets_test_<hex>`, `widgets_parity_<hex>`, dropped after the run). No row was written to the live `platform_store`,
`auto_ontology` or warehouses; the parity run reads the warehouses and copies `fpa_*` rows by SELECT.

```bash
cd ~/tools/auto-ontology-widgets
set -a; source .env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
~/tools/auto-ontology/.venv/bin/python -m pytest auto_ontology/server/widgets/tests -q
# 43 passed in 85.39s
```

The FP&A legacy dashboards are stand-ins in the unit/security tests (`tests/conftest.py`: a narrower scope sees 40 % of
each figure, so a result that crossed scopes would show); the store, triggers, registry, access checks, scope, cache,
evaluation, placements and custom-dashboard rendering are the real code on PostgreSQL. The parity tests use the real
FP&A readers on the real warehouses.

## Mandatory matrix (§13.1)

| ID | Test | Result |
|---|---|---|
| WL-T01 | `test_registry::test_T01_same_logical_id_twice_is_idempotent_or_a_conflict` — same key+content → same revision; other key → 409; same key other body → 409; shipped id → 409; one row | **PASS** |
| WL-T02 | `test_registry::test_T02_pinned_instance_keeps_its_revision_after_a_new_publication` | **PASS** |
| WL-T03 | `test_contract::test_T03_*` (2 tests) — unknown/non-allowlisted provider, module path, invalid renderer, unknown filter, unknown key (`sql`), SQL in prose, unserved view, missing `fpa:read`, config outside schema (sql, positions, injection, decade, metric expression, wrong type) | **PASS** |
| WL-T05 | `test_security::test_T05_*` — share to a member without FP&A role → 403 and not in their list, 404 by id; BU2 config to a BU1 reader → 403; non-member → 404; an allowed share is read in the recipient's own scope (40 % figure) | **PASS** |
| WL-T06 | `test_security::test_T06_*` — other organisation: instance get/result/patch/share → 404, list empty, drafted definition invisible; HTTP `GET /instances/{id}/result` from the other tenant → 404 (`test_T25_flag_off…`) | **PASS** |
| WL-T07 | `test_security::test_T07_*` — BU1 reader asking BU2 → ACCESS_DENIED without rows; save with BU2 → 403; a cached group result is never served to the BU reader (`served_from_cache` false, own figure); entitlement digests differ | **PASS** |
| WL-T08 | `test_contract::test_T08_*` + `test_security::test_T08_*` — HR data product refused by the validator for a non-HR author (revision stays draft); `position`/`salary`/`positions` configs → 422 even for an HR partner; `data.read("position")` raises; no provider source names the position entity | **PASS** |
| WL-T11 | `test_security::test_T11_*` (stand-in) and `test_parity::test_qarnet_has_no_official_forecast` (real Qarnet) — NOT_READY, no rows, no curve, no value class | **PASS** |
| WL-T12 | `test_security::test_T12_*` — official model run without a released outlook → NOT_READY "not an official forecast" with the run reference; with a published outlook → OFFICIAL_FORECAST | **PASS** |
| WL-T13 | `test_security::test_T13_*` — Actual rows for Nov–Dec 2026 with cutoff 2026-10 are removed from the actual series, finding `ACTUAL_AFTER_CUTOFF`, status QUALIFIED; also for forecast history (`test_T12`) | **PASS** |
| WL-T16 | `test_registry::test_T16_*` — agent draft stored as draft (`origin ai_draft`, `created_by_type agent`), not discoverable; agent publish → 403; unvalidated → 409; the person it was drafted for → 403 (four eyes); another administrator after validation → published | **PASS** |
| WL-T21 | `test_contract::test_T21_*` — every `kpis` tile on the five legacy dashboards split to FIN-01 (or PEER-01) rows; no `kpis` logical id; resolution deterministic | **PASS** |
| WL-T22 | `test_security::test_T22_T27_*` — moving a placement changes the layout and version only: zero provider calls, same result hash; stale version → 409 | **PASS** |
| WL-T25 | `test_security::test_T25_*` (2 tests) — flag off: `/api/widgets/*` 404, widget tile says "switched off", an organisation without curated dashboards keeps the old 404; flag on: library lists the six published widgets; `tenant_id` in a body → 422 | **PASS** |
| WL-T28 | `test_security::test_T28_*` — a missing KPI row, a missing scenario and definition-only widgets → NOT_READY with a reason, never 0 | **PASS** |
| WL-T30 | `test_registry::test_T30_*` — duplicate click (same key) → same event; three concurrent publishers → one pointer move, the others 409; audit chain verifies | **PASS** |

Also covered: WL-T19 (retire with a pinned instance; no new placement; rollback restores — PASS), WL-T20 (shadow import —
PASS), WL-T26 (module off: no listing, no preview; a member without FP&A permission sees no title or count — PASS),
WL-T27 (one instance on two dashboards → same rows and result hash — PASS), WL-T09/T10 (parity — see
[WIDGET_PARITY_REPORT.md](WIDGET_PARITY_REPORT.md)), typed provider error (PASS), revision/audit immutability triggers
(PASS), placement only on your own dashboard (PASS), scope options are the reader's own (PASS).

## Not run in Step 02

| ID | Why |
|---|---|
| WL-T04 | personal instance reload in the browser — API covered by instance tests; E2E not run (no dev server in this step) |
| WL-T14 | metric revised while a widget is pinned — needs an approved metric v2 in a throw-away metric store; NOT DONE |
| WL-T15 | dataset change after cache — the key includes cutoff/plan/metric versions (unit-tested via `cache_key`), no data-event test; NOT DONE |
| WL-T17 | evidence link outside permission — evidence refs carry table names and metric ids only (no content); no dedicated test; NOT DONE |
| WL-T18 | Task Cockpit embedding — host `task_evidence` is contract only (Steps 04–07); NOT DONE |
| WL-T23/T24 | responsive and keyboard checks in a browser — for the integrator's Playwright run; NOT VERIFIED |
| WL-T29 | performance budget — implemented (time budget → typed ERROR); observed in a cold parity run on 13 Nov (a planning KPI hit the then 20 s budget and returned a typed ERROR, no runaway), after which planning-dependent templates got 30 s and FP&A reads became single-flight; no dedicated test — NOT DONE |

## Regression of existing suites

See the final report of the step (counts per suite). `modules/budgeting_fpa/tests/test_fpa_dashboards.py` has 11 tests
that fail **at the base commit `9ad524af` already** (they expect the legacy FP&A dashboards in the catalog, which
`FF_LEGACY_FPA_UI` switched off); with `FF_LEGACY_FPA_UI=1` all 14 pass on this branch (verified).
