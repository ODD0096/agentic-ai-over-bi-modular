# Frontier Finance — Company Brain as Business Source of Truth, Modular Platform & Access Model

**Decision:** APPROVED TARGET DESIGN (Architecture V3 extension), 21 November 2026  
**Implementation status:** **DESIGN / PARTIALLY IMPLEMENTED**, not a claim that Company Brain is currently fully authoritative or that every access rule is enforced today.  
**Related docs:** [Chief of Staff V3 Experience & Roadmap](CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) · [V3 Eval & Release Gates](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md) · [Agent & Capability Architecture](AGENT_CAPABILITY_ARCHITECTURE.md).

### How Company Brain connects to the planned Harness V3.1 upgrade

This is the **authoritative target** for certified enterprise business knowledge and module access. The [Agent Harness V3.1 Technical Upgrade](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) uses it as the **first business-discovery and authorization interface for agents**, rather than handing them broad direct module SQL privileges. Every new finance fact must have source version, approval and exact KPI/entity/period/unit. The user cannot discover a denied forecast even by its object name, relation, count or citation. Approved and released forecast **numeric values** are served from Company Brain (or a governed canonical value reference) after verification.

The nine business modules remain modular in UI, APIs, process ownership and data contracts; **not** one physical database each. CFO and Org Admin module access exceptions apply to tenant-enabled modules but never remove classification/SoD controls. Product analytics, raw OTel/MLflow telemetry and immutable business audit have separate storage and permissions.

**Roadmap:** [root ROADMAP.md](../../ROADMAP.md) starts with **Variance**, then **Predictive Forecasting**, then **FP&A Financial Forecasting**, while building Company Brain contracts and effective access rules in parallel. **Status: planned/partially implemented**, not a deployed universal Brain read API.


## 1. Architectural decision — the Company Brain is the ultimate *business* truth

**Frontier Finance's Ontology + Company Brain is the canonical enterprise *business knowledge, semantic meaning and governed business object* layer.** It is the single, policy-enforced **discovery and read entry point for agents** across the organization's subscribed and authorized modules. Agents find KPIs, calculations, entities, drivers, plans, forecasts, contracts, approvals, workflow results, documents, owners, and relationships there. They should not need to know which module database physically stores each result.

**Important scope of "source of truth":** Company Brain is **authoritative as the business serving / knowledge layer**, not a second uncontrolled ledger. Operational systems and domain-module databases remain the *durable system of record* for transactions, immutable forecast observations, budget versions, formal decisions and original documents. Company Brain exposes the **certified business projection of those records** and the authoritative definitions of what they mean, with exact provenance and freshness. In short:

- **Domain database / source systems:** own the original transaction, numeric record, calculation output and authorization to update or publish it.
- **Company Brain / Ontology:** owns enterprise definitions, canonical object identities and relationships, approved business facts and governed cross-module query semantics. For an agent asking "what is true for this company?", **Company Brain is the first and canonical entry point**.
- **Raw telemetry/product metrics:** live in separate, restricted observability/product analytics storage, **not** in the business Company Brain or a user-facing financial ontology.
- **Audit ledger:** immutable material decision/write records, independent of sampled logs.
- **User memory:** per-user approved preferences, distinct from Company Brain business truth.

A financial KPI can be **materialized as a certified business fact** in Company Brain *only with* a source value/version, metric/period/entity/unit, certification state and current authorization. No disconnected mutable copy. Publishing from the originating module uses a versioned event + idempotent projection and verification. Never declare `PUBLISHED / CERTIFIED / CURRENT` merely because an object exists in the graph.

### 1.1 Logical architecture

