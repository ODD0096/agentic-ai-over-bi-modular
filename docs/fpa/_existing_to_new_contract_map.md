# Existing → new contract map (Wave 0, 12 Nov 2026)

Spec v2.0 (`docs/fpa/BUDGETING_FPA_SPEC_v2.md`) names a reference commit `2f74936e` (8 Nov) of this repository. The
build runs on branch `feat/budgeting-fpa`, cut from `feat/harness-sidekick-rag-d0` at `29e8ecdf` (12 Nov), which
contains `2f74936e` plus Phase 0, the harness/sidekick RAG and the Work platform (Human Cockpit spec v1.2). Where the
spec describes the platform of 8 Nov and HEAD differs, HEAD is used and the difference is noted below.
The design repo (`Finance Intelligence`, the spec's `Frontier-Finance`) is at `0471b4bf`, the commit the spec names.

Baseline before any change: backend `pytest auto_ontology modules` — **3474 passed, 1 failed, 141 skipped** (the
failure, `test_smuggled_text_stays_a_string_in_postgres`, is the known flaky test that passes alone; output in
`.parity/fpa/baseline_backend.txt`).

Status words as in spec A3: `VERIFIED_EXISTING` (code and path found), `VERIFIED_RUNNING` (a test ran and passed),
`PARTIAL`, `PROPOSED`, `BLOCKED_EXTERNAL`, `NOT_ASSESSED`.

## 1. Platform integration points (spec B1)

| Spec item | Path at HEAD | Status at HEAD | How the FP&A build uses it |
|---|---|---|---|
| Module discovery | `modules/_platform/registry.py` (55 lines) | VERIFIED_RUNNING (module tests in baseline) | `modules/budgeting_fpa/module.yaml` is discovered like the others |
| Module contract | `modules/_platform/contract.py` (161 lines; since 11 Nov also `processes()`) | VERIFIED_RUNNING | Extended backward-compatibly: validation of `runtime/*.yaml` is NOT added there; the FP&A server validates its own typed config (ADR-FPA-010) |
| Organisation access | `auto_ontology/server/tenancy.py` (`require_module`, `Tenant.modules`, `profile`) | VERIFIED_RUNNING | Two new seed tenants (Cedarline, Qarnet); every `/api/fpa` route calls `require_module(…, "budgeting_fpa")` and then the FP&A scope check |
| Module Admin | `frontend/components/admin/AdminModules.tsx` (220 lines), `packs/admin.py` | VERIFIED_EXISTING | Switching the module on/off stays there; the typed FP&A settings get their own Admin page |
| Admin navigation | `frontend/components/admin/AdminShell.tsx` | VERIFIED_EXISTING (since 12 Nov also a Work group) | New entry "FP&A settings" |
| AI tools/skills/prompts | `auto_ontology/server/packs/library.py` (`TOOLS`: powerpoint, designed_deck, tile_analysis, dashboard_composer, dashboard_suggestions, brand_designer) | VERIFIED_EXISTING | New tool entries `fpa_analyse`, `scenario_preview`, `gate_final_review`, `peer_extract`, `peer_normalize`, `forecast_widget_publish` (read/propose only) |
| SQL dashboards | `packs/dashboards.py` (534 lines), `PackDashboard.tsx` | VERIFIED_RUNNING | Unchanged for other modules; FP&A dashboards are React screens on `/api/fpa` (ADR-FPA-009) |
| Analysis pop-up | `PackAnalysis.tsx` (536 lines), `packs/insights.py` | VERIFIED_EXISTING | Its section order (header, KPI strip + same chart, finding, why flagged, actions, evidence, refresh) is the FP&A analysis pop-up's contract (spec E3); a shared FP&A dialog follows it |
| Predictive pipeline + governance | `auto_ontology/server/predict/{pipeline,forecasts,explain,governance,insights,store}.py` | VERIFIED_RUNNING (predict tests in baseline) | The Forecast tab binds to an approved run (`forecast_run_id`, bands, backtest, explanation) of the organisation; no second forecaster |
| Forecast UI | `frontend/components/predict/{ForecastChart (218),ForecastWidget,DriversTab (661),WidgetStudio}.tsx` | VERIFIED_EXISTING | Reused inside Planning → Forecast; WidgetStudio placements today: `home`, `dashboards`, `forecasts` (server `Literal` in `predict/insights.py:576`) — new placements are an additive extension |
| Tasks | `frontend/components/tasks/{TasksView (285),TaskDetail (606)}.tsx` | VERIFIED_EXISTING | Superseded for governed work by the Work platform (below); legacy agent tasks still read through Work's adapters |
| Spaces | `frontend/app/spaces`, `components/canvas/SpacesView.tsx` | VERIFIED_EXISTING | Not used for FP&A workspaces (those are Work processes) |
| **Work platform** (not in the spec's 8 Nov view) | `auto_ontology/server/work/*` (templates, runtime, gates, decisions, evidence, prework, home), `frontend/components/work/*` | VERIFIED_RUNNING (33 Work + route tests, 12 Nov) | The seven FP&A workspace templates, gates, decisions, audit chain, Cockpit, Projects and the Home cockpit all come from here (ADR-FPA-004/005) |

| Warehouse read-only roles | `scripts/provision_readonly_roles.sql`, `connectors/postgres.py` (`AO_WAREHOUSE_RO_DSN_<DB>`) | VERIFIED_EXISTING | The two demo warehouses get their own `ro_*` roles through `scripts/fpa_readonly_roles.sh` (added during QA: before it they were read as the superuser) |
| AI refresh loop | `auto_ontology/server/packs/refresh.py` | VERIFIED_EXISTING | Skips organisations whose modules all render their own screens (no SQL pack to refresh) |

## 2. Dependencies (spec B1, N1)

| Package | Pinned at HEAD (`requirements.txt`) | Use in FP&A | Status |
|---|---|---|---|
| statsforecast | 2.1.1 | existing forecasts (bound, not re-run) | VERIFIED_EXISTING |
| statsmodels | 0.15.0 | — | VERIFIED_EXISTING (not used new) |
| shap | 0.54.1 | existing explanations | VERIFIED_EXISTING |
| mlflow-skinny | 3.18.0 | existing tracking | VERIFIED_EXISTING |
| duckdb | 1.5.5 | — | VERIFIED_EXISTING (not used new) |
| langgraph | 1.2.11 | — (the Work runtime is the workflow engine) | VERIFIED_EXISTING |
| numpy | 2.5.2 | engine, Monte Carlo | VERIFIED_EXISTING |
| scipy | 1.18.1 (HiGHS via `scipy.optimize`) | optimisation | VERIFIED_EXISTING — the spec's "REUSE IF AVAILABLE" holds |
| httpx | 0.28.1 | SEC adapter | VERIFIED_EXISTING |
| EdgarTools, Arelle, Docling, SALib, OR-Tools, HierarchicalForecast, PyMC, OpenBB | not installed | not added (SEC JSON read with httpx; PDF/ESEF extraction not built) | PROPOSED / not added |
| next 16.3.8, react 19.2.4, @openuidev 0.3.0, @xyflow/react 12.8.2, @dnd-kit, @rjsf 5.24.12 | frontend | screens | VERIFIED_EXISTING |

## 3. Design sources in the other repository (spec B1)

`full-spec/docs/spec/modules/M02…M12` and `module-map-v48/01_planning_performance/01_04_scenario/CLAUDE_CONTEXT.md`
are requirements, not runtime evidence (status in source: specified, implementation not assessed). The mock-up
`mockup/api/mockup_api/seed*.py` and `og_data.py` are SAMPLE data and are reused only as the source of the two demo
companies (ADR-FPA-007, mapping in `modules/budgeting_fpa/data/fixtures/README.md`).

## 4. Proposed paths of the spec vs what exists

| Spec path / object | Existing equivalent | Decision |
|---|---|---|
| `modules/budgeting_fpa/{module.yaml,data,dashboards,agents,prompts,skills,evals,tests}` | the module folder layout of `credit_risk` | built in that layout |
| `modules/budgeting_fpa/dashboards/*.yaml` (SQL tiles) | `packs/dashboards.py` engine | not used for the four FP&A dashboards (stateful); the manifest lists them so Admin and the switcher know them |
| `runtime/{capabilities,workflows,widgets,finance_model,sector_kpis,admin_settings.schema,permissions}.yaml` | none | `processes/*.yaml` (Work templates, validated by `work/templates.py`), typed settings in code (`fpa/settings.py`), KPI catalogue in `peers/catalog.py`; no unvalidated YAML loader |
| workflow engine / gate post-review hooks | Work runtime (`work/runtime.py`, `work/decisions.py`, `work/gates.py`) | extended: gates, post-gate review, Head override, reopen, step plan |
| typed FP&A config storage + admin view | `packs/admin.py` numeric thresholds | new `fpa_settings_version` + Admin page |
| capability registry / typed commands | `packs/library.py` tool list | tools listed there; commands are FastAPI routes with Pydantic bodies |
| widget placement registry + deep links | `pi_widget.placements` (`home`,`dashboards`,`forecasts`) | additive placements `planning.forecast`, `cockpit`, `workspace.forecast_cycle` |
| source/peer evidence adapter | Work evidence (`work/evidence.py`) | peers carry their own fact provenance; gates cite FP&A artifacts as evidence |
| server-side resource permissions/audit | Work roles (`work/permissions.py`), tenancy | new FP&A roles + `fpa_scope` (fail-closed) |
| Dashboards → Overview first | `/dashboards` renders the start pack dashboard | Overview when the organisation has `budgeting_fpa`; otherwise unchanged |
| Global nav Home · Dashboards · Work · Projects · Agents · Personal · Settings | rail at HEAD: Home, Dashboards…, Work group (Work, Projects, Agent tasks, Spaces, Automations, Reports), Settings | kept as is; the spec's names are mostly there (Agents = chat/agent tasks, Personal = account/personalize). Not renamed in this build — noted as open |
