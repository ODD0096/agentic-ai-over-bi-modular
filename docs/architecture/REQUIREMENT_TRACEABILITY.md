# Master outline → code traceability

Source: `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md` (17 Nov 2026).
Audit date: 18 Nov 2026, against `main` @ b3d3893c. Statuses: `VERIFIED_EXISTING` (code + passing test seen),
`PARTIAL`, `ABSENT`, `NOT_ASSESSED`. Nothing here is `VERIFIED_RUNNING` unless an acceptance test for the outline's
requirement was executed; the catalogue's per-feature status comes from `modules/_platform/catalogue.py`.

| § | Requirement | Status | Evidence (paths) | Gap |
|---|---|---|---|---|
| 2 | 9 modules / 52 features catalogue | VERIFIED_EXISTING (slice 1) | `modules/_platform/catalogue.{yaml,py}`, test in `modules/_platform/tests/test_platform.py` | entitlements per feature (Admin view: slice 2, e2e `product-catalogue.spec.ts`) |
| 2 | Feature implementations | PARTIAL: 8 of 52 features cited by a module folder | `budgeting_fpa` (01.01–01.06), `credit_risk` (08.01, 05.06) | 44 features CATALOGUED only |
| 3.1 | App shell, NavRail, TopBar, search | PARTIAL | `frontend/common/NavRail.tsx`, `AppTopBar.tsx`, `GlobalSearch.tsx`; `e2e/tests/nav.spec.ts` | command palette absent |
| 3.1 / 3.2 | Jarvis platform navigation | PARTIAL | `frontend/components/jarvis/`, `e2e/tests/jarvis-platform-guide.spec.ts`, and [visual evidence](../verification/2026-11-25-jarvis/README.md) | Browser journey passed with a dashboard fixture. Live demo catalog returned HTTP 500. |
| 3.2 | PackDashboard / switcher / All Dashboards | VERIFIED_EXISTING | `frontend/components/packs/*`, `auto_ontology/server/packs/tests/`, `e2e/tests/dashboard.spec.ts` | value-class labels (ACTUAL/BUDGET/…) not audited |
| 3.3 | Widget registry, renderer, inspector, custom dashboards | VERIFIED_EXISTING | `auto_ontology/server/widgets/`, `frontend/components/widgets/`, `e2e/tests/custom-dashboards.spec.ts` | React components lack unit tests |
| 3.4 / 9 | Chief of Staff naming | VERIFIED_EXISTING (slice 6; unit guard run, e2e written but not run) | visible texts renamed: chat introduction and system prompt (`server/chat/general.py`), agent name in Admin → Agents (`agents_registry.py`), task assistant errors (`server/work/context.py`), both shipped prompts, Admin → Tools section; guards `auto_ontology/tests/test_chief_of_staff_name.py`, `e2e/tests/chief-of-staff-name.spec.ts` | aliases kept on purpose: `ff.sidekick.coordinator`, `ff.sidekick.CoordinatorResult.v1`, `sidekick_answered`, `agent:work_sidekick`, the `Sidekick` component; organisations' own prompt revisions are not rewritten |
| 4 | Design-system pipeline, screenshot manifest, `toHaveScreenshot` | PARTIAL | `.claude/skills/frontier-design-system/`; `toHaveScreenshot` with `updateSnapshots: 'none'` in `e2e/playwright.config.ts`; reviewed manifest `docs/design/references/manifest.yaml` + guard `dev_tools/visual_baselines.py` (ADR-0003); 12 baselines at 1440/1280/390: catalogue, shell, All Dashboards, ECL narrator dashboard, Admin → Overview (`e2e/tests/visual-surfaces.spec.ts`) | darwin only; Home, pop-ups, other dashboards and Admin pages not covered; owner review pending |
| 5 | Admin shell and sections | PARTIAL | `frontend/components/admin/AdminShell.tsx`, 21 pages under `frontend/app/admin/` | AI provider/key admin, ontology studio, audit page, sandbox admin absent |
| 5.3 | LLM provider admin, secrets without readback | ABSENT | keys from env in `auto_ontology/utils/model_config.py` | whole capability |
| 6 | Connectors, DQ, lineage, data products | PARTIAL | `auto_ontology/connectors/` (10 connectors, 17 test files), `ingestion_service/` | DQ framework, certified data products, Dagster POC |
| 7 | Ontology + multimodal knowledge | PARTIAL | `auto_ontology/harness/rag/` (pgvector, `document_acl`), `auto_ontology/semantic/` | PDF/OCR/image/audio unsupported; no claim/link-proposal model |
| 8 | Engines (predict, simulation, optimization, FP&A) | VERIFIED_EXISTING | `auto_ontology/server/{predict,simulation,optimization}/`, `modules/budgeting_fpa/engine/` with tests; AutoML: AutoGluon worker `workers/automl` (ADR-0002) | diagnostics engine only as `baseline/diagnostics.py`; AutoGluon not yet in Helm/MLflow |
| 9.2 | Deep Agents / LangGraph orchestration | PARTIAL | langgraph 1.2.11 used in text-to-SQL; harness gateway `auto_ontology/harness/gateway.py` | deepagents absent; no checkpointer for CoS runs |
| 9.6 / ADR-14 | Read/propose authority, text-to-SQL in chat only | VERIFIED_EXISTING | `auto_ontology/server/text_sql_policy.py`, `harness/tests/test_text_sql_outside_chat.py`, contract check in `modules/_platform/contract.py` | — |
| 10 | Per-agent sandbox runtime | ABSENT | — | Sandbox Manager, SandboxSpec, adapters, Admin console, threat tests |
| 11 | Work runtime, approvals, evidence | VERIFIED_EXISTING | `auto_ontology/server/work/` (9 test files) | Process Workspace extensions |
| 12 | Provider adapters (cloud-neutral) | PARTIAL | `modules/_platform/providers/`, connectors | object storage, secrets, identity adapters |
| 13 | Caching | ABSENT (in-process only) | — | scoped cache keys, invalidation |
| 14 | Security / ISO mapping / threat model | PARTIAL | per-area `*_security.py` tests; `SECURITY.md` is the generic notice | threat model, control matrix |
| 15 | IaC, Helm, air-gap, DR | PARTIAL | `Dockerfile`, `docker-compose.yml`, `helm/auto-ontology/` | OpenTofu, air-gap, DR drill |
| 16 | Observability | PARTIAL | MLflow for prediction (`server/predict/tracking.py`) | OpenTelemetry absent |
| 18 | Corvane 7-dashboard cockpit | PARTIAL | `modules/fpa_cockpit/dashboards/` | parity with the 46-screenshot transcript not assessed |
| 20 | CI gates | NOT_ASSESSED | GitHub Actions disabled on this repo (budget) | local gate script |
| 22 | End-to-end acceptance showcase | ABSENT | — | depends on §7, §9, §10 |
| FE-01…FE-10 | Data & AI Flow Explorer (module, agent and lineage views, pop-up, quality, impact, security, provenance, UI, rollout) | PARTIAL (verified slice) | `auto_ontology/server/flow/`, `harness/sidekick/trace.py`, `frontend/components/admin/flow/`, tests in `server/flow/tests/`, `e2e/tests/flow-explorer.spec.ts`; `docs/verification/flow-explorer/08-delivery-report.md` | Dagster/OpenLineage, product registry and certification, dashboard usage log, per-entity lineage, mapping of unmapped module folders |

