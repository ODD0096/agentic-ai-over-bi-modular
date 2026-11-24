# Widget Registry contract (Step 02)

Status: built on branch `feat/pp-widgets` (12–13 Nov 2026). Spec: `FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md`.
Decisions: [ADR-widget-registry.md](ADR-widget-registry.md). Code: `auto_ontology/server/widgets/`.

A widget is a governed, versioned analytic unit. A dashboard is a layout of widgets; it owns no calculation.

## 1. Four objects (§4.1)

| Object | Where | Identity | Rule |
|---|---|---|---|
| **Definition** | `widget_definition` + shipped templates | `(tenant_id, logical_id)`, e.g. `FIN-02` | logical id immutable; pattern `^[A-Z][A-Z0-9]{1,7}-[0-9]{2,3}$` |
| **Revision** | template rev 1 in `templates/canonical.yaml`; rev ≥ 2 in `widget_revision` | `(tenant_id, logical_id, revision)`, integer, strictly increasing | content + `content_hash` (sha256 of the canonical JSON) immutable (trigger); never deleted |
| **Instance** | `widget_instance` | `(tenant_id, instance_id uuid)` | only values declared by the revision's `filter_schema`; private by default; `source_policy` `latest_authorized` or `pin_versions` |
| **Placement** | `widget_placement` (+ tile reference in `user_dashboard.tiles`) | `(tenant_id, placement_id uuid)` | host `user_dashboard` (P0); `project_artifact`, `task_evidence` in the contract only |
| **Result** | computed, never stored as a fact | `result_hash` | typed status, value class per series, cutoff, versions, evidence |

Related tables: `widget_dependency` (provider, metric, data product, refresh refs per revision), `widget_validation`
(validator version, checks, sample scope), `widget_instance_share`, `widget_legacy_alias`, `widget_audit_event`
(append-only, hash-chained per tenant, `UNIQUE (tenant_id, idempotency_key)`).

## 2. Definition fields (§4.2) — `schemas.WidgetDefinition`

`logical_id, display_name, description, business_question, category` (financial_kpi | performance | planning |
ai_insight | financial_model | control_evidence), `module_namespace` (finance | shared), `requires_module`,
`provider {kind, ref}`, `visualization {kind, variants, options}`, `required_metric_refs [{metric_id, version}]`,
`required_data_product_refs`, `dimensions`, `filter_schema {name: {type, label, values, default, required}}`,
`time_basis`, `currency_policy`, `status_policy {value_classes}`, `inspector_contract {id, tabs}`,
`allowed_placements`, `permission_policy {require, hr_restricted, enforce_on_server}`, `owner`, `ai_label_policy`,
`refresh_dependencies`, `max_runtime_ms` (≤ 30 000), `max_rows` (≤ 5 000), `cache_policy {ttl_s}`,
`deprecation_aliases`, `tags`, `synonyms`, `release`.

Every model forbids unknown keys (`extra="forbid"`), so `sql`, `html`, `prompt`, `tenant_id` cannot be smuggled in.
Filter names are a closed vocabulary: `view, kpi, entity, unit, period, comparison, currency, version, metrics,
forecast_spec_id`. No secret or connection string is stored in any widget object.

## 3. Providers (§8.4) — a closed allowlist (`providers/__init__.py`)

