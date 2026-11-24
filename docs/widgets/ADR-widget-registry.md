# ADR — Widget Registry: identity, revisions, storage, archive and result data policy

Date: 13 Nov 2026 · Status: accepted for Step 02 P0 (branch `feat/pp-widgets`) · Spec: Step 02 §4, §8, §14.2 item 7.

## ADR-W-01 Stable identity

**Decision.** A widget's identity is its `logical_id` (`FIN-01`, `PLAN-03`, …; pattern `^[A-Z][A-Z0-9]{1,7}-[0-9]{2,3}$`),
unique per organisation. The twelve canonical ids and the twelve reserved ids are a global namespace shipped in code;
an organisation cannot create a definition with one of them (it proposes a revision instead). Legacy tiles are never
identities: they are aliases keyed `module:provider:legacy_dashboard:tile[:kpi row]` (tile ids such as `kpis`,
`revenue_path`, `ebitda_by_unit` repeat across dashboards — S02-R-03), mapped to `logical_id + default_config`.

**Why.** A semantic id survives renames and dashboard reorganisation; a namespaced alias keeps every historical link
resolvable without colliding.

## ADR-W-02 Revision semantics

**Decision.** Revisions are integers, strictly increasing per logical id. Revision 1 of a canonical id is the shipped
template (immutable code, `templates/canonical.yaml`, with an honest initial lifecycle); an organisation's own
revisions start at 2. A revision's content and content hash are immutable (database trigger); a revision is never
deleted; only its lifecycle columns change (`draft → validated → published → superseded | retired`). Publication moves
one pointer (`widget_definition.published_revision`) atomically under a row lock; rollback moves it back. Instances
either follow the pointer (`latest_authorized`, the live dashboard, which states the revision it resolved) or keep the
exact revision (`pin_versions`, decision evidence).

**Why.** Integers order trivially in the database; immutability makes a pinned decision replayable; a pointer makes
publication and rollback one atomic, auditable change.

## ADR-W-03 Storage: platform-store tables, not Alembic

**Decision.** The registry tables live in `platform_store` and are created at run time with additive
`CREATE … IF NOT EXISTS` DDL (`widgets/store.py`), like the Work (`work/store.py`) and FP&A (`fpa/store.py`) stores.
Every primary key starts with `tenant_id`; references are composite. Audit is a per-tenant hash chain in an
append-only table.

**Why.** The spec proposes Alembic, but the Alembic-managed database is the app database whose revision the running
stack checks at start-up; the tenant-keyed, run-time stores the registry sits next to (Work, FP&A, predictions) are all
in `platform_store` with this pattern, and a shared-DB Alembic upgrade was ruled out for this step. **Consequence:**
schema changes are additive only; a destructive change needs its own reviewed migration. Rollback of the feature is the
`WIDGET_REGISTRY` flag; the tables hold metadata only and can stay.

## ADR-W-04 Archive strategy

**Decision.** Nothing is deleted: retired revisions and definitions stay readable; a retired definition leaves
discovery and new placements, while pinned instances (and historic references) keep resolving to their exact revision
with lifecycle `retired` shown. The audit chain records every lifecycle change with actor, reason and content hash.
Legacy FP&A presentation stays behind `FF_LEGACY_FPA_UI`; its tiles map to canonical widgets in shadow mode; physical
retirement is Step 10 (M5) after parity, audit replay and rollback evidence.

## ADR-W-05 Result data policy

**Decision.** No second finance fact store: a result is computed by an allowlisted provider from the governed source
(FP&A finance views, metric registry, approved forecast runs) at read time, in the reader's scope. The registry stores
definitions, configurations, placements, validations, aliases and audit — never figures. A short-lived in-memory cache
keyed by tenant, entitlement digest, revision, configuration and source versions (§8.5) may hold a result; it is never
evidence. A result without figures carries a typed status and reason, never a zero. Evidence manifests that pin a
result hash for a decision are Step 04–07 (`pin_versions` and `result_hash` are the hooks).

## ADR-W-06 Reuse, not rebuild

The FP&A adapter calls `fpa/tiles.py` exactly as the dashboard engine did (exact parity by construction, proven by the
live parity tests); the renderer is the shared pack tile/chart code and `ForecastWidget`; personal dashboards remain
`CustomDashboard`/`DashboardGrid` with a `source: "widget"` tile reference; forecast widget publication stays in
`predict/WidgetStudio.tsx`; the Home cockpit widget catalogue (`work/widgets.py`) stays separate and is linked from
Admin → Widgets.

## Addendum, 19 Nov 2026: one forecast widget, the prediction its variable

Owner: "for me this is the same widget with another variable". The approved forecasts are no longer one generated
definition each (`FCST-<prediction>`): the registry offers one generated definition, `FCST-01` "Approved forecast",
with the filter `forecast_spec_id` of the new type `prediction`. Its choices are the organisation's approved
forecasts, served by `GET /api/widgets/scope-options` (`predictions`), not written into the definition, so its content
and hash do not change when a forecast is approved or withdrawn. The value is checked as a prediction id before
anything runs; the provider (`providers/approved_forecast.py`) shows the chosen forecast, or without a choice the
first approved one and says so on its face. The per-prediction ids are retired from the listings, not deleted: a
widget saved or placed with one, and Home's forecast cards, keep resolving them.
