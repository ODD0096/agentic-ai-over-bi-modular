# Frontier Finance — Agent & AI Capability Architecture

*Complete functional and technical outline · November 20, 2026 · Proposed target architecture*

**V3.1 architectural decision (21 November 2026):** [Company Brain / Modular Platform / User Access](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) is normative for the **ontology as certified enterprise business truth**, the nine catalog modules (52 features) and modular user grants, the CFO/Org Admin all-enabled-module exception, and separate product metrics / telemetry stores. The domain databases continue to hold durable source transactions; the Company Brain is the canonical business semantic and knowledge entry point for agents. This supersedes any earlier interpretation of ontology as only passive metadata.

### Technical implementation handoff: Agent Harness V3.1 upgrade (planned)

**Engineering contract:** [Harness V3.1 Technical Upgrade Implementation](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) (and [architecture index](README.md)). This detailed functional document is **not** a claim the new routing, Company Brain certified serving, notifications or all agents are live. Preserve the eight shared Harness capabilities, Deep Agents/LangGraph, Gateway, existing Work and finance engines. The upgrade differentiates `DIRECT`, registered bounded `AI_FUNCTION`, Workspace-owned `WORKFLOW` and restricted investigative `AGENT`, with dynamic approved skills/tools and exact-run evaluation.

**Build order:** [ROADMAP.md](../../ROADMAP.md) prioritizes **Variance P0/P1 → Predictive Forecasting P0/P1 → FP&A Financial Forecasting/Three-Statement P0/P1**. Implement typed, versioned, authorized finance result contracts first; Company Brain module authorization and audit from the start. Ordinary users need module grants, CFO and Org Admin have all enabled modules subject to scopes/SoD. Approved forecast **values** are discoverable through authorized Company Brain, not only a link. Do not replace existing Opus 5.5 presentation authoring.


## 1. Executive summary

Frontier Finance will be an **AI-native finance platform** in which dashboards, financial engines, workflows, and AI agents use the same underlying capabilities.

The core design principle is:

**Not every feature becomes an autonomous agent. Not every AI action goes through chat. And not every question triggers a new financial calculation.**

We will build one shared Agent & Capability Platform around five key principles:

1. **Chief of Staff:** the central, personal AI interface that understands questions, coordinates analysis, and brings results together.
2. **Business modules:** Frontier Finance's functional domains, such as Budgeting & FP&A and Cash & Treasury. Each module has one logical intelligent interface.
3. **Capabilities:** specialized backend functions that retrieve data, run calculations, generate AI analyses, execute simulations, or drive workflows.
4. **Financial engines:** the governed source of calculations, predictions, simulations, and optimization. An LLM does not replace these engines.
5. **Governance:** centralized authorization, financial controls, source verification, version management, cost monitoring, and human approvals.

A capability may be fully deterministic, use a single LLM call, run a fixed workflow, or start an autonomous agent loop. The task determines the appropriate execution model.

For **Budgeting & FP&A**, this means Budgeting, Forecasting, Variance, Scenario Planning, Workforce, and CapEx remain part of the same module. Existing specialist functionality is retained, but no longer needs to be spread across six independent LLM agents.

## 2. Which architecture are we choosing?

```mermaid
flowchart TD
    COS["Chief of Staff<br/>Personal AI · intent understanding · orchestration · final answer"]
    GW["Agent Harness & Capability Gateway<br/>Context · capability selection · permissions · execution plan · verification"]
    COS --> GW
    GW --> FP["Budgeting & FP&A<br/>Budget · Forecast · Variance · Scenarios · Workforce · CapEx"]
    GW --> CT["Cash & Treasury<br/>Cash · Liquidity · Funding · Treasury Risk"]
    GW --> R2R["Record-to-Report<br/>GL · Close · Reconciliation · Consolidation"]
    GW --> OTHER["Other modules<br/>Commercial · Costs · O2C · P2P · Risk · Industry"]
    FP --> SH["Shared technical infrastructure"]
    CT --> SH
    R2R --> SH
    OTHER --> SH
    SH --> D["Data & Ontology"]
    SH --> FE["Finance Engines"]
    SH --> W["Workflows"]
    SH --> G["Governance"]
    SH --> B["Company Brain"]
    SH --> T["Tracing & Evals"]
```

*Target architecture. This does not represent a system that has already been fully implemented.*

### The most important technical principle

A module is a **logical collection of capabilities**, not necessarily a separate LLM that must always be invoked.

An FP&A module may therefore contain, at the same time:

- A conventional backend function to retrieve a published forecast.
- A deterministic engine to calculate a financial variance.
- An LLM function to draft variance commentary.
- A simulation engine to calculate a scenario.
- A multi-step agent to perform a complex financial investigation.
- A workflow for budget approval or the monthly management review.

They share a functional owner but use different execution models.

This is consistent with Frontier Finance's existing *Agent Harness* research: reuse the existing engines, frontend, and control plane; do not build a second agent platform.

---

## 3. What exactly do we mean by an agent?

For implementation, we explicitly define six concepts. This prevents different developers from interpreting the word *agent* in different ways.

| Component | Definition | Example |
|---|---|---|
| **Module Agent** | Logical AI representation of one business module | Budgeting & FP&A Agent |
| **Capability** | Bounded backend function with defined input, output, and permissions | `variance.calculate` |
| **AI Function** | Capability that uses an LLM without independently planning an investigation | `commentary.draft` |
| **Workflow** | Fixed business process with steps, state, and controls | Forecast Cycle |
| **Autonomous Investigator** | LLM that chooses next steps and tools within defined boundaries | Complex root-cause investigation |
| **Chief of Staff** | Central conversational and orchestration layer | Question about EBITDA, forecast impact, and actions |

This distinction is both functional and operational. A deterministic capability can be exposed as an agent-like function in the product without receiving an unnecessary LLM loop.

This is consistent with official OpenAI and Anthropic guidance: predefined workflows suit predictable tasks; autonomous agents are most valuable when the required steps cannot be known in advance. [OpenAI — A Practical Guide to Building AI Agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) · [Anthropic — Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents).

### 3.1 Four execution modes

| Mode | Behavior | LLM | Changes data? |
|---|---|---|---|
| `DIRECT` | Reads existing data or invokes a deterministic engine | No | Normally not |
| `AI_FUNCTION` | Performs a bounded task with structured model output | Yes | Only when explicitly authorized |
| `WORKFLOW` | Runs a governed process with human and automated steps | Optional | Depending on the step and authorization |
| `AGENT` | Dynamically plans an investigation, selects tools, and processes findings | Yes | Read/propose by default; writes through separate gates |

These are the **four proposed runtime categories**. They must not be confused with the existing `ai_agent_run` registration, which currently focuses primarily on model calls.

### 3.2 When do we start an autonomous agent?

A separate autonomous agent is justified when the question requires several independent information sources or complex investigation steps, there is genuine freedom to choose the next step, and the benefit outweighs the additional cost and complexity.

It is not justified for retrieving an existing forecast, running one SQL query, calculating one variance, or moving one scenario slider.

Likewise, a Module Agent does not mean that every business process must pass through the Chief of Staff. A workflow may run independently from a scheduled task or a user action.

## 4. How will users work with this?

Frontier Finance has four primary user interfaces. They use the same underlying capabilities but support different ways of working.

**A. Dashboards & Cockpit**

Users open financial dashboards, inspect KPIs, change filters, and drill into variances. Data comes directly from the dashboard API and financial engines. AI insights are stored or requested separately. Chat is not required.

**B. Interactive Workbenches**

Users edit draft budgets, drivers, workforce plans, or scenario assumptions. The backend engine recalculates results directly. An AI capability may help formulate or assess assumptions, but it does not replace interactive controls.

**C. Chief of Staff**

Users ask open-ended questions, for example about the cause of an EBITDA decline or about the combination of operational performance and forecast impact. The Chief of Staff uses existing results and capabilities. It starts a separate investigation only when necessary.

**D. Workspaces & Automated Reviews**

