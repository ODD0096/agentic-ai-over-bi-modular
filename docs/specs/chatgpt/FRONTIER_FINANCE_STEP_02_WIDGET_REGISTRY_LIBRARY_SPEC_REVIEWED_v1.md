# FRONTIER FINANCE — STEP 02
## Widget Registry, Widget Library & Reusable Placement Contract

**Document status:** REVIEWED IMPLEMENTATION SPEC — conditional build approval after the stated exit gates  
**Version/date:** v1.0 · 12 November 2026  
**Project:** Frontier Finance · `ayoubse/Agentic-AI-over-BI`  
**Repository baseline reviewed:** `main` at `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f` (not a claim about running services)  
**Prior step:** `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md` — Data Foundation & Readiness  
**Primary scope:** Qarnet Energy Group, Annual Budget FY2027 / W01 / G1  
**Regression scope:** Cedarline; unrelated Azirra and Sahra must not regress  
**Language of technical interfaces:** English, business UI localized  
**NON-GOALS:** no new full dashboards, no new Target Studio business-processing engine, no new AI agent runtime, no new SAP seeding, no deletion of live finance records, no automatic decommissioning of legacy routes.

> **Owner decision (binding):** Widgets are the reusable financial analytics units. A dashboard is a layout of widgets; it is not the owner of finance calculations. Project information lives in Project Space; task ownership and approval sit in Work / Task Cockpit; technical operations live in Admin. The **existing Budgeting & FP&A module's presentation, screens, navigation and old per-dashboard UX are deprecated**, but its finance engines, tenant data contracts, plan store, W01–W07 business workflows, permission rules and audit history are *migration assets*, not disposable code.

---

# 0. Executive recommendation and review verdict

**Implement Step 02 as a bounded horizontal platform capability.** Create one governed Widget Registry, one discoverable Widget Library, one versioned renderer/inspector contract, and one reusable placement contract. Adapt existing Pack tiles, FP&A provider tiles, custom dashboards and approved prediction widgets rather than rebuilding their mathematics or drawing libraries.

**Why:** The repo currently has several widget-like surfaces — `packs` tiles, stateful FP&A provider tiles, `CustomDashboard`, `ForecastWidget`/`WidgetStudio` and AI-produced/pinned tiles — but no verified, single platform-wide definition/instance/version/placement model. Each surface has different lifetime, ownership, context and visibility semantics. Simply putting all existing cards into a new page would leave inconsistent KPIs, ungoverned duplication and security holes.

**Decision from healthy review:** **Approved for implementation planning, not for unrestricted rollout.** The registry, adapters and library can be built now. Production publication/legacy route removal is gated on real data readiness, scoped endpoint tests, quantitative parity and cutover evidence. The first visible release can remain flagged for Qarnet/Cedarline until all gates pass.

**Step 02 deliverables:**

1. Widget definitions, revisions, rendering/interaction contracts and approved dependency references.
2. Registry storage, validation, lifecycle and scoped APIs; no uncontrolled per-widget SQL execution.
3. User Widget Library: discover, inspect, preview, save, favorite, use, share (when authorized).
4. Admin Widget Studio: import existing templates, draft/edit, preview, validate, publish/retire, compare revisions and inspect usage/impact.
5. Adapter layer for existing Pack, FP&A and prediction widgets, preserving evidence, permissions and approved run identity.
6. Versioned layout/placement contract; existing `DashboardGrid` remains the renderer for personalized layouts.
7. A **documented, testable deprecation map** for all old Budgeting & FP&A screens and module presentation metadata, without prematurely deleting backends.
8. Acceptance tests, migration report, healthy-review log and rollback plan.

---

# 1. Product boundaries — strict separation

| Surface | Owns | Shows | Must NOT own |
|---|---|---|---|
| **Widget Library** | Discoverable widget definitions, revisions, previews, usage and placements | Search, thumbnails/mini preview, metadata, permitted actions | Financial accounting tables or business approvals |
| **Dashboards** | Widget placements, layout, scoped filters and analytical navigation | Finance analytics and what-if decision support | Project timelines, people assignment, agent activity feeds, audit trail |
| **Project Space** | Process/work instance, tasks, references to artifacts, execution history and after closure audit | Stage, ownership, versions, evidence, final outcomes | Duplicate finance measures and analytics query logic |
| **Task Cockpit** | Human action/decision context and allowed process routes | Pre-work summary, one or two *embedded* widget previews, evidence, pros/cons | Independently generated alternative numbers or approval authority granted by a widget |
| **Finance engines** | Mathematical outputs, scenarios, statements and constraints | Invoked as governed providers | Widget UI rendering |
| **Metric Registry** | Approved metric formulas, owners and versions | Metric metadata for widgets | Widget placement/layout |
| **Data Products + Ontology** | Governed source/data version references and business meanings | Readiness, relationships and provenance | Visual component layout or direct text-model calculations |
| **Admin** | Access, publication and governance of widgets | Dependencies, permissions, versions, policy, changes | Head FP&A's business approvals |

**Placement rule:** a widget can display the same result in Dashboards, Project Space and Task Cockpit while re-evaluating read permission at each invocation. A widget cannot change the Work state; an inspector can **request** a workflow action via an authorized route, not perform approval via a local state mutation.

**Screen density rule (deferred to Step 08):** at most four headline KPIs, one primary analytic widget, one compact AI-analysis widget and up to two supporting widgets above the first viewport. Rich inspections happen in pop-ups/drawers. Step 02 specifies widget layout behavior, not the final dashboard pages.

---

# 2. Repository audit — verified code, limitations, disposition

The following are facts visible in source as of the reviewed commit. They do **not** assert production DB state.

| Source file | What source implements | Step 02 disposition |
|---|---|---|
| `frontend/components/packs/DashboardGrid.tsx` | 12-column grid, move/resize/compaction, keyboard support, mobile fallback | **REUSE** as shared placement renderer; add registry-driven items without forking |
| `frontend/components/packs/CustomDashboard.tsx` | Personal/shared dashboards; selects Pack, AI, forecast and chat tiles; layouts | **ADAPT** to new `WidgetInstance` references; preserve existing owner/share semantics |
| `frontend/components/packs/PackDashboard.tsx` | Curated dashboards, scopes, tile presentation, `AnalyseModal`, optional FP&A Workbench below tiles | **REUSE shell/rendering**, remove direct FP&A Workbench mounting only at later cutover |
| `frontend/components/packs/tiles.tsx` | `Tile` union: kpis, line, bars, stacked, waterfall, heatmap, pareto, balance, events, table, forecast, donut, pairbars, radar, columns, exposures; rows/source labels/forecast data | **ADAPTER SOURCE**, preserve underlying charts and semantics; extend metadata rather than breaking type |
| `frontend/components/packs/PackAnalysis.tsx` | Grounding-aware tile Analyse popup with evidence; refresh on changed rows | **REUSE** with stable `WidgetRef` and source version; avoid duplicate AI panel |
| `auto_ontology/server/packs/dashboards.py` | Catalog, visibility, provider dispatch, metric substitution, tenant SQL and provider tiles | **ADAPT** provider output to registry/instances; keep existing `PROVIDERS` until migration complete |
| `auto_ontology/server/fpa/tiles.py` | FP&A provider `TILES`, list of legacy dashboards, sources, scope-aware tile data | **MARK PRESENTATION DEPRECATED**, wrap per-tile computations as providers; remove old provider catalog after parity |
| `modules/budgeting_fpa/module.yaml` | Module ID `budgeting_fpa`; dashboard presentation metadata; settings | **MARK LEGACY PRESENTATION DEPRECATED**, maintain ID for old Work artifacts until alias/migration complete |
| `frontend/components/predict/ForecastWidget.tsx` | Multi-form approved prediction rendering | **REUSE**, don't duplicate forecast charts |
| `frontend/components/predict/WidgetStudio.tsx` | Admin publication of forecast widgets, placements/audience; requires approved forecast | **INTEGRATE** into Widget Studio; keep forecast-only approval policy |
| `auto_ontology/server/metrics/` | Metric registry, versioned definitions, compiler, lineage helpers and conflict reports | **REUSE** as single metric authority; do not create Widget-specific financial formulas |
| `frontend/components/packs/DashboardsAdmin.tsx` | Organization dashboard settings, roles, publish/audit | **REUSE** access/publication primitives; add Widget Catalog admin surface |
| `frontend/components/fpa/planning/*Tab.tsx` | Legacy Budget, Forecast, Scenario, Workforce and Drivers tab experiences | **DEPRECATE SCREENS**; extract reusable components into dedicated widgets or future Project/Finance workspaces |
| `frontend/components/fpa/Workbench.tsx`, `ActualsVariance.tsx`, `BudgetControl.tsx`, `PeerBenchmarking.tsx` | Legacy inline FP&A workbench under dashboards | **DEPRECATE SCREEN WRAPPERS**; retain business APIs and component logic until replacements pass tests |
| `auto_ontology/server/fpa/data.py` | Contract/binding reader, `TTL_S = 120`, HR-restricted read path, last closed period | **REUSE / HARDEN**, results need version-aware cache invalidation; maintain tenant/HR controls |
| `auto_ontology/server/fpa/scenarios.py` | Scenario branches and preview/save; approved plan not modified | **REUSE** as governed provider for Scenario widget; enforce official vs simulation semantics |
| `auto_ontology/server/work/*` | Work ownership, gates, pre-work, evidence, append-only audit | **KEEP**, widgets are read/presentational references only |

