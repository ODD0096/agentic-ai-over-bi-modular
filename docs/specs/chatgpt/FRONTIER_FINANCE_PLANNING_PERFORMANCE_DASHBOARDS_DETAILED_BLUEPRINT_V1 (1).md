# Frontier Finance — Planning & Performance
## Complete dashboard, interaction, AI and motion design blueprint

**Edition:** V1 · 2 November 2026 · **Language:** Dutch specifications with English UI labels and canonical business-object names  
**Scope:** Domain `01` only; existing submodules `01.01`–`01.06`; **31 customer-facing screen concepts** = 1 executive cockpit + 30 submodule-specific dashboards.  
**Authoring target:** Claude / Frontier Finance design and engineering. This is a customer-facing website/design blueprint, **not** a claim that the dashboards, calculations or backend interactions are deployed.  
**Source hierarchy:** V48 website and V41 module handoffs (user-provided artifacts) > original product requirements / process logic > documented platform architecture > external EPM and UI research > explicitly labelled design proposals. Conflicts must be tracked, not silently rewritten.

> **Status legend.** `[SOURCE]` is a faithful source catalogue item. `[DESIGN]` is a recommended screen/widget/UX interaction. `[PROPOSED]` is a service, calculation, command, database, model, integration or workflow not proved live. `[CONTROL]` is a non-negotiable finance or security invariant. `[REFERENCE]` is external product/design guidance, not proof of Frontier support.

### Product outcome

A CFO should discover a material performance question in one glance; an FP&A owner must be able to trace a number to its source, compare options, prepare a review, and see an accurate status. The dashboard product is **not a generic BI portal**: it represents the chain `accepted actual → driver/plan → outlook → evidence → options → human decision → controlled handover → measured outcome`.

### Scope and fidelity warning

The original V40 catalogue identifies **28 capabilities**, but supplies only **14 fully written source feature rows** across these six submodules (8 Budgeting, 1 Forecasting, 1 Performance, 1 Scenarios, 1 Workforce, 2 Projects/CapEx). All are reproduced under their originating module below. The additional page details and features required to make complete dashboards are marked `[DESIGN]`. A capability label is **not** proof of a separate implemented feature. The 24 shared reference-process families are not a substitute for submodule-specific process flows. V48 introduced richer illustrative process variants, still requiring specialist validation.

**Non-goals:** No live financial transaction, no fake SAP/Oracle/Workday/Anaplan integration, no silent model retraining, no fictitious AI confidence or guaranteed ROI, no default permission to approve spending, hire staff or post journals. The web explainer may use *clearly-labelled synthetic demonstration data*.


## Quick scope audit

| Submodule | Name | Named capabilities [SOURCE] | Detailed feature rows [SOURCE] | Detailed screen specs [DESIGN] | Shared process steps (V41 source) |
|---|---|---:|---:|---:|---:|
| 01.01 | Budgeting | 7 | 8 | 5 | 5 |
| 01.02 | Forecasting | 5 | 1 | 5 | 5 |
| 01.03 | Performance Analysis | 4 | 1 | 5 | 5 |
| 01.04 | Scenarios & Strategy | 4 | 1 | 5 | 5 |
| 01.05 | Workforce Planning | 4 | 1 | 5 | 5 |
| 01.06 | Project & CapEx Planning | 4 | 2 | 5 | 5 |
| **TOTAL** | **Planning & Performance** | **28** | **14** | **30** | **30 source-linked step references** |