Users work on a budget cycle, forecast review, or monthly report. Backend jobs and AI functions can prepare work, perform checks, and generate proposals. The workflow engine owns progress, state, and approvals.

### 4.1 What happens when a dashboard loads?

The standard sequence is:

1. The frontend retrieves dashboard configuration and available filters.
2. The backend validates tenant, user, feature access, and data scope.
3. Required KPIs and tiles are assembled from the relevant sources or engines.
4. Existing cached results are reused when their validity is confirmed.
5. The UI renders KPIs, charts, filters, and drilldowns.
6. Stored AI insights can be retrieved separately. New LLM analysis is not a prerequisite for displaying KPIs.

This pattern already exists in the current code through `PackDashboard.tsx`, `CockpitDashboard.tsx`, `packs/dashboards.py`, and `packs/insights.py`.

I would standardize it further rather than replace it.

### 4.2 What happens when the user clicks ✦ Analyze?

A widget such as *EBITDA Variance* opens a contextual popup with the existing interactive visualization. The popup contains calculated facts, stored AI explanation, evidence, and possible next steps.

The proposed action flow is:

- **View:** read existing data and any valid AI analysis.
- **Refresh analysis:** generate a new explanation, when necessary, from the same or newer validated facts.
- **Investigate:** start a deeper investigation when causes remain unexplained.
- **Ask follow-up:** open the Chief of Staff with the exact widget context.
- **Open workflow:** connect the finding to the formal business process.

The existing cockpit already has AI Insights and Structure tabs and supports *Ask in chat* and *Open in workflow*. We retain those design decisions.

### 4.3 What happens when the user asks a chat question?

A chat question takes a more extensive execution path:

```mermaid
flowchart TD
    U["User question + active dashboard context"]
    COS["Chief of Staff: identify intent and financial objective"]
    R["Capability Router: choose authorized execution path"]
    U --> COS --> R
    R --> READ["READ: Existing result"]
    R --> CALC["CALCULATE: Engine calculation"]
    R --> SIM["SIMULATE: Temporary impact analysis"]
    R --> INV["INVESTIGATE: Dynamic investigation"]
    READ --> V["Verification + answer + source references + next action"]
    CALC --> V
    SIM --> V
    INV --> V
```

Users generally should not need to choose the technical type of agent to execute. They must, however, be able to see clearly when a new calculation starts, when an output is a simulation, and whether the result is official.

## 5. When do we read, calculate, forecast, or save?

This is a fundamental architectural decision.

### 5.1 The actions are distinct

| Action | Meaning | Example |
|---|---|---|
| `READ` | Retrieve an existing result | View a published forecast |
| `CALCULATE` | Apply a deterministic engine to existing source data | Recalculate Actual vs Budget |
| `RUN_FORECAST` | Start a new prediction run or planning calculation | New ML forecast with recent data |
| `SIMULATE` | Change assumptions and calculate a temporary impact | Brent falls by 10% |
| `DRAFT` | Produce draft text or a proposal | AI variance commentary |
| `SAVE` | Persist a draft or scenario | Save a downside scenario |
| `SUBMIT` | Submit a result into a formal process | Submit forecast for review |
| `APPROVE` / `PUBLISH` | Formally authorize or release a result | Publish an official outlook |

Executing `READ` must not silently turn into `SAVE` or `PUBLISH`.

A `CALCULATE` operation may fill a temporary technical cache, but that does not create a new business version.

### 5.2 An explicit decision rule

When someone asks for the *latest forecast*, select the applicable official version according to a defined business rule.

When someone asks for *a new forecast*, first determine which kind: a new predictive model run, a new financial planning version, or recalculation of existing driver assumptions.

When someone asks *why a variance occurred*, first retrieve the calculated variance. Additional driver analysis and commentary can follow.

When someone gives a hypothetical assumption, such as a different oil price, run a new scenario preview. Keep it separate from the official forecast.

### 5.3 No silent substitution

If an official forecast is missing, report that explicitly. Do not silently present a draft or newly generated prediction as official.

If a scenario is based on an outdated baseline, show its *Stale* status. Do not automatically substitute the baseline while pretending the comparison is unchanged.

If a variance cannot be fully explained, show the unexplained residual rather than labeling it a proven cause.

## 6. How are modules and capabilities organized?

The existing product catalogue defines nine business modules with 52 features in total. This does not mean every feature is operational.

| Business module | Intelligent domain | Example capabilities |
|---|---|---|
| Budgeting & FP&A | Planning & Performance | Budgeting, Forecasting, Performance Analysis, Scenarios, Workforce, CapEx |
| Revenue & Commercial | Commercial Finance | Revenue Planning, Pricing, Sales Planning |
| Cost & Profitability | Cost Intelligence | OpEx, Spend, Allocations, Product Costing |
| Record-to-Report | Financial Close & Accounting | GL, Reconciliation, Consolidation, Disclosure |
| Order-to-Cash | Receivables Intelligence | Billing, AR, Collections, Cash Application |
| Procure-to-Pay | Spend & Payables | Commitments, Procurement, Invoices, AP |
| Cash & Treasury | Treasury Intelligence | Liquidity, Funding, Cash Forecasting, FX |
| Risk, Tax & Compliance | Risk & Assurance | Controls, Fraud Investigation, Tax, Audit |
| Industry Extensions | Sector Intelligence | Industry-specific drivers and analysis |

Every module should receive its own **Capability Manifest** listing available functions, status, authorization, and execution modes.

That is different from simply registering a new LLM instance for every module.

---

# Part II — Budgeting & FP&A Implementation

## 7. The Budgeting & FP&A module as an intelligent domain

**Budgeting & FP&A becomes one product module with its own set of financial capabilities.**

The module represents the full planning and performance cycle: budget preparation, forecasting, scenarios, variance analysis, and management decision support.

The technical module remains `budgeting_fpa`. We retain existing dashboards, workbenches, FP&A data storage, financial engines, and Work processes.

What changes is how the Chief of Staff and other AI functions access these components.

### 7.1 Capability model by feature

The following table is the proposed AI and backend contract for the existing functional structure.

| Feature | Capabilities | Primary execution |
|---|---|---|
| **01.01 Budgeting** | Budget Read, Budget Calculation, Target Reconciliation, Spread, Submission, Budget Control, Commentary | DIRECT + WORKFLOW + AI_FUNCTION |
| **01.02 Forecasting** | Forecast Read, Model Quality, Predictive Forecast Run, Financial Forecast Calculation, Forecast Comparison, Forecast Cycle | DIRECT + WORKFLOW |
| **01.03 Performance Analysis** | Variance Calculation, Driver Decomposition, Digital Diagnostics, Anomaly Detection, Root Cause Investigation, Commentary | DIRECT + AI_FUNCTION + AGENT |
| **01.04 Scenarios & Strategy** | Scenario Read, Preview, Sensitivity, Monte Carlo, Scenario Comparison, Optimization | DIRECT + WORKFLOW; AI for interpretation |
| **01.05 Workforce Planning** | FTE Roll-forward, Workforce Cost, Hiring Impact, Workforce Scenario, Privacy Controls | DIRECT + WORKFLOW |
| **01.06 Project & CapEx Planning** | CapEx Read, Investment Evaluation, Cash Impact, Commitments, Approval Support | DIRECT + WORKFLOW |

Some capabilities above already exist in the code; others are **proposed explicit APIs or agent integrations**. Advanced diagnostic and investigative functions must not be assumed fully operational.

### 7.2 What happens to the current specialist agents?

The code currently includes, among others:

- Mariam — Data & Configuration
- Noura — Planning & Forecasting
- Youssef — Scenario Planning
- Aisha — Variance & Commentary
- Faisal — Budget Control
- Nour — Management Reporting

I propose retaining their methodologies and relevant instructions, while removing the compulsory one-to-one relationship with autonomous Deep Agents runs.