**Observed integration risk:** legacy global tile IDs such as `kpis`, `revenue_path`, `ebitda_by_unit` repeat across dashboard scopes. Registry identity cannot use only `tile.id`: imported IDs require `module + provider + legacy_dashboard_id + tile_id` during mapping, and canonical logical widget IDs after deduplication.

**Observed integration risk:** Pack tile queries and stateful FP&A provider views have different execution paths. One registry must support both governed provider types; forcing all FP&A into SQL would duplicate calculations and risk incorrect three-statement math.

**Observed integration risk:** `CustomDashboard` can contain AI and chat tiles. A saved user tile is not automatically a certified, organization-wide widget. It remains private/draft or needs explicit review and promotion.

---

# 3. Functional use cases / user stories

| ID | Persona | Story | Acceptance |
|---|---|---|---|
| WL-01 | FP&A Analyst | Find a Financial Trend widget without knowing its old dashboard | Search returns correct accessible definition and preview |
| WL-02 | FP&A Analyst | Save a widget with my entity/time/comparison settings | Personal instance restores same permitted configuration |
| WL-03 | FP&A Analyst | Add existing widget to my dashboard without copying its formula | Placement points to same definition and governed provider |
| WL-04 | Head FP&A | See group finance widgets across the authorized organization | Group scope only when the backend permits; no hidden HR leakage |
| WL-05 | Controller | Inspect the metric calculation and source lineage from a widget | Inspection shows scope/period/version and correct evidence |
| WL-06 | Business Unit Owner | Reuse the same widget, limited to my own BU | User cannot change filters to access another BU |
| WL-07 | Admin / Widget Publisher | Create a new revision and assess where it is used | Impact graph and no silent override of published version |
| WL-08 | Admin / Widget Publisher | Retire a widget without breaking historical project evidence | Historic instances resolve pinned definition and manifest or read-only archival rendering |
| WL-09 | AI Widget Composer (future) | Propose a useful widget without inventing SQL/data | Draft config only; server-side validation mandatory |
| WL-10 | Auditor | Open a historic widget cited in a decision | Historical result provenance available, source ACL still checked |
| WL-11 | Platform Admin | Reconcile legacy tiles against registry equivalents | Automated parity report with material differences and status |
| WL-12 | Any authorized user | See missing, stale, draft, simulated or unapproved states truthfully | No fabricated number, no green success when unavailable |

This step may implement **WL-09's draft submission API contract**, but **does not implement its LLM prompt or agent runtime** (Step 03).

---

# 4. Universal Widget Contract

## 4.1 Four distinct objects (must not collapse)

1. **`WidgetDefinition`**: immutable logical identity and versioned business/renderer/provider specification. Example: `FIN-02 Financial Trend`.
2. **`WidgetInstance`**: one permitted configuration of a definition, including filters, entity/BU, period, comparison, view type and ownership. May be personal, organization or ephemeral; no duplicate financial formula.
3. **`WidgetPlacement`**: where an instance is displayed, layout, density and navigation; belongs to Dashboard/Project/Task context. Placement does not own the result.
4. **`WidgetResult`**: one server-evaluated, scoped, timestamped result of an instance with version/provenance/control status; not inherently an approved budget or forecast.

Related objects:

- **`WidgetDefinitionRevision`**: immutable revision content, review/publish metadata, superseded/retired state.
- **`WidgetDependency`**: links to metric version, data product, finance engine output, forecast run, policy, ontology concept or other widget dependency where permitted.
- **`WidgetValidationReport`**: type, schema, metric, provider, scope, evidence, performance and visual tests.
- **`WidgetUsage`**: placement/dashboard/task/report consumers, including historic pinned references where authorized.
- **`DashboardComposition`**: versioned dashboard layout referencing placements; no metric computation.
- **`WidgetEvidenceManifest`**: versioned snapshot pointer used by decisions, with hash and source refs. Not an unrestricted copy of confidential finance rows.

## 4.2 Definition fields — normative

| Field | Requirement |
|---|---|
| `logical_id` | Stable semantic identifier, e.g. `FIN-02`; immutable, unique per catalog namespace |
| `revision` | Immutable version (integer or semver; choose one and enforce DB ordering) |
| `display_name`, `description`, `business_question` | Business-first, localized labels |
| `category` | `financial_kpi`, `performance`, `planning`, `ai_insight`, `financial_model`, `control_evidence` |
| `module_namespace` | `finance`/shared capability; legacy `budgeting_fpa` only in aliases |
| `provider_kind` | `registered_metric`, `finance_view`, `forecast_run`, `approved_query`, `derived_server_result` |
| `provider_ref` | Allowlisted service/metric/data contract ID, no arbitrary import path/executable SQL in user config |
| `visualization` | Supported renderer kind plus validated display options |
| `required_metric_refs` | Identifiers and versions; financial KPIs must not bypass metric registry unless a documented adapter uses an existing engine result |
| `required_data_product_refs` | Data product, status, source version policy |
| `dimensions`, `filter_schema` | Allowed entity, BU, cost center, period, currency, version, scope |
| `time_basis` | `flow` vs `snapshot`, effective period convention and cutoff handling |
| `currency_policy` | Reporting/functional currency, scale, rounding, conversion as authorized |
| `status_policy` | Actual/budget/approved forecast/draft/simulation status allowed for this widget |
| `inspector_contract` | Supported expanded analyses, evidence, comparators and safe deep links |
| `allowed_placements` | Dashboard, Project (read-only), Task (read-only), Home (restricted) |
| `permission_policy` | Tenant/module/function/entity/BU/cost center/time/HR classification grants |
| `owner`, `publisher`, `lifecycle_status` | Provenance and version governance |
| `ai_label_policy` | Whether output is LLM-generated, ML-model output or deterministic calculation |
| `refresh_dependencies` | Dataset/metric/model/plan version refs for later invalidation |
| `max_runtime_ms`, `max_rows`, `cache_policy` | Bounded execution and freshness |
| `deprecation_aliases` | Old dashboard/tile IDs and deterministic resolution |

**Do not store secrets or raw connection strings in any Widget object.**

## 4.3 Instance fields