**Navigation:** [Shared UX & motion](#a-shared-product-experience-and-information-architecture) · [Executive Cockpit](#b-executive-cockpit--shared-landing-dashboard-d01-exec) · [01.01 Budgeting](#0101--budgeting) · [01.02 Forecasting](#0102--forecasting) · [01.03 Performance](#0103--performance-analysis) · [01.04 Scenarios](#0104--scenarios--strategy) · [01.05 Workforce](#0105--workforce-planning) · [01.06 CapEx](#0106--project--capex-planning) · [Review/QA](#e-implementation-instructions-for-claude-and-review-gates).

---

# A. Shared product experience and information architecture

## A1. Global site / application navigation

- **Primary:** Frontier Finance > Planning & Performance > Executive Cockpit / Budgeting / Forecasting / Performance Analysis / Scenarios & Strategy / Workforce Planning / Project & CapEx Planning.
- **Secondary per submodule:** 5 screen tabs, one direct link to `Capability features`, `Detailed Process BPMN/L1/L2/L3`, `User & Technical Requirements` and `Architecture Reference` from the existing four-page explainer.
- **Persistent context ribbon:** Entity hierarchy, BU, fiscal year/period, local/reporting currency + units, Actual/Budget/Forecast/Scenario, source cutoff, version ID/status and source freshness. Provide `Change context` popover; never silently carry a filter from a noncomparable time basis.
- **Shared actions:** `Explain this`, `View lineage`, `Compare versions`, `Create review case`, `Open workflow`, `Export cited pack`. All are concept/prototype actions until associated backend validated; in explainer mode open descriptions/previews instead of falsely claiming to execute.
- **Context retention:** Navigation between 01.03 → 01.02 → 01.04 keeps `entity_id`, periods, financial metric and evidence references; creates a new scenario draft rather than modifying approved actuals.
- **Role-aware:** CFO sees summaries/approvals; FP&A sees plans, variance and reviews; budget owner sees assigned drafts; HR/payroll roles view compensation according to scope; model owner accesses evaluation/release metadata.

## A2. Page shell / preferred 12-column composition

```text
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Breadcrumb  /  screen name  /  last validated source time      [Version] [Source] [Actions]    │
├────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Context ribbon  Entity ▾  Period ▾  Currency ▾  Scenario ▾  Version ▾  Data health ▾          │
├────────────────────────────────────────────────────────────────────────────────────────────────┤
│ KPI 1 (3 cols)              KPI 2 (3)             KPI 3 (3)           KPI 4 (3)               │
├──────────────────────────────────────────────────────────────┬─────────────────────────────────┤
│ HERO financial explanation (8 columns; ~320px)              │ Decision / exceptions rail (4)  │
│ Chart + annotations + source markers + crosshair             │ Due decisions, impact, owner     │
├───────────────────────────┬──────────────────────────────────┴─────────────────────────────────┤
│ Supporting chart (6)      │ Supporting analysis / drivers (6)                                  │
├───────────────────────────┴────────────────────────────────────────────────────────────────────┤
│ Evidence-linked analytical grid / activity / workflow or approved plan (12)                   │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
                         Click KPI / bar / node / row
                                  ↓
                 Context drawer (desktop) / bottom sheet (mobile)
                 Focused modal only for irreversible/decision action
```

**Archetypes:** `Board` = KPI+hero+decisions; `Analytical Board` = investigation+comparisons; `Worksheet` = governed editable versions and linked formulas; `Workflow Board` = cases/owners/dates; `Decision Board` = comparisons/gates/evidence; `Monitoring Board` = trend+threshold+action. These vary visibly in shape, rather than every dashboard repeating four cards plus a line chart.

## A3. Shared canonical widget library

| ID | UI component | Minimum information contract | Visual behavior |
|---|---|---|---|
| `KPI` | KPI tile | `metric_id`, label, value or missing, unit, period, source timestamp, baseline, delta, comparison sign policy, state | Responsive numeral; small trend arrow; click → lineage |
| `CHART_TIME` | Time series / fan chart | points, timestamp, vintages, cutoff, confidence interval method, grouped dimensions | Crosshair sync; cutoff marker cannot disappear |
| `CHART_BRIDGE` | Reconciling waterfall | base, individual components, end, residual, sign rules, source links | Drill expands segment but totals anchored |
| `HEATMAP` | Entity × period/driver matrix | row/col IDs, value, threshold, missing-state mask | Highlight rows, legend, accessible text alternative |
| `SCATTER` | Options / peer plot | exact X/Y metric, units, domains, cohort, circle size scale, excluded values | Stable scale, keyboard point list |
| `GRID` | Detailed worksheet | grain, row IDs, formulas, editable permission, locking/version status | Virtualized rows; edited cell diff + provenance |
| `DECISION_RAIL` | Review queue | case ID, severity, owner, due, policy gate, evidence state | Soft emphasis; no fake priority if data absent |
| `FLOW` | BPMN / capability / technical graph | node/edge IDs, type badge, from/to, edge label, status, ownership, optional path | Orthogonal edges with arrows and labels; expand via shared IDs |
| `EVIDENCE` | Evidence/doc preview | document ID, page, excerpt or field, accessible scope, claim/extraction confidence where meaningful | Highlight the cited passage; no fabricated quotes |
| `AI_PROPOSAL` | Assistant explanation | question, retrieved sources, tool outputs, inference vs facts, limitations, proposed next steps, reviewer | Progressive reveal after evidence; never change values automatically |
| `STATUS` | Controlled state | proposed/reviewed/approved/publish pending/published acknowledged/failed unknown | Color + text + version + confirmation timestamp |
| `MATRIX` | Role/permission/SoD view | actor ID, role, action, entity scope, reviewer chain, denied reason | Permission details only when accessible |

**Finance display invariants.** Always show currency, scale, entity, period, as-of and status. Zero ≠ missing. Budget ≠ actual ≠ forecast ≠ scenario. Ratios must be recomputed from components for aggregation, not naïvely averaged. Published numbers derive from frozen source/model/config snapshot. Source actuals reconcile to accepted totals before credible analytic claims.

## A4. Right drawer, modal, popover and mobile bottom-sheet strategy

### The distinction (avoid modal overload)

| Pattern | Trigger | Behavior | Do not use for |
|---|---|---|---|
| **Popover** | Light filter, metric definition, symbol legend, row action, “why this alert?” | Anchor to clicked element, 240–360px wide, dismiss on outside/Escape; no long forms | Full financial reconciliation or approval |
| **Context Drawer** | KPI/chart/bar/transaction/source drill | Desktop right side 420–560px; keeps main chart visible; tabs `Summary · Drivers · Evidence · Versions · Controls`; URL-deep-linkable | Forcing commitment without a confirmation step |
| **Modal (decision)** | Approve, submit, publish request, model promotion, external handover | Focus trap, explicit title and target version, source/authority checks, Cancel + bounded action; responsive 720–920px max | A routine tooltip or always-on explanation |
| **Full-screen Viewer** | BPMN, EventCatalog-style L1/L2/L3, multi-project dependency, data lineage | Zoom, Fit, pan, search, legend, node inspector, keyboard access, source/status labels | Default rendering of every service at 40% zoom |
| **Mobile bottom sheet** | Item inspection on ≤767px, focus on one selected unit | Peek 30% → 70% → full; drag handle only if accessible alternative provided | Irreversible approval without complete review |

### Global drawer anatomy

1. **Header:** canonical title, object ID, implementation status, owner, as-of/source.
2. **Facts vs inference split:** source facts and deterministic calculations top; AI-generated interpretation in separately marked panel below.
3. **Data tabs:** `Overview`, `Formula/Method`, `Evidence`, `History`, `Controls`. Every material number links to a frozen source row or derivation.
4. **Actions:** `Open review case`, `Compare`, `Export evidence`, scoped actions based on authority; disabled states explain why.
5. **Footer:** `Source status · Version · Last sync · Audit reference` and `Close`.
6. **State:** drawer selection is URL-restorable; opening it does not reset current filters or chart scale. If the source version changes, show `Stale—refresh comparison` and preserve the old inspection snapshot.

### Popover best practice

- Trigger can be pointer **and keyboard**; charts have click/keyboard alternatives to hover-only features.
- Anchor to cell/bar; smart placement avoids viewport clipping; portal boundaries handled.
- A number tooltip shows exact value, currency, period, actual/budget/forecast and confidence where relevant.
- Custom graph edge tooltip shows `FROM`, `RELATION`, `TO`, exact `command/event/data contract`, `Existing / Proposed / Requires validation`, and source/code reference where available.
- User can copy canonical ID, see linked capabilities and open the full source inspector.

## A5. Shared overlay catalogue — full interaction specifications

**`OV01 · Source & Lineage Inspector`** — invoked from every material KPI/chart. Inputs: `object_id`, source refs, account mapping, source event timestamp, period, currency, version, calculation lineage. Tabs: source row, formula, currency/consolidation, cited document, audit. Actions: copy permalink, open parent/child object, request correction. If no source, show **not verified** instead of creating a dummy lineage.

**`OV02 · Comparison Drawer`** — select two immutable versions/scenarios. Show matching entity/period/metric grain, FX basis, formula, bridge and changed drivers. Diff view never silently compares mismatched reporting scope. `Swap` produces a spatially stable card transition; baseline stays pinned.

**`OV03 · AI Explain Panel`** — shows user question, identity/role, sources read, tool calls (SQL, deterministic calculation, retrieval, ML prediction, solver), facts, proposed hypotheses, uncertainty and review controls. Distinct buttons `Open evidence`, `Ask follow-up`, `Create case`; no free-form system mutation through chat.

**`OV04 · Evidence Document Viewer`** — file preview, page thumbnails, cited passage highlights, extraction table, source hash, processing pipeline status (`Docling/parser` / optional `OCR` / retrieval), permissions. Extraction confidence only if calibrated at field level. Analyst can flag a wrong claim; keeps original immutable.

**`OV05 · Exception / Review Case`** — created with a finance object, owner, severity/materiality, source/evidence, due date, state, approval authority, rerun instruction and history. States: Draft → Assigned → Investigating → Reviewed → Approved/Rejected/No Action → Closed; actual transitions configurable and authorized.

**`OV06 · Human Approval Gate`** — immutable version hash, scope, amount, basis, policy, SoD check, unresolved exceptions, supporting pack, delegate chain, explicit decision. Approval never equals external publication, bank payment, payroll change or asset recognition.

**`OV07 · Scenario & What-if Drawer`** — copy version, declare assumptions (unit, timing, owner, effect), deterministic preview with calculation lineage, constraints and feasibility, outcome comparisons; `Apply` only saves draft or sends controlled review. Model does not write approved actuals.

**`OV08 · Model Evaluation Modal`** — train/test cutoffs, baseline, candidate, fold metrics, bias, interval calibration, leakage audits, model/version IDs, inference cost, expected limitations. Forecasting ML evaluation separate from accounting arithmetic.

**`OV09 · Connected Process Viewer`** — Header `BPMN · L1 · L2 · L3`. BPMN uses named lanes/guards; L1 names business capability/features and owner; L2 shared systems/service/data once each; L3 individual commands/events/contracts/model/approval flows. Orthogonal arrows with exact meaningful labels (`WRITES forecastVersion`, `EMITS forecast.version_approved.v1`) and implementation badges. Pan/zoom and legend; never force Fit below readable threshold as default.

**`OV10 · Source Connection Health`** — accepted connector/CSV status, permissions, schema mappings, freshness, watermark, last successful reconciliation, explicitly unresolved external operations. Example vendors are *not* assumed connected. `Retry` in explainer only shows suggested remediation, never claims backend execution.

## A6. Motion system — polished, modern, restrained, finance-safe

The visual target is the **precision and discoverability of EventCatalog** but adapted for a high-trust CFO product. Motion explains structural change; it must never embellish financial significance or conceal controls.

### Tokens (design proposal; test on device)

| Token | Nominal duration | Curve | Use |
|---|---:|---|---|
| `motion.micro` | 90–130 ms | ease-out | Button press, hover underline, radio/chip focus |
| `motion.feedback` | 150–210 ms | ease-out | Dropdown, tooltip/popover, tab active indicator |
| `motion.panel` | 220–300 ms | smooth ease-out | Drawer and mobile sheet; card selection |
| `motion.chart` | 280–420 ms | ease-in-out | Line series interpolation, waterfall expansion, scenario compare |
| `motion.graph` | 420–600 ms | critically damped spring / cubic | L1→L2→L3 node morph with rerouted edges |
| `motion.expressive` | 350–500 ms | one-time ease-out | Confirmed workflow milestone or level jump only |

**No infinite shimmering loading, no bouncing risk indicators, no confetti for approvals or cost cuts.** Skeletons should be static or low-motion; avoid animating numerical counters from zero when numbers reflect real accounts. `prefers-reduced-motion` eliminates spatial animations, graph camera flight and parallax while retaining immediate state changes and status text. Disable animation during print/export. Keep transitions cancellable if users click another level midway.

### Recommended interaction microanimations

1. **KPI → drawer shared element:** tile border/label visually transfers to panel heading; target remains in chart location. Do not scale ledger numbers into unreadable text.
2. **Cross-chart focus:** click period `2027-06` and highlight same period across sparkline, waterfall, table; crosshair travels in 100–160ms. No data recompute animation if not needed.
3. **Waterfall drill:** selected variance bar expands to line-level decomposition while start/end totals remain fixed; other bars recede mildly to 30–50% opacity, not disappear.
4. **Version compare:** pinned baseline; draw old/new lines on same axes, label both; slide before/after values in a diff table (≤360ms).
5. **Decision queue:** task moves column on acknowledged state; briefly show origin→target breadcrumb and audit reason; no instant visual “approved” before server/source confirmation.
6. **Scenario update:** changed assumptions highlighted; only affected models/series morph; maintain chart domain unless user intentionally changes scale; show calc status/progress and source vintage.
7. **Evidence reveal:** clicked transaction highlights exact document passage with single fade; preserve page/paragraph location on reopen.
8. **Nested architecture reveal:** one canonical `system_id` remains stable L2→L3; container grows from measured geometry and children fade in; shared OCR/RAG/Financial Store represented **exactly once**; ELK reroutes 90° edges; labels attached to underlying link, collision-tested.
9. **Popup/chips:** popover anchored to datum at 0.97→1.0 scale + opacity over ~130ms; shadow shifts subtly; no page scroll jump.
10. **Loading/failure:** do not morph guessed data into authoritative values; explicit `Loading`, `Source unavailable`, `Unreconciled`, `Insufficient history` and `Proposed` states.

### Suggested implementation strategy (subject to actual code audit)

- Existing verified platform direction (V40 repository snapshot): Next.js/React front end, FastAPI/shared backend and groundwork for documents/agents. Do **not** assert any particular React Flow/Motion/ELK integration already exists.
- For site prototype, CSS transforms + Motion for React `layout`/`layoutId` and `AnimatePresence` can animate drawer/card state; SVG path transform for visually stable charts.
- For complex L1/L2/L3 and source lineage use React Flow + ELK.js or equivalent graph layout with stable node IDs, nested systems and labels; do not simulate progressive hierarchy with repetitive cards in 3 columns.
- Data-change animation must use stable keys, units, consistent scale and deterministic intermediate layout. Use Web Animations API/CSS for simple state changes; avoid excessive React re-renders while dragging sliders.
- Accessible dialog behavior: focus to dialog, constrained keyboard tab loop, Escape close, restore focus to trigger, role/aria-labelledby, full visible action text. `prefers-reduced-motion` is an acceptance requirement.
- Desktop target: 1440px, 1280px; tablet 768px; mobile 390px and 320px. Mobile is **not** a scaled-down 12-column diagram; use focused card/graph viewport and bottom sheets.

### Source references for modern motion/accessibility (design research, not Frontier implementation proof)

- React Flow example library (subflows, ELK layout, node grouping): https://reactflow.dev/examples
- React Flow nested subflows: https://reactflow.dev/learn/layouting/sub-flows
- Motion layout / shared element transition: https://motion.dev/docs/react-layout-animations
- Motion AnimatePresence (enter/exit): https://motion.dev/docs/react-animate-presence
- IBM Carbon motion foundation: https://www.carbondesignsystem.com/building-blocks/foundations/motion/overview/
- IBM Carbon accessible modal guidance: https://www.carbondesignsystem.com/building-blocks/core/components/modal/accessibility
- W3C WCAG 2.3.3 interaction animation/reduced-motion: https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions

## A7. Empty, stale, unauthorized and error UX

Each dashboard has explicit states: `No comparable actual`, `Source unavailable`, `Unmapped account`, `Insufficient history`, `Version stale`, `Calculation infeasible`, `No authorised view`, `Pending external acknowledgement`, `Rejected by reviewer`, and `Simulation-only`. Never replace missing finance data with zero or an arbitrary default. Every overlay must preserve visible context and offer a permitted next step, e.g. `Open mapping issue`, `Request source access`, `Review assumption`, `Try baseline fallback`, not a fake `Fix automatically` button.

## A8. Data model and controls — canonical shared backbone

Every analytic result addresses at least `tenant_id`, `entity_id`, `financial_period`, `currency`, `unit/scale`, `scenario_or_version_id`, `source_ref`, `recorded_at/available_at`, `approval_status`, plus additional grain. Planned recommended domain objects: `planningProject`, `planningRound`, `planningStep`, `submission`, `forecastVersion`, `forecastLine`, `scenarioObj`, `actualsSnapshot`, `driverSet`, `qualityCheck`, `documentClaim`, `agentProposal`, `approvalRouteStep`, `taskObj` and budget/process-specific version keys. Some names are source-seen, others may be proposed in V48; verify against repository models. No separate OCR/RAG/finance database instance per dashboard: services are shared and linked many-to-many.

**Data assurance rules:** fiscal calendar, currency translation, sign conventions, source-to-ledger totals, effective dating, role scopes, temporal availability, hierarchy aggregation, stale version detection, model provenance, human approval, external acknowledgement, idempotent handover. Agent outputs are distinct from validated deterministic calculations and authorised decisions.

## A9. Illustration narrative for customer website

Show a synthetic, labelled scenario: Q3 personnel cost variance discovered in Performance → linked to workforce hiring ramp → forecast EBITDA/cash revised → scenarios compare deferred hiring versus contractors → budget owner reviews a constrained budget amendment → after separate human approval, the approved version is represented with an explicit publication state → follow-up measures outcomes. The same `entity/period/version/source/decision_case_id` travels across all screens; no invented live integrations. Use this one case to demonstrate coherent cross-module handovers in 90 seconds, then allow independent detail exploration.

---

# B. Executive Cockpit — shared landing dashboard `D01-EXEC`

**Question:** “Are we delivering the plan, what changed, what is expected next and which decision needs me?”  
**Audience:** CFO / Group FP&A / executive.  
**Feature links:** all six modules through their capabilities, not a fabricated additional submodule.

### Layout composition

- **Top ribbon (12 cols):** Group scope, scenario/vintage, last reconciled actual period, reporting currency and source coverage.
- **KPI strip:** Actual YTD revenue, EBITDA variance to approved budget, FY outlook, minimum cash headroom, open material decision cases (use 4 primary cards + compact chip for the fifth on narrow desktops).
- **Hero (8 cols):** 18–36-month actual/budget/rolling forecast chart with clear cutoff line, forecast interval and important economic shifts; annotations link to evidence.
- **Decision rail (4 cols):** reviewed decisions waiting for CFO, cost/forecast pressure ranked by controllability, owner and due time; no automated approval.
- **Middle row:** driver waterfall and cross-domain risk heatmap; scenario impact preview cards.
- **Bottom:** Finance work queue with source status and links to all 6 submodule dashboards.

### Interaction + overlays

- Click variance → `OV01 Lineage` and `P02 Flux & Variance` with carried context.
- Click FY outlook → `F01 Rolling Forecast` and `OV02 Version Compare`.
- Click cash shock → `S01 Strategic Scenario` with copied baseline, never overwriting it.
- Click headcount/capacity risk → `W04 Capacity & Skills`.
- Click project exposure → `C02 Project Performance`.
- Click approve item → `OV06 Human Approval Gate`, not an optimistic completion animation.
- “Explain today’s critical changes” → `OV03 AI Explain Panel`, with ranked hypotheses, documents and explicit missing evidence.

### Animation narrative

Opening: 180ms restrained stagger for chart containers (not staggered numerical values), a single 350ms hero trend reveal if data is static demo, active alerts enter as stable list items. Cross-module context retains selected metric and highlight; no full-page reset. Reduced-motion mode renders the final state instantly.

### KPIs and calculation cautions

`variance = Actual − comparator` shown with a metric-specific favorable/unfavorable mapping (cost variance convention differs from revenue). `Forecast deviation = latest outlook − prior approved vintage` at matched grain/currency. Show `Cash headroom` only when treasury balances/constraints are available. Do not display estimated savings as realized until reconciled with later actuals.

---
# 01.01 — Budgeting

**Customer proposition:** Turn departmental assumptions into an approved, versioned budget and accountable monitoring.  
**Accountable user groups:** CFO, Head of FP&A, budget owner, cost controller, financial data steward  
**[CONTROL] Key financial guardrails:** Actual periods locked; source totals reconciled; target vs prediction separate; approval references exact immutable version; publication requires independent acknowledgement.  
**Sources and object families:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.  
**Reference end-to-end storyline:** Open cycle → validate source snapshot → assign owners / collect driver plans → calculate proposal → baseline & feasible alternatives (optional) → challenge → approve immutable version → publish & reconcile acknowledgement → variance follow-up.

## 01.01.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — Cycle & ownership.** Screen design mapping to original catalogue features: `Budget calendar & ownership`; `Input & collaboration`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Targets & assumptions.** Screen design mapping to original catalogue features: `Top-down & bottom-up`; `Driver-based & zero-based`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — Budget preparation.** Screen design mapping to original catalogue features: `Driver-based & zero-based`; `Input & collaboration`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Baseline & recommendations.** Screen design mapping to original catalogue features: `Budget baseline prediction`; `Budget recommendations`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C05 — Review & challenge.** Screen design mapping to original catalogue features: `Negotiation & approval`; `Input & collaboration`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C06 — Approval & publication.** Screen design mapping to original catalogue features: `Negotiation & approval`; `Publication & budget monitoring`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C07 — Monitoring & reforecast handover.** Screen design mapping to original catalogue features: `Publication & budget monitoring`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Budget calendar & ownership  · `group-2-feature-0`

- **Pain point (source):** Departments miss deadlines and ownership is unclear.
- **Automation (source):** Define budget cycles, entities, owners, tasks and deadlines.
- **AI assistance (source):** Read the cycle brief and suggest missing owners, deliverables and dependency questions. Draft a role-specific request for missing input, using the approved calendar.
- **Mapped dashboard designs:** B01, B02. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Afdelingen missen deadlines en verantwoordelijkheden zijn onduidelijk. | Budgetrondes, entiteiten, eigenaren, taken en deadlines vastleggen. | Lees de cyclusbrief en stel ontbrekende eigenaren, producten en afhankelijkheidsvragen voor. Maak rolgerichte verzoeken voor ontbrekende input op basis van de goedgekeurde kalender.

#### Top-down & bottom-up  · `group-2-feature-1`

- **Pain point (source):** Targets and departmental plans do not converge.
- **Automation (source):** Compare targets and submissions with a visible gap by dimension.
- **AI assistance (source):** Explain the gap between executive targets and departmental submissions. Propose reconciled alternatives for the planning engine to test against cash and capacity limits.
- **Mapped dashboard designs:** B01, B03. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Targets en afdelingsplannen komen niet bij elkaar. | Targets en inzendingen vergelijken met een zichtbare gap per dimensie. | Verklaar het gat tussen directietargets en afdelingsplannen. Stel alternatieven voor die de planningengine toetst aan cash en capaciteit.

#### Driver-based & zero-based  · `group-2-feature-2`

- **Pain point (source):** Budgets increase without a clear volume or cost basis.
- **Automation (source):** Budget formulas based on volumes, rates, capacity and justified costs.
- **AI assistance (source):** Read contracts and submissions to propose cost drivers and supporting assumptions. Challenge unsupported increases and identify costs that lack a business rationale.
- **Mapped dashboard designs:** B03. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Budgetten worden verhoogd zonder volume- of kostenonderbouwing. | Budgetformules op volumes, tarieven, capaciteit en onderbouwde kostenposten. | Lees contracten en inzendingen om kostendrivers en aannames voor te stellen. Toets ononderbouwde stijgingen en kosten zonder zakelijke onderbouwing.

#### Budget baseline prediction  · `group-2-feature-3`

- **Pain point (source):** The starting budget takes manual effort and hides assumptions.
- **Automation (source):** Reproducible baseline from accepted actuals and approved drivers.
- **AI assistance (source):** Compare statistical and ML baselines, using historical backtests and external drivers available at each cutoff. Explain seasonality, outliers and uncertainty; keep the predicted baseline separate from the target.
- **Mapped dashboard designs:** B03. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** De startversie kost veel handwerk en verbergt aannames. | Herhaalbare baseline uit geaccepteerde actuals en goedgekeurde drivers. | Vergelijk statistische en ML-baselines met historische backtests en destijds beschikbare externe drivers. Verklaar seizoenen, uitschieters en onzekerheid; houd de voorspelde baseline apart van het target.

#### Budget recommendations  · `group-2-feature-4`

- **Pain point (source):** An allocation looks reasonable but exceeds cash or capacity.
- **Automation (source):** A solver tests allocation against cash, capacity and policy constraints.
- **AI assistance (source):** Translate a business objective into a proposed optimisation request. Use solver results to explain feasible allocations and the constraints that prevent a better option.
- **Mapped dashboard designs:** B01. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** De verdeling lijkt logisch maar overschrijdt cash of capaciteit. | Solver toetst budgetverdeling aan cash-, capaciteit- en beleidsgrenzen. | Vertaal een bedrijfsdoel naar een voorgesteld optimalisatieverzoek. Verklaar haalbare verdelingen en beperkende grenzen op basis van solverresultaten.

#### Input & collaboration  · `group-2-feature-5`

- **Pain point (source):** Comments, amounts and versions drift apart.
- **Automation (source):** Input, allocation across periods, comments, cell locks and version-bound review.
- **AI assistance (source):** Read budget comments and attachments, find contradictions and ask for the missing evidence. Summarise changes by owner without altering submitted amounts.
- **Mapped dashboard designs:** B02, B04. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Toelichtingen, bedragen en versies raken van elkaar los. | Invoer, spreading, opmerkingen, cell locks en versiegebonden review. | Lees budgetcommentaar en bijlagen, vind tegenstrijdigheden en vraag ontbrekend bewijs op. Vat wijzigingen per eigenaar samen zonder ingediende bedragen te veranderen.

#### Negotiation & approval  · `group-2-feature-6`

- **Pain point (source):** It is unclear who approved which budget version.
- **Automation (source):** Record review rounds, authority and approval of the exact version.
- **AI assistance (source):** Prepare a reviewer briefing showing material changes, unresolved assumptions and relevant policy passages. Suggest challenge questions; the authorised person makes the approval decision.
- **Mapped dashboard designs:** B04. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Het is onduidelijk wie welke budgetversie heeft goedgekeurd. | Reviewrondes, bevoegdheden en approval op de exacte versie vastleggen. | Maak een reviewbriefing met materiële wijzigingen, open aannames en relevante beleidspassages. Stel kritische vragen voor; de bevoegde persoon neemt het goedkeuringsbesluit.

#### Publication & budget monitoring  · `group-2-feature-7`

- **Pain point (source):** Old figures and duplicate alerts circulate after approval.
- **Automation (source):** Publish the baseline and monitor actuals with materiality and a limit on repeated alerts.
- **AI assistance (source):** Investigate a material deviation through accounts, contracts and operating drivers. Draft the explanation, owner task and a constrained corrective scenario for review.
- **Mapped dashboard designs:** B05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Na goedkeuring circuleren oude cijfers en dubbele alerts. | Baseline publiceren en actuals toetsen met materialiteit en cooldown. | Onderzoek een materiële afwijking via rekeningen, contracten en operationele drivers. Maak een verklaring, eigenaarstaak en begrensd bijsturingsscenario voor review.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Cycle readiness score** | Assess owner/dependency completeness, missing calendars and locked periods. | Explain which submissions block a valid start; draft an evidence-linked readiness briefing. | FP&A Admin confirms the readiness policy. |
| `C01` | **Document-driven round setup** | Capture cycle brief, scope, exclusions and target deliverables under version control. | Extract candidate deliverables/owners from permitted planning documents. | Budget cycle lead accepts scope and ownership. |
| `C01` | **Dependency-aware reminders** | Generate owner tasks only for overdue required inputs; deduplicate and log requests. | Suggest priority and role-appropriate missing-input messages using approved deadlines. | Owner controls sends and escalations. |
| `C02` | **Target reconciliation bridge** | Reconcile top-down financial envelope to departmental drafts by entity/account/month. | Explain gaps using accepted dimensions and propose questions, not replacement numbers. | FP&A approves reconciled targets. |
| `C02` | **Driver ownership catalogue** | Define revenue, volume, rate, staff and capacity drivers with units and effective dates. | Propose likely drivers with source evidence and mark uncertain mapping. | Driver owner confirms each new or changed driver. |
| `C02` | **Assumption conflict monitor** | Version and compare overlapping entity/department assumptions. | Find contradictions in submitted comments and planning documents. | Relevant business owner resolves contradictory assumptions. |
| `C03` | **Governed budget input grid** | Write scoped draft inputs, comments and spreading rules to editable version only. | Draft explanation of mismatches and missing cost justification. | Budget owner owns submitted amounts. |
| `C03` | **Driver calculation preview** | Apply accepted formulas and isolate actuals vs targets vs planning proposals. | Explain model deltas with citations and version labels; do not calculate money in prose. | Controller confirms financial method. |
| `C03` | **Contract-linked cost justification** | Attach vendor contract clauses and date ranges to cost-plan rows. | Retrieve clauses with OCR/RAG when warranted, showing original text and field uncertainty. | Budget owner validates the evidence and proposal. |
| `C04` | **Candidate baseline studio** | Create reproducible actuals/driver baseline, keep statistical forecast separate from target. | Compare SeasonalNaive and model candidates using cutoff-correct rolling backtests. | Model owner accepts baseline recommendation. |
| `C04` | **Constrained allocation alternatives** | Run cash/capacity/policy solver against budget envelope. | Translate a business goal into candidate solver constraints with missing-assumption questions. | CFO/FP&A determines acceptable trade-offs. |
| `C04` | **Uncertainty and sensitivity report** | Record seasonality, outliers and forecast bands; compare financial statements. | Explain which inputs drive model spread; attribution is not causality. | FP&A reviews credible ranges. |
| `C05` | **Material challenge queue** | Rank deviations with reconciled values and suppression rules. | Draft competing root-cause hypotheses and request evidence. | FP&A reviewer accepts or rejects findings. |
| `C05` | **Negotiation rounds register** | Log owner questions, signed responses and version-bound changes. | Summarise documented owner positions and outstanding issues. | Budget owners and reviewer negotiate changes. |
| `C05` | **Evidence completeness gate** | Block unresolved mandatory contract/assumption checks before sign-off. | Flag inconsistent attachments and unsupported claims. | Controller clears exceptions or routes rework. |
| `C06` | **Exact version approval** | Store authorised approval against immutable submission/version hash. | Prepare approved-vs-prior narrative and policy references. | Delegated CFO approver decides. |
| `C06` | **Separate publication state** | Represent queued/sent/acknowledged/rejected/unknown EPM handover. | Summarise reason for failed or incomplete acknowledgement. | Publication owner confirms target receipt. |
| `C06` | **Authority/SoD visibility** | Show approver hierarchy, conflicts and pending policies. | Assist reviewer with readable policy extracts (RAG). | Independent authorised approver controls final gate. |
| `C07` | **Materiality-based variance watch** | Monitor actual against locked baseline and suppress duplicate alerts. | Generate evidenced variance hypotheses and action suggestions. | Finance business partner confirms case ownership. |
| `C07` | **Forecast handover pack** | Pass approved budget references and owned variances into new forecast draft. | Summarise assumptions requiring review for forecast process. | Forecast owner accepts inputs. |
| `C07` | **Action effectiveness verification** | Compare accepted follow-up outcome with approved measure after actuals arrive. | Draft outcomes report and highlight unconfirmed savings. | Controller verifies benefit before closure. |

**Coverage:** 21 additive proposed feature behaviors across 7 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Open cycle → validate source snapshot → assign owners / collect driver plans → calculate proposal → baseline & feasible alternatives (optional) → challenge → approve immutable version → publish & reconcile acknowledgement → variance follow-up.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Reconcile scope & actuals | Frontier · data | Frozen starting position | `budget.inputs_validated.v1` |
| Calculate budget | Frontier · planning | Versioned budget proposal | `budget.calculation_prepared.v1` |
| Challenge variances | FP&A · review | Reviewed assumptions | `budget.review_completed.v1` |
| Approve budget | CFO · approval | Approved budget | `budget.version_approved.v1` |
| Publish & monitor | Planning / reporting | Baseline with review tasks | `budget.handoff_confirmed.v1` |

## 01.01.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.01-B01` Budget Command Center | Board | Are the targets, submissions and draft allocations converging into a feasible budget? | Budget calendar & ownership; Top-down & bottom-up; Budget recommendations |
| `01.01-B02` Budget Cycle & Ownership | Workflow Board | Who owns each budget input, which dependency is late and what happens next? | Budget calendar & ownership; Input & collaboration |
| `01.01-B03` Driver-Based Budget Studio | Worksheet | How do approved price, volume, workforce and cost drivers translate into statements and cash? | Driver-based & zero-based; Top-down & bottom-up; Budget baseline prediction |
| `01.01-B04` Budget Review & Approval | Review Board | Which exact budget version can be approved and what issues remain unresolved? | Negotiation & approval; Input & collaboration |
| `01.01-B05` Budget Monitoring & Reforecast Handover | Monitoring Board | Where is the approved baseline being breached and who is following up? | Publication & budget monitoring |

### Screen 01.01-B01 · Budget Command Center

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** Head of FP&A.  
**Decision this screen must enable:** Are the targets, submissions and draft allocations converging into a feasible budget?  
**Capability links:** `C01 C02 C03 C04 C05`. **Original feature anchors:** Budget calendar & ownership; Top-down & bottom-up; Budget recommendations.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Target → submitted → current draft waterfall, with a color-coded approved-vs-proposed version selector.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Budget total (AED) | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | gap to executive target | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | submissions received/expected | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | uncovered funding/capacity constraints | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | rounds pending review | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Target → submitted → current draft waterfall, with a color-coded approved-vs-proposed version selector. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Entity/cost-centre submission heatmap | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | top 10 unfunded demands | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | business driver tree | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | deadline-by-owner summary | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | top unresolved exceptions | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click target gap → Gap Investigation Drawer: hierarchy path, target/submission versions, price-volume-cost bridge, owner, accepted evidence, “create challenge”.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click constraint badge → Feasibility Modal: cash floor, headcount capacity, solver assumptions, competing allocations, explain infeasible vs feasible (read-only until reviewed).

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Are the targets, submissions and draft allocations converging into a feasible budget?”
- **Bounded assistant behavior:** “Why did our draft exceed the target?” → propose a source-linked driver explanation and a review question; not an invented allocation.
- **Existing source feature context:** Budget calendar & ownership; Top-down & bottom-up; Budget recommendations. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Open accountable budget round; request missing evidence; view constrained allocation proposal; send review request (no auto approval).
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Company → entity → cost centre → account/driver → period → supporting source row/document.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.

#### 7. Modern animation storyboard (specific to this screen)

Morph waterfall segment into the scoped gap drawer; animate heatmap cell selection with a short outline, not flashing colors. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** If no reconciled actuals, block financial recommendation; if version stale, show compare-and-refresh instead of using outdated assumptions.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: If no reconciled actuals, block financial recommendation; if version stale, show compare-and-refresh instead of using outdated assumptions.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.01-B02 · Budget Cycle & Ownership

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Workflow Board. **Primary persona:** FP&A planning administrator.  
**Decision this screen must enable:** Who owns each budget input, which dependency is late and what happens next?  
**Capability links:** `C01 C03`. **Original feature anchors:** Budget calendar & ownership; Input & collaboration.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Horizontal cycle timeline/Gantt with owner swimlanes, submission gates and readiness markers.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Cycle completion % (weighted) | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | submissions overdue | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | blocked dependencies | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | requests with no assigned owner | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | days to next gate | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Horizontal cycle timeline/Gantt with owner swimlanes, submission gates and readiness markers. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | RACI-style owner matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | submission status board | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | dependency graph | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | missing evidence queue | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | activity/change log | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click late department → Owner Task Drawer: responsible role, required inputs, dependency chain, due date, edit history, approved communication template.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Request input” → Draft Request Modal with recipient preview, source references, escalation policy and explicit human send confirmation.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Who owns each budget input, which dependency is late and what happens next?”
- **Bounded assistant behavior:** “Which departments block the baseline?” → list only verified missing deliverables and owner-safe next messages.
- **Existing source feature context:** Budget calendar & ownership; Input & collaboration. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create/update due date proposal; reassign within permission; draft reminder; open cycle review; export status snapshot.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Cycle → business unit → budget round → assigned input → submission/evidence → change history.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.

#### 7. Modern animation storyboard (specific to this screen)

On task completion move status through a short ordered animation; preserve scroll and filter selection. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Unassigned owner is exception, not zero overdue; reminder cooldown and deduplication required.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Unassigned owner is exception, not zero overdue; reminder cooldown and deduplication required.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.01-B03 · Driver-Based Budget Studio

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Worksheet. **Primary persona:** Department planner / FP&A modeller.  
**Decision this screen must enable:** How do approved price, volume, workforce and cost drivers translate into statements and cash?  
**Capability links:** `C02 C03 C04`. **Original feature anchors:** Driver-based & zero-based; Top-down & bottom-up; Budget baseline prediction.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Editable driver-tree worksheet with linked monthly P&L/BS/CF preview and retained original assumptions.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Draft revenue | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | cost base | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | EBITDA | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | headcount cost | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | closing cash proxy | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | variance vs target | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Editable driver-tree worksheet with linked monthly P&L/BS/CF preview and retained original assumptions. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Price × volume bridge | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | zero-based cost justification matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | monthly spreading grid | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | driver provenance panel | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | policy/bounds list | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click driver row → Driver Detail Drawer: definition, unit, source/date, scenario lineage, elasticity (if verified), historical series and supported documents.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Propose change” → What-if Preview Modal: edited driver, delta to financial statements, capacity/funding limit checks, evidence and version creation choice.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “How do approved price, volume, workforce and cost drivers translate into statements and cash?”
- **Bounded assistant behavior:** “Which increases lack documented volume drivers?” → review evidence and propose questions; budget amounts only change through deterministic plan calculations.
- **Existing source feature context:** Driver-based & zero-based; Top-down & bottom-up; Budget baseline prediction. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Save draft as new version; ask owner to confirm an assumption; run recalculation; submit to challenge.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Selected KPI → formula tree → source driver → contract/order → account/period.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.

#### 7. Modern animation storyboard (specific to this screen)

Numerical transitions show previous→new values with brief direction cue and exact before/after in tooltip; animate affected branches only. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No unit/currency assumption; reject invalid version or unbalanced statement; maintain source/model separation.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No unit/currency assumption; reject invalid version or unbalanced statement; maintain source/model separation.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.01-B04 · Budget Review & Approval

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Review Board. **Primary persona:** CFO / delegated approver / controller.  
**Decision this screen must enable:** Which exact budget version can be approved and what issues remain unresolved?  
**Capability links:** `C05 C06`. **Original feature anchors:** Negotiation & approval; Input & collaboration.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Side-by-side immutable versions + approval status ribbon + budget challenge waterfall.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Open challenges | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | unresolved material exceptions | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | exact submitted version | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | approved-to-submitted difference | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | signed-off entities | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Side-by-side immutable versions + approval status ribbon + budget challenge waterfall. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Review questions | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | material delta ranking | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | evidence completeness tracker | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | role/SoD matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | sign-off timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click material variance → Review Evidence Drawer: original source, comments, attachments, AI hypotheses, owner response and evidence age.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click Approve → Confirmation Modal: approved version hash, legal entity, scope, amount, delegated authority, SoD checks and irreversible audit note; separate publication request.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which exact budget version can be approved and what issues remain unresolved?”
- **Bounded assistant behavior:** “What needs my judgement before approval?” → reviewer brief with citations, unresolved claims and differences from prior version.
- **Existing source feature context:** Negotiation & approval; Input & collaboration. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Request revision, assign challenge, approve exact immutable version, queue separate publication.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Version comparison → material variance → owner explanation → evidence → decision record.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.

#### 7. Modern animation storyboard (specific to this screen)

Status transition review→approved uses one restrained success pulse; do not confetti, auto-close or pre-approve. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Block on missing approval role, stale source, unbalanced statements, required unresolved exception or changed payload.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Block on missing approval role, stale source, unbalanced statements, required unresolved exception or changed payload.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.01-B05 · Budget Monitoring & Reforecast Handover

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Monitoring Board. **Primary persona:** FP&A business partner / budget owner.  
**Decision this screen must enable:** Where is the approved baseline being breached and who is following up?  
**Capability links:** `C06 C07`. **Original feature anchors:** Publication & budget monitoring.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Monthly actual vs approved baseline trend with materiality ribbon, no mixing with editable drafts.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | YTD actual-to-budget | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | forecast-to-budget | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | committed-but-unspent | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | material breaches | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | overdue owner actions | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Monthly actual vs approved baseline trend with materiality ribbon, no mixing with editable drafts. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Variance waterfall | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | cost-centre exception heatmap | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | committed spending drilldown | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | corrective scenario cards | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | owner case timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click threshold breach → Variance Case Drawer: policy threshold, actual source, baseline version, prior alerts, root cause evidence and assigned owner.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Reforecast” → Handover Modal: selected baseline, open corrective cases, proposed assumptions, receiving forecast version and acknowledgement.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Where is the approved baseline being breached and who is following up?”
- **Bounded assistant behavior:** “Explain the largest variance and draft follow-up.” → use reconciled accounts, actuals and documents with competing hypotheses.
- **Existing source feature context:** Publication & budget monitoring. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Open variance case; snooze with reason; assign follow-up; propose controlled handover to Forecasting 01.02.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Account/BU variance → transaction → PO/contract → case → next forecast.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** ERP/GL posted actuals; HR/CRM operating drivers; approved assumptions; contracts; budgeting rounds; versioned planning objects.

#### 7. Modern animation storyboard (specific to this screen)

When opening an exception, highlight the same time period across all charts (coordinated highlighting). Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No duplicate alerts within cooldown; false positive/threshold edits have audit trail; published budget cannot silently change.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No duplicate alerts within cooldown; false positive/threshold edits have audit trail; published budget cannot silently change.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.01.2 Module-wide review and acceptance gate

**Source completeness:** 7 named capabilities; 8 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Actual periods locked; source totals reconciled; target vs prediction separate; approval references exact immutable version; publication requires independent acknowledgement.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: CFO, Head of FP&A, budget owner, cost controller, financial data steward.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# 01.02 — Forecasting

**Customer proposition:** Deliver a defendable rolling outlook with uncertainty, fair backtesting and human-reviewed overrides.  
**Accountable user groups:** Head of FP&A, forecast analyst, data scientist/model owner, business driver owner  
**[CONTROL] Key financial guardrails:** Time-aware folds; no future leakage; simple baseline always available; intervals calibrated; overrides preserved with reason; model promotion requires reviewer.  
**Sources and object families:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.  
**Reference end-to-end storyline:** Validate cutoff / data → compare simple baseline and candidates → produce forecast & uncertainty → test assumptions → review overrides → approve exact model/data/outlook → publish → monitor error & drift.

## 01.02.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — Data readiness & drivers.** Screen design mapping to original catalogue features: `Forecasts & backtesting`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Baseline & model selection.** Screen design mapping to original catalogue features: `Forecasts & backtesting`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — ML forecasts & uncertainty.** Screen design mapping to original catalogue features: `Forecasts & backtesting`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Scenario & override review.** Screen design mapping to original catalogue features: `Forecasts & backtesting`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C05 — Backtesting & MLOps.** Screen design mapping to original catalogue features: `Forecasts & backtesting`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Forecasts & backtesting  · `group-2-feature-8`

- **Pain point (source):** A complex model is trusted without a fair comparison.
- **Automation (source):** Record rolling backtests, baselines, bias, uncertainty and release of a reviewed model.
- **AI assistance (source):** Compare SeasonalNaive, AutoETS/AutoARIMA and suitable LightGBM candidates by segment and horizon. Reconcile hierarchy totals, explain driver contributions and monitor forecast bias after release.
- **Mapped dashboard designs:** F01, F02, F03, F04, F05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Een complex model wordt vertrouwd zonder eerlijke vergelijking. | Rolling backtests, baselines, bias, onzekerheid en modelpromotie vastleggen. | Vergelijk SeasonalNaive, AutoETS/AutoARIMA en passende LightGBM-kandidaten per segment en horizon. Laat hiërarchietotalen aansluiten, verklaar driverbijdragen en bewaak bias na vrijgave.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Point-in-time driver ingestion** | Capture published_at/available_at and reconcile missing monthly series. | Suggest relevant historical drivers and flag late-published variables. | Data steward approves mapping and cutoff. |
| `C01` | **Data coverage and seasonality profile** | Track history length, outliers, missing values and hierarchy scope. | Explain gaps in usable history without manufactured confidence. | Forecast analyst accepts cleanup or baseline fallback. |
| `C01` | **External context vintage view** | Pin FX/rates/market data publication dates and units. | Explain where post-cutoff knowledge would leak into a backtest. | Model owner confirms usable vintages. |
| `C02` | **Baseline leaderboard** | Backtest naïve, seasonal and driver-based candidates with same folds. | Recommend candidate comparison and trade-off narrative. | Model owner selects admissible candidates. |
| `C02` | **Model policy gate** | Apply sample-size, time leakage, metric and cost thresholds. | Explain rejection reasons and recommend safe fallback. | Model owner approves policy exceptions. |
| `C02` | **Segment-horizon model selection** | Select per horizon/segment using governed evaluation metadata. | Describe benefit/cost of candidates without guaranteed uplift. | Business/technical owner reviews production choice. |
| `C03` | **Forecast fan charts** | Publish prediction vintages and method-defined uncertainty bands. | Explain driver attribution and interval calibration, not causal fact. | FP&A accepts interpretation. |
| `C03` | **Hierarchical forecast reconciliation** | Reconcile entity/product series to group totals with documented algorithm. | Flag inconsistent granularity and suggest repair steps. | Controller signs reconciliation policy. |
| `C03` | **Model explanations and drift** | Record model features, explanations and later residual patterns. | Use validated SHAP-style attribution only if capability exists; label proposed otherwise. | Model owner judges release fitness. |
| `C04` | **Override case register** | Keep model original and human override separate with reason/scope/expiry. | Challenge unsupported overrides and cite prior evidence. | FP&A authorizes business adjustments. |
| `C04` | **Scenario-to-forecast compare** | Run copy-on-write alternatives with linked demand/cash drivers. | Translate qualitative scenario question into proposed structured assumptions. | Business owner approves driver edits. |
| `C04` | **Uncertainty-aware outlook review** | Show downside/upside, cash exposure and confidence limitations. | Generate a forecast briefing with missing data caveats. | Forecast approver signs exact version. |
| `C05` | **Versioned model registry proposal** | Link dataset/model/config/checkpoint versions and backtest results. | Draft model cards and release notes for reviewer. | Model owner approves any promotion. |
| `C05` | **Post-release forecast error watch** | Monitor actuals against original immutable forecast vintages. | Explain bias/drift hypothesis and propose remediation. | FP&A/model owner reviews threshold cases. |
| `C05` | **Rollback / fallback operations** | Record last approved baseline and incident history. | Summarise tested fallback and risks of delayed model replacement. | Release owner confirms rollback. |

**Coverage:** 15 additive proposed feature behaviors across 5 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Validate cutoff / data → compare simple baseline and candidates → produce forecast & uncertainty → test assumptions → review overrides → approve exact model/data/outlook → publish → monitor error & drift.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Fix historical cutoff | Frontier · data | Training & test windows | `forecast.inputs_validated.v1` |
| Compare baselines & models | Frontier · forecast | Forecast with error measures | `forecast.calculation_prepared.v1` |
| Calculate scenarios | Frontier · scenarios | Scenario comparison | `forecast.review_completed.v1` |
| Release forecast | FP&A · approval | Reviewed outlook | `forecast.version_approved.v1` |
| Monitor outcomes & drift | Planning / monitoring | Forecast scorecard | `forecast.handoff_confirmed.v1` |

## 01.02.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.02-F01` Rolling Forecast Command Center | Board | What is the latest defendable outlook for the year and what changed since last release? | Forecasts & backtesting |
| `01.02-F02` Forecast Driver Studio | Analytical Worksheet | Which business levers explain the outlook and what would an adjustment imply? | Forecasts & backtesting |
| `01.02-F03` ML Forecast Quality & Backtesting | Model Evaluation Board | Is the selected forecast better than a transparent baseline for each horizon and segment? | Forecasts & backtesting |
| `01.02-F04` Forecast Override & Scenario Review | Decision Board | Which business adjustments are legitimate and what risks do they introduce? | Forecasts & backtesting |
| `01.02-F05` Forecast Release, Drift & Model Operations | Monitoring Board | What forecast is published, is it still fit for purpose, and how do we recover? | Forecasts & backtesting |

### Screen 01.02-F01 · Rolling Forecast Command Center

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** FP&A director.  
**Decision this screen must enable:** What is the latest defendable outlook for the year and what changed since last release?  
**Capability links:** `C01 C03 C04`. **Original feature anchors:** Forecasts & backtesting.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Actuals + forecast fan chart with cutoff boundary, previous-vintage ghost line, uncertainty band and backtested historical regions.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | FY revenue outlook | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | EBITDA forecast | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | expected closing cash | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | forecast delta vs previous vintage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | width of prediction interval | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Actuals + forecast fan chart with cutoff boundary, previous-vintage ghost line, uncertainty band and backtested historical regions. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Forecast change waterfall | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | segment/horizon outlook matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | key risk factors | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | release review status | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | scenario quick compare | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click widening interval → Uncertainty Drawer: horizon, evaluated coverage, assumption source, known limitations and model vintage.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click changed outlook → Forecast Revision Modal: old/new source snapshot, driver contributions, overrides, review owner and linked scenarios.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What is the latest defendable outlook for the year and what changed since last release?”
- **Bounded assistant behavior:** “What moved the Q4 forecast since last month?” → explain only observed change drivers, retain evidence and uncertainty.
- **Existing source feature context:** Forecasts & backtesting. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create forecast review; open scenario; request data correction; route for release review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Forecast line → entity/segment → model candidate → features/driver vintages → source series.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.

#### 7. Modern animation storyboard (specific to this screen)

Crosshair scrubbing animates synchronized periods; when switching vintages, morph lines with stable axes instead of chart jump. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Future leakage check mandatory; missing cutoff/interval coverage triggers explanatory state; published forecast is immutable.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Future leakage check mandatory; missing cutoff/interval coverage triggers explanatory state; published forecast is immutable.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.02-F02 · Forecast Driver Studio

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Analytical Worksheet. **Primary persona:** Forecast analyst.  
**Decision this screen must enable:** Which business levers explain the outlook and what would an adjustment imply?  
**Capability links:** `C01 C03 C04`. **Original feature anchors:** Forecasts & backtesting.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Linked multi-series driver tree with forecast-to-account bridge and editable scenario-only driver inputs.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Price, volume, churn, payroll and OpEx driver projections | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | driver contribution | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | residual | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | hierarchy reconciliation | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Linked multi-series driver tree with forecast-to-account bridge and editable scenario-only driver inputs. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Segment waterfall | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | driver trend small multiples | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | lag configuration | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | forecast hierarchy reconciler | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | external-driver vintage table | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click factor contribution → Driver Evidence Drawer: unit, lag, time availability, correlation, model attribution and underlying observations.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click proposed override → Override Modal: reason, changed value, affected periods/entities, side-by-side financial outcome, expiry and required approval.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which business levers explain the outlook and what would an adjustment imply?”
- **Bounded assistant behavior:** “Which drivers support this revenue dip?” → surface model-supported associations, explicitly not causal proof.
- **Existing source feature context:** Forecasts & backtesting. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Draft override; recalculate scenario; request assumption confirmation; link to 01.04.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Forecast segment → model → driver period → observation at cutoff → approval/override.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.

#### 7. Modern animation storyboard (specific to this screen)

Use highlighted edge overlays for driver-to-output connections; animate only impacted paths, leave unaffected charts still. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Prevent editing released forecast; null driver remains missing; distinguish model contribution from deterministic accounting bridge.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Prevent editing released forecast; null driver remains missing; distinguish model contribution from deterministic accounting bridge.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.02-F03 · ML Forecast Quality & Backtesting

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Model Evaluation Board. **Primary persona:** Model owner / forecasting lead.  
**Decision this screen must enable:** Is the selected forecast better than a transparent baseline for each horizon and segment?  
**Capability links:** `C02 C03 C05`. **Original feature anchors:** Forecasts & backtesting.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Rolling-origin performance leaderboard linked to model-by-horizon error heatmap.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | MAE | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | WAPE where suitable | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | signed bias | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | empirical interval coverage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | candidate uplift vs seasonal naive | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Rolling-origin performance leaderboard linked to model-by-horizon error heatmap. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Fold timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | residual fanplot | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | model-card comparison | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | training feature availability | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | drift monitor and cost/latency trade-off | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click model candidate → Model Card Modal: training cutoff, target grain, features, hyperparameters, reproducibility, limitations and evaluation dataset.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click bias outlier → Fold Inspector Drawer: fold training window, forecast target, observed actual, missing history and leakage audit.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Is the selected forecast better than a transparent baseline for each horizon and segment?”
- **Bounded assistant behavior:** “Why not promote LightGBM over SeasonalNaive?” → compare objective backtest evidence, interval quality and operating cost.
- **Existing source feature context:** Forecasts & backtesting. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Propose candidate for model-owner signoff; retain baseline; register rejected candidate; export evaluation.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Model → horizon/segment → fold → observations → evaluation metrics.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.

#### 7. Modern animation storyboard (specific to this screen)

Animate leaderboard reorder only when metric selector changes; positions stable via FLIP; disable playful motion on model rejection. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No model release without time-based backtest, guard against leakage, nonfinite metrics and insufficient sample size.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No model release without time-based backtest, guard against leakage, nonfinite metrics and insufficient sample size.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.02-F04 · Forecast Override & Scenario Review

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Decision Board. **Primary persona:** Finance business partner / model owner.  
**Decision this screen must enable:** Which business adjustments are legitimate and what risks do they introduce?  
**Capability links:** `C04 C05`. **Original feature anchors:** Forecasts & backtesting.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Original model forecast vs human-adjusted outlook as layered lines plus reconciliation table.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Overridden amount | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | net outlook delta | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | count of pending overrides | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | expected cash impact | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | historical override accuracy | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Original model forecast vs human-adjusted outlook as layered lines plus reconciliation table. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Override register | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | rationale/evidence checklist | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | assumption sensitivity | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | scenario preview | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | reviewer queue | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click override → Version-Bound Override Drawer: old/new values, author, scope, expiry, evidence, approvals and rollback.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Request approval” → Decision Modal: impact to EBITDA/cash, reviewer authority, changed version fingerprints and unresolved controls.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which business adjustments are legitimate and what risks do they introduce?”
- **Bounded assistant behavior:** “Challenge this override.” → identify unsupported claims and historical adjustment pattern, do not override human judgement.
- **Existing source feature context:** Forecasts & backtesting. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Draft/retract override; request evidence; submit reviewed outlook; launch scenario.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Override → affected segments/periods → source assumptions → proposed version → decision.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.

#### 7. Modern animation storyboard (specific to this screen)

Comparison toggle crossfades line layers without changing vertical axis; undo restores previous state visibly. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Every override versioned and reversible; missing owner/expiry must block release; distinguish business judgement from ML.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Every override versioned and reversible; missing owner/expiry must block release; distinguish business judgement from ML.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.02-F05 · Forecast Release, Drift & Model Operations

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Monitoring Board. **Primary persona:** Forecast release owner / ML governance.  
**Decision this screen must enable:** What forecast is published, is it still fit for purpose, and how do we recover?  
**Capability links:** `C05`. **Original feature anchors:** Forecasts & backtesting.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Forecast-versus-later-actuals timeline with fixed original vintage and chronological annotations.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Published vintage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | data freshness | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | forecast bias trend | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | model error change | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | active drift cases | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Forecast-versus-later-actuals timeline with fixed original vintage and chronological annotations. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Model registry timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | threshold breach board | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | segment accuracy grid | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | release approvals | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | fallback/retraining pipeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click drift alert → Drift Case Drawer: event evidence, monitoring window, threshold/policy, previous and current errors, suggested action.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Promote candidate” → Release Gate Modal: complete data/model/assumptions versions, signature, benchmark, rollback plan and human approver.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What forecast is published, is it still fit for purpose, and how do we recover?”
- **Bounded assistant behavior:** “Are we seeing genuine drift or just a temporary anomaly?” → evidence-based options with limitations.
- **Existing source feature context:** Forecasts & backtesting. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create retraining proposal; revert to approved baseline; pause release; notify model owner.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Published vintage → later actuals → drift evaluation → model-review decision.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Historical GL and business time series with available_at; approved external driver vintages; versions, backtests, model metadata, scenarios.

#### 7. Modern animation storyboard (specific to this screen)

Alert enters with soft left border; drift history uses static marks, not continuously pulsating red indicators. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Do not modify historical vintages; new model never silently auto-promoted; monitoring requires enough actual observations.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Do not modify historical vintages; new model never silently auto-promoted; monitoring requires enough actual observations.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.02.2 Module-wide review and acceptance gate

**Source completeness:** 5 named capabilities; 1 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Time-aware folds; no future leakage; simple baseline always available; intervals calibrated; overrides preserved with reason; model promotion requires reviewer.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: Head of FP&A, forecast analyst, data scientist/model owner, business driver owner.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# 01.03 — Performance Analysis

**Customer proposition:** Explain actual-vs-budget/forecast performance down to source evidence and follow-up actions.  
**Accountable user groups:** CFO, FP&A business partner, controller, BU head, management reporting analyst  
**[CONTROL] Key financial guardrails:** Variance from consistent scope/FX/sign; explainability ≠ causality; linked account-to-transaction lineage; no silent sign inversion; tasks with owner and due date.  
**Sources and object families:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.  
**Reference end-to-end storyline:** Validate KPI and comparable baselines → detect material deviations → calculate variance bridges → investigate causes/evidence → review conclusions → assign actions → verify outcomes.

## 01.03.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — KPI definitions & ownership.** Screen design mapping to original catalogue features: `Performance reviews`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Variance detection & bridges.** Screen design mapping to original catalogue features: `Performance reviews`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — Root-cause investigation.** Screen design mapping to original catalogue features: `Performance reviews`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Narratives & corrective actions.** Screen design mapping to original catalogue features: `Performance reviews`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Performance reviews  · `no-legacy-id`

- **Pain point (source):** Variances lead to disconnected explanations without follow-up.
- **Automation (source):** Actual-budget-forecast bridges, KPI trees and review tasks with owners and outcome checks.
- **AI assistance (source):** Trace a variance down to the transaction and document evidence. Produce a bridge, competing root-cause hypotheses and a management briefing with follow-up actions.
- **Mapped dashboard designs:** P01, P02, P03, P04, P05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Afwijkingen leiden tot losse verklaringen zonder vervolgactie. | Actual-budget-forecastbridges, KPI-bomen en reviewtaken met eigenaar en nameting. | Volg een afwijking tot transacties en documentbewijs. Maak een verschillenbrug, alternatieve oorzaakshypotheses en een managementbriefing met vervolgacties.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Canonical KPI dictionary** | Manage metric definitions, signs, aggregation and legal/management scopes. | Answer definition questions from approved metadata. | Financial controller approves KPI definitions. |
| `C01` | **Executive scorecard views** | Display period-valid KPIs by entity and BU with source freshness. | Generate cautious narrative on confirmed changes. | CFO reviews external disclosure wording. |
| `C01` | **Management reporting consistency** | Freeze chart/report dataset by approved version. | Find mismatch between report tables and narratives. | Management reporting owner signs release. |
| `C02` | **Material variance detection** | Calculate actual vs budget/forecast and MoM flux at matched grain. | Rank changes needing investigation using governed thresholds. | Controller decides materiality exceptions. |
| `C02` | **Volume-price-mix bridge** | Apply validated business-specific reconciliation method and residual handling. | Explain contributions without inventing price-volume causality. | FP&A confirms driver definitions. |
| `C02` | **Alert ownership and deduplication** | Route significant variance to owner case, avoid repeated notifications. | Draft owner-specific follow-up question from source context. | Finance partner decides action. |
| `C03` | **Transaction-level drillthrough** | Traverse hierarchy/account/journal/invoice with source references. | Propose competing explanations grounded in reconciled rows. | Finance analyst validates cause. |
| `C03` | **Document-grounded investigation** | View contracts and evidence linked to variance claims. | Shared OCR/RAG retrieves permitted document passages, not definitive accounting judgement. | Controller reviews cited evidence. |
| `C03` | **Peer and outlier comparison** | Normalise material ratios by agreed peer dimensions. | Suggest outlier explanations with comparability warnings. | Regional FP&A confirms peer group. |
| `C04` | **Narrative briefing builder** | Generate source-linked board comment draft on frozen numbers. | Compose cited commentary with confirmed vs hypothesised factors. | Reporting owner edits and approves narrative. |
| `C04` | **Action review workflow** | Track accountable remediation task, due date, evidence and statuses. | Suggest action description with constraints/owner. | Business owner commits action. |
| `C04` | **Outcome verification** | Measure later accepted results against original case exposure. | Flag unsupported claimed benefits and unclosed root causes. | Controller closes/reopens case. |

**Coverage:** 12 additive proposed feature behaviors across 4 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Validate KPI and comparable baselines → detect material deviations → calculate variance bridges → investigate causes/evidence → review conclusions → assign actions → verify outcomes.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Reconcile scope & actuals | Frontier · data | Frozen starting position | `budget.inputs_validated.v1` |
| Calculate budget | Frontier · planning | Versioned budget proposal | `budget.calculation_prepared.v1` |
| Challenge variances | FP&A · review | Reviewed assumptions | `budget.review_completed.v1` |
| Approve budget | CFO · approval | Approved budget | `budget.version_approved.v1` |
| Publish & monitor | Planning / reporting | Baseline with review tasks | `budget.handoff_confirmed.v1` |

> **IMPORTANT source gap:** This submodule is currently linked to a *shared* reference process (`budget` for 01.03 or `forecast` for 01.04) in the older V41 handoff. The dashboard-specific flow below is a **new specialised design**, not a claim that the original process was independently validated. V48 process variants must be cross-checked and signed off by the finance owner.


## 01.03.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.03-P01` Executive Performance Scorecard | Board | What happened to performance, and which measures matter to leadership? | Performance reviews |
| `01.03-P02` Flux & Variance Analysis | Analytical Board | Which accounts, periods and business drivers created the material deviation? | Performance reviews |
| `01.03-P03` Root Cause & Evidence Explorer | Investigative Workspace | What explains a variance at transaction and document level? | Performance reviews |
| `01.03-P04` Business Unit Benchmarking | Benchmark Board | Which units are genuinely outperforming after normalising for their context? | Performance reviews |
| `01.03-P05` Performance Review & Action Tracker | Workflow Board | Which performance issues have owners and measurable corrective outcomes? | Performance reviews |

### Screen 01.03-P01 · Executive Performance Scorecard

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** CFO / business controller.  
**Decision this screen must enable:** What happened to performance, and which measures matter to leadership?  
**Capability links:** `C01 C02`. **Original feature anchors:** Performance reviews.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Executive scorecard with a coherent actual/budget/forecast time series and KPI definition links.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Actual revenue | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | EBITDA | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | EBITDA margin | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | operating cashflow | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | vs-budget/forecast gaps | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | reporting completeness | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Executive scorecard with a coherent actual/budget/forecast time series and KPI definition links. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Performance by entity heatmap | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | top contributors | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | margin trend | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | operational drivers | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | management review inbox | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click KPI definition → KPI Definition Drawer: numerator/denominator, currency, consolidation scope, exclusions, source mappings and owner.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Explain change” → Performance Commentary Modal: summary, competing drivers, confidence/evidence, reviewer edits and publication status.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What happened to performance, and which measures matter to leadership?”
- **Bounded assistant behavior:** “Summarise the month without claiming what the data cannot prove.” → grounded narrative with caveats.
- **Existing source feature context:** Performance reviews. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Open variance investigation; draft leadership brief; assign owner follow-up.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Group → BU → entity → account → posted transaction → source document.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.

#### 7. Modern animation storyboard (specific to this screen)

KPI value updates transition with fixed-width numerals and direction marker; never fake rolling tickers. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Invalid KPI lineage or inconsistent denominator blocks confident commentary; no mixing of legal/management perimeter.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Invalid KPI lineage or inconsistent denominator blocks confident commentary; no mixing of legal/management perimeter.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.03-P02 · Flux & Variance Analysis

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Analytical Board. **Primary persona:** FP&A / controller.  
**Decision this screen must enable:** Which accounts, periods and business drivers created the material deviation?  
**Capability links:** `C02 C03`. **Original feature anchors:** Performance reviews.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Reconciling waterfall with expandable account/driver breakdown and explanatory labels directly on bars.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | MoM movement | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | actual-budget gap | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | actual-forecast gap | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | contribution to group variance | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | residual reconciliation | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Reconciling waterfall with expandable account/driver breakdown and explanatory labels directly on bars. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Account flux matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | PVM bridge where applicable | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | stacked driver trends | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | exception ranking | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | period-to-period source comparator | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click waterfall bar → Variance Anatomy Drawer: component formula, FX treatment, volume/rate/mix, source entries and owner.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click materiality rule → Threshold Modal: scoped tolerance, alert suppression and affected report instances.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which accounts, periods and business drivers created the material deviation?”
- **Bounded assistant behavior:** “Explain the payroll flux.” → show which account movements and workforce drivers are supported by data.
- **Existing source feature context:** Performance reviews. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create variance case, ask owner for evidence, save approved management commentary.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Waterfall bar → account → journal → contract/payroll/support → case.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.

#### 7. Modern animation storyboard (specific to this screen)

Waterfall drill animates bar-to-breakdown expansion while start/end totals stay pinned; avoid full-screen scatter movement. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Signed variance conventions explicit; unexplained bridge residual flagged; FX constant-currency comparisons labeled.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Signed variance conventions explicit; unexplained bridge residual flagged; FX constant-currency comparisons labeled.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.03-P03 · Root Cause & Evidence Explorer

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Investigative Workspace. **Primary persona:** FP&A business partner / financial analyst.  
**Decision this screen must enable:** What explains a variance at transaction and document level?  
**Capability links:** `C03`. **Original feature anchors:** Performance reviews.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Root-cause decomposition tree linked to ranked transaction table and evidence document preview.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Open hypotheses | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | explained share of variance | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | unresolved evidence | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | affected exposure | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | flagged mapping errors | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Root-cause decomposition tree linked to ranked transaction table and evidence document preview. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Hypothesis cards | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | source lineage graph | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | contract-clause highlights | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | counterexample list | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | confidence/evidence matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click root-cause branch → Evidence Drawer: sampled transactions, filter applied, retrieved clauses with page refs and formula.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Build explanation” → Hypothesis Comparison Modal: supported/refuted/unknown hypotheses, original request, human reviewer correction.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What explains a variance at transaction and document level?”
- **Bounded assistant behavior:** “Is the margin decline price, volume, mix or cost?” → investigate each contender and show missing evidence.
- **Existing source feature context:** Performance reviews. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Save investigation case; request accounting clarification; link to 01.04 stress case.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** KPI→ driver branch → individual source row → document page → reviewer conclusion.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.

#### 7. Modern animation storyboard (specific to this screen)

Highlight path from selected node to evidence with 90° connector emphasis; no duplicated nested data stores. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** If evidence insufficient, mark unresolved; retrieval source access enforced; AI cannot certify root cause.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: If evidence insufficient, mark unresolved; retrieval source access enforced; AI cannot certify root cause.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.03-P04 · Business Unit Benchmarking

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Benchmark Board. **Primary persona:** CFO / regional FP&A.  
**Decision this screen must enable:** Which units are genuinely outperforming after normalising for their context?  
**Capability links:** `C01 C02 C03`. **Original feature anchors:** Performance reviews.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Quadrant scatterplot of growth vs margin with size = revenue and peer-group selector.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Profit per FTE | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | EBITDA margin | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | cost-to-revenue | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | revenue growth | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | benchmark coverage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Quadrant scatterplot of growth vs margin with size = revenue and peer-group selector. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Ranked KPI distribution | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | entity characteristics | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | size-mix normalisation | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | target/peer bands | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | data freshness | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click outlier → Unit Comparison Drawer: peer inclusion, business model/FX, adjusted denominators, key differences and limits.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Propose benchmark” → Peer Set Modal: included/excluded units, comparability rationale and review owner.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which units are genuinely outperforming after normalising for their context?”
- **Bounded assistant behavior:** “Why does Unit B have lower margin?” → evidence-based comparison, not causal accusation.
- **Existing source feature context:** Performance reviews. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create investigation; mark incomparable peer; prepare management review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Unit bubble → peer cohort → metrics calculation → source units → transactions.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.

#### 7. Modern animation storyboard (specific to this screen)

Bubble changes use smooth anchored resizing; preserve semantic scale; focus on selected unit and ghost others. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No ranking of noncomparable business units without caveat; suppress sensitive small cohorts.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No ranking of noncomparable business units without caveat; suppress sensitive small cohorts.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.03-P05 · Performance Review & Action Tracker

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Workflow Board. **Primary persona:** Head FP&A / management reporting.  
**Decision this screen must enable:** Which performance issues have owners and measurable corrective outcomes?  
**Capability links:** `C04`. **Original feature anchors:** Performance reviews.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Issue-to-outcome Kanban board with financial exposure strips and benefit verification status.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Open cases | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | exposure at risk | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | owner responsiveness | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | actions overdue | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | confirmed recovered benefit | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Issue-to-outcome Kanban board with financial exposure strips and benefit verification status. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Case prioritisation matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | action dependencies | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | commentary draft queue | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | meeting action log | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | before/after outcome view | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click case → Management Review Drawer: root-cause evidence, competing hypotheses, decision record, assigned owner, due date.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Close case” → Resolution Modal: action evidence, objective outcome measure, original exposure, revised owner and reviewer signoff.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which performance issues have owners and measurable corrective outcomes?”
- **Bounded assistant behavior:** “Prepare the CFO follow-up pack.” → summarise only reviewed cases, explain unresolved actions and numbers with lineage.
- **Existing source feature context:** Performance reviews. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Assign/reassign action; approve narrative; schedule review; verify realised outcome.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Variance → investigation → approved commentary → accountable action → measured later impact.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Posted actuals, budget and forecast versions, KPI dictionary, source transactions, operating drivers, review tasks, contract evidence.

#### 7. Modern animation storyboard (specific to this screen)

Status chips glide between board columns only after confirmed user action; changes reversible until signed off. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Case completion requires outcome verification or explicitly “closed-no-action” reason; action never alters ledger amounts.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Case completion requires outcome verification or explicitly “closed-no-action” reason; action never alters ledger amounts.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.03.2 Module-wide review and acceptance gate

**Source completeness:** 4 named capabilities; 1 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Variance from consistent scope/FX/sign; explainability ≠ causality; linked account-to-transaction lineage; no silent sign inversion; tasks with owner and due date.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: CFO, FP&A business partner, controller, BU head, management reporting analyst.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# 01.04 — Scenarios & Strategy

**Customer proposition:** Test feasible strategic choices across profit, cash, balance sheet, risk and operational constraints.  
**Accountable user groups:** CFO, strategy director, investment committee, treasury, FP&A model owner  
**[CONTROL] Key financial guardrails:** Scenarios never overwrite actuals; linked statements reconcile; stochastic assumptions documented; infeasible options visually flagged; decisions remain human.  
**Sources and object families:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.  
**Reference end-to-end storyline:** Clone baseline → specify assumptions / shocks → validate constraints → run deterministic + sensitivity / stochastic cases → compare outcomes → challenge feasible options → approve decision pack.

## 01.04.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — Scenario setup & assumptions.** Screen design mapping to original catalogue features: `Scenarios & strategy`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Sensitivities & simulation.** Screen design mapping to original catalogue features: `Scenarios & strategy`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — Integrated financial impact.** Screen design mapping to original catalogue features: `Scenarios & strategy`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Constraints & decision review.** Screen design mapping to original catalogue features: `Scenarios & strategy`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Scenarios & strategy  · `group-2-feature-9`

- **Pain point (source):** A scenario optimises profit while ignoring cash and risk.
- **Automation (source):** Versioning, sensitivity and feasibility checks for integrated statements.
- **AI assistance (source):** Turn a question such as “what if demand drops and collections slow?” into explicit editable assumptions. Run sensitivity, Monte Carlo or constrained optimisation tools and prepare a side-by-side cash, margin and risk briefing.
- **Mapped dashboard designs:** S01, S02, S03, S04, S05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Een scenario optimaliseert winst maar negeert cash en risico. | Versiebeheer, sensitiviteit en haalbaarheidschecks voor geïntegreerde statements. | Vertaal “wat als vraag daalt en klanten later betalen?” naar expliciete bewerkbare aannames. Gebruik gevoeligheids-, Monte Carlo- of optimalisatietools en maak een vergelijking van cash, marge en risico.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Versioned scenario library** | Clone baseline and store assumptions with owner, source and dates. | Translate strategic questions into editable candidate drivers. | Strategy/FP&A confirms inputs. |
| `C01` | **Scenario scope validation** | Check entity, horizon, FX basis and linked planning model coverage. | Highlight missing drivers and contradiction in assumption notes. | Model owner validates scope. |
| `C01` | **Strategic objective registry** | Record named goals and business constraints, not free-text only. | Help clarify ambiguous objectives before solver execution. | Decision owner selects trade-off criteria. |
| `C02` | **One/two-way sensitivity** | Apply finite approved driver ranges with deterministic recomputation. | Explain sensitivities and nonlinear effects with tool outputs. | Finance modeller checks range plausibility. |
| `C02` | **Stochastic stress run** | Record distribution, correlation, seed, run count and random engine version. | Propose stress scenarios with cited market assumptions. | Risk/treasury approves probability modelling assumptions. |
| `C02` | **Tail-risk / breakeven explorer** | Calculate funding/cash break thresholds and infeasible states. | Explain risk contributors and scenario limitations. | CFO reviews risk appetite. |
| `C03` | **Integrated three-statement preview** | Reconcile scenario impact on P&L, BS and cashflow at each period. | Summarise linked statement movements without inventing balance-sheet effects. | Controller reviews three-statement checks. |
| `C03` | **Funding and liquidity impacts** | Show borrowing/facility/cash-floor consequences where contracts mapped. | Extract candidate covenant terms as cited source claims. | Treasury approves funding model. |
| `C03` | **Macroeconomic driver linkage** | Map dated FX/rate/inflation assumptions to modeled exposure. | Find supporting external scenarios with source/date. | Strategy owner approves shock assumptions. |
| `C04` | **Constrained option solver** | Calculate feasible allocations against money/people/policy limits. | Translate desired objectives into proposed solver request. | CFO sets hard and soft constraints. |
| `C04` | **Board trade-off compare** | Compare options side by side on profit, cash, risk and capacity. | Draft alternatives narrative with feasibility diagnostics. | Board/committee makes the choice. |
| `C04` | **Decision-to-plan handover** | Create case/approved scenario versions and scoped destination requests. | Summarise rationale and impacted modules for reviewers. | Planning owner confirms destination receipt. |

**Coverage:** 12 additive proposed feature behaviors across 4 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Clone baseline → specify assumptions / shocks → validate constraints → run deterministic + sensitivity / stochastic cases → compare outcomes → challenge feasible options → approve decision pack.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Fix historical cutoff | Frontier · data | Training & test windows | `forecast.inputs_validated.v1` |
| Compare baselines & models | Frontier · forecast | Forecast with error measures | `forecast.calculation_prepared.v1` |
| Calculate scenarios | Frontier · scenarios | Scenario comparison | `forecast.review_completed.v1` |
| Release forecast | FP&A · approval | Reviewed outlook | `forecast.version_approved.v1` |
| Monitor outcomes & drift | Planning / monitoring | Forecast scorecard | `forecast.handoff_confirmed.v1` |

> **IMPORTANT source gap:** This submodule is currently linked to a *shared* reference process (`budget` for 01.03 or `forecast` for 01.04) in the older V41 handoff. The dashboard-specific flow below is a **new specialised design**, not a claim that the original process was independently validated. V48 process variants must be cross-checked and signed off by the finance owner.


## 01.04.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.04-S01` Strategic Scenario Overview | Board | How do plausible alternatives change value, cash and risk relative to the approved baseline? | Scenarios & strategy |
| `01.04-S02` Scenario Builder & Assumptions Studio | What-if Worksheet | What exactly changes in a scenario and who owns each proposed assumption? | Scenarios & strategy |
| `01.04-S03` Sensitivity & Stress Testing | Analytical Board | Which assumptions dominate exposure and where do thresholds fail? | Scenarios & strategy |
| `01.04-S04` Strategic Options & Trade-offs | Optimisation Board | What options are financially feasible given cash, capacity, risk and investment limits? | Scenarios & strategy |
| `01.04-S05` Strategy Decision & Execution | Decision Workflow | Which strategic decisions are approved, funded and actually being delivered? | Scenarios & strategy |

### Screen 01.04-S01 · Strategic Scenario Overview

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** CFO / strategy director.  
**Decision this screen must enable:** How do plausible alternatives change value, cash and risk relative to the approved baseline?  
**Capability links:** `C01 C03`. **Original feature anchors:** Scenarios & strategy.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Four scenario trajectories over profit, cash, funding and leverage with aligned dates and explicit scenario colors.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Base/upside/downside EBITDA | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | minimum cash | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | leverage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | value/NPV | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | confidence/feasibility | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Four scenario trajectories over profit, cash, funding and leverage with aligned dates and explicit scenario colors. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Assumption difference matrix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | cash floor breach flags | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | strategic milestone timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | sensitivity highlights | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | decision queue | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click scenario → Scenario Assumptions Drawer: version, affected drivers, approvals, data sources, feasibility checks and linked outputs.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click outcome → Integrated Statement Modal: P&L, balance sheet, cashflow, reconciliation ties and warning list.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “How do plausible alternatives change value, cash and risk relative to the approved baseline?”
- **Bounded assistant behavior:** “Compare downturn and cost-reduction scenarios and cite the assumptions.” → bounded alternative narrative.
- **Existing source feature context:** Scenarios & strategy. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Save scenario copy; open stress test; send option to CFO review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Scenario → assumption versions → engine run → cash/earnings/BS outcome → decision memo.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.

#### 7. Modern animation storyboard (specific to this screen)

Crossfade between scenarios with pinned baseline; synchronized ruler across multi-panels. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Reconciliation and funding constraints must be shown; scenario cannot overwrite approved actuals.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Reconciliation and funding constraints must be shown; scenario cannot overwrite approved actuals.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.04-S02 · Scenario Builder & Assumptions Studio

**Status:** `[DESIGN]` detailed screen proposal. **Type:** What-if Worksheet. **Primary persona:** FP&A modeller / strategy owner.  
**Decision this screen must enable:** What exactly changes in a scenario and who owns each proposed assumption?  
**Capability links:** `C01 C02`. **Original feature anchors:** Scenarios & strategy.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Assumption graph with controllable driver sliders and a live deterministic preview of linked financial outputs.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Scenario delta from base | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | changed driver count | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | out-of-policy inputs | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | affected business units | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | solve status | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Assumption graph with controllable driver sliders and a live deterministic preview of linked financial outputs. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Editable structured assumption table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | rate/FX vintage cards | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | dependency graph | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | contract evidence | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | scenario run history | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click driver → Assumption Drawer: business definition, unit, bounds, effective date, source, dependency, owner and history.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Run scenario” → Validation Modal: declared changes, units, correlations, lag behavior, data lock and expected runtime/cost.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What exactly changes in a scenario and who owns each proposed assumption?”
- **Bounded assistant behavior:** “What if demand falls and collections slow?” → translate into editable driver changes for explicit human confirmation.
- **Existing source feature context:** Scenarios & strategy. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Duplicate base; edit scenario-only drivers; validate; calculate; compare; request review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Question → proposed assumptions → approved driver set → model run → linked outputs.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.

#### 7. Modern animation storyboard (specific to this screen)

When dragging slider animate a provisional preview with debounce, committed result only after calculation response. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Invalid units/correlations/limits block run; avoid presenting an AI phrase as a settled assumption.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Invalid units/correlations/limits block run; avoid presenting an AI phrase as a settled assumption.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.04-S03 · Sensitivity & Stress Testing

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Analytical Board. **Primary persona:** CFO / treasury / risk.  
**Decision this screen must enable:** Which assumptions dominate exposure and where do thresholds fail?  
**Capability links:** `C02 C03`. **Original feature anchors:** Scenarios & strategy.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Tornado chart plus threshold heatmap with alternative stochastic distribution view.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | EBITDA sensitivity | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | cash-at-risk | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | scenario loss percentile | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | funding breach frequency | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | break-even levels | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Tornado chart plus threshold heatmap with alternative stochastic distribution view. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Monte Carlo assumptions table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | correlation map | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | stress catalogue | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | percentile table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | constraint breach timeline | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click tornado driver → Sensitivity Detail Drawer: tested range, step size, base value, outcome path and nonlinear response.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click percentile → Simulation Audit Modal: distribution choices, correlation matrix, seed, run count, feasibility flags and model version.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which assumptions dominate exposure and where do thresholds fail?”
- **Bounded assistant behavior:** “Which combination causes a cash-floor breach?” → find scenarios that satisfy declared constraints, not false certainty.
- **Existing source feature context:** Scenarios & strategy. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Save reproducible stress run; flag breach; link to liquidity review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Assumption → scenario run ID → stochastic path/constraint → outcome quantile.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.

#### 7. Modern animation storyboard (specific to this screen)

Distribution morph uses fixed axes and fixed percentile guides; animate only when changing scenario. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Undefined probability distributions are not estimated silently; empty tail samples flagged; Monte Carlo not probability of real world without calibration.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Undefined probability distributions are not estimated silently; empty tail samples flagged; Monte Carlo not probability of real world without calibration.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.04-S04 · Strategic Options & Trade-offs

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Optimisation Board. **Primary persona:** CFO / strategy / investment committee.  
**Decision this screen must enable:** What options are financially feasible given cash, capacity, risk and investment limits?  
**Capability links:** `C03 C04`. **Original feature anchors:** Scenarios & strategy.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Efficient-frontier scatterplot showing options as points, with cash-risk tradeoffs and infeasible options isolated.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | NPV | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | expected EBITDA impact | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | minimum cash | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | capacity use | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | binding constraints | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | feasibility status | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Efficient-frontier scatterplot showing options as points, with cash-risk tradeoffs and infeasible options isolated. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Constraint binding table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | option ranking | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | multi-criteria weights | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | stakeholder impact cards | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | explanation of rejected alternatives | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click option → Option Evidence Drawer: decision variables, all constraints, solver diagnostics, data sources and assumption owner.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Recommend for review” → Decision Case Modal: reason, alternative trade-offs, risk caveats and approving group.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “What options are financially feasible given cash, capacity, risk and investment limits?”
- **Bounded assistant behavior:** “Can we achieve the cash floor with fewer layoffs?” → translate objective and hard constraints to a solver request; humans validate policy.
- **Existing source feature context:** Scenarios & strategy. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Compare candidates; pin preferred feasible option; prepare board memo (no auto execution).
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Objective → constraints → solver run → Pareto options → human selection.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.

#### 7. Modern animation storyboard (specific to this screen)

Highlighted point draws orthogonal connector to option panel; do not animate positions in a way that changes ordering interpretation. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Unfeasible constraints visibly return “no feasible solution”; no invented best answer.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Unfeasible constraints visibly return “no feasible solution”; no invented best answer.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.04-S05 · Strategy Decision & Execution

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Decision Workflow. **Primary persona:** Strategy PMO / CFO.  
**Decision this screen must enable:** Which strategic decisions are approved, funded and actually being delivered?  
**Capability links:** `C04`. **Original feature anchors:** Scenarios & strategy.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Strategy roadmap with decision milestones, funding gates and benefit-owner responsibilities.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Approved initiatives | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | committed funding | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | expected benefits | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | milestone delivery | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | realised impact vs business case | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Strategy roadmap with decision milestones, funding gates and benefit-owner responsibilities. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Decision register | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | initiative dependency map | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | budget/workforce/project implications | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | governance history | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | results check-ins | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click initiative → Decision Trace Drawer: approved scenario, board paper, exact funding version, owners, constraints and open actions.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Release to planning” → Controlled Handover Modal: version, destination budget/workforce/CapEx modules, permission and receiving acknowledgement.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which strategic decisions are approved, funded and actually being delivered?”
- **Bounded assistant behavior:** “Which approved strategic initiatives lack funded owners?” → check decision records vs plans with citations.
- **Existing source feature context:** Scenarios & strategy. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Generate board pack; assign execution owner; request funding release; schedule benefits review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Approved choice → financial impact → funding/budget → operational team → measured outcome.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Approved baseline, planning drivers, assumptions, operating constraints, cash floors, FX/interest/macro vintages, scenario versions.

#### 7. Modern animation storyboard (specific to this screen)

Milestone changes flow through restrained timeline reordering; no success animation until acknowledged externally. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Approval does not itself create budget or payment authority; only explicitly confirmed target state is “completed”.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Approval does not itself create budget or payment authority; only explicitly confirmed target state is “completed”.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.04.2 Module-wide review and acceptance gate

**Source completeness:** 4 named capabilities; 1 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Scenarios never overwrite actuals; linked statements reconcile; stochastic assumptions documented; infeasible options visually flagged; decisions remain human.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: CFO, strategy director, investment committee, treasury, FP&A model owner.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# 01.05 — Workforce Planning

**Customer proposition:** Connect approved positions, hiring ramps, salary costs and service capacity to financial plans.  
**Accountable user groups:** HR business partner, FP&A, workforce planning lead, budget owner, department manager  
**[CONTROL] Key financial guardrails:** Role-based salary access; effective dates mandatory; vacancies not counted as active employees; position vs person distinguished; local employer costs separate.  
**Sources and object families:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.  
**Reference end-to-end storyline:** Reconcile HR positions/payroll → plan demand & capacity → calculate payroll and ramp → test alternatives → HR+Finance review → approve position plan → send scoped requests / confirm acknowledgement.

## 01.05.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — Positions & workforce baseline.** Screen design mapping to original catalogue features: `Workforce & compensation`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Demand, skills & capacity.** Screen design mapping to original catalogue features: `Workforce & compensation`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — Compensation & personnel cost.** Screen design mapping to original catalogue features: `Workforce & compensation`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Staffing alternatives & review.** Screen design mapping to original catalogue features: `Workforce & compensation`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Workforce & compensation  · `group-5-feature-0`

- **Pain point (source):** Hiring plans do not reconcile to pay, start dates and capacity.
- **Automation (source):** Reconcile FTE, vacancies, pay, benefits, ramp and actuals.
- **AI assistance (source):** Forecast workload and capacity gaps where history supports it. Compare hiring dates, contractors and location scenarios, explaining cost and service trade-offs without deciding individual employment actions.
- **Mapped dashboard designs:** W01, W02, W03, W04, W05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Hiringplannen sluiten niet aan op salaris, startdatum en capaciteit. | FTE, vacatures, salaris, benefits, ramp en actuals aansluiten. | Voorspel werkdruk en capaciteitsgaten waar historie dit ondersteunt. Vergelijk wervingsdatums, contractors en locaties met kosten- en serviceafwegingen zonder individuele personeelsacties te bepalen.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Position-person reconciliation** | Reconcile active and vacant positions, grade, department and payroll snapshot. | Find HRIS conflicts and missing effective dates. | HR data steward resolves conflicts. |
| `C01` | **Vacancy and headcount baseline** | Calculate role-approved FTE and vacancy measures per month. | Explain headcount change with safe aggregates. | HRBP validates baseline. |
| `C01` | **Organisational structure history** | Version role, cost centre and reporting relationships by effective date. | Suggest mapping errors for data steward review. | HR admin approves entity mapping. |
| `C02` | **Workload demand projection** | Forecast service demand with observable drivers and time-aware evaluation. | Predict workload gaps where history supports it. | Operations validates demand model. |
| `C02` | **Skills capacity heatmap** | Compare eligible deployable hours vs demand by skill/location. | Recommend questions for scarce skills without individual ranking. | Functional manager validates capacity policy. |
| `C02` | **Hiring ramp and availability** | Model positions, start dates, training/ramp and working hours. | Compare delays/contractors with cost/capacity implications. | HR/operations approve ramp assumptions. |
| `C03` | **Policy-based payroll cost engine** | Apply base pay, variable comp, benefits and local employer cost policies. | Retrieve approved policy clauses and flag inconsistent assumptions. | Payroll/finance owner signs rates. |
| `C03` | **Merit and benefits modelling** | Compute salary/benefit scenarios with effective dates and aggregate budgets. | Draft risk summary under permitted salary scope. | Compensation owner approves changed assumptions. |
| `C03` | **Payroll to GL alignment** | Reconcile accepted payroll aggregates to GL posted personnel cost. | Explain differences with mapped source rows, protecting employee identities. | Cost controller clears differences. |
| `C04` | **Hiring freeze/contractor alternatives** | Compare staffing mix, timing, demand coverage, cost and cash. | Propose feasible choices subject to policy and capacity. | HR/Finance decide. |
| `C04` | **Position approval workflow** | Track exact-position version and approved budget envelope. | Prepare reviewer brief with evidence and trade-offs. | Authorized manager approves position plan. |
| `C04` | **Controlled HRIS planning handover** | Issue scoped proposals with source/destination acknowledgement. | Summarise outstanding HR confirmation or rejection. | HR operations verifies external outcome. |

**Coverage:** 12 additive proposed feature behaviors across 4 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Reconcile HR positions/payroll → plan demand & capacity → calculate payroll and ramp → test alternatives → HR+Finance review → approve position plan → send scoped requests / confirm acknowledgement.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Reconcile positions | HR / Frontier | Reconciled headcount baseline | `workforce.inputs_validated.v1` |
| Plan cost & capacity | Frontier · workforce | Personnel cost & capacity | `workforce.calculation_prepared.v1` |
| Compare hiring options | HR / FP&A | Reviewed hiring proposal | `workforce.review_completed.v1` |
| Approve positions | Budget owner | Approved position plan | `workforce.version_approved.v1` |
| Hand over plan | HR / planning | Hiring & budget update | `workforce.handoff_confirmed.v1` |

## 01.05.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.05-W01` Workforce Executive Overview | Board | Are people costs and workforce capacity aligned to the plan? | Workforce & compensation |
| `01.05-W02` Hiring & Vacancy Pipeline | Workflow Board | Which approved vacancies are delayed and how does that affect capacity and payroll? | Workforce & compensation |
| `01.05-W03` Compensation & Personnel Cost | Analytical Worksheet | How do grade, salary, benefits, hiring mix and local employer costs drive the financial plan? | Workforce & compensation |
| `01.05-W04` Capacity & Skills Planning | Resource Planning Board | Where will demand exceed the workforce capacity we can actually deploy? | Workforce & compensation |
| `01.05-W05` Workforce Scenarios & Approval | Decision Board | Which headcount and staffing plan provides the best cost/capacity trade-off? | Workforce & compensation |

### Screen 01.05-W01 · Workforce Executive Overview

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** HR director / CFO / workforce FP&A.  
**Decision this screen must enable:** Are people costs and workforce capacity aligned to the plan?  
**Capability links:** `C01 C02 C03`. **Original feature anchors:** Workforce & compensation.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Monthly active FTE vs approved positions with payroll budget bridge and role/location breakdown.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Active FTE | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | approved positions | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | vacancy rate | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | total personnel cost | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | demand-capacity gap | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Monthly active FTE vs approved positions with payroll budget bridge and role/location breakdown. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Org workforce heatmap | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | headcount movements | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | workforce cost mix | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | vacancy reasons | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | upcoming critical hires | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click workforce delta → Headcount Reconciliation Drawer: active vs vacant position, grade, effective date, approved FTE and source count.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click personnel cost → Cost Drivers Modal: salary rates, employer costs, benefits, start dates, currency and salary access policy.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Are people costs and workforce capacity aligned to the plan?”
- **Bounded assistant behavior:** “Why is payroll growing faster than FTE?” → compare grade mix, pay, hires, benefits with permission-safe aggregates.
- **Existing source feature context:** Workforce & compensation. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create workforce planning review; request source correction; open hiring alternative.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Entity/department → approved position → HRIS record → payroll aggregate → plan.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.

#### 7. Modern animation storyboard (specific to this screen)

Animate individual stacked headcount changes while keeping absolute FTE baseline readable. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Protect sensitive small groups; salary not visible to unauthorized roles; count vacancies separately from employees.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Protect sensitive small groups; salary not visible to unauthorized roles; count vacancies separately from employees.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.05-W02 · Hiring & Vacancy Pipeline

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Workflow Board. **Primary persona:** Talent acquisition / HRBP / budget owner.  
**Decision this screen must enable:** Which approved vacancies are delayed and how does that affect capacity and payroll?  
**Capability links:** `C01 C02 C04`. **Original feature anchors:** Workforce & compensation.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Hiring funnel connected to start-date/grade Gantt and planned-versus-actual ramp line.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Open requisitions | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | weighted time-to-fill | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | delayed starts | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | ramp-adjusted FTE | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | salary cost timing | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Hiring funnel connected to start-date/grade Gantt and planned-versus-actual ramp line. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Vacancy ageing table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | request status | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | capacity gap by team | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | scenario alternatives | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | approval tracker | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click position → Position Detail Drawer: requisition, business case, effective start, grade, salary band (role-gated), funding, stage.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Move start date” → Timing Impact Modal: delta to payroll, capacity, work backlog, cash and affected forecasts.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which approved vacancies are delayed and how does that affect capacity and payroll?”
- **Bounded assistant behavior:** “Which hiring delays create material service capacity risks?” → compare observed workload and staffing with caveats.
- **Existing source feature context:** Workforce & compensation. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Draft revised start date, request headcount approval, send to planning on acknowledgement.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Approved position → requisition → candidate/hire (restricted) → payroll and capacity scenario.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.

#### 7. Modern animation storyboard (specific to this screen)

Dragging Gantt bar updates preview only; commit snaps to valid calendar period with transition and diff panel. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Cannot change employee record via dashboard; privacy/HR security; empty HRIS IDs flagged.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Cannot change employee record via dashboard; privacy/HR security; empty HRIS IDs flagged.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.05-W03 · Compensation & Personnel Cost

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Analytical Worksheet. **Primary persona:** HR compensation / finance cost controller.  
**Decision this screen must enable:** How do grade, salary, benefits, hiring mix and local employer costs drive the financial plan?  
**Capability links:** `C03`. **Original feature anchors:** Workforce & compensation.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Compensation waterfall by grade and effective month tied to 12-month payroll projection grid.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Gross pay | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | benefits | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | employer contributions | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | variable comp | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | personnel cost variance | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | cost/FTE | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Compensation waterfall by grade and effective month tied to 12-month payroll projection grid. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Payroll-to-GL reconciliation | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | benefits by region | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | merit increase simulation | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | pay-rate version list | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | employer cost policy table | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click cost spike → Pay Composition Drawer: aggregate components, policy revision, effective date, currency and source document.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click merit scenario → Merit Budget Modal: approved envelope, headcount scope, policy ranges, projected cash/expense and human approval.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “How do grade, salary, benefits, hiring mix and local employer costs drive the financial plan?”
- **Bounded assistant behavior:** “What explains a 7% workforce cost increase with flat FTE?” → check pay/grade/bonus/benefit drivers.
- **Existing source feature context:** Workforce & compensation. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Draft policy scenario; calculate costs; assign compensation review; export aggregate schedule.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** GL personnel account → payroll expense category → HR grade/position cost assumption.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.

#### 7. Modern animation storyboard (specific to this screen)

Waterfall bars expand into stacked components with consistent y-axis and explicit after/before numbers. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Do not expose identifiable pay unless permissioned; missing effective date blocks update; no unsupported pay fairness inference.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Do not expose identifiable pay unless permissioned; missing effective date blocks update; no unsupported pay fairness inference.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.05-W04 · Capacity & Skills Planning

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Resource Planning Board. **Primary persona:** Operations / HR workforce analyst.  
**Decision this screen must enable:** Where will demand exceed the workforce capacity we can actually deploy?  
**Capability links:** `C02 C04`. **Original feature anchors:** Workforce & compensation.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Capacity-demand heatmap by skill × month and line chart for workload versus ramp-adjusted capacity.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Required hours | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | staffed available hours | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | gap by skill | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | utilization | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | service level risk | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Capacity-demand heatmap by skill × month and line chart for workload versus ramp-adjusted capacity. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Skill taxonomy tree | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | location capacity | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | contractor supply | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | recruitment lead-time distributions | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | demand variance | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click red skill cell → Capacity Gap Drawer: calculations, workload drivers, skill requirements, qualified supply and confidence.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click staffing option → Supply Mix Modal: contractor vs hire vs training, ramp delays, total cost and service implications.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Where will demand exceed the workforce capacity we can actually deploy?”
- **Bounded assistant behavior:** “How should we cover the Q2 bottleneck?” → compare staffing alternatives and explain trade-offs without employment decisions.
- **Existing source feature context:** Workforce & compensation. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Propose training/contracting alternative; request capacity verification; push scenario to Finance.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Workload forecast → skill demand → eligible capacity → staffing scenario → cost.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.

#### 7. Modern animation storyboard (specific to this screen)

Heatmap selection gently scales highlighted row and activates related timeline; keep 60fps pan stable. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No attributing individual employee performance from proxy metrics; distinguish workforce demand forecast uncertainty.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No attributing individual employee performance from proxy metrics; distinguish workforce demand forecast uncertainty.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.05-W05 · Workforce Scenarios & Approval

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Decision Board. **Primary persona:** HR + FP&A approver.  
**Decision this screen must enable:** Which headcount and staffing plan provides the best cost/capacity trade-off?  
**Capability links:** `C03 C04`. **Original feature anchors:** Workforce & compensation.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Side-by-side freeze/delay/contract/hire scenarios with cost and staffing coverage charts.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Net FTE change | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | payroll delta | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | service coverage | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | contractor spend | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | approved positions pending | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Side-by-side freeze/delay/contract/hire scenarios with cost and staffing coverage charts. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Position request queue | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | effect-by-entity map | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | policy exceptions | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | approval route | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | finance plan handover | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click proposal → Staffing Decision Drawer: source position, capacity effect, grade/pay policy, alternatives and reviewer notes.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click Approve → Headcount Approval Modal: approved count, entity, exact version, authorised HR/Finance role and external HR confirmation.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which headcount and staffing plan provides the best cost/capacity trade-off?”
- **Bounded assistant behavior:** “What is the cost of a hiring freeze and what demand remains uncovered?” → compare scenario effect with stated assumptions.
- **Existing source feature context:** Workforce & compensation. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Review revised plan; approve exact positions; queue HR requisition (not automatically confirmed); update finance plan on acknowledgement.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Scenario → HR approved plan → position objects → controlled destination → budget and forecast.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** HRIS positions, vacancies, grade/pay policy, approved salary rates, benefits, payroll actuals, workload forecasts, hiring dates.

#### 7. Modern animation storyboard (specific to this screen)

Compare options transition using paired cards; never celebrate staffing reductions or dismissals. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Headcount approval does not change payroll without HR action; changes require explicit effective date and policy check.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Headcount approval does not change payroll without HR action; changes require explicit effective date and policy check.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.05.2 Module-wide review and acceptance gate

**Source completeness:** 4 named capabilities; 1 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Role-based salary access; effective dates mandatory; vacancies not counted as active employees; position vs person distinguished; local employer costs separate.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: HR business partner, FP&A, workforce planning lead, budget owner, department manager.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# 01.06 — Project & CapEx Planning

**Customer proposition:** Allocate capital intelligently, track project costs and forecast delivery, cash and benefit realisation.  
**Accountable user groups:** Capital committee, CFO, PMO, project manager, project finance controller, asset accountant  
**[CONTROL] Key financial guardrails:** Investment approval ≠ capitalization; EAC method explicit; no benefit double count; NPV discount rate and timing stated; approved gate tied to version; asset commissioning separately checked.  
**Sources and object families:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.  
**Reference end-to-end storyline:** Register supported business case → check commitments/resources → calculate EAC, NPV/payback and scenarios → review risk → decide stage gate → handover approved work → track delivery/benefits.

## 01.06.0 Source capabilities and complete feature register

### Existing named capability taxonomy [SOURCE]

- **C01 — Project scope & commitments.** Screen design mapping to original catalogue features: `Project costs & resources`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C02 — Cost-to-complete & resources.** Screen design mapping to original catalogue features: `Project costs & resources`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C03 — CapEx business cases.** Screen design mapping to original catalogue features: `CapEx & investment decisions`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**
- **C04 — Portfolio & investment gates.** Screen design mapping to original catalogue features: `CapEx & investment decisions`. **Mappings are [DESIGN], not source-asserted 1:1 correspondences.**

### Original catalogue features — precise pain point, automation and AI preservation [SOURCE]

#### Project costs & resources  · `group-5-feature-1`

- **Pain point (source):** Project budgets are disconnected from commitments and progress.
- **Automation (source):** Plan project work, people and costs; track commitments and estimate the remaining cost to finish.
- **AI assistance (source):** Read project updates, invoices and time records to identify slippage and missing costs. Suggest revised completion-cost and resource scenarios with the evidence and assumptions visible.
- **Mapped dashboard designs:** C01, C02, C04, C05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Projectbudgetten lopen los van commitments en voortgang. | WBS, resources, milestones, earned value en forecast-to-complete. | Lees projectupdates, facturen en urenregistraties om vertraging en ontbrekende kosten te vinden. Stel eindkosten- en resourcescenario’s voor met zichtbaar bewijs en aannames.

#### CapEx & investment decisions  · `group-5-feature-2`

- **Pain point (source):** Investments are compared using inconsistent assumptions.
- **Automation (source):** Record cash flows, NPV, IRR, gates and portfolio constraints.
- **AI assistance (source):** Extract costs, timing and promised benefits from investment proposals. Challenge weak assumptions and explain the portfolio options returned by financial and optimisation tools.
- **Mapped dashboard designs:** C01, C03, C05. This is a proposed UX mapping; the source feature text is not expanded or silently replaced.
- **NL source terminology:** Investeringen zijn niet op gelijke aannames vergeleken. | Cashflows, NPV, IRR, gates en portfolio-constraints vastleggen. | Extraheer kosten, timing en beloofde baten uit investeringsvoorstellen. Toets zwakke aannames en verklaar portfolio-opties uit financiële en optimalisatietools.

### Additional capability features and behaviors [DESIGN — proposals to fill source gaps]

All rows below are **design proposals**, not additional original feature-catalogue rows nor verified live Frontier tools. They expand the named source capabilities into implementable dashboard functionality. The authoritative original automation/AI wording is in the preceding source register.

| Source capability | Proposed feature | Automation / calculable behavior | AI-assisted behavior | Human control |
|---|---|---|---|---|
| `C01` | **Project baseline and WBS** | Define project scope, effective budget and work breakdown with versioned cost codes. | Extract proposed scope/costs from documents for owner review. | PMO/project sponsor confirms WBS. |
| `C01` | **Commitment register** | Track approved PO, open commitments, invoices and actuals separately. | Suggest missing commitments from vendor/project evidence. | Project controller reviews source links. |
| `C01` | **Milestone and dependency control** | Version schedule/deliverables, contract terms and dependencies. | Flag project documents that signal slippage. | Project manager approves schedule changes. |
| `C02` | **Estimate to complete calculation** | Calculate ETC/EAC with declared estimate method and commitments treatment. | Summarise possible drivers of completion-cost change. | Cost engineer/controller validates estimate. |
| `C02` | **Resource conflict management** | Calculate availability of people/assets per program and schedule. | Suggest feasible alternatives with constraint summary. | PMO/resource owner approves plan. |
| `C02` | **Cost change review workflow** | Track change request, revised EAC, affected baseline and evidence. | Draft vendor/PMO questions from contract/progress data. | Investment authority signs material change. |
| `C03` | **Document-linked business case** | Capture signed forecasts, benefits, risk assumptions and versioned evidence. | Shared OCR/RAG extracts cost/benefit claims for specialist review. | Sponsor/FP&A approves business case. |
| `C03` | **Discounted cashflow appraisal** | Compute NPV/IRR/payback with auditable rates, time series and policy. | Explain scenario drivers and missing model assumptions. | Investment analyst verifies calculations. |
| `C03` | **Funding and asset impact** | Model project cash phasing and commissioning assumptions. | Draft finance impact brief with accounting questions. | Treasury/asset accountant approve policies. |
| `C04` | **Portfolio optimisation** | Compare constrained funded portfolios and dependencies. | Explain solver option and binding constraints, not auto-decide investments. | Investment committee selects option. |
| `C04` | **Capital stage-gate approvals** | Tie each authorization to exact scope, cost, funding, owner and gate. | Prepare cited reviewer pack and unresolved risk list. | Authorized investment committee decides. |
| `C04` | **Benefit realisation tracker** | Measure approved outcomes and benefit owner accountability. | Detect deviation vs business case and draft follow-up. | Finance verifies benefits and closes case. |

**Coverage:** 12 additive proposed feature behaviors across 4 source capabilities. These are designed to be reachable through the five dashboard screens and shared overlays; a future module-feature matrix should also record target widget IDs and backend status.

### Proposed end-to-end dashboard journey [DESIGN]

Register supported business case → check commitments/resources → calculate EAC, NPV/payback and scenarios → review risk → decide stage gate → handover approved work → track delivery/benefits.

### Reference process steps and handover events [SOURCE / design contracts]

| Step | Process responsibility | Intended output | Proposed event name |
|---|---|---|---|
| Support business case | Project / Frontier | Project baseline | `investment.inputs_validated.v1` |
| Calculate value & capacity | Frontier · investment | Portfolio options | `investment.calculation_prepared.v1` |
| Review risk & change | Project / FP&A | Reviewed business case | `investment.review_completed.v1` |
| Approve stage gate | Investment committee | Investment decision | `investment.version_approved.v1` |
| Track delivery & benefits | Projects / fixed assets | Project & asset handoff | `investment.handoff_confirmed.v1` |

## 01.06.1 Dashboard screen inventory

| Screen | Type | Key decision | Feature anchor |
|---|---|---|---|
| `01.06-C01` CapEx Portfolio Overview | Board | Which investment proposals and ongoing commitments consume the capital envelope? | Project costs & resources; CapEx & investment decisions |
| `01.06-C02` Project Cost & Delivery Performance | Project Performance Board | Which projects are deviating from schedule, forecast cost or commitments? | Project costs & resources |
| `01.06-C03` Investment Appraisal & Business Cases | Investment Worksheet | Is a proposal economically attractive with defensible cashflows and benefits? | CapEx & investment decisions |
| `01.06-C04` Project Resources & Dependencies | Capacity Board | Can approved projects be delivered with the people, equipment and procurement lead times available? | Project costs & resources |
| `01.06-C05` CapEx Cashflow, Assets & Benefits | Finance Monitoring Board | When does capital spending become cash outflow, asset recognition and realised benefits? | Project costs & resources; CapEx & investment decisions |

### Screen 01.06-C01 · CapEx Portfolio Overview

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Board. **Primary persona:** CFO / investment committee.  
**Decision this screen must enable:** Which investment proposals and ongoing commitments consume the capital envelope?  
**Capability links:** `C01 C03 C04`. **Original feature anchors:** Project costs & resources; CapEx & investment decisions.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Investment portfolio bubble plot (capital required vs value, size=total cost, colour=stage gate) and capital allocation treemap.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Approved CapEx | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | committed/not yet spent | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | available envelope | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | projects at risk | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | expected portfolio NPV | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Investment portfolio bubble plot (capital required vs value, size=total cost, colour=stage gate) and capital allocation treemap. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Projects stage gate funnel | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | spend by asset class | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | funding constraints | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | priority ranking | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | approved vs draft plan | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click bubble → Portfolio Investment Drawer: project version, dependencies, capital profile, stage gate, sponsor and financial assumptions.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click funding breach → Envelope Modal: available funding by year/entity, committed cash flows and feasible reprioritisations.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which investment proposals and ongoing commitments consume the capital envelope?”
- **Bounded assistant behavior:** “Which projects should be challenged under a tighter cash ceiling?” → compare options and evidence, not an automatic veto.
- **Existing source feature context:** Project costs & resources; CapEx & investment decisions. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create investment committee case; request evidence; propose portfolio reallocation.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Portfolio → project → gate → approved budget → commitments and cash.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.

#### 7. Modern animation storyboard (specific to this screen)

Bubble expands into detailed card with shared-element transition; keep portfolio positions stable on selection. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No double counting approved vs committed; planned funding and spent cash must use consistent units and dates.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No double counting approved vs committed; planned funding and spent cash must use consistent units and dates.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.06-C02 · Project Cost & Delivery Performance

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Project Performance Board. **Primary persona:** PMO / project controller.  
**Decision this screen must enable:** Which projects are deviating from schedule, forecast cost or commitments?  
**Capability links:** `C01 C02`. **Original feature anchors:** Project costs & resources.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Cost S-curve (baseline/planned/actual/EAC) aligned with milestone Gantt and contract commitments.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Approved baseline | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | AC | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | committed cost | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | ETC | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | EAC | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | schedule slip | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 07 | forecast-at-completion variance | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Cost S-curve (baseline/planned/actual/EAC) aligned with milestone Gantt and contract commitments. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Work breakdown structure | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | purchase order register | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | EAC assumptions | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | progress reports | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | schedule risk board | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click EAC change → Cost-to-Complete Drawer: AC, open commitments, uncommitted ETC, chosen EAC formula, evidence and confidence.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click delay milestone → Project Issue Modal: revised finish, cost/cash effect, impacted dependencies, owner decision.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Which projects are deviating from schedule, forecast cost or commitments?”
- **Bounded assistant behavior:** “Why did EAC rise?” → read invoices, timesheets, vendor notices and progress reports; identify evidence gaps.
- **Existing source feature context:** Project costs & resources. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Open cost exception; submit baseline change request; link to project stage gate.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Project → WBS → package → PO/invoice → posted cost → cost-to-complete estimate.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.

#### 7. Modern animation storyboard (specific to this screen)

S-curve point selection highlights matching Gantt milestone; changing projected finish morphs only forecast series. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Unknown progress cannot be set to 100%; ETC approach disclosed; asset capitalization remains separate.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Unknown progress cannot be set to 100%; ETC approach disclosed; asset capitalization remains separate.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.06-C03 · Investment Appraisal & Business Cases

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Investment Worksheet. **Primary persona:** FP&A investment analyst / sponsor.  
**Decision this screen must enable:** Is a proposal economically attractive with defensible cashflows and benefits?  
**Capability links:** `C03 C04`. **Original feature anchors:** CapEx & investment decisions.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Cashflow chart showing upfront spend, operating savings/revenue, terminal value and discounted outcome.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | NPV | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | IRR (if well-defined) | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | discounted payback | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | cash peak | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | benefit confidence | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 06 | hurdle-rate spread | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Cashflow chart showing upfront spend, operating savings/revenue, terminal value and discounted outcome. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Assumption ledger | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | comparison of business cases | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | discount-rate sensitivity | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | benefits evidence register | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | investment decision notes | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click cashflow line → Business Case Source Drawer: benefit contract, schedule assumption, tax/FX treatment, discount method and claimant.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Submit appraisal” → Investment Case Modal: signed cashflows, horizon, discount rate, missing assumptions, qualitative risks and reviewer.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Is a proposal economically attractive with defensible cashflows and benefits?”
- **Bounded assistant behavior:** “Which benefits are unsupported by contracts or historical evidence?” → extract claims and flag assumptions.
- **Existing source feature context:** CapEx & investment decisions. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Validate business case; run sensitivity; attach cost/risk narrative; submit to committee.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Proposal document → claims/cost flows → deterministic NPV/IRR calculation → approval decision.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.

#### 7. Modern animation storyboard (specific to this screen)

NPV sensitivity surface transitions with stable baseline guide; uncertainty visibly distinguished from arithmetic. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** IRR multiple roots or no real solution displayed explicitly; avoid treating approval as proof benefits will materialise.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: IRR multiple roots or no real solution displayed explicitly; avoid treating approval as proof benefits will materialise.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.06-C04 · Project Resources & Dependencies

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Capacity Board. **Primary persona:** PMO / resource manager / HRBP.  
**Decision this screen must enable:** Can approved projects be delivered with the people, equipment and procurement lead times available?  
**Capability links:** `C01 C02`. **Original feature anchors:** Project costs & resources.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Cross-project resource heatmap with critical-path/dependency timeline and utilisation bands.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | Committed resource hours | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | available capacity | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | schedule conflicts | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | contractor cost | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | dependency criticality | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Cross-project resource heatmap with critical-path/dependency timeline and utilisation bands. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Resource calendar | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | purchase lead-time tracker | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | capacity scenario table | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | conflicting milestones | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | availability/source notes | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click conflict → Resource Conflict Drawer: affected projects, roles, skill requirement, dates and feasible shifts.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Reschedule” → Schedule Alternatives Modal: proposed milestones, finance impact, dependencies and sign-off.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “Can approved projects be delivered with the people, equipment and procurement lead times available?”
- **Bounded assistant behavior:** “Which schedule shifts resolve the bottleneck without breaching funding limits?” → compare constrained alternatives.
- **Existing source feature context:** Project costs & resources. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Propose project reschedule; assign procurement escalation; request HR capacity review.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Program → project → task → resource/skill → constrained schedule → cost.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.

#### 7. Modern animation storyboard (specific to this screen)

On shifting milestone use guided path animation on same Gantt row; retain original baseline line. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** No invisible over-allocation; procurement lead times cannot be assumed zero; target plan remains versioned.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: No invisible over-allocation; procurement lead times cannot be assumed zero; target plan remains versioned.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

### Screen 01.06-C05 · CapEx Cashflow, Assets & Benefits

**Status:** `[DESIGN]` detailed screen proposal. **Type:** Finance Monitoring Board. **Primary persona:** Finance controller / asset accountant / project sponsor.  
**Decision this screen must enable:** When does capital spending become cash outflow, asset recognition and realised benefits?  
**Capability links:** `C02 C03 C04`. **Original feature anchors:** Project costs & resources; CapEx & investment decisions.

#### 1. Default view and layout (desktop 12-column)

- **Top title/ribbon:** human-readable screen name, ownership, source freshness and the exact scenario/version state. `Explain this` and `View process` available but secondary to the primary action.
- **KPI row (four first cards at 3 columns; any extras in compact next row):** each tile supports a metric-definition popover, source freshness, comparable baseline and evidence drillthrough. No unlabeled red/green status.
- **Hero (8 columns):** Linked timeline: PO commitment → payment forecast → commissioning → depreciation → benefit-realisation curve.
- **Decision rail (4 columns):** open, role-authorized review objects with named owner, due date, control status and an appropriate next action. If no approved action is available, show read-only evidence instead.
- **Middle row (6 + 6 columns):** two of the supporting components below; each gets an inspect/drill link instead of squeezing all records into default view.
- **Bottom (12 columns):** supporting evidence/workflow grid with version, owner, current state, exceptions and navigation to canonical finance objects. Large data grids belong on `Worksheet` view, not forced into tiny chart cards.

#### 2. KPI cards and calculation definitions to agree with the customer

| # | Widget / measure | Finance contract / acceptance check |
|---:|---|---|
| 01 | CapEx phasing | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 02 | forecast cash requirement | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 03 | commissioned assets | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 04 | estimated depreciation | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |
| 05 | realised vs promised benefit | For this metric require owner-approved formula/denominator, period, unit, source and comparative version. |

Each KPI must indicate *Actual / Budget / Forecast / Scenario*, whether it is approved or draft, and use a named metric definition. Missing data stays missing. Finance formula examples are provided in the cross-domain KPI dictionary in Appendix D, not silently assumed from a marketing demo.

#### 3. Visual components and composition

| Widget | Exact content to design | Expected interaction |
|---|---|---|
| `HERO` | Linked timeline: PO commitment → payment forecast → commissioning → depreciation → benefit-realisation curve. | Hover/click/crosshair + source marker + `OV01`. |
| 01 | Asset handover checklist | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 02 | committed vs paid breakdown | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 03 | benefit owner scorecard | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 04 | funding bridge | Click, keyboard selection, export source and `OV01` lineage as allowed. |
| 05 | reconciliation to GL | Click, keyboard selection, export source and `OV01` lineage as allowed. |

**Visual density rule:** show at most the most important comparison plus two supporting explanations in the default viewport. More dimensions live behind tabs/filters/drilldowns. Each chart needs visible axis units, legend, selection state, empty/unknown state and explanatory source metadata.

#### 4. Pop-ups / drawers — concrete behavior

**Popup A — analytical inspection [drawer]:** Click commissioning → Asset Readiness Drawer: evidence of in-service date, asset class, useful life policy, cost and reviewer.

Fields that must be inspectable: selected object ID + reporting period; source version/cutoff; calculation and mapping status; evidence or supporting document; accountable person; `Open in full view`, `Export cited evidence`, `Close`. When value is missing, the drawer identifies the missing source rather than showing zero.

**Popup B — bounded decision or what-if [modal]:** Click “Confirm benefits” → Benefit Validation Modal: original business case, actual measurement, control period, owner and qualified reviewer.

Modal footer states the proposed action and **does not** claim successful processing before an explicit response. Display scope, old/new value or version, effect, approver, validation checks and exact destination. Buttons: `Cancel`, appropriate `Save draft` / `Request review` / `Submit for approval` (not generic `Apply`), with disabled reason when blocked.

**Micro-popover:** click selected KPI/legend/edge label to show exact definition, period/currency, source and `Go to lineage`. This lightweight help must not duplicate the full analytical drawer.

#### 5. Automation, AI and agent interaction

- **AI entry question (suggested):** “When does capital spending become cash outflow, asset recognition and realised benefits?”
- **Bounded assistant behavior:** “Which projects have delayed benefits and how does that change value?” → cite project progress and source financials.
- **Existing source feature context:** Project costs & resources; CapEx & investment decisions. The AI should only claim numerical results calculated by validated tools; retrieval excerpts should have document/page references; hypotheses must be separated from confirmed facts.
- **Human-facing action:** Create asset-ready task; review capitalisation proposal; schedule benefit check; transfer controlled forecast.
- **Response format:** `Finding → validated source / formula → materiality → competing explanation/uncertainty → proposed owner action → missing evidence → reviewer authority`.
- **Failure route:** unavailable/incomplete data or unauthorized records produce a visible exception and an explicitly scoped request, never invented answers.

#### 6. Workflow, drill-through and integration touchpoints

- **Drill path:** Approved CapEx version → PO/invoice → cash settlement → in-service asset → depreciation/benefit record.
- **Authorized workflow:** open a task/decision case with immutable object reference; route to named owner; require appropriate SoD/authority; do not claim external success until acknowledgement.
- **Cross-module handover:** preserve period/entity/currency/version and `decision_case_id` if this screen links to 01.01–01.06; do not reset context or duplicate backend objects.
- **Data inputs:** Project baseline, schedule/milestones, POs/commitments, posted cost, resource plans, proposal documents, asset register, expected cashflow/benefits.

#### 7. Modern animation storyboard (specific to this screen)

Connect milestones through 90° orthogonal edge labels; avoid animated cash totals that imply settled status prematurely. Motion must not imply that an unapproved plan is published. Prefer 120–300ms micro/panel transitions and up to 420ms chart remapping. For full architecture transitions use the shared graph specification (~420–600ms). On reduced-motion devices preserve selected state without spatial travel.

#### 8. Responsiveness and challenging states

- **Desktop:** main hero above fold; decision rail to the right; all interactive labels legible at normal zoom.
- **Tablet:** 8/4 split becomes 12/12; decision rail appears after the hero; avoid nested horizontal scrolling grids.
- **Mobile:** title, key 2 KPIs, a single focus chart, a `More metrics` horizontal access pattern, action queue and expandable detail; clicked items open a bottom sheet with discrete tabs. No 47% diagram Fit default.
- **Edge / guard:** Investment approval ≠ capex journal; depreciation determined by approved local policy, not AI; cash confirmation from actual source.
- **Accessibility:** keyboard access to all data points; chart tabular alternative; focus management; legend signals not color-only.

#### 9. Acceptance tests for this particular screen

- [ ] With a seeded **synthetic** data fixture, all shown KPIs reconcile to deterministic independent calculations and carry correct unit, version and source.
- [ ] Clicking every chart region opens the correct selected object, keeps filters and exposes the drill route described above.
- [ ] Both popup paths show permitted fields, correct review authority, source trace and stale-state handling; opening/closing restores focus.
- [ ] AI response uses allowed evidence and tools, exposes uncertainty and cannot mutate approved finance values through narration.
- [ ] Explicitly test: Investment approval ≠ capex journal; depreciation determined by approved local policy, not AI; cash confirmation from actual source.
- [ ] Test visual layout at 1440, 1280, 768, 390 and 320 px; no clipped numbers, unreadable legends, overlapping popups or layout-shift during animation.

## 01.06.2 Module-wide review and acceptance gate

**Source completeness:** 4 named capabilities; 2 original fully described features. **This document contains five independently specified screens; those screens are new design proposals and do not close underlying implementation gaps.**

**Finance review [mandatory]**
- [ ] Investment approval ≠ capitalization; EAC method explicit; no benefit double count; NPV discount rate and timing stated; approved gate tied to version; asset commissioning separately checked.
- [ ] Review the financial calculation basis, source hierarchy, period/currency consistency and exact approval version.
- [ ] User acceptance for CFO/FP&A plus the named specialised owners: Capital committee, CFO, PMO, project manager, project finance controller, asset accountant.

**Architecture review [mandatory]**
- [ ] Verify current Frontier repository entities/fields against Page 4, explicitly classify existing/proposed and avoid duplicate shared services.
- [ ] Confirm source adapters, workspace surfaces, API contracts, document/ML services, retries and external acknowledgements individually.
- [ ] Ensure dashboards share canonical metrics/objects and reuse one finance store; do not create per-feature database clones.

**AI/model review [mandatory]**
- [ ] Evaluate retrieval grounding, numerical checks, scenario solver feasibility or temporal backtests as appropriate.
- [ ] Human retains authority on irreversible decisions; the assistant explains and drafts.

**UX review [mandatory]**
- [ ] Each screen has differentiated layout, deliberate density, source popovers, meaningful drill-down, review workflow and reduced-motion fallback.
- [ ] Five screens tested individually and as a complete submodule; resolve P0 defects **before** moving to next module.

**Decision:** `DESIGN SPECIFIED / IMPLEMENTATION NOT VERIFIED / FINANCE OWNER VALIDATION REQUIRED`.

---

# C. Shared interaction journeys — animations, dialogs and process consistency

## C1. Six end-to-end prototype journeys to demonstrate

1. **Budgeting:** CFO sees target overshoot → gap inspection → driver comparison → budget submission review → approves exact version → separate publication pending → acknowledged baseline → monitoring case. Use `B01→B03→B04→B05` with the same budget version identity and visible control gates.
2. **Forecasting:** source freshness issue → baseline vs ML candidate test → model owner selects or keeps baseline → FP&A override review → approved release → later drift case. Use `F02→F03→F04→F05` with temporal cutoffs, no leakage and separate model/outlook approval.
3. **Performance:** EBITDA variance → waterfall → root-cause source rows and contract excerpt → competing hypotheses → management commentary → owned action → verified result. Use `P01→P02→P03→P05` with exact reconciled actuals.
4. **Scenarios:** CFO natural-language question → explicit driver set → sensitivity + feasibility → options scatter → chosen proposal → human reviewed decision pack → controlled budget/workforce/CapEx handover. Use `S01→S02→S03→S04→S05`; AI suggests questions, calculation tools produce numbers.
5. **Workforce:** headcount gap → hiring pipeline → payroll/capacity trade-off → approved staffing plan → HR system request pending/accepted. Use `W01→W02→W04→W05`, payroll data role-gated.
6. **Project/CapEx:** investment proposal → business-case document claim → NPV, cash and capacity → project cost/EAC → committee gate → asset handover and benefits review. Use `C01→C03→C02→C04→C05`; investment approval never automatically capitalises fixed assets.

## C2. Required pop-up interactions and animation narrative by user action

| User action | Visible start | Animated transition | Result view | Technical/control check |
|---|---|---|---|---|
| Click KPI | KPI label, small value card | Selected card outline + shared heading transition | Drawer with formula + evidence | Source/version scope preserved |
| Click bridge bar | Bar in reconciled waterfall | Selected bar expands with anchored total points | Source breakdown and invoice/journal links | Bridge residual validated |
| Click Forecast model | Leaderboard row | Reordering only if metric sort changes | Model Card Modal | Folds/cutoffs and model status shown |
| Click AI insight | Source-linked claim card | Evidence panel softly reveals sections | Facts vs inference + cited documents | Retrieval permissions, no unsupported claims |
| Edit driver | Spreadsheet cell | Local edit state, immediate textual delta | Scenario preview drawer; no committed write | New version, unit check, authority |
| Send for approval | Review action | Modal, no celebratory motion | Version-bound decision gate | SoD, exact hash, no unresolved blockers |
| Confirm publication | Submission state | Status updates only after explicit ack | Published/unknown/rejected status | External ack ID, idempotency |
| Switch L1→L2 | Capability overview node | Parent system container morphs open | Services and shared finance objects | Stable IDs, new edges labeled, no duplication |
| Switch L2→L3 | One shared system and services | Services remain anchors, new technical nodes appear | Data store, OCR, RAG, AI, commands/events | Distinct implementation status and contracts |
| Mobile graph click | Focus graph node | Short camera centering or instant reduced-motion | Bottom sheet with readable details | Avoid 40–60% default text scale |

## C3. Specific finance-driven animations NOT to create

- Do not animate cashflow from bank balance to projected settlement as if real money moved.
- Do not animate an approval status to green until server-side authority and exact payload/version are confirmed.
- Do not animate a generated narrative with fake typing if it may be mistaken for live tool execution in this website explainer.
- Do not allow moving bars or smoothing curves to hide negative periods, residuals or confidence intervals.
- Do not use red/green pulses as the sole indication of risk, including for color-blind users.
- Do not show OCR, RAG or SHAP as working models unless the actual executable dependency and evaluation are identified.

## C4. Domain-specific analytical AI components, shared once

| Shared conceptual component | Which screens need it? | Correct role | Status basis / restrictions |
|---|---|---|---|
| Financial semantic/KPI registry | All 31 screens | Defines canonical metrics, grain, joins, comparable scenarios and signs | Must be validated for source mappings |
| Data validation/reconciliation service | Budgeting, Performance, Forecast, Workforce, CapEx | Blocks bad source periods/mappings and computes accepted snapshots | Existing platform groundwork ≠ all specialised controls implemented |
| Planning calculation engine | B03/B04, F02/F04, S02–S04, W03/W05, C02/C03/C05 | Deterministic finance calculations and versioned plans | Budget/scenario-specific scope proposed until verified |
| Forecasting ML model service | F01–F05, B03/B04 optional, W04 optional | Out-of-time forecasts and bias/interval evaluation | Model families and training pipeline require validation; SHAP/MLflow not presumed live |
| Document ingestion / optional OCR | B03/B04, P03, S02, W03, C02/C03/C05 | Parse accepted documents into cited fields and text | Shared pipeline, not one OCR instance per submodule |
| RAG/evidence retrieval | B04, P03/P05, F02/F04, S02/S05, C03 | Quote accessible evidence with page/source refs | RAG supports claims, never independently approves figures |
| Review briefing agent | B04, F04, P05, S05, W05, C03 | Draft explanation/review pack with source trace and policy limits | Restricted and reviewable; no immutable finance object mutation |
| Authority / SoD / audit service | Approval, model release, HR plan, capital decisions | Enforce human authority and record decisions | Shared component; scoped policies by domain |
| External adapters/acknowledgement | B05, F05, W05, S05, C05 | Transfer an approved version or reviewed action and verify destination state | Illustrative until customer adapters confirmed |

---

# D. KPI definitions and analytic validation catalogue

These are reference formulas or design contracts for finance-owner review; the website must **not** silently assert them as the customer's configured accounting policy. For every metric, record `metric_id`, exact numerator/denominator, financial grain, treatment of signs/FX, owner, source, accepted version, missing-data logic, and rounding.

| Metric | Proposed formula or contract | Important caveat |
|---|---|---|
| Budget-to-actual variance | `actual − approved_budget` at matched entity/account/period/currency | Favorability depends on account class; show absolute and % only when valid denominator |
| Budget variance % | `(actual − approved_budget) / abs(approved_budget)` ×100 | If denominator zero/missing, show N/A not infinite or 0 |
| EBITDA | Approved financial metric definition / mapped account bridge | Reconcile corporate vs management views, don't assume IFRS label fits every entity |
| Budget submission completion | `submitted_required_scopes / required_scopes` with optional meaningful weighting | Missing owner vs non-required scope differs |
| Forecast signed bias | `mean(forecast − actual)` with sign explicitly documented | Bias direction must be consistent across metrics/units |
| MAE | `mean(abs(actual − forecast))` | Interpret by grain and horizon |
| WAPE | `sum(abs(error)) / sum(abs(actual))` ×100 | Undefined/unstable when actual denominator zero or very small; no one metric is universal |
| Interval coverage | Share of realised values within model interval, per horizon | Compare to target confidence and interval width; assess calibration |
| Driver contribution | Accounting formula / validated model attribution by period | SHAP-style explanation ≠ causality; contributions may not perfectly reconcile without model baseline term |
| FTE | Sum of active position fractions by approved rules and effective date | Vacant positions separate; treatment of leave/contractors config-specific |
| Vacancy rate | Vacant approved positions / total approved positions | Avoid HR personal data leakage and denominator inconsistencies |
| Personnel cost/FTE | Accepted aggregate cost / effective FTE for same scope/period | Can distort part-time/ramp and grade mix; show definition |
| Required capacity gap | Demand hours − deployable qualified supply hours | Skill, roster, utilization and leave policy explicit |
| Actual project cost (AC) | Posted/accepted project cost at agreed project WBS grain | Commitments not identical to paid actuals |
| ETC / EAC | Chosen estimate-to-complete method; typical `EAC = AC + ETC` | Method and committed/uncommitted costs explicit; no double counting |
| CV / SV | For earned-value contexts: `EV−AC` and `EV−PV` | EV metrics require validated earned value; not applicable to every project |
| NPV | Sum of discounted, correctly timed after-policy net cashflows | Discount/currency/tax/capex timing, terminal value and horizon reviewed |
| IRR | Rate(s) causing NPV=0, if solution meaningful | Multiple/no IRR possible; show warning and NPV alternative |
| Cash headroom | Available cash + committed facilities − required reserve/floor per approved rules | Facility use conditions and availability matter; do not infer from GL cash alone |
| Scenario feasibility | All hard constraints satisfied under specified run assumptions | An unfeasible scenario has no valid “best” allocation |
| Realized benefits | Baseline-vs-observed outcome under an approved measurement policy | Attribution and causality may be uncertain; no savings claim merely from model recommendation |

---

# E. Implementation instructions for Claude and review gates

## E1. Hierarchy: preserve module/feature/architecture source of truth

1. Read current website V48 and its embedded catalogue, then source architecture Page 4 and the relevant module V41 handoff; do not use memory of prior mockups as the sole source.
2. Tag every feature as `[SOURCE]` (exact text), `[DESIGN]` (screen specification), `[PROPOSED TECH]` or `[IMPLEMENTED—VERIFIED]` with code path/commit. Avoid silent status changes.
3. Build one **shared** canonical metric/graph/object registry and one reusable dashboard shell, but vary the screen body/analysis according to its finance question. Shared stores/services exist once and link to multiple capabilities.
4. Use clickable popovers, drawers and full-screen modals for actual interaction detail; avoid nesting 4+ levels of little cards. Keep source lineages and implementation status obvious.
5. Every dashboard needs a meaningful source-linked user journey, finance control, AI boundary, data gap state and responsive/reduced-motion behavior. The 30 detailed specs above are mandatory starting designs, not a generic template list.
6. In the *customer-facing explainer HTML*, simulate only clearly labelled fixtures. Do not wire mock buttons to imply actual bank/ERP/HR posting. In a later production tool, actions require separate integration contracts, permissions, audit and idempotency.
7. Map each dashboard to the 28 named capabilities and 14 original feature rows; expand catalog coverage only through explicit review and source versioning. The separate 26 engineering modules/272 requirements remain a **different taxonomy**.

## E2. Acceptance gate per screen (after EACH screen, then each submodule)

- [ ] **Feature completeness:** every source-identified feature assigned to screen(s) and linked to at least one applicable named capability. No source feature altered or dropped.
- [ ] **Finance correctness:** reconciliation, authoritative source, dates, financial sign/scale, aggregation, actual/target/forecast distinction, version and human control.
- [ ] **AI correctness:** independent calculators for money; evidence evaluation for RAG; temporal backtesting for ML; policy and authorization bounded agent outputs.
- [ ] **UX/readability:** CFO can understand default screen; technical detail in inspector; no microfont or overlapping elements; chart shows meaningful finance relationship.
- [ ] **Visual/motion quality:** deliberate, differentiated 12-column hierarchy; matching UI tokens; interactions smooth/interruptible; no false implication of completed action; reduced-motion verified.
- [ ] **Interaction realism:** all clickable elements have a described visible response; popovers, drawers and modals can close and preserve context/focus.
- [ ] **Traceability:** exact named capability + feature → widget → data object → process step/gate → AI/tool service → acceptance test.
- [ ] **Mobile:** 390/320px accessible, no horizontal overflow except deliberate graph/worksheet pan; bottom-sheet content reachable.
- [ ] **Source backing:** claims of existing code trace to repo commit/path; external vendor pages illustrate patterns, not Frontier availability.
- [ ] **Review:** finance owner, product design, AI/technical architect and accessibility sign off independent checks. Close P0 before next submodule.

## E3. Quality scoring — 100-point rubric, no self-awarded 10/10

| Area | Points | Evidence needed |
|---|---:|---|
| Feature fidelity and complete original catalogue mapping | 15 | Named-feature checklist, exact originals preserved |
| Finance logic and controls | 20 | Deterministic numerical fixtures, reconcile, explicit approval gates |
| Dashboard decisions and analytic value | 15 | Tested role/task, valid KPIs and meaningful exceptions |
| Visual hierarchy and readability | 15 | Screenshots at 1440/768/390/320; readable labels, no overlap |
| Modern animations and popups | 10 | Interaction recordings/QA: motion purposeful, accessible and stable |
| AI value and model/retrieval evaluation | 10 | Grounded prompt fixtures and evaluation, no invented claims |
| Architecture/data integration fidelity | 10 | Source IDs/refs, shared components reused, explicit proposed tech |
| Workflow and cross-module traceability | 5 | End-to-end process example and immutable decision chain |

Threshold for **design-ready**: ≥90 AND **no P0 issue** AND specialist review documented. Scores are a proposed evaluation rubric, **not** measured quality or a substitute for actual customer usability tests.

## E4. Build order

- **Phase 0 · Inventory and single-source registry:** reconcile V48 catalogue, feature names, source handoffs, business object IDs, design status, and Page 4 tech status.
- **Phase 1 · Shared design system:** KPI row, financial context ribbon, charts/worksheets, decision rail, popover/drawer/modal, empty/error/accessibility, animation tokens.
- **Phase 2 · Signature journey:** P02 Flux & Variance → P03 Root Cause → F01 Rolling Forecast → S04 Strategic Options → B04 Budget Approval. Prove context retention/source/version/control before scaling screen count.
- **Phase 3 · Complete Budgeting (5 screens):** current richest capability catalogue; validate process with FP&A.
- **Phase 4 · Forecasting and Scenarios (10 screens):** model evaluation, scenario constraints, approval versions.
- **Phase 5 · Workforce and CapEx (10 screens):** sensitive employee access, capital gates and financial handovers.
- **Phase 6 · Performance (remaining 3 screens):** complete scorecard, benchmarking, action tracker around already-proven root cause journey.
- **Phase 7 · Cross-screen QA and EN/NL wording:** seeded fixture values, doc evidence, reviewer acceptance, mobile and reduced-motion, no unsupported feature-availability claims.

## E5. Explicit source provenance and external comparison

**Project sources:**

- `FRONTIER_FINANCE_MODULE_MAP_V48.html` — most recent available customer-facing website and reference process visualizations.
- `FRONTIER_FINANCE_CLAUDE_DOMAIN_01_PLANNING_PERFORMANCE_V41.zip` — detailed V40 source feature, named capability and reference process handoffs for six submodules; feature text reproduced above.
- `FRONTIER_FINANCE_PROCESSEN_ONDERZOEK_EN_BOUW(1).md` — original process and feature research content, includes AI playbooks, model quality, finance ontology.
- `FRONTIER_FINANCE_TECHNISCHE_PROCESLOGICA(1).md` — guards, financial handover rules and technical conditional design nodes.
- `FRONTIER_FINANCE_ARCHITECTURE_SOURCE_MANIFEST_V40.json` — snapshot of platform stack and implementations/proposals; recheck repository for current claims.

**External product/documentation references, consulted for UX patterns and capability breadth (not assertions of Frontier implementation):**

- Oracle Cloud EPM Planning overview and integrated modules: https://www.oracle.com/performance-management/planning/
- Oracle Planning Modules / Strategic Modeling: https://docs.oracle.com/en/cloud/saas/planning-budgeting-cloud/epbca/about_opbcs_cloud_serv_enterprise.html
- Anaplan UX Boards vs Worksheets vs Reports: https://help.anaplan.com/use-apps-and-pages-in-the-user-experience-62d32edc-7728-4588-9a63-8c7bbd15134d
- Anaplan Board vs Worksheet choice: https://help.anaplan.com/worksheet-or-board-e080869d-92fe-4142-8755-e8deb2196819
- Motion / Carbon / W3C / React Flow sources in section A6.

## E6. Important unbuilt extension modules (not counted in six)

`01.07 Integrated Financial Statements` and `01.08 Long-Range Planning` were proposed after the Anaplan gap review, **not canonically part of the 52-submodule V48 taxonomy**. If approved, add separate decision records, feature maps, financial data contracts and dashboard designs; do not quietly renumber the existing six or claim the current 30 include them. Their candidate dashboards: integrated three-statement bridge, cash/debt balancing, long-range assumptions, 5–10-year strategic value/capacity and funding plan, scenario-linked board decision pack.

---

# F. Completeness and handoff audit

All six canonical submodules appear; all 28 source named capabilities and 14 source feature rows are captured with pain/automation/AI text. Each of 30 screens contains: persona, decision question, capability/feature anchor, KPI set, hero visualization, supporting widgets, dedicated popup A/B, AI assist prompt/behavior, action, drillthrough, animation, edge/control, responsiveness and acceptance tests. No source feature should be silently dropped in later implementation. Original strings are from the accompanying project artifacts; all page UX choices not explicitly found there are **design proposals** requiring finance owner validation.

**Final status:** `DESIGN BLUEPRINT / NOT AN IMPLEMENTED PRODUCT / ALL SIX MODULES STILL NEED FINANCE SIGNOFF`.