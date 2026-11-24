# Step 02 — closure matrix (branch `feat/pp-widgets`, 13 Nov 2026)

Statuses: **FIXED_TESTED** (built and covered by a test that ran and passed), **DEFERRED** (explicit gate/step),
**BLOCKED** (with evidence). Nothing deferred or untested is called fixed.

## S02-R remediation rows (master fix prompt)

| ID | Finding | Status | Evidence / gate |
|---|---|---|---|
| S02-R-01 | Breaking module deprecation | **FIXED_TESTED** (Step 02 part) | `budgeting_fpa` id, W01–W07, `/api/fpa`, plan store untouched; presentation stays behind `FF_LEGACY_FPA_UI`; aliases keyed with the module id; `modules/budgeting_fpa/tests` and `work/tests` re-run (see final report). W01–W07 *integration* of widgets is Step 04+ (DEFERRED) |
| S02-R-02 | Cache and share leaks | **FIXED_TESTED** | entitlement-digest cache key, access before cache, per-read scope check; WL-T05/T06/T07/T08, T25 HTTP cross-tenant |
| S02-R-03 | Duplicate tile IDs | **FIXED_TESTED** | namespaced alias keys; kpis split; dedup groups proven by parity (7 groups); WL-T21 |
| S02-R-04 | Forecast hallucination | **FIXED_TESTED** | official run AND released outlook required; Qarnet NOT_READY on real data; WL-T11/T12; draft forecasts labelled DRAFT |
| S02-R-05 | Mixed temporal semantics | **FIXED_TESTED** | `value_class` per series and row, `actuals_cutoff`, `time_basis`, metric/plan/data versions on every result; no ACTUAL after cutoff (WL-T13); parity. Fiscal-calendar beyond calendar year: NOT DONE (both tenants use calendar FY) |
| S02-R-06 | Uncontrolled widget writes | **FIXED_TESTED** | providers read only; no write route touches finance data; placements change layout only (WL-T22); no approve/publish of finance artifacts in widget code |
| S02-R-07 | Second metric authority | **FIXED_TESTED** | metric refs validated against the registry; no formula field in the contract; FIN-01 reconciled with the registry to the cent (parity test) |
| S02-R-08 | Overbuilding | **FIXED_TESTED** (scope) | 12 definitions (6 published), reserved catalog as manifest, no new dashboards |
| S02-R-09 | Workbench functional loss | **DEFERRED** | the inline FP&A workbench and its actions are untouched (not mounted while the legacy UI is off, as before); action inventory and replacement before cutover = Steps 04–08/10 (gate L-10) |
| S02-R-10 | Unofficial widget facts | **FIXED_TESTED** | no figure stored; results carry provider refs, versions, result hash, evidence (ADR-W-05) |
| S02-R-11 | AI arbitrary execution | **FIXED_TESTED** | WL-09 draft API (agent drafts only, never publishes, four eyes); allowlisted providers; no SQL/module path/prompt fields (WL-T03/T16) |
| S02-R-12 | Broken historic links | **DEFERRED** | canonical destination of every legacy tile is mapped; typed redirects of old dashboard URLs with filters belong to the new pages (Step 08); old routes still show the retired notice / old screens with the flag |
| S02-R-13 | Layout triggers compute | **FIXED_TESTED** | WL-T22 (zero provider calls on move/resize) |
| S02-R-14 | Dagster ≠ certified | **FIXED_TESTED** (widget side) | results say provenance tier `warehouse-seeded`; nothing labelled certified; certification itself is Step 01/09 |
| S02-R-15 | Actual retirement path | **DEFERRED** | M5 physical retirement after parity, audit and rollback (Step 10); flags documented |
| S02-R-16 | Widget overcrowding | **DEFERRED** | library uses categories and pop-ups; default dashboard composition limits (4 KPI + 1 main + 1 AI + 2 supporting) are a Step 08 page rule |

## Spec slices

| Slice | Status |
|---|---|
| S2-A inventory + alias map | FIXED_TESTED (`migration.py`, mapping doc, contract tests) |
| S2-B registry tables, contracts, lifecycle, API | FIXED_TESTED |
| S2-C adapters FP&A + forecast + metric; parity | FIXED_TESTED (pack SQL tiles of other modules: kept unchanged, not wrapped — DEFERRED) |
| S2-D renderer + inspector | built, tsc/eslint clean; browser screenshots NOT VERIFIED (integrator) |
| S2-E Widget Library | built, tsc/eslint clean; browser screenshots NOT VERIFIED (integrator) |
| S2-F Admin Widget Studio | built, tsc/eslint clean; API behind it tested; browser NOT VERIFIED |
| S2-G legacy layout import (shadow) | FIXED_TESTED (WL-T20) |
| S2-H integration evidence | this file, the parity and security reports |

## Not done in Step 02 (explicit)

- Alembic migration (ADR-W-03: platform-store DDL instead); regenerated `docs/openapi/backend.json` (the committed spec
  was already far out of date at the base commit; regenerating it would add an unrelated 18 000-line diff — left for
  the integrator).
- Five-flag split of §10.5 (one `WIDGET_REGISTRY` flag); hiding the nav entry when the flag is off.
- Favourites, organisation-wide sharing, `Propose revision` from the library; `Add widget` inside a dashboard's edit mode.
- Project/Task placements (contract only), evidence manifests pinned to decisions (Steps 04–07).
- WL-T04, T14, T15, T17, T18, T23, T24, T29 dedicated tests (see the security report).
- Event-driven cache invalidation on data changes (Step 09); STALE status is defined but never produced yet.