- `instance_id` (UUID), `tenant_id`, `definition_logical_id`, `definition_revision`, `owner_user_id`, `visibility` (`private`, `shared`, `organization`), `saved_config`, `created_at`, `updated_at`, `source_policy` (`latest_authorized` or `pin_versions`).
- `saved_config` may contain only values declared by `filter_schema`. No unvalidated free-form SQL, HTML, JavaScript, per-widget prompt or additional metric expression.
- A personal instance is never implicitly published organization-wide. Share is allowed only when the definition, data classifications and recipients permit it.
- `pin_versions` is mandatory for evidence in a submitted decision or completed Project audit. `latest_authorized` is normal for a live dashboard, but must reveal its resolved versions.

## 4.4 Result fields

- `tenant_id`, `instance_id`, `resolved_definition_revision`, `resolved_scope`, `as_of`, `actuals_cutoff`, `currency`, `amount_scale`, `time_basis`.
- `data_product_versions`, `metric_versions`, `forecast_run_ref` (if relevant), `plan_artifact_ref` (if relevant), `engine_version`, `result_hash`, `evidence_refs`, `control_status`.
- `data_status`: `READY`, `QUALIFIED`, `NOT_READY`, `STALE`, `ERROR`, `ACCESS_DENIED`, `EMPTY`.
- `value_class`: `ACTUAL`, `APPROVED_BUDGET`, `OFFICIAL_FORECAST`, `DRAFT`, `SIMULATION`, `CALCULATED`, `AI_EXPLANATION` as appropriate; composite widgets may label each series separately.
- `rows` with schema consistent with renderer; errors are typed, not `[]` with a success badge.
- `refreshed_at`, optional `served_from_cache`; no guarantee of live ingest unless provenance confirms it.

**No vague `approved` label:** `approved_model`, `official_forecast`, `approved_budget`, `reviewed_baseline` and `approved_target_set` are different types. A valid prediction model does not create an official Finance outlook by itself.

## 4.5 Example registry definition (illustrative, not an existing file)

```yaml
logical_id: FIN-02
revision: 1
name: Financial Trend
category: performance
business_question: How did revenue and EBITDA change against the selected reference?
provider:
  kind: finance_view
  ref: finance.performance.trend
  metric_refs: [revenue, ebitda]
visualization:
  kind: line
  variants: [compact, expanded, embedded]
filters:
  allowed: [entity_id, bu_id, fiscal_period, comparison, currency, version]
  comparisons: [prior_year, approved_budget, official_forecast]
status_policy:
  series: [ACTUAL, APPROVED_BUDGET, OFFICIAL_FORECAST]
inspector:
  id: financial_trend_inspector
  tabs: [comparison, drivers, evidence]
placements: [dashboard, project_reference, task_evidence]
permissions:
  require: [finance:read]
  enforce_on_server: true
lifecycle: draft
```

The proposed `finance.performance.trend` provider name is **not** a verified current endpoint. Implementation must introduce an adapter to the current FP&A readers or an equivalent tested service, with no business number changes.

---

# 5. Widget catalog and staged scope

## 5.1 First twelve canonical definitions (defined in Step 02; business enrichment in later steps)

| ID | Name | Provider/verified source candidate | Renderer | Inspector | Initial release status |
|---|---|---|---|---|---|
| FIN-01 | Financial KPI | Metric Registry + FP&A finance views | KPI | KPI Inspector | **P0 registry + adapter** |
| FIN-02 | Financial Trend | Existing `fpa/tiles.py` trend provider | line | Trend Inspector | **P0 registry + adapter** |
| FIN-03 | Variance Bridge | Existing `fpa/variance.py`, `fpa/tiles.py` | waterfall | Variance Inspector | **P0 registry + adapter** |
| FIN-04 | Entity / BU Contribution | Existing group-unit views | bar/table | Entity Drilldown | **P0 registry + adapter** |
| AI-01 | Digital Diagnostics | Existing grounded Analyse output where available | insight | AI Investigation | **P0 adapter; new agent later** |
| FIN-05 | Financial Statement Explorer | `modules/budgeting_fpa/engine/statements.py`; model views | expandable table | Statement Inspector | **P1 definition only** |
| PLAN-01 | Target Comparison | `fpa/plans.py` with versioned baseline refs | KPI/table | Target Inspector | **P0 contract; processing later** |
| PLAN-02 | Driver Library & Impact | `fpa/scenarios.py`, existing DriversTab | form/impact | Driver Inspector | **P0 contract; new UI later** |
| PLAN-03 | Scenario Comparison | `fpa/scenarios.py`; scenario engine | comparison | Scenario Inspector | **P0 adapter where valid** |
| PLAN-04 | Target Allocation | Existing plan totals and unit targets | table/bar | Allocation Inspector | **P1 contract; processing later** |
| AI-02 | AI Decision Insights | Decision package / grounded evidence | insight | AI Recommendation | **P1 definition only; agents later** |
| GOV-01 | Financial Evidence | Existing metrics + data/Work evidence | provenance | Evidence & Lineage | **P0 evidence contract** |

**Do not claim all twelve are already implementable with certified data.** Definition registered ≠ provider operational ≠ result certified. A widget that requires a Step 04 baseline package or Step 05 target result must show `NOT_READY` until that artifact exists.

## 5.2 Reserved catalog for subsequent FP&A processes (create manifest entries, not full screens)

| ID | Widget | First relevant process |
|---|---|---|
| CTRL-01 | Budget Utilization Donut | Budget Control |
| CTRL-02 | Commitments & Availability | Budget Control |
| CTRL-03 | PR–PO–GR–Invoice–GL Reconciliation | Budget Control |
| PLAN-05 | Budget Submission Gap | Budget collection |
| PLAN-06 | Workforce Cost & FTE | Workforce planning |
| PLAN-07 | CAPEX Portfolio & Cash Schedule | Investment planning |
| FCST-01 | Approved Forecast + Intervals | Forecast cycle |
| FCST-02 | Forecast Model Passport | Model governance |
| RISK-01 | Sensitivity / Tornado | Scenarios |
| RISK-02 | Cash Floor & Constraints | Target setting + scenarios |
| PEER-01 | Peer Benchmark Comparison | Peer review |
| AI-03 | Management Decision Opportunities | Management Review |

`FCST-01`/`FCST-02` **reuse** `ForecastWidget.tsx`, `WidgetStudio.tsx` and the existing predictive governance. Do not create an unapproved dummy forecast for Qarnet merely so a widget has a curve.

## 5.3 Reuse versus refactor: one renderer, multiple modes

- **Compact:** single KPI/chart, brief title, selected comparator, period and data status.
- **Expanded:** full interactive visualization with filters, drilldown, source evidence and export if permitted.
- **Embedded:** read-only, scope-pinned graphic in Task Cockpit or a Project artifact with a reference back to the analytic source.
- `DashboardGrid` still handles placement. The widget resolves data once through the governed API; modes only change presentation and authorized interaction affordances.
- Forecast widget keeps its internal **Forecast / Drivers / Model** subsections when available. The finance *Driver Library & Impact* is distinct from model explanation: SHAP/predictive contribution is not causal cashflow impact.
- Trend, donut, waterfall and table renderers must reuse shared `packs/charts` and forecast components; no proprietary chart runtime solely for this feature.

---

# 6. Widget Library — detailed UX specification

## 6.1 Entry points

- Main navigation: **Widget Library** (within analytics/navigation, not a new business workflow).
- Dashboard edit mode: `Add widget` opens the same library as a selection drawer.
- Analysis popup: `Save widget` or `Add to dashboard` (when authorized).
- Task/Project: a module may embed an existing widget **reference**; users do not curate new dashboards inside Work.
- Admin: `Admin → Widgets` opens Widget Studio and registry audit/impact.

## 6.2 Library layout