In the new architecture, these can become **skills, capability profiles, or specialized investigation modes**. For example, Aisha's variance methodology remains available as `fpa.variance.investigate`, while a normal variance calculation runs directly through the financial engine.

Their separate identities in the frontend become a product design decision, not a runtime requirement.

## 8. Forecasting — complete functional and technical operation

Forecasting is the most important example because Frontier Finance already has multiple forms of forecasting.

### 8.1 Three concepts that we strictly separate

| Concept | What it is | System of record |
|---|---|---|
| **Predictive Forecast** | Statistical or ML-based prediction of a particular KPI or time series | Predictive Intelligence |
| **Financial Forecast / Planning Version** | Financial plan with drivers, workforce, CapEx, P&L, balance sheet, and cash flow | FP&A Planning |
| **Official Outlook / Latest Estimate** | Business-approved or published forecast for a defined period and scope | FP&A version registry and workflow |

An approved ML model is not the same as a published financial outlook. This distinction rightly already exists in `auto_ontology/server/fpa/forecast.py`.

### 8.2 Forecast Read

**User question:** “What is our latest approved EBITDA forecast?”

The backend selects an existing applicable forecast version. It checks status, entity, period, snapshot, and user permissions.

No new ML model is trained.

The UI shows at least the forecast value, forecast horizon, as-of date, model or plan version, and official status. For an ML prediction, relevant quality metrics and uncertainty intervals are added.

### 8.3 Financial Forecast Calculation

**User question:** “What is our year-end outlook based on the current working version?”

The backend retrieves the relevant plan version and driver assumptions, combines them with closed actuals, and invokes the existing three-statement engine.

This engine may recalculate, but that does not mean a new official plan version is created.

The current implementation lives in `auto_ontology/server/fpa/model.py` and `modules/budgeting_fpa/engine/statements.py`. `model.run()` already uses a temporary engine cache.

### 8.4 Predictive Forecast Run

**User question:** “Create a new production forecast using the latest available data.”

This requires a new predictive run. The process is fundamentally different:

1. Identify the forecasting specification and target KPI.
2. Select the appropriate data snapshot.
3. Check data quality, frequency, historical coverage, and drivers.
4. Select an allowed model version and execution mode.
5. Run the prediction using Predictive Intelligence.
6. Store the run, model version, data as-of, values, intervals, and quality results.
7. Make the result available to FP&A with the correct official or exploratory status.

The existing `auto_ontology/server/predict/forecasts.py` already distinguishes official and exploratory runs, including governance and result persistence.

The **new capability integration** must give the Chief of Staff governed access to this existing pipeline. Its current `read_forecast()` is insufficient: it can read, but it is not an explicitly orchestrated forecast-run function.

### 8.5 AI Forecast Explanation

An LLM is useful for interpreting model results and differences, not for inventing the prediction itself.

An AI explanation may describe:

- Which known drivers are included in the selected model.
- Which periods or business units show the largest differences.
- How the forecast differs from the published baseline.
- Which model limitations, data gaps, and validation results matter.
- Which assumptions the user should investigate further.

A SHAP explanation must be treated as model attribution, not automatically as evidence of a causal relationship.

### 8.6 Frontend implications

The existing Forecast dashboard and **Forecast / Drivers / Model** widget are retained.

The frontend gets clearly separated actions: *View Official Forecast*, *Explore Draft*, *Run Forecast*, *Explain Forecast*, and *Open Forecast Cycle*.

The interface makes clear whether the screen presents an existing version, a new ML run, or an exploratory financial calculation.

## 9. Variance & Digital Diagnostics

This is where I would make the largest functional improvement.

### 9.1 What must the Variance capability do?

The full chain is:

```mermaid
flowchart TD
    A["Actuals + selected comparison"]
    B["Deterministic variance calculation"]
    C["Materiality + completeness + reconciliation"]
    D["Driver analysis + digital diagnostics"]
    E["AI commentary + hypotheses + evidence"]
    F["Human review + case + potential next action"]
    A --> B --> C --> D --> E --> F
```

### 9.2 Capability groups

| Capability | Function | Execution |
|---|---|---|
| `variance.read` | Retrieve existing variance data | DIRECT |
| `variance.calculate` | Compare Actual against Budget, Forecast, or LY | DIRECT |
| `variance.decompose` | Break differences down by entity, BU, account, and permitted drivers | DIRECT |
| `variance.materiality` | Identify material differences according to policy | DIRECT |
| `diagnostics.detect` | Detect defined anomalies and exceptions | DIRECT or specialized ML |
| `variance.commentary.draft` | Turn validated facts into draft commentary | AI_FUNCTION |
| `variance.investigate` | Investigate multiple sources and test hypotheses | AGENT |
| `variance.case.review` | Manage human explanations, evidence, and case status | WORKFLOW |

The names are **proposed capability IDs**, not a claim that these endpoints already exist.

### 9.3 What may and may not be done by the LLM?

The LLM may investigate relationships between events, documents, and financial movements, summarize existing commentary, and formulate possible explanations.

However, an LLM must not independently determine that a residual is fully explained, treat a missing forecast value as zero, choose a different comparison period, or approve an explanation.

The calculated variance and substantiated causes must be stored separately.

### 9.4 Mandatory fixes before further expansion

The previously saved [Variance Engine review of November 20, 2026](../reviews/2026-11-20T1655Z-variance-engine-review.md) still has an open status.

For the new agent integration, I treat the following as blockers to reliable outputs:

- The `ledger` and `cockpit` data paths must be processed correctly per contract part.
- Regional and organizational scopes must match across GL, driver, and commentary data.
- `vs Budget`, `vs Forecast`, and `vs Prior Year` must consistently use the selected comparison.
- Missing comparison data must never silently become zero or another comparator.
- Oil, gas, refining, and retail volumes must not be added together without unit normalization.
- Driver reconciliation, GL tie-out, source completeness, and evidence status must be checked independently.
- AI commentary must be tied to a specific dataset and comparator version.

The Module Agent cannot fix these problems through a better prompt. They require changes to the financial calculation and data foundations.

### 9.5 Frontend implications

The Performance & Variance dashboard retains the existing variance tree, waterfall, trend charts, KPIs, and popups.

New AI elements are integrated into the same interface: *Explain with AI*, *Investigate Root Cause*, *View Evidence*, *Open Variance Case*, and *Impact on Forecast*.

Visualization remains central, and users can initiate deeper investigation selectively.

## 10. Scenario Planning & Decision Intelligence

### 10.1 Scenarios are not forecasts

A scenario is a modification of a clearly identified baseline. Users can choose, for example, an oil price, production volume, or cost change.

The engine calculates the effect on the financial statements and associated constraints.

The result is a **simulation**, not an automatically approved forecast.

### 10.2 Capability model

| Capability | What happens? | Result |
|---|---|---|
| `scenario.read` | Retrieve an existing scenario | Saved scenario |
| `scenario.preview` | Recalculate different assumptions against an existing baseline | Temporary result |
| `scenario.save` | Explicitly save a simulation | Scenario ID and version |
| `scenario.sensitivity` | Systematically vary one or two drivers | Sensitivity analysis |
| `scenario.monte_carlo` | Simulate distributions and assumptions | Risk distribution |
| `scenario.optimize` | Search for optimal solutions subject to constraints | Proposed solution |
| `scenario.compare` | Compare multiple scenarios on a consistent basis | Comparison |
| `scenario.explain` | AI interpretation of the calculated impact | Evidence-based explanation |

The existing `fpa/scenarios.py` and simulation, sensitivity, Monte Carlo, and optimization engines already provide a relevant foundation. Formal capability IDs and unified AI routing are part of the new design.

### 10.3 Standard scenario flow

**Question:** “What happens if Brent falls to USD 65 per barrel?”

The Chief of Staff must first establish which Brent driver, valid period, and baseline are intended. It then invokes the scenario engine with those assumptions.

The result includes changed financial KPIs, the comparison with the original baseline, feasibility checks, and the explicit status *Preview*.

The user can then choose *Save Scenario*, *Compare*, *Open Sensitivity*, or *Submit for Decision*.