```mermaid
flowchart TB
    subgraph UI["Experience layer — equal entry points"]
      DASH["Dashboard & Cockpit"]
      WKS["Module Workspaces"]
      CHAT["Chief of Staff Chat / Contextual AI"]
      REP["Reports & Artifacts"]
      ADM["Admin: Modules, Users, Data, AI & Policies"]
    end

    subgraph APP["Application layer"]
      MODAPI["Module APIs + BFF + authorization"]
      HAR["Deep Agents + LangGraph Harness"]
      CAP["Shared typed Capability Registry / Gateway"]
      WORK["Work Engine + durable business workflows"]
    end

    subgraph MODULES["Independent business capabilities / module packages"]
      FPA["Budgeting & FP&A"]
      R2R["Record-to-Report"]
      PRED["Predictive Intelligence capability + Workspace"]
      OTHER["Revenue · Costs · O2C · P2P · Treasury · Risk · Industry"]
      ENG["Financial / Predictive / Scenario / Optimization Engines"]
    end

    subgraph TRUTH["Company Brain — canonical enterprise business truth"]
      BRAIN["Ontology: governed business objects + relationships"]
      SEM["Metric Registry + Semantic Contracts"]
      FIND["Authorized Object / Metric / Evidence Resolver"]
      KNOW["Company Knowledge: SOPs, documents, findings, policies"]
    end

    subgraph STORE["Durable systems of record (logical separation)"]
      OP[("ERP/Warehouse + source datasets")]
      DOMAIN[("Module data stores / finance versions")]
      PDB[("Predictive model, run, value store")]
      WDB[("Work/approval state")]
      FILE[("Artifact / document storage")]
      MEM[("Personal memory, user preferences")]
    end

    subgraph OPS["Operational platform — separate stores"]
      EVENTS[("Audit + durable event/outbox")]
      TEL[("OTel traces / MLflow / infra telemetry")]
      PROD[("Product metrics / analytics DB")]
      NOTIF[("Notifications + task runs")]
    end

    DASH --> MODAPI
    WKS --> MODAPI
    REP --> MODAPI
    ADM --> MODAPI
    CHAT --> HAR
    HAR --> CAP
    MODAPI --> CAP
    MODAPI --> WORK
    CAP --> ENG
    CAP --> FIND
    CAP --> FPA
    CAP --> PRED
    CAP --> OTHER
    CAP --> R2R
    FPA --> DOMAIN
    PRED --> PDB
    R2R --> DOMAIN
    OTHER --> DOMAIN
    WORK --> WDB
    ENG --> DOMAIN
    OP --> DOMAIN
    DOMAIN -->|"controlled business publish events"| EVENTS
    PDB -->|"controlled run events"| EVENTS
    WDB -->|"approval events"| EVENTS
    EVENTS -->|"idempotent certified projection"| BRAIN
    FILE -->|"scoped metadata / document evidence"| KNOW
    SEM --> FIND
    BRAIN --> FIND
    KNOW --> FIND
    CAP --> EVENTS
    HAR --> TEL
    MODAPI --> TEL
    MODAPI --> PROD
    CHAT -.->|"consented context only"| MEM
    NOTIF --> CHAT
    NOTIF --> WKS
```

**Diagram contract:** "source of truth" refers to the **logical certified business read model**. Approved business data is **backed by** domain transactions and finance stores. Physical boundaries can initially be schemas in the existing tenant-isolated PostgreSQL/warehouse topology; separate deployed database services only where required for scaling, performance, data residency, retention or security. The arrows are conceptual, not evidence that all integrations have shipped.

## 2. Preserve the nine business modules and the platform capability areas

The **canonical product catalog in source** is `modules/_platform/catalogue.yaml`: **9 business modules, 52 catalogued features**. Those module IDs are business entitlements and organizational ownership boundaries:

| Business module ID | Product module | Owns business processes and outputs |
|---|---|---|
| `budgeting_fpa` | Budgeting & FP&A | Budgets, Financial Forecasting / Latest Estimate, Variance, Scenario Planning, Workforce, Project & CapEx |
| `revenue_commercial` | Revenue & Commercial | Pricing, sales and revenue planning, commercial performance |
| `cost_profitability` | Cost & Profitability | Expense management, allocation, vendor spend, cost-to-serve |
| `record_to_report` | Record-to-Report | GL, financial close, reconciliation, consolidation, statutory/reporting |
| `order_to_cash` | Order-to-Cash | Customer contracts, billing, receivables and collections |
| `procure_to_pay` | Procure-to-Pay | Purchase requests, suppliers, invoice matching and payment preparation |
| `cash_treasury` | Cash & Treasury | Liquidity, cash forecasts, working capital, funding and treasury risk |
| `risk_tax_compliance` | Risk, Tax & Compliance | Controls, assurance, financial risk, taxation and audit |
| `industry_extensions` | Industry Extensions | Industry-specific operating and financial capabilities |

**Do not silently replace or duplicate these stable IDs.** The repository additionally contains physical packages such as `modules/fpa_v3`, `modules/budgeting_fpa`, `modules/operations`, `modules/credit_risk` and shared services. A physical folder is an *implementation package*, not automatically a new tenth business module. The catalog differentiates `CATALOGUED`, `PARTIAL` and independently verified features; a catalog entry is not proof all 52 are deployed.

### 2.1 Shared platform domains (horizontal; NOT all separate financial business modules)

Keep the earlier high-level Frontier Finance capabilities visibly distinct from the nine business modules:

1. **Data Integration & Management:** ingestion, connectors, Data Quality, Catalog, Data Products.
2. **Company Brain — Shared Ontology & Semantic Layer:** entity model, financial KPI semantics, governed business facts, SOPs, document/evidence knowledge and accessible provenance.
3. **BI & Digital Diagnostics:** governed analytic views, dynamic dashboard/KPI studio, diagnoses and monthly reporting.
4. **Predictive & Decision Intelligence:** ML experiments, approved predictive forecast runs, Scenario Simulation, Decision Optimization, model risk. Predictive Workspace is a functional UI even if its capability runtime is a shared service.
5. **My AI Sidekick / Chief of Staff, Memory & Personalization:** contextual user experience, bounded investigations, approved personal preferences.
6. **Work / Automation / Collaboration:** business workflow execution, human gates, task management, persistent runs, notifications and artifacts.
7. **Governance & Admin:** module enablement and user assignment, data scopes, versioning, policy, audit, observability and evals.

Each horizontal area has declared dependencies, feature entitlements and service contracts. **Shared** means reusable infrastructure, **not universal user access to its data**. The shared Company Brain is usable by all authorized modules through restricted queries, but the user still sees only their assigned modules and permitted business objects.

### 2.2 Modular package contract (target extension of `modules/_platform`)

```yaml
id: budgeting_fpa
catalogue_id: budgeting_fpa
version: "1.0"
tenant_enabled: true                  # tenant-owned configuration
workspaces: [budgeting, financial_forecast, scenario_planning]
dashboards: [budget_performance, management_review]
capabilities:
  - id: fpa.variance.calculate
    execution_mode: DIRECT
    side_effect: NONE
  - id: fpa.forecast.calculate
    execution_mode: DIRECT
    side_effect: PREVIEW
workflow_templates: [annual_budget, rolling_forecast]
data_contract_refs: [fpa_financial_actuals, fpa_plan_versions]
ontology_types: [BudgetVersion, FinancialForecastVersion, KPI, Entity, BusinessUnit]
publication_events: [budget.version.approved, outlook.version.released]
required_feature_permissions: [budgeting_fpa:read]
observability:
  telemetry_namespace: budgeting_fpa
  audit_policy: finance_material_action
```

This is a **proposed contract extension**, not the current `module.yaml` schema. Reuse the existing module manifest, bindings, registry and Work contracts. Each module owns its Workspaces, APIs, engines, tests/evals, migrations and business events. It publishes typed governed objects into Company Brain through the shared protocol rather than direct cross-module database writes.

## 3. Module access — explicit assignment for normal users, CFO and Admin exceptions

**User decision:** ordinary users are assigned one or multiple enabled **business modules**. A user without an explicit module assignment does **not** get access merely because a module is enabled for the tenant. **CFO and organization Admin receive automatic access to every tenant-enabled module**, without needing per-module assignments. Platform Admin and organization Admin must remain distinct identities.

### 3.1 Three levels of control — never conflate them

1. **Tenant subscription/enablement:** `tenant.modules` (organization modules enabled); even CFO/Admin cannot execute a disabled module for normal business use. Admin can access the management UI to enable it subject to platform licensing/deployment state.
2. **Module membership (navigation and module presence):** ordinary user has explicit assignment to one or more enabled module IDs; CFO/Admin are automatically module-entitled for every enabled module.
3. **Action, object, classification and approval rights:** source-row/entity/BU scope, functional action (`READ`, `CALCULATE`, `SAVE`, `APPROVE`, `PUBLISH`), segregation of duties and sensitive data policy are checked **for all roles**, including CFO/Admin. Full module visibility must **never** silently grant permission to bypass finance approval gates, see restricted HR/PII data or cross tenant boundaries.

**Recommended product semantics:**
- **CFO:** automatic access to all enabled module interfaces and organization-wide *ordinary business reporting data* where their business CFO role is granted; ability to read cross-module governed Company Brain views. A sensitive HR row or case with extra classification requires the corresponding explicit sensitive-data grant. CFO does not automatically become every financial gate approver or system administrator.
- **Organization Admin:** automatic access to all enabled module interfaces and the configuration/admin views, tools and module membership controls. Administration access does **not** by itself certify closed actuals, approve forecast models, publish budgets or see every confidential case/HR record. Business-data access still respects classification and action grants.
- **Other roles:** module-level `ALLOW` grants individually or through controlled role/function groups, allowing multiple module memberships. Existing scope and Work business roles apply *inside* assigned modules. Newly created modules default closed to ordinary users.
- **Module disabled:** no ordinary execution, not even by CFO/Admin; administrative re-enable can be authorized separately.
- **Chief of Staff:** cannot use modules omitted from the principal's **effective** grants. Company Brain search, semantic traversal, result summaries, document citations, counts, vector embeddings and capabilities must not reveal even metadata from denied modules.

### 3.2 Required authorization flow