**Top:** search, category filters, `All / Published / My widgets / Shared / Favorites`, scope and visibility summary.  
**Grid/list cards:** miniature data preview or clear unavailable state, widget name, one-line question, owner, type, required status (actual/forecast/scenario), last valid data as-of, and usage location count. Avoid showing ratings and decorative status badges.  
**Preview drawer:** expanded real result in the viewer's allowed scope, metric/source references, explanation, available filters, supported sizes, limitations and one primary action.  
**Actions:** `Add to dashboard`, `Save personal configuration`, `Favorite`, `Share` (grant-dependent), `Open evidence`; editors additionally get `Propose revision`.

**Zero-data behavior:** show `No approved forecast for this organization`, `No data binding`, `Access restricted`, `Data stale`, `Missing target artifact`, or specific failure. Never show a misleading 0 or generated example value in production.

**Search:** title, business question, tags and metric synonyms, restricted to the permitted library. A hidden widget should not leak its title through search or counts.

**No overcrowding:** category cards are discovery, not analytical dashboards. Favor previews in a drawer; cap initial results/paginate; preserve search/filter state when returning from an inspector.

## 6.3 Save / add flow

1. Pick widget definition and desired variant.
2. Choose only supported filters (company/entity/BU, period, comparator, version).
3. Preview with server-enforced permissions, data status, and source versions.
4. `Save to My Library` creates a personal instance; `Add to Dashboard` creates/uses a saved instance and writes a placement; `Share` is a separate permissioned operation.
5. User returns to the dashboard at the saved placement; no automatic global dashboard layout mutation.
6. All writes have optimistic version check and idempotency key; audit changed-by/reason where organization-level publication is involved.

## 6.4 Duplication / creation rules

- If an existing published definition answers the same business question with the same metrics and provider, **reuse it** with new filters/layout instead of creating a duplicate definition.
- Personal copies are instances, not new definitions.
- A proposed custom chart with a new valid presentation but same metric can be a new definition revision or visualization variant after review.
- AI-created widgets remain drafts and require validator gates (Step 03 agent prompt later).

---

# 7. Admin Widget Studio — exact pages and actions

| Admin view | Data displayed | Authorized actions |
|---|---|---|
| **Registry Overview** | Active/pending/retired definitions, validation failures, most-used widgets, unbound providers | Inspect, filter, open draft |
| **Definition Editor** | Business question, owner, renderer, binding, metric refs, filters, ACL classification and lifecycle | Create proposal, clone as draft, edit draft |
| **Live Preview** | Real tenant-scoped output, empty/error states, compact/expanded/embedded and 1440/1024/390 layouts | Preview and compare; never mutate finance facts |
| **Validation Report** | Provider availability, metric conflicts, scope isolation, row limits, formula integrity, evidence, accessibility | Run validations, view errors |
| **Publish & Versions** | Draft vs published diff, migration impact, publisher, approval and reason | Publish/retire/roll back within policy |
| **Usage & Dependencies** | Dashboards, personal instances, Work references, metric and Data Product dependencies | Export impact report, inspect links |
| **Legacy Migration** | Old dashboard/tile ID → new logical widget ID; parity and cutover status | Validate/import mapping; no destructive purge |

### Governance decisions

- Separate **Widget Editor** from **Widget Publisher** where configured; organization-wide changes require a reason and append-only audit record.
- A platform Admin may manage definitions but gets no implicit access to an unauthorized legal entity, HR salary or official budget approval.
- User-created widgets have private status by default; promotion requires scope, data contract, evidence and renderer tests.
- Published revision is immutable. Editing creates a draft revision; publication changes the active pointer atomically.
- Retiring a revision removes it from new discovery but leaves historical references/renderability or a readable evidence placeholder.
- If a dependency becomes unavailable, a published widget is marked `NOT_READY` or `STALE`; it does not fall back to an unrelated metric.
- Auditable `rollback` reactivates a previously valid revision, not a destructive rewrite.

---

# 8. Backend architecture and persistence

## 8.1 Package proposal (new code; do not prematurely relocate engine packages)

```text
auto_ontology/server/widgets/
  schemas.py             # Pydantic API + normalized definition/instance/result models
  registry.py            # definition resolver, immutable revisions, lifecycle
  validators.py          # type, metric, provider, filter, permission, availability checks
  providers/
    metric.py            # approved Metric Registry compiler
    pack_legacy.py       # legacy pack tile adapter
    fpa_legacy.py        # existing FPA finance-view adapter
    forecast.py          # approved prediction run / Widget Studio adapter
    work_reference.py    # read-only pinned evidence reference; no mutations
  execute.py             # status-aware scoped result resolver
  instances.py           # saved user/organization instances
  placements.py          # reusable placement, layout and version guards
  evidence.py            # source/metric/model/run provenance
  migration.py           # deterministic alias map and parity reports
  router.py              # /api/widgets/* endpoints
  tests/                 # unit, integration and security tests
frontend/components/widgets/
  WidgetRenderer.tsx     # reuse packs/tiles and charts
  WidgetInspector.tsx    # reuse PackAnalysis; type-specific tabs
  WidgetLibrary.tsx      # user discovery, preview, save/use/share
  WidgetSelector.tsx     # add widget to dashboard
  WidgetStatus.tsx       # accurate no-data / stale / approval status
  WidgetStudio.tsx       # admin registry/version/preview/impact
```

**Proposed, not observed.** The team may choose another directory layout; contracts and invariants are normative. Do not duplicate `auto_ontology/server/metrics` or the FP&A engines.

## 8.2 Database tables (migration proposal, not existing verified schema)

| Table | Key / cardinality | Important rules |
|---|---|---|
| `widget_definition` | `(tenant_id, logical_id)` or a global template namespace | Template ownership and global-vs-tenant scope explicit |
| `widget_revision` | `(tenant_id, logical_id, revision)` | Immutable payload/sha, status, publisher/reason, published pointer managed transactionally |
| `widget_instance` | `(tenant_id, instance_id)` | FK to exact definition revision, owner, sharing, saved_config, version |
| `widget_placement` | `(tenant_id, placement_id)` | Dashboard/Project/Task host ref, instance, position/density, version |
| `widget_dependency` | `(tenant_id, logical_id, revision, dependency_type, ref)` | Exact data/metric/plan/model refs; source of impact graph |
| `widget_validation` | `(tenant_id, validation_id)` | Validator version, status, failures, sample scope and time |
| `widget_legacy_alias` | `(tenant_id, legacy_source, legacy_dash_id, legacy_tile_id)` | Deterministic migration/resolver; no collisions |
| `widget_audit_event` | Event id, tenant, actor, action, content hash | Append-only config lifecycle; integrate with platform governance audit |

Do **not** introduce a second finance fact store. Result rows belong to existing governed providers. Cache or evidence manifests may store hashes and permitted, short-lived payloads; decision artifacts refer to immutable financial snapshots owned by the finance domain.

**Migration discipline:** Use Alembic migrations, backward-compatible revisions and rollback scripts. Tables must be tenant-keyed and independently tested for cross-tenant leakage. Historical audit records remain in the Work ledger, not copied to widget_audit as a second source of truth.

## 8.3 API contract (proposed; route structure may be adapted to existing Next.js proxy conventions)