The existing code already has an important principle: scenarios are branches with their own input and result hashes. An outdated baseline is detected rather than silently replaced.

## 11. Budget Control, Workforce, and CapEx

These functions should not be forcibly converted into autonomous agents.

### Budget Control

The core consists of governed calculations for approved budgets, actuals, commitments, pending requests, transfers, available headroom, and relevant materiality or overspend rules.

An LLM may make signals easier to understand or help a budget owner draft an explanation.

Budget availability remains a deterministic calculation. A transfer or formal budget change remains part of the appropriate Work process.

### Workforce Planning

The module uses FTE roll-forwards, joins and exits, cost calculations, timing, and workforce assumptions.

An AI function may compare workforce options or draft supporting rationale for a budget request.

Detailed HR information remains subject to additional protections; a Module Agent does not gain access to personal data simply because it belongs to FP&A.

### Project & CapEx Planning

CapEx plans, investment assumptions, project costs, cash impacts, and funding constraints are calculated using existing financial engines.

An AI capability may summarize an investment case, identify missing supporting information, or compare alternatives. Approving an investment remains a formal business decision.

## 12. Management Reporting and monthly reviews

Reporting should use one shared reporting function, regardless of how users initiate it.

The same reporting capability can be invoked through a dashboard button, the Chief of Staff, a workflow, or a configured automation.

Inputs consist of **validated numbers and approved commentary or commentary clearly marked as draft**. The LLM must not freely fill in missing finance data.

A management report distinguishes calculated facts, evidence-supported explanations, hypotheses, risks, and proposed actions.

For Budgeting & FP&A this is directly relevant to **W04 Monthly Reporting**: a workflow may prepare materials in advance, but formal review and publication remain bound to the existing Work gates.

---

# Part III — Agent Platform Technical Architecture

## 13. The eight shared Harness Capabilities

The earlier Frontier Finance Harness Engineering outline identified eight horizontal capabilities. I would preserve that structure.

| # | Platform capability | Responsibility |
|---|---|---|
| 1 | **Understand & Personalize** | Understand intent; collect identity, personal context, preferences, and active screen context |
| 2 | **Plan & Orchestrate** | Task planning, module and capability selection, dependency management |
| 3 | **Delegate & Execute** | Execute tools, workflows, and conditional subagents |
| 4 | **Manage Context & State** | Manage conversation, working memory, checkpoints, and execution state |
| 5 | **Verify & Govern** | Verify financial accuracy, evidence, access rights, and approvals |
| 6 | **Deliver & Collaborate** | Present answers, dashboards, reports, actions, and workflows |
| 7 | **Observe & Evaluate** | Measure traces, errors, latency, model consumption, and answer quality |
| 8 | **Improve & Adapt** | Evaluations, feedback, regression tests, and controlled releases |

**These eight components are not eight agents.** They are shared platform services used by the Chief of Staff, dashboards, module capabilities, and Work processes.

### 13.1 End-to-end pipeline

The complete execution chain has six phases.

**Phase A — Understand & Prepare**

The platform receives a request from chat, a dashboard action, a workflow, an API, or a scheduled trigger. It establishes identity and permissions, classifies intent, and collects the minimum necessary context.

**Phase B — Plan & Route**

The router discovers which capabilities are available and authorized. A simple task gets a direct execution path; a known business process goes to the workflow engine; a complex investigation may invoke an autonomous investigator.

**Phase C — Delegate & Execute**

Selected engines and tools perform the work. Independent steps may run in parallel. Dependent steps execute in the proper order. Timeouts, retries, and idempotency are enforced technically.

**Phase D — Verify & Govern**

The platform checks financial values, definitions, scopes, source coverage, reconciliation, evidence, and applicable approval requirements. A failed hard control cannot be overridden by an AI response.

**Phase E — Deliver & Persist**

The result is returned to the originating interface. A dashboard gets data or a popup; chat gets an answer; a workflow gets a process result. Relevant artifacts, versions, and references are persisted.

**Phase F — Observe & Improve**

Relevant steps are logged and traced. Evaluations determine whether the correct capability was selected, whether the output was correct, and whether the execution cost was justified.

## 14. Capability Registry and execution contracts

The existing `modules/_platform` registry and Agent Registry should be extended, **not replaced**.

I would divide the new registration into three object types.

### 14.1 Module Manifest

Describes the functional module: name, product features, available capabilities, data contract parts, dashboards, workflows, and active tenant configuration.

### 14.2 Capability Manifest

Describes one executable function: what it does, which parameters it accepts, what data it needs, which rights apply, and which verification is required.

### 14.3 Agent Runtime Profile

Describes only what is needed when an LLM agent actually runs: model, instructions, allowed tools, skills, maximum steps, timeout, token/cost budget, and any human interrupt conditions.

### Example: proposed FP&A capability contract

```yaml
id: fpa.variance.calculate
owner_module: budgeting_fpa
feature_code: "01.03"
execution_mode: DIRECT
version: "1.0"

input:
  tenant_id: required
  user_context: required
  metric_id: required
  period: required
  entity_scope: required
  comparison_type: required
  comparison_version_id: required

permissions:
  - fpa.variance.read

effect: READ_ONLY
engine: budgeting_fpa.variance
verification:
  - valid_data_scope
  - version_consistency
  - unit_consistency
  - source_completeness
  - reconciliation

output:
  - actual
  - comparison
  - variance
  - variance_pct
  - materiality
  - drivers
  - source_snapshot
  - verification
  - evidence_refs
```

The YAML above is a **new proposal**, not an existing GitHub manifest. Exact permission names must align with the current FP&A permission registry.

### 14.4 Registry requirements

Each capability must have a stable identity, contract version, implementation status, allowed execution mode, access rules, and result structure.

Statuses must also distinguish *Catalogued*, *Implemented*, *Verified Running*, *Disabled*, and *Deprecated*. A function must not be presented as operational to the Chief of Staff merely because it appears in the product catalogue.

This prevents the AI from trying to use a capability that has not yet been built.

## 15. Execution Engine — how is work coordinated?

I would retain the existing **Deep Agents + LangGraph** foundation, while broadening the execution layer.

The current runtime in `auto_ontology/harness/sidekick/crew.py` is primarily designed to deploy a number of LLM specialists. The new runtime must also be able to coordinate full deterministic workflows and direct capability calls.

### 15.1 Four execution paths

| Path | Technology | When |
|---|---|---|
| Direct | FastAPI / Python capability / Gateway | KPI, metric read, variance, budget headroom |
| AI Function | Governed LLM call with structured output | Commentary, document extraction, report text |
| Workflow | Existing Work engine; LangGraph for agentic steps where appropriate | Budget cycle, forecast review, post-gate control |
| Investigation | Deep Agents / LangGraph with restricted tools | Complex multi-source diagnostics |

### 15.2 Planning and dependencies

The new execution plan must support a directed dependency graph.

Example:

```mermaid
flowchart TD
    A["Resolve scope and versions"] --> B["Read validated variance"]
    B --> C["Investigate operational drivers"]
    B --> D["Read published forecast"]
    C --> E["Build scenario assumptions"]
    D --> E
    E --> F["Run scenario preview"]
    F --> G["Financial verification"]
    G --> H["Chief of Staff summary"]
```

The router must explicitly know the dependencies. If step C fails, downstream steps that require C must not silently proceed as though valid investigation results exist.

The current `crew.py` supports only two execution waves for dependencies. That is insufficient as a general dependency engine. New orchestration must be dependency-aware, with separate limits for total tasks, concurrent tasks, and allowed cost.

### 15.3 State, checkpoints, and recovery

Existing LangGraph checkpointing is retained for long-running agentic steps.

We also use existing Work state for business processes and existing database objects for official financial artifacts.

These three types of storage must not be confused:

- A **checkpoint** records where a technical execution stopped.
- A **trace** records what the execution did.
- A **business artifact** stores the formal financial result, version, or decision.

