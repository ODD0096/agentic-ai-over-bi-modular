# Scenario Simulation Engine — implementation contract (spec 01)

Status: 13 Nov 2026, branch `feat/pp-scenario` (from `feat/pp-w01` `bb3d18b4`). Implements the P0 slices SIM-A … SIM-I of
`FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md` as far as the closure table says
([SCENARIO_CLOSURE.md](SCENARIO_CLOSURE.md)); tests and counts: [SCENARIO_TEST_REPORT.md](SCENARIO_TEST_REPORT.md).

**A simulation is never an actual, an official forecast, an outlook, a target or a budget.** Every result carries
`value_class: SIMULATION`, `is_official_forecast: false`, `is_approved_target: false`. Nothing here writes actuals,
plan values, approved artifacts or closed periods. Decision Optimization is not part of this release: there is no
optimiser route in `/api/simulation/v1` (the legacy `/api/fpa/scenarios/optimise` is untouched and out of scope).

## 1. Where it lives

| Part | Path | Role |
|---|---|---|
| Baseline resolver | `auto_ontology/server/simulation/baseline.py` | Freeze an explicitly chosen forecast/outlook version into an immutable engine input with coverage, basis, status, limitations |
| Drivers | `auto_ontology/server/simulation/drivers.py` | Catalog with BOUND/UNBOUND, units, ranges; adjustment validation; temporal profiles → ordered engine deltas |
| Façade | `auto_ontology/server/simulation/service.py` | Scope, revisions, runs, compare, sensitivity, stress, Monte Carlo, selection, audit, stale detection |
| API | `auto_ontology/server/simulation/router.py` | `/api/simulation/v1/*` (mounted with the organisation scope dependency) |
| Store | `auto_ontology/server/simulation/store.py` | Additive DDL (platform-store pattern, no Alembic) |
| Agent inputs | `auto_ontology/server/simulation/agent.py`, `scenario_challenger_prompt.md` | Draft prompt revision; deterministic challenge pack |
| Flag | `auto_ontology/server/simulation/flags.py` | `FF_SIMULATION_V1` (default on; `0` = rollback) |
| Widgets | `auto_ontology/server/widgets/providers/simulation.py`, `templates/canonical.yaml` | PLAN-02, PLAN-03, RISK-01 |
| UI | `frontend/components/simulation/SimulationPanel.tsx`, `frontend/types/simulation.ts` | Scenario Inspector in the widget pop-up |

The arithmetic is the existing engine's (`modules/budgeting_fpa/engine/{statements,scenario,sensitivity,montecarlo}.py`);
the façade adds only the **reporting window** (§3) and never a formula of its own. Parity tests prove the façade equals
`scenario.preview`, `sensitivity.one_way`, `sensitivity.two_way` and `montecarlo.monte_carlo` exactly when the window
is the whole calculation window.

## 2. The baseline (SIM-B)

`POST /api/simulation/v1/baselines {plan_id, fiscal_year=2027, project_id?}` — the version is **always named by the
person** (`GET …/baselines/candidates` lists forecast/outlook versions; none is preselected). The resolver:

1. reads the cutoff (`fiscal_period` max closed through the binding) and refuses a fiscal year with closed months
   (`422 FY_HAS_CLOSED_MONTHS`);
2. sets the **calculation window** cutoff+1 … Dec FY (cutoff 2026-10, FY2027: 2026-11 … 2027-12, 14 months) and the
   **reported months** Jan–Dec FY;
3. measures the months the version covers **for every entity** (revenue path, `cogs_pct`, `other_opex`, `dso/dio/dpo`,
   any optional driver it carries, workforce rows) — the longest unbroken run from the cutoff. Nothing is zero-filled
   or carried forward;
4. trims the model builder's input (`fpa/model.build_input`) to the covered months, runs the engine once, stores the
   input as JSON with its hash (`fpa_simulation_baseline.engine_input`, `base_hash`);
5. states basis and status.

