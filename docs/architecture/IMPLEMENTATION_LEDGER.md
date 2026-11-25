# Implementation ledger — master outline

**Priority index:** [Root ROADMAP V3.1](../../ROADMAP.md) (21 November 2026). The dated outline roadmap below is a historical planning snapshot; this ledger records **executed** delivery evidence only. Do not mark a new V3.1 milestone complete without code/test/screenshot proof.

Persistent hand-over for later sessions. One row per slice; only executed checks are recorded.

## Documentation-only milestone — 21 November 2026: Harness V3.1 technical specification

**Not an executed implementation slice.** The product architecture, engineering handoff and source-document entry points now describe the **planned** V3.1 Harness upgrade ([technical contract](HARNESS_V3_UPGRADE_IMPLEMENTATION.md), [technical docs index](README.md), [root README](../../README.md) and [ROADMAP.md](../../ROADMAP.md)). No new runtime handler, Company Brain-certified publisher, durable notification service, per-conversation artifact index or CFO-wide module entitlement is thereby marked implemented or tested. Future engineer PRs must add **their own** test commands, source commit and evidence below. Historical tests remain attached only to the original implementation slice.


## Baseline (18 Nov 2026, main @ b3d3893c)
- ~290 Python test files, 4 vitest files, 38 Playwright specs (`e2e/`). Backend: `uv run pytest`.
- DB-backed tests need the Docker Postgres (host `postgres`); outside Docker they error on host resolution.
- Pre-existing failures (also on the untouched baseline):
  `widgets/tests/test_contract.py::test_mapping_document_is_current`,
  `tests/test_agents_registry.py::test_default_and_module_agents_and_where_each_runs`.

## Slices
| # | Date | Slice | Branch | Tests run | Result | Next |
|---|---|---|---|---|---|---|
| 1 | 18 Nov 2026 | Product catalogue: 9 modules / 52 features, derived status, exposed on `registry.catalog()["product"]` (ADR-0001) | feat/product-catalogue | `uv run pytest modules/_platform` | 7 passed | slice 2 |
| 2 | 18 Nov 2026 | Catalogue in Admin → Modules (read-only, `ProductCatalogue.tsx`, `modules_view()["product"]`) | feat/product-catalogue | `e2e/tests/product-catalogue.spec.ts` against the worktree's images (frontend :3010, backend :3011); eslint; `next build` in the image | 2 passed; screenshots 1440/1280/390 in `docs/verification/product-catalogue/`, reviewed (390 px pill wrap fixed) | — |
| 3 | 18 Nov 2026 | AutoGluon TimeSeries as AutoML engine in an isolated worker (ADR-0002) | feat/product-catalogue | `uv run pytest auto_ontology/server/predict/tests` (62 passed, 4 skipped); `workers/automl` real-fit tests (2 passed, 74 s); live: backend → worker fit 18 s, pinned refit accepted; worker has no egress (DNS fails) | passed | MLflow logging of the leaderboard; Helm template; pipeline run in the UI with a tenant |
| 4 | 18 Nov 2026 | Visual baselines: `toHaveScreenshot` for the catalogue at 1440/1280/390, `updateSnapshots: 'none'`, reviewed manifest `docs/design/references/manifest.yaml` + guard `dev_tools/visual_baselines.py` (ADR-0003) | feat/product-catalogue | `uv run pytest dev_tools/tests/test_visual_baselines.py` (5 passed); `visual_baselines check` ok; e2e product-catalogue twice against the baselines (2 passed each); deliberate pill recolour failed (ratio 0.02, diff = the six pills); overwritten and unlisted baselines failed `check` | passed | baselines for shell, All Dashboards, one dashboard, Admin |
| 5 | 18 Nov 2026 | Visual baselines for the shell, All Dashboards, the ECL narrator dashboard and Admin → Overview at 1440/1280/390; live content made transparent per surface (ADR-0003) | feat/product-catalogue | e2e `visual-surfaces` + `product-catalogue` twice against the baselines (5 passed each); a different KPI figure passed; recoloured ✦ Analyse buttons failed (ratio 0.01, diff = the seven buttons); `visual_baselines check` ok; `dev_tools/tests` 23 passed (licence test excluded, pre-existing) | passed | Home, pop-ups, other dashboards and Admin pages; owner review of the 12 baselines |
| 6 | 18 Nov 2026 | P1c: the assistant is the Chief of Staff wherever a person reads it; ids, contract, event and component keep "sidekick" as aliases | feat/product-catalogue | `test_chief_of_staff_name.py` 4 passed (4 failed on the old code); harness, ai_governance, chat, work, packs suites identical before/after (680 passed, 12 failed, 87 DB errors, all pre-existing); eslint clean; frontend image build (Next type-check) passed | passed except e2e: `chief-of-staff-name.spec.ts` and the updated `sidekick-capabilities.spec.ts` are written but NOT run — the shared Postgres was at 191–211 connections and the test backend pushed it to 283 at startup even with pool size 1, so a watchdog stopped it | run the two specs and the visual specs on a stack with its own database; then P2 |
| 7 | 18 Nov 2026 | AI Finance Cockpit: this worktree is the app root (`Finance Intelligence/AI Finance Cockpit`), set up from the master outline (docs/specs, docs/product·security·operations, REPOSITORY_MAP.md), main merged in, compose project pinned to `auto-ontology`, the stack runs from here on :3000 with the AutoML worker; before/after screenshot rule | feat/product-catalogue | Python, whole suite on the host: 3262 passed, 10 failed, 7 errors — none in a file this branch changed (local Postgres on :5432, main's Corvane layout test, main's data-feed route coverage, and the known licence/widget/registry tests). e2e against :3000: slice specs 10/10 after aligning the capabilities test with audit AD7; the whole suite 90 passed, 18 failed — the failures checked are older than this branch (nav and Arabic nav after b228a9dd, the agent name fixed to Chief of Staff, the drivers page redesign, tenancy banner, report and deck timeouts), not proven against a main run | passed for this branch; 18 older e2e failures open | fix or retire the stale e2e specs; P2 sandbox control plane |
| 8 | 18 Nov 2026 | Failing e2e fixed, Corvane first (owner focus): Scenario Planning chart drew no lines and a black band (tokens only in the cockpit look), new `corvane-fpa.spec.ts` for the seven FP&A dashboards; chat refuses another organisation's database on every path (was ignored when no data was needed); phone fixes (Tools menu off screen, dialogs under the tab bar); AI Finance Cockpit logo; dashboard toggle bar in the top bar's row from 1024 px; stale e2e aligned with the current screens; before/after folders for every visible change | feat/product-catalogue | whole e2e suite: 114 passed, 4 skipped (fixme), 1 failed — tenancy Azirra, only on 429s from the auth rate limiter during the full run (passes alone); after the toggle-bar move the affected specs 31 passed; chat, harness suites unchanged by the security fix; guard and baselines ok | passed except the auth rate-limit flake | owner decisions on the four fixme; the agent task e2e for Work; B03 review |
| 9 | 18 Nov 2026 | Compared period under every dashboard's title (CLAUDE.md hard rule 2; owner chose it from the open points): dates for balances, spans for activity, Corvane included | feat/product-catalogue | dashboard.spec (period test no longer fixme: QTD and YTD), corvane-fpa (period on all seven), tenancy, custom-dashboards, nav, visual: 31 passed, 1 known fixme; ECL baselines refreshed with the dates as live content | passed | the data-feed route check; then B03 on Corvane |
| 10 | 18 Nov 2026 | Data-feed routes: the route-coverage failure was a missing allow-list entry, not a leak — GET/POST /api/packs/admin/data-feed already require an administrator of the caller's organisation (packs.admin._admin) and take no organisation from the request; entry added with its reason, behaviour tests added | feat/product-catalogue | test_data_feed_routes.py 3 passed, test_route_coverage.py passes (7 together); live: member 403, other company's CFO 403, anonymous 401, administrator 200 | passed | B03 on Corvane |
| 11 | 18 Nov 2026 | Review B03 (Budgeting & FP&A on Corvane), protocol of docs/specs/ALL_REVIEW_PROMPTS.md: KPI tie-out on erp_fin, scenario what-if and audit, cross-tenant probes, findings F1–F5, Module 2 blocked; evidence untracked in artifacts/verification/20261118T105725Z, summary docs/verification/reviews/B03.md | feat/product-catalogue | review-b03 (8) + corvane-fpa (9): 17 passed from a1b3dcd2; independent read-only review confirmed hashes, numbers, F1, F3 and changed six statuses | PASS 5 · FAIL 8 · BLOCKED 6 · NOT_TESTED 5 | repair F1 (published LE / version badge), then F3; owner decision on Module 2 for a review tenant |

## Roadmap (outline §21, ordered by dependency; each gate = executed test)
1. ~~P1a Catalogue in Admin → Modules~~ done (slice 2).
2. **P1b** Visual baselines: done for the catalogue, shell, All Dashboards, one dashboard and Admin → Overview (slices 4–5); owner review pending.
3. **P1c** Chief of Staff visible rename (aliases kept) — done (slice 6).
4. **P2** Sandbox control plane: `SandboxSpec`, lifecycle state machine, fail-closed policy check, dev-only container adapter, Admin live view — gate: threat tests (cross-tenant file, egress, timeout).
5. **P5** AI provider admin: provider records, sealed secret refs without readback, test connection — gate: API + security tests.
6. **P3** Document ingestion: PDF/OCR (Docling POC, licence check), claims with page locators — gate: golden set + cross-tenant tests.
7. **P4** Chief of Staff 1.0 on Deep Agents/LangGraph — after P2/P3.
8. **P7–P9** Data products, cache, OTel, OpenTofu, air-gap — each with its own ADR.

## How to run a worktree stack beside the main one
Build `ao-cat-backend`, `ao-cat-frontend` and `frontier-automl:0.1.0`, run the worker on an `--internal` network, the
backend on `auto-ontology_default` + that network with `AUTOML_URL=http://automl:8080` (give it 3 GB; 2 GB was
OOM-killed), the frontend with `APP_URL`/`BETTER_AUTH_URL` set to its own origin (else Better Auth: "Invalid origin").
The test backend shares the main stack's database: start it with `AI_REFRESH=0 ECL_AUTOMATION_SCHEDULER=0
ECL_AGENT_TASKS_WORKER=0 PACK_REPORT_SCHEDULER=0 WORK_RUNTIME_WORKER=0`, so its schedulers do not duplicate the main
backend's work; with them off it runs at about 550 MB. (It was OOM-killed several times; at least some of those kills
came from the shared Docker VM running out while the main stack was rebuilt, so a per-container cause is not proven.)
It also holds about 90 Postgres connections on the shared server (max 300; 277 in use on 18 Nov with it running):
while other sessions use the main stack, run the worktree stack on its own Postgres restored from
`data_snapshot/pg/` instead of the shared one.

## Open risks
- Feature status `PARTIAL` only says a folder cites the label; scope coverage per feature is not assessed.
- `fpa_v3`, `fpa_cockpit`, `executive`, `operations`, `commercial`, `supply_chain`, `hse` cite no V48 label yet.
- The worktree test backend opens about 60–90 Postgres connections on the shared server, about 80 at startup even with
  `AUTO_ONTOLOGY_PG_POOL_SIZE=1` and `AUTO_ONTOLOGY_VDB_POOL_SIZE=1`; with the main stack up the
  peak reached 260 of 300 during the visual run. Start it only for a run and stop it afterwards.
- At 390 px the ECL narrator KPI box shows a stray vertical line left of KPI rows 2–3 (in the approved baseline,
  `ecl-dashboard.mobile`); not fixed here, `PackDashboard` is being changed in another session.
- Open, marked `test.fixme` for the owner: no synthetic
  label anywhere (outline §17); predictions audit trail loses decisions behind 200 most recent reads; the agent task
  flow needs a new e2e in Work. The full e2e run hits Better Auth's rate limit (429 on get-session) once.
- Arabic: "Chief of Staff" is machine-translated as "رئيس الأركان" (military chief of staff); owner to choose a wording.
- Visual baselines cover only the catalogue, and only on `darwin`; a Linux/CI run needs its own reviewed baselines.
- `dev_tools/tests/test_licensing.py` fails on the baseline too: about 1 700 files (slices 1–4 included) lack the NVIDIA
  SPDX header. Whether new Frontier files carry that header, another one or none is an owner decision; not added.
- All 12 baselines were reviewed by the agent; the product owner has not yet looked at them (`reviewed_by` says so).
- The AutoML image is 2.8 GB (CPU torch); the Docker VM here has 7.7 GB shared with the main stack.

## 18 Nov 2026 — one page frame; Morning brief "Edit the prompt" on hover

Owner decision: every screen under the top bar keeps the same distance to the top bar and the screen edges
(`--ff-page-top`, `--ff-page-x`, `--ff-page-max` in `frontend/app/globals.css`; eleven page wrappers and Home read
them; narrow pages left-aligned in the frame). The Morning brief's "Edit the prompt" appears on hover or focus as a
frosted pill on a spring (always on touch). Rule in CLAUDE.md and `.claude/skills/frontier-design-system`. Verified:
`e2e/tests/page-frame.spec.ts` (2 passed), screenshots `docs/verification/2026-11-18-page-spacing/`.

## 18 Nov 2026 — AI Cockpit: Workspaces and Tasks, widget gallery, dotted statistics, executive Morning brief

- Fourth column "Workspaces and Tasks" (`frontend/components/work/Workspaces.tsx`): separate blocks per project or
  uncovered process with coloured stage bars and gate marks, a hover legend that moves nothing, the tasks as a
  folding tab. The `projects` widget left the Prioritization catalogue (`work/widgets.py`).
- The dashboard widget picker uses the gallery of Home's widget library (`widgets/WidgetPicker.tsx`).
- Statistics in dots: dashboard KPI values and All-dashboards headline figures (`DotNumber` keeps hidden text).
- Morning brief as an executive daily plan (prompt `work/prompts/morning_brief.md`): blocks with a headline, "What we
  see" and "Next step" lines, each checked against the cited evidence. A person hides or restores a block of their
  own brief (`POST /api/me/morning-brief/{id}/blocks/{index}`, column `work_brief.hidden`; the brief is never
  changed). Blocks open the centred pop-up.
- Rules: liquid reveal, hover on every cockpit component, dotted statistics (CLAUDE.md, design-system skill).
- Verified: API tests 27 passed (brief, widgets, route coverage); e2e cockpit-workspaces, page-frame, review-b03,
  corvane-fpa, home: all passed; screenshots `docs/verification/2026-11-18-cockpit-workspaces/`.

## 18 Nov 2026 — Executive Overview V5 (first slice) and Corvane forecasts

- Audit and visualization consolidation matrix: `docs/product/executive-overview-v5-audit.md`.
- PackDashboard fit grid: a dashboard with `fit` draws its tiles on an invisible 12-column grid that fills the screen
  below the KPI row (`row`/`cols` per tile); charts take their tile's height (`FitContext`). Executive Overview uses
  it with an Income statement, variance drivers, risks and opportunities from operating events, and an operational
  KPI strip. Verified: `e2e/tests/executive-fit.spec.ts` (4 sizes), review-b03, corvane-fpa, page-frame,
  cockpit-workspaces (25 passed).
- Corvane predictions: six specifications (86–91) trained, specifications and AutoGluon versions approved on the
  owner's instruction. Only Upstream production went live (gbm_lags, the only engine version passing every acceptance
  criterion). The other five are blocked by acceptance criteria; overriding them needs a second administrator.

## 19 Nov 2026 — Forecast & Outlook as one block per metric; metrics on the variance tree

- D3 (`fpa-forecast.yaml`, tile `explorer`, `frontend/components/packs/MetricExplorer.tsx`): one block per metric.
  On top: the metrics, the chosen metric's chart over thirteen months with the current month in the middle (actuals
  left, forecasts right; vs Plan / vs Prior year / Finance forecast / P10–P90 as switches that are clicked off again),
  and its AI Insights and recommendation on the screen. The insight endpoint takes `focus` (one metric's rows; the
  parts and series the tile names in `ai_parts` / `ai_skip_series`, every column named). Below: Drivers (correlation per
  window at the best lag 0–2 with a t-test, sensitivity, SHAP of that metric's approved run, the model's inputs),
  Model health (candidates, back-test, accuracy against the best other candidate), Assumptions & lineage. The revision
  bridge, the old trajectory, the outlook table, the driver tile and model health stay as detail tiles.
- "+ Add metric": the organisation's registered metrics with an approved version in force (`GET /api/metrics`), drawn
  month by month from the new `GET /api/metrics/{id}/monthly` (approved versions only). Kept per viewer in the
  browser. Corvane's registry has no approved metric yet, so the picker says who approves one and where.
- D3 KPI pop-ups open charts (trajectory, a budget-to-forecast bridge, the revision bridge, WAPE by origin).
- D2 variance tree: one metric at a time (EBITDA and each P&L line), three shown, the rest added; removable.
- Verified: `e2e/tests/metric-explorer.spec.ts` (5), shap-drivers, executive-fit, executive-popups, review-b03
  (25 passed); `auto_ontology/server/metrics` and `packs/tests` (134 passed). Not tested by an API test:
  `/api/metrics/{id}/monthly` (checked by hand on demo_mena_energy_001).

## 19 Nov 2026 — Predictive Admin V3: quality policy (slice 1) and the studio frame

- Source: `docs/specs/Frontier_Finance_Predictive_Admin_V3_React_Claude_Package.zip` (reference HTML + implementation
  prompt). Followed its layout and flow in the house style; its synthetic figures and people are not used.
- Quality policy: `predict/policy.py`, table `pi_policy_version` (versioned, audited, admin only, range-checked, 409 on
  a stale save), `GET/PUT /api/predict/policy`; read by `store.settings`, the discovery pre-test and every new
  specification (looser criteria need an administrator and a reason). Four proposed keys are stored; measured in slice 2.
- Studio frame (`frontend/components/predict/Studio.tsx`, area `studio` of `ModelsView`): lifecycle rail, Overview with
  the policy, Quick Help with the eight stages and per-screen guidance. MLflow container restarted (it had stopped).
- Verified: `predict/tests` (73 passed), `e2e/tests/predict.spec.ts` + `wizard.spec.ts` (all passed, incl. the MLflow
  tests once MLflow ran again). Screenshots: `docs/verification/2026-11-19-quality-policy/`.
- Not yet: risk checks (overfit, origin spread, top-1/top-2), driver lineage, row placement, external sources,
  AutoGluon pre-test states — slices 2–7.

## 19 Nov 2026 — Predictive Admin V3: model risk checks (slice 2)

- `predict/risk.py`: overfitting gap (in-sample vs rolling one-step WAPE), origin stability, bias by horizon band and
  calendar quarter, top-1/top-2 feature dependence with a drop-the-largest-driver re-backtest, leakage gate. Recorded
  at training (`evidence.risk`, `evidence.in_sample`); a review fails its acceptance criterion; missing evidence is
  "not measured", never a pass. Older versions are measured on read from their stored backtests.
- `GET /api/predict/experiments/{id}/models` returns `risk`, `risk_recorded`. Screen: 03 Test & drivers — Risk column,
  "Could this model mislead?" cards per candidate, the run log folded to its last step.
- Verified: `predict/tests` (79 passed, 4 skipped), e2e risk test and the experiments test passed against the dev
  stack (:3005 → :3011); two experiments run on the Fleet diesel spec (90, 91) to record the checks. Screenshots:
  `docs/verification/2026-11-19-risk-checks/`.
- Not yet: driver lineage, row placement, external sources, AutoGluon pre-test states (slices 3–7). AutoGluon was not
  in runs 90/91: the dev API container is not on the `automl` network.

## 19 Nov 2026 — Forecast & Outlook: approved models only, a complete plan, plain words, KPI cards

- `approved_series` on a pack tile: the model's series (and a candidate's forecast figures) only for predictions
  with an official forecast run in the governance store (`dashboards.approved_predictions`); metric rows carry
  `model_approved`. The forecast block reads its drivers, their history, the back-test and the lineage from the detail
  tile `explorer_detail` (the SQL guard allows 20,000 characters per statement, binding included).
- Draft Budget FY27 v1 in Corvane's warehouse (`dev_tools/seed_corvane_fy27_budget.py`, also run by
  `gen_corvane_fpa.py`); the block's plan reads each month's own fiscal-year budget.
- The list shows the year as it lands (actual + finance's forecast, or the approved model for production); KPI strip
  without empty cards (finance's own forecast accuracy, actual to date, forecast vs prior year), each opening a chart.
- Corvane's six FP&A registry metrics (`modules/fpa_cockpit/metrics.yaml`) ship as drafts and were approved by
  Corvane's administrator on the owner's instruction (reason recorded in the version store).
- Dev API runs without `--reload` (`scripts/dev-api.sh`, 3 GB): the watcher kept killing the worker on the bind mount.
- Verified: metric-explorer (5), shap-drivers, executive-fit, review-b03 (B03-F3 updated: a model that is not approved
  never shows) — 26 passed; `metrics` tests incl. `test_fpa_cockpit_metrics.py`.

## 19 Nov 2026 — Scenario Planning: the driver bridge and named what-ifs

- `auto_ontology/server/fpa_cockpit/bridge.py` + `GET/POST /api/fpa-cockpit/bridge`: the next twelve months of Group
  EBITDA on finance's plan path (latest estimate, then next year's budget), with drivers moved in %: Brent (measured
  pass-through × upstream volume × days), crack spread (refinery throughput × days), gas (midstream throughput × days ×
  1,037 MMBtu/mmscf), upstream production (upstream revenue × %), cost inflation (operating cost and G&A × %). Each POST
  is audited; nothing is written to a plan version.
- Named what-ifs in the warehouse (`fpa_store.scenario_preset`, contract entity `scenario_preset`, seeded by
  `dev_tools/seed_corvane_scenarios.py`); the screen `frontend/components/packs/ScenarioBridge.tsx` (tile type
  `scenario_bridge`, fit grid). The earlier model what-if (`scenario`) stays as a detail tile, labelled not approved.
- `forecasting.fit_scenario_model` (`--scenario-only`): a twelve-month driver model, fitted and saved, not used on the
  screen (no back-test at that horizon; it cannot move a driver beyond its history).
- Verified: `fpa_cockpit/tests/test_bridge.py` (3), `e2e/tests/scenario-bridge.spec.ts` (light and dark).

## 19 Nov 2026 — Predictive Admin V3: driver lineage (slice 3)

- `predict/lineage.py`, `GET /api/predict/models/{id}/lineage`: per version the target and drivers from connector to
  column, resolved against the catalog (missing sources shown as not found), with transformation, availability, unit,
  data owner, attribution share, run and data version; source redacted for people without a predictions role.
- Screen: 03 Test & drivers, "Where does each input come from?" below the risk checks, following the picked candidate
  (`DriverLineage.tsx`, `RiskChecks` `after` slot).
- Verified: `predict/tests` (82 passed, 4 skipped); e2e lineage + risk tests 7/7 over three repeats against the dev
  stack (:3005 → :3011). Earlier repeats failed while another session ran Playwright and restarted the API at the same
  time (shared results folder, new experiments mid-test); not a defect of this change. Screenshots:
  `docs/verification/2026-11-19-driver-lineage/`.
- Not yet: row placement and publish job, external sources, AutoGluon pre-test states (slices 4–7). No catalog table has
  a data owner yet; the screen says so.

## 19 Nov 2026 — Predictive Admin V3: studio layout and Quick Help (slice 4)

- A headline per studio screen, the 01–05 step ribbon, and 03 Test & drivers opening on the model summary (recommended
  model or best candidate vs the best baseline, WAPE per origin, holdout chart with the 80% interval, four tiles);
  Quick Help with who decides, what happens next and definitions, linked from each policy threshold.
- API: experiment models carry `per_origin` and `history` (months, first, last).
- Fixed on the way: the policy inputs kept their label when a "What is this?" button was added inside the `<label>`
  (explicit `for`); the phone rail strip keeps the current step in view.
- Verified: e2e studio test, the policy test and the admin console test passed; full predict + wizard suite run (result
  in the commit's notes). Screenshots of all seven steps: `docs/verification/2026-11-19-studio-layout/`.
- Not yet: row placement and publish job, external sources, AutoGluon pre-test states (slices 5–7).

## 19 Nov 2026 — Driver analysis: business drivers, impact in words, correlation % (owner request)

- `insights.drivers`: `business_drivers` (impact this month, correlation of levels and of monthly changes, months,
  attribution share, sentence), `kind`/`why` per waterfall step, `driver_model` for a model without drivers; lag rows
  show the metric's own change (was the inverted feature value). `_fig` replaces a shadowed `_short`.
- `DriverImpact.tsx`: Business drivers block, "no business drivers" note with a switch, "In words"; ModelsView opens the
  driver analysis on the driver model.
- Also in this change: the experiments page asked for each experiment's models once instead of on every state change
  (208 → 22 requests in 28 s on the dev server; the training data loaded in 4 s instead of 10).
- Verified: `predict/tests` 84 passed; e2e driver-analysis test passed and cross-checks the correlation with
  `drivers/xy`.

## 19 Nov 2026 — The studio steps follow the selected prediction (owner request)

- `predict/progress.py`, `GET /api/predict/specs/{id}/progress`; the ribbon's Prediction picker (`?p=`), step states,
  "Next" line; Configure, Test & drivers, Approvals and Publish & place show only the selected prediction.
- Verified: `predict/tests/test_progress.py` (3 passed); e2e tests that open a studio step now select their prediction.
  Screenshots: `docs/verification/2026-11-19-selected-prediction/`.

## 19 Nov 2026 — Predictive Admin V3: dashboard row placement and the publish job (slice 5)

- `predict/placement.py`: registry from the dashboard catalog (module → dashboard → Forecast row), validation (422),
  publish job with steps, idempotency and retry; routes in `insights.py`; widgets show the authorised version's run only.
- Screens: Publish & place (row picker, Publish jobs), each dashboard's Forecast row (`PackDashboard`).
- Verified: `predict/tests` 91 passed (4 new placement tests); e2e placement test passed (registry equals the catalog,
  422 for a made-up place, needs attention without a deployment, live job, idempotent repeat, row on the dashboard,
  cleaned up). Screenshots: `docs/verification/2026-11-19-dashboard-placement/` (the dashboard before shot caught another
  session's build error; said so in its README).

## 19 Nov 2026 — Predictive Admin V3: external driver discovery behind a switch (slice 6)

- `predict/external.py`: organisation switch, allowlisted providers with honest states (NASA POWER and ECB live; World
  Bank Pink Sheet no API; EIA not configured without a key), catalogs read with a timeout and a daily cache and filtered
  locally, candidates with the specification's flow (owner review and licence check decided; later steps not built;
  never in a model). Routes in `predict/router.py`; panel `ExternalDrivers.tsx` in Test & drivers.
- Verified: outbound reach checked from the API container (NASA, ECB, World Bank 200; EIA 403 without key);
  `predict/tests` with 4 new tests; e2e external discovery test passed (switch, 409 when off, states, 422 for a
  non-allowlisted provider, live search, licence and link, proposal, never in a model, switch restored).
- The Azirra demo has the switch on (switched on while testing, reason recorded).


## 19 Nov 2026 — Forecast & Outlook as the owner's photos: forecasts by metric, the detail as a pop-up

- `fpa-forecast.yaml`: tile `metrics` (`forecast_table`, `ForecastTable.tsx`): Production volume, Net revenue,
  Operating costs, EBITDA and Operating cash flow over the next twelve months — the forecast is the approved run's own
  (`_approved_totals` in `packs/dashboards.py`; *Awaiting approval* otherwise), model, back-test accuracy, best other
  candidate, vs plan (latest estimate for this year's open months, the newest budget after) and vs prior year. A row
  opens the explorer as the **Forecast detail** pop-up (`MetricExplorer` `single`): candidate cards, a KPI line, tabs
  Metrics (chart + month-by-month table) · Drivers · Accuracy & back-test · Assumptions & lineage, AI Insights beside.
  The explorer reads every metric of `forecast_series` (Operating costs and Operating cash flow included; plan and
  latest estimate for operating costs); a year figure is left empty where nothing forecasts the open months.
- `fpa_cockpit/forecasting.py`: horizon 12 (train on the earlier years, test on the last, forecast the next); the
  sensitivity and price cases stay on the fiscal year's open months. The drivers now reach back as far as the series:
  `gen_corvane_fpa.py` writes `fpa_series.market_driver_monthly` (Brent, crack, gas, cost indices) and legacy months for
  FX and throughput from Jan 2022; `forecast_driver` and the binding's `driver_series` read it (49 tables).
- Verified: generator tests (7); cockpit run 12-month back-tests over 6 origins for every engine; e2e
  `metric-explorer.spec.ts` (4), `executive-fit.spec.ts` (13), `corvane-fpa.spec.ts`, `scenario-planner.spec.ts` passed
  (three timing failures under two workers passed when run alone); screenshots `docs/verification/2026-11-19-forecast-table/`.

## 19 Nov 2026 — Predictive Admin V3: AutoML in the pre-test, honest states (slice 7)

- `engines.automl_state`, bounded backtest origins and failure reasons; `discovery.pretest` adds AutoGluon when the
  organisation's `automl_pretest` switch is on; `GET /api/predict/automl`, `PUT /api/predict/automl/switch`; driver
  analysis "Not available for this model" for AutoGluon; worker `/health` reports its time limit (needs a worker rebuild).
- Screens: AutoML card on Ontology scan; per-experiment AutoGluon line in Test & drivers.
- Verified: a real pre-test with AutoGluon 1.6.3 on Fleet diesel (29 s; fails the criteria against the seasonal
  baseline); `predict/tests` 100 passed; full predict + wizard e2e 20 of 21 (MLflow: the dev API has no MLflow
  address). The dev API container was connected to the `auto-ontology_automl` network for the real pre-test, then
  disconnected again: with AutoGluon in every experiment the e2e run on the shared, overloaded machine (load 243) timed
  out. The wizard test now accepts AutoGluon's "not available for this model" as the chosen model's drivers, and the
  driver analysis opens on a model whose contributions can be shown.


## 19 Nov 2026 — Corvane's forecasts approved; the page names the approved model

- Owner instruction ("usually another person, but an administrator can overrule"): administrator mode already lets one
  administrator decide alone (`governance.solo_admin`, audited as a single-administrator decision). The Corvane
  administrator approved and deployed the most accurate passing version of the eight predictions with a reason, and
  made official 12-month runs.
- `predict/dataset.py`: a source with one row per month dated on the 1st (a monthly table) holds whole months; its last
  month is no longer cut as "partial" (official runs had stopped at September). Test in `test_data_quality.py`.
- `packs/dashboards.py`: an approved prediction's rows name the approved version — `_approved_model_figures` (forecast
  table), `_governed_candidates` (the detail's candidate cards and the metric row's model), `_governed_health` (tile
  option `governed_models`, Model health).
- Verified: `test_data_quality.py` (21); e2e `metric-explorer.spec.ts` (5) and the forecast fit checks passed;
  screenshots `docs/verification/2026-11-19-approved-forecasts/`.

## 19 Nov 2026 — Units in the variance tree; Scenario Planning without a gap, visible cases and its scenario agent

- `fpa-performance.yaml` tree: not only USD (owner) — Production volume (kboe/d by field), Refinery throughput
  (kbbl/d), Retail sales (ML), Gas throughput (MMscfd) from `ops.production_monthly` against each asset's plan, and the
  EBITDA margin by segment in percentage points; every row carries `unit` and `fmt`, and `VarianceTree` writes the unit
  beside the value.
- `fpa_cockpit/planner.py`: when next year is planned, the months between the last actual and January are bridge
  months on this year's latest estimate, moved by the drivers too, so every path runs on from the last actual (the
  year's figures still count the planned year only).
- `charts.tsx` `LineChart` band: optional fill strength and coloured upper and lower edges named at their end; the
  planner draws Best case (green) and Worst case (red) that way.
- Scenario chat: `POST /api/fpa-cockpit/planner/chat` runs the new module agent `fpa_cockpit.scenario_agent`
  (`modules/fpa_cockpit/agents/scenario_agent.yaml`; read and propose only) on the what-if's rows plus each driver's
  swing at its up and down case (computed by the planner), checks every figure and retries once; the answer comes with
  a card of the planner's own figures. `PlannerChat` keeps the conversation, chips apply a scenario or ask a common
  question.
- Verified: e2e `scenario-planner.spec.ts` (2, incl. no gap, named cases, the agent answering),
  `metric-explorer.spec.ts` variance tree, `corvane-fpa.spec.ts` Scenario Planning and Performance, `executive-fit`
  fpa-performance (4 sizes); the agent's run recorded in ai_agent_run; screenshots
  `docs/verification/2026-11-19-units-scenario-chart/`.

## 19 Nov 2026 — Scenario chat: two example questions, as the Chief of Staff

- `ScenarioPlanner.tsx` `PlannerChat`: the eleven chips are replaced by the Chief of Staff's suggestion row (↳ and at
  most two white glass pills, `chatPage/suggest.module.css`); scenarios and Reset stay in the Drivers tab. Verified:
  `scenario-planner.spec.ts` (2, incl. exactly two examples); screenshots `docs/verification/2026-11-19-scenario-chat-examples/`.

## 19 Nov 2026 — The studio follows the reference: one dark pill, the summary first (owner request)

- Owner: "adhere the html more, I'm seeing 2 times testing". `Studio.tsx`: rail with icons, light current marker,
  folded model lab, roles at the foot; ribbon with the reference's short labels and arrows; `PredictionPicker` in the
  header. `ModelsView.tsx`: eyebrow, header actions (picker, Submit for approval), Test & drivers without its own card
  header, the run line under the summary. e2e rail/ribbon assertions updated (one dark pill checked).
- Screenshots: `docs/verification/2026-11-19-studio-follows-reference/`.


## 19 Nov 2026 — Scenario Planning: Production volume and Capex rows; orphaned experiments closed

- `seed_corvane_fy27_budget.py`: the draft FY27 budget also writes the capital budget (`capex.capex_monthly`, each
  2026 month +3%) and the production plan (`ops.production_monthly`, each asset's 2026 plan level for Nov 2026 – Dec
  2027, no actual). Dashboards read these tables by closed period or fiscal year, so the future rows change nothing
  else (Executive Overview, Performance & Variance specs pass).
- `planner.py` `_volume_and_capex`: Production volume (kboe/d; actuals then plan, moved by the Upstream production
  driver; the year's average) and Capex (USD m by segment; actual, latest estimate or budget; no driver) as `fixed`
  rows of the table; the scenario agent's evidence rows carry each line's unit.
- Seven prediction experiments left `running` by API restarts (39, 94–99) closed as failed with the reason and an
  audit line (`experiment_interrupted`); not automated on start-up, because two APIs share platform_store.
- Verified: `scenario-planner.spec.ts` (3, incl. the two rows), `corvane-fpa.spec.ts` Scenario Planning, Executive
  Overview and Performance; screenshots `docs/verification/2026-11-19-planner-capex-volume/`.

## 19 Nov 2026 — Review of the prediction admin screens against the reference (owner request)

- Overview, Ontology scan, Configure (`BusinessSetup.tsx`), Approvals (`ApprovalQueue.tsx`), Publish & place and Live
  & monitor brought in line with the reference HTML and the house rules; short policy labels; names instead of e-mails;
  green good-news chips. Details and screenshots: `docs/verification/2026-11-19-studio-review/`.
- Verified: predict + wizard e2e 20 of 21 on the dev stack (MLflow: no address on the dev API), the new review test
  passed; `predict/tests/test_policy.py` passed.


## 19 Nov 2026 — UX fixes from the prediction admin screen review

- The eleven points of `docs/verification/2026-11-19-ux-review/`: phone rail, cut version table, withdrawn widgets,
  Test & drivers sub-tabs (`StudioTestTabs.tsx`), compact driver sources, Live & monitor register
  (`ProductionMonitor.tsx`), Publish & place in the reference order, closable Quick Help, phone icon rail, approvals
  list label, scan-card history line (`GET /api/predict/candidates/{id}/history`).
- Verified: predict + wizard e2e 21 of 23 on the dev stack (MLflow test fails there: MLflow out of memory; one
  skipped), `predict/tests` incl. `test_history_tail.py`; tsc, eslint, prettier. Screenshots
  `docs/verification/2026-11-19-ux-fixes/`.

## 19 Nov 2026 — Admin → Agents rebuilt as the Agent Studio

- Owner: "remove the current agent view, build it from scratch using these files, keep the current pictures". The
  old view (`AdminAgents.tsx`, `AdminTeam.tsx`) is removed; `AgentStudio.tsx` + `agentStudio.module.css` follow the
  reference `docs/specs/agent-studio.tsx` (tabs Chief of Staff · Module agents · Functional agents · Tools · Skills,
  agent and skill quick previews, full profile, edit) on the platform's own rows: `/api/harness/v1/sidekick/team`,
  `/api/admin/agents`, `/api/packs/admin/library`, `/api/agents/runs`. No illustrative metric of the reference is
  shown. The agent table Admin → Modules uses moved to `AgentTable.tsx` (with `persona`); the registry's prompt
  governance (`AgentGovernance.tsx`) opens from the studio.
- Verified: e2e `agent-studio.spec.ts` (2); `/admin/agents` and `/admin/tools` without console errors; screenshots
  `docs/verification/2026-11-19-agent-studio/`.
- Follow-up (owner: "still seeing the repetitive stages"): the step ribbon removed; the rail carries the progress
  (✓, status tooltip). Studio e2e passed on dev; screenshots `docs/verification/2026-11-19-steps-once/`.
- Follow-up: Quick Help's eight-stage list removed (the steps live in the rail only). Studio e2e 4 passed on dev;
  screenshots `docs/verification/2026-11-19-quick-help-no-stages/`.

## 19 Nov 2026 — Agent Studio: the Chief of Staff alone, bullets and click-through, edit rights, plugins

- Owner: "the Chief of Staff alone on its page; the exact skills; bullet points and click through on the tools, for
  every screen; module agents one under another with dividers; also the new photos from the HTML; more edit rights;
  plugins like Outlook, SharePoint, Bloomberg — think big". `AgentStudio.tsx`: the Chief of Staff panel, `Bullets` /
  `AgentFacts` in every pop-up, a tool preview, module sections with dividers, the reference's sixteen portraits
  (`public/agents/studio/`) for the registered agents, a Plugins tab and an edit pop-up.
- Edit rights, end to end: `harness/sidekick/settings.py` gains per team agent `team.<id>.skills` (at most five, from
  the library), `.tools` (a subset of its own: only narrowed) and `.instructions` (text, 2,000 characters), validated
  and audited through `settings.change`; `team.effective` applies them where the agent runs (`crew`), its skills' text
  added to its brief; `admin_view` returns what may be edited (`editable`).
- Plugins: `harness/sidekick/plugins.py`, a catalogue of 29 systems with what agents could read and only draft and
  what connecting needs; connected only where the platform reaches it (warehouse, documents, web search, public market
  data when on); a connection is requested through the audited setting `plugins.requested`. No connector to an outside
  system is built or claimed. `GET /api/harness/v1/sidekick/plugins`.
- Verified: `harness/tests/test_sidekick_team_admin.py` (6), e2e `agent-studio.spec.ts` (3); screenshots
  `docs/verification/2026-11-19-agent-studio-edit-plugins/`.

## 19 Nov 2026 — Agent Studio: the Chief of Staff is a functional agent, on top

- Owner: "make the chief of staff agent a functional agent and put it on the top"; "it calls all the other agents
  depended on the module activated for the user".
- Admin → Agents: the Chief of Staff tab is gone; Functional agents opens first with the Chief of Staff panel on top,
  and the panel lists, per module switched on for the organisation, that module's agents ("<module> · module on").
  It says what is true: the Chief of Staff's runtime calls its six specialists; module agents run in their modules.
- Registry: `fpa_cockpit.scenario_agent` was listed as "Not built" because `MODULE_ROLES` did not say where it runs;
  it now names the chat beside Scenario Planning (`fpa_cockpit/router.py`).
- Verified: e2e `agent-studio.spec.ts` (4 passed); screenshots `docs/verification/2026-11-19-chief-of-staff-functional/`.

## 19 Nov 2026 — Agent Studio: how each agent runs (model, effort, hosting, cost limit, plugins)

- Owner: "want to be able to edit much more, like the cost limits, LLM model, where hosted (Azure, etc), plugins".
- `harness/sidekick/runtime.py` with audited settings `agent.<id>.model|effort|hosting|daily_cost_usd|plugins_off` for the
  Chief of Staff and its six specialists, plus `hosting.requested`. Applied where the agents run:
  - **model and effort**: `agent._model` builds the client on `openai/pick~claude~<model>~<effort>`, the gateway's
    model pick; "default" keeps today's behaviour. Each run records the model it ran on.
  - **cost limit**: `crew.run` does not call a specialist at its daily limit and tells the lead; the Chief of Staff
    refuses the turn with the reason. Spend is estimated from `ai_agent_run` today (UTC), as the AI accounting does.
  - **plugins**: one switched off takes its tools away (`team.effective`; the lead's tool list in `ToolKit.tools`).
  - **hosting**: validated against what the platform calls (only its gateway today); other hosts are a request.
    Nothing claims a connection to Azure, AWS or Google.
- `GET /api/harness/v1/sidekick/team` also returns `runtime` (models, efforts, hosts with their status, plugin tools);
  docstring and response model unchanged, so the OpenAPI spec is not affected.
- Verified:
  - `harness/tests/test_sidekick_team_admin.py`: 10 pass, 4 of them new.
  - e2e `agent-studio.spec.ts`: 5 pass.
  - A live save through the dialog, checked in the team API, then reverted.
  - Screenshots: `docs/verification/2026-11-19-agent-runtime-edit/`.
- Not verified: a Chief of Staff run on Opus or Haiku end to end (it costs a model run). The model name is the same
  pick format the chat box sends today.

## 19 Nov 2026 — All dashboards: three across, KPI tile only, against last year and the forecast

- `AllDashboards.tsx`: three cards across; each dashboard read with `tiles=kpis` (new optional parameter of
  `GET /api/packs/dashboards/{id}`: compute only the named tiles); under each headline figure its change against a
  year ago (`prev`) and against the forecast (`fcst`, new optional KPI-row column), coloured by `better`.
- `fpa_cockpit` KPI SQL: Executive Overview's EBITDA, Revenue and Opex carry the same months in the last published
  forecast; Forecast & Outlook's FY forecast carries last year's actual and the previous forecast.
- Verified: `corvane-fpa.spec.ts` 10 passed on dev (incl. the new checks); cold load 6.9 s / 1.2 MB → 2.2 s / 56 KB.
  `modules/fpa_cockpit/tests` has one failure from 8a428d52 (Scenario Planning's bridge tile has no SQL), not this
  change. Screenshots `docs/verification/2026-11-19-all-dashboards/`.

## 19 Nov 2026 — The Chief of Staff calls the agents of the modules switched on

- Owner: "it calls all the other agents depending on the module activated for the user" — "Yes, build it".
- **`team.module_members(modules)`.** Every active module agent of the organisation's modules switched on joins the
  team when the harness can do its own tools (`MODULE_TOOLS`):
  - facts and tile rows → definitions, data and metric reads;
  - approved forecasts → read forecast;
  - the planner's what-if → what if;
  - documents and saved answers → document search.
- **What a module agent gets.** Its brief is its registry role. It gets its module's built-in skills and runs on its
  declared model. Writing tools of a module flow (decision package, analysis note) stay with the Chief of Staff, who
  drafts. An agent with no doable tool (e.g. the workflow reviewer) is not called.
- **How the lead knows them.** The lead's system prompt lists them by id (`team.roster`). `crew.run` accepts them
  beside the six. A module the organisation does not have is refused, and the lead is told.
- **Where their runs go.** Each run is recorded under the module agent's own registry id, so it shows in that agent's
  runs.
- **Switch.** Setting `sidekick.module_agents` (default on, audited) is a switch on the Chief of Staff's edit. The team
  API lists the module agents it calls. The Studio panel says per agent "the Chief of Staff calls it · <tools>".
- **Verified:**
  - `harness/tests/test_sidekick_team_admin.py`: 12 pass, 2 of them new.
  - e2e `agent-studio.spec.ts`: 5 pass.
  - A live run on Corvane: the scenario agent was called and recorded beside the planning & forecasting agent.
  - Screenshots: `docs/verification/2026-11-19-cos-calls-module-agents/`.

## 19 Nov 2026 — Admin → Widgets: the registry as live previews

- `WidgetPreviewGrid.tsx`: every definition as a card with its live preview (`POST /api/widgets/preview`, the
  published revision or the latest draft, two at a time, the Widget library's renderer); the drawable ones first.
  `AdminWidgets.tsx`: Previews | Table, Previews by default.
- `widgets/access.why_not_readable` (the rule of `can_read` in words, the module named by its title) and
  `preview_blocked` per definition in `registry.admin_list`: a card that cannot draw says why.
- Verified: `e2e/tests/admin-widget-previews.spec.ts` passed on dev; `widgets/tests/test_preview_blocked.py` 3 passed.
  Screenshots `docs/verification/2026-11-19-widget-previews/`. `widgets/tests/test_contract.py::
  test_mapping_document_is_current` fails before and after (the mapping document is stale since 13 Nov).

## 19 Nov 2026 — Prediction studio without pop-ups: Configure replaces the wizard and the Details sheet

- Deleted `DeployWizard.tsx` and `predict/wizard.module.css`; `CandidateCards.tsx` without the Details sheet (a card
  opens Configure); new `ConfigureForm.tsx` (business setup, policy, drivers, profile, pre-test; Save & test model).
- Verified: `wizard.spec.ts` 4 passed (the flow test rewritten: scan card → Configure → Save & test → Test & drivers),
  `predict.spec.ts` 20 of 21 on dev (MLflow, known); tsc, eslint. Screenshots `docs/verification/2026-11-19-no-wizard/`.

## 19 Nov 2026 — Admin → Data operations → Data & AI Flow Explorer

The spec is `docs/specs/00_MASTER_CLAUDE_CODE_PROMPT_EN.md` (eight gates). The audit is
`docs/verification/flow-explorer/01-audit.md` and the delivery report `docs/verification/flow-explorer/08-delivery-report.md`.

- **Read model.** `auto_ontology/server/flow/` reads, per request and per organisation, from the records that own them:
  - business ETL from `data_pipeline_run` (the Qarnet GL pipeline and the daily feeds);
  - contract entities as bound (products, all NOT_CERTIFIED: `registry_not_available`);
  - the metric registry and the V48 catalogue;
  - dashboards and prediction specs;
  - the Chief of Staff's runs.

  Edges carry an evidence class: observed, observed read, configured, derived or unknown. A declared edge is never promoted to an observed one.
- **Instrumentation.** `capability_call.observed_resources` holds the relations a completed read resolved in the database. `harness_rag.sidekick_tool_call` links each executed call to its run and agent; it is written by `ToolKit.call`. Both are additive; earlier runs stay "not linked".
- **API.** `/api/admin/data-ops/flow/` with `facets`, `graph`, `nodes/{id}`, `impact`, `agent-runs`, `agent-runs/{id}/events` and `export`.
  - Administrators of the caller's own organisation only.
  - Responses are no-store; bounds are depth 1–6 and 200 nodes / 400 edges.
  - `FRONTIER_FLOW_EXPLORER=0` turns it off.
- **Screen.** `/admin/data-flow` has the Module View, Agent View with replay of recorded events, and Data Lineage.
  - A centered pop-up with six tabs, impact, a quality overlay, search, zoom, Quick Help and export.
  - "View data flow" in Agent Studio's agent preview links to it.
- **Verified:**
  - flow tests 42 pass; sidekick trace 7 pass.
  - The harness suite in the dev container: 709 pass, 1 unrelated failure (`test_measures`), 4 errors from docs files not mounted in the container.
  - e2e `flow-explorer.spec.ts` 7 pass and `agent-studio.spec.ts` 4 pass.
  - A live Corvane run linked six ledger calls and five read tables.
  - Screens: `docs/verification/2026-11-19-flow-explorer/`.
- **Open:**
  - Dagster / OpenLineage are not installed.
  - No product registry or sign-off, and no dashboard access log.
  - No per-entity lineage.
  - Module folders that cite no V48 feature (`fpa_cockpit`, `fpa_v3`, …) await an owner's mapping.

## 19 Nov 2026 — One forecast widget, the prediction its variable

- `widgets/providers/approved_forecast.py`: one generated definition `FCST-01` "Approved forecast" with the filter
  `forecast_spec_id` (new type `prediction`, `schemas.FilterField`, checked in `validators.check_config`); choices
  from `scope-options` (`predictions`); without a choice the first approved forecast, said on its face. The
  per-prediction `FCST-<n>` ids are retired from the listings and still resolve for saved widgets and Home.
- Widget library controls and the Admin preview card offer the prediction (`WidgetLibrary.Controls`,
  `WidgetPreviewGrid`).
- Verified in Docker (harness test image): `widgets/tests` + `work/tests/test_home_widgets.py` 65 passed (incl. the
  updated `test_approved_forecasts.py` and a new no-choice test; the known stale mapping document fails as before);
  `e2e/tests/admin-widget-previews.spec.ts` passed on dev. Screenshots
  `docs/verification/2026-11-19-one-forecast-widget/`. Decision: ADR-widget-registry addendum.

## 2026-11-20 — AI Cockpit: no decision card under the brief; two blocks per brief section; compact closed tasks

Owner: remove the decision-in-focus card, no scrolling or hover growth in the Morning brief (two observations per
section, then expand on a click), closed tasks still looked open. `HomeCockpit.tsx` drops the Focus card (prepared
decisions stay as AI Insights cards); `MorningBrief.tsx` shows `PER_SECTION = 2` blocks with "Show n more", no inner
scroll, "Edit the prompt" on the meta line; `home.module.css` gives a closed task no gaps. Verified: lint, tsc,
by hand in the dev app, `docs/verification/2026-11-20-cockpit-brief-widgets/`.

## 2026-11-20 — Morning brief: at most four blocks per section, always

Owner: "always in the system prompt, at most 3-4 points per category". The standard prompt asks for three or four
blocks per section (one top priority); `SECTION_RULE` is appended to every prompt, the organisation's and the person's
too; `ground()` keeps at most `MAX_PER_SECTION = 4` per section and one "top", the rest recorded as dropped. Verified:
`test_a_section_keeps_at_most_four_blocks_and_the_rule_is_always_stated` (the database-backed brief tests could not
run here: no reachable test database).

## 2026-11-20 — Admin → Modules: a module's workflows with their screens

Owner: "the workspaces must also be in the modules in Admin, here for Budgeting & FP&A; an interactive view of the
screens". `components/admin/ModuleWorkflows.tsx` (under each product module in `AdminModules.tsx`) reads the
published process templates of the module (`/api/processes/startable`, `/api/admin/processes/templates[/{id}]`):
one lane per workflow with its steps, gates (`HUMAN_APPROVAL`) and active count; a step opens its screen (form
fields, options, who, due, separation of duties) with Back / Next through the workflow. Read-only; templates change
in Processes. Verified: `e2e/tests/module-workflows.spec.ts` (passed), lint, tsc, `docs/verification/2026-11-20-module-workflows/`.

## 2026-11-20 — Home: Agent tasks as a folded section

Owner: "a section with Agent tasks, folded like Tasks; a long agent job like making a PPT". `HomeCockpit.tsx`: the
agent runs of the Home overview (`agent_runs`) are listed in an "Agent tasks" fold under Tasks, each with its state,
a working bar and Review / Open; the stale "in the decision card" line now points at AI Insights. Verified: lint,
tsc, screenshots in `docs/verification/2026-11-20-agent-tasks/`. Long jobs reach the list only when they are
recorded as an agent run on a work item.

## 2026-11-20 — Budgeting & FP&A: the nine workspaces as module templates, shown in Admin → Modules

Owner: "Yes, build the nine" and "these are the Budgeting & FP&A Work Spaces" (not only Corvane). The V3 requirements
§11 W1–W9 are module templates `modules/budgeting_fpa/processes/WS01…WS09_*.yaml` (`template_key` WS1–WS9, family
`budgeting_fpa_workspaces`): one step per screen with its owner, the spec's agent support as preparation, every gate a
HUMAN_APPROVAL that returns to a named screen with a reason, decisions gated (D10). The business unit head is named
when a workspace starts (no BU-head role exists). Gate controls are not listed: no registered check exists for them.
`GET /api/admin/modules/{module_id}/workflows` (work router, relayed by `app/api/admin/modules`) serves a module's own
definitions; `ModuleWorkflows.tsx` shows them as "The module's workspaces" above what the organisation published.
Verified: every template validates; the stage counts in `test_module_contract_and_templates` (its older dashboards
assertion fails before and after this change); `e2e/tests/module-workflows.spec.ts` passed. An organisation runs one
after adopting and publishing it in Processes.
## 2026-11-20 — Decision: the single-administrator exception for model approval restored

Owner decision (verbatim: "Restore exception"), after the screen audit's c8679dcf removed it. Separation of duties
stays when the organisation has another administrator: the developer of a model (or writer of a specification) never
validates, approves, overrides, deploys or rolls it back. In administrator mode, when the developer is the
organisation's **only** administrator, they may decide on their own model or specification, as the rule of 10 Nov
2026 said; each such decision is audited with its reason and flagged `self_approval` (`predict/governance.py`:
`only_admin`, `self_decision`, `counted_developers`). Separated mode is unchanged. Verified:
`predict/tests/test_four_eyes.py` (three new tests: the only administrator decides and is flagged; the exception ends
with a second administrator; the only administrator approves their own specification), predict tests 106 passed.

## 2026-11-20 — Admin → Modules: yellow switches, agent faces and passports, neutral workflow steps

Owner: "a yellow toggle on the right to switch them on and off", "an icon before the name", "the agent passport of the
Agent Store when I press it", "remove the overlap", "the steps not yellow, all neutral". `AdminModules.tsx`: one
`Toggle` (role switch, yellow when on) on each module row (the organisation's package; disabled with the reason where
none is set up), on each package and on each feature; each feature's agent shows its face (its 3D figure, else its
initial) and links to `/admin/agents?agent=<name>`, which opens its profile (`AgentStudio.tsx`). `ModuleWorkflows.tsx`
shows only the module's own workspaces (what an organisation published stays in Processes); every step is neutral and
only an approval counts as a gate. Verified: lint, tsc, `module-workflows.spec.ts`, screenshots at 1440 and 390 px
with no horizontal scroll.

## 2026-11-20 — Admin → Modules: each agent and each switch once

Owner: "still overlap". A feature's agent is listed once, in its feature's row, now with its runs, tokens and cost
(30 days, from the module roster); the package's agents section under the product module lists only the agents
across the module ("Agents across the module", `ModuleRoster acrossOnly`), the module total unchanged. The package
card under a product module has no switch of its own: the module row's yellow switch turns the package on or off
(deprecated modules keep theirs). Verified: lint, tsc, `module-workflows.spec.ts`, screenshots at 1440 px.

## 2026-11-20 — Admin → Modules: one agents table per module, placeholders for every module

Owner: "merge the feature section into this, for all modules" and "the placeholder like Budgeting & FP&A for all the
other modules". `ModuleRoster.ModuleAgentsTable` is the one table of a module: each feature with its agent (face,
name, title, what it does, linked to its passport), what it may do, its runs, tokens and cost (30 days), the feature's
switch; then the agents across the module and the module total. The package's separate agents section is gone under
a product module. A module without a package shows "<module> for <organisation> · Not set up yet" under What runs,
and Workflows shows "No workspaces defined yet" until its package defines them. Verified: lint, tsc,
`module-workflows.spec.ts`, screenshots of Budgeting & FP&A and Risk, Tax & Compliance.

## 2026-11-20 – 2026-11-22 — Admin → Data operations (sources, pipelines, checks, close, incidents, Dagster)

Owner, 20–22 Nov 2026 ("real data plus the catalogue", "only an admin", "end to end", "install Dagster for real",
"period-close readiness", "finance checks", "incidents", "incremental and schema changes"). Admin → Data operations →
Sources and pipelines (`/admin/data-operations`, `auto_ontology/server/data_operations.py`, the
`frontend/components/dataOperations/` components) reads the organisation's connections, catalog and ontology counts,
documents, pipeline runs (`data_pipeline_run`) and their checks; New connection runs nine real steps
(`data_ops/copy_pipeline.py`: full or incremental loads, schema snapshot and drift, re-sync, approve) orchestrated by
Dagster (`orchestration/dagster/`, compose services `dagster-webserver`/`dagster-daemon`); Close
(`data_ops/close.py`: loaded, reconciled, finance checks within USD 1,000, certification by a person with a
fingerprint), Incidents (`data_ops/incidents.py`: one per occurrence of a signal, swept hourly), Orchestration
(Dagster's assets, schedules and runs in the app; its own UI for platform administrators only). Organisations may add
source databases (`tenancy.add_source_database`, `tenant_setup.added_sources`). Verified: backend tests
(`auto_ontology/server/tests/test_data_operations.py`, 13), database drills (incremental, deletion, schema add /
retype; incidents lifecycle), Playwright walks of the nine steps; screenshots in `docs/verification/2026-11-2*-data-*`,
`-period-close`, `-finance-checks`, `-incidents`, `-nine-steps-check`, `-incremental-schema`. Docs:
`docs/DATA_OPERATIONS.md`.

**Production review (22 Nov 2026)** — owner: "something really production-ready that can be shown to real clients".
Fixed (commits e8a6cd79, 45b7f4b6, 6a1285ca, 856f122f): quoted identifiers, staging-table swap, one run per pipeline,
snapshot reads, failed sources recorded, float tolerance, sslmode, target-schema guard; provisioned sources only, exact
Dagster job matching, Dagster links for platform administrators only, a minimal Dagster environment; incidents per
failure streak and per failed-check set, every certified month watched, partial sweeps; open months not certifiable,
a missing EBITDA series not applicable; an admin audit line per action; publish errors handled; the treasury tutorial
for Corvane only. Verified: `test_data_operations.py` (17 passing); a database drill (guard, clash, swap with reads
during the load, lock, failed source); a copy and a reconcile job run through Dagster with the reduced environment; a
live sweep for Corvane and Cedarline; before/after screenshots in `docs/verification/2026-11-22-production-review/`.
Open: certification role separation, a login in front of Dagster's UI, mapping beyond 1:1, close feeds beyond Corvane
(`docs/DATA_OPERATIONS.md`, "Production review").
## 2026-11-22 — Realtime Voice Engine RV-00: baseline and local proof of concept (branch feat/voice-rv00)

Spec: `docs/specs/FRONTIER_FINANCE_REALTIME_VOICE_ENGINE_SPEC_v1.md` (product owner, 22 Nov 2026), stored as delivered.
`docs/voice/RV-00-baseline.md` records every legacy speech call site (engines.ts, VoiceMode, CallNotch with its second
getUserMedia, Dictation, ReadAloud, `/api/ecl-dashboard/transcribe`) and the chat contract voice must keep. Proof of
concept, native on the M1 Max: speech-to-speech 1.1.0 (Python 3.11.12, MLX) with Parakeet TDT 0.6b-v3, Kokoro-82M
`af_heart`/`a`, Silero + smart-turn-v3, bound to 127.0.0.1:8765; probe `docs/voice/probe/realtime_probe.py`, 10 synthetic
English prompts + one barge-in. Executed: partial before final 10/10 PASS; barge-in cancel with no old audio PASS (n=1);
first partial p95 2,913 ms FAIL; transcript events on the socket 5–15 s after end of speech (server-side VAD/STT
fast) — open finding; server footprint 10 GB (peak 12 GB) under 23 GB swap — latencies not a valid baseline; the
local LLM invented finance answers (why RV-02's bridge is mandatory); Kokoro defaults to `bm_fable` and preloads es/fr
voices. NOT RUN: real microphone, WebRTC, visemes, non-English, 30-prompt benchmark, licence review per model, UI
screenshots. Nothing in the app changed; the legacy speech paths still run.

## 2026-11-22 — Realtime Voice Engine RV-01/RV-02: gateway, typed client, Chief of Staff bridge (branch feat/voice-rv01)

`auto_ontology/server/voice/` (grants, routes, WebSocket gateway, OpenAI-compatible bridge to `POST /api/chat/completions`
as the session's user), `frontend/lib/voice/realtime/` (typed events, normalizer, AudioWorklet mic, player, session
controller) and the `/api/voice` relay. Executed: 9 backend and 5 frontend unit tests PASS; 6/6 live negative checks
on the running gateway PASS; live end to end as Corvane's CFO answered with the Chief of Staff's figures, identical to
the chat (n=1); speech server 4.1 GB without its own LLM. Open: the turn commits only with the first answer text
(owner decision on a spoken acknowledgement), spoken choice lists, barge-in through the gateway and conversation
persistence NOT RUN. Details: `docs/voice/RV-01-02-gateway-bridge.md`. Not wired into the voice UI yet (RV-05).

## 2026-11-22 — Realtime voice RV-05 (first part): Voice Mode and Call Notch on the engine, British voice (branch feat/voice-rv01)

Owner decisions 22 Nov 2026: a natural British female voice (Kokoro `bf_emma`, lang `b`, en-GB; `bf_isabella` next to
try) instead of the spec's en-US `af_heart`; a short fixed spoken acknowledgement while the Chief of Staff works.
Voice Mode (`VoiceMode.tsx`, now a shared `VoiceScreen` and a `RealtimeVoiceSession`) and Call Notch (`CallNotch.tsx`)
run on the realtime engine when `/api/voice/config` says it is on (a platform switch, `VOICE_ENABLED`; the browser
speech remains only where it is off); the call answers in the open conversation (created on demand, no URL change),
the chat reloads it after each answer; Call Notch sends what the page showed at the start of the call as `evidence`
(stored on the session, passed by the bridge) and its waveform reads the session's own microphone; both screens show
why they do not hear (microphone blocked, engine down, busy) instead of a silent "Listening". The speech server runs
with `--stream_batch_sentences 1`, and the acknowledgement is followed by an ellipsis because speech-to-speech speaks
a sentence only once the next has begun. Verified: 10 backend + 5 frontend unit tests, lint, tsc; live through the
gateway as Corvane's CFO into a conversation: final transcript 1.9 s after the end of speech (was 10–13 s), first
audio 2.7 s after it, the Chief of Staff's figures (1,482 USD m October 2026); Voice Mode on :3006 opens on the engine
and shows the blocked-microphone notice in the built-in browser. NOT RUN: a real microphone (the owner's test in
Chrome), Call Notch live, lip-sync from the audio, spoken choice lists, a voice server stuck "draining" after a long
answer blocks the next call until it frees.

## 2026-11-22 — Realtime voice: audio starts in the click, the call opens with a greeting (branch feat/voice-rv01)

Owner: "not even hearing anything; in the notch she doesn't greet me". Chrome keeps an AudioContext made after the
click suspended, and a call first fetches a session and the microphone: `primeVoiceAudio()` (`lib/voice/realtime/
audio.ts`) now makes and resumes the playback and microphone contexts in the Talk and Call Notch clicks, and the
session uses them. The gateway asks for a first response when the call opens; the bridge answers a response without
any words of the person by a fixed greeting in the agent's name ("Hi, I'm Salma. What would you like to know?";
`agent_name` on the session). Verified: 11 backend + 5 frontend unit tests, lint, tsc; live the greeting arrives 1.1 s
after the call opens. NOT RUN: the owner's real microphone and speakers in Chrome.

## 2026-11-22 — Realtime voice: captions in step with the voice, lip-sync, numbered choices, Isabella (branch feat/voice-rv01)

Owner after the first live test ("text written as a whole, then she speaks; no lip-sync; she could just say option 1,
2, 3 or other; let's try Isabella"). The player now reports its clock, when its queue ends and the loudness of what it
plays; the session times each spoken stretch of an answer against the audio, so Voice Mode and Call Notch show the
words as they are heard, and the figure's mouth opens with the voice's own loudness (no visemes from the engine yet).
The bridge reads the Chief of Staff's choices ("question\n\nA · B · C") as "Option 1, A. Option 2, B. … Or tell me
something else." The default voice is Kokoro `bf_isabella` (en-GB). Verified: 12 backend + 5 frontend unit tests, lint,
tsc. NOT RUN: the owner's ears on Isabella, caption timing and lip-sync by eye in Chrome.

## 2026-11-22 — Realtime voice: the greeting is played by the page (branch feat/voice-rv01)

On the shared stack the greeting the gateway asked of the speech server (`response.create` outside a turn) left the
next answer marked stale: speech-to-speech 1.1.0 cancelled it as soon as its first words arrived ("TTS generation
cancelled (interruption)"). The greeting is now a recording per agent name and voice (`frontend/public/voice/
greetings/<voice>/<name>.wav`, made with the same Kokoro voice by `docs/voice/probe/make_greetings.py`), played by
the session's player at the start of the call with captions, and stopped when the person speaks over it; the gateway
and the bridge no longer greet. Verified: 11 backend + 5 frontend unit tests, lint, tsc; the probe with the server-side
greeting reproduced the cancelled answer (`serve-3000.log`). NOT RUN: the recorded greeting live in Chrome.

## 2026-11-22 — FF-V-00 independent finance test baseline (ROADMAP V3.1 M0) — TEST_VERIFIED (M0 scope)

Branch `feat/ff-v-00-baseline-goldens` (PR #18, not merged) from `main` @ `3e7f30388dd8b9aacb22a97fece9ade519058352`;
commits `fb1fcdcb` … `47f296cb` and the documentation commits. No production code changed.

- **Fixture** `dev_tools/fixtures/ff_v00/` 1.5.0 (Halvard Energy Group, fictional): sha256 fixture.json
  `e3ca0c43…`, goldens.json `3427ed04…`, cockpit_schema.sql `7cf25efb…`
  (full values in `MANIFEST.json`). Closed months 2026-06, 2026-10, 2026-11; budget also for open 2026-12.
- **Owner decisions** (22 Nov 2026): 'Actual vs Forecast' compares with the last approved forecast, shown to users as
  'Last Approved Forecast (Sept)'. Methods A1–A8 and Q1 decided by delegation the same day (`docs/verification/2026-11-22-ff-v00-baseline/OWNER_DECISIONS.md`).
- **Final run at `47f296cb`** (PostgreSQL via `pp-pgfwd` 127.0.0.1:55432): `check` 0 mismatches; `seed`
  ffv00_dd1bd6a927 (gl_line 52, plan_line 74) loaded and dropped, 0 left; `pytest modules/budgeting_fpa/tests` 98 passed /
  2 failed (pre-existing) / 20 xfailed; `predict/tests` 116 passed / 5 xfailed; `engine/tests` 112; figure check 6; evals
  11 PASS / 1 SKIP; authorization and security suites 100 passed / 4 skipped / 1 failed (pre-existing, export routes).
  FF-V-00 files: 36 passed / 25 xfailed; `--runxfail` all 25 fail on their stated value; unreachable database: database
  cases skipped or errored, never counted as passed or xfail.
- **Reproduced, all OPEN**: on real SQL or real stores VE-P0-01/-04/-05/-07, VE-P1-01 (three checks), PF-P0-01, PF-P0-02,
  TS-P0-01/-02/-04; pure or stubbed VE-P0-02 (latent), PF-P1-03, TS-P0-03, TS-P0-04b, TS-P1-01, new FF-V-00-N1.
- **Three independent reviews** (fresh agents, same model): no wrong golden in any round; round 1 5 MAJOR / 6 MINOR,
  round 2 3 MAJOR / 8 MINOR, round 3 2 MAJOR / 8 MINOR — all MAJOR fixed (`75edfaca`, `117466ac`, `420abda9`, `47f296cb`).
- **Pre-existing on main**: VE-P1-09 cashflow test, `test_module_contract_and_templates`, 8 in `test_work_platform.py`,
  `test_licensing`, `test_route_coverage` (export routes), six stale Playwright checks in `corvane-fpa.spec.ts`.
- **Evidence**: [docs/verification/2026-11-22-ff-v00-baseline/README.md](../verification/2026-11-22-ff-v00-baseline/README.md).
- **Owner decisions completed 22 Nov 2026** (fixture 1.5.1, goldens.json `b66acd46…`): A1–A8 and Q1 decided by delegation ('follow the best practices and the spec'); Q1 = closed-by-default module access, recorded as the strict xfail `test_q1_a_module_is_closed_by_default` for FF-B-01. Re-run: FF-V-00 files 36 passed / 26 xfailed; `test_module_access.py` 5 passed.
- **Merged with main (49 commits, 22 Nov 2026) before the merge of PR #18**: main's Corvane binding now reads `budget_code.budget_owner`, so `cockpit_schema.sql` was regenerated (fixture 1.5.2; no fixture value changed). On the merged tree: FF-V-00 files 36 passed / 26 xfailed (`--runxfail` 26 failed, all on their findings); `modules/budgeting_fpa/tests` 100 passed / 21 xfailed / 0 failed (main fixed the two pre-existing failures); `predict/tests` 116 passed / 5 xfailed; `engine/tests` 112 passed; 0 `ffv00_` databases left.
- **Next**: M1 `FF-V-01` (VE-P0-01/-05/-06) turns its xfails into passes.

## 2026-11-22 — Exports routes: on the route allow-list with behaviour tests, anonymous 401 first (branch fix/exports-org-scope)

`test_route_coverage.py::test_every_route_resolves_its_organisation_or_is_allowed` named `GET/POST /api/exports` and
`GET /api/exports/{fid}/file` (`auto_ontology.server.exports`). Not a leak: `_who` takes the person from the signed
identity and the organisation from `tenancy.require`, no route takes either from the request, and every query matches
`tenant_id` and `owner_id`. The module is now on the allow-list with that reason; `_who` checks for a person before the
organisation, so nobody signed in gets 401 (was 403). New `tests/test_exports_routes.py` against a throw-away
database: a member of another organisation and a colleague in the same organisation see an empty list and 404 on the
file, the owner 200 with the bytes, anonymous 401, no organisation 403. Verified (POSTGRES 127.0.0.1:55432):
`test_exports_routes.py` 3 passed; `ruff check auto_ontology/` clean; no route docstring changed, so no OpenAPI
regeneration. `test_route_coverage.py` no longer names the exports routes but still fails on main @ bc3ffd92 for
routes merged after 3e7f3038 and untouched here: `voice.router` (4 routes; the bridge also answers an unsigned call
401), `agent_data` (`/api/admin/agents/data-objects`) and `versions` (`/api/admin/versions`). NOT RUN: live check on
the :3000 stack.

## 2026-11-22 — corvane-fpa e2e aligned with the dashboards of 20 Nov 2026 (branch fix/e2e-corvane-fpa-stale)

Found while closing M0 (FF-V-00): six checks in `e2e/tests/corvane-fpa.spec.ts` failed on main because they expected
texts the frontend no longer renders by design, not because of an app defect. (1) The five FP&A dashboards with
`fixed_period: true` and a `window_label` (forecast, scenarios, budget control, cycle, data) show that window under the
title with `aria-label="Window"` instead of the compared period; the spec now expects each dashboard's window label and
no compared period, and the compared period only for Executive Overview and Performance & Variance. (2) The All
dashboards card names the forecast version it compares against (`fcst_vs`, "vs LE-09 (published)"), not "vs forecast";
the spec now reads `fcst_vs` from the KPI tile and expects `vs <fcst_vs>` ("vs forecast" only when no version is named).
No app file changed. Verified against the shared stack on :3000 (its PackDashboard/AllDashboards equal main's) as
cvn_cfo: before 4 passed, 6 failed; after `corvane-fpa` + `variance-investigation` 10 passed; eslint (frontend's
TypeScript rules) clean on both specs, prettier clean on `corvane-fpa.spec.ts`. NOT RUN: a stack built from this
branch (not needed: no app file differs from main). `variance-investigation.spec.ts` was already not prettier-formatted
and is left untouched.

## 2026-11-22 — Voice, agent data objects and versions routes: on the route allow-list with behaviour tests (branch fix/route-coverage-voice-agents-versions)

`test_route_coverage.py` named the routes merged after 3e7f3038: `auto_ontology.server.voice.router` (config, session,
session end, bridge), `agent_data` (`GET /api/admin/agents/data-objects`) and `versions` (`GET /api/admin/versions`).
None reaches another organisation's data, so no route changed: voice config returns platform defaults only; a voice
session is bound to the signed caller's organisation (`tenancy.for_user`; the body names neither organisation nor
person) and ended by its owner only; the gateway and the bridge take a signed one-use grant. The two admin routes take
the organisation from `tenancy.require` and check `tenancy.is_org_admin` for it; the warehouse and the history are
that organisation's own. All three modules are now on `ALLOWED` with that reason and pattern.

Bridge decision: `POST /api/voice/bridge/v1/chat/completions` stays public to the identity middleware (the speech
server cannot sign) and answers 401 by its own `VOICE_BRIDGE_KEY` check — both are right. The unsigned-call test now
keeps such paths in `OWN_CREDENTIAL` (path, module, pattern of the check) and requires their 401 to come from that
check, not the middleware's "Sign in first.".

New tests: `voice/tests/test_voice_routes.py` (401 unsigned; config is defaults only; session bound to the caller's
tenant; another organisation or nobody's end → 404; bridge 401 by its key, past both checks with it),
`tests/test_agent_data_routes.py` (own warehouse only, a `database` query is ignored; 401/403/403),
`tests/test_versions_routes.py` (throw-away database: two organisations' versions of one subject stay apart;
401/403/403/422). Verified (POSTGRES 127.0.0.1:55432): new tests and voice tests 22 passed; `ruff check auto_ontology/`
clean; no route docstring changed, so no OpenAPI regeneration. After merging main (with PR #19's exports entry):
`test_route_coverage.py`, `test_exports_routes.py` and the three new files 19 passed. NOT RUN: live check
on the :3000 stack.

## 2026-11-22 — M1 FF-V-01 scope and units (VE-P0-01, -05, -06) — CODE_COMPLETE, in review

Branch `feat/ff-v-01-scope-units` from `main` @ `97d45460`. Owning module `budgeting_fpa`; changed:
`modules/budgeting_fpa/dashboards/fpa-performance.yaml` (investigation volumes scoped to the Upstream fields in the
filter; the KPI's scope returned as `part='scope'`; the volume driver filtered by entity and region and mapped by
`legal_entity.segment`; "· all regions" on KPIs, commentary and anomaly items without a region in the source; "· last
month" on the investigation's production and lifting cost), `frontend/components/packs/VarianceInvestigation.tsx` and
`packs.module.css` (the share line at the top of the side panel). No other engine changed.

- **Goldens:** fixture 1.6.0 adds G11 (share of the KPI; the volume driver under a region filter); sha256 goldens.json
  `f5e04ebc…`; `ff_v00_baseline check` 0 mismatches.
- **Tests (PostgreSQL via `pp-pgfwd`):** `pytest modules/budgeting_fpa/tests` **109 passed / 18 xfailed / 0 failed** (main:
  100 / 21 / 0 — the three M0 strict xfails VE-P0-01 ×2 and VE-P0-05 now pass, six new tests); `predict/tests` 116 / 5
  xfailed; `engine/tests` 112; `packs/tests` 116; frontend prettier and eslint clean, `tsc --noEmit` clean; 0 `ffv00_` left.
- **Screens:** before/after at 1440/1280/390 from a stack on this branch (dev API container :3021, dev frontend :3025),
  compared and described in [docs/verification/2026-11-22-ff-v01-scope-units/README.md](../verification/2026-11-22-ff-v01-scope-units/README.md):
  Corvane investigation production 47,841 → 13,341 kboe, lifting cost 10.42 → 37.36 USD/boe; North Sea 1,990 kboe.
- **Business review** (independent agent as CFO / Head of FP&A): accept with changes; its top three applied before the
  final screenshots; the rest recorded in `docs/functional/VARIANCE_ENGINE.md` §7.
- **Functional documentation:** `docs/functional/` created (index + Variance, Predictive Forecasting, Financial
  Forecasting engines, each with release notes); CLAUDE.md rule "Functional documentation for every major feature".
- **Open:** VE-P0-02 (latent), -03, -04, -07, -08 → FF-V-02 / FF-V-03; VE-P1-01 (Last Approved Forecast) → M2.
- **Next:** FF-V-02 (comparators and coverage).

## 2026-11-22 — M1 FF-V-02 comparisons and missing figures (VE-P0-03, -04, -07) — RELEASED (PR #23, `e9a4e8db`)

Branch `feat/ff-v-02-comparators` from `main` @ `e30fa835` (FF-V-01 merged). Changed:
`modules/budgeting_fpa/dashboards/fpa-performance.yaml` (tree: no `coalesce(…, 0)` on comparisons, null-propagating
sums, `miss_vs_*` and `n_lines` per node, per-comparison ranking `show_vs_*`, one "Other accounts (n)" row per
comparison; comments moved out of the SQL to stay under the 20,000-character read-only guard),
`frontend/components/packs/varianceTree.ts` (+ vitest), `charts.tsx` (`VarianceTree`), `PackAnalysis.tsx` (chip unit and
"· all regions"), `VarianceInvestigation.tsx` ("n/a"), `packs.module.css` (profit colours in the key metrics, grey
"Other accounts"), `test_cockpit_dashboards.py` (guard-length test for every cockpit tile).

- **Goldens:** fixture 1.7.0 (the October draft also expects CC-RF1's energy cost, so ranking holds for either
  forecast) and G12; sha256 goldens.json `a9974fa5…`; `check` 0 mismatches.
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` **117 passed / 16 xfailed / 0 failed** (FF-V-01: 109 / 18 — the M0
  strict xfails VE-P0-04 and VE-P0-07 now pass; new: missing-line counts, per-comparison ranking, tie-out for three
  comparisons, guard length); `predict/tests` 116 / 5; `engine/tests` 112; `packs/tests` 116; frontend vitest 53 passed
  (10 files), prettier and `tsc --noEmit` clean; 0 `ffv00_` left. Pre-existing on main: one `react-hooks/immutability`
  ESLint error in `charts.tsx` (line 2192 on main), not touched.
- **Screens:** [docs/verification/2026-11-22-ff-v02-comparators/README.md](../verification/2026-11-22-ff-v02-comparators/README.md)
  (tree under each comparison, all regions and North Sea; pop-up). Caught on screen, not by tests: the tree's SQL over
  the guard — fixed and now tested.
- **Business review:** accept with changes; applied ("No forecast" / "Partial", "n/a" in the pop-up, "Other accounts (n)"
  last, always four accounts); recorded for M2: tree and pop-up read different forecasts (VE-P1-01).
- **Functional documentation:** `docs/functional/VARIANCE_ENGINE.md` release note FF-V-02; FF-V-01 marked released.
- **Next:** FF-V-03 (independent checks: VE-P0-08, VE-P0-02).

## 2026-11-22 — M1 FF-V-03 honest checks (VE-P0-08, VE-P0-02) — RELEASED (PR #24, `9ae18918`)

Branch `feat/ff-v-03-checks` from `main` @ `e9a4e8db` (FF-V-02 merged). Changed:
`modules/budgeting_fpa/dashboards/fpa-performance.yaml` (investigation: `check` rows — field coverage with the left-out
fields named, the ledger and budget of the same fields summed apart from the bridge, materiality from `:materiality_pct`),
`frontend/components/packs/varianceChecks.ts` (+ vitest, 6 tests), `VarianceInvestigation.tsx` (four chips with what
each compares on hover, one-decimal side panel), `packs.module.css` (`.mhBad`), `auto_ontology/server/packs/dashboards.py`
(`_folder_pack`: one context per module part), `test_ff_v00_goldens.py` (VE-P0-02 xfail converted and extended),
`test_ff_v00_cockpit_sql.py` (checks on the complete fixture; a field without volume fails coverage and the ledger tie
while the old arithmetic still balances, run in a rolled-back transaction).

- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` **120 passed / 15 xfailed / 0 failed** (FF-V-02: 117 / 16 — the
  M0 strict xfail VE-P0-02 now passes; new: checks on the complete fixture, a field without volume); `predict/tests`
  116 / 5; `engine/tests` 112; `packs/tests` 116; frontend vitest 11 files passed (`varianceChecks.test.ts` 6);
  e2e `variance-investigation.spec.ts` passed against the branch (asserts the checks, and no "Calculation reconciled");
  ruff check clean; ESLint and `tsc --noEmit` clean on the changed files; 0 `ffv00_` left. Pre-existing on main, not
  touched: `ruff format` on `packs/dashboards.py`, prettier on four other `packs/*.tsx` and the e2e spec's style.
- **Screens:** [docs/verification/2026-11-22-ff-v03-checks/README.md](../verification/2026-11-22-ff-v03-checks/README.md).
- **Business review:** applied (one decimal so the panel foots, GL difference shown, left-out fields named, materiality
  threshold, the arithmetic check quiet when it passes). Recorded: AI headline figures (FF-V-04), zero planned volume
  (M2), collapsible checks on phones and drill from a failed check (later UI step).
- **Functional documentation:** `docs/functional/VARIANCE_ENGINE.md` §3 four checks, §7, release note FF-V-03; FF-V-02
  marked released.
- **Next:** FF-V-04 (one variance contract across dashboard, workspace and agents).

## 2026-11-22 — M1 FF-V-04 one variance contract — RELEASED (PR #25, `1cd34184`)

Branch `feat/ff-v-04-contract` from `main` @ `9ae18918` (FF-V-03 merged). Changed:
- `auto_ontology/server/fpa/variance_contract.py` (new): `VarianceResult` (`fpa.variance/1`) built only from the
  `fpa-performance` tiles `kpis`, `tree`, `investigation` via `packs.dashboards.dashboard` (the reader's access, filters
  and period); plan versions from the module's `ver` CTE; `bridge_checks` (the screen's four checks); `facts` (statements
  with row refs, the comparison versions first). `fpa/router.py`: `GET /api/fpa/variance/result`; `docs/openapi/backend.json` regenerated.
- Agents: `harness/sidekick/capabilities.py` `variance.read` (read; available only where the cockpit part is bound),
  `tools.py` `read_variance`, `team.py` (TOOL_RIGHTS; the Variance & Commentary agent reads it first and names versions;
  module agents with `dashboard_facts` get it), `runtime.py` (warehouse plugin), `steps.py`, `admin_view.py`,
  `flow/views.py`, `contracts.py` (`EvidenceKind` `dashboard_tile`).
- Workspaces: `work/evidence.py` `dashboard_facts(..., variances=True)` adds the contract statements as
  `DASHBOARD_FIGURE` evidence (process evidence, prework, re-check); Home and the morning brief unchanged.
- Widgets: `widgets/providers/fpa_cockpit.py` `run_contribution` no longer reads a missing variance as 0 (`NO_BUDGET`).
- Front end: `packs/waterfall.ts` (+ vitest) used by `charts.tsx` `WaterfallColumns` (no rounding plug, one decimal when
  whole numbers do not foot, "n/a" for a missing step); `VarianceInvestigation.tsx` (key metrics USD m to one decimal,
  "Upstream fields"); `varianceChecks.cases.json` shared by vitest and pytest.
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` **124 passed / 15 xfailed** (FF-V-03: 120 / 15); `predict/tests`
  116 / 5; `engine/tests` 112; `packs/tests` 116; `widgets/tests` 64; `server/fpa` 17; `harness/tests` 664 passed, 1
  failed; `work/tests` 73 passed, 21 failed — the 1 and the 21 fail identically on a clean `main` worktree
  (`test_measures` demo definitions; `test_work_platform` environment), none touched; frontend vitest 12 files / 70
  tests; ruff clean; `tsc --noEmit` clean; 0 `ffv00_` left. New: 4 DB tests (contract = tree/KPI/investigation rows, region filter,
  facts cite rows and never "+0.0" for a missing forecast, shared check cases), `test_variance_reads_the_dashboards_result`,
  `test_an_entity_without_a_budget_variance_has_no_budget`, vitest `waterfall.test.ts` (4) and the shared check cases (7).
- **Screens:** [docs/verification/2026-11-22-ff-v04-contract/README.md](../verification/2026-11-22-ff-v04-contract/README.md).
- **Business review:** applied (one decimal in the pop-up's table, "Upstream fields", versions named with every cited
  comparison). Recorded for M2: AI text and KPI precision, entity ↔ fields line, "Unexplained", the working-draft badge.
- **Functional documentation:** `docs/functional/VARIANCE_ENGINE.md` §4, §7, release note FF-V-04; FF-V-03 released and
  its note corrected.
- **Next:** M2 (VE-P1-01 Last Approved Forecast first).

## 2026-11-22 — M2 FF-V-05 comparison governance (VE-P1-01, VE-P1-03) — RELEASED (PR #26, `b1dd0ccd`)

Branch `feat/ff-v-05-comparison` from `main` @ `1cd34184`. Changed: `modules/budgeting_fpa/module.yaml` (`ver.laf`,
`vname.laf`, setting `materiality_abs_usd_m` with `unit: amount`; SQL comments moved out of the shared block to keep
tiles under the read-only guard), `dashboards/fpa-performance.yaml` (tree `fc` and investigation `e_fc` read `ver.laf`;
Forecast badge; materiality token and labels; tree subtitle), `dashboards/fpa-cycle.yaml` (materiality token),
`fpa/variance_contract.py` (forecast comparison = `laf` with its name and status), `packs/admin.py` + `AdminModules.tsx`
(amount unit), tests (`test_ff_v00_cockpit_sql.py`: four VE-P1-01 xfails converted, materiality and badge tests;
`test_cockpit_dashboards.py`; `test_module_settings_units.py`).
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` **130 passed / 11 xfailed** (FF-V-04: 124 / 15 — the four
  VE-P1-01 strict xfails pass); `predict` 116 / 5; `engine` 112; `packs` 116; `widgets` 64; `server/fpa` 17; settings
  units 11; `harness` 664 / 1 failed (`test_measures`, the same on `main`); vitest 70; ruff clean; 0 `ffv00_` left.
- **Screens:** [docs/verification/2026-11-22-ff-v05-comparison/README.md](../verification/2026-11-22-ff-v05-comparison/README.md).
- **Functional documentation:** `docs/functional/VARIANCE_ENGINE.md` §3, §7, release note FF-V-05; FF-V-04 released.
- **Next:** FF-V-06 (measured drivers vs unexplained, unavailable inputs, production-day weighting).

## 2026-11-22 — M2 FF-V-06 measured drivers and rests (VE-P1-08, -02, -07) — RELEASED (PR #27, `d75db205`)

Branch `feat/ff-v-06-drivers` from `main` @ `b1dd0ccd`. Changed: `dashboards/fpa-performance.yaml` (drivers: rests as
`residual`, inflation NULL without an index; investigation `Unexplained`/`residual`; tree volumes day-weighted),
`fpa/variance_contract.py` (`residual` kind), `packs/waterfall.ts` (`isStep`) + `charts.tsx` (grey rests, note),
`VarianceInvestigation.tsx` and `varianceChecks.ts` (`Unexplained`), `waterfall.ts` `axisLines` (two-line bar names),
shared case file, tests.
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` **133 passed / 11 xfailed** (new: residual marking, inflation
  n/a, day weighting 6.082); `predict` 116 / 5; `engine` 112; `packs` 116; `widgets` 64; `server/fpa` 17; `harness` 664
  / 1 failed (`test_measures`, as on `main`); vitest 72; ruff clean; `tsc` clean; 0 `ffv00_` left.
- **Screens:** [docs/verification/2026-11-22-ff-v06-drivers/README.md](../verification/2026-11-22-ff-v06-drivers/README.md).
- **Next:** FF-V-07 (AI integrity: seeded anomalies not labelled as live AI; stale AI narrative blocked from sign-off).

## 2026-11-22 — M2 FF-V-07 AI integrity (VE-P1-06, -04) — RELEASED (PR #28, `e8d04880`)

Branch `feat/ff-v-07-ai-integrity` from `main` @ `d75db205`. Changed: `auto_ontology/server/packs/insights.py`
(`_stored` regrades a changed analysis against the current evidence; `stale` and `for_signoff` on every result),
`frontend/components/packs/PackAnalysis.tsx` (the out-of-date line), `dashboards/fpa-performance.yaml` (anomaly
subtitle, KPI "Suggested fixes accepted"), tests (`packs/tests/test_insights.py`, `test_cockpit_dashboards.py`,
`test_ff_v00_cockpit_sql.py`).
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` 134 passed / 11 xfailed; `packs` 118 (new: stale regrade,
  sign-off); `widgets` 64; `server/fpa` 17; `harness` 664 / 1 failed (`test_measures`, as on `main`); vitest 72; ruff,
  prettier and `tsc` clean; 0 `ffv00_` left.
- **Screens:** [docs/verification/2026-11-22-ff-v07-ai-integrity/README.md](../verification/2026-11-22-ff-v07-ai-integrity/README.md).
- **Next:** FF-V-08 (WS4 real workflow, VE-P1-05 case revisions, % AND absolute materiality on detected variances).

## 2026-11-22 — M2 FF-V-08a versioned variance cases and the worklist (VE-P1-05, -03) — RELEASED (PR #29, `8af3747d`)

Branch `feat/ff-v-08a-variance-cases` from `main` @ `e8d04880`. Changed: `fpa/variance_cases.py` (new),
`fpa/store.py` (case columns `revision`, `source_hash`, `comparison`, `materiality`, `stale`; append-only
`fpa_variance_case_rev`), `fpa/router.py` (`GET /api/fpa/variance/cases`, `/cases/{id}`; OpenAPI regenerated),
`work/context.py` (process `code`), `frontend/components/work/VarianceWorklist.tsx` (new; in a WS4 step's context and
below Performance & Variance via `PackDashboard.tsx`), `work.module.css` (`.tableWide`), tests.
- **Tests (PostgreSQL):** `modules/budgeting_fpa/tests` 135 passed / 11 xfailed; `test_fpa_variance_cases.py` 4 (rules,
  store revisions, append-only); `packs` 118; `widgets` 64; `server/fpa` 17; `work` 73 / 21 failed and `harness` 664 /
  1 failed — the same 21 and 1 fail on `main`; vitest 72; ruff and `tsc` clean; 0 test databases left.
- **Screens:** [docs/verification/2026-11-22-ff-v08a-variance-cases/README.md](../verification/2026-11-22-ff-v08a-variance-cases/README.md).
- **Data:** reading the worklist writes the cases into the organisation's store (Corvane: 2 cases, revision 1).
- **Next:** FF-V-08b (case detail, supported/unexplained marking, draft commentary, owner input, G1; WS4 startable for
  cockpit organisations; one material count on the KPI and the worklist).

## 2026-11-22 — M2 FF-V-08b the WS4 case review — RELEASED (PR #30, `949a0bad`)

Branch `feat/ff-v-08b-case-review` from `main` @ `8af3747d`. Changed: `fpa/variance_cases.py` (`detail`, `act`,
`allowed`, `drivers`), `fpa/store.py` (`review` jsonb on the case), `fpa/router.py` (`GET /cases/{id}` returns the
detail; `POST /cases/{id}/review`; OpenAPI regenerated), `frontend/components/work/VarianceCase.tsx` (new, centered
pop-up), `VarianceWorklist.tsx` (rows open the case), `work.module.css` (`.linkBtn`), tests.
- **Tests (PostgreSQL):** `test_fpa_variance_cases.py` 6 (new: the full review flow with each person in their place;
  segregation of duties and stale figures at G1); `modules/budgeting_fpa/tests` 135 / 11 xfailed; `packs` 118;
  `widgets` 64; `server/fpa` 17; `work` 73 / 21 failed and `harness` 664 / 1 failed — the same as on `main`; vitest 72;
  ruff, prettier, ESLint and `tsc` clean; 0 test databases left.
- **Screens:** [docs/verification/2026-11-22-ff-v08b-case-review/README.md](../verification/2026-11-22-ff-v08b-case-review/README.md).
- **Next:** FF-V-09 (the accepted case in Company Brain / Chief of Staff; agents read and draft only).

## 2026-11-22 — M2 FF-V-09 accepted variance cases as certified Company Brain facts — RELEASED (PR #31, `3b97609c`) — M2 complete

Branch `feat/ff-v-09-brain-case` from `main` @ `949a0bad`. Changed: `auto_ontology/server/brain/` (new: `facts.py`,
`router.py`), `__main__.py` (router), `fpa/variance_cases.py` (projection after G1), `harness/sidekick/capabilities.py`
(`variance.read` returns certified cases, labels drafts), `team.py` (agent instruction: accepted vs draft, never
accept), tests, OpenAPI regenerated. No screen change (no screenshot folder).
- **Tests (PostgreSQL):** `test_fpa_variance_cases.py` 8 (new: certified fact, access, idempotence, STALE with the
  current value, PROJECTION_PENDING then written); `harness` 664 / 1 failed (`test_measures`, as on `main`; the
  `variance.read` test passes); `modules/budgeting_fpa/tests` 135 / 11 xfailed; `packs` 118; `server/fpa` 17; `work`
  73 / 21 failed (as on `main`); ruff clean; 0 test databases left.
- **Business review:** the right line between draft and certified truth; applied: a STALE fact always comes with its
  current figure. Owner decision open: keep a fact certified when the source changes below materiality?
- **Next:** M3 Predictive Forecasting P0.

## 2026-11-22 — M3 FF-PF-01 cross-spec model guard (PF-P0-01) — RELEASED (PR #32, `2ebb6761`)

Branch `feat/ff-pf-01-cross-spec` from `main` @ `3b97609c`. `predict/forecasts.py` `run_forecast`: the model version
must belong to the requested specification and be trained on that specification's dataset, else 409 — before
`engines.load`, any model run or any write. M0 strict xfails converted:
`test_pf_p0_01_cross_spec_version_is_refused_on_the_real_store` (real store) and
`test_pf_p0_01_cross_spec_version_is_refused_before_loading`; new `test_pf_p0_01_a_versions_own_specification_still_runs`.
Fake stores in `test_data_quality.py` / `test_four_eyes.py` now carry the version's `spec_id` and answer the dataset
check. **Tests:** `predict/tests` 119 passed / 3 xfailed (FF-V-08: 116 / 5); ruff clean. No screen change.

## 2026-11-22 — M3 FF-PF-02 temporal target aggregation (PF-P0-02) — RELEASED (PR #33)

Branch `feat/ff-pf-02-aggregation` from `main` @ `2ebb6761`. `predict/dataset.py` `series`: `aggregation='avg'` is the
average over the days observed (the SQL's one row per day, each day once), not the sum of daily averages; flow sum,
per-day and stock unchanged. M0 strict xfails converted: `test_pf_p0_02_avg_target_is_the_monthly_average` (15.16) and
`test_pf_p0_02_roadmap_case_ten_and_twenty_average_to_fifteen`. New `test_ff_pf_02_aggregation.py` (6, hand-calculated:
10/20 → 15, leap February, missing days, several rows on a day, flow/per-day/stock, partial month). **Tests:**
`predict/tests` 127 passed / 1 xfailed; ruff clean. No screen change. Checked on the store (23 Nov 2026): no `pi_spec` with
`aggregation='avg'` outside `per_day` and no `pi_forecast_run` whose model version is of another spec — no stored data
was affected by PF-P0-01 or PF-P0-02; nothing to retrain.

## 2026-11-23 — M3 FF-PF-03 finishing PF-P0-01/02 as the review specifies — CODE_COMPLETE, in review

Branch `feat/ff-pf-03-finish-m3` from `main` (PR #33 merged). Compared with the review's "Proposed fix" and
"Regression" for both P0s, PR #32/#33 delivered about half; this slice adds the rest:
- `predict/forecasts.py`: `_refuse` writes `pi_audit` (`forecast_refused`) for every cross-spec / foreign-dataset refusal;
  `target_hash(cfg)` (target + horizon) — a version whose stored `target_hash` differs is refused.
- `predict/pipeline.py`: new versions store `target_hash` in their evidence.
- `predict/dataset.py`: `AGGREGATIONS` adds `wavg` (observation-weighted); `invalid_combination` refuses stock + per_day,
  stock + wavg, wavg + per_day at `check_target`; stock + count stays (rows in a month-end snapshot — Sahra spec 74);
  checked: 0 existing `pi_spec` of any tenant violates the rules.
- Tests: route handler `router.forecast` on the real store (409, nothing loaded or written, audit row); earlier-target
  refusal; 11-case combination table; observation- vs time-weighted average; avg = avg·per_day; a monthly source.
  The M0 no-write golden now allows exactly the audit row. **`predict/tests` 143 passed / 1 xfailed**; ruff clean.
- Not done (data contract): production-day weighting of physical rates — no production-day source.

## 2026-11-23 — M4 measurement on the store

`platform_store` on 23 Nov 2026: active deployments Corvane 9 (auto_arima 5, auto_ets 1, gbm_lags 3), demo 3 (incl. 1
gbm_drivers), Sahra 1. Official runs Corvane 17, `published_to` empty for all 17 (`AO_WAREHOUSE_WRITER_DSN_CORVANE_ENERGY_GROUP`
unset; `_publish` logged and swallowed). Corvane: no `pi_validation` row for any of the 9 deployed versions; no
`pi_monitoring` rows. Deployed GBM: `interval_note` "insufficient calibration", 6 calibration points per horizon.
`pi_monitoring` "ok" with an empty value: demo 3, Sahra 2. `pi_publish_job` needs_attention 12 (demo: no version
authorised). PF-P1-01 (driver leakage) affects only the demo's one gbm_drivers deployment.

## 2026-11-23 — M4 FF-PF-05 publication state and retry (PF-P1-04) — CODE_COMPLETE, in review

Branch `feat/ff-pf-05-publication` from `main` (PR #34 merged). `predict/store.py`: `publication_status`,
`publication_error`, `publication_attempts`, `published_at` on `pi_forecast_run` (backfilled pending/published).
`predict/forecasts.py`: `_publish` records published / failed with the reason (audited: `forecast_published`,
`forecast_publication_failed`) — no longer swallowed; `retry_publication` (pending/failed, oldest first, at most 20
attempts) after every official run; `publication()`. `predict/router.py`: `GET /api/predict/publication`,
`POST /api/predict/publication/retry` (forecast roles). `predict/chain.py`: run carries its publication; "use" only for a
published run. `ModelChain.tsx`: the state and the reason. Applied on Corvane: retry → 17 failed with
"AO_WAREHOUSE_WRITER_DSN_CORVANE_ENERGY_GROUP is not set". Tests: `test_ff_pf_05_publication.py` (3); `predict/tests`
146 passed / 1 xfailed; ruff, tsc clean. Screens: [2026-11-23-ff-pf05-publication](../verification/2026-11-23-ff-pf05-publication/README.md).
Open: the writer role (configuration, credentials — the owner's); PF-P1-07 scope → with FF-PF-04/after.

## 2026-11-23 — M4 FF-PF-04 not measured is not a pass (PF-P1-03, PF-P1-06) — CODE_COMPLETE, in review

Branch `feat/ff-pf-04-governance` from `main` @ `a7e02178`. `risk.criterion_met` (tier >= 2: not_measured is not met), used by
`pipeline.acceptance`, `governance.acceptance_view` and `override`; `forecasts.coverage_check` (finite bounds, minimum 6,
a proposal), drift/performance `not_measured`, `honest_status` for stored rows at read (no stored row rewritten);
`ModelsView.tsx` (not-measured chip, never healthy). Store check: no active version has a not_measured criterion.
Correction of the M4 measurement: Corvane's 9 versions are approved in administrator mode, not unapproved.
**Tests:** `test_ff_pf_04_governance.py`; `predict/tests` 165 passed / 1 xfailed; ruff, tsc clean.
Screens: [2026-11-23-ff-pf04-governance](../verification/2026-11-23-ff-pf04-governance/README.md). Business review: not run for this slice.

## 2026-11-23 — M4 FF-PF-06 interval support (PF-P1-02) — CODE_COMPLETE, in review

Branch `feat/ff-pf-06-calibration` from `main` @ `58b3a2ea`. `engines.interval_support` (per level: origins per forecast month,
points, coverage; unavailable / thin / supported; minimum 4, a proposal), acceptance criterion for tier >= 2 at
`required_interval_levels` (default 80), passport `interval_support`, `ModelsView.tsx`. Existing deployments unchanged.
**Tests:** `test_ff_pf_06_calibration.py`; `predict/tests` 173 passed / 1 xfailed; ruff, tsc clean. Business review applied:
outcome first, "test runs". Open owner decision: the ±20-point coverage tolerance.

- FF-PF-06 owner decision (23 Nov 2026): 80% coverage tolerance ±10 points for new evaluations (`policy.MAX_COVERAGE_GAP`), capped over stored specs and policies; deployed versions and stored evidence untouched.

## 2026-11-23 — M4 FF-PF-08 driver train/serve parity (PF-P1-01) — CODE_COMPLETE, in review

`GbmDrivers._target_driver` builds each training sample from `D[:t+1]` with the projection live inference uses; `feature_mode` is pinned through refits and legacy pickles stay `realized`. PF-P1-05 and PF-P1-08 remain open as separate slices.

## 2026-11-23 — M4 FF-PF-09 business forecast cutoff (PF-P1-05) — CODE_COMPLETE, in review

`engines.forecast_cutoff`: origin decided at month end + N days (configured, else the median delay of months up to the first rolling origin; zero delay is labelled an assumption). Pinned on the version as `forecast_clock`, kept through refits and used by the official run (`decided_frame`); versions without it keep per-month availability. Open: a real close calendar per organisation; revised values have no vintages.

## 2026-11-23 — M4 FF-PF-10 explicit target scope (PF-P1-08) — CODE_COMPLETE, in review

`target.scope {column, value}` filters `dataset.series`; ambiguous entity/segment columns are refused for forecasts; passport shows `covers` and `unit_is_label`. Open: a picker in the configuration screen; permission-based scope is PF-P1-07.

## 2026-11-23 — M4 FF-PF-11 FP&A forecast read scope (PF-P1-07) — CODE_COMPLETE, in review

`fpa.forecast.may_read` (whole-organisation scope only, fail-closed) gates `forecast_tab`, `readiness_for`, the passport route, the FP&A Home card, the `forecast` and `approved_forecast` widget providers, scope-options and Work `forecast_facts`. Measured: no current exposure (Corvane 7/7 `all`; Cedarline and Qarnet have 7 limited users, FP&A module off, 0 official runs). Tests: `test_ff_pf_11_forecast_read_scope.py`; the affected suites fail the same 21 tests with and without this change (Work platform/step 03 and others, pre-existing on `main`). Open: pack forecast tiles, `/predict` routes, entity-level forecast mapping, owner policy.

## 2026-11-25 | Jarvis platform navigation | In review

Jarvis opens signed-in platform views from the header, including permitted curated and personal dashboards and named workspaces. A dashboard follow-up applies supported scope through the existing URL filters.

Evidence includes 11 passing resolver tests, targeted ESLint and TypeScript checks, and a passing Playwright journey. Playwright used a fixture for the dashboard catalog and dataset because the local Corvane demo returned HTTP 500 for its missing `peers.peer_company` relation. The browser test also opened the real Workspaces page while simulating a catalog outage. See the [responsive visual evidence](../verification/2026-11-25-jarvis/README.md).