| ref | kind | Wraps | Serves |
|---|---|---|---|
| `fpa.kpi` | finance_view | `fpa/tiles.py` KPI rows (one row of a composite `kpis` tile) + metric registry reconciliation | FIN-01 |
| `fpa.trend` | finance_view | `fpa/tiles.py` line tiles; view `official_forecast` → `forecast.official` | FIN-02 |
| `fpa.variance` | finance_view | EBITDA bridge, open variance cases | FIN-03 |
| `fpa.contribution` | finance_view | EBITDA by BU, available budget by BU | FIN-04 |
| `fpa.scenarios` | finance_view | saved scenarios on the working forecast (kept allowlisted; no template uses it since spec 01) | — |
| `simulation.drivers` | derived_server_result | Scenario Simulation driver catalog on the active frozen baseline (BOUND / UNBOUND) | PLAN-02 |
| `simulation.compare` | derived_server_result | scenario revisions vs the frozen baseline, keyed by id (`docs/scenario/SCENARIO_ENGINE_CONTRACT.md`) | PLAN-03 |
| `simulation.sensitivity` | derived_server_result | latest one-way sensitivity run on the active baseline | RISK-01 |
| `forecast.official` | forecast_run | official PI run **and** released outlook (W02 G4), else NOT_READY | FIN-02 view `official_forecast` |
| `evidence.metrics` | derived_server_result | metric registry definitions in force | GOV-01 |
| `analysis.diagnostics` | derived_server_result | NOT_READY until the Step 03 agent | AI-01 (draft) |
| `targets.comparison` | derived_server_result | headline targets of the latest target package vs the prior approved budget / prior-year actual (Step 06, `docs/targets/TARGET_CONTRACT.md`) | PLAN-01 |
| `targets.allocation` | derived_server_result | one target of the latest package allocated to the business units (Step 06) | PLAN-04 |
| `contract.only` | contract_only | NOT_READY with the delivering step | FIN-05, AI-02 (drafts) |

No provider runs SQL from a definition, imports a module path from a definition or takes a prompt. The FP&A adapter
calls the legacy dashboard reader exactly as the dashboard engine did (`tiles.tiles(tenant, reader, dash, values)`),
so it adds no arithmetic; the metric provider uses `metrics/compiler.compile_sql` (the approved version in force) and
`packs/tenantdb.query` (read-only). Text-to-SQL is never reachable from a widget.

## 4. Result (§4.4) — `schemas.WidgetResult`

`tenant_id, instance_id, logical_id, resolved_definition_revision, definition_hash, resolved_scope, config, as_of,
actuals_cutoff, currency, amount_scale, time_basis, data_product_versions, metric_versions, forecast_run_ref,
plan_artifact_ref, engine_version, result_hash, evidence_refs, control_status {state, findings}, data_status,
value_class, series [{name, value_class}], rows, render, title, subtitle, reason, limitations, provenance_tier,
refreshed_at, served_from_cache, lifecycle`.