| Field | Meaning |
|---|---|
| `basis` | `APPROVED_OUTLOOK` only for an approved/published **outlook** version while forecast readiness reports a released outlook **and** at least one official Predictive Intelligence run; else `QUALIFIED_PLANNING_BRIDGE` (label "Working estimate · Not approved") |
| `status` | `BLOCKED` (a blocker), `VALIDATED` (no limitation), else `QUALIFIED` |
| `coverage` | `COMPLETE` (all 12 FY months), `PARTIAL` (FY months missing: listed in `missing_reported`), `NONE` |
| blockers | `BRIDGE_MISSING` (a month between cutoff and FY start not covered), `FY_COVERAGE_GAP`, `OPENING_BS_MISSING`, `MISSING_INPUT` (e.g. treasury policy not set), `HARD_CONTROL_FAILED` (engine checks) |
| limitations | partial FY coverage, the bridge's draft status, uncertified actuals (provenance tier), absent opening lines read as 0 by the builder, group = sum of entities without intercompany eliminations |
| `source_fingerprint` | hash of base hash + plan (id, status, version) + settings version + metric versions + engine + cutoff + FY |
| `refs` | `closed_actuals_ref`, `bridge_ref`, `prediction_ref: null`, `outlook_readiness`, `calendar_ref`, `policy_version` |

Same content → same row (unique `content_hash`). A source change → a new fingerprint → `staleness().stale` and every
run on the old baseline reads `STALE`; the old row is never changed (append-only trigger).

**Qarnet today (evidence: `test_sim03_sim05…`):** `QUALIFIED`, `QUALIFIED_PLANNING_BRIDGE`, coverage `PARTIAL`,
calculated 2026-11 … 2027-10 (12 months), reported covered 2027-01 … 2027-10, missing 2027-11 and 2027-12 — the draft
forecasts stop at 2027-10 for every driver. FY2027 full-year totals and the Dec 2027 position are `UNAVAILABLE`; the
Jan–Oct 2027 values are shown under "Jan 2027–Oct 2027 (10 of 12 months of FY2027)". No FY2026 outlook exists
(readiness `NO_MODEL`).

## 3. Figures and the reporting window

KPI rows (registered metric where one exists): revenue, EBITDA, EBITDA margin (from totals), net profit, capex (CF
line), operating cash flow, closing cash, term debt, facility drawn, lowest month-end cash. Each row:
`{kpi, label, metric_ref, metric_version, basis: flow|stock|ratio|min, status: AVAILABLE|UNAVAILABLE, reason,
window_label, baseline:{fy, covered}, scenario:{fy, covered}, delta:{fy, covered}}`. Flows sum the FY's covered
months only (the bridge months are calculated, never summed into the FY); stocks read the FY's December (or are
UNAVAILABLE with the last covered month shown); ratios from totals. Constraints (cash floor per entity, facility
headroom, net debt/EBITDA, unfunded shortfall) are evaluated by the engine over the whole calculation window.

Engine validity (`engine_valid`: all tie-out checks PASS) and constraint feasibility (`constraint_feasible`) are
separate: a breaching scenario is a valid analysis (status `QUALIFIED`/`VALIDATED`) flagged infeasible.

## 4. Drivers (SIM-C)

`GET /api/simulation/v1/catalog/drivers?baseline_id=` — one row per register driver and engine field per entity:
`driver_ref, entity_id, business_name, physical_unit, unit_kind, section, metric_refs, affected_lines, source_ref,
owner_role, range{min,max}, binding_status BOUND|UNBOUND, unbound_reason, editable, methods, profiles,
effect_binding, baseline_values`. **BOUND** = the engine reads the driver for that entity in the frozen input
(`price`, `volume`, `revenue`, `cogs_pct`, `other_opex`, `dso/dio/dpo_days`, `inflation_pct`,
`scheduled_repayment`, workforce fields, `capex`). Qarnet's operational drivers (Brent, crude production, lifting
cost, gas volume/tariff, crack, throughput, marketing margin/volume) are **UNBOUND**: register-only, no formula path.