```mermaid
flowchart TD
    REQ["Chat / Dashboard / Workspace / API / Background Job"] --> ID["Authenticated server-issued identity + tenant"]
    ID --> ENABLED{"Tenant module enabled?"}
    ENABLED -->|"No"| DENY["Deny business module execution"]
    ENABLED -->|"Yes"| ROLE{"CFO or Org Admin role?"}
    ROLE -->|"Yes"| MOD["Module entitlement automatic"]
    ROLE -->|"No"| ASSIGN{"Explicit module or controlled group assignment?"}
    ASSIGN -->|"No"| DENY
    ASSIGN -->|"Yes"| MOD
    MOD --> SCOPE{"Data scope + classification + object ACL?"}
    SCOPE -->|"No"| DENY
    SCOPE -->|"Yes"| ACT{"Action permission + separation of duties?"}
    ACT -->|"No"| DENY
    ACT -->|"Yes"| EXEC["Allowed via Capability / Module API / Company Brain"]
```

**Authorization formula (conceptual):**

`ALLOW = tenant_active AND module_enabled AND (role in {CFO, ORG_ADMIN} OR explicit_module_grant) AND data_scope_allowed AND classification_allowed AND action_allowed AND SoD_allowed`.

The CFO/Admin exception is **module membership**, not a wildcard bypass of all policy checks.

### 3.3 Proposed durable membership and audit data

```text
tenant_module_enablement(tenant_id, module_id, enabled, plan/licence_ref, version)
user_module_assignment(tenant_id, user_id, module_id, status, granted_by, reason,
                       created_at, revoked_at, expiry_at)
module_role_assignment(tenant_id, user_id, role, scope_ref, status)
capability_action_policy(tenant_id, module_id, capability_id, allowed_roles, effect)
data_access_scope(tenant_id, user_id/role, entity, bu, classification, allowed)
module_access_audit(event_id, tenant_id, actor, target_user, module, decision,
                    policy_version, occurred_at)
```

**Use and migrate existing data before introducing new tables**: `auto_ontology/server/packs/admin.py` already stores module access settings as `access_people`/`access_functions` in `org_module_setting`, and people-to-functions in `org_person_function`. `auto_ontology/server/tenancy.py::require_module` uses the tenant's enabled module list and `packs.admin.person_has_module`. `auto_ontology/server/work/permissions.py` has Work roles, including `cfo`, and `tenancy.is_org_admin`. The target requires a normalized effective-entitlement resolver for all channels. **Implemented in M7 B-04 (26 Nov 2026):** `packs.admin.person_has_module` is deny-default — a person named, a person of a named business function, the CFO (Work role `cfo`) or an org admin; no grant row means nobody else. It is checked by `sees` (dashboards), `tenancy.require_module` (module routes), `fpa.scope.require` (every FP&A read/action and Brain FP&A facts), `work.scope_guard.check/viewer` (Work step ownership and evidence) and `modules_denied` (Chief of Staff agent team). Transition: `dev_tools/module_access_transition.py` granted each enabled module without a grant to its members of that day by name, audited as `module_access_migrated`. Open: per-document RAG, cross-module search and artifact downloads (B-01/B-05, M9).

**Migration:** existing tenants/people can have current open access; changing to default deny requires a **measured migration**, explicit admin review of membership grants, temporary grandfathered entitlements where approved, before cutover. Never silently break existing tenant deployments or silently grant data access.

### 3.4 Admin screen

**Admin → Modules → Access** (reuse existing module admin):
- Enable/disable each installed/licensed business module.
- People × Modules matrix (multi-assignment, bulk edit, controlled role groups).
- Show `CFO — All enabled modules (automatic)` and `Org Admin — All enabled modules (automatic)`.
- Show an **effective permissions preview** for a user: enabled modules, available Workspaces, allowed actions and data scope; display sensitive-data exceptions.
- Audit who assigned/revoked and why, with expiry and review date.
- Prevent self-grant of privileged business roles; changes should be attributable and reviewed if they affect sensitive access.
- Hide navigation for unauthorized modules **and deny backend API/data/ontology queries**. Frontend hiding alone is not security.
- Support module activation/deactivation and later addition without reworking chat tools; new business module defaults disabled at tenant level and closed to ordinary users.

## 4. Company Brain publication, discovery and semantic truth

### 4.1 Certified business object layer — Company Brain is more than a dictionary

Company Brain should contain or govern the logical identity and discoverability of:
- Core graph nodes: `Tenant`, `LegalEntity`, `BusinessUnit`, `Department`, `KPI`, `MetricDefinition`, `Currency`, `Period`, `Product`, `CostCenter`, `GLAccount`, `BusinessDriver`.
- Business state objects: `BudgetVersion`, `FinancialForecastVersion`, `OfficialOutlook`, `PredictiveForecastRun`, `ModelVersion`, `ScenarioVersion`, `Workflow`, `Approval`, `Decision`, `Evidence`, `Document`, `InvestigationFinding`, `Artifact`.
- Governance metadata: authoritative source object, module ownership, steward, certification level, source hash/version, `as_of`, freshness/SLA, lineage, ACL/classification and supersession status.
- Approved knowledge: company SOPs, policies and definitions, document chunks with ACL and source citation, executive management commentary **only when verified/promoted**.