| Method | Route | Role / behavior |
|---|---|---|
| `GET` | `/api/widgets/definitions` | Search authorized published definitions, filters/category/page |
| `GET` | `/api/widgets/definitions/{logical_id}` | Authorized metadata, active version; no hidden existence leaks |
| `POST` | `/api/widgets/definitions` | Editor creates draft with valid provider/metric refs |
| `POST` | `/api/widgets/definitions/{id}/revisions` | New immutable candidate revision |
| `POST` | `/api/widgets/definitions/{id}/validate` | Preview + validator report, not publication |
| `POST` | `/api/widgets/definitions/{id}/publish` | Publisher with reason + revision concurrency guard |
| `POST` | `/api/widgets/definitions/{id}/retire` | Retirement with impact assessment |
| `POST` | `/api/widgets/preview` | Scoped, budgeted and typed preview of definition + config |
| `POST` | `/api/widgets/instances` | Save personal configuration and owner |
| `PATCH` | `/api/widgets/instances/{id}` | Owner update with ETag/version guard |
| `GET` | `/api/widgets/instances` | Authorized personal/shared saved instances |
| `POST` | `/api/widgets/placements` | Add instance to governed host with layout and permissions |
| `PATCH` | `/api/widgets/placements/{id}` | Atomic move/resize/reorder; optimistic locking |
| `GET` | `/api/widgets/instances/{id}/result` | Actual server result with source/evidence/status, no client finance arithmetic |
| `GET` | `/api/widgets/definitions/{id}/usage` | Admin impact graph, redacted by scope |
| `GET` | `/api/widgets/migrations/legacy-parity` | Admin-only parity report; no user data in logs |

**API behavior:** tenant from authenticated server context only, never caller-supplied `tenant_id`; JSON schemas validate every filter; deny by default; enforce module on/off, role, data scope, resource authorization, classification and row-level restrictions on every resolution.

**Concurrency:** publish revision expected hash; placement updates expected layout version; immutable snapshot links; duplicate idempotency key returns same created resource.

## 8.4 Provider execution design

1. Resolve organization, reader identity, module capability and policy.
2. Resolve logical widget ID and exact published revision (or explicitly pinned historic revision).
3. Validate instance config against that revision's filter and comparison schemas.
4. Bind requested scope to user's actual authorized scope (never widen to requested `all`).
5. Resolve metric/finance/forecast provider against allowlist; return typed `NOT_READY` if dependency absent or unapproved.
6. Resolve available source versions and financial snapshot hashes via Step 01 Data Product contracts.
7. Check version-aware cache, else execute read-only provider with row/time limits and cancellation.
8. Attach metric/version, source evidence, dates, units, class labels, freshness and controlstatus.
9. Check no conflicting versions/period bases; forbid mixing approved plan with arbitrary draft without per-series labelling.
10. Return typed `WidgetResult`; persist minimal telemetry with redaction. Never render a misleading value on failure.

**Never accept arbitrary SQL, raw Python module paths or unrestricted prompts as user-editable widget provider config.** For AI/chat tiles, use a reviewed query/template channel or keep them personal/ephemeral until policy approval.

## 8.5 Cache/version key and leakage defense

A deterministic cache key must include, at minimum:

`tenant | reader_entitlement_digest | widget_id | revision | instance_config_digest | normalized_scope | period | comparison | currency_basis | metric_versions | data_product_versions | forecast_run_id | plan_version | policy_version`

- A cache keyed only by organization and widget ID is unsafe: scoped users can see someone else's output.
- An AI-generated explanation also depends on evidence hash, prompt/agent/model version and reader ACL; do not share it across a broader scope.
- Existing `fpa/data.py` has a 120-second cache: legacy adapters must not convert this to evidence of immediate freshness. On relevant publish events, invalidate matching entries; formal event-driven refresh is Step 09.
- Unauthorized requests return access denied, not a cached group result or a redacted-but-leaky summary.

## 8.6 Evidence, lineage and provenance

A financial widget result must expose:

- Official data product/warehouse source version, last closed period, reporting basis and currency.
- Metric ID and approved definition version; actual formula belongs in Metric Registry.
- Financial engine and plan/forecast version where applicable.
- Filter scope and cross-entity aggregation basis; source-system IDs when safely accessible.
- Quality/reconciliation status and access-controlled evidence links.
- A reproducible evidence reference for Work / Task Cockpit, pinned at decision time.

`metrics/lineage.py` can identify some simple source columns but **does not prove fully automated row-to-document lineage for computed metrics**. This must show as an explicit limitation until end-to-end provenance is available.

---

# 9. Widget renderer / inspector contract

## 9.1 Renderer mapping

Reuse `frontend/components/packs/tiles.tsx`, `packs/charts` and existing forecast components. Canonical renderer kinds may be `kpi`, `line`, `bar`, `donut`, `waterfall`, `table`, `stacked`, `heatmap`, `forecast`, `insight`, `evidence`; translate to legacy `Tile.type` inside the adapter, never force a type rename across old clients in one release.

**Accessibility:** keyboard-operable card and inspector; clear focus, escape closure, return focus, screen reader description, descriptive axes/tables, color not sole indicator, no horizontal page overflow at 390/768/1024/1440px.

## 9.2 Common inspector

- Header: business meaning, entity/period/currency/comparison/version/status.
- Main body: expanded same widget result (not an independent query with different filters), plus relevant analytical tab(s).
- Evidence: metric definition and version, sources, data product version, engine run, quality checks.
- Action area: `Compare`, `Open in Planning`, `Ask Sidekick`, `Add to dashboard`, `Open Project/Task` **only when context and grants allow**.
- Scope/filters/source hash are pinned while popup is open; if source changes display `Refresh available` and make re-evaluation explicit, especially for human evidence.

## 9.3 Type-specific inspectors

| Widget | Inspector tabs | Strict rules |
|---|---|---|
| KPI | Definition, trend, entity contribution, evidence | No new self-defined metric expression |
| Financial Trend | Comparator, timebasis, source, optionally contributions | Distinguish snapshot vs flow and cutoff |
| Variance Bridge | Decomposition, exceptions, evidence | Components tie to displayed total or show residual |
| Digital Diagnostics | Verified findings, hypotheses, investigate, evidence | LLM claims grounded; model does not calculate official amounts |
| Target Comparison | Baseline, proposed, differences, assumptions | Target is draft until human approved; baseline version fixed |
| Driver Library & Impact | Driver definition, valid ranges, engine impact, dependencies | Preview changes no authoritative plan |
| Scenario Comparison | Conservative/Base/Stretch, sensitivity, constraints | One base hash, explicit draft/simulated |
| Financial Statement | P&L, BS, CF, checks, detail | Engine-consistent statements; no silent balancing plug |
| Forecast | Forecast, Drivers, Model | Official run only; no forced forecast seed |
| Evidence | Source, lineage, control checks, access | Never expose restricted source content |

**UI widgets do not gain independent ability to approve targets, book GL entries, amend closed actuals, transfer budgets or publish official forecasts.** Those are governed Work/Finance actions.

---

# 10. Deprecation and migration of the OLD Budgeting & FP&A module

## 10.1 Policy — explicitly deprecated

**Deprecated now in product design:** the legacy module's **entire screen/navigation layer and legacy dashboard architecture**. Keep legacy code behind an adapter until the new capabilities pass parity. The long-term destination is horizontal widget-first analytics + finance services + Work. It is **not** a coexistence strategy where both old and new FP&A dashboards remain first-class indefinitely.

**Not deleted or deprecated as business truth:** general-ledger readers, data contracts and bindings, finance/forecast/scenario engines, plan store, Work process templates W01–W07, historical audit and published versions. These move or remain behind stable service contracts and only then is the old presentation module retired.

**Persistent IDs:** historical `module_id = budgeting_fpa` remains resolvable in the audit and older process instances even after active navigation uses new modules. No mass rewrite of immutable ledger records. Introduce alias/compatibility mapping with regression tests and an explicit retirement mechanism in the module registry.

## 10.2 Presentation inventory — all legacy screens tracked