Adjustment (request item): `{driver_ref, entity_id|null, period_from, period_to?, method, value, unit?, profile?,
reason}`. Methods `SET_VALUE` (driver unit), `PCT_CHANGE` (relative %), `ABS_CHANGE` (driver unit; not on a %
driver), `PP_CHANGE` (percentage points; % drivers only). Profiles `PERMANENT` (one native engine delta),
`TEMPORARY` (to `period_to`, then the baseline value), `RAMP` (`ramp_months`), `STEPPED` (`steps:[{period,value}]`);
non-permanent profiles compile to one `new_value` delta per entity-month in chronological order (tested to give
exactly the target series). Adjustments apply in order, each on the previous result.

Refusals (422 unless noted): `UNKNOWN_DRIVER`, `UNBOUND` (+ `bound_drivers`, `next_action`), `UNKNOWN_ENTITY`,
`SCOPE_DENIED` (403), `GROUP_SCOPE_REQUIRED` (403; `entity_id: null` needs a group-wide scope and is audited as
`group_wide`), `CLOSED_PERIOD`, `OUT_OF_HORIZON`, `UNIT_MISMATCH`, `OUT_OF_RANGE` (per entity's register range),
`NONFINITE_VALUE`, `INVALID_PROFILE`, `UNKNOWN_METHOD`, `UNKNOWN_FIELD`, `TOO_MANY_ADJUSTMENTS`.

## 5. API (`/api/simulation/v1`)

| Method | Path | Authority | Writes |
|---|---|---|---|
| GET | `/state` | signed member | — |
| GET | `/baselines/candidates` | `fpa:read` + scope | — |
| GET | `/baselines` | `fpa:read` + scope | — |
| POST | `/baselines` | `fpa:scenario:preview` | baseline row + ledger event |
| GET | `/baselines/{id}` | `fpa:read` | — (adds `staleness`) |
| GET | `/catalog/drivers?baseline_id=` | `fpa:read` | — |
| GET | `/scenarios?project_id=&baseline_id=` | `fpa:read` | — |
| POST | `/scenarios` | `fpa:scenario:save` | `fpa_scenario` + revision 1 + event (idempotent) |
| POST | `/scenarios/{id}/revisions` | `fpa:scenario:save` | revision n+1 (`expected_revision`, 409 `REVISION_CONFLICT`; rebase needs `confirm_rebase`) |
| POST | `/scenarios/{id}/preview`, `/preview` | `fpa:scenario:preview` | nothing (pure calculation) |
| POST | `/scenarios/{id}/runs` | `fpa:scenario:preview` | WHAT_IF run + event (idempotent) |
| GET | `/runs/{id}`, `/runs/{id}/evidence` | `fpa:read` (analysis runs: group scope) | — |
| POST | `/scenarios/compare` | `fpa:read` | — (409 `NOT_COMPARABLE` across baselines) |
| POST | `/sensitivity` (ONE_WAY, TWO_WAY ≤ 11×11), `/stress` (≤ 8 shocks), `/monte-carlo` | `fpa:scenario:preview` + group scope | run + event (idempotent) |
| POST | `/scenarios/{id}/rebase-preview` | `fpa:scenario:preview` | nothing |
| POST | `/scenarios/{id}/select-for-target` | `fpa:scenario:save` + group scope | selection (CANDIDATE) + event |
| GET | `/projects/{id}/activity` | project visible | — |
| POST | `/challenge` | `fpa:scenario:preview` + group scope | ledger event (system actor, on behalf of the person) |
| POST | `/agents/scenario-challenger/prompt-draft` | organisation administrator | prompt draft revision |

Bodies forbid extra fields: `tenant_id`, `roles`, `is_approved`, `official`, `engine`, `sql`, `owner_id` → 422.
Mutations need `idempotency_key` (8–120 chars): same key + same request → the first response (`replayed: true`);
same key + different request → 409 `IDEMPOTENCY_CONFLICT`; a lost race reads the winner's response.

Monte Carlo quotas (synchronous, bounded — **no worker queue in this release**): iterations ≤ min(Admin
`max_monte_carlo_iterations`, engine 20,000) (`ITERATION_CAP`); estimated runtime ≤ 90 s from a measured engine run
(`ITERATION_BUDGET` with `max_iterations`); one run per organisation at a time and two platform-wide (429 `BUSY`);
≤ 60,000 iterations per organisation per hour (429 `QUOTA_EXCEEDED`). Distributions only on BOUND drivers; correlation
validated by the engine (`INVALID_DISTRIBUTION` with the reason; singular PSD → eigen method reported). The result
carries seed, versions (engine, numpy, python), `prob_cash_floor_breach` (calculation window) and
`prob_cash_floor_breach_window` (FY covered months) and the interpretation: percentiles of simulated outcomes, not
confidence intervals.

## 6. Storage (platform store, additive)

`fpa_simulation_baseline` (append-only) · `fpa_scenario` + columns `project_id, baseline_id, sim_kind,
current_revision, archived_at` (identity; legacy columns mirror the current revision) · `fpa_scenario_revision`
(append-only: baseline, base hash, ordered deltas, normalised adjustments, branch/revision hash, parent,
`rebased_from_baseline`, `group_wide`, rationale, author) · `fpa_scenario_run` + columns `revision, baseline_id, mode,
run_status, base_hash, branch_hash, seed, idempotency_key, request_hash, error_code, source_fingerprint, versions,
project_id` (append-only as before) · `fpa_scenario_selection` (append-only, CANDIDATE) · `fpa_simulation_request`
(append-only idempotency). Kind mapping: CONSERVATIVE→downside, STRETCH→upside, BASE→base, CUSTOM→custom.

Run status: recorded `VALIDATED | QUALIFIED | BLOCKED | FAILED`; read as `STALE` when the baseline's sources or the
engine version changed (the recorded status and result stay). Results are stored whole and **projected per reader on
every read**.

## 7. Scope (§12)

Group-wide FP&A scope: everything. Entity scope: only its entities (no group figure, no group constraint, no other
entity's changed driver; a group-wide or other-entity scenario is 404). Business-unit-only scope: 403
`SCOPE_GRANULARITY` (the engine has no BU split; no figure is widened or guessed). Sensitivity, stress, Monte Carlo,
challenge and target selection need a group-wide scope (group KPIs). Another organisation's ids → 404.

## 8. Audit, Project Space, refresh

Ledger events (`work_event`, origin `simulation`, payload `project` when the scenario belongs to one):
`simulation_baseline_resolved`, `simulation_scenario_created`, `simulation_revision_created`,
`simulation_run_recorded` / `simulation_run_failed`, `simulation_scenario_selected`, `simulation_challenge_prepared`.
The first three business events and the selection are in the Project Space timeline (`projects/service.BUSINESS`);
Artifacts & Evidence lists each selection as a `scenario_selection` reference (scenario@revision, run, baseline,
result hash, "draft candidate (simulation, not approved)"). Widget caches key on the provider's versions (active
baseline, base hash, run and revision counts) and re-check access on every read; layout changes never run anything.

## 9. Widgets and UI (SIM-G)

| Widget | Provider | Shows |
|---|---|---|
| PLAN-02 Driver Library & Impact | `simulation.drivers` | bound (or all) drivers of the active baseline: value, unit, range, binding, metrics moved |
| PLAN-03 Scenario Comparison | `simulation.compare` | each visible scenario's current revision vs the baseline (bars with the baseline tick), FY window label |
| RISK-01 Sensitivity / Tornado | `simulation.sensitivity` | the latest one-way run on the active baseline (±shock per driver) |

Active baseline = the baseline of the most recent revision or run, else the most recently frozen one (never a
blocked one). The legacy tile `planning:scenario_ebitda` maps to PLAN-03 as `MAPPED_CORRECTED` (deliberately
different figures: the legacy tile used the newest working draft, names and 12 forward months).

The **Scenario Inspector** (`SimulationPanel`) opens inside the widget's centered glass pop-up (Widget Library preview
and dashboard tile): header chips (baseline label, actuals cutoff, FY coverage, status, stale, "Simulation · not an
approved forecast"), baseline picker + "Freeze baseline" from an explicitly chosen version, tabs **Financial impact**
(ID-keyed comparison table), **Assumptions & drivers** (catalog, change form with temporary profile, preview, save as
scenario / new revision with rationale), **Risks & evidence** (sensitivity, seeded Monte Carlo, checks, hashes), and
**Prepare for target review** (records a run and a CANDIDATE selection in the chosen project). No approve/publish
control exists.

## 10. Agent (SIM-H)

`ff.fpa.scenario_challenger` stays `draft`/P1 with authority read/propose. `POST …/agents/scenario-challenger/prompt-draft`
creates the spec §10.2 prompt (with the assumption-assistant and narrator as skills) as an immutable **draft**
revision of `budgeting_fpa/ff_scenario_challenger` in the prompt library; activation keeps the library's evaluation
and four-eyes rules. `POST …/challenge` builds the deterministic challenge pack: one evidence item per engine figure,
claims citing them, checked by `ai_governance.guards.verify_result`; rule findings; `recommendation_or_null: null`
whenever the baseline is not VALIDATED. No language model runs; no number is produced by a model.

## 11. Legacy fixes (§1.1 hazards)

`auto_ontology/server/fpa/scenarios.py`: `_scenario_input` reruns a saved branch on its own `base_plan_id` and
refuses a changed base (409 `STALE_VERSION`) instead of using the current working plan; `compare` keys by scenario id
(labels separate; stale branches listed in `stale`, not ranked); the Monte Carlo run summary stores
`prob_cash_floor_breach`, `breach_count`, `iterations`, `seed` (was the non-existent `probability_floor_breach`).

## 12. Rollback

`FF_SIMULATION_V1=0`: every `/api/simulation/v1` route answers 503 `NOT_ENABLED` (`/state` says `ROLLED_BACK`), the
three providers return NOT_READY, the legacy `/api/fpa` scenario services keep working. Data stays. Reverting the
branch leaves the additive columns and tables in place (nullable, unused by legacy code).

---

## M7 multi-metric and cross-dashboard product integration — 22 Nov 2026 (DESIGN ONLY)

This section **does not change the existing SIM-A…SIM-I engine contract or announce a deployed feature**. The M7 product direction is documented in [M7 Decision Intelligence](M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md) and the [metric inventory](M7_METRIC_FORECAST_INVENTORY.md). The UX lives **inside the existing Budgeting & FP&A dashboards**: [cross-dashboard map](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md). Its commercial narrative lives in [M7 GTM deck outline](../product/M7_GTM_DECK_OUTLINE.md).

- **Multi-metric scenario output:** one pinned baseline and one immutable scenario revision/run produce many **financial output lines** from the same Three-Statement Engine calculation. Metric multi-selection is a proposed UI/read facade extension, not multiple independent ML forecasts.
- **Model-predicted metrics are separate:** Predictive Intelligence owns per-spec trained forecasts, versioning, backtest/interval evidence and approval. Forecast & Outlook is the primary location for selecting and inspecting multiple model forecasts. An approved predictive run is not automatically the released FP&A outlook.
- **Driver impact is contextual:** reuse the Scenario Inspector, Predictor's SHAP/driver timeline, financial bridges and lineage from **Forecast & Outlook, Performance & Variance, Scenario Planning and Target Recommendations**. Do not create a separate Driver Impact dashboard.
- **Scenario Planning UI:** embed Compare / Optimize / Risk, Monitoring & Outcomes (retain the approved compact finance-screen reference) and FY+1 draft target report within the **existing `fpa-scenarios`** cockpit. WS6 remains distinct for human-controlled decision evidence and the CFO gate.
- **Target recommendations:** Conservative / Recommended / Stretch are a **new policy to implement**, not an existing complete target generator. Proposals must reference the accepted baseline, scenario/optimization evidence, restrictions and versioned metrics; the existing `pp_targets_fy` Head of FP&A G1 approves only target packages for budget submissions.
- **Honest availability:** `KPI_DEFS` offers ten canonical simulation KPI keys; **FCF needs a reviewed derived formula**, some oil-and-gas drivers (Brent, production, lifting cost) can be **UNBOUND**, unsupported metrics/scope must show unavailable rather than fabricated results.
- **Release gates:** do not claim production-ready multi-metric forecasting/scenario propagation until the Predictive P0 issues (cross-spec model identity, monthly AVG) and Three-Statement correctness, scope, consolidation and immutable release gaps have independent passing tests.