A question such as "What is our group EBITDA forecast for Q1 and why did it change?" is resolved by Company Brain by finding the *certified KPI definition*, *currently released FP&A version*, *scope/period*, and *sources/evidence*. An appropriate module read service returns the authorized numeric values. An investigator can traverse into Predictive driver runs, variance explanations or operational documents while preserving entitlements.

### 4.2 Uniform Company Brain resolver for every agent

```yaml
# Proposed tool/capability surface, no blanket raw graph/SQL permission
brain.catalog.search:  {input: [query, effective_module_scope], output: [authorized_object_refs]}
brain.object.resolve:  {input: [object_id, version?], output: [type, status, provenance]}
brain.metric.resolve:  {input: [metric_id, entity, period, comparator, version_policy],
                        output: [typed_value_ref, unit, source, verification]}
brain.relations.traverse: {input: [root_id, edge_types, max_depth],
                           output: [authorized_object_edges]}
brain.evidence.read:   {input: [evidence_refs], output: [ACL_checked_passages]}
brain.capabilities.list: {input: [module_id], output: [authorized_tool_contracts]}
```

All tools receive server-issued **effective identity, tenant, module and data scope**; an LLM cannot supply another user's identity or expand permissions by providing a different module ID. Agent-specific toolsets are restricted and logged by the Capability Gateway. **Agents use Company Brain as the preferred discovery/answer grounding layer**, then invoke the respective registered module capability for reads, calculations or new business actions when appropriate. Company Brain must never let an agent directly approve a Work gate or write a published forecast.

The same semantic resolver should serve **dashboards and Workspaces** where consistent financial definitions are material; dashboards can still use fast governed metric APIs and cached results, not a slow LLM or full graph traversal for every tile.

### 4.3 Publication and consistency contract

```text
Workspace action / Engine output
   -> Module source-of-record DB transaction + mandatory audit/outbox event
   -> Verified business event with object ID, version, data scope, source/hash, status
   -> Company Brain projector validates schema, provenance, entity/KPI and publication policy
   -> Company Brain certified object / graph / metric reference (materialize verified facts when appropriate)
   -> Search, semantic tools, dashboards and authorized agents read it
```

- **Certified object consistency:** every Company Brain business value has canonical source object + version, status and steward. No unverified LLM-extracted number becomes "Company Truth".
- **Eventual synchronization:** if projection is behind, show `PROJECTION_PENDING` / `STALE` and source version rather than fabricate a current certified fact. A source module approval remains recorded in Work even if graph projection fails; serving semantics and business workflow availability are distinct.
- **Idempotency:** `(tenant, module, object_id, source_version, event_type)` dedupe and replay; no duplicate public facts.
- **Scope:** enforce row/object ACL after graph traversal, including relationship existence and document/vector retrieval; do not leak excluded node labels or counts.
- **Metric governance:** metric owner/steward approves definition changes, independently of a human who proposed a changed business figure. Definitions are versioned with impact analysis to dashboards, reports and existing artifacts.
- **Temporal queries:** store `valid_at`/business period and `recorded_at`/as-of. "Latest", "official", "published", and "draft" are unambiguous per module lifecycle.
- **Semantic query contract:** typed result `{business_object_id, metric_id, entity_id, period, unit, value_ref or certified_value, source_version, as_of, certification, evidence_refs, owner_module, data_scope}`.
- **Write authority:** business creation/publish remains through owner module Workspaces/engines and approval gates; only approved projector capabilities modify Company Brain's official business representation.

### 4.4 Clarification — **do not create one physical database per business module**

**Decision clarification (21 November 2026):** A business-module boundary is primarily an **ownership, API, contract, workflow, business-role and logical schema** boundary. Nine catalogued modules **do not** imply nine database servers, nine competing stores of official forecasts or nine company truths. A **single tenant-isolated PostgreSQL/warehouse deployment with module-owned schemas and a Company Brain schema** is a valid and recommended default where it fits scale and security. An existing Predictive data store, ERP or warehouse may remain a separate data source when technical reality requires it; Company Brain still presents one authoritative, authorized business read interface. Physical separation is an exception for operational scale, regulated isolation or different service requirements, **not** a per-module architecture rule.