| Old route/component | New destination | Physical retirement gate |
|---|---|---|
| `/dashboards/planning`, `PlanningDashboard.tsx` and `BudgetTab.tsx` | Planning & Decision Intelligence widget composition and a dedicated budget planning work surface later | Budget edit, submissions, reconciliation and deep-link parity |
| `ForecastTab.tsx` | `FCST-01/02` shared widgets using existing `ForecastWidget` | Official forecast semantics, model inspector and no-data parity |
| `ScenariosTab.tsx` | `PLAN-03` Scenario Comparison/Target Studio later | Engine preview/save/constraints parity |
| `WorkforceTab.tsx` | `PLAN-06` specialized widget / Workforce process surface | HR permissions and position detail parity |
| `DriversTab.tsx` | `PLAN-02` Driver Library & Impact | Test/reset/record-change provenance parity |
| `/dashboards/budget-control`, `BudgetControl.tsx` | Performance & Control → Budget Control view / `CTRL-*` widgets later | PR/PO/GR/invoice reconciliation, transfers, controls parity |
| `/dashboards/actuals-variance`, `ActualsVariance.tsx` | Performance & Control → Diagnostics / `FIN-03`, `AI-01` | Case workflow, source drilldown and assigned explanations parity |
| `/dashboards/peer-benchmarking`, `PeerBenchmarking.tsx` | Optional Peer widget/specialized view | Human peer review, source provenance and eligibility parity |
| `frontend/components/fpa/Overview.tsx` and FP&A overview tiles | New Dashboard Overview/Widget Library cards | User-access catalog and preview parity |
| `frontend/components/fpa/DashboardFrame.tsx`, `Workbench.tsx` | Shared dashboard shell and widget inspector | Embedded tools moved out of dashboard body |
| `frontend/components/fpa/HomeBlocks.tsx` | Shared Home insight/task cards using widget/Work refs | Home actions and role scoping parity |
| `frontend/components/fpa/Wizard.tsx`, `WorkspacePanel.tsx` | Existing shared Projects/Work surfaces, adapted in later steps | W01–W07 launch/owner/approval/audit parity |
| `frontend/app/admin/fpa/page.tsx` | Finance settings + Widget Studio/Process/Agents Admin | Existing settings/approvals retained |
| Old FP&A `module.yaml` dashboard metadata, `fpa/tiles.py` catalog | Widget Registry templates and dashboard placements | Every old widget mapped, no broken client refs |
| `/api/fpa/*` and older programmatic clients | Finance domain API and compatibility bridge | Contract/schema consumer scan and regression tests |

**Specific danger:** `PackDashboard` dynamically mounts `FpaWorkbench` below FP&A dashboard tiles. Do not remove this workbench until its budget edits, controls, drivers, transfers and peer review have authorized replacement entry points. This is a **hard cutover blocker**, not a cosmetic issue.

## 10.3 Migration phases

**M0 — Inventory (this step):** enumerate all old widget IDs, dashboard IDs, custom dashboard placements, pinned chats, approved forecast widgets, Home cards, deep links, project/task references, API consumers, role settings and audit links. Record source/target and missing parity.

**M1 — Shadow registry (this step):** introduce new canonical definitions and adapters; preserve old UI and routes. Registry read results are compared with old tile results under identical user/scope/period/data-version conditions; no new official publication.

**M2 — Library beta (this step):** enable user Widget Library and Admin Widget Studio for selected tenants, use the same underlying providers, publish validated definitions and allow adding to *existing* custom dashboards without altering their math. Feature flags and kill switch.

**M3 — New dashboard UI (Step 08):** implement the two new analytical compositions, migrate personal saved layouts, convert legacy deep links to canonical widget+filter links, preserve history navigation.

**M4 — Work / Target integration (Steps 04–07, 09–10):** embed pinned widgets into baseline/target decisions, store reproducible references, link to Project audit and downstream work. Validate no data/approval split-brain.

**M5 — Cutover & physical retirement (Step 10):** after all specified workflows, user access, audit replay and role-based parity tests pass, remove old FPA screen routes/components and standalone dashboard metadata; retire old active module presentation. Keep a compatibility/archival reader for immutable historical IDs. Remove unused API endpoints only after consumer proof and explicit window.

**No permanent dual UI:** only one primary navigation destination per analytical question after M3; temporary old-route redirects have clear preservation of safe query context and fallback for historical records.

## 10.4 Canonical mapping and collisions

- Registry migration key: `tenant + module + legacy_dashboard + legacy_tile + source_type`; map to `logical_id + revision + default_config`.
- Legacy `kpis` is a composite: split or wrap as **a group placement of individual `FIN-01` KPI instances**; avoid one ambiguous global KPI definition.
- Where a single tile appears on multiple old dashboards, deduplicate to one canonical widget only if formulas, time basis, scope, source and statuses are verified equivalent.
- For unmatchable legacy AI/user/chat tiles preserve as private legacy instance with a visible `Migration required` status; never silently promote to official catalog.
- Keep original layout owner/shared status; migration should be idempotent, resumable, reversible, and output a per-instance mapping report.

## 10.5 Feature flags and rollback

Proposed flags: `WIDGET_REGISTRY_READ`, `WIDGET_LIBRARY_BETA`, `WIDGET_ADMIN_STUDIO`, `WIDGET_NEW_DASHBOARDS`, `FP_AND_A_LEGACY_NAV_DISABLED`. Names are proposals and must be reconciled with existing feature-flag conventions.

Rollback:
1. Disable new registry UI entry points and placements; leave existing dashboard routes intact.
2. Restore prior published definition pointer (never delete revision) or disable adapter feature flag.
3. Keep new metadata and audit events for investigation; no financial data destructive rollback.
4. Preserve old API and tenant bindings throughout migration.
5. After M5, archival/read-only historical links must remain resolvable even if active old UI is gone.

---

# 11. Dashboard composition and placement (contract only in Step 02)

## 11.1 Planned analytical destinations

- **Performance & Control** — headline financial metrics, trends, variance bridge, digital diagnostics; Budget Control as a secondary analytical view when budget is published.
- **Planning & Decision Intelligence** — financial targets, scenario comparisons, Driver Library & Impact, forecasts and budget planning, as relevant to the current business question.
- **Executive Review** — later management review composition, not required by Step 02.
- Peer widgets remain available as an optional specialized collection; do not lose existing peer review source controls.

The new layouts are not built in Step 02. Define `DashboardComposition` and placement renderer so Step 08 can build them from the same widget library.

## 11.2 Placement and responsiveness

- Max 4 KPI positions in the default top strip; 1 main analytics and 1 small AI insight in first row; <=2 compact support widgets beneath.
- Library may contain dozens of widgets; no rule that all render simultaneously.
- 12-column desktop grid reuses `DashboardGrid`; mobile single column; tablet adaptive. Some financial tables may scroll within their own region, never the entire page horizontally.
- Save `x,y,w,h`, density variant, display order, dashboard version. Header/company filters are context, not repeated within every widget except when scope differs.
- Moving/resizing a widget must not cause a backend recomputation of financial calculations or alter official versions.
- `WidgetPlacement` may reference `project_artifact` or `task_evidence` but a Project Space **does not** become a project analytics dashboard.

## 11.3 Widget context handoff

- `tenant`, `reader`, `entity/BU`, `period`, `currency`, `comparison`, `artifact/version` and `source hash` are normalized and validated, then passed from Dashboard → Inspector → Sidekick → Task/Project deep link.
- Carry only supported safe filter fields. When a filter cannot be retained, explicitly show what was reset.
- Deep link must be idempotent, access checked, and safe to open from a completed historic decision.
- No global `all` fallback if scope is missing; return typed `ACCESS_DENIED` or `NOT_READY`.

---

# 12. Roles, security, LLM and administrative responsibilities

## 12.1 Minimal personas for this step

| Persona | Widget rights |
|---|---|
| Head FP&A | Read authorized group widgets, create/share permitted views, propose widget improvements; **business gate override remains in Work**, never granted by widget service |
| FP&A Analyst | Search, preview, save personal, add to own dashboard, request publication |
| Controller | Read finance/control widgets and evidence; review financial correctness of new template where assigned |
| Budget Owner | Read only permitted BU/entity widgets and personal instances |
| Admin / Widget Publisher | Publish/revise/retire widget definitions and defaults; no implicit finance data access or business approval |

Sensitive `position` detail stays HR-restricted. Account and cost-center scope enforced server side for previews, cached results, sharing, exports, inspectors and embedded Task Cockpit content.

## 12.2 LLMs in this step

**No new production LLM agents implemented here.**

- Existing `finance_review` can provide grounded explanations for `AI-01` where the current `Analyse` path already supports it.
- Existing `work_preparer` can receive a pinned `WidgetResult` evidence ref later; Step 02 only defines typed evidence compatibility.
- Planned `Widget Composer` agent gets a **draft-only** schema and no publish permission. Its system prompt, agent registry and evals belong to Step 03.
- LLM outputs cannot change financial values, formulas, source versions, or SQL permissions. `AI` label appears only for genuine LLM explanations/ML predictions, not deterministic finance calculations.

## 12.3 Separation of duties

- Widget publisher can certify a *visualization definition* only when validated; it does not certify underlying datasets or approve business targets.
- Head FP&A has business approval/override of authorized FP&A gates per existing rules, but cannot override hard financial integrity, HR restrictions, tenant isolation or statutory SoD.
- A Widget Studio change must not silently change a pinned historical decision package: Work evidence pins exact definition/data/result hashes.

---

# 13. Test and verification plan

## 13.1 Test matrix — mandatory

| ID | Test | Expected result |
|---|---|---|
| WL-T01 | Register same logical widget twice with same revision | Conflict/idempotent same resource, no duplicate definitions |
| WL-T02 | Publish new revision while old decision pinned to prior revision | New dashboard can use new revision; historic decision resolves old one |
| WL-T03 | Invalid metric, unknown provider, invalid type, disallowed filter | Server validation rejects before run |
| WL-T04 | Personal saved instance, reload | Exact allowed configuration/layout restored |
| WL-T05 | Share restricted widget with unauthorized recipient | Denied and not discoverable to recipient |
| WL-T06 | Qarnet user queries Cedarline instance/result | 404/deny; never one tenant's data to another |
| WL-T07 | BU user manually requests another BU | Denied; cached result cannot bypass scope |
| WL-T08 | HR position salary via generic finance widget or preview | Denied unless explicit HR permission and approved view |
| WL-T09 | Legacy Pack financial value vs adapter, same metric/cutoff/scope | Equal numerical value (exact units; approved tolerance specified) |
| WL-T10 | FP&A provider balance/statement output vs adapter | Engine result identical, no hidden calculation in UI |
| WL-T11 | Forecast widget with no approved Qarnet model run | Honest empty state; never fabricated official forecast |
| WL-T12 | Model approved but outlook not officially authorized | Correct distinction displayed; no `OFFICIAL_FORECAST` without required approval |
| WL-T13 | Finance actuals cutoff 2026-10 | Nov–Dec 2026 not labeled closed actuals |
| WL-T14 | Metric definition revised, widget pinned to old revision | Decision replay stable; live widget reports new metric version correctly |
| WL-T15 | Dataset changes after cache populated | No stale result passed as current; provenance status correct |
| WL-T16 | AI-generated tile proposed as organization widget | Draft only, validation + publisher action required |
| WL-T17 | Source evidence link outside viewer permission | Denied, no content or metadata leak |
| WL-T18 | Widget used in Task Cockpit | Read-only pinned evidence; no backend financial mutation or approvals |
| WL-T19 | Retire widget used by completed project | Historic version inspectable or auditable fallback retains manifest |
| WL-T20 | Custom personal dashboard import from old Pack IDs | Deterministic idempotent mapping with report, no lost tiles |
| WL-T21 | Legacy `kpis` across dashboards | No logical ID collisions; appropriate metric splits/wrappers |
| WL-T22 | User rearranges/resizes tiles | Layout persists; backend finance results unchanged |
| WL-T23 | UI at 1440/1024/768/390 | No page horizontal overflow, accessible preview/inspector |
| WL-T24 | Keyboard/popup focus and Escape | Keyboard use, focus trap and return; charts remain navigable |
| WL-T25 | New registry feature flag disabled | Old dashboards render unchanged, no data loss |
| WL-T26 | User accesses disabled module | No listing, preview, cached result, export or embedded view |
| WL-T27 | Same widget across 2 dashboards | Metric and result provenance identical under same scope/version |
| WL-T28 | Qualifying financial figure from Step 01 missing | Explicit `NOT_READY`; no quiet fallback or placeholder 0 |
| WL-T29 | Performance and query budgets | Bounded execution; slow query returns typed error, no async runaway |
| WL-T30 | Publication race/duplicate click | One published revision pointer, append-only audit, no duplicate event |

## 13.2 Financial parity and result classification

- Compare *numeric and semantic* parity, not screenshots only: currency, scale, sign, fiscal period, cutoff, time_basis, scope, metric version, comparisons, control states, grouped totals, sources and labels.
- For pure finance engine outputs use the existing cent-level reconciliation tolerance documented by `docs/fpa/DESIGN.md`; for presentation-rounded output test display-scale equivalence without hiding underlying differences.
- If old tile is wrong or undocumented, don't copy its bug silently; produce a discrepancy record and get Finance owner signoff on a corrected new definition.
- Parity report needs source old route/tile, canonical widget, sampled scopes, data vintage, differences, pass/fail, owner and date.

## 13.3 Automation layers

- **Unit:** schema/registry/status transitions, duplicate IDs, filter validation, alias lookup, cache key, time/currency handling.
- **Integration:** provider result parity, Metric Registry, FP&A scoped adapter, forecast officialness, storage and migrations, Work evidence refs.
- **Security:** RBAC/ABAC, cross-tenant, HR, unauthorized sharing/export/inspector, cache poisoning, source permission changes.
- **E2E Playwright:** library search/save/add, widgets in custom dashboard, popup evidence, rearrange, permissions, no-data states, responsive breakpoints, migration alias redirects.
- **Nonregression:** Azirra and Sahra dashboards, Cedarline/Qarnet legacy screens and Work W01 flows remain usable while flags are off.

**Real test outcomes are not asserted by this document.** Repository tests/doc claims are starting evidence; runtime CI/Playwright/DB evidence must be captured after implementation.

---

# 14. Step 02 implementation plan, deliverables and cutover gates

## 14.1 Small vertical slices (still within Step 02)

| Slice | Output | Gate |
|---|---|---|
| S2-A | Code dependency inventory, canonical ID/legacy alias map | No missing old tile or consumer references |
| S2-B | Registry tables + Pydantic definition/revision/instance contracts + tests | Schema/RBAC/idempotency green |
| S2-C | Adapters for existing Pack + FP&A + forecast provider | Numeric/semantic parity green for sampled Qarnet/Cedarline and one legacy regression |
| S2-D | Widget Renderer & common Inspector | No independent calculations, same scope/hash/evidence |
| S2-E | User Widget Library (search/preview/save/use) | Real previews, permissions, responsive and no-data states |
| S2-F | Admin Widget Studio (draft/validate/publish/versions/usage) | Publisher audit, version diff, impact, rollback |
| S2-G | Legacy dashboard layout import + shadow mode | Idempotent mapping; flag-off rollback and no Work impact |
| S2-H | Integration tests / review evidence | All P0 and security tests plus complete impact report |

**Step 02 DOES NOT include:** final new Performance/Planning Dashboard pages, fully automated Decision Brief, agent/prompt configuration rollout, full target computation, ontology write-back or business process closure. These are later specs. Do not use this step's completion to hide unfinished functionality.

## 14.2 Required files in the repository after implementation

1. `docs/widgets/WIDGET_REGISTRY_CONTRACT.md` — canonical schemas, statuses and provider rules.
2. `docs/widgets/WIDGET_LIBRARY_UX.md` — screens, inspector variants, responsive/accessibility contracts.
3. `docs/widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md` — exact old tile/route → new widget mapping, consumers and state.
4. `docs/widgets/WIDGET_PARITY_REPORT.md` — old/new numeric, semantic and scope results; failures and proof.
5. `docs/widgets/WIDGET_SECURITY_TEST_REPORT.md` — org, BU, HR, sharing, cache and embedded results.
6. Registry/Alembic migration, authorized APIs, shared React components, automated tests and flags.
7. A reviewed ADR selecting stable registry ID, revision semantics, archive strategy and result data policy.

## 14.3 Exit gate before Step 03

- [ ] Every Step 02 P0 registry, provider and inspector feature works behind flag.
- [ ] Core legacy-to-canonical mapping is complete, including repeated tile IDs and saved personal layouts.
- [ ] Widget outputs never invent finance data and always carry source/status/version metadata.
- [ ] Security/tenant/HR tests pass, including cached and embedded access.
- [ ] Qarnet and Cedarline parity tested against data available in the environment; unavailable data marked not verified.
- [ ] `ForecastWidget` reused; no artificial official forecast to make demo pretty.
- [ ] Admin Studio can create/validate/publish/retire revisions with audit; ordinary user cannot publish without permission.
- [ ] Legacy Budgeting & FP&A presentation is formally flagged **DEPRECATED** in design and migration inventory; old routes still work during transition.
- [ ] Zero destructive change to Work, FP&A planning store, finance engines or historical audit.
- [ ] Feature flag rollback and restart test show legacy clients unaffected.

**Proceed to Step 03 (Agent Registry & Prompt Library) when this gate is documented, not merely when the Widget Library screen looks polished.**

---

# 15. HEALTHY REVIEW — explicit critical examination

## 15.1 Review methodology

Performed a source-based design review at the pinned repo commit, compared this spec with Step 01, examined shared tiles, custom dashboards, forecast publishing, FP&A provider and Work boundaries, and examined failure scenarios. **No running app was changed; no DB migration, CI or browser suite was executed in this review.** Where the source evidence ends, status is `NOT VERIFIED`.

## 15.2 Initial objections and corrective decisions

| ID | Severity | Critical concern | Correction in this reviewed spec | Residual status |
|---|---|---|---|---|
| R-01 | **Critical** | Replacing the entire `budgeting_fpa` module breaks Work `module_id`, data binding, W01 and historic audit | Deprecate UI first; stable alias and phased physical retirement only after gates | **Open dependency proof** |
| R-02 | **Critical** | Widget cache/share can expose restricted BU or HR data | Tenant + entitlement/version cache key, server-side checks per access, deny on sharing | **Needs tests** |
| R-03 | **Critical** | Same tile ID reused by multiple legacy dashboards | Namespaced import aliases; canonical IDs deduplicated only after semantic parity | **Needs migration run** |
| R-04 | **Critical** | Official forecast hallucinated when demo tenant has no approved run | `NOT_READY`, preserve approved-model vs official-outlook semantics, no fake seed | **Needs live data check** |
| R-05 | **High** | Plan/forecast and actuals timebases mixed | Explicit `value_class`, cutoff, time_basis, approved version and per-series status | **Needs parity tests** |
| R-06 | **High** | Turning chart widgets into editors enables unintended finance writes | Widget is analytical/preview; finance mutations only via governed Work/Finance APIs | **Contract fixed** |
| R-07 | **High** | Library becomes a second metric registry with divergent EBITDA | Metric refs and existing finance-engine outputs only; publisher cannot edit financial formula in widget | **Needs validation tests** |
| R-08 | **High** | Too many widgets and dashboards in Step 02 recreates scope creep | 12 definitions, only P0 adapters and Library/Studio; final dashboards are Step 08 | **Scope fixed** |
| R-09 | **High** | Old `FpaWorkbench` contains actual editing tools, not just visual presentation | Keep until replacement workflow actions exist; hard cutover gate | **Open for later steps** |
| R-10 | **High** | Widget results become unmanaged unofficial finance facts | No new finance fact store; reference authoritative Data Product/Planning Store; evidence manifest | **Architecture fixed** |
| R-11 | **High** | AI-created widgets can execute arbitrary query or publish themselves | Draft-only, registered metrics/allowlisted providers, no raw SQL or direct publish | **Needs security tests** |
| R-12 | **High** | Legacy redirects destroy historic user-filter/snapshot context | Typed query migration + pinned historic refs + safe fallback | **Needs E2E proof** |
| R-13 | **Medium** | Recomputing on layout move causes inconsistent results/cost | Stateless renderer, placements separate from result evaluation | **Contract fixed** |
| R-14 | **Medium** | Dagster events used as proof of finance readiness without validation | Depend on Step 01 certified Data Product status and source hash; never equate pipeline success with finance certification | **Needs Step 01** |
| R-15 | **Medium** | User wants deprecation, but spec indefinitely retains old module screens | Explicit M5 physical retirement after parity, with exit gate; old nav disabled at cutover | **Commitment recorded** |
| R-16 | **Medium** | Library presents every specialized widget on one dashboard and gets overcrowded | Widget categories, saved placements, small default compositions, inspector depth | **UX fixed** |

## 15.3 Review verdict

- **PASS — coherent architecture:** shared finance calculation authority, widget-first objects, no project mission dashboard.
- **PASS — scope discipline:** Step 02 does not replace entire budgeting processes, does not fabricate FY2026 outlook and does not build the agent prompt library prematurely.
- **PASS — intentional deprecation:** the old Budgeting & FP&A UI and navigation are explicitly on a retirement path; not protected indefinitely as separate official products.
- **CONDITIONAL — implementation readiness:** actual Qarnet/Cedarline data readiness, widget provider availability, tenancy and migration parity must be established by implementation tests.
- **NO-GO for deleting legacy screens in Step 02:** old interactive finance workbench is still a consumer of critical business actions. Deletion occurs after Step 08/10 replacement acceptance, not earlier.

**Owner-review questions (not blockers for drafting this spec):**

1. Does the first roll-out expose the Widget Library in main navigation or only inside Dashboard edit mode? Recommended: visible for analysts/admins, hidden for narrowly scoped owners unless they need it.
2. Should organization Widget Publisher approval use one approver or four-eyes? Recommended: inherit existing approval policy; no new unconditional privilege.
3. Are archived decision widget results permitted as static visual snapshots? Recommended: preserve immutable evidence hashes and, where allowed, scoped renderable snapshots; never ignore revoked data ACLs.

---

# 16. Source references, scope and next-step handoff

**Repository files inspected:**

- `frontend/components/packs/DashboardGrid.tsx`, `CustomDashboard.tsx`, `PackDashboard.tsx`, `tiles.tsx`, `PackAnalysis.tsx`, `DashboardsAdmin.tsx`, `AllDashboards.tsx`.
- `frontend/components/predict/ForecastWidget.tsx`, `WidgetStudio.tsx`.
- `auto_ontology/server/packs/dashboards.py`, `auto_ontology/server/fpa/tiles.py`, `data.py`, `scenarios.py`.
- `modules/budgeting_fpa/module.yaml`, `data/contract.yaml`, `docs/fpa/DESIGN.md`, `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`.
- `auto_ontology/server/metrics/`, `auto_ontology/server/work/`, FP&A screen/route directories and Step 01 reviewed spec.

**Reference repository:** <https://github.com/ayoubse/Agentic-AI-over-BI>. All functional status claims above concern inspected source, not verified deployment behavior. Re-check current head and relevant file diff before applying implementation if the repository advances.

**Next single-step document:** Step 03 — **Agent Registry, Prompt Library & LLM Capability Contracts**. It should assign each pre-work function to a minimal number of agents, use existing `work_preparer` and `workflow_review` where possible, and require evidence-grounded tool outputs. Do not start Step 04/05 Baseline & Target Processing until current data readiness is confirmed; those will receive their own detailed, critical reviewed specs.