- `data_status`: READY, QUALIFIED (figures with disclosed limits: draft/simulated series, a finding), NOT_READY
  (dependency or artifact missing), STALE (reserved; no data event feed yet — Step 09), ERROR (typed, e.g. budget
  exceeded), ACCESS_DENIED, EMPTY (nothing in the reader's scope). Without READY/QUALIFIED there are **no rows**.
- `value_class` per series: ACTUAL, APPROVED_BUDGET, APPROVED_TARGET (a target set approved at G1, Step 06; never a
  budget), OFFICIAL_FORECAST, DRAFT, SIMULATION, CALCULATED, AI_EXPLANATION.
  A working forecast whose plan is `draft` is DRAFT; only an approved/published forecast version is OFFICIAL_FORECAST.
- Guard on every result (`execute.guard`): rows labelled ACTUAL after the last closed month are removed from the actual
  series and reported (`ACTUAL_AFTER_CUTOFF`); a series class outside the definition's `status_policy` is a finding; the
  row budget is applied and said.
- Provenance tier `warehouse-seeded` (Step 01) is carried and shown; nothing is called certified.

## 5. Lifecycle and authority (§7, §12)

`draft → validated → published → superseded | retired`; rollback re-publishes an earlier published revision.

| Action | Who | Guards |
|---|---|---|
| draft definition / revision | org admin, Head of FP&A, FP&A analyst | idempotency key (same key + other body → 409); `logical_id` unique; shipped/reserved ids refused |
| AI draft (WL-09) `POST /definitions/drafts/ai` | an editor on whose behalf the agent proposes | stored `origin=ai_draft`, `created_by_type=agent`; never published by an agent or by the person it was drafted for |
| validate | editors | validators + live preview in the validator's own scope; a passing draft becomes `validated` |
| publish | org admin (widget publisher) | revision `validated`, `expected_hash` = content hash, reason ≥ 5 chars, four eyes (`WIDGET_PUBLISH_FOUR_EYES`, default on): not the author; pointer moved under `SELECT … FOR UPDATE`; duplicate idempotency key → same event |
| retire / rollback | org admin | reason; impact counted; pinned instances keep resolving; no rewrite or delete |

A platform administrator gets no implicit finance data: results always run in the reader's own FP&A scope.

## 6. Access, scope and cache (§8.3–8.5)

- Tenant from the authenticated scope only (`request.state.tenant_scope`); a `tenant_id` in a body is a 422.
- Read a definition = module on + every `permission_policy.require` permission (+ `fpa:hr:detail` if HR-restricted).
  Hidden definitions are absent from search, counts and by-id reads (404).
- FP&A adapter, every call: module on, `fpa:read`, non-empty `fpa_scope`, legacy dashboard audience, entity/BU inside the
  scope (else ACCESS_DENIED — never widened, never silently emptied).
- Cache key = sha256 of `tenant | entitlement digest (permissions, roles, FP&A scope) | logical id | revision |
  definition hash | config digest | entity/unit | period | view/kpi | currency | provider source versions (cutoff, plan
  versions, binding hash, metric versions, forecast runs, released outlook) | validator version`. The access check runs
  before the cache. ACCESS_DENIED and ERROR are never cached. Publish/retire/rollback invalidate the tenant's entries.
- Sharing: a separate operation; the recipient must be a member, able to read the definition, hold an FP&A scope and
  cover the configured entity/BU; their result is computed in their own scope. Sharing a dashboard does not share a
  private instance on it.

## 7. API (`/api/widgets`, mounted with the tenant scope dependency)

| Method | Route | |
|---|---|---|
| GET | `/definitions?q=&category=&page=&page_size=` | library search (published, readable) |
| GET | `/definitions/{id}` | one published definition |
| GET | `/reserved` | reserved catalog (manifest) |
| GET | `/scope-options` | the reader's own entities and BUs |
| POST | `/preview` | `{logical_id, revision?, config}` → result |
| GET/POST | `/instances` | list / save (`idempotency_key`) |
| GET/PATCH | `/instances/{id}` | read / change (`expected_version`) |
| POST | `/instances/{id}/share` | `{recipient_user_id}` |
| GET | `/instances/{id}/result` | result in the reader's scope |
| GET/POST | `/placements` | list / add to own dashboard (`idempotency_key`) |
| PATCH/DELETE | `/placements/{id}` | move/resize (`expected_version`; layout only) / remove |
| GET | `/admin/definitions` | registry overview (editors) |
| POST | `/definitions`, `/definitions/drafts/ai`, `/definitions/{id}/revisions` | drafts |
| GET | `/definitions/{id}/revisions`, `/diff?a=&b=`, `/usage`, `/audit` | studio |
| POST | `/definitions/{id}/validate`, `/publish`, `/retire`, `/rollback` | lifecycle |
| GET | `/migrations/legacy-map` | generated alias map |
| POST | `/migrations/legacy-import` | shadow import `{apply}` (publisher) |
| GET | `/migrations/legacy-parity` | live parity in the publisher's own scope |

Idempotency keys and expected versions travel in the JSON body (the Next.js relay forwards bodies, not custom headers).

## 8. Feature flag and rollback (§10.5)

`WIDGET_REGISTRY` (server env, default **on** in this branch): off → every `/api/widgets` route answers 404, a widget
tile on a personal dashboard says "The widget registry is switched off.", and an organisation without curated
dashboards gets the old 404 again. `FF_LEGACY_FPA_UI` is independent and untouched. Rollback of a definition = publish
pointer back (`/rollback`), never a delete. The tables stay (metadata only) for investigation.

The spec's proposed flag split (`WIDGET_REGISTRY_READ`, `WIDGET_LIBRARY_BETA`, `WIDGET_ADMIN_STUDIO`,
`WIDGET_NEW_DASHBOARDS`, `FP_AND_A_LEGACY_NAV_DISABLED`) is **NOT DONE**: one flag keeps P0 simple; the nav entries are
not hidden by the flag (the page then shows its "not found" message).