**Canonical approved object example:**
- FP&A Workspace and its W02 gate approve `FinancialForecastVersion` and the `OfficialOutlook` for Q1.
- The publishing service writes or projects **the complete approved forecast business object to Company Brain**, including its certified KPI values and period series (or a governed typed value reference where too large), owner module, entity/BU, scope, unit, version, approval, source record hash, `valid_at`, `as_of`, freshness, status and lineage.
- **Authorized** users/agents query **Company Brain** and receive that approved forecast. They do **not** have to know or query the FP&A schema. A value may physically live in Company Brain's certified fact table, with the module record retained as the underlying transaction/version evidence.
- **Unauthorized** users/agents must not discover the forecast's name, value, existence, relation, embedding hit, citation, result count or source through Company Brain, dashboards, chat, APIs or exports. Access checks happen **before** a value/evidence enters model context, search results or caches.
- A Predictive model's `official` run is a **different business object** from the W02-released financial outlook. Both are searchable through Company Brain when appropriately authorized, with distinct ownership, approval semantics and version fields.

**Simple physical topology example:** one organization-scoped PostgreSQL database with schemas `brain` (certified business objects, values, semantic graph), `fpa` (draft plans and workflow execution records), `predictive` (model runs and immutable results), `work` (decisions), plus object storage for large binary artifacts and original documents. These schema names are illustrative; reuse the actual current schema and tenant database layout. Product usage analytics and technical telemetry are separate **production databases** per the existing decision. There is no requirement to migrate domain source records into the graph as unversioned copies.

**Central privacy boundary:**
`Brain.read(tenant, user, module_entitlements, entity/BU, classification, action=read, object_id, version_policy)` is evaluated server-side. It checks all relevant source-object rights and tenant membership, including when joins cross modules. CFO and Org Admin receive module access to all tenant-enabled modules, **not** automatic access to sensitive classifications or to actions such as approving budgets. Deny by default for all other users without the relevant explicit module assignment.


## 5. Physical data/storage separation and telemetry

The design calls for **modular ownership**, not necessarily nine independent physical PostgreSQL clusters on day one.

| Logical store | Owner | Contents | Company Brain access |
|---|---|---|---|
| Tenant source integrations / warehouse | Data Integration | SAP / SQL / operational data, ingested source records | Approved data products and controlled semantic references |
| FP&A domain store | Budgeting & FP&A | Plan and budget versions, driver sets, calculations, W02/Work references | Certified objects, metric values and provenance |
| Predictive domain store | Predictive Intelligence | Specs, datasets, model versions, runs, predicted values, MLflow run IDs | Certified forecast objects/metadata and approved value refs |
| Work/Decision store | Work Platform | Process steps, approvals, human decisions, evidence | Verified workflow state and decision links |
| Document/Artifact store | Company Knowledge / Artifact | Contracts, SOP files, slide decks, PDF and native docs | Governed evidence chunk refs and artifact lineage |
| **Company Brain store** | **Ontology & Semantics Team** | Typed graph/object IDs, company business facts, definitions, relationships, certifications, source snapshots, ACL-aware index | **Canonical business read/knowledge model** for authorized users/agents |
| Personal Memory store | Per-user preference service | Opt-in personal preferences, saved working context | No automatic business-fact write |
| Audit store | Security/Compliance | Append-only approval/write/access logs | Selected non-sensitive audit receipts only, not raw log duplication |
| **Product Metrics / Telemetry DB** | **Platform Operations** | Page views, feature adoption, completion funnel, performance KPIs, request counts and costs | **Not a general business Company Brain source** |
| **Observability / MLflow / OTel store** | **Platform Operations & ML Engineering** | Spans/traces, model usage, latency/errors, infrastructure telemetry and evaluations | References/health summaries for Admin only, not raw sensitive spans |

**Product metrics ≠ business KPIs.** "How many people used Scenario Planning this month?" belongs in the product analytics store; "What is our forecast closing cash?" belongs to finance Company Brain with a verified FP&A source. Separate storage, encryption, retention, sampling and access controls. **Production target: separate physical databases/stores** for (1) **Product Analytics** (adoption, events and funnel metrics) and (2) **Observability/MLflow/OpenTelemetry** (spans, traces, model usage, latency and errors), with independent credentials, retention, encryption, scaling and backups. Development or an initial pilot may temporarily use strictly isolated schemas/credentials, explicitly marked transitional. **Business audit records** remain their own durable compliance ledger; neither raw product analytics nor raw telemetry is indexed in the Chief of Staff's general business Company Brain.

### 5.1 Budgeting & FP&A Workspace as the first module reference implementation

Use the [Budgeting & FP&A nine-workspace visual & functional blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md) for the actual Workspace UI and contracts: WS1 Targets & Assumptions, WS2 Annual Budget, WS3 Interval Close, WS4 Variance & Commentary, WS5 Forecast / Latest Estimate, WS6 Scenario & Decision Support, WS7 Management Reporting, WS8 In-year Budget Changes, WS9 Year-end Carryover. The four user-supplied screenshots establish the catalogue cards, numbered stage timeline, distinct yellow G1/G2 milestones and five-step New Workspace wizard.

These are **nine process/workspace types inside the single business module** `budgeting_fpa`, **not nine separately deployed applications or database servers**. Each produces versioned FP&A/Work state and, only after governed certification, discoverable Company Brain business objects and numeric values. Ordinary users need the enabled module and permitted entity/BU/action scope; CFO/Admin get tenant-enabled module navigation but not sensitive data or finance-approval bypass.


## 6. Illustrative end-to-end journeys under the new rules

### 6.1 FP&A annual budget — single owner, Company Brain discoverability

```text
FP&A Workspace (authorized module member)
 -> Work: Budget Cycle W01; steps, owners, controls
 -> FP&A Engine: calculate budgets + 3 statements
 -> Finance review + human approval
 -> FP&A DB: approved BudgetVersion vN + source/approval version
 -> Outbox: budget.version.approved
 -> Company Brain: certified BudgetVersion + KPI/Entity/Period/Approval relations
 -> Dashboard/CFO/assigned FP&A user/authorized agent:
    reads certified budget values and provenance, never draft figures as published
```

### 6.2 Production ML forecasting vs financial forecast

```text
Predictive Workspace (authorized predictive feature scope)
 -> Predictive engine: governed ModelVersion and ForecastRun
 -> Predictive DB: immutable official/exploratory run + dataset/model quality
 -> Company Brain: ForecastRun -> ModelVersion -> KPI -> Entity -> Period
 -> FP&A Workspace: explicit authorized driver import + Three-Statement calculation
 -> FP&A DB: draft FinancialForecastVersion
 -> W02 Work review/release -> FP&A DB: OfficialOutlook
 -> Company Brain: certified OfficialOutlook and source Predictive-run link
 -> CFO cross-module read: group financial outlook + predictive driver evidence
```

### 6.3 CFO and analyst experience

- User with only `budgeting_fpa` sees its Workspaces and certified FP&A business data. Company Brain search never returns restricted Treasury/Risk object titles, metadata or values.
- User assigned `budgeting_fpa` + `cash_treasury` sees both, can navigate their Workspaces and ask cross-module cash questions; actions remain governed by their business roles and entity scope.
- CFO automatically sees **all tenant-enabled business modules** and authorized organization-level business truth and cross-module dashboards; cannot bypass approval gates or privileged HR classification.
- Org Admin automatically sees **all tenant-enabled business modules** and administration UI; can configure membership and policies, but cannot unilaterally approve a personally proposed budget or override a failed finance control.
- Platform Admin has infrastructure responsibilities; not automatic access to another tenant's confidential finance objects.

## 7. Roadmap and implementation ordering

| Milestone | Deliverable | Notes / test gate |
|---|---|---|
| A0 — Catalog & identity baseline | Freeze the 9 catalog module IDs; map physical package / workspace / shared capability to owner module | Keep existing `modules/_platform/catalogue.yaml` and registry; do not invent deployed modules |
| A1 — Module entitlement resolver | User↔module assignment, multi-module membership, CFO/Admin all-enabled-module exception, normalized authorization at UI/API/Gateway/Brain | Deny normal unassigned users; preserve tenant enabled status and separate data/action rights; migration needed |
| A2 — Company Brain business truth contract | Business object registry, canonical KPI and certified object/version/read API, metadata/provenance, ACL-aware resolver | Agents discover via Brain; object types and approved status versioned |
| A3 — Domain publication adapters | FP&A, Predictive, Work, documents and artifacts event/outbox adapters to governed projections | Idempotent, stale-safe, exact source version and authorization |
| A4 — Product metrics & telemetry separation | Separate product analytics and platform telemetry schema/database, privacy, TTL and access | No raw telemetry injected into business Company Brain |
| A5 — Harness/COS integration | Brain-first agent tool resolver, effective module entitlements, constrained source reads; cross-module CFO capabilities | No unauthorized module exploration, hallucinated metric or broader role grants |
| A6 — Workspace and dashboard parity | Same certified business object, version, scope and metric semantics across Dashboard, Workspaces and Chat | Official releases and stale projection correctly represented |
| A7 — Governance, Admin & Eval release | Admin module assignment matrix; append-only audit; finance/evidence/permissions tests; migration and rollout flags | All critical RBAC/ABAC and tenant tests pass before removing legacy open access |

**Recommended sequencing:** First A0/A1 identity + data scopes, then A2/A3 business truth, and implement A4 separately. Do not flip legacy open access on live tenants without assignment review. Audit and P0 finance correctness are prerequisites, not an afterthought.

## 8. Mandatory acceptance tests (additional to Chief of Staff V3 evals)

- **MOD-01:** Tenant-enabled module `A`; ordinary user with zero module grants sees no module A dashboard/workspace/agent tool/API/object in the Company Brain.
- **MOD-02:** A user assigned modules `A` and `B` sees both but cannot see `C`; module boundaries respected in UI, Gateway, semantic resolver, vector/doc search and Work.
- **MOD-03:** A CFO needs no per-module grants for **all enabled** modules; CFO does not get disabled modules or automatic finance approval rights/PII bypass.
- **MOD-04:** Organization Admin needs no per-module grant for all enabled modules/admin configuration; no automatic business approval, no other tenant's data.
- **MOD-05:** Removing module membership revokes access immediately on new requests, notification link, queued agent, chat result retrieval and artifact download.
- **MOD-06:** Module available via a business function, user group or direct grant is resolved consistently and audited; no accidental default-open fallback.
- **MOD-07:** Disabled/licence-unavailable module remains inaccessible to user/CFO/Admin for normal execution, with administrative management separately authorized.
- **MOD-08:** Multi-module user may read legitimately joined facts from Company Brain, but cross-module joins are constrained by each involved source object's rights.
- **MOD-09:** CFO/Admin impersonation or user-supplied role/module claims are ignored; only server-issued principal and grants count.
- **BRAIN-01:** Identical verified metric/period/entity/unit/version across Chat, Dashboard, Workspace and report from canonical Brain resolver.
- **BRAIN-02:** Publishing a budget emits source event; Brain stores certified object and exact source/version/provenance; no result if approval gate fails.
- **BRAIN-03:** Predictive official run and W02-released official outlook have different types/status and can link without accidental promotion.
- **BRAIN-04:** Projection retries are idempotent; stale or pending projection is not advertised as current business truth.
- **BRAIN-05:** Unverified document/LLM answer cannot write a certified business fact or official metric definition.
- **BRAIN-06:** Metric definition changes are versioned and steward-approved, and their downstream dependencies are discoverable.
- **BRAIN-07:** A denied module's object name, edge, citation, count, document passage and vector embedding hit are all redacted/refused.
- **BRAIN-08:** The answer can point from an ontology business fact to the exact authoritative source record and its approved policy/decision.
- **TEL-01:** Product usage event does not become a business fact/metric in Company Brain.
- **TEL-02:** Raw agent/OTel spans cannot be searched by ordinary module analysts or unrestricted business agents.
- **TEL-03:** Metrics/telemetry storage has independent retention, privacy/PII rules, access, cost controls and failure isolation.
- **TEL-04:** Telemetry export fails while a harmless governed direct read succeeds; a missing mandatory finance audit record still blocks material business action.

These IDs are **proposed cases; not tests already implemented/executed**. Record exact commands, source commit, fixtures, expected and observed, coverage, role/module matrix and artifact/run/trace IDs for every release.

## 9. Source status and known gaps

**Confirmed existing in repository (static inspection only):**
- `modules/_platform/catalogue.yaml` defines **nine business modules, 52 features**, while the module folder registry handles concrete implementers.
- `auto_ontology/server/tenancy.py` models tenant-enabled modules and tenant membership; `tenancy.require_module` applies an access check.
- `auto_ontology/server/packs/admin.py` exposes Admin → Modules, `org_module_setting.access_people/access_functions`, person business-function assignments, module-specific dashboard visibility, and protected mutation with audit.
- `auto_ontology/server/work/permissions.py` contains distinct CFO and business roles; organization Admin is separate and cannot automatically decide finance workflow gates; FP&A has additional scoped access rules.
- `auto_ontology/server/metrics/` stores organization-specific, versioned, governed metric definitions.
- `auto_ontology/server/work/store.py` persists workflows, decisions, evidence and outbox; `predict/store.py` and FP&A stores persist forecast/plan data.
- Existing semantic/ontology, search and knowledge components exist, but **not all Company Brain projections and a complete unified agent discovery interface are implemented or independently verified**.

**Not yet implemented as a verified unified system:**
- Company Brain as *one complete certified enterprise truth serving layer* for all nine business modules.
- Default-deny user↔module assignments and **CFO all-enabled-module exception** across all UI/Backend/agents.
- Standardized per-module publication adapters, fully governed business graph materialization and cross-module certified KPI resolution.
- Separate product analytics/telemetry physical DB(s) and associated privacy/retention policies (must be checked in deployment before marking implemented).
- Full Company Brain-only business discovery enforcement for every agent and all vector/document entry points.
- End-to-end tests for the above; source inspection cannot establish production pass.

**Boundary:** This document records an architectural decision in project GitHub, not a DB migration, production access-policy change, new entitlement grant or implementation of any service. The official runtime still requires code changes, incremental migration and executed evals before the target behavior is achieved.
