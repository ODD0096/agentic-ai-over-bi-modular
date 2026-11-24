# Frontier Finance — M7 Scenario & Decision Intelligence
## GTM storyline + visual deck brief · 22 November 2026

**Status:** Product vision & planned integration; not General Availability, not financial validation. This is the slide narrative for the **12-slide editable M7 GTM deck** prepared as a conversation deliverable. No repository-hosted binary deck has been published by this documentation update. No screenshots or calculations in this outline imply live deployment.

**Linked evidence:** [M7 Product Spec](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md) · [M7 Metrics Inventory](../scenario/M7_METRIC_FORECAST_INVENTORY.md) · [All Budgeting & FP&A dashboards map](../fpa/M7_CROSS_DASHBOARD_INTEGRATION_MAP.md).

**Design language:** restrained Frontier Finance dark charcoal/soft-white, one restrained yellow signal color, modern financial dashboards, concrete short headings, finance-oriented user outcomes, explicit **IN DEVELOPMENT** / **CURRENT PLATFORM BUILDING BLOCK** badges on every feature table. No ungrounded “AI automatically predicts and approves everything” claims. Use business outcomes, not technology hype.

## Slide 01 — Frontier Finance / M7

**From uncertainty to defensible targets.**  
*Predict multiple metrics. Simulate alternative futures. Recommend the next year — with evidence.*

Visual: linked but independent metric forecast strips / scenario decision chart / proposed FY+1 target report.  
Footer: **Product direction / not an available production claim**.

## Slide 02 — The finance problem

**A what-if is only the beginning.**

Finance leadership needs answers to:
- What does the approved forecast say — across market, operating and financial metrics?
- What changes when Brent, output, cost or financing assumptions change?
- Which countermeasures are viable after cash, facility and operational constraints?
- Which FY+1 target can management defend to the board?

Risk: disconnected spreadsheet scenarios, untraceable metrics and targets that are ambitious but not financeable.

## Slide 03 — One existing Budgeting & FP&A module

**One finance cockpit. Not another product silo.**

Retain its existing dashboard family:
- Executive Overview
- Performance & Variance
- Forecast & Outlook
- Scenario Planning
- Budget Control
- Peer Comparison
- Cycle & Process Control
- Data & Configuration
- Provider-led Planning, Budget Control, Actuals & Variance, Peer Benchmarking

M7 capabilities are embedded in the appropriate dashboards, with shared metric IDs and baseline/scenario revision refs.

Visual: 8 cockpit cards + 4 provider dashboard tags; highlight Forecast & Outlook and Scenario Planning.

## Slide 04 — Predict across metrics (Forecast & Outlook)

**One place to forecast the metrics that matter.**

Show multi-select metric library:
- **Market:** Brent, gas, FX (if approved/bound)
- **Operations:** production, throughput, FTE
- **Financial:** Revenue, EBITDA, Opex, Net Profit, FCF, Closing Cash, CapEx (distinct simulated/derived classes)

Explain **three sources** side by side: approved **model forecast**, released **finance outlook**, hypothetical **scenario result**. These are not the same number and may use different provenance. Click a metric for backtests, SHAP and sources.

Screenshot: existing forecast by metric / Metric Explorer widget, enhanced with selection (mockup clearly labeled).

## Slide 05 — Scenario Planning (one workspace-free analysis surface)

**Test your assumptions without touching the budget.**

What-if: temporary Brent -20% Apr–Jun, recovery in 3 months; choose one or many metric outputs, scope, timing and comparator. Engine recomputes linked P&L/BS/CF where the drivers are actually bound. Never mutate closed actuals or approved forecasts.

Visual: one pinned baseline header; driver time chips; four KPI tiles; synchronized scenario charts.  
**No fake Brent effect if its canonical driver is unbound**.

## Slide 06 — Evaluation Studio: Compare / Optimize / Risk

**Explore the decision frontier.**

- **Compare:** which case protects EBITDA, FCF and liquidity?
- **Optimize:** which levers reach the goal within nonnegotiable policies?
- **Risk:** how does a choice behave under alternative assumptions?

Retain approved unified studio layout. Explain Drivers appears as a contextual drilldown on any scenario delta, not another global dashboard.

## Slide 07 — Explain Drivers, exactly where needed

**Every material number deserves an explanation.**

Same user action *Explain drivers* appears in:
- Forecast & Outlook: model attribution, SHAP, backtests (**not causal**)
- Performance & Variance: actual-to-budget financial variance and operational roots
- Scenario Evaluation: deterministic driver-to-finance bridge
- FY+1 targets: approved outlook → driver actions → recommended target bridge

Visual: one right-side explanatory popup over four dimmed contextual thumbnails.

## Slide 08 — Monitoring & Outcomes

**Know when your decision needs to change.**

Approved visual reference: KPI strip, watchlist, deviation alert, outcome vs decision, reassessment action.  
Avoid claims of always-on live monitoring until real data/polling/tasks are wired.

Visual: one full screen in the restrained Monitoring & Outcomes design language.

## Slide 09 — Annual Target Recommendation Report

**Go from forecast to next-year target proposal.**

For each eligible metric show **Conservative / Recommended / Stretch**, with:
- FY current approved outlook and actuals cutoff
- driver and operational levers
- expected FY+1 financial outcome
- cash floor / facilities / downside robustness
- source evidence and reviewer notes
- group / business-unit allocation where legal and enabled

The report **prepares** a target package; **it does not itself approve targets or budgets**. Calculated three-way proposal generation is planned, not in current target service.

Visual: target matrix / EBITDA target bridge / evidence chips / Send to Target Review.

## Slide 10 — Human control: Dashboard / Work / Sidekick

**Analyze freely. Decide with accountability.**

- **Dashboard** = self-directed financial analysis.
- **WS6 Workspace** = evidence collection, assigned review, CFO decision brief approval.
- **Financial target process** = accepted baseline → user-prepared target package → Head FP&A G1 → `APPROVED_FOR_BUDGET_SUBMISSIONS`.
- **AI Sidekick** = asks questions, computes through approved tools, challenges and prepares; never authorizes.

Visual: parallel tracks rather than a mandatory A–G step funnel.

## Slide 11 — The platform we can reuse

**Built on shared, governed capabilities.**

Existing code modules:
- Metric registry and source lineage
- Predictive: model comparison, rolling backtests, risk checks and publication
- Three-Statement Engine
- Scenario Simulation: temporal profile, comparison, sensitivity and Monte Carlo
- Optimization verifier
- Target Processing
- Work Engine, AI Harness and PPTX reporting primitives

**Dependency gates:** model cross-spec isolation, monthly AVG aggregation, financial consolidation, source/tenant scope, immutable approved outlook, valid driver binding, calibrated intervals and FY+1 policy. Existing code ≠ deployed integration.

## Slide 12 — Business outcome + delivery

**A CFO-grade scenario-to-target experience, inside the FP&A dashboards people already use.**

Outcome: faster scenario refresh, fewer disconnected assumptions, evidence-ready discussions, constraint-aware decisions, defendable FY+1 targets.

**Phased rollout (proposed):**
1. Fix financial/model correctness and certify metric eligibility.
2. Multi-metric UX in Forecast & Outlook and pinned metrics in Scenario Planning.
3. Connect Compare/Optimize/Risk + contextual Explain Drivers.
4. Monitoring/Outcomes and actual-vs-decision checks.
5. FY+1 recommendation policy, report export and target-process handoff.
6. Security, data lineage, and E2E validation before production promise.

**CTA:** Design partner / controlled pilot, contingent on readiness.

---

## Editorial guardrails

- Do not call FCF, gas prices, or production a verified existing registered Simulation KPI solely from a proposal.
- Do not suggest prediction uncertainty is the same as scenario Monte Carlo distribution.
- Do not treat the `fpa-statements` file as a Financial Statements navigation item: its current title is **Peer Comparison**.
- Do not add global M7 tabs for Driver Impact, Metrics & Forecasting, Monitoring and Targets if existing dashboards and contextual views can serve them.
- No percentages, financial impacts, time savings, customers, released features or model reliability claims unless observed and cited.