On recovery, rerunning a step must not create duplicate scenarios, tasks, or review objects. This requires idempotency keys and explicit state transitions.

## 16. Data, Ontology, Context, and Memory

### 16.1 One shared financial truth

The Chief of Staff, FP&A module, dashboards, and reporting capabilities must use the same KPI definitions and source versions.

The **Company Brain / Ontology is the authoritative certified enterprise business read and knowledge layer** for users and agents. It owns business meaning, metric definitions, typed approved business facts, enterprise objects, relationships and source/version provenance, so an agent can discover any authorized module's truth through one governed interface. Original finance transactions, forecast values and Work decisions remain durably recorded in their owner-module databases; the Company Brain serves source-backed certified facts, not an uncontrolled duplicate ledger. The shared semantic layer specifies metric calculation, units, valid dimensions and publication rules.

For example:

- Group EBITDA is not the same as Upstream EBITDA.
- Actual vs Budget is not the same as Actual vs Latest Estimate.
- A published outlook is not the same as a working version.
- kboe/d is not monthly volume in kboe.
- A missing budget is not automatically a budget of zero.

These semantic rules must be enforced through data and engine contracts, not only through agent prompts.

### 16.2 Where is each type of information stored?

| Storage | Contents | Who may change it? |
|---|---|---|
| **Warehouse / source integrations** | GL, operational data, HR aggregates, ERP, financial actuals | Source systems and authorized data pipelines |
| **Platform Store** | FP&A plans, scenarios, cases, settings, approvals | Authorized application processes |
| **Predictive Store / MLflow** | Forecast runs, models, validation, tracking | Predictive Intelligence and governance |
| **Company Brain / Ontology — certified business truth** | Canonical entities/KPI definitions, verified business objects/facts, cross-module relations, source/evidence lineage, documents/SOPs | Data stewards and governed module publication projectors; agents read by scoped capabilities |
| **Harness State** | Execution steps, checkpoint references, temporary context | Agent runtime |
| **Audit & Traces** | Who, what, when, which engine, and which outcome | Centralized platform logging and audit processes |

### 16.3 Context Builder

Every AI execution receives only the required and authorized context, resolved through scoped **Company Brain discovery** and the principal's effective module entitlements (not unrestricted SQL over all modules):

`User → Tenant → Module → Feature → Entity/BU → Period → Version → Metric → Evidence`.

A user who opens a specific KPI in a dashboard must be able to pass that context to the Chief of Staff without explaining every filter again.

However, active dashboard context is only a *reference*. The backend independently verifies whether the user may access the data.

### 16.4 Memory is not a financial source

Memory may support preferences, habitual wording, workflows, and confirmed conventions.

Memory must never replace a published forecast, approved budget, or official KPI result.

If a user previously discussed an October forecast, that can help interpret a follow-up question. Financial values must still be retrieved again from the applicable source result.


### 16.5 Modular module access and separate operational telemetry

The existing `modules/_platform/catalogue.yaml` defines **nine business modules and 52 features**. Each module owns its Workspaces, dashboards, Work steps, backend business functions, results and governed publication events. Shared areas (Data Integration, Company Brain, BI & Digital Diagnostics, Predictive & Decision Intelligence, Chief of Staff, Work, Governance) are reusable services, not a wildcard grant.

An ordinary user requires explicit assignment to one or multiple tenant-enabled business modules. **CFO and organization Admin automatically receive module-level access to all tenant-enabled business modules**, without per-module assignments; data classification, entity/BU scope, capability-action permissions and segregation of duties still apply. An Admin cannot automatically approve a budget or read protected HR data; a CFO does not become a system administrator. Deny unauthorized modules consistently in navigation, Gateway, workflows, ontology/semantic search, document RAG, agent tools and artifacts. Existing `person_has_module` currently permits open access when unconfigured and does not have the CFO exception: target needs implementation/migration.

**Product metrics and raw telemetry are not business KPIs.** Use separate product analytics and OTel/MLflow telemetry stores/schemas with platform-operations retention, access and privacy policies. The business ontology remains the authoritative source for certified enterprise facts, not a repository for all UI events or spans. See the [V3.1 normative architecture](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) and [release eval tests](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

## 17. Verification, Governance, and human approvals

For Frontier Finance, this is not an optional AI feature. It is an essential part of the architecture.

### 17.1 Four kinds of verification

| Control | What is verified? |
|---|---|
| **Data Verification** | Source completeness, actuals cutoff, data quality, scope, and data as-of |
| **Financial Verification** | Reconciliation, units, accounting definitions, eliminations, sign conventions |
| **AI Verification** | Support for claims, handling missing evidence, and separation of facts and hypotheses |
| **Business Governance** | Permissions, SoD, materiality, human approvals, version and publication status |

Not every check needs to be performed by a second LLM.

On the contrary: hard controls are deterministic. Independent AI review is supplementary for qualitative aspects.

### 17.2 Implications for the existing post-gate review

The FP&A specification requires an independent **post-gate final review** after every formal business decision. This requirement is fully retained.

The current implementation in `auto_ontology/server/work/gate_review.py` already combines deterministic controls with a review function and policy-based decision.

In the new architecture, this becomes a shared review capability, for example `work.gate.final_review`.

The Chief of Staff may display or explain the review or propose a follow-up action. It is **not** the party that can independently bypass a valid business decision.

A hard financial failure must keep the workflow blocked. If AI review is unavailable, it must not be recorded as a successful review.

If source data or an artifact hash changes, the previous review becomes stale and the applicable re-review must take place.

---

# Part IV — Agent UX, Administration, and Implementation

## 18. The frontend: what does the user see?

I would retain Frontier Finance's existing interface: compact dashboards, interactive charts, central popups, workbenches, and a separate Work experience.

The agent architecture mainly changes what happens **behind the buttons**.

### 18.1 Dashboard

When opening a dashboard, financial results are loaded. The user does not have to ask the Chief of Staff anything.

Each widget may display:

| Element | Content |
|---|---|
| KPI or visualization | Validated value or series |
| Context | Entity, period, comparator, and currency |
| Freshness | Source as-of date and version used |
| Calculation status | Calculated, incomplete, stale, or reconciled |
| AI Insights | Stored AI interpretation, if available |
| Actions | Drilldown, Analyze, Investigate, Open Workflow |

The key rule: **an AI failure must not make a technically valid dashboard entirely unusable**. KPIs and charts remain available; the AI area may separately indicate that analysis is unavailable.

### 18.2 Contextual Analyze popup

When the user clicks ✦ Analyze, the existing visualization stays visible alongside relevant findings.

I would give the popup the following standard content:

| Tab | Function |
|---|---|
| **AI Insights** | Key insights, explanations, uncertainty, and recommendations |
| **Structure** | Hierarchical breakdown and calculated drivers |
| **Evidence** | Underlying data, documents, source versions, and controls |
| **Investigation** | Only for complex investigation: hypotheses, executed steps, and unresolved questions |

The Investigation tab is a possible extension. There is no reason to require four tabs for every widget.

### 18.3 Chief of Staff panel

When users ask an open-ended question from a dashboard, a context-aware chat panel opens without losing dashboard filters and state.

The Agent Workspace no longer shows only avatars of invoked specialist agents. It also shows what actually happened.

For example:

> **Chief of Staff**
>
> Upstream performance investigation
>
> 1. **Financial baseline** — Variance calculation · Direct engine
> 2. **Driver analysis** — Performance data and calculated contributions
> 3. **Forecast impact** — Selected forecast version + simulation
> 4. **Finance verification** — Sources, versions, and reconciliation
>
> *Conceptual execution timeline. These are not steps from a real completed run.*

Only when a separate agent has actually been started does that agent appear with its own status, task, tools used, and findings.

This is more transparent than displaying an imaginary agent for every backend calculation.

### 18.4 Workspaces

Within Work, users retain the current process experience: workspace, tasks, owners, deadlines, gates, documentation, and decisions.

AI may:

- Prepare draft commentary.
- Flag missing evidence.
- Validate an existing forecast result.
- Summarize an investment proposal.
- Perform an independent post-gate review.

The **Work engine** remains responsible for formal process state. The agent must not maintain a parallel approval state of its own.

### 18.5 Agent Tree → Execution Tree (additional decision, November 20, 2026)

The current `frontend/components/chatPage/AgentWorkspace.tsx` shows the Chief of Staff at the top and specialist-agent cards below, including avatars, subtasks, tools, token usage, progress, and status. Direct Chief of Staff tool steps are primarily displayed in a separate detail view. This is a useful design, but it assumes multiple autonomous agents are the main form of execution.

**Keep the tree layout, but make it a truthful execution tree rather than a decorative roster of agents.**

A node can represent any actual executed unit:

| Node kind | Example | Display |
|---|---|---|
| `orchestrator` | Chief of Staff | Lead card with intent, state, overall progress |
| `capability` | Forecast Read | Compact tool/engine card; no invented avatar |
| `calculation` | Variance Engine | Scope, comparator, data version, result, checks |
| `ai_function` | Variance Commentary | AI label, model, evidence, status |
| `workflow` | W04 Monthly Review | Process stage, tasks, human gates |
| `agent` | FP&A Investigator | Existing agent avatar, plan, subtasks, tools, cost |
| `verification` | Reconciliation | Passed / blocked / incomplete controls |
| `result` | Answer or preview | Referenced output and next action |

The display should reflect the execution path rather than an assumed fixed team structure:

```mermaid
flowchart TD
    C["Chief of Staff<br/>Why did Upstream EBITDA fall, and what is the forecast impact?"]
    C --> V["Variance Engine · DIRECT<br/>Actual vs Budget + driver decomposition"]
    C --> F["Forecast Read · DIRECT<br/>Read official forecast + check version"]
    V --> I["FP&A Investigator · AGENT<br/>Only if deeper investigation is required"]
    F --> S["Scenario Preview · DIRECT<br/>Only if a hypothetical impact is requested"]
    I --> Q["Verification<br/>Evidence + reconciliation + scope"]
    S --> Q
    V --> Q
    F --> Q
    Q --> A["Chief of Staff answer"]
```

If the user asks “What is the latest forecast?”, the tree should be just **Chief of Staff → Forecast Read → Version Check → Answer**, without six specialist avatars. If they request a Brent downside simulation, show the simulation engine and financial checks. If they ask a complex root-cause question, show a real investigator only when one is actually launched.

**Interaction guidelines:**

- **Overview:** a compact tree grouped by task or financial domain, not dozens of low-level technical events.
- **Expand:** clicking a node reveals method, inputs, scope, data and model versions, tool calls, timing, status, and evidence.
- **Status:** pending, running, succeeded, failed, refused, waiting for user, blocked, stale; do not show false success.
- **Dependency graph:** represent independent parallel branches and ordered dependencies correctly; do not imply sequential or parallel execution that did not happen.
- **Agent identity:** use avatars only for real autonomous agent executions. Engines and direct tools get functional icons instead.
- **Costs:** show tokens and model cost only where an LLM was actually used; show latency and execution metadata for non-LLM nodes.
- **Financial outputs:** display versions, comparator, units, scope, source snapshot, and verification result in node details.
- **Accessibility:** allow a text-list view, keyboard expansion, status labels, and a compact presentation on narrow screens.
- **Persistence:** on chat reload, reconstruct the same tree from the stored execution trace; do not hallucinate steps.
- **Dashboard reuse:** dashboard loads do not automatically need a chat tree; launch a contextual execution view only when a user starts a deliberate investigation or workflow.
- **Human approval:** show a waiting gate as a separate governed state, not as a completed agent action.

**Backend event contract (proposal):**

```json
{
  "execution_id": "run-id",
  "event_id": "event-id",
  "parent_id": "parent-node-id",
  "node_id": "node-id",
  "node_kind": "capability",
  "module_id": "budgeting_fpa",
  "capability_id": "fpa.forecast.read",
  "execution_mode": "DIRECT",
  "status": "completed",
  "input_refs": ["forecast-version-ref"],
  "output_refs": ["forecast-result-ref"],
  "scope_ref": "authorized-context-ref",
  "verification_refs": ["check-result-ref"],
  "duration_ms": 0,
  "model": null,
  "tokens": null
}
```

This schema is illustrative, not an existing runtime event. The actual backend supplies real timings, identifiers, costs, and statuses; no example values should be rendered as production facts.

**Code implications:** extend the event types in `frontend/types/chat.ts`, generalize the tree rendering in `frontend/components/chatPage/AgentWorkspace.tsx`, and emit structured execution events from the Gateway / Harness. Preserve the existing `TeamAgent` visualization as a specialized node type for actual agent work. Maintain the existing Chief of Staff, Detail, and Agent Tree functionality during migration, but relabel the broader tree **Execution Tree** once it shows all kinds of work.

## 19. Agent Store and Admin Control Center

I would divide the Agent Store into two related views.

### 19.1 Business view: Module Agent Passport

For example, an administrator sees:

> **Budgeting & FP&A**
>
> Module Agent · Planning & Performance
>
> | Component | Content |
> |---|---|
> | Capabilities | Budget · Forecast · Variance · Scenarios · Workforce · CapEx |
> | Execution modes | Direct · AI Function · Workflow · Investigation |
> | Data rights | Tenant · Entity · Business Unit · Cost Centre |
> | Governance | Finance controls · Human gates · Audit |
>
> Detail tabs: Capabilities · Models & Skills · Permissions · Runs · Quality · Settings
>
> *Proposed Admin view; not the current Agent Store.*

### 19.2 Technical view: execution profile

An administrator can see and adjust settings for each capability or autonomous agent, within hard platform limits.

Important settings:

| Setting | Function |
|---|---|
| Enabled / Disabled | Enable or disable a function |
| Allowed execution modes | For example read-only or scenario-preview allowed |
| Model & provider | The permitted model for AI functions |
| Skills | Approved methodologies available |
| Tool permissions | Which concrete capabilities may be invoked |
| Data scope | Organization, entity, BU, and other restrictions |
| Concurrency | Number of executions allowed simultaneously |
| Timeouts / retries | Stop execution or retry safely |
| Model budget | Limit tokens and estimated cost |
| Approval policy | Which actions require human approval |
| Verification policy | Mandatory financial checks |
| Audit / retention | Which data is stored where and for how long |

The current `sidekick/settings.py` and `sidekick/runtime.py` already contain some of this configuration. The new architecture must apply these settings consistently across **all four execution modes**, not just Deep Agents runs.

### 19.3 Agent Store versus Capability Library

I would also make this distinction in the UI:

**Agent Store** shows who or what is responsible for intelligent work, which business modules are available, and which AI capabilities actually run.

**Capability Library** shows executable functions and contracts, including functions without LLMs.

The two are linked but are not identical. Disabling a module agent should therefore not automatically disable all ordinary financial calculations used by dashboards.

## 20. Automations and proactive AI

The architecture must not depend on a user actively asking a question.

For Budgeting & FP&A I see three major trigger types:

| Trigger | Example | Action |
|---|---|---|
| **Data event** | New month-end close available | Calculate variances; assess materiality |
| **Schedule** | Periodic forecast review | Assess forecast quality and relevant changes |
| **Workflow event** | Human approval recorded | Start mandatory post-gate review |

These triggers execute existing capabilities.

Results then appear in the relevant dashboard widgets, Home Insights, cases, or Workspaces.

For example, monthly variance detection does not need to open chat. The backend checks financial data, creates cases where needed, and may prepare draft commentary. The user sees the results when opening the Performance dashboard.

Important: AI insights supporting a financial decision must be revalidated if underlying data or the selected baseline changes. Old analysis must not silently be used as current.

## 21. Technical stack and integration choices

We do not build a second architecture alongside Frontier Finance. We reuse existing components as the foundation.

| Architecture layer | Choice |
|---|---|
| Frontend | Existing Next.js/React application |
| Dashboards | Existing PackDashboard, cockpit, and widget components |
| AI Experience | Existing Chief of Staff chat, Agent Workspace, and OpenUI |
| Backend | Existing FastAPI services |
| Agent Runtime | Existing Deep Agents + LangGraph integration |
| Workflow | Existing Work engine and post-gate review |
| Capability Gateway | Existing governed gateway, to be extended |
| Data & Semantics | Existing warehouse bindings and NVIDIA Auto Ontology |
| Predictive Intelligence | Existing forecasting, model, and evaluation services |
| Simulation & Optimization | Existing FP&A engines and specialized solvers |
| Model governance | Existing model versions, approvals, and MLflow |
| State & Audit | PostgreSQL, existing run and audit registrations |
| Observability | Existing traces and AI budgets; selectively extend MLflow/OpenTelemetry integration |
| Validation | Pydantic and existing platform/module checks |
| Security | Existing identity, tenant, tool policy, FP&A scopes, and Work roles |

This is a **reuse strategy**, not proof that every component listed is already fully integrated and production-verified. Capability contracts, cross-module orchestration, and unified run tracing still need to be developed.

I would also avoid introducing additional agent, chat-UI, or workflow frameworks by default. First demonstrate that the existing components are insufficient.

---

# Part V — Concrete End-to-End Examples

## 22. Example 1 — “What is the latest EBITDA forecast?”

This is a straightforward financial question, not an autonomous investigation.

| Step | Owner | Action |
|---|---|---|
| 1 | Chief of Staff | Recognizes `FORECAST_READ` |
| 2 | Capability Router | Selects FP&A forecast-read capability |
| 3 | Forecast Service | Determines the official version based on status and scope |
| 4 | Data/Engine | Retrieves the published value or corresponding validated calculation |
| 5 | Verification | Checks period, version, entity, and source |
| 6 | Chief of Staff | Answers with value, status, and source |

**New ML forecast:** no.  
**New official planning version:** no.  
**Autonomous subagent:** unnecessary.

The user can then open the Forecast Widget from the answer.

## 23. Example 2 — “Why is Upstream below budget?”

This is an analytical question. It may need more work, but should not automatically start a large agent loop.

| Step | Owner | Action |
|---|---|---|
| 1 | Chief of Staff | Recognizes `VARIANCE_INVESTIGATION` and scope |
| 2 | Variance Engine | Retrieves/calculates Actual vs Budget |
| 3 | Finance Controls | Checks comparison and reconciliation |
| 4 | Diagnostics Capability | Investigates relevant financial and operational drivers |
| 5 | AI Function | Drafts an explanation based on supported findings |
| 6 | Investigator, if needed | Investigates missing causes with additional sources |
| 7 | Chief of Staff | Returns facts, hypotheses, risks, and next steps |

**New forecast:** no.  
**New variance calculation:** possible.  
**New commentary:** possible.  
**New variance case:** only through the intended detection/case workflow.  
**Autonomous subagent:** only when the investigation warrants it.

In the target design, an ordinary `variance.read` call must not create a case as an unintended side effect. The current `variance.view()` still calls `refresh_cases()`; this must be separated.

## 24. Example 3 — “What if Brent falls by 10% and production decreases by 5%?”

Here the user does not want to read existing financial truth but to explore a hypothetical situation.

| Step | Owner | Action |
|---|---|---|
| 1 | Chief of Staff | Recognizes `SCENARIO_PREVIEW` |
| 2 | Capability Router | Selects the appropriate authorized scenario capability |
| 3 | Scenario Engine | Reads the selected baseline and associated drivers |
| 4 | Scenario Engine | Applies hypothetical changes |
| 5 | Financial Engine | Calculates P&L, balance sheet, and cash flow impacts |
| 6 | Finance Controls | Checks constraints, units, closed periods, and reconciliation |
| 7 | AI Function, if desired | Explains implications and uncertainty |
| 8 | Frontend | Displays an interactive scenario preview with explicit assumptions |

**New simulation:** yes.  
**Existing forecast changed:** no.  
**Scenario saved:** no, unless explicitly selected.  
**Official outlook published:** no.

The user may then save the scenario, compare it with other scenarios, or submit it to the appropriate Work cycle.

## 25. Example 4 — “Prepare our monthly management review”

This is a workflow request, not an isolated KPI question.

The workflow starts from W04 Monthly Reporting and uses the appropriate period, entities, and financial versions.

The execution may then retrieve relevant KPIs, check material variances, collect existing explanations and exceptions, analyze forecast changes, and prepare draft commentary.

AI may create a management summary and proposed actions. The Work engine records who must review the results, what information is missing, which gates apply, and when official publication is permitted.

The Chief of Staff may open and explain the workflow but does not need to own every underlying step.

---

# Part VI — Impact on the Existing FP&A Module

## 26. What exactly remains in place?

This matters because the new agent architecture must not be used as a reason to rebuild working FP&A functionality.

| Existing component | Decision |
|---|---|
| Dashboard engine and existing widgets | Retain |
| Forecast / Drivers / Model widget | Retain |
| Planning tabs: Budget, Forecast, Scenarios, Workforce, and Drivers | Retain |
| Variance Tree, waterfalls, KPIs, and popups | Retain |
| `modules/budgeting_fpa/engine/` | Retain and correct where necessary |
| Predictive Intelligence | Retain as the owner of ML forecasting |
| Scenario Simulation and Optimization | Retain |
| `fpa_plan`, `fpa_scenario`, `fpa_variance_case`, and other FP&A objects | Retain |
| Workspaces, approvals, and post-gate final review | Retain |
| AI Insights and their evidence references | Retain; improve reliability |
| Tenant and data-scope security | Retain and enforce end to end |
| Agent Store and Chief of Staff | Retain; change organization |

### The seven existing workflow families

The FP&A specification defines:

| Code | Workflow |
|---|---|
| W01 | Annual Budget |
| W02 | Forecast Cycle |
| W03 | Budget Management |
| W04 | Monthly Reporting |
| W05 | Investment Project |
| W06 | Workforce Planning |
| W07 | Peer Benchmarking Review |

The current `workspaces.py` also supports `W01S` for budget submissions and has preferences for renewed Planning & Performance process templates. That current implementation must govern migration. We must not blindly reinstate original W01 steps that were deliberately revised later.

**The new agent architecture connects capabilities to these processes; it does not replace their business logic.**

## 27. What must change in the existing code?

*The priorities below form my proposed migration backlog. They do not claim that changes have already been implemented.*

| Priority | Component | Required change |
|---|---|---|
| P0 | `modules/budgeting_fpa/module.yaml` | Decouple features from the requirement for one autonomous agent per feature |
| P0 | Capability Registry | Separate module, capability, AI-function, and autonomous-runtime identities |
| P0 | `sidekick/tools.py` | Expose typed FP&A capabilities instead of relying mainly on generic SQL, forecast-read, and what-if |
| P0 | `sidekick/team.py` | Stop presenting overlapping feature specialists as mandatory separate Deep Agents runs |
| P0 | Variance Engine | Fix open correctness, scope, version, and reconciliation issues |
| P0 | Forecast contract | Explicitly distinguish Predictive Forecast, Financial Forecast, and Official Outlook |
| P0 | Security & Action Policy | Authorize READ, CALCULATE, SIMULATE, SAVE, and PUBLISH separately |
| P1 | `sidekick/crew.py` | Dependency-aware execution, separate concurrency/task limits, and structured results |
| P1 | Dashboard/chat integration | Pass exact dashboard context and result references |
| P1 | Agent Store | Show capability catalogue and technical runtimes separately but linked |
| P1 | Observability | Uniform IDs, actual costs, execution traces, and quality status |
| P2 | Cross-module orchestration | Connect FP&A to Treasury, Commercial, and other operational modules |
| P2 | Proactive Intelligence | Extend scheduled detection, reviews, and governed recommendations |

### Important technical correction

The current `sidekick/tools.py` provides `read_forecast()` and `what_if()`, but does not expose a fully typed set of FP&A actions covering the different financial planning, variance, and scenario capabilities.

The new integration must therefore provide **direct service contracts** instead of asking the Chief of Staff to reconstruct everything through unconstrained SQL.

The existing governed gateway remains the mandatory access point. We must not build a second parallel tool security layer.

## 28. Proposed implementation roadmap

I would organize implementation into six executable phases.

**R1 — Baseline & Correctness**

Document the existing UX, APIs, data, test results, and Agent Registry. Fix the Variance Engine's financial P0 issues and establish which forecast and scenario versions may be official.

**R2 — Capability Contracts**

Introduce one module-oriented Capability Registry, typed FP&A inputs and outputs, authorization rules, and distinctions between execution modes. Make the first capabilities read-only or simulation-only.

**R3 — Chief of Staff integration**

Allow the Chief of Staff to invoke Forecast Read, Variance Calculation, Budget Control, and Scenario Preview directly. Retain the existing agent runtime as a fallback during migration; remove overlapping routes only after comparative testing.

**R4 — Contextual AI & Work**

Connect dashboard context, AI popups, reporting, and existing Work gates to the new capability contracts. Introduce conditional deep investigations with full evidence and execution status.

**R5 — Admin, Observability & Evals**

Build the updated Module Agent Passport, technical capability settings, cost and trace views, and comparative benchmarks. Demonstrate that the new router performs better or costs less where it matters.

**R6 — Enterprise Hardening & Rollout**

Test concurrency, recovery, cross-tenant isolation, stale versions, idempotency, and all formal gates. Then expand the proven pattern to Treasury, Record-to-Report, and other modules.

## 29. Testing and acceptance criteria

Migration is complete only when both financial correctness and user experience remain intact.

| Category | Minimum acceptance criteria |
|---|---|
| **Functional** | Existing dashboards, widgets, Planning tabs, and workspaces remain available |
| **Routing** | Simple read questions do not invoke unnecessary autonomous agents |
| **Forecast** | A read question does not create a new forecast run or official plan version |
| **Scenario** | Preview does not change an official baseline or closed actuals |
| **Variance** | Exact comparator, scope, units, and independent financial reconciliation |
| **Stale data** | Old AI explanations are not presented as current or suitable for sign-off |
| **Authorization** | No access outside user scope or tenant, including through delegated agents |
| **Governance** | No AI approval can bypass a hard control, SoD, or official gate |
| **Reliability** | Retries do not create duplicate scenarios, cases, tasks, or approvals |
| **Observability** | Every capability call, model run, and formal decision is traceable |
| **Performance** | Comparative evaluation of correct answers, p50/p95 latency, and cost per task |
| **Regression** | Existing FP&A and Harness tests remain green and new scenarios are added |

I would compare the current Chief of Staff with feature specialists against the new capability-oriented version on the same set of representative financial questions.

An earlier repository measurement already highlighted a reason to test: 30 of 67 specialist runs performed only read operations that the Chief of Staff could have handled itself. However, any definitive performance improvement must be demonstrated through new measurements.

## 30. What already exists, what is new, and what remains open?

| Component | Current status based on reviewed sources |
|---|---|
| Chief of Staff with Deep Agents | Present in code |
| Functional specialist agents | Present in code |
| Agent Registry and model-run registration | Present in code |
| FP&A dashboard and widget integration | Present in code |
| FP&A financial engines | Present; specific variance problems remain open |
| Predictive Forecasting | Present; official runs require separate governance |
| Scenario Preview and Save | Present |
| Post-gate final review | Present, with documented tests and controls |
| Unified four-mode capability router | **Proposed** |
| Module-oriented agent identity as primary orchestration model | **Proposed** |
| Shared typed FP&A agent tools | **Partial; extension required** |
| Contextual chat with fully structured dashboard references | **Extension required** |
| One harmonized Variance Engine across all FP&A surfaces | **Not yet confirmed; review OPEN** |
| Cross-module multi-engine benchmark | **To be built** |
| All nine module agents operational | **Not demonstrated** |

The FP&A implementation matrix marks many features `VERIFIED_RUNNING` based on previous tests. That is historical verification documentation; no new runtime or browser tests were executed for this outline.

---

## 31. Final architectural decisions

These are the decisions I would record as the foundation for the technical design.

| ID | Architectural decision |
|---|---|
| AG-001 | One Chief of Staff as the central personal AI interface |
| AG-002 | Every business module has one logical intelligent domain, not necessarily one always-running LLM |
| AG-003 | Features consist of reusable, typed backend and AI capabilities |
| AG-004 | Four execution modes: DIRECT, AI_FUNCTION, WORKFLOW, and AGENT |
| AG-005 | READ, CALCULATE, RUN_FORECAST, SIMULATE, DRAFT, SAVE, SUBMIT, and PUBLISH are separate actions |
| AG-006 | Financial engines and the shared semantic layer own financial calculations and definitions |
| AG-007 | Reuse existing published results when the user asks for an existing result |
| AG-008 | New forecast runs, simulations, and formal business versions receive explicit governance |
| AG-009 | Dashboard, Workbench, Chat, and Work are equal entry points to the same capabilities |
| AG-010 | Autonomous subagents are invoked only where task complexity demonstrably justifies them |
| AG-011 | Every execution returns a structured result with scope, versions, verification, and evidence references |
| AG-012 | All permissions and hard financial controls are enforced server-side |
| AG-013 | The existing Work engine remains the owner of formal process state and approvals |
| AG-014 | Extend rather than replace the existing Agent Registry, traces, model governance, and evaluations |
| AG-015 | Budgeting & FP&A is the first reference implementation before expansion across modules |

## Conclusion

**The target architecture is not “a chatbot with nine agents.” It is a financial capability platform with AI embedded at different levels.**

The Chief of Staff understands the user's objective. The Capability Router selects the authorized function. The financial engine performs calculations. An LLM helps where interpretation, investigation, or text generation adds value. The governance platform validates and records the output.

For Budgeting & FP&A this means:

- Existing forecasts are read; new runs occur only through an explicitly authorized execution path.
- Variances are calculated using governed financial logic; AI investigates and explains them.
- Scenarios are simulated against a pinned baseline; saving and publishing are separate actions.
- Budgeting, Workforce, and CapEx retain their deterministic calculations, existing widgets, and business processes.
- The Chief of Staff can combine these components without requiring a separate LLM agent for every feature.

**My first implementation priority is the unified FP&A Capability Contract, followed immediately by the necessary Variance Engine fixes.** This creates the technical foundation for dashboard actions, AI popups, Workflows, and the Chief of Staff to use the same financial results reliably.

### Design sources reviewed

This outline builds on the existing Frontier Finance Harness Engineering outline, the FP&A specification v2, and the current repository. Key files directly reviewed include [FP&A Design](../fpa/DESIGN.md), [Implementation Matrix](../fpa/FEATURE_IMPLEMENTATION_MATRIX.md), [Chief of Staff Runtime](../../auto_ontology/harness/sidekick/agent.py), and the [Variance Engine Review](../reviews/2026-11-20T1655Z-variance-engine-review.md).

The choice to minimize unnecessary agent orchestration and explicitly separate tools, workflows, and autonomous agents was also checked against [OpenAI — A Practical Guide to Building AI Agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) and [Anthropic — Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents).

## Implementation companion — Chief of Staff & Harness Experience V3 (20 November 2026)

The [Chief of Staff & Agent Harness V3 specification](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) expands this target architecture with ten end-user journeys and Execution Trees, UI interactions (including questions, approval and editable-PowerPoint workflows), Deep Agents skills/tools integration, audit and MLflow/OpenTelemetry observability, a license-checked open-source reuse shortlist, and a **dedicated R2 User Memory & Personalization workstream**. It documents existing code separately from proposed changes. A frontend-only 10-experience HTML prototype was delivered with the design conversation; it is not an integrated application.
