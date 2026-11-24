# FRONTIER FINANCE — STEP 09
## Widget-first Finance Dashboards & Semantic Publication Consumption

**Version:** 1.0 — design specification and independent critical review  
**Date:** 13 November 2026  
**Source of truth inspected:** [`ayoubse/Agentic-AI-over-BI@fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f) (`main`, verified during drafting)  
**Prerequisite specs:** Step 01 Data Foundation; Step 02 Widget Registry; Step 03 Agent Registry; Step 04 Project Creation; Step 05 Financial Baseline; Step 06 Target Processing; Scenario Simulation Engine; Decision Optimization Engine; Step 07 Budget Development; Step 08 G4–G6 Publication.  
**Status:** **SPEC REVIEWED; PREDECESSOR CODE FIXES AND RUNTIME EVIDENCE NOT VERIFIED; IMPLEMENTATION/PRODUCTION NO-GO.**  
**Scope limitation:** one Step 09 implementation specification only. No repository source changes, DB migrations, deployment, screenshots, runtime or Playwright test runs are claimed.

---

# 0. FIX-FIRST REVIEW GATE — mandatory before implementation

## 0.1 Repository state and honest starting point

- The connected `main` ref remains `fd39c07`. No merged implementation proof for Step 01–08 fix lists can be inferred. A written design correction is **not** the execution of a code patch.
- The **two new finance dashboards, central Widget Registry, versioned finance data-product publication consumers, and fully governed semantic delivery** are **design targets**, not verified current production systems.
- The current FPA pack provider has four dashboards (`planning`, `budget-control`, `actuals-variance`, `peer-benchmarking`) and an overview; the forecast panel, Budget tab and scenario panel are legacy screens. Target visual architecture must not quietly preserve these as six new primary dashboards.
- Work process execution, approved forecasts, metrics registry, personal dashboards and shared chart rendering have source implementations. Their runtime behavior still requires verification for new use cases.
- The tenant `qarnet_energy_group` uses **fictional/synthetic** data, AED reporting, historical actuals through **October 2026**, and a demo forward-model fixture from **November 2026 through October 2027**. Neither an official FY2026 outlook for Nov–Dec nor Jan–Dec FY2027 model coverage is proved. No invented demo numbers may be labelled verified actuals or official forecasts.

## 0.2 Fix-first dependency table — do not bypass this gate

| Blocker | Evidence / predecessor | Required code fix **before Step 09 feature activation** | Proof |
|---|---|---|---|
| F09-P01 | Step 01 data readiness; live lineage unverified | Versioned/certified Finance Data Products and source-vintage manifest; no synthetic fixture accidentally promoted to real official data | Contract+warehouse data-quality tests, real run IDs |
| F09-P02 | Step 02 registry is only a spec | Implement `WidgetDefinition`, immutable revisions, instances, placements, results and authorized providers; migrate old tile keys | Integration test: source→registry→widget→inspector |
| F09-P03 | Step 03 prompt registry gaps | Version-pinned AI prompting; no direct ungoverned agent tools, no AI-published financial figures | AI policy/eval results, run manifest |
| F09-P04 | Step 04 ownership/scope issues | Exact grant intersection for group/entity/BU/cost center, including wizard and inherited dashboard contexts | Negative cross-scope tests |
| F09-P05 | Step 05 baseline certification not demonstrated | Pin reviewed `FinancialBaselineRef`, actual cutoff and data-quality receipts | Reproducibility tests |
| F09-P06 | Step 06 W01 G1 target approval incomplete | Versioned `TargetPackage`/approved target ref, no checkbox-only target promotion | G1 replay, stale version rejection |
| F09-P07 | Scenario Simulation and Optimization spec != production capability | Capability probes and `NOT_READY` states for unimplemented/unsupported endpoints | Contract tests, explicit empty state |
| F09-P08 | Step 07 G2/G3 candidate and controls gaps | Complete signed BU coverage and finance calculation for exact budget revision | Negative test: passing forecast, failing budget ⇒ block |
| F09-P09 | Step 08 publication currently snapshots plan without verified data-product consumers | Authoritative `budget.published.v1` outbox, immutable publication ref/hash, per-consumer receipts and readback check | Outbox retry and delivered-version tests |
| F09-P10 | Metric registry and pack provider may resolve different or mutable definitions | One governed metric authority; snapshots pin metric revision, provider and formula hash | Metric drift/semantic parity tests |
| F09-P11 | Legacy FP&A tiles use repeated IDs (`kpis`, etc.) | Stable legacy composite key + canonical widget alias mapping, collisions denied | Alias uniqueness and redirect suite |
| F09-P12 | Existing forecast widgets use `latest official` in live views | For decision evidence, pin run/model version; for live views resolve as of requested context, never silently float | Official-vs-preview and stale-run tests |
| F09-P13 | Cache identity and AI refresh differ by provider | Versioned scope/security + publication-aware cache and event invalidation; no cross-user cache reuse | Cache poisoning and ACL-change tests |
| F09-P14 | Current `WorkspacePanel` links to old FPA planning URL | Route finance artifact deep links to Project Space/Task context/Widget inspector with backward redirects | Deep-link crawl with old+new URLs |
| F09-P15 | Step 08 publication has distinct approval, official, delivery statuses | Preserve distinction end to end, including Dashboard header, inspector, Project audit | Controlled consumer failure test |
| F09-P16 | Scope changes, cache and export may leak history | Check permission at every API read/export and historical evidence; redacted archival links | HR, tenant, replay and export security tests |

**Rule:** each predecessor issue must have an owner, exact changed files, PR/commit SHA, evidence (test log/DB receipt), independent reviewer and status `FIXED_VERIFIED`, `NOT_APPLICABLE_WITH_PROOF`, or `BLOCKED_NO_GO`. A design-only status cannot be changed to green. Execute fixes first; this document supplies Step 09 acceptance requirements **after** those gates.

## 0.3 Stage gate before writing implementation code

1. Run a fresh repository, deployment, migration and test inventory; never infer live table names from documentation alone.
2. Confirm registry, approved baseline, target and official budget publication identities can be resolved in the same tenant; if missing, implement their predecessor contracts first.
3. Run parity tests on old budget/variance/control figures, with unambiguous FY2026 YTD and FX scope.
4. Demonstrate that a `budget.published.v1` event can be delivered, retried and verified without mutating the official snapshot.
5. Record security evidence for the exact audience and source vintage. **No frontend rollout before these tests.**

# 1. Product outcome, fixed architecture and non-goals

## 1.1 Single customer promise

**Turn financial data, governed calculations and approved decisions into reusable decision intelligence.** A user sees only a small, coherent set of analytical canvases; every number is inspectable, every AI insight is evidence-linked and every approved version is reproducible.

Primary analytic areas are **exactly two**:

- **Dashboard A — Performance & Control** answers *What happened? Where do we differ? Why? What deserves investigation?* Views: `Performance`, `Diagnostics`, `Budget Control`.
- **Dashboard B — Planning & Decision Intelligence** answers *Where are we heading? What is our target? What drivers matter? Which alternative is worth reviewing?* Views: `Targets`, `Forecast`, `Scenarios`, `Decision Intelligence`.

No dashboard contains human approvals, outstanding tasks, assignment queues or project-stage timelines. Those belong to **Project Space** and **Task/Work Cockpit**. A warning may deep-link to an investigation, but is not an actionable work queue inside the dashboard.

## 1.2 Product surfaces and allowed responsibility

| Surface | Main responsibility | Allowed content | Explicitly prohibited |
|---|---|---|---|
| Dashboard A | Read/analyze historical performance and controls | Financial widgets, diagnostics and reconciliations | Approve budget, reassign tasks, show project Kanban |
| Dashboard B | Explore targets, forecasts, drivers and alternatives | Analysis widgets, simulation preview, saved governed result refs | Publish budget, imply simulation approved |
| Widget Library | Reuse any certified/authorized definition | Browse, preview, save instance, add placement | Create unaudited official metrics |
| Widget Inspector | Analyze one widget in detail | Calculation, details, sources, AI explanation, evidence, authorized export | Mutate closed actuals, write unapproved official budget |
| Project Space | Project team and artifact context | W01 timeline, budget package refs, ownership, evidence | General financial analytics dashboard duplication |
| Task Cockpit | Individual responsibility and decision | AI prework, candidate, alternatives, gate receipt, approve/send back | Invisible LLM approval |
| Admin → Widget Studio | Definitions, revisions, permissions and publication | Provider config, preview, evaluation, activation, impact | Direct SQL/secret execution outside governed providers |
| Admin → Data/Metrics | Metric version, provenance, policy | Metric catalog and approved definitions | Widget-specific competing metric formulas |
| Admin → Publications | Delivery monitor and recovery | Immutable publication IDs, consumers, receipts, retry | Silently alter signed snapshot |
| Audit & Outcomes | Finished-project forensic record | Immutable decision/evidence manifest, publication outcomes, version-pinned view | Editable closed outcome |

## 1.3 Navigational map

Suggested stable routes (**proposals**, not claimed existing): `/dashboards/finance/performance` and `/dashboards/finance/planning`; `?view=performance|diagnostics|budget-control`, and `?view=targets|forecast|scenarios|decision-intelligence`. Existing `/dashboards/mine/[id]` remains for personal dashboards. `/widgets` opens library; `/admin/widgets` studio; `/projects/[id]` and `/work/[id]` retain native Work navigation. New route selection must pass existing app-router conventions and tests.

Old FP&A screen URLs remain *compatibility aliases only* for a deprecation period. Deep links translate context to new widgets or Project artifacts; an unknown old tab should display a safe navigation page, not a 404 or another customer's data.

# 2. Verified repository baseline and reuse inventory

| Verified source path | Current behavior in code | Step 09 treatment |
|---|---|---|
| `frontend/components/packs/DashboardGrid.tsx` | 12-column grid, pointer and keyboard move/resize, responsive fallback | **REUSE**; do not introduce a competing layout engine |
| `frontend/components/packs/CustomDashboard.tsx` | Owner/shared dashboards, pack/AI/forecast/chat tiles, layouts, add-from-library | **ADAPT** to widget instances; preserve user dashboards and permissions |
| `frontend/components/packs/PackDashboard.tsx` | Curated dashboard rendering plus optional FPA Workbench | **REUSE** chart shell, remove legacy Workbench mount at safe cutover |
| `frontend/components/packs/tiles.tsx` and `charts.tsx` | KPI, line, bar, waterfall, donut, table, heatmap, etc. | **REUSE** renderer adapters; add status and version metadata |
| `frontend/components/packs/PackAnalysis.tsx` | Grounded `AnalyseModal` and evidence-aware refresh | **REUSE** one common inspector, avoid separate AI popup |
| `auto_ontology/server/packs/dashboards.py` | Curated packs, provider dispatch, tenant-aware catalog, SQL and tile service | **ADAPT** for registry and version-aware response envelopes |
| `auto_ontology/server/packs/custom.py` | Personal/shared dashboards and source-controlled AI tiles | **REUSE**, preserve explicit-chat-only Text-to-SQL policy |
| `auto_ontology/server/fpa/tiles.py` | Four legacy FP&A dashboards and duplicated tile IDs | **MIGRATE** to canonical widget providers; retire only presentation catalog |
| `auto_ontology/server/fpa/{variance,control,plans,scenarios,model}.py` | Relevant finance views and deterministic calculations | **KEEP**; wrap in typed authorized data providers |
| `auto_ontology/server/fpa/scope.py` | Tenant, business role and data-scope checks; no scope = deny | **REUSE/HARDEN**, enforce on new endpoints/cache/export |
| `auto_ontology/server/fpa/data.py` | Source binding, closed cutoff and short-TTL data reads | **ADAPT** with publication/source-vintage invalidation |
| `auto_ontology/server/metrics/{registry,compiler,lineage}.py` | Approved metric revisions, compilation and some lineage | **REUSE**; semantic publication refers to metrics rather than duplicating them |
| `frontend/components/predict/{ForecastWidget,WidgetStudio}.tsx` | Approved-prediction widget forms/placements | **REUSE** inside FCST widgets, retain official-run governance |
| `auto_ontology/server/predict/forecasts.py` | Versioned official run machinery and predictive table publication | **ADAPT** reference lookup, no assumption of Qarnet official run |
| `auto_ontology/server/packs/refresh.py` | AI refresh stamp/run history, organization-wide refresh scheduler | **KEEP FOR AI**, add publication-aware finance result invalidation separately |
| `auto_ontology/server/work/{decisions,gate_review,store}.py` | Decisions, gate reviews, append-only audit evidence | **KEEP**; versioned widget refs can be attached to evidence |
| `frontend/components/fpa/planning/*Tab.tsx` | Legacy Budget, Forecast, Scenario, Workforce, Drivers tabs | **DEPRECATE UI** only after each relevant widget/workflow has parity |
| `frontend/components/fpa/{ActualsVariance,BudgetControl,PeerBenchmarking,Overview,WorkspacePanel}.tsx` | Old dashboards and workspace links | **DEPRECATE/REDIRECT** presentation; preserve controls and historical links |
| `frontend/package.json` | Includes `@tanstack/react-query`, RJSF, `@xyflow/react`, dnd-kit, Next/React | Prefer already installed packages; only add dependencies after a documented benefit |

**Unverified:** DB deployment state, completeness of Widget Registry, publication outbox handler, semantic Data Products, admin roles in a running tenant, end-to-end environment, actual CI pass, browser screenshots and user journey timings.

## 2.1 Important implementation incompatibilities found

- Legacy `TILES` includes repeated IDs such as `kpis`, `revenue_path`, `ebitda_by_unit`, `budget_use`. Import key must include `(provider, dashboard_id, tile_id)`; canonical widget logical ID alone is not enough for a historic screenshot/evidence row. Store a deterministic alias registry.
- Existing pack SQL dashboards and FPA Python-provider dashboards take distinct execution/cache paths. A single *result contract* must normalize them; do **not** force 3-statement finance into user-generated SQL.
- `fpa/tiles.py` `forecast()` reads `model.working_plan_id()` and withholds group statements for narrower scopes. New group totals are offered only to authorized full-group scope; do not fabricate partial group P&L/BS consolidation from BU rows.
- `packs/dashboards.py` cached SQL tile data uses tenant/catalog/layout stamp, but not all new finance revision/evidence/role facts. New cache key must include effective data-permission fingerprint, each resolved version and publication pointer.
- `CustomDashboard` handles AI/chat tiles and permits old saved queries. Saved AI tile is **not** automatically a certified organization-wide finance metric.
- Text-to-SQL currently requires a direct data question in chat. Widget Composer may construct a **draft from approved providers**, not author/execute new SQL while a user is arranging a dashboard.

# 3. Detailed screen architecture: desktop, laptop and mobile

## 3.1 Shared dashboard shell

Single full-viewport desktop overview at 1440×900 reference size, with 12-column grid and minimal visual clutter. Primary widgets fit above the fold wherever reasonable; detail belongs in a common side sheet/expansion popup. Do not require a long scroll to read the default executive summary. Scroll is acceptable *inside expanded tables* and on narrow screens. Do not hardcode a pixel-perfect screenshot into CSS; design must adapt to real user text size and accessibility zoom.

Global shell order: navigation → dashboard switcher (two finance destinations, plus personal dashboards as a separate area) → title and business question → compact context bar (company, fiscal period/cutoff, entity/BU, reporting currency, comparison version, data freshness) → view selector → grid → small provenance footer. No project-stage cards in finance dashboards.

Global interactions: choose context, change authorized filters, inspect widget, save to library, compare pinned versions, export if authorized, ask Sidekick grounded question, open related Work evidence **as a link**, edit personal layout if entitled. Changing filters synchronizes compatible widgets; no unauthorized widening when user selects `All`.

Accessibility: keyboard focus to each widget and its inspector; tooltips not the sole source of information; text alternative for charts, color + text statuses, live-region on refresh, accessible modal focus trap/escape, sticky title in sheet, numeric tabular alignment and long-tables pagination. Floating dialogs never obscure mandatory controls or appear behind an overlay.

Visual discipline from previous Frontier Finance direction: light enterprise style, neutral surfaces, restrained accent color, compact readable cards, fine dividers, short business labels, explicit `AI` chip only for LLM/ML-sourced analysis, separate **Model** label for predictive ML, never decorate deterministic finance outputs as AI.

## 3.2 Responsive behavior

| Viewport | Grid | Behavior |
|---|---|---|
| ≥ 1280 px | 12 columns, default 4 KPI cells as one top strip | 2-column lead/evidence rows, no horizontal page scroll |
| 1024–1279 px | 12 internal columns, cards stack logically | Preserve KPI → lead chart → diagnostics → supporting hierarchy |
| 768–1023 px | Two principal columns for cards | Filters in a drawer, still one click to inspector |
| < 768 px | Single column | Preserve semantic reading order; popups become full-height sheets; editing may switch to reorder buttons |

The `DashboardGrid` already provides a responsive basis; **testing must confirm** the exact breakpoints and focus behavior. No new drag library by default.

## 3.3 Concrete application screen inventory

| Screen ID | User-visible screen | Location | Primary contents | State ownership |
|---|---|---|---|---|
| FIN-S01 | Performance & Control | Dashboard A | Four KPI strip, financial lead chart, diagnostics, support widgets | Dashboard composition |
| FIN-S02 | Digital Diagnostics view | Dashboard A `view=diagnostics` | Issue breakdown, variance waterfall, drivers, evidence | Finance diagnostics service |
| FIN-S03 | Budget Control view | Dashboard A `view=budget-control` | Availability donut, commitments, exception/matching insight | Budget-control engine |
| FIN-S04 | Planning & Decision Intelligence | Dashboard B | Target comparison, driver impact, scenarios and risk | Dashboard composition |
| FIN-S05 | Forecast view | Dashboard B `view=forecast` | Official forecast, range, model passport and approved run identity | Predictive engine |
| FIN-S06 | Scenarios view | Dashboard B `view=scenarios` | Scenario selector/compare and sensitivity/Monte Carlo results | Scenario Simulation |
| FIN-S07 | Decision Intelligence view | Dashboard B `view=decision-intelligence` | Options, objective/constraints and evidence | Decision Optimization |
| FIN-S08 | Widget Library | `/widgets` (proposed) | Search, facets, preview, reusable instances | Widget Registry |
| FIN-S09 | Widget Inspector | Context-preserving modal/sheet | Expanded chart, metrics, breakdown, logic, evidence and AI | Widget runtime |
| FIN-S10 | Personal Dashboard | Existing `/dashboards/mine/[id]` | User-selected widgets/layout, private/shared | CustomDashboard + registry |
| FIN-S11 | Project Space | Existing Work Projects | Current W01 progress and pinned finance package refs | Work runtime |
| FIN-S12 | Task Cockpit | Existing Work item context | AI-prepared decision, evidence, approval, response | Work decisions/gates |
| FIN-S13 | Audit & Outcomes | Completed Project Space | Frozen decision/result snapshots and publication delivery state | Work ledger + finance artifacts |
| FIN-S14 | Widget Studio | Admin → Widgets | Registry revisions, staging, publishing, impact graph | Admin / widget publication |
| FIN-S15 | Data & Metric Studio | Admin → Data → Metrics | Metric/semantic definitions, version lineage, policy | Existing metrics registry |
| FIN-S16 | Publication Monitor | Admin → Finance Publications | Consumer delivery status, retry, incidents, readbacks | New Step 08 publication outbox consumer |

`FIN-S01` to `FIN-S07` are **views in two dashboards**, not seven independent dashboard products. `FIN-S11`/`S12` are **not** part of any finance canvas. Specialized Peer Benchmark may later be a separate opt-in experience after source licensing/privacy review, not an undisclosed third core dashboard.

# 4. Dashboard A — Performance & Control: complete layout and processing

## 4.1 Default `Performance` desktop composition

**Header:** `Performance & Control · FY2026 YTD through Oct 2026 · AED · Qarnet Energy Group (synthetic)` as **illustrative fixture context**; actual API values must replace this automatically. An actual number is shown only when retrieved from certified data, never from an illustration.

| Grid row | Coordinates `(x,y,w,h)` on the 12-column internal grid | Canonical widget | User question | Default visual |
|---|---|---|---|---|
| 1 | `(0,0,3,2)` | FIN-01a Revenue KPI | How much revenue posted YTD? | Value + comparison vs **same months** prior FY and official budget if available |
| 1 | `(3,0,3,2)` | FIN-01b EBITDA KPI | How profitable is the business YTD? | Value, EBITDA margin and comparison |
| 1 | `(6,0,3,2)` | FIN-01c EBITDA vs Budget | Where is the gap vs **published** budget? | Signed favorable/unfavorable variance, or `No official budget` |
| 1 | `(9,0,3,2)` | FIN-01d Cash/Control KPI | What is the cutoff balance, availability or control state? | **Stock as at cutoff**, no sum of monthly cash |
| 2 | `(0,2,8,5)` | FIN-02 Financial Trend | How have revenue/EBITDA changed? | Lines, actual vs valid budget/LY, correct source-class labels |
| 2 | `(8,2,4,5)` | AI-01 Digital Diagnostics | What changed most and what explains it? | Ranked grounded exceptions + compact AI/prep action; no invented causal facts |
| 3 | `(0,7,6,4)` | FIN-03 Variance Bridge | What drove budget-to-actual EBITDA? | Waterfall, including unexplained residual explicitly |
| 3 | `(6,7,6,4)` | FIN-04 BU Contribution | Which legal entity/BU explains the movement? | Ranked columns/table with permission filters |

**Implementation note:** `FIN-01a`–`FIN-01d` are **placements/instances of FIN-01**, not four new registry logical IDs. They share a renderer and have distinct `metric_ref`, period and authorized comparison settings. Default may use widgets with compact heights to fit viewport; only primary content must be immediately visible.

**Exact finance semantics:**
- Revenue and EBITDA = January–October 2026, if those periods are closed and certified for relevant entities; FY2025 Jan–Oct is the like-for-like comparative. Historical FY2025 complete year is **not** a proper YTD denominator.
- `EBITDA = revenue + cogs + personnel + other_opex` under the module's profit-effect signs; verify mapping and entity eliminations before group total.
- Variance `actual − published_budget` for matching periods, scope, currency, metric revision. If no approved and published FY2026 budget is available, display `No approved budget reference`; `0` is forbidden.
- `Closing cash` is a **single balance at 2026-10**, not the sum of Jan–Oct balances. Difference between months is a movement; movements are not by themselves a certified statement of cash flows.
- Group EBITDA is not merely sum of independently normalized BU figures when consolidation eliminations are required. Mark `NOT_COMPARABLE` until configured.

### 4.1.1 Performance interactions

- Hover/focus on KPI: exact period basis, amount scale, metric definition version, source and data class.
- Select month in trend: crossfilter allowable supporting widgets to that month with an explicit `Month detail` state; do not corrupt the default YTD context.
- Click anomaly in AI-01: common Widget Inspector opens the grounded observation and exact source rows; an authorized `Open investigation` link launches Work context in separate task flow.
- Click BU bar: narrow to BU if authorized; no group-wide caching from a previous user; `All` means **all permitted** only.
- Click `Compare` switch: budget only if official published and delivery-compatible, forecast only if authoritative official-run ref. Each series gets a value-class label.

## 4.2 `Diagnostics` view

| Position | Widget | Detailed behavior |
|---|---|---|
| Lead 8/12 | FIN-03 Variance Bridge | P&L-account-to-BU drilldown, reconciliation residual |
| Right 4/12 | AI-01 Digital Diagnostics | Facts vs hypotheses vs unresolved; confidence is evidence sufficiency, not invented statistical confidence |
| Lower 6/12 | FIN-04 BU Contribution | Rank by absolute material impact; guard minimum comparator coverage |
| Lower 6/12 | FIN-05 Statement Explorer | P&L and BS at verified grain, account drilldown where authorized |
| Secondary reveal | GOV-01 Evidence | Source lineage, DQ checks, version history and linked findings |

`Digital Diagnostics` is a **part of Business Intelligence**, not an orphan standalone module. Pipeline: deterministic anomaly extraction → materiality rules → drilldown selection → relation to operations/variance cases → evidence linking → AI explanation/hypotheses → human confirmation. A possible price/volume/mix decomposition is **not** shown unless the required actual and comparison driver values, units and product mix are present. AI never pretends correlation proves causality.

Diagnostic taxonomy: `MATERIAL_VARIANCE`, `UNEXPLAINED_RESIDUAL`, `DRIVER_DEVIATION`, `PERIOD_ANOMALY`, `DATA_QUALITY`, `CONTROL_EXCEPTION`, `CASH_CONSTRAINT`, `FORECAST_DRIFT`, `UNSUPPORTED_COMPARISON`. Display what is verified, which drilldown can prove more, who owns an associated Work case (in the Task link only), and as-of.

## 4.3 `Budget Control` view

| Position | Widget | Calculation and policy |
|---|---|---|
| Top KPIs | FIN-01 (budget available, consumed, committed, overspent code count) | Use existing `control.position`, approved/published budget and valid approved transfers |
| Lead 6/12 | CTRL-01 Budget Utilization Donut | Slices of consumed/booked/open commitment/available without double counting PR, PO, GR, invoice |
| Lead 6/12 | CTRL-02 Commitments & Availability | Entity/BU/cost center/budget code; as-of transaction date |
| Detail 8/12 | CTRL-03 PR→PO→GR→AP reconciliation | Expanded exception table and lineage, source IDs masked per policy |
| Detail 4/12 | AI-01 control diagnostics | Deterministic issue severity + AI-grounded explanation |

**Source-of-truth formula:** published approved budget + eligible approved net transfers − booked eligible actuals − open commitments, where open commitments are computed once using source-linked PR→PO→GR→AP status and organization policy (`pr_reserves_budget`). A posted invoice also in GL is **not** subtracted again as a second expense. Display reconciliation exceptions with values or `UNAVAILABLE` rather than visually hiding mismatches.

**Permission:** BU owner gets only scoped BU data. A company admin without a finance business grant has no read permission. Historical signed control reports are pinned to the effective official budget version at that time; current transfers do not retroactively restate the old published snapshot.

# 5. Dashboard B — Planning & Decision Intelligence

## 5.1 Default `Targets` view

**Header:** `Planning & Decision Intelligence · FY2027 · Target reference [approved target package if present] · AED`. It must reveal different dates for actuals cutoff, approved target, budget publication and forecast run. Avoid one ambiguous global `as of` label.

| Row | Grid coordinates | Widget | Business question |
|---|---|---|---|
| 1 | `(0,0,3,2)` | FIN-01 Target revenue | What is the FY2027 approved/draft revenue target? |
| 1 | `(3,0,3,2)` | FIN-01 Target EBITDA | How does target profitability change? |
| 1 | `(6,0,3,2)` | FIN-01 Target margin | What margin is implied? |
| 1 | `(9,0,3,2)` | FIN-01 Target-to-proposal gap | Where do BU submissions differ? |
| 2 | `(0,2,7,5)` | PLAN-01 Target Comparison | Baseline vs approved target vs bottom-up draft, by year/month |
| 2 | `(7,2,5,5)` | PLAN-02 Driver Library & Impact | Which operational/financial drivers could reach the target? |
| 3 | `(0,7,6,4)` | PLAN-04 Target Allocation | Which entities/BU's carry which share and why? |
| 3 | `(6,7,6,4)` | PLAN-03 Scenario Comparison or AI-02 Decision Insights | Which cases are feasible/approved for comparison? |

`PLAN-02` **combines** driver catalog and modeled impact in one widget with three integrated modes, never a separate Driver Impact dashboard: **Library** (driver definition, unit, owner, source), **Impact** (engine-calculated before/after P&L/BS/CF), and **Sensitivity** (bounded uncertainty and dependency paths). Drivers in prediction SHAP explain a model's output, not automatically the causal impact of changing a business driver.

### 5.1.1 Target context hierarchy

- `Certified FinancialBaselineRef` (Step 05) → `TargetPackage` (Step 06) → `W01 G1 approved target set` → draft budget submission (Step 07) → `G5 approved BudgetCandidate` → `G6 PublishedBudgetSnapshot` (Step 08).
- Never describe a draft/target as a published budget. An approved target ref is **not** a G5 budget approval.
- For Qarnet, FY2027 target rows require **all Jan–Dec 2027 months**, not the existing demo 2026-11..2027-10 horizon. If source model lacks 2027-11/12, show an explicit incomplete coverage status and block official full-year comparisons/simulations.
- Prior FY2026 is `2026-01..2026-10` YTD actuals plus Nov/Dec only if an explicit, separately versioned forecast/estimate/outlook exists. Label any bridge as `PROVISIONAL` until approved. Never invent last two months.

## 5.2 `Forecast` view (reuse actual Prediction Engine UI)

| Section | Widget | Required interaction |
|---|---|---|
| Main chart 8/12 | FCST-01 Forecast + intervals | Actual history, model estimate, 80% interval if model produced it, horizon and official run ID |
| Model card 4/12 | FCST-02 Model Passport | Model version, deployed status, dataset vintage, evals, owner, sanity bounds, approval |
| Supporting | PLAN-02 Driver Library & Impact | Financial drivers for planning, clearly distinguished from ML explanation |
| Supporting | FIN-02 trend comparator | Prior approved forecast snapshots / applicable budget if periods match |

Preserve the existing **Forecast / Drivers / Model** subviews in the expanded `FCST-01` inspector; they are not substitutes for the canonical finance Driver Library & Impact. If no official run exists show `No official forecast available`; exploratory predictive runs cannot be renamed `official` by a visual switch. A changed latest model must never alter a historical decision's pinned `forecast_run_ref`.

## 5.3 `Scenarios` view

| Main | Content | Engine or block condition |
|---|---|---|
| PLAN-03 Scenario Comparison | Conservative/Base/Stretch/Custom side-by-side, clearly tagged `simulation` | Scenario Simulation Engine Step spec, pinned baseline and full coverage |
| PLAN-02 combined Driver Library & Impact | Driver deltas, ranges and modeled effects | Engine-backed, no AI-made financial outputs |
| RISK-01 Sensitivity/Tornado | Which changes have largest impact? | Bounded deterministic sensitivity; optional Monte Carlo with explicit distributions/seed |
| RISK-02 Cash Constraint Monitor | Cash-floor/covenant breaches by entity and period | Three-statement run, verified cash/integrity |

No official budget/forecast publication from a saved scenario. `Simulate` button calls versioned server engine, not an LLM. `Save scenario` writes draft result and input manifest. `Reference in decision` creates a pinned evidence reference; `Approve` remains in Task Cockpit with appropriate business gate, if that process supports it.

## 5.4 `Decision Intelligence` view

| Main | Content | Authority |
|---|---|---|
| AI-02 Decision Insights | Evidence-grounded options, assumptions and recommended human follow-up | LLM explains; cannot sign |
| PLAN-03 Alternatives | Verified scenario and optimization alternatives, business trade-offs | Simulation/optimization endpoints; `NOT_READY` if not built |
| RISK-02 Constraints | Binding constraints, breaches and data completeness | Policy/deterministic engine |
| GOV-01 Evidence | Calculation version, data source, owner and decision links | Governed archive |

Optimization **must not** claim globally optimal if only a local LP surrogate was optimized and the three-statement re-run passed. Display separately: solver status, financial verification status and approval status. Eligibility, constraints, future CAPEX liabilities and time-horizon coverage are mandatory. Without verified Decision Optimization capability, show a learning state and read-only candidate explanation; **do not display fake recommended alternatives.**

## 5.5 Specialized extension policy

Peer Benchmark (`PEER-01`) may be inserted via Widget Library on an authorized personal/shared page or an optional future specialist page, provided source licensing, minimum peer counts, currency/period normalization and synthetic flags are satisfied. It is **not** a third core finance dashboard by default. Workforce (`PLAN-06`), CAPEX (`PLAN-07`) and control exceptions are widget placements, not new top-level dashboard products.

# 6. Canonical widget catalog and complete provider/inspector mapping

**Single namespace:** canonical IDs from Step 02; no alternative `W01..W20` competing ID scheme. These IDs are logical *definitions*, not database row IDs and not the same as W01 business workflow.

| Widget ID | Definition and permitted view | Primary provider/ref (source / proposed adapter) | Core inspector | Readiness policy |
|---|---|---|---|---|
| FIN-01 | Financial KPI; both dashboards | `metrics.registry` + verified FPA/Predict metrics | KPI Definition | Actual/approved result only, per series |
| FIN-02 | Financial Trend; Performance/Forecast | `fpa.variance`, certified series, appropriate forecast ref | Trend Drilldown | Never mix mismatched periods |
| FIN-03 | Variance Bridge; Diagnostics | `fpa.variance` and `engine.budget.variance_bridge` | Variance Waterfall | Only where comparator exists |
| FIN-04 | BU Contribution; Performance/Diagnostics | `fpa.variance` and hierarchy-filtered actuals | BU Driver Drilldown | Restrict and reconcile group totals |
| AI-01 | Digital Diagnostics; Performance/Diagnostics | deterministic diagnostic cases + finance-review prompt | Diagnostics Evidence | AI narrative separated from fact |
| FIN-05 | Statement Explorer; Diagnostics | `fpa.data`, statement engine/finance model with proper historical context | Statement Inspector | Certified source grain or unavailable |
| PLAN-01 | Target Comparison; Targets | `TargetPackage`/Baseline, later `PublishedBudgetSnapshot` | Target Definition | Label target vs budget separately |
| PLAN-02 | **Driver Library & Impact combined**; Targets/Scenarios | driver registry + model/scenario solver adapter | Driver Inspector (Library/Impact/Sensitivity) | Formula/engine version mandatory |
| PLAN-03 | Scenario Comparison; Targets/Scenarios/Decision | Scenario Simulation Engine | Scenario Inspector | Draft/simulated; never official |
| PLAN-04 | Target Allocation; Targets | signed target package, allocation service | Allocation Inspector | Reconcile sum; signed G1 ref |
| AI-02 | Decision Insights; Planning | grounded Decision Preparer + eligible Work facts | Decision Insight Inspector | LLM output not financial source |
| GOV-01 | Financial Evidence; all | data-quality + metrics provenance + Work manifests | Evidence & Lineage | ACL and version pinned |
| CTRL-01 | Budget Utilization Donut; Budget Control | `fpa.control` and commitment engine | Utilization Inspector | Valid published effective budget |
| CTRL-02 | Commitments & Availability; Budget Control | `fpa.control` | Commitment Inspector | PR/PO/GR/AP no double count |
| CTRL-03 | PR/PO/GR/AP–GL Reconciliation; Budget Control | `fpa.control`/commitment match | Procurement Chain Inspector | Source linkage and exceptions |
| PLAN-05 | Submission Gap; Targets/Project linked | `fpa.plans` + Step 07 signed BU versions | Submission Gap Inspector | Submitted only, no assumed zeros |
| PLAN-06 | Workforce Cost & FTE; optional Planning | `fpa.workforce` aggregate | Workforce Inspector | Aggregate only; HR restricted |
| PLAN-07 | CAPEX Portfolio & Cash Schedule; optional Planning | `fpa_capex_plan`/Step 07 finance run | CAPEX Inspector | Cash timing and future obligation |
| FCST-01 | Forecast Intervals; Forecast | `predict.forecasts` + existing `ForecastWidget` | Forecast/Drivers/Model | Official run required for official label |
| FCST-02 | Model Passport; Forecast | `predict.governance`, model version | Model Inspector | Approved deployment facts only |
| RISK-01 | Sensitivity/Tornado; Scenarios | `engine.sensitivity`/`montecarlo`, adapter | Risk Assumptions Inspector | Reproducible input hash, seed |
| RISK-02 | Cash Constraints; Scenarios/Decision | financial model/scenario/optimizer | Constraint Inspector | Bound and verified scope |
| PEER-01 | Benchmark Comparison; optional | `fpa.peers` only with licensed/reviewed data | Peer Evidence Inspector | Insufficient peers/error visible |
| AI-03 | Management Opportunities; optional | validated finance facts + AI prework | Opportunity Evidence Inspector | Proposal only, not financial result |

**Provider implementation condition:** `provider_ref` above is conceptual; register allowlisted adapters that invoke the existing actual Python functions, not dynamic dotted imports supplied by users. Step 02's registry schema must exist and be migrated before wiring these definitions. A catalog entry's existence never implies a working backend or official financial values.

## 6.1 Widget placement rules

- Dashboard A default uses `FIN-01`, `FIN-02`, `FIN-03`, `FIN-04`, `AI-01`. Additional views use `FIN-05`, `GOV-01` and `CTRL-01/02/03`.
- Dashboard B default uses `FIN-01`, `PLAN-01/02/03/04`; specialist views use `PLAN-05/06/07`, `FCST-01/02`, `RISK-01/02`, `AI-02` and `GOV-01`.
- A dashboard can embed a single widget several times with different authorized settings, but should warn when duplicate information reduces executive value.
- A Project can pin a read-only instance/snapshot into an artifact or human task, but may not own or modify the canonical financial metric definition.
- The library supports `compact`, `expanded`, `embedded` and `export_snapshot`, with permission/metric provenance in each. A user with a different scope opening a historic reference sees only authorized data or a redacted placeholder.

# 7. All widget popups and microinteractions — detailed inspector contract

## 7.1 One common inspection system

Clicking a widget opens **one unified Inspector** built by adapting `PackAnalysis.AnalyseModal`, preserving route/filter context and accessible focus. Header: metric/widget title, value classification, period, scope, currency, selected comparator, source recency and `AI`/`Model` label where applicable. Core tabs: `Overview`, `Breakdown`, `Calculation`, `Sources & Evidence`; optional `AI Analysis`, `Model`, `Controls`, `History` only if provider supports them. Popups must be narrow enough to see the originating chart on desktop or may expand to a two-column sheet; one popup at a time; no nested modal avalanche.

**Common actions:** select comparator, change date/scope within granted bounds, copy a link with pinned context, save widget (if allowed), export authorized data, open source/evidence, ask Sidekick a grounded question, close via Escape. Links and exports preserve strict ACL. No `Approve` financial button in the inspector; decision goes through Task Cockpit.

**Common provenance strip:** `Data class | metric rev | source/product vintage | publication/forecast ref | control state | computed at | refreshed at | stale marker`. Every chart series must show **its own** value class and source if a composite chart mixes actuals, budget, official forecast, projections or simulations.

**Common error states:** `ACCESS_DENIED` (no data value), `NOT_READY` (upstream capability not built), `NOT_COMPARABLE` (wrong time/FX/grain), `NO_OFFICIAL_REF`, `STALE_SOURCE`, `PARTIAL_DELIVERY`, `INTEGRITY_FAILED`, `EMPTY_VALID`, `ERROR_RETRYABLE`. Each offers an actionable remedy (which project/admin/source) without leaking sensitive identifiers.

## 7.2 Per-widget popup requirements

| Widget | Popup tabs/fields | Action & validation |
|---|---|---|
| FIN-01 | KPI definition, formula inputs, period type, comparison, metric revision, authorized BU breakdown | Copy deep link, show missing reference explicitly |
| FIN-02 | Trend with monthly points, comparator dropdown, fiscal alignment, anomaly markers, source by series | Verify same calendar and currency before % delta |
| FIN-03 | Waterfall starting/ending values, per-line effect, residual, grouped BU contributions | Reject unexplained price-volume attribution |
| FIN-04 | BU contribution ranked view, entity/BU hierarchy, aggregate reconciliation, allocation notes | Narrow scope only; show non-additive totals correctly |
| AI-01 | Verified anomalies, hypotheses, evidence, prompt version, model, limitations | `Open Work investigation` link only; no direct assigned task inside dashboard |
| FIN-05 | P&L / BS toggle, fiscal month, ledger/account drilldown, translation/elimination, balances checks | Cash balance as stock, not YTD sum |
| PLAN-01 | Baseline/target/budget/forecast side-by-side, full FY periods, version lineage, guardrail | `Set target` links to Target Studio/Project task; not inline dashboard edit |
| PLAN-02 | **Library** driver source/owner/unit → **Impact** before/after financial model → **Sensitivity** impacts, constraints and vintage | Slider changes create **unapproved preview**, debounced engine call; never persist official amounts |
| PLAN-03 | Scenario cards, monthly financial outputs, assumptions, differences, readiness and exact input hashes | Compare at most bounded scenarios; save draft with full provenance |
| PLAN-04 | Group/entity/BU allocations, weights, signed head total, rounding residual, exceptions | Allocation edits in Target Studio Work context; inspector view is read-only unless delegated task flow |
| AI-02 | Evidence-linked option set, alternative outcomes, constraints, decision caveats, agent/model/prompt | `Open Task Cockpit` for decision; no AI approval |
| GOV-01 | Source systems, data-products, lineage graph, metric versions, run receipts, hash, chain and redactions | Verify receipts; historical access rechecked |
| CTRL-01 | Donut decomposition, consumed/open commitments/available, budget revision, reversal handling | Drill into budget-code exceptions; prevent double count |
| CTRL-02 | PR/PO/GR/AP commitments table, aging, dates, budget codes, availability recompute | Account-level and document ACL before drilldown |
| CTRL-03 | Full linked procurement chain; unmatched docs, duplicate GL/AP count checks | Show IDs only if authorized, export anonymized when required |
| PLAN-05 | Target vs submitted by BU, unsubmitted/exception list, date and signed coverage | Direct to BU Task context for owners; never label missing as zero |
| PLAN-06 | FTE open/hire/exit/transfers, payroll/benefits aggregation and checks | Suppress salary/position detail outside HR role; group small-cell privacy policy |
| PLAN-07 | CAPEX schedule, delay vs cancel, project timing, depreciation/cash impacts | Beyond-horizon deferred cash obligation visible |
| FCST-01 | **Forecast / Drivers / Model** retained from predictive experience, history, 80% interval, official run and deployment | Display `No official run` instead of a demo curve |
| FCST-02 | Model passport, training cutoff, evaluation, drift, deployment approval and source | `Approved model` not automatically `official outlook` |
| RISK-01 | Assumption ranges, distribution, correlation, seed, iterations and tornado/quantiles | No pretend probability without specified distributions |
| RISK-02 | Per-month/group/entity cash floor, debt/facility covenants, binding constraints and verified status | Unverified optimization flagged `not approved` |
| PEER-01 | Peer set, as-of, source URLs, normalization and sample threshold, licensing | Show `insufficient peers`/`synthetic` status clearly |
| AI-03 | Opportunity hypotheses, estimated deterministic value if available, evidence, owner and uncertainty | Draft for human follow-up, no automatic process creation |

## 7.3 Slider and chart interaction contracts

`PLAN-02`: slider has min/max/step from approved driver definition, current value, delta, unit and scenario snapshot. Preview request includes `(tenant derived on server, driver_revision, baseline_ref, target_ref, horizon, entity_scope, changes, idempotency_key)` and returns `{result_hash, engine_version, before, after, impact_bridge, checks, warnings}`. Server validates all values; never compute enterprise financial value in JavaScript. Cancel discards draft. `Apply to scenario` saves only a draft scenario with human permission, **not** official target or budget.

`FCST-01`: forecast uncertainty slider/control, where applicable, changes display horizon/interval **without changing the underlying approved model**; forecasting a new date is a separate governed run. `RISK-01` distribution controls create new simulation revision and re-run with explicit seed.

`CTRL-01` donut center shows **one source-defined total** plus label (e.g., approved budget or consumed) and every arc has currency value, % of valid denominator and distinct textual label. Disabled or null figures do not render as zero-angle green success.

`FIN-03` chart has exact start+sum(deltas)=end tolerance; when mismatch, show a **residual** bar and data-quality warning, not an unaccounted 'Other' plug. `FIN-04` drilldown cannot treat parent+child additive totals as separate contributions.

# 8. Semantic Finance Data Products and publication consumption — canonical design

## 8.1 No new metric or publication truth

The **approved metric registry** governs definition/version and calculation source. Finance engines provide deterministic calculation. `FinancialBaselineRef`, signed `TargetPackage`, G3 candidate, G5 approval certificate and G6 `PublishedBudgetSnapshot` are **different immutable identities**. The Widget Registry stores presentation/provider references; it does not become a financial ledger or override an approved financial version.

Recommended canonical finance read domains (**new proposed data products, not verified deployed names**):

| Data Product | Input authority | Grain | Version and status | Consumers |
|---|---|---|---|---|
| `finance.actuals.closed` | SAP/warehouse bound `pl_actual`, `bs_balance`, period table and DQ | month × entity × BU/account for P&L; month × entity/account for BS | source vintage and reviewed cutoff, `ACTUAL` | FIN-01..05, diagnostics |
| `finance.metrics.certified` | metric registry + source facts | metric × scope × period × currency | approved metric rev, source hash, DQ | Dashboard A/B shared KPIs |
| `finance.baseline.reviewed` | Step 05 signed baseline package | scope × fiscal period × metric | `FinancialBaselineRef` | Targets/Planning |
| `finance.targets.approved` | Step 06 G1 TargetPackage and receipt | scope × 2027 month × target metric | target revision, signed status | PLAN-01/04, BU budget input |
| `finance.budget.official` | Step 08 G6 immutable publication | fiscal year × month × entity × BU × cost-center × account | `publication_id`, `budget_revision_hash`, `PUBLISHED` | actual-vs-budget, control, forecast baselines |
| `finance.budget.control` | official budget + eligible transfers + procurement actual/commitments | as-of × budget code × entity/BU | effective source refs and DQ | CTRL-01..03 |
| `finance.forecast.official` | predictive approved run and active deployment | run × date × entity/series | `forecast_run_id`, model version and source vintage | FCST-01/02 |
| `finance.scenario.preview` | scenario engine result | scenario run × entity × month × KPI | `SIMULATION`, input/result hash | PLAN-03, RISK-01/02 |
| `finance.optimize.preview` | verified optimization alternative | solution × entity × month × business lever | `PROPOSAL`, solver+finance verification | Decision Intelligence |

Do not assume all rows already exist. The actual data platform may use different physical names; register each canonical product ID to an approved physical mapping and supply a certification report. A data product can be `NOT_READY` with explicit needs; the UI must not silently fall back to ad hoc legacy SQL to make an official chart look populated.

## 8.2 Semantic binding and ontology relationships

Versioned conceptual relations (**proposed graph vocabulary**):

`LegalEntity → belongsTo → Company`; `BusinessUnit → belongsTo → LegalEntity`; `CostCenter → belongsTo → BusinessUnit`; `Account → mapsTo → FinancialMetric`; `MetricRevision → derivedFrom → DataProductVersion`; `FinancialBaselineRef → basedOn → SourceVintage`; `TargetPackage → basedOn → FinancialBaselineRef`; `ApprovedTargetSet → signedBy → DecisionRecord`; `BudgetReleaseCandidate → basedOn → ApprovedTargetSet`; `PublishedBudgetSnapshot → wasApprovedBy → G5Certificate`; `PublishedBudgetSnapshot → publishedBy → G6Record`; `WidgetInstance → reads → DataProductVersion`; `WidgetSnapshot → evidenceFor → DecisionRecord`.

Every edge has a tenant, source/target version, relation type, provenance and effective interval where applicable. This graph is **metadata/semantic navigation**, not a substitute for source-access checks. Metrics registry still owns formulas; ontology only points to versioned facts. No modifying old graph relationships in place to rewrite audit history; supersede them with effective timestamps and clear current pointers.

## 8.3 G6 `budget.published.v1` consumption protocol

**Step 08 emits an authoritative event only after the G6 publisher and postgate checks have passed and the canonical budget publication transaction commits.** The event is a reference to an immutable object, not an unreviewed table dump.

```json
{
  "event_type": "budget.published.v1",
  "event_id": "EVENT_ID_FROM_OUTBOX",
  "tenant_id": "TENANT_SERVER_DERIVED",
  "publication_id": "IMMUTABLE_PUBLICATION_REF",
  "fiscal_year": 2027,
  "budget_revision_hash": "SIGNED_COMPOSITE_RELEASE_HASH",
  "approval_certificate_ref": "G5_CERTIFICATE_REF",
  "g6_decision_ref": "G6_DECISION_REF",
  "metric_registry_version_set_hash": "APPROVED_METRIC_SET_HASH",
  "source_vintage_manifest_ref": "SOURCE_MANIFEST_REF",
  "currency": "AED",
  "emitted_at": "RFC3339_FROM_SERVER",
  "schema_version": 1
}
```

All values above are **schema placeholders**, not real historical events. The receiving server authenticates the outbox channel and re-reads the publication from the authoritative store; it must **not trust supplied tenant/version/hash without verification**.

### Exactly how a finance dashboard becomes current

1. G6 authoritative store commits immutable `PublishedBudgetSnapshot` and official pointer; `publication_id` is stable and includes expected signed hash.
2. Outbox handler publishes `budget.published.v1` with idempotency identity `(tenant, publication_id, consumer_id)`.
3. Finance Data Product consumer writes a **new** version with explicit source IDs, metric mappings, month/entity coverage, FX and consolidation metadata. Do not truncate the old version in place.
4. Consumer re-reads its own published artifact and recomputes a canonical business-content digest, compares to signed publication manifest and emits delivery receipt `DELIVERED` or typed error.
5. Semantic/ontology consumer writes versioned links only after its own reference checks. It returns an independent receipt; ontology cannot claim finance data-product delivery by proxy.
6. Widget runtime invalidates only affected cache keys via data-product dependency graph. Subsequent read uses **resolved publication reference** and the matching data-product version, not an arbitrary `latest` table mixed with a historic budget.
7. Dashboard client replaces a full scoped result envelope atomically; if any mandatory comparison series is still on old version, render `Refresh pending`/`PARTIAL_DELIVERY`, or show old fully consistent snapshot. Do not mix two budget revisions within one chart.
8. Project audit records `PUBLISHED` independently from `PENDING/PARTIAL/DELIVERED` downstream delivery. Human reviewer can see which consumers lag; no falsified success.
9. Retry outbox consumer safely with exponential backoff; payload/expected hash and publication pointer remain unchanged. A hash mismatch is an integrity incident and **must not be auto-healed by rewriting signed content**.

## 8.4 State machine and consumer receipts

| State | Source | Interpretation/UI |
|---|---|---|
| `DRAFT` | Budget development | Not an official budget; planning draft only |
| `TARGETS_APPROVED` | W01 G1 | Financial objectives signed, **not** approved budget |
| `APPROVED_PENDING_PUBLICATION` | G5 certified budget | Finance approved; distribution not official yet |
| `PUBLISHED` | G6 immutable authoritative budget | Official version exists, but no claim of downstream delivery |
| `PENDING`/`RUNNING` | Individual consumer | Background delivery underway; show previous consistent version or neutral pending |
| `PARTIAL` | Aggregated delivery state | Some consumers ready; dashboard comparison must enforce its own source readiness |
| `DELIVERED` | Consumer readback receipt | Specific consumer version matches expected signed source |
| `FAILED_RETRYABLE` | Consumer | Still publish-official, consumer stale; operator can retry |
| `FAILED_FATAL` | Consumer | Integrity/schema/auth/security fault, operator intervention and incident |
| `SUPERSEDED` | Later authoritative publication | Historic access pinned; current pointer moves, audit preserved |

### Required receipt fields

`consumer_id`, `tenant_id`, `publication_id`, `expected_release_hash`, `observed_release_hash`, `data_product_id`, `data_product_version`, `metric_registry_hash`, `row_count`, `period_coverage`, `entity_coverage`, `delivery_state`, `attempts`, `started_at`, `acknowledged_at`, `error_class`, `trace_id`. Include both **transport** delivery and **semantic readback** status: an HTTP 200 without matching counts/hash is not `DELIVERED`.

## 8.5 Snapshot isolation and consistency contract

- A dashboard response pins a `ContextVersionVector` at start of read: `{actuals_product_ref, metric_versions, budget_publication_ref, target_package_ref?, forecast_run_ref?, scenario_run_ref?, currency_fx_rate_set_ref?, scope_fingerprint}`.
- Widget providers cannot independently resolve a different `latest` version mid-response; a compositor chooses the vector once. For personal dashboards, each widget may choose its own source class, but a composite comparison must enforce same published budget ref.
- Use read-only transactional snapshot or immutable version rows and pointer resolution; if a pointer changes during read, retry once with new vector, otherwise expose `STALE_SOURCE` and let user refresh.
- Don't infer `DELIVERED` from publication event receipt, catalog version or local cache timestamp; verify the consuming product/ref.
- No `live`/`snapshot` ambiguity: `live` means newest **authorized, compatible** immutable version resolved for that read, not a mutable cached sum; an archived Work widget is always pinned and reauthorized on view.

## 8.6 Explicit invariants for financial correctness

| Invariant | Test oracle |
|---|---|
| Budget-to-actual comparator | Same metric definition/grain/time/scope/reporting currency, same official budget publication |
| `actuals` cutoff | Never beyond latest certified closed period; no FY2026 Nov/Dec fabricated |
| FY2027 full-year budget | Exactly Jan–Dec 2027 covered; no old 12-month rolling 2026-11..2027-10 accepted |
| EBITDA sign | `revenue + cogs + personnel + other_opex` with profit-effect convention |
| Margin | EBITDA / revenue, `N/A` for missing/zero denominator |
| Cash | Point-in-time balance, no sum over months |
| Control availability | No double-count of PR/PO/GR/AP/GL; approved net transfers only |
| Consolidation | Elimination rules and full scope required for group figures |
| Currency | Correct functional→reporting FX, effective date/rate vintage and units; no silently mixed currencies |
| Confidence | Explicit observed/estimated/simulated/model output; AI prose does not authorize values |
| DQ provenance | `CERTIFIED` only with signed source and passing hard controls; temporary pass is not permanent certification |
| Export/audit | Same pinned result hash and authorized scope as displayed widget |

# 9. Backend API contracts — proposed implementation

## 9.1 Architectural service split

`finance_widgets` (new provider adapter/compositor, module/package name proposed) reads from the **Step 02 Widget Registry** and the existing financial/metric services. `finance_publications` (new Step 08 consumer integration) receives immutable events and produces delivery receipts. `finance_semantics` (thin versioned metadata adapter) links existing Metrics/Data Product/ontology identifiers. None becomes a second financial calculation engine, second data pipeline orchestrator, or second W01 Work runtime.

Suggested new code locations (**subject to repo conventions and conflict scan**):

- `auto_ontology/server/finance_widgets/{router,registry_adapter,providers,context,render,cache,dependencies,tests}/`
- `auto_ontology/server/finance_publications/{consumer,receipts,dispatch,tests}/` as additive extension to the existing Work outbox, not a new queue product.
- `frontend/components/finance/{FinanceDashboard,PerformanceView,PlanningView,WidgetRenderer,WidgetInspector,ContextBar,StateBadge,widgets/}`; reuse packs and predict components by import, not copy-paste.
- `frontend/app/dashboards/finance/performance/page.tsx`, `.../planning/page.tsx` as optional new routes.
- `modules/finance/widgets/*.yaml` or equivalent registry seed; keep stable `budgeting_fpa` module data/API adapter until deprecation cutover.

## 9.2 Typed widget evaluation API

```http
GET /api/finance/dashboards
GET /api/finance/dashboards/{dashboard_id}?view=diagnostics&fiscal_year=2026&cutoff=2026-10
GET /api/finance/widgets/catalog?category=performance&search=variance
POST /api/finance/widgets/evaluate
POST /api/finance/widgets/evaluate-batch
GET /api/finance/widgets/{instance_id}/inspector?tab=calculation
POST /api/finance/widgets/instances
PATCH /api/finance/widgets/instances/{instance_id}
POST /api/finance/dashboard-compositions/{id}/placements
GET /api/finance/publications/{publication_id}/consumer-status
GET /api/finance/audit/widget-snapshots/{snapshot_id}
```

**Proposal, not an actual list of implemented routes.** Reuse `/api/packs/...` or already existing route names if changing them would break consumers; handlers must derive tenant and identity from authenticated server session. A request-supplied tenant is not trusted.

Example `evaluate-batch` request (**illustrative**):

```json
{
  "dashboard_id": "finance.performance",
  "view": "performance",
  "instances": ["INSTANCE_FIN01_REVENUE", "INSTANCE_FIN02_TREND"],
  "context": {
    "fiscal_year": 2026,
    "period_range": {"from": "2026-01", "to": "2026-10"},
    "entity_scope": ["ENTITY_ID_SELECTED_BY_USER"],
    "reporting_currency": "AED",
    "comparison_kind": "official_budget",
    "publication_ref": "OFFICIAL_VERSION_REF_IF_AVAILABLE"
  }
}
```

If `publication_ref` missing and `comparison_kind=official_budget`, the server resolves **current official published** with compatibility checks or returns `NO_OFFICIAL_REF`. It must not substitute `fpa_plan(kind='budget',status='draft')`.

## 9.3 Canonical WidgetResultV2

```json
{
  "widget_logical_id": "FIN-02",
  "widget_definition_revision": 1,
  "widget_instance_id": "INSTANCE_ID",
  "result_hash": "CANONICAL_RESULT_HASH",
  "data_status": "READY",
  "quality_state": "CERTIFIED",
  "scope": {"tenant_ref": "TENANT_FROM_SESSION", "entity_ids": ["AUTHORIZED_ENTITY"]},
  "calendar": {"basis": "flow", "periods": ["2026-01", "2026-10"], "actuals_cutoff": "2026-10"},
  "currency": {"code": "AED", "scale": "millions", "fx_vintage_ref": "FX_REF_OR_NULL"},
  "resolved_versions": {
    "metric_revisions": {"revenue": 1},
    "data_product_refs": {"actuals": "CERTIFIED_REF"},
    "budget_publication_ref": "PINNED_OFFICIAL_REF_OR_NULL",
    "target_package_ref": null,
    "forecast_run_ref": null,
    "scenario_run_ref": null,
    "finance_engine_version": "ENGINE_VERSION_IF_USED"
  },
  "series": [
    {"key": "actual", "value_class": "ACTUAL", "time_basis": "flow", "values": [], "source_ref": "CERTIFIED_ACTUALS_REF"},
    {"key": "budget", "value_class": "APPROVED_BUDGET", "time_basis": "flow", "values": [], "source_ref": "OFFICIAL_BUDGET_REF"}
  ],
  "controls": {"state": "PASS", "receipt_refs": ["CONTROL_REF"]},
  "evidence_refs": [],
  "refreshed_at": "RFC3339_FROM_SERVER",
  "distribution_state": "DELIVERED",
  "warnings": []
}
```

This example illustrates schema shape and **does not claim these references, values or a result exist**. When a product is undelivered, do not return `READY/CERTIFIED/DELIVERED` as in this illustrative success case. The client does not decide quality; the backend derives source status and result labels.

## 9.4 Error/status response contract

| HTTP | Error | Display/behavior |
|---|---|---|
| 401 | `NOT_AUTHENTICATED` | Session prompt; do not show last user's cached finance values |
| 403/404 | `ACCESS_DENIED`/`NOT_FOUND` | Explicit denied/hidden widget; no scope facts in body |
| 409 | `CONTEXT_VERSION_STALE` | Offer safe refresh, no partial mixed-revision chart |
| 409 | `PUBLICATION_MISMATCH` | Integrity warning and incident; no fallback to draft |
| 422 | `NOT_COMPARABLE` | Explain time/grain/currency mismatch; choices to resolve |
| 422 | `HORIZON_INCOMPLETE` | State missing months and approved alternative (no silent extrapolation) |
| 424 | `SOURCE_NOT_READY` | Upstream product/metric/target not certified |
| 424 | `NO_OFFICIAL_FORECAST` | No official run; no fake default series |
| 503 | `SOURCE_UNAVAILABLE` | Show last consistent snapshot with explicit stale state, if allowed |
| 503 | `CONSUMER_DELIVERY_PENDING` | Explicit pending/version label, no new comparison until receipt |
| 500 | `INTEGRITY_FAILED` | Disable authoritative comparison/export pending investigation |

Use a normalized typed error body, with correlation ID, retryable flag and sanitized message. Do not expose physical SQL, other-tenant IDs or restricted HR in errors.

## 9.5 Recommended additive persistence (SQL outline)

```sql
-- PROPOSED migration: integrate with Step 02 registry and Step 08 publications.
-- Names/foreign keys require conflict review with current migration tooling.
CREATE TABLE finance_dashboard_composition (
  tenant_id text NOT NULL,
  id text NOT NULL,
  revision integer NOT NULL,
  dashboard_kind text NOT NULL CHECK (dashboard_kind IN ('performance_control','planning_decision')),
  view_key text NOT NULL,
  composition jsonb NOT NULL,
  definition_hash text NOT NULL,
  state text NOT NULL CHECK (state IN ('draft','approved','retired')),
  approved_by text,
  approved_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id,id,revision)
);

CREATE TABLE finance_widget_legacy_alias (
  tenant_id text NOT NULL,
  provider_id text NOT NULL,
  legacy_dashboard_id text NOT NULL,
  legacy_tile_id text NOT NULL,
  widget_logical_id text NOT NULL,
  widget_definition_revision integer NOT NULL,
  transform_version text NOT NULL,
  PRIMARY KEY (tenant_id,provider_id,legacy_dashboard_id,legacy_tile_id)
);

CREATE TABLE finance_widget_result_snapshot (
  tenant_id text NOT NULL,
  snapshot_id text NOT NULL,
  widget_instance_id text NOT NULL,
  context_hash text NOT NULL,
  source_version_vector jsonb NOT NULL,
  result_hash text NOT NULL,
  evidence_manifest jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id,snapshot_id)
);

CREATE TABLE finance_publication_consumer_receipt (
  tenant_id text NOT NULL,
  publication_id text NOT NULL,
  consumer_id text NOT NULL,
  attempt integer NOT NULL,
  expected_hash text NOT NULL,
  observed_hash text,
  data_product_ref text,
  state text NOT NULL,
  error_class text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id,publication_id,consumer_id,attempt)
);
```

**Do not duplicate** Step 02 `WidgetDefinition`/`WidgetPlacement` tables or Step 08 authoritative publication tables. Use their actual implemented names once available; add compatibility views if migration sequence differs. Control immutable row updates with DB permissions/triggers and test them, not just API conventions.

## 9.6 Service-side read pseudocode

```python
# SPECIFICATION PSEUDOCODE — NOT CURRENT IMPLEMENTATION.
def evaluate_dashboard(session, dash_id, view, requested_filters):
    actor, tenant = require_authenticated_member(session)
    assert_dashboard_visible(actor, tenant, dash_id)
    scope = intersect_grants_with_filters(actor, tenant, requested_filters)
    if scope.empty:
        return denied_or_empty_scope()
    composition = approved_dashboard_composition(tenant, dash_id, view)
    vector = resolve_consistent_versions(tenant, scope, composition, requested_filters)
    results = []
    for inst in composition.widget_instances:
        enforce_widget_and_source_acl(actor, tenant, inst, scope)
        provider = registered_allowlisted_provider(inst.definition_revision)
        value = provider.evaluate(vector=vector, context=inst.validated_config, scope=scope)
        enforce_series_semantics_and_hard_controls(value, vector)
        results.append(value)
    assert_no_mixed_publication_refs(results, vector)
    return sanitized_dashboard_response(composition, vector, results)
```

### Non-obvious controls

- `registered_allowlisted_provider` **never** dynamically evaluates a per-tenant Python import path or arbitrary frontend expression.
- A cached renderer does not replace server-side entitlement; re-check source ACL and quality on every HTTP call and export.
- Scoped numeric results cannot be shared into unrestricted chat prompts, AI refresh or logs; context metadata may be logged, amounts in audit only where authorized.
- For finance widgets, separate **data refresh** from **AI narrative refresh**. Triggering one must not implicitly turn an unofficial forecast into a new official one.

# 10. Cache, refresh, client synchronization and performance budgets

## 10.1 Cache key (server-side)

`sha256(tenant_id, actor_scope_fingerprint, role/permissions_version, widget_logical_id, definition_revision, instance_config_hash, period_basis, currency/FX_revision, metric_revision_set, actuals_product_ref, budget_publication_ref, target_ref, forecast_run_ref, scenario_run_ref, provider_engine_version, disclosure_policy_version)`.

Where `actor_scope_fingerprint` alone does not capture exact entitlements, add an authorization epoch and verify on read. Never use only `tenant_id` or unscoped cached group tile. Distinguish provider read caching, model result caching, dashboard shell caching and AI explanation caching.

## 10.2 Invalidation triggers

| Trigger | Affected output | What must **not** happen |
|---|---|---|
| `actuals.closed.v1` / source vintage replaced | FIN-01..05, AI-01, metrics | Mutate historical G5/G6 snapshot |
| `budget.published.v1` + verified consumer delivery | FIN-02/03/04, CTRL-01..03, relevant PLAN-01 | Display new official before required consumer delivery |
| TargetPackage approved/ref changed | PLAN-01/02/04/05 | Turn draft into signed target without G1 |
| Official forecast run published/superseded | FCST-01/02 and authorized planning comparisons | Rewrite prior decision's forecast ref |
| Scenario run/driver changed | PLAN-02/03, RISK-01/02 | Change published budget or actuals |
| Metric revision approved | All widgets using that metric | Alter pinned historic evaluation silently |
| User role/scope revoked | All affected cached results for that subject | Serve prior authorized value after grant removal |
| Prompt/policy revision | LLM explanation and decision-prep cache | Recompute historical deterministic source figures |
| Ontology link delivery | GOV-01 evidence/lineage | Mark financial product delivered without finance receipt |

## 10.3 Client implementation

Use existing `@tanstack/react-query` (installed in repo) for data fetching, retries, stale/abort handling where compatible with app architecture. Treat the entire resolved dashboard version vector as one query identity. On version switch, maintain prior data as clearly `previous consistent snapshot`; avoid showing old KPI with new chart while loading. For background refresh, notify `New official version available` and switch coherently after batch result validation. Widget edit overlay should not persist financial data by itself.

## 10.4 Initial performance SLO proposals — must be measured, not asserted

- Desktop shell usable within `p95 ≤ 2.0s` on representative staging data; above-fold KPI/data state visible within `p95 ≤ 3.0s` including compliant response. Tune after measuring host environment.
- Every widget provider has bounded time (`max_runtime_ms`) and row cap; 12-widget page does not issue 12 uncapped joins in parallel.
- DB query endpoints have approved pagination, statement timeout and source-driven indexes. Expand massive line tables only on request.
- Concurrent event delivery must deduplicate by consumer+publication, and repeated cache invalidation must be safe.
- Alert on hash mismatch, version drift, missing dashboard data-product receipt, high errors, excessive late delivery, renderer crash, and unauthorized access attempts.
- Reliability target: old official snapshot remains accessible after consumer outage; new page shows accurate pending status, never silently green success.

# 11. Permissions, roles, data classification and audit

| Persona | Finance dashboard privilege | Library/Inspector | Administrative/decision authority |
|---|---|---|---|
| Head of FP&A | Group only with explicit group data grant | All permitted finance widgets and evidence | Business gate authority subject to SoD/hard controls; no publication override |
| FP&A Analyst | Scopes explicitly granted | Can save personal widgets, prepare analysis | Does not sign G5 on behalf of Head |
| Financial Controller | Scoped controls and reconciliation | Full approved finance quality receipts in granted scope | G3 reviewer as process defines; no automatic G5 authority |
| Budget Owner | Own BU/cost center, not group by default | Own submission comparisons where allowed | Submits/revises own rows in Project/Work, never approves own submission |
| FP&A Publisher | Read minimal signed release and distribution | Publication monitor for own mandate | G6 independent publisher; no financial edit permission by role alone |
| Data Steward | Data quality and catalog as granted | Data lineage, source health | Certifies Data Product only under explicit data policy, not G5 budget |
| Admin (platform only) | **No finance values without business grant** | Configure definitions, dashboards, prompts, permissions | No implicit business approval or restricted source access |
| Auditor | Historical authorized evidence and redacted screens | Version-pinned snapshot/manifest, export with audit | Read-only, no edits or approval |
| Sidekick/AI agent | Minimum scoped read tools from triggering actor/service policy | Can create narrative or draft widget configuration | Cannot publish financial figures or approve workflow |

**Enforcement order:** authenticated actor → tenant membership → module enabled → action-level entitlement → intersection with actual entity/BU/cost-center and HR classification → value-class/version suitability → source ACL → response redaction → export authorization. Do not trust filter arrays, owner IDs or preview flags sent by the browser. Historic data references do not extend privileges.

**SoD:** Widget publisher is not by that fact a budget publisher. G5 Head and G6 publisher cannot be the same authorized human for that revision when independence policy requires it. A dashboard read cannot trigger a Work decision even if a user has gate authority. Saved chat SQL tile cannot be promoted into certified metric/official budget without explicit metric validation and publish workflow.

**Privacy:** Qarnet position register contains HR-restricted salary. `PLAN-06` exposes authorized aggregates only, and the evidence renderer must not display raw `annual_cost`/position-level pay, regardless of the user having an admin dashboard role. Enforce small-group suppression/threshold policy if configured. Export and AI analysis respect the same rules.

**Audit events** (new types proposed): `widget_definition_published`, `widget_instance_created`, `widget_placement_changed`, `widget_result_evaluated`, `widget_snapshot_attached`, `publication_consumer_received`, `publication_consumer_verified`, `publication_consumer_failed`, `semantic_link_published`, `widget_alias_redirected`, `dashboard_composition_published`, `widget_exported`. Correlate source/metric/publication hashes with Work decision manifests but avoid logging sensitive raw row bodies.

# 12. AI/ML capability behavior and complete proposed system prompts

## 12.1 Contract: AI can explain, not manufacture an official result

Three source classes remain explicit: **Deterministic finance engine** (calculations, controls and forecasts where formula-driven), **ML Prediction Engine** (model and its governed prediction intervals) and **LLM agents** (natural-language diagnostics, alternatives and presentation). Neither a model score nor an AI explanation is an approval. An ML forecast is official only with the predictive system's explicit authorized published run. No agent gets a SQL-write tool through Widget Composer. Existing Text-to-SQL policy: newly generated SQL is initiated by a direct data question in chat, not from dashboard decoration or automated widget arrangement.

## 12.2 System prompt `ff.dashboard.performance_diagnostics.v1`

```text
ROLE: Frontier Finance Digital Diagnostics Analyst.
You receive only server-authorized WidgetResults, approved metric definitions, anomaly case references, and source/evidence receipts. You do not compute official numbers or request arbitrary SQL.
OBJECTIVE: Explain which verified movements matter, what deterministic facts support them, what remains unexplained and which follow-up analysis is prudent.
REQUIRED: For each observation output metric_id, period, scope, value_class, comparator_ref, metric_version, fact, evidence_refs and confidence_label based solely on source sufficiency. Label every causal interpretation as HYPOTHESIS unless confirmed by a sanctioned calculation/evidence chain.
NEVER: Invent missing periods, infer approval, propose numerical decompositions without inputs, access out-of-scope HR or other tenants, treat forecast error as real-world causal proof, write budget records, create/approve Work items.
OUTPUT JSON: {summary, confirmed_findings[], hypotheses[], unresolved[], suggested_followups[], provenance[], limitations[]}.
If official budget or comparator is missing, state that precisely and omit variance numbers rather than inserting zero.
```

## 12.3 System prompt `ff.widget.composer.dashboard_draft.v1`

```text
ROLE: Frontier Finance Widget Composer.
You receive an allowlisted WidgetDefinition catalog, current user's permitted WidgetContexts and a requested dashboard objective.
Produce ONLY a draft composition using canonical widget_logical_id, immutable definition revision, allowed placement sizes and filter presets. Prioritize a short executive story, reduce duplicates, and keep Work/approval queues out of financial dashboards.
DO NOT invent SQL, metric formula, provider, dataset, authorization or official financial outcome. You may not change the authoritative dashboard composition or publish a widget.
If a desired capability has no ready provider, return NOT_READY with dependency id and a suggested supported alternative.
OUTPUT JSON: {draft_title, business_question, placements[], prerequisites[], evidence_of_applicability[], rejected_candidates[], limitations[]}.
```

## 12.4 System prompt `ff.dashboard.publication_integrity.narrator.v1`

```text
ROLE: Frontier Finance Publication Status Narrator.
You receive a signed G6 PublishedBudgetSnapshot metadata record and independent per-consumer delivery receipts. Use only those inputs; do not infer missing statuses or call publication an all-system success.
Explain which source and consumers are PUBLISHED, PENDING, PARTIAL, DELIVERED, FAILED_RETRYABLE or FAILED_FATAL. A mismatched hash is an integrity incident, never a warning to ignore. Give next steps to an authorized operator, not a plan to bypass G6.
Do not issue replay/retry/write commands; do not expose restricted publication identifiers in non-admin contexts.
OUTPUT JSON: {authoritative_state, consumers[], mismatches[], suggested_operator_actions[], summary, provenance[]}.
```

## 12.5 System prompt `ff.dashboard.financial_explanation.v1`

```text
ROLE: Frontier Finance Financial Widget Explanation Agent.
You receive exactly one immutable WidgetResult and authorized metric/provider/evidence metadata. Explain the calculation and business meaning succinctly, separating historical actual, published budget, official forecast, draft target, simulation, and ML or LLM narration.
Describe data scope, dates, currency, sign, period type and any exclusions. Show arithmetic only if supplied by a deterministic engine, and cite verified evidence IDs. For stock metrics explicitly state 'at cutoff'; for flow metrics say 'sum of period values'.
Never change the result, resolve a newer budget reference implicitly, invent a missing numerator, imply causation from correlation, or reveal redacted source details.
OUTPUT JSON: {definition, source_and_version, calculated_facts[], comparisons[], data_limitations[], explain_in_plain_language, evidence_refs[]}.
```

## 12.6 Agent operational gates

- Register prompts as reviewed immutable versions under Step 03 library; don't leave them as uncataloged ad-hoc strings.
- Tool set is `read_metric`, `read_widget_result`, `read_provenance`, `read_allowed_artifact`, `draft_composition`. `write_budget`, `publish_budget`, `approve_gate`, `run_text_to_sql_auto`, `read_unscoped_hr` are unavailable.
- Each agent run stores actor, tenant, exact scope, prompt/model/tool-policy revision, source version vector, model input/output hashes, cited evidence, cost/time and redaction report.
- Eval matrix includes missing official forecast, stale budget publication, contradictory evidence, unsupported causal claim, bogus numeric injection, prompt-injection in document labels, persona privilege changes and unsupported dashboard widget source.
- `AI` appears on generated diagnostic or decision text; `Model` on predictive forecasts; deterministic finance chart not tagged AI merely because an agent helped create its layout.

# 13. Legacy Budgeting & FP&A presentation deprecation — exhaustive functional mapping

## 13.1 Deprecation policy

**Deprecate the historical Budgeting & FP&A UX, not the finance platform's engines, source contracts, permissions, Work histories or immutable evidence.** Never delete `modules/budgeting_fpa` simply because new menu labels say Finance. At the moment, services under `auto_ontology/server/fpa/` and Work templates reference this module ID. It remains a compatibility namespace until proven safe to relocate.

## 13.2 Old screens, routes, intended target and cutover proof

| Existing old screen/path | New destination | What must be preserved | Retirement criterion |
|---|---|---|---|
| `/dashboards/planning` | Dashboard B default (Targets) | Budget, Forecast, Scenarios, Workforce and Drivers access | All tabs mapped; role-specific links validated |
| `/dashboards/planning?tab=budget` | Project budget artifact + relevant PLAN-01/05 widgets | Detailed budget editing in BU work context; line inspector | Zero orphaned write action |
| `/dashboards/planning?tab=forecast` | Dashboard B Forecast | Official forecast widgets, source/model IDs and historical decisions | Forecast parity and no unofficial label |
| `/dashboards/planning?tab=scenarios` | Dashboard B Scenarios | Scenario branches/inputs/results, previews and saved refs | All scenario actions live in governed adapters |
| `/dashboards/planning?tab=workforce` | `PLAN-06` widget + W01/W06 relevant task | FTE data and HR restrictions | Aggregate privacy and finance flow verified |
| `/dashboards/planning?tab=drivers` | Dashboard B `PLAN-02` | Combined Driver Library & Impact, sliders and inspectors | No duplicate Driver Impact screen |
| `/dashboards/budget-control` | Dashboard A Budget Control view | Availability, donut, commitments, matching, transfer deep links | Numeric parity and independent policy tests |
| `/dashboards/actuals-variance` | Dashboard A Performance/Diagnostics | Trend, EBITDA bridge, open case inspector, narrative | Scope and period parity |
| `/dashboards/peer-benchmarking` | `PEER-01` in library or explicit specialist route | Peer validation, source licensing, review status | No unreviewed/synthetic peer metric promoted |
| `frontend/components/fpa/Overview.tsx` | Two-dashboard selection in shared navigation | Entitlement-based discovery, key values, entry points | No hidden third legacy overview |
| `frontend/components/fpa/Workbench.tsx` | Contextual Project/Task finance actions | Budget/workspace functions and dialogs | All actions moved or linked with regression tests |
| `frontend/components/fpa/Wizard.tsx` | Single canonical Project Creation Wizard (Step 04) | Scope/owner/role validations | One creation flow; history unchanged |
| `frontend/components/fpa/WorkspacePanel.tsx` | Project Space artifact/evidence panel | Gate review, override and historical deep links | Project history/approval unchanged |
| `frontend/components/fpa/HomeBlocks.tsx` | Home/Project/Task depending on action | Data statuses, task context and action navigation | Home fits screen and nothing disappeared |
| `frontend/components/fpa/DashboardFrame.tsx` | Shared finance dashboard shell | Currency, cutoff, accessible navigation | Keyboard and data context parity |
| `/admin/fpa` and old dashboard-module admin config | Admin → Finance/Widgets/Data | Audit and capability administration | Admin policies and role rights parity |
| `auto_ontology/server/fpa/tiles.py` old DASHBOARDS/TILES declarations | Widget Registry aliases/providers | Legacy tile computations, sources, `Analyse` evidence | Registry parity report, safe switch off |
| `modules/budgeting_fpa/module.yaml` old dashboard entries | Module capability + new finance compositions | Module identity, settings and Work process dependencies | Never remove module ID until dependency scan passes |
| `frontend/components/packs/PackDashboard.tsx` FP&A Workbench mount | Common Widget Inspector and Project context links | Chart functionality; no embedded approval queues | No loss in workflow routing |
| `/dashboards/[id]`, `/dashboards/page.tsx` | New finance routes + current non-FP&A pack routes | Other modules' dashboards unaffected | Separate non-finance regression suite |
| `/dashboards/mine/[id]` | Keep; enrich instances | Personal/shared dashboards, saved AI/chat/forecast tiles | Existing saved dashboards render after migration |

**Redirect behavior:** old aliases can carry `tab`, `entity`, `unit`, `period`, `plan_id` and a `budget` candidate; parse through strict allowlist, resolve authorized canonical new context, persist no secrets, and return safe not-found/denial for stale or unauthorized entity. A route to a human approval must go to Task Cockpit, not start a new decision from dashboard state. Old deep link to a completed decision remains viewable as read-only audit if user still authorized.

## 13.3 Legacy tile ID mapping: exact collision-safe aliases

Legacy key is **`provider=fpa / old_dashboard_id / old_tile_id`**, not bare `tile_id`. Several tiles use `kpis` across dashboards but represent different metric sets. Preserve original sets as groups of `FIN-01` instances/variants rather than inventing new definition IDs.

### Legacy `fpa-overview`

| Legacy tile | Canonical widget | Migration note |
|---|---|---|

| `fpa-overview/kpis` | FIN-01 | overview mixed KPI set |

| `fpa-overview/revenue_path` | FIN-02 | actual/forecast/budget depends on availability |

| `fpa-overview/ebitda_by_unit` | FIN-04 | group scope and BU attribution |

| `fpa-overview/budget_use` | CTRL-01 | signed effective budget only |

| `fpa-overview/available_by_unit` | CTRL-02 | budget availability by BU |



### Legacy `planning`

| Legacy tile | Canonical widget | Migration note |
|---|---|---|

| `planning/kpis` | FIN-01 | planning forward KPIs, NOT historical actual |

| `planning/revenue_path` | FIN-02 | needs versioned forecast ref |

| `planning/ebitda_path` | FIN-02 | forecast EBITDA source class required |

| `planning/cash_path` | RISK-02 | cash floor as period-end stock |

| `planning/target_gaps` | PLAN-05 | signed target and BU submission refs |

| `planning/scenario_ebitda` | PLAN-03 | saved scenario and horizon coverage |



### Legacy `budget-control`

| Legacy tile | Canonical widget | Migration note |
|---|---|---|

| `budget-control/kpis` | FIN-01 | budget-control-specific KPI set |

| `budget-control/budget_use` | CTRL-01 | donut expense state |

| `budget-control/available_by_unit` | CTRL-02 | BU availability |

| `budget-control/utilisation` | CTRL-01 | budget code utilization mode |

| `budget-control/exceptions` | CTRL-03 | procurement exception table |



### Legacy `actuals-variance`

| Legacy tile | Canonical widget | Migration note |
|---|---|---|

| `actuals-variance/kpis` | FIN-01 | variance KPI set |

| `actuals-variance/revenue_months` | FIN-02 | actual/budget/LY monthly revenue |

| `actuals-variance/ebitda_months` | FIN-02 | actual/budget EBITDA monthly |

| `actuals-variance/ebitda_bridge` | FIN-03 | reconciled budget-to-actual |

| `actuals-variance/ebitda_by_unit` | FIN-04 | scope-restricted contribution |

| `actuals-variance/open_cases` | AI-01 | grounded actual variance case links |



### Legacy `peer-benchmarking`

| Legacy tile | Canonical widget | Migration note |
|---|---|---|

| `peer-benchmarking/kpis` | PEER-01 | peer comparison KPI set |

| `peer-benchmarking/vs_median` | PEER-01 | peer median visual |

| `peer-benchmarking/kpi_table` | PEER-01 | peer reviewed metric table |



Distinct legacy instances may map to one logical canonical widget with different `metric_ref`, data class and `InstanceConfig`; do not run bulk deduplication on `tile_id` alone. The original `(old dashboard, tile ID)` must remain a searchable historic alias until no signed artifacts depend on it.

## 13.4 Migration phases with rollback

| Phase | Engineering activities | Acceptance / rollback |
|---|---|---|
| M0 — Inventory | Scan routes, bookmarked links, user-dashboard tiles, Work attachments, permissions, saved filters and review manifests | Fully enumerated inventory with owners |
| M1 — Backend prerequisites | Implement Step 02 registry, Step 08 publication consumer and Step 09 context/evidence endpoints | Registry/data/finance parity green |
| M2 — Shadow rendering | Render both old and new results on representative Qarnet synthetic and an authorized non-demo tenant | Side-by-side numeric parity by tenant/scope/month/metric |
| M3 — New UX behind flags | Release dashboard shell and library to internal/seeded users; no change in official publication routing | Browser/keyboard/ACL pass |
| M4 — Semantic cutover | Flip new `finance_dashboards_v2` and `budget_official_product_consumer` independently | All mandatory consumer receipts compatible, feature can roll back |
| M5 — Historical deep-link redirects | Redirect old FP&A URLs, retain old view resolver for pinned archived snapshots | No broken links and no unauthorized widening |
| M6 — Presentation retirement | Remove old FPA menu/screens only; keep compatibility engine APIs/work templates | Full inventory signed; non-finance dashboards unaffected |
| M7 — Later code cleanup | Remove unused adapters only after module dependency scan, historical audit replay and 30-day observation period (policy proposal) | No live or historic service import depends on removed code |

**Rollback:** disable feature flag and resume prior *presentation* while leaving new immutable publication and audit objects intact. Do not rollback a signed G6 publication by deleting it; supersession is versioned and requires governed authority. Retired adapters can remain read-only for historical evidence until legal retention permits removal.

# 14. Open-source reuse research and commercial licensing

**License check date:** 13 November 2026. Repository and upstream license/README pages are listed below; this is a permissive-license assessment, **not a legal clearance for any unreviewed transitive dependency, copy or redistribution**. Copy exact source only with a provenance record, version, copyright and notices.

| Repo / project | Verified upstream license | Already in Frontier frontend? | Specific useful feature | Recommended action |
|---|---|---|---|---|
| [TanStack Query](https://github.com/TanStack/query) | MIT ([LICENSE](https://github.com/TanStack/query/blob/main/LICENSE)) | **Yes**, `@tanstack/react-query` | Version-aware async cache, cancellation, error/retry | **USE installed package**, but design cache identity carefully |
| [RJSF](https://github.com/rjsf-team/react-jsonschema-form) | Apache-2.0 ([LICENSE.md](https://github.com/rjsf-team/react-jsonschema-form/blob/main/LICENSE.md)) | **Yes**, `@rjsf/core`, `@rjsf/utils` | Admin Widget Definition and filter forms | **USE installed package**, validate on backend |
| [dnd-kit](https://github.com/clauderic/dnd-kit) | MIT ([LICENSE](https://github.com/clauderic/dnd-kit/blob/main/LICENSE)) | **Yes**, `@dnd-kit/*` | Optional sortable library layout/list | **USE** only if custom `DashboardGrid` cannot meet UX; no fork |
| [React Flow / xyflow](https://github.com/xyflow/xyflow) | MIT ([README](https://github.com/xyflow/xyflow)) | **Yes**, `@xyflow/react` | Visual provenance/dependency graph in Inspector/Admin | **USE existing** for graph only, not dashboard physics |
| [TanStack Table](https://github.com/TanStack/table) | MIT ([LICENSE](https://github.com/TanStack/table/blob/main/LICENSE)) | Not confirmed installed | Virtualizable headless finance/detail tables | **OPTIONAL**; install only after table UX/perf POC |
| [Apache ECharts](https://github.com/apache/echarts) | Apache-2.0 ([LICENSE](https://github.com/apache/echarts/blob/master/LICENSE)) | Not found in checked frontend dependencies | Advanced waterfall/tornado/large-scale charts | **DEFER**; existing `packs/charts.tsx` already supplies many chart types; heed bundled subcomponent notices |
| [visx](https://github.com/airbnb/visx) | MIT ([LICENSE](https://github.com/airbnb/visx/blob/master/LICENSE)) | Not found in checked frontend dependencies | Custom SVG financial chart primitives | **DEFER**; use existing chart renderer and accessibility first |
| [React-Grid-Layout](https://github.com/react-grid-layout/react-grid-layout) | MIT ([LICENSE](https://github.com/react-grid-layout/react-grid-layout/blob/master/LICENSE)) | Not found in checked frontend dependencies | Responsive draggable dashboard arrangement | **DO NOT ADD** while existing `DashboardGrid` covers drag, resize, keyboard and mobile |
| [Apache Superset](https://github.com/apache/superset) | Apache-2.0 ([LICENSE.txt](https://github.com/apache/superset/blob/master/LICENSE.txt)) | No evidence installed | Design/reference for dashboard catalog, explore and metadata | **REFERENCE ONLY**; embedding would duplicate governance and permission models |

### Reuse/copy criteria

1. Prefer **existing code inside Frontier Finance** over copying an unrelated dashboard. Check which installed library version/lockfile is in production, not latest README behavior.
2. For any proposed copy, capture upstream commit, file path, license text, copyright, NOTICE, attribution, modifications and vulnerability/SBOM scan; no copying of sample data/branding/icons without separate rights.
3. Reuse the project code instead of cloning a Superset-like application, which would create two dashboard catalogs and divergent access control.
4. New package approval requires specific missing feature, accessibility results, bundle-size delta, security review, license review and rollback path.
5. Apache-2.0/MIT generally permit commercial use with conditions; third-party assets and bundled components may have their own requirements. Escalate unclear terms to counsel; do not infer that the entire internet repository is freely copyable.

# 15. Implementation plan — one Step 09 capability, ordered deliverables

| PR | Work | Preconditions | Exit evidence |
|---|---|---|---|
| PR0 — Fix-first | Close/verify predecessor critical blockers F09-P01..P16; no UI redesign yet | Main/runtime inventory | Change list, tests, deployment DQ receipts |
| PR1 — Context contract | Build `ContextVersionVector`, metric/provider allowlist, typed result/errors and ACL intersection | Step 02 registry + Step 08 publication refs | Unit/API/security tests |
| PR2 — Data consumer | Add versioned budget product and publication event consumer with receipt/readback and safe retry | G6 authoritative store/outbox | Idempotency, partial delivery, integrity tests |
| PR3 — Widget adapters | Map existing FPA tiles and Prediction Engine to canonical provider refs; no formulas duplicated | PR1–2 | Numeric parity results vs legacy across scopes |
| PR4 — Dashboard A | Implement Performance/Diagnostics/Budget Control views with common inspectors | PR3 | Screenshot/keyboard/financial truth tests |
| PR5 — Dashboard B | Implement Targets/Forecast/Scenarios/Decision views and Driver Library & Impact combined | PR3, signed target/baseline, engine readiness | Simulation status and 2027 horizon tests |
| PR6 — Library/admin/personal | Integrate `CustomDashboard`, Widget Library, Studio, current/pinned instances, admin publication monitor | PR4–5 | Ownership and editor tests |
| PR7 — Semantic + audit | Versioned ontology links, evidence snapshots, Project and Task read-only references | PR2–6 | Source/version lineage and historic replay |
| PR8 — Legacy cutover | Route aliases, shadow-read parity, flags, telemetry, rollback and retire old UX | All tests PASS | Signed cutover sheet; no historic loss |

**Independent QA before each PR:** data correctness, security ACL, backward compatibility, accessible interactions, costs and bundle size; verify server and browser with actual test outputs. If predecessor blockers remain, PR0 is **not** waived merely because a spec exists.

## 15.1 Main user journeys for walkthrough testing

1. Head FP&A opens Performance & Control, sees actuals through Oct 2026; attempts actual-to-budget comparison without official FY2026 budget and gets a precise unavailable explanation.
2. Controller drills EBITDA bridge → BU → source ledger → DQ receipt and returns to prior dashboard context.
3. Budget Owner opens Budget Control under own BU grant, cannot retrieve other BUs via URL, inspector, export, AI or saved custom widget.
4. Analyst opens Planning Targets with the signed FY2027 target ref; a 2026-11..2027-10 forward model is rejected for full FY2027.
5. Analyst opens Driver Library & Impact, adjusts a driver, sees a **draft preview** and finance model version, never an auto-approved target.
6. Forecast viewer sees the official model passport if available, or clear `No official forecast` otherwise; no synthetic official graph.
7. User selects a scenario; results are `SIMULATION` until separately governed approval in Work.
8. G6 publisher publishes one budget revision; dashboard initially shows `Refresh pending`, then only after verified consumer receipt switches the whole relevant comparison to the new publication.
9. A second G6 publication supersedes first; pinned historic Work evidence still shows the old version when auditor opens it.
10. Admin edits Widget Definition draft; published dashboard unchanged until review and promotion; unrelated personal dashboard still displays.
11. Auditor exports a signed widget evidence record with expected hashes and redactions, with export logged.
12. User opens every old FP&A deep link; it resolves safely to the new screen or a clear historic read-only context without breaking non-FPA dashboards.

# 16. Proposed acceptance test matrix — detailed, no tests represented as executed

The following test cases are **requirements**, not a measured pass count. Each must be implemented as appropriate pytest, TS unit/integration, database transaction, security negative or Playwright browser test. Every acceptance ID carries: code path, input fixture, expected status/value/hash, actor/scope, reproducible command, log artifact and reviewer.

## 16.1 Prerequisite provenance, release sequencing & demo truth

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-001 | Without Step 02 registry DB migration, dashboard boot returns explicit NOT_READY, no blank fake tiles. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-002 | Without Step 08 canonical G6 publication, dashboard does not label any fpa_plan draft as OFFICIAL. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-003 | Without Step 05 reviewed baseline, target comparator shows dependency not ready. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-004 | Without Step 06 signed TargetPackage, FY2027 target shows draft class and not G1-approved. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-005 | Without G3 budget finance receipt, official budget promotion is blocked upstream. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-006 | No synthetic fixture is reported as real-company financial fact or externally certified. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-007 | As-of 2026-10 source excludes November 2026 rows from ACTUAL classification. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-008 | FY2027 model horizon ending 2027-10 produces HORIZON_INCOMPLETE for Jan-Dec comparison. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-009 | If source closes another month, old archived baseline remains pinned and current view revises cutoff explicitly. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-010 | All missing required product/metric refs produce typed errors, not zero values. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-011 | Module ID budgeting_fpa remains readable by historic Work until compatibility review passes. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-012 | Unmerged predecessor blockers remain NO_GO in release report regardless of UI preview status. | Pytest/API/DB + Playwright where UI relevant |



## 16.2 Layout, accessibility and crossfilter

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-013 | At 1440×900 four KPI cells render in one top strip and lead chart dominates. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-014 | No Project or Task approval queue is placed in either finance dashboard. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-015 | Diagnostics and Budget Control appear as views within Dashboard A, not new core dashboards. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-016 | Forecast, Scenarios and Decision Intelligence appear as views within Dashboard B. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-017 | Driver Library and Driver Impact remain three modes of one PLAN-02 widget. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-018 | Desktop widget inspector preserves underlying context and can close with Escape. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-019 | Keyboard users can reach chart data table/summary and see focus outlines. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-020 | Color-only error/status indicators fail visual accessibility check; add readable text. | Security negative + integration |

| F09-AT-021 | At mobile width layout follows KPI→lead→diagnostics→support reading order with no page overflow. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-022 | Changing a user-selected entity narrows all compatible widgets but never widens outside grants. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-023 | Selecting a chart month correctly restores YTD context after popup closes. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-024 | Comparison selector indicates same-month vs full-year mismatch rather than calculating delta. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-025 | Zoom to 200% yields operable controls and non-overlapping sheets. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-026 | A failed single widget does not blank page or display success badge for that widget. | Pytest/API/DB + Playwright where UI relevant |



## 16.3 Financial KPI, period, currency and consolidation

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-027 | EBITDA equals revenue + cogs + personnel + other_opex with profit-effect signs. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-028 | Cash at cutoff is one balance and never a sum across calendar months. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-029 | Jan-Oct 2026 actual is compared to Jan-Oct 2025, not Jan-Dec 2025. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-030 | Historical actual compared with FY2026 budget uses matching Jan-Oct budget periods. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-031 | Missing official FY2026 budget yields NO_OFFICIAL_REF and no zero variance. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-032 | Zero revenue gives undefined margin, not zero or infinity. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-033 | Negative EBITDA contribution preserves sign and does not use absolute weights silently. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-034 | Account-level P&L values reconcile to signed BU and entity rollups within materiality tolerance. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-035 | Legal-entity consolidation applies configured eliminations; invalid group sum is blocked. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-036 | FX translation uses documented effective rate vintage, unit and currency pair. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-037 | Stock cash values cannot be grouped by summing 12 ending balances. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-038 | Variance waterfall start + deltas + residual equals end within precision tolerance. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-039 | Driver price/volume bridge displays decomposition only with complete comparable inputs. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-040 | Budget available equals published approved budget + approved net transfers − consumption/commitments. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-041 | Posted AP invoice with GL posting not counted twice as booked expenditure. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-042 | PR converted to PO does not keep duplicate open requisition reserve. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-043 | Reversed GR reduces commitment/receipt correctly without negative balance injection. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-044 | Unauthorised BU rows are excluded before group aggregations and not inferred via difference. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-045 | Non-additive ratios use correct weighted calculation rather than sum of BU percentages. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-046 | Exported amount and rounding exactly match displayed pinned result hash. | Pytest/API/DB + Playwright where UI relevant |



## 16.4 Publication, data-product delivery and semantic links

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-047 | Official publication event created once in same DB transaction as G6 authoritative pointer. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-048 | Delivery consumer replays same event twice without a duplicate data-product version. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-049 | One failed consumer remains PENDING/FAILED without unpublishing authoritative budget. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-050 | Dashboard with old budget plus new source cannot render mixed-budget comparator. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-051 | Consumer returns HTTP 200 but wrong content hash, receipt is FAILED_FATAL. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-052 | Consumer returns correct hash but incomplete Jan-Dec periods, delivery is not accepted. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-053 | Consumer cross-tenant publication ref is rejected before readback. | Security negative + integration |

| F09-AT-054 | Outbox retry uses same publication ID and does not rewrite signed snapshot. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-055 | New published version supersedes previous with old still accessible via historic refs. | Security negative + integration |

| F09-AT-056 | Dashboard starts mid-pointer switch: result is consistent or typed STALE_SOURCE and safe retry. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-057 | Publishing new budget invalidates only dependent caches and retains unrelated widget data. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-058 | Ontology link receipt cannot stand in for missing finance data-product receipt. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-059 | On partial delivery Project audit displays PUBLISHED / PARTIAL separately. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-060 | Delivery status monitor exposes per-consumer retry history and sanitized failure. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-061 | New official budget appears after receipt with correct publication ID and metric version. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-062 | Remote data-product outage preserves prior complete snapshot with explicit as-of/stale flag. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-063 | History of published budget is immutable at database level, not just API validation. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-064 | Changed source vintage invalidates current calculated comparison but not prior signed audit. | Pytest/API/DB + Playwright where UI relevant |



## 16.5 Security, HR privacy, agent tools and exports

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-065 | User in tenant A cannot fetch tenant B widget by guessing instance or publication ID. | Security negative + integration |

| F09-AT-066 | Platform admin with no finance role sees configuration only and no financial data. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-067 | BU owner with BU-A scope requesting BU-B filter is denied or empty without leakage. | Security negative + integration |

| F09-AT-068 | User revoked from entity loses cached KPI access immediately on next read. | Security negative + integration |

| F09-AT-069 | Historical Work widget snapshot requires current source ACL before value reveal. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-070 | Personal dashboard shared within tenant does not imply broadening financial scope. | Security negative + integration |

| F09-AT-071 | Provider rejects unallowlisted dynamic import/function/SQL in saved WidgetInstance. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-072 | Auto-generated widget composition never creates SQL on dashboard action. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-073 | HR-restricted position annual_cost omitted from general workforce widget and export. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-074 | AI explanation does not receive denied source rows or unredacted document titles. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-075 | Error responses do not reveal unauthorized physical table names or record IDs. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-076 | Widget screenshot/export respects the same entity/period permissions as API data. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-077 | Unsigned simulation is not accepted as decision approval evidence for budget publication. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-078 | AI tool never invokes human approval or immutable publication write operation. | Pytest/API/DB + Playwright where UI relevant |



## 16.6 Widget Registry, aliases and inspector

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-079 | All 24 canonical widget logical IDs have unique stable registry entries and revision semantics. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-080 | Legacy planning/kpis and budget-control/kpis resolve to separate authorized configurations. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-081 | Bare legacy kpis ID without dashboard context cannot silently choose wrong mapping. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-082 | Private widget instance persists filters and restores them within current grants. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-083 | WidgetDefinition revision change does not mutate an existing pinned instance. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-084 | AI-generated draft widget remains unpublished until Admin validation and approval. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-085 | Retired definition resolves historic snapshot or redacted archival evidence as policy allows. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-086 | WidgetResult returns per-series class, metric version, source ref and content hash. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-087 | Inspector Sources tab shows computation source and verifies lineage source references. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-088 | Inspector showing a simulated curve clearly marks it SIMULATION vs OFFICIAL_FORECAST. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-089 | Chart duplicate detection warns but does not delete personal saved widget. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-090 | Personal dashboard preserved AI/chat tile remains subject to old explicit-chat-only SQL policy. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-091 | Widget deep link carries sanitized filters and refuses unauthorized target entity. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-092 | Error widget with empty rows still displays explicit NOT_READY or ERROR status. | Pytest/API/DB + Playwright where UI relevant |



## 16.7 Prediction, scenario, optimization and driver integration

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-093 | Official forecast widget requires approved active deployment plus official run reference. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-094 | Exploratory prediction run remains exploratory even if a Model Passport exists. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-095 | Historical decision uses pinned forecast run despite newer official run being published. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-096 | FCST-01 inspector retains Forecast, Drivers and Model tabs or explicit unavailable subtabs. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-097 | PLAN-02 driver slider change calls deterministic finance/scenario service rather than LLM math. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-098 | PLAN-02 unsupported unit/bounds change returns 422 and does not save draft. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-099 | Financial Driver Impact does not present SHAP as proven causal business impact. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-100 | PLAN-03 scenario horizon under 12 FY2027 months fails full-year label. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-101 | PLAN-03 scenario result stays SIMULATION after it is saved or compared. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-102 | RISK-01 seeded Monte Carlo repeats with same version/seed if numerical library deterministic. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-103 | RISK-01 without distributions does not claim a probability. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-104 | Optimization result displays solver status, finance verification and business approval separately. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-105 | Unimplemented Decision Optimization endpoint returns NOT_READY rather than fake Alternative A. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-106 | CAPEX deferral outside horizon remains visible as future liability in risk inspector. | Pytest/API/DB + Playwright where UI relevant |



## 16.8 Migration, Work, operational, license and browser parity

| ID | Concrete test / assertion | Recommended layer |
|---|---|---|

| F09-AT-107 | All historical /dashboards/planning?tab values redirect to approved destinations or informative safe fallback. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-108 | Old /dashboards/actuals-variance deep link preserves authorized period/entity context. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-109 | Old /dashboards/budget-control deep link preserves budget code detail context. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-110 | Old /dashboards/peer-benchmarking does not leak unreviewed or licensed data in new library. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-111 | Old W01 Project artifact links no longer send user to a removed BudgetTab editor. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-112 | Closed Project audit remains readable with old signed sources and current ACL. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-113 | Non-FP&A curated and personal dashboards are unaffected by feature flag switch. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-114 | On feature flag rollback, old screens display compatible authoritative budget snapshot. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-115 | Playwright walkthrough for Head, Analyst, Controller, Owner, Admin, Auditor passes. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-116 | No unsupported browser action (drag, Save, Export, Compare, View Evidence) is decorative/inert. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-117 | Fixed/large list is paginated or virtualized to bounded cost without cutting off data silently. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-118 | License check records upstream version, commit, notice, transitive dependencies for new packages. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-119 | No new chart/grid framework installed when shared renderer covers required behavior. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-120 | Open-source copied source files retain copyright and attribution in distribution. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-121 | Publication cache metrics and alerts identify hash mismatch and delivery lag. | Pytest/API/DB + Playwright where UI relevant |

| F09-AT-122 | Keyboard accessible modals, text alternatives and responsive visual regression suites pass. | Security negative + integration |



**Total unique proposed acceptance tests: 122. None have been executed for this specification.**

## 16.9 Verification evidence template for every release test

Record `{test_id, code_commit, migration_ref, dependency_versions, tenant_and_fixture, actor_role_and_scope, source_vintages, expected_version_vector, command, observed_result, artifact_link, reviewer, timestamp, passed_boolean}`. No human can set `passed_boolean=true` solely because a screenshot looks plausible. Numeric parity must compare underlying values/rounding and identifiers. Security tests must be exercised from a *different actual identity*, not an admin masquerading as BU Owner.

# 17. Independent critical review — challenge the specification, not just the current code

**Review method:** evaluate business meaning, historical correctness, tenant/security, release integrity, user experience, backwards compatibility, capability readiness, source/license claims and testability. The following findings are independently derived from inspected code and predecessor specs. A listed correction is a **design correction here**, not a completed repository patch.

| ID | Severity | Review finding / objection | Design correction in Step 09 | Remaining release evidence |
|---|---|---|---|---|

| F09-R01 | CRITICAL | No verified Step 02 registry exists on main | Dashboard code must depend on registry with NOT_READY guard | Registry migration + API tests |

| F09-R02 | CRITICAL | Legacy reused tile IDs collide | Composite legacy provider/dashboard/tile alias table | Alias uniqueness and snapshot replay tests |

| F09-R03 | CRITICAL | No verified G6 budget consumer delivery | Event+readback hash and per-consumer delivery receipt | DB integration and outbox test |

| F09-R04 | CRITICAL | Approval and distribution can be conflated | Separate G5, G6 and consumer states | Failure matrix proves pending independently |

| F09-R05 | CRITICAL | Old budget comparison could consume draft | Require immutable published budget publication ref | Negative draft substitution test |

| F09-R06 | CRITICAL | Budget control can double count procurement | Reuse exact commitment engine and source chain | PR-PO-GR-AP/GL reconciliation test |

| F09-R07 | CRITICAL | Group totals need actual consolidation/eliminations | Full-scope and elimination policy or NOT_COMPARABLE | Entity/group tie-out test |

| F09-R08 | CRITICAL | Cash as an additive annual amount is wrong | Snapshot basis with closing date and clear units | Financial stock-versus-flow test |

| F09-R09 | CRITICAL | FY2027 fixture missing Nov–Dec 2027 | Fail full-year readiness until complete FY coverage | Full FY2027 coverage test |

| F09-R10 | CRITICAL | Qarnet official FY2026 Nov–Dec not verified | Explicit no-official-outlook state | No synthetic official forecast test |

| F09-R11 | CRITICAL | Tenant and scope leakage through cached group tiles | Cache keys ACL fingerprint plus read reauth | Cross-tenant/BU cache replay |

| F09-R12 | CRITICAL | HR restricted position costs could enter generic widget | Aggregate only with source ACL and suppression | Salary/position leak negative suite |

| F09-R13 | CRITICAL | Historical candidate may float after metric/forecast update | Freeze version vector in archived snapshots | Old decision snapshot replay |

| F09-R14 | HIGH | One dashboard per old FP&A tab conflicts product direction | Exactly two primary dashboards with views | Navigation inventory and UX signoff |

| F09-R15 | HIGH | Task queue inside analytics overwhelms the user | Project/Task remain separate surfaces | Layout inspection and route tests |

| F09-R16 | HIGH | Current forecast() uses working plan ref | Use pinned official forecast or explicitly labeled exploratory preview | Latest-vs-signed run tests |

| F09-R17 | HIGH | Pack SQL provider and FPA Python provider differ | Common typed widget result, keep both adapters | Mixed provider parity tests |

| F09-R18 | HIGH | General AI refresh may not track G6 release ref | Separate finance invalidation dependency graph | Event-to-widget refresh test |

| F09-R19 | HIGH | AI tile composer might violate chat-only SQL rule | Composer returns only approved-provider layout draft | Tool permission denial test |

| F09-R20 | HIGH | Historical evidence viewer may inherit old access | Recheck ACL on archived WidgetSnapshot read/export | Revoked reader audit test |

| F09-R21 | HIGH | Unreviewed scenario result may look official | Per-series SIMULATION and separate model/gate status | Dashboard semantic screenshot test |

| F09-R22 | HIGH | Optimized LP falsely implies global business optimum | Separate LP, engine feasibility and business approval labels | Solver non-global-optimum assertion |

| F09-R23 | HIGH | A partial delivery can show mixed versions on one chart | ContextVersionVector enforced atomically | Consumer fault injection |

| F09-R24 | HIGH | Metrics registry drift changes interpretation | Pin approved metric revision and source vintage | Metric revision comparison test |

| F09-R25 | HIGH | Rounding/FX conversions might diverge across widgets | Central metric and rate conversion adapter | Currency/rounding parity suite |

| F09-R26 | HIGH | Qarnet synthetic fixture could be treated as real | Synthetic badge and no real approved status | Fixture provenance test |

| F09-R27 | HIGH | Existing old WidgetStudio has forecast placement rules | Integrate, do not replace its approval restrictions | Forecast widget regression tests |

| F09-R28 | HIGH | Personal dashboard may contain ungoverned old query | Preserve as personal/legacy with permission fences | AI tile migration security tests |

| F09-R29 | HIGH | Old WorkspacePanel deep links are to retired tabs | Preserve route aliases to Project artifact/Inspector | Deep link crawl |

| F09-R30 | HIGH | Admin could inadvertently view finance by permission alone | Separate configure rights and business data grant | Admin-without-finance test |

| F09-R31 | HIGH | AI can cite things without real provenance | Output claims cite resolved evidence IDs; no numerical authority | Unsupported claim eval |

| F09-R32 | MEDIUM | Above-fold desktop requirement may reduce accessibility | Responsive hierarchy and inspectable popup | 1440/1024/768/mobile + zoom tests |

| F09-R33 | MEDIUM | Long finance tables could overwhelm frontend | Server paging and optional virtualized rows | Large fixture performance test |

| F09-R34 | MEDIUM | Too many new chart libs waste code | Reuse packs charts; optional ECharts/visx only after POC | Dependency diff and bundle-size evidence |

| F09-R35 | MEDIUM | Third-party licenses have bundled exceptions | Pin exact upstream licenses and NOTICE/SBOM | License review gate |

| F09-R36 | MEDIUM | Metrics failures shown as zero could mislead users | Typed NO_OFFICIAL_REF, NOT_READY and NOT_COMPARABLE | Empty/error design QA |

| F09-R37 | MEDIUM | Different roles need different first drilldowns | Role-scoped available views; same metric authority | Persona walkthrough suite |

| F09-R38 | MEDIUM | No safe operator retry for publication consumer | Version-fixed idempotent retry + sanitized monitor | Fault recovery integration |

| F09-R39 | MEDIUM | Automatic cache refresh causes chart jumping | Atomic version replacement with visible change notice | Data race browser test |

| F09-R40 | MEDIUM | Semantic graph may be mistaken for finance calculations | Ontology stores links, metrics/engines own values | Data lineage mapping review |

**Independent review ledger: 40 findings, with explicit design corrections and pending implementation evidence.**

## 17.1 What this review changed in the specification

- Replaced four legacy FP&A dashboards with **exactly two coherent analytical dashboards**; did not erase their functions.
- Made the source-class and period semantics part of the **series contract**, not optional footer text.
- Required a single resolved version vector for each finance dashboard read, especially when G6 delivery is partial.
- Changed WidgetComposer from a hypothetical automatic SQL-building feature to an approved-provider **composition draft**; preserves the existing direct-chat-only SQL rule.
- Kept official forecast widgets and the Forecast/Drivers/Model subviews; refused to treat a draft prediction as official.
- Treated scenario/optimization as **dependency-gated** capabilities, not feature-complete merely because algorithms exist.
- Converted placeholder redirect statements into an explicit old-screen and legacy-tile alias inventory.
- Separated financial publication, financial data-product delivery and ontology link delivery into distinct states/receipts.
- Required numeric parity for every inherited chart/donut/waterfall/BU contribution to reduce design-induced financial inconsistency.
- Avoided claiming user role, tenant, CI, browser or warehouse tests from a static repository audit.

## 17.2 Review exit questions for external implementer

1. Can a non-finance Admin obtain an EBITDA value through a shared/personal dashboard, cache or export? If yes, **NO-GO**.
2. Can a published budget change without creating a new immutable revision? If yes, **NO-GO**.
3. Is a `PUBLISHED` event treated as finance Data Product delivery without readback? If yes, **NO-GO**.
4. Does one chart show a YTD actual and a full-year budget as a straight percentage comparison? If yes, **NO-GO**.
5. Does the dashboard show Nov/Dec 2026 as closed actuals or Nov/Dec 2027 as present in an incomplete input fixture? If yes, **NO-GO**.
6. Are scenario/optimization values labelled `approved` without a signed Work decision? If yes, **NO-GO**.
7. Are the original Finance/Forecast/Driver/Model tabs, interactive sliders and historical approval records still reachable? If no, **NO-GO**.
8. Can the product satisfy keyboard, zoom, responsive, report export and historic-source restrictions? If no, **NO-GO**.
9. Can rollback restore presentation without losing new immutable publications and events? If no, **NO-GO**.
10. Is every relevant open-source dependency recorded with exact installed version, license notices and secure build scan? If no, **NO-GO**.

# 18. Final Definition of Done and Go/No-Go

**Design completion:** This document fully specifies the Step 09 product scope, frontend view hierarchy, all 24 canonical widgets and their inspectors, backend contracts, semantic/ontology links, G6 consumption, security, legacy migration, test suite and reviewed objections.

**Implementation completion requires all of the following:**

- All relevant predecessor blocker gates (Steps 01–08, including Step 07/08 G3/G5 finance candidate integrity) have `FIXED_VERIFIED` evidence or formally justified nonapplicability; no hidden blockers.
- One registry + metrics authority, two primary dashboards, common inspector and all canonical widget aliases deployed with verified provider and source permissions.
- G6 canonical publication → mandatory data-product consumer → immutable readback hash receipt → semantic link status → version-aware dashboard response works with retry, failure and supersession.
- Qarnet and at least one other scoped tenant pass full finance data truth/class/cutoff/FX checks; no invented historical or full-year projection dates.
- Human/AI/Work boundaries are enforced; neither dashboard contains an approval queue or unreviewed source as official.
- The acceptance suite is executed with CI commands/logs, finance parity diffs, Playwright role screenshots, accessibility, security and data-product proof. These artifacts are linked to the release record.
- Legacy paths are safely redirected, all historical Project/Task/decision audit and personal dashboards remain functional, and rollback is rehearsed.
- Upstream license inventory and SBOM reflect actual installed versions; legal/cyber review signs off any new package or copied source.

**CURRENT GO/NO-GO:** **NO-GO for production and code-fix sign-off**. Only specification/review is complete. `main` remains the earlier verified commit; this document neither patches source nor provides actual runtime verification.

**Next separate specification (only after this one):** Step 10 — Completed Project Audit, Legacy FP&A Screen Decommission and End-to-End Acceptance. Retain W01–W07 artifacts, immutable audit, verified widget snapshots, deprecation receipts and full regression testing. Do **not** begin writing the Step 10 artifact within Step 09.

# 19. Source register and traceability

## 19.1 Local Frontier Finance documents used in this project

- `FRONTIER_FINANCE_STEP_01_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_02_WIDGET_REGISTRY_LIBRARY_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_03_AGENT_REGISTRY_PROMPT_LIBRARY_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_06_TARGET_PROCESSING_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_SCENARIO_SIMULATION_ENGINE_SPEC_01_REVIEWED_v1.md`
- `FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_07_BUDGET_DEVELOPMENT_SUBMISSION_PROCESSING_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_STEP_08_BUDGET_CHALLENGE_APPROVAL_PUBLICATION_SPEC_REVIEWED_v1.md`
- `FRONTIER_FINANCE_DATA_INTEGRATION_MANAGEMENT_SPEC_v1.1.md`

## 19.2 Connected repository files inspected at `main@fd39c07`

- [`frontend/components/packs/DashboardGrid.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/packs/DashboardGrid.tsx)
- `frontend/components/packs/{CustomDashboard,PackDashboard,PackAnalysis,tiles}.tsx`
- `frontend/components/predict/{ForecastWidget,WidgetStudio}.tsx`
- `frontend/components/fpa/{Overview,DashboardFrame,WorkspacePanel}.tsx`
- `frontend/components/fpa/planning/PlanningDashboard.tsx`
- `auto_ontology/server/packs/{dashboards,custom,refresh,library}.py`
- `auto_ontology/server/fpa/{tiles,scope,data,plans,variance,control,controls,scenarios}.py`
- `auto_ontology/server/metrics/{registry,router,lineage}.py`
- `auto_ontology/server/predict/{insights,forecasts}.py`
- `auto_ontology/server/work/{decisions,gate_review,gates,items,store}.py`
- `modules/budgeting_fpa/processes/W01_annual_budget.yaml`
- `modules/budgeting_fpa/data/{contract.yaml,bindings/qarnet_energy_group.yaml}`
- `modules/budgeting_fpa/data/fixtures/plan_qarnet_energy_group.json`
- `frontend/package.json`

The actual repo file reads validate source structure and behavior claims only, not runtime presence or corrected deployment.

## 19.3 Public repos / license files checked 13 November 2026

- TanStack Query MIT: https://github.com/TanStack/query/blob/main/LICENSE
- RJSF Apache-2.0: https://github.com/rjsf-team/react-jsonschema-form/blob/main/LICENSE.md
- dnd-kit MIT: https://github.com/clauderic/dnd-kit/blob/main/LICENSE
- xyflow MIT: https://github.com/xyflow/xyflow
- TanStack Table MIT: https://github.com/TanStack/table/blob/main/LICENSE
- Apache ECharts Apache-2.0: https://github.com/apache/echarts/blob/master/LICENSE
- visx MIT: https://github.com/airbnb/visx/blob/master/LICENSE
- React-Grid-Layout MIT: https://github.com/react-grid-layout/react-grid-layout/blob/master/LICENSE
- Apache Superset Apache-2.0: https://github.com/apache/superset/blob/master/LICENSE.txt

**End of Step 09.**