## Harness V3.1 upgrade requirement status — documentation updated, not implementation

**Target source:** [Harness V3.1 Technical Upgrade](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) · [root roadmap](../../ROADMAP.md) · [V3 evals](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

| Requirement | Existing code foundation | Honest state / remaining gap |
|---|---|---|
| Deep Agents + LangGraph state | `harness/sidekick/agent.py`, `harness/state.py`, Postgres checkpoint | **EXISTING** foundation; durable cross-screen jobs and exact notification lifecycle **TARGET** |
| Four modes | Existing direct tools, AI agents, Work processes and proposals | **PARTIAL**: mode resolver and bounded registered AI_FUNCTION policy across surfaces |
| Skills/tools | `sidekick/tools.py`, `only_tools.py`, `server/packs/library.py` | **PARTIAL**: approved on-demand skill selection, pinned versions, entitlement-constrained tool sets |
| Company Brain first | `auto_ontology/semantic`, metrics, RAG | **TARGET** certified business fact and value resolver for all authorized agents |
| User-module rights / CFO/Admin | `server/packs/admin.py`, `tenancy.py`, Work permissions | **TARGET** ordinary-user default-deny migration + CFO all-enabled-module exception; approvals remain separately gated |
| Workspace-first business workflow | Existing FP&A wizard, WS01–WS09 YAML and Work Engine | **PARTIAL** real finance forms/checks and sources; no generic chat process start |
| Official Predictive vs FP&A outlook | `server/predict/`, `server/fpa/model.py`, `forecast.py` | **PARTIAL** correctness P0/P1, immutable W02 approved outlook, Brain publication |
| Opus 5.5 PPTX and conversation artifacts | Existing Designed Deck, exports, chat messages | **PARTIAL/TARGET** native artifact verification + per-conversation versions + revisions |
| User questions/memory | Sidekick fixed question tool, Keep/Discard, `memory_personal` | **PARTIAL** flexible prompts, consented memory lifecycle and privacy eval |
| Durable tasks and notifications | LangGraph checkpoints, Sidekick states, some process workers | **TARGET** resilient task registry/worker/outbox, inbox and exact origin deep links |
| Independent traces/evals | `sidekick/trace.py`, MLflow, existing eval runners | **PARTIAL** OTel, real Execution Tree, broader measured V3 release gates |

**Do not mark `VERIFIED_RUNNING` until executing new code/tests** on source-backed fixtures and recording results in Implementation Ledger. Older source review is not new evaluation evidence.


## V3.1 decision traceability — 21 November 2026 (documentation-only, tests NOT RUN)

See [Company Brain as Business Truth / Modular Platform & Access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) and [V3 Eval Plan](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md). This is a **later target-architecture addendum** and does not change the 18 November verification statuses in the table above.

| Requirement | Current confirmed building blocks | Target gap / state |
|---|---|---|
| Company Brain is the authoritative **certified enterprise business truth** and one semantic discovery layer for all authorized agents | `auto_ontology/semantic/`, `server/metrics/`, `harness/rag/`, module data contracts | **DESIGN / PARTIAL**: certified business-object graph, identity, publication projections, versioned source truth, unified agent tools |
| Nine independent business modules / 52 features | `modules/_platform/catalogue.yaml`, registry, module manifests | **CATALOGUED / PARTIAL**: independent module-owned Workspace + engine + workflow + results + Company Brain publication contract |
| Explicit module assignment to normal users | `packs/admin.py` access people/functions, tenant enabled module list | **GAP**: current default-open semantics; migrate to default-deny with reviewed grants; same permissions in backend, tools, ontology/RAG |
| CFO and organization Admin access **all tenant-enabled modules** without grants | Work `cfo` role, `tenancy.is_org_admin`, `packs.admin.person_has_module` | **GAP**: CFO blanket module exception; Admin currently broad module access but still must not bypass business approvals, sensitive scope or cross-tenant checks |
| Separate product metrics / raw telemetry storage | MLflow model tracking, AI budget and partial existing traces | **PARTIAL / TARGET**: dedicated store/schema, independent retention, privacy, ACL and product analytics definition; NOT business Company Brain facts |
| Certified cross-surface financial values | FP&A/Predictive/Work versioned stores and metrics | **PARTIAL**: module event/outbox → Company Brain projector → business certified read, no stale or unsupported official claims |
| Dedicated test gate for above | Existing module/security/Work tests | **PROPOSED**: `MOD-01..12`, `BRAIN-01..12`, `TEL-01..05`, actual CI evidence missing |

No runtime code, database migration, access grant or end-to-end test was performed by this documentation update.

## ROADMAP V3.1 M0 — FF-V-00 independent finance baseline (22 November 2026, executed)

Status model of ROADMAP.md §13. Fixture 1.5.1. Evidence: [FF-V-00 verification](../verification/2026-11-22-ff-v00-baseline/README.md), ledger entry "FF-V-00".

| Requirement (ROADMAP M0) | State | Evidence | Gap |
|---|---|---|---|
| Synthetic multi-entity, multi-unit, no-real-company fixture (2 entities, 2 regions, Jun/Oct/Nov closed, budget/PY, draft+published forecasts, GL/cost centre/asset, USD+EUR, IC, missing vs zero, opening BS, release audit, actuals after release) | CODE_COMPLETE | `dev_tools/fixtures/ff_v00/fixture.json`, `MANIFEST.json` | IC not in the ledger/cockpit; no inventory in the IC case |
| Independent golden expected values | TEST_VERIFIED | `goldens.json` G01–G10; `check_goldens` (0 mismatches); three independent reviewers recomputed every golden; methods decided 22 Nov 2026 (`OWNER_DECISIONS.md`) | — |
| Throw-away PostgreSQL seed | TEST_VERIFIED | `ff_v00_baseline seed` (53 tables, 15 loaded, dropped, 0 left) | needs a reachable PostgreSQL (`POSTGRES_HOST`) |
| Variance goldens on real SQL | TEST_VERIFIED (passing cases); VE-P0-01/-04/-05/-07 and VE-P1-01 REPRODUCED; VE-P0-02 REPRODUCED (latent) | `test_ff_v00_cockpit_sql.py`, `test_ff_v00_goldens.py` | VE-P0-03/-06/-08 NOT RUN |
| Predictive goldens: two specs, daily/monthly, stock/flow, partial period, PIT, model risk | TEST_VERIFIED (sum, per-day, stock, partial, availability, driver PIT); PF-P0-02, PF-P1-03 REPRODUCED; PF-P0-01 REPRODUCED on a real predictive store | `predict/tests/test_ff_v00_goldens.py`, `test_ff_v00_store_integration.py` | PF-P0-01 via the HTTP route and PF-P1-05 NOT RUN |
| Three-statement / IC / immutable release goldens | TEST_VERIFIED in the engine; TS-P0-01, -02, -04 REPRODUCED on the real FP&A store; TS-P0-03, TS-P1-01 stubbed; FF-V-00-N1 new; release audit event PASS (real store) | `test_ff_v00_goldens.py`, `test_ff_v00_store_integration.py` | release via the G4 callback, not a full gate review |
| Recorded current test baseline, pre-existing failures separated | TEST_VERIFIED | verification README §2, §4 (incl. Work suite on the base) | Playwright on a stack built from this commit BLOCKED |
| Two-tenant / role denial | PARTIAL (M0 part done) | 12 authorization/security suites 100 passed (1 pre-existing failure: export routes); 7 FP&A access tests PASS; AUTH-01 → TS-P0-01 on the real store; AUTH-01b/03b PASS; AUTH-02 = Q1 closed by default, strict xfail | AUTH-03…06 and the Q1 implementation in FF-B-01 / M7 |
| H0 / FF-B-01 inventory | CODE_COMPLETE (handover) | `docs/architecture/FF_B_01_H0_BASELINE_INVENTORY.md` | — |

## ROADMAP V3.1 M1 — FF-V-01 scope and units (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P0-01 Upstream production and lifting cost from the Upstream fields only | CODE_COMPLETE (in review) | `fpa-performance.yaml` investigation; `test_ve_p0_01_*` pass on PostgreSQL | — |
| VE-P0-05 one scope for every input (entity, region) | CODE_COMPLETE (in review) | investigation, volume driver; "· all regions" where the source has no region; `test_ve_p0_05_*` | commentary/flags have no region in the source: group-wide by design |
| VE-P0-06 KPI scope = investigation scope | CODE_COMPLETE (in review) | `part='scope'` rows, the side-panel share line; `test_ve_p0_06_*` | group → segment → field drilldown not built |
| Functional documentation per engine | CODE_COMPLETE | `docs/functional/` | updated with every slice |

## ROADMAP V3.1 M1 — FF-V-02 comparisons and missing figures (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P0-03 a missing comparison is never another comparison's value | RELEASED (PR #23) | `varianceTree.ts` + vitest; screens | — |
| VE-P0-04 the largest accounts of the chosen comparison; the tree ties out | RELEASED (PR #23) | tree SQL `show_vs_*`, "Other accounts (n)"; G12 and tie-out tests | — |
| VE-P0-07 missing comparison ≠ 0, coverage stated | RELEASED (PR #23) | null-propagating tree SQL, `miss_vs_*`/`n_lines`; M0 xfail now passes | the driver bridge and KPIs keep their own missing-data rules (FF-V-03) |
| Every cockpit tile within the read-only guard | CODE_COMPLETE | `test_every_tile_fits_the_read_only_guard_once_composed` | — |

## ROADMAP V3.1 M1 — FF-V-03 honest checks (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P0-08 source coverage, independent GL tie, driver arithmetic and evidence graded separately, fail closed | RELEASED (PR #24) | investigation `check` rows; `varianceChecks.ts` + vitest; DB test with a field without volume; screens | the AI headline's own figures (FF-V-04) |
| VE-P0-02 each dashboard composed with its own module part | RELEASED (PR #24) | `_folder_pack` per part; M0 strict xfail now passes | — |

## ROADMAP V3.1 M1 — FF-V-04 one variance contract (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| One signed, scoped variance result across dashboard, workspace and agents | RELEASED (PR #25) | `fpa/variance_contract.py`, `GET /api/fpa/variance/result`, `variance.read`; DB tests: contract = tile rows | the ledger part's `fpa/variance.py` keeps its own shape (no organisation binds both parts today) |
| Agents never compute a variance themselves | RELEASED (PR #25) | Variance & Commentary agent reads `read_variance`; workspace evidence cites contract statements | `query_data` stays available for questions the result does not hold |
| VE-P1-02 / VE-P1-11 waterfall: no 0 for missing, no rounding plug | RELEASED (PR #25) | `waterfall.ts` + vitest; screens | AI text and KPI precision (M2) |

## ROADMAP V3.1 M2 — FF-V-05 comparison governance (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P1-01 every variance compares with the last approved forecast, named for users | RELEASED (PR #26) | `ver.laf`/`vname.laf`; four M0 xfails pass; badge and contract tests | name not on the card's face (no status chips) |
| VE-P1-03 materiality is the organisation's policy | PARTLY (released, PR #26) | `materiality_abs_usd_m` Admin setting; DB test | % AND absolute on independently detected variances (FF-V-08) |

## ROADMAP V3.1 M2 — FF-V-06 measured drivers and rests (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P1-08 measured drivers vs residual labelled | RELEASED (PR #27) | `residual` kind, grey "unexplained", one word; DB + vitest | reviewer marking supported/unattributed (FF-V-08) |
| VE-P1-02 unavailable input never 0 | RELEASED (PR #27) | inflation NULL → "n/a"; DB test | — |
| VE-P1-07 day weighting | RELEASED (PR #27) for the tree | DB test 6.082 | JV basis, uptime weighting (data contract) |

## ROADMAP V3.1 M2 — FF-V-07 AI integrity (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P1-06 stale AI narrative marked, not for sign-off, bound to the data | RELEASED (PR #28) | `insights._stored` stale/for_signoff + regrade; unit tests; screen | sign-off itself is WS4 (FF-V-08) |
| VE-P1-04 seeded anomalies not labelled as live AI | RELEASED (PR #28) for the screens | labels + structural test | provenance column in the data contract |

## ROADMAP V3.1 M2 — FF-V-08a versioned variance cases (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| VE-P1-05 immutable case revisions on source change, explanations kept | RELEASED (PR #29) | `variance_cases.revise`, `fpa_variance_case_rev` append-only; store test | — |
| VE-P1-03 % AND absolute materiality on detected variances | RELEASED (PR #29) | `variance_cases.materiality`; tests | the KPI's commentary count (FF-V-08b) |
| WS4 worklist (FPWS) | PARTLY (released, PR #29) | worklist API + screen | detail, marking, owner input, G1 (FF-V-08b) |

## ROADMAP V3.1 M2 — FF-V-08b the WS4 case review (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| Mark supported vs unexplained reasons; request human input; reviewed commentary; G1 acceptance (M2 exit) | RELEASED (PR #30) | `variance_cases.act`; two store tests; screens | WS4 as a startable workspace; Company Brain retrieval (FF-V-09) |
| Segregation of duties at G1, no acceptance on stale figures | RELEASED (PR #30) | `allowed`, `_blockers_to_accept`; tests | — |

## ROADMAP V3.1 M2 — FF-V-09 certified variance facts (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| V-10 approved VarianceResult and commentary discoverable via authorized Company Brain; draft remains draft | RELEASED (PR #31) | `brain/facts.py`; two store tests; `variance.read` | cross-module search (M7) |
| Denied users cannot discover a restricted case | RELEASED (PR #31) | empty list / 404 without the module; test | — |

## ROADMAP V3.1 M3 — FF-PF-01 cross-spec guard (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| PF-P0-01 refuse another specification's model version before load, run or write; keep same-spec exploration | RELEASED (PR #32) | two M0 xfails pass; same-spec test | — |

## ROADMAP V3.1 M3 — FF-PF-02 temporal aggregation (22 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| PF-P0-02 flow SUM, time-weighted AVG, stock EOP, per-day rate; equal/unequal observations, missing days, leap year, partial period | RELEASED (PR #33) | two M0 xfails pass; `test_ff_pf_02_aggregation.py` | — (no stored prediction affected) |

## ROADMAP V3.1 M3 — FF-PF-03 the review's full remedy (23 November 2026)

| Requirement (review "Proposed fix" / "Regression") | State | Evidence | Gap |
|---|---|---|---|
| PF-P0-01: audit the rejection; target/horizon compatibility; HTTP route test | RELEASED (PR #34) | `_refuse`, `target_hash`; route + audit test | DB constraint (an FK cannot express same-spec; enforced in the one write path) |
| PF-P0-02: explicit target semantics, permitted combinations, observation weights, monthly-grain test | RELEASED (PR #34) | `AGGREGATIONS`, `invalid_combination`, `wavg`; tests | production-day weights (data contract) |

## ROADMAP V3.1 M4 — FF-PF-05 publication (23 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| PF-P1-04 separate official run / published state, retry, never swallow a publication failure | CODE_COMPLETE (in review) | publication state + retry + audit; 3 tests; Corvane 17 runs now show "failed: writer role not set" | writer role configuration; Company Brain certification of forecasts (M7) |
| PF-07 show `PENDING_PUBLICATION` explicitly | CODE_COMPLETE (in review) for the model lineage | screen | dashboards' own freshness line (later) |

## ROADMAP V3.1 M4 — FF-PF-04 governance (23 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| PF-P1-03 not measured blocks tier 2/3 unless overridden | CODE_COMPLETE (in review) | `criterion_met`; tests | leakage check still records a gate, not proof |
| PF-P1-06 monitoring never ok unmeasured | CODE_COMPLETE (in review) | `coverage_check`, `honest_status`; tests; screen | per-horizon/vintage coverage; Corvane monitoring not yet run |

## ROADMAP V3.1 M4 — FF-PF-06 interval support (23 November 2026)

| Requirement | State | Evidence | Gap |
|---|---|---|---|
| PF-P1-02 minimum per-horizon support; required level blocks or needs an exception; no invented interval | CODE_COMPLETE (in review) | `interval_support`, acceptance criterion; tests; screen | more calibration origins; coverage tolerance (owner) |

- FF-PF-06 owner decision: 80% coverage ±10 points for new approvals — `predict/policy.py`, `predict/pipeline.py`, `test_ff_pf_06_calibration.py`.

- FF-PF-08 driver train/serve parity (PF-P1-01) — `predict/engines.py`, `predict/explain.py`, `predict/insights.py`, `predict/tests/test_ff_pf_08_train_serve_parity.py`.

- FF-PF-09 business forecast cutoff (PF-P1-05) — `predict/engines.py`, `predict/pipeline.py`, `predict/forecasts.py`, `predict/risk.py`, `predict/tests/test_ff_pf_09_forecast_cutoff.py`.

- FF-PF-10 explicit target scope (PF-P1-08) — `predict/dataset.py`, `predict/router.py`, `predict/forecasts.py`, `ModelsView.tsx`, `predict/tests/test_ff_pf_10_target_scope.py`.
