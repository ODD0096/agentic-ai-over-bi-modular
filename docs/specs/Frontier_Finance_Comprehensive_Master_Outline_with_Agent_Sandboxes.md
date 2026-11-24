# FRONTIER FINANCE — Complete Master Outline (including Agent Sandboxes)

**Datum:** 17 november 2026  
**Type:** doelarchitectuur, product-outline, engineering-controlmatrix en implementatievolgorde  
**Basis:** volledige productbespreking, de huidige `ayoubse/Agentic-AI-over-BI`-repo en de aanvullende `ayoubse/Frontier-Finance`-productcatalogus, de transcriptie van 46 screenshots, en de eerdere masterarchitectuur.  
**Bewijsdiscipline:** `Bestaand in code` ≠ `gedocumenteerd` ≠ `met test geverifieerd` ≠ `ontwerpvoorstel`. De voorgestelde structuren hieronder zijn **niet** stilzwijgend geïmplementeerd.  
**Naamgeving:** het product is **Frontier Finance**; de enige zichtbare AI-persoonlijkheid is **Chief of Staff**. De productmappen krijgen **geen V48-prefix**. Budgeting & FP&A is **één module** met features; geen afzonderlijke modules per feature.

## 0. Executive architecture decisions

1. **Modular monorepo, one product.** Preserve existing Next.js/FastAPI stack and datasets; establish explicit boundaries before moving paths.
2. **Nine business modules, 52 features.** Each module has features, data contracts, dashboards, widgets, workflows, agents, evals and permissions. Shared engines are horizontal capabilities, not separate finance modules.
3. **One global UI system.** One navbar/app shell, dashboard layout/switcher, widget registry/renderer, chart library, inspector/modal design, design tokens, Admin shell. Tenant differences are configuration and permissions, not code forks.
4. **Chief of Staff** orchestrates Deep Agents, LangGraph, governed capability invocation, multi-agent investigations, persistent work, autonomous-but-authorized monitoring and documents/media. It does **not** own finance truth or business approvals.
5. **Per-agent sandbox, mandatory.** Every delegated agent instance receives a separately scoped private workspace; every agent with execution/file modification/browser activity gets an isolated sandbox runtime with controlled network/filesystem/resources; high-risk code requires strong runtime isolation. No production shell on the API host.
6. **Multimodal semantic foundation.** Structured tables, documents, email, spreadsheets, PDFs, images, video, audio, geospatial/time-series, external sources. Original data stays in its authoritative store; ontology links objects, evidence, time and actions. Never make embeddings or an LLM extraction the authoritative GL.
7. **Auto-Ontology is one technology.** Preserve NVIDIA-origin code and licensing; wrap semantic provider APIs without rebranding the whole platform as Auto-Ontology.
8. **One finance calculation authority, one Work/approval authority, one metrics registry, one widget registry, one agent registry and one governed capability gateway.** No duplicate engines when building new features.
9. **Cloud-agnostic, fully on-premises/air-gap reference design** with pluggable infrastructure/model/source/storage/identity/sandbox adapters; cloud is an option, not a dependency.
10. **Security and quality by design.** ISO/IEC 27001/27002/27017/27701/42001 reference mappings; threat modeling, tenancy, RBAC/ABAC, SoD, least privilege, OWASP for LLM/MCP/sandboxes, audited decisions and policy versions.
11. **IaC, reproducibility, tests, release discipline.** OpenTofu/Terraform, provider-neutral Helm, artifact/image provenance, SBOM, migrations, offline builds, restore drills, CI security/UX/finance gates.
12. **Incremental migration only.** Explicit backward compatibility, run parity/evidence, feature flags, and rollback for every slice.

## 1. Product strategy, scope and commercial design

### 1.1 Mission and differentiation
- Enterprise AI Operating System for Finance: `Understand → Diagnose → Predict → Simulate → Optimize → Decide → Execute / Monitor`.
- Customer outcomes: faster financial close; reliable reporting; forecast accuracy; capital efficiency; improved working capital; lower process cycle times; fewer unsupported decisions; accountable human approvals.
- Positioning inspirations: Anaplan-style connected planning; TextQL-style natural-language data investigation; Palantir-like ontology and operational decision workflows; Cowork-like agent workspaces; governed finance-specific engines.
- Do not clone vendors or claim feature parity; benchmark business outcomes and workflow quality.

### 1.2 Buyers, users and roles
- Platform Owner, Platform Security Administrator, Organisation Administrator, Data Engineer, Data Steward, Business Ontology Steward, AI/Model Administrator, Solution Architect, Integration Engineer.
- CFO, VP Finance, Head of FP&A, Controller, Finance Analyst, Treasury, Risk Manager, Tax, Procurement, Operations, Business Unit Owner, Budget Owner, Project Owner, Auditor, Approver, Contributor.
- Role grants are server-side, contextual to tenant, entity, geography, feature, KPI, document classification, approval mandate and purpose; support service and agent identities separately.

### 1.3 Commercial packaging
- Module and feature entitlements; editions; connectors; compute/sandbox quota; model/inference budgets; retention/region/data sovereignty options; customer-managed keys where required.
- Metering must be explainable and must never expose one tenant's cost or usage to another.
- White label/brand choices are governed token-level overrides only, never independent frontend forks.

## 2. Canonical product catalogue — 9 modules, 52 features

### 2.1 Budgeting & FP&A (6 features)
- **Budgeting:** calendar/cycles, targets, driver-based and zero-based plans, top-down/bottom-up, submissions, versions, locks, approvals, baseline, budget monitoring.
- **Forecasting:** rolling outlook, statistical/ML forecasts, validation, overrides, release, actual-to-forecast accuracy, drivers, uncertainty.
- **Performance Analysis:** P&L, balance, cashflow, KPIs, bridges, variances, anomaly investigation, Digital Diagnostics, management review and commentary.
- **Scenarios & Strategy:** driver library + driver impact combined, sensitivity sliders, scenario branches, Monte Carlo, constraints, proposed decisions and comparison.
- **Workforce Planning:** FTE, vacancies, start/end dates, payroll costs, benefits, location, privacy, capacity and hiring alternatives.
- **Project & CapEx Planning:** AFE/project budgets, commitments, change requests, cost-to-complete, NPV/IRR, milestones, scenario portfolio and approval.

### 2.2 Revenue & Commercial (4)
- Revenue Planning; Pricing & Optimisation; Sales & GTM Planning; Commercial Performance. Relevant contract/currency/price/vintage rules, CRM cohorts, booked vs billed/recognized/collected distinctions, customer margins and profitability.

### 2.3 Cost & Profitability (5)
- OpEx & Expense Planning; Spend & Vendor Analytics; Allocations & Chargebacks; Product Costing; Profitability & Cost-to-Serve. Include allocation integrity, vendor contracts, committed vs actual spend, unit costing, overhead attribution and savings realization tracking.

### 2.4 Record-to-Report (9)
- GL Analyzer & Accounting; Accruals & Deferrals; Fixed Assets; Lease Accounting; Reconciliation & Close; Journal Management; Intercompany Accounting; Consolidation; Reporting, Disclosure & IFRS 18. Include period locks, journal review, audit, accounting policy, eliminations and statement consistency.

### 2.5 Order-to-Cash (6)
- Customer & Contract Operations; Billing; Accounts Receivable; Collections; Cash Application; Credit Losses & Reconciliation. Controls: collections vs payments, credit losses, payment matching, revenue recognition and customer evidence.

### 2.6 Procure-to-Pay (7)
- Purchase Requests & Commitments; Supplier Management; Invoice Processing; Matching & Exceptions; Accounts Payable; Payment Preparation; Reconciliation & Performance. Controls: supplier screening, POs, 3-way match, duplicate detection, payable approvals, SoD and bank detail protection.

### 2.7 Cash & Treasury (6)
- Cash Visibility; Cash Forecasting; Working Capital; Funding & Debt; FX & Treasury Risk; Treasury Operations. Control payment execution and bank access separately from model-produced recommendations.

### 2.8 Risk, Tax & Compliance (6)
- Financial Risk; Internal Controls; Fraud & Anomaly Investigation; Tax Accounting & Planning; Country & Regulatory Packs; Audit & Assurance. Regulators and country packs are jurisdiction-specific and must not be presumed correct without expert review.

### 2.9 Industry Extensions (3)
- Supply Chain Finance & IBP; Retail Finance; Public Finance & Grants. Design industry-specific variants and adapters, not new shared platform engines.

### 2.10 Product catalogue contract
- Stable `module_id` + `feature_id`, display name, taxonomy, description, value, personas, permissions, dependencies, required data products and contracts, dashboards, widgets, skills, agents, workflows, settings, feature flags, upgrade/deprecation paths.
- States: `CATALOGUED`, `DESIGNED`, `PARTIAL`, `VERIFIED_RUNNING`, `BLOCKED`, `DEPRECATED` (map to real existing enums; do not introduce fictional compatibility).
- Preserve legacy IDs (`budgeting_fpa`, process instances, audit references, `fpa_*` stores) and aliases.

## 3. Global UI/UX: one product across tenants

### 3.1 Shared information architecture
- Global app shell, `NavRail`, TopBar, tenant context, theme, localization, notifications, global search, command palette, breadcrumbs, profile, presence, accessibility.
- Navigation: Home / Cockpit, Dashboards, Widget Library (entry point available contextually), Chief of Staff, Work, Projects/Process Workspaces, Reports, Data/Catalog, Modules, Admin (authorized only).
- Modules and features appear according to permissions/entitlements; their activation must not create a different navbar implementation.

### 3.2 Global dashboard contract
- Retain existing ECL-Narrator-inspired `PackDashboard` and `DashboardSwitcher`, All Dashboards as the first stop, consistent period/entity/version filters, card grid, source/methodology inspectors, export.
- Shared widgets: KPI/scorecard, donut/pie, time series, bridge/waterfall, financial statements, heat map, decomposition tree, bullet/gauge where justified, scenario distribution, sensitivity/tornado, forecast fan chart, tables, process timeline, operations maps.
- Reuse original user-approved chart style and centered glass analysis pop-ups. Do not replace with unrequested drawers.
- Custom dashboards: private/shared/organization templates, saved views, placements, widget instances and revisions; same renderer and permission checks.
- Clearly label `ACTUAL`, `BUDGET`, `DRAFT`, `OFFICIAL_FORECAST`, `SCENARIO`, `PREDICTED`, `QUALIFIED`, `NOT_READY` and AI-derived content.

### 3.3 Widget system
- Canonical definition, immutable revision, instance, placement, provider, filter schema, metrics refs, data-product refs, result hash, value class, evidence links, access, visualization contract and fallback state.
- Widget Library/Studio, Inspector, Analyse modal, embeddable Work/Chief of Staff artifacts; no SQL formulas or business calculations copied into frontend.

### 3.4 Chief of Staff experience
- One conversation, multimodal attachments, live investigation plan, subagent activity timeline, evidence chips, inspect sandbox output, task/workspace handoff, prepared reports and a reviewed action queue.
- Direct, investigation, workflow, proactive and computer-use modes; background tasks persist across sessions where allowed.
- Show status `prepared`, `proposed`, `needs review`, `verified`, `failed`, `blocked`; human oversight is never disguised as autonomous approval.

### 3.5 Work and processes UX
- Home priorities, process workspace, investigation cases, collaborative requests, owner queues, approvals, dependencies, deadlines, decisions, commitment follow-up, audit and export.
- Compact desktop-first layout with internal scrolling, responsive/mobile, keyboard navigation and accessibility.

## 4. Mandatory AI-assisted design system engineering

### 4.1 Source of design truth
- Existing `.claude/skills/frontier-design-system/SKILL.md`, `CLAUDE.md`, user-approved source screenshots, existing `PackDashboard`, `NavRail`, `InsightModal`, `WidgetRenderer`, `AdminShell`, chart library and CSS tokens.
- Separate component library, design tokens, patterns, approved screenshot bank, visual rules, interface examples and UI Anti-Patterns.
- One token/pattern change must propagate across every tenant, including Admin where shared primitives are used. Organization brand customization is constrained by policy.

### 4.2 Claude mandatory UI pipeline
1. Read design system and relevant UI code.
2. Find approved screenshots/patterns, record origin/rights and applicability.
3. Extract structured UI specification: spacing, typography, dimensions, breakpoints, iconography, content density, states, expected interactions, accessibility and screenshots.
4. Choose existing components, create new component only after inventory and design review.
5. Implement and wire real authorized data (or labelled synthetic fixtures).
6. Run browser screenshots at 1440×900, 1280×760, 390×844, light/dark and role/tenant variations.
7. Run Playwright `toHaveScreenshot`, keyboard/contrast/overflow/console checks, popup opened/closed, error/loading/denied states.
8. Save before/after/diff and changelog. Never auto-approve or auto-regenerate baseline screenshots.
9. Promote a reviewed new pattern to shared design documentation/Storybook, not tenant-specific code.

### 4.3 Screenshot management
- `docs/design/references/manifest.yaml` with source, timestamp, feature, page, author/rights, approved state, viewport, theme, tenant data sensitivity, linked components and test snapshots.
- Public fake/demo screenshots only in Git when redistribution approved. Real customer captures reside in encrypted ACL-controlled private object storage with retention and redaction.
- Screenshot references are *visual evidence*, never evidence that a backend capability is implemented.

## 5. Admin Console — control plane

### 5.1 Administrator roles
- Platform Administrator and Organisation Administrator share Admin shell but have different server-controlled authority; optional Data Steward, AI Admin, Model Risk, Security, Auditor and Process Admin.

### 5.2 Admin sections (all part of one Admin)
- Overview/operational health/usage/alerts; Organisations and environments; People, identity, SSO/SCIM and roles; Modules & Features, entitlements, defaults, dependencies and releases.
- Dashboard & Widget Studio, layouts, revisions, approvals, publishing and permissions.
- Data Connections, Data Operations Pipeline Studio, catalog, data products, quality, reconciliation, exceptions, lineage, certification and health.
- Ontology Studio, business terms, entity resolution, relations/actions, KPI and metric registry, provenance.
- Document/Media/Knowledge Studio: source connectors, OCR/transcripts, parsers, indexes, retention, reindexing, DLP, ACLs, knowledge evaluations.
- AI Model & LLM Integrations: providers, model catalog, capability tests, selection/fallback, API keys, residency, quotas, cost and audit.
- Chief of Staff/Agent Studio: agent identity, prompt/skill versions, tool and capability grants, evals, model routing, run logs, memory, policies and autonomy controls.
- **Agent Sandbox Admin:** live sandbox list, tenant/run/agent ownership, type, runtimeClass, CPU/RAM/GPU/storage/quota, commands policy, network allowlist, session artifacts, lifecycle, kill/revoke, isolation metrics, expiration and forensic audit.
- Process Studio, templates, role matrices, segregation of duties, approvals, work monitoring, SLA/escalation.
- Notifications/Integrations/External Intelligence/market data; Quality/Tests/Evals; Security/Policy/Audit/ISO evidence; Deployment/Secrets/Cache/Backups/Observability; Branding/Localization.

### 5.3 Admin provider setup
- API connectors for OpenAI, Azure OpenAI, Anthropic, cloud inference, on-prem OpenAI-compatible/vLLM/Ollama where approved; embedding, reranking, transcription, vision and document providers separately.
- Other integrations: SAP/ERP, Postgres/SQL Server/Oracle/Snowflake/Databricks, SharePoint/Microsoft Graph, file shares, DMS, Email/Calendar, CRM/HR, market data, identity, notification, storage, web, browser and observability.
- Form fields: provider ID, adapter/version, endpoint, data classification, egress region/residency, TLS/certificates, secret reference, supported modalities, context, model cost, health, retry, circuit breaker, budget and failover.
- Admin operations: test and validate connection, test actual model capabilities, activate/deactivate, rotate secret without readback, manage tenant-specific credentials, audit config changes, view rates and token costs.
- Provider unavailable/unauthorized/offline means a clear error or policy-approved fallback, never silent data transfer to another model.

## 6. Data Integration, Governance and Data Products

### 6.1 Separate pipelines
- **Business data movement:** source → raw/bronze → normalized/silver → finance-curated/gold → certified data products.
- **Metadata:** catalog/schema, business terms, lineage, profiling, ontology compilation; not the movement of business facts.
- **Documents/media:** binaries → metadata/ACL → malware scan → parse/OCR/STT → segments → links and indexes → reviewable claims.

### 6.2 Enterprise connectors and source strategies
- Batch, incremental, CDC, event stream, API/webhook, virtualized/federated read, file feed, human-upload, managed ingestion; one clear execution owner per pipeline/asset.
- Build source-specific adapters rather than binding finance logic directly to physical client table names.
- Idempotent extraction, watermarks, retries, backfills, deletion/tombstones, schema evolution, dead-letter queues, quarantine, backpressure.
- Keep event/transaction time, `known_at` / `available_at`, valid/effective time and source version distinct to prevent lookahead/leakage.

### 6.3 Data quality and reconciliation
- Completeness, uniqueness, referential integrity, sign conventions, currencies, units, closed-period guard, GL/BS/CF tie-outs, commitments, intercompany, reconciliations, lineage/provenance and sensitive-data controls.
- Hard checks stop publication; soft checks need disclosed limitations; no fake `PASS`; quality exception queue with owner, priority, SLA and evidence.
- Data products are versioned, owners assigned, contracts tested and certified through named approval; source-seeded does not imply ETL-proven.

### 6.4 Data catalog and management console
- Source browser, search, metadata, glossary, business meaning, classifications, searchable lineage, impact analysis, freshness SLA, cost and ownership, certification status and APIs.
- Data Operations (Admin): connector lifecycle, run monitor, schedule, backfill, quality checks and correction review.
- Dagster OSS preferred candidate for data asset orchestration only after POC; avoid duplicate metadata schedulers and schedule owners.

## 7. Shared Ontology and Multimodal Knowledge

### 7.1 Core object model
- `Organisation`, `LegalEntity`, `BusinessUnit`, `Account`, `CostCentre`, `Product`, `Customer`, `Supplier`, `Contract`, `Invoice`, `PurchaseOrder`, `CashFlow`, `Project`, `Asset`, `Well`, `Risk`, `KPI`, `Budget`, `Scenario`, `Forecast`, `Decision`, `Task`, `Person`, `Policy`, `Source`.
- Ontology object types, property definitions, link types, measures, units, permissions, provenance, semantic mappings, actions and derived read models; no second Work process store.

### 7.2 Unstructured/multimodal objects
- `KnowledgeAsset`, `DocumentVersion`, `DocumentPage`, `TableExtraction`, `SpreadsheetCellRange`, `ImageRegion`, `AudioSegment`, `VideoFrame`, `TranscriptSegment`, `MediaAsset`, `ExtractedEntity`, `Claim`, `EvidenceReference`, `SourceRevision`, `OntologyLinkProposal`, `ReviewDecision`.
- Original PDFs/media in versioned object storage; extracted text, bbox/page/timestamps in derived store; dense/sparse index in pgvector/FTS or a tested alternative; ontology points to both source and business object.
- A PDF contract clause and ERP contract field are different evidence classes. LLM extraction is a proposed claim, not certified ledger truth.

### 7.3 Entity resolution and temporal semantics
- Link `Supplier → Contract → PurchaseOrder → Invoice → GL → KPI/EBITDA`; `Well → Asset → Production → Forecast`; `Meeting → Decision → WorkItem`.
- Each link has source id/version, tenant, confidence and trust status, `effective_at`, `observed_at`, `available_at`, owner, permission, review status and verification evidence.
- Explicit conflict resolution, duplicate detection, contradiction reporting, ontology versioning and mapping rollback.

### 7.4 Retrieval architecture
- Hybrid lexical + dense search + ontology graph expansion + metadata/temporal filters + reranking and source-scope controls.
- ACL first, after retrieval, on preview and on export; deletion/revocation invalidates evidence links/caches/indexes.
- Evaluation: retrieval recall@k, precision, source attribution, exact page/bbox/time locators, false-claim rate, multi-hop relation accuracy, cross-tenant adversarial tests.
- Company Brain, SOPs, business memory and personal memory are separate trust stores: user preference is not company policy, retrieved SOP is not an execution command.

## 8. Horizontal intelligence engines (reused across modules)

### 8.1 BI & Digital Diagnostics
- KPI Studio, dynamic dashboards, descriptive analytics, variance trees/bridges, exception detection, data diagnostics, root-cause hypotheses, diagnostic cases, drill-to-transaction and source documents, commentary, Monthly Business Review.
- A root-cause explanation is a supported hypothesis until validated; no false causal inference from correlation alone.

### 8.2 Prediction Engine
- Discovery and target feasibility; dataset grain/availability, quality gates; baselines; rolling-origin backtests; ETS/ARIMA/Theta/tree/boosting where suitable; bias/accuracy/coverage; model comparison; uncertainty intervals; SHAP/driver explanations; artifact and dataset hashing; version governance; reviewer independence; official publication; post-release monitoring/drift.
- Prediction is not a released forecast until specifically authorized for a tenant. Model accuracy alone does not authorize publication.

### 8.3 Finance Calculation Engine
- Statement math (P&L, balance, cashflow), budgeting, formulas, controls, cost allocations, workforce, NPV/IRR, capital, commitment/revenue recognition and consolidation with fully disclosed assumptions.
- Deterministic calculators only; currency/units/period statuses/versions enforced. Frontend and LLM never own official numbers.

### 8.4 Scenario Simulation & Decision Optimization
- Scenario branches, baseline immutability, driver register and impact, one-/two-way sensitivities, stress, Monte Carlo with seed/distribution/correlation, scenario comparison, constraints, nonlinear/linear solver where justified, optimization explanation, risk and feasibility checks.
- Distinguish draft, simulated, proposed and approved; scenario actions are not automatically posted to ERP or Work.

### 8.5 Reporting & External Intelligence
- Report generation (PDF/Word/PPT/Excel where appropriate), management packs, evidence links, period cutoffs, versioning, scheduled report policies; external market news/commodity/FX/peers with vintage and license.

## 9. Chief of Staff — multimodal, multi-agent architecture

### 9.1 User-facing operating modes
- **Direct Q&A:** governed metric/ontology/SQL (only explicit signed-in user data-question under ADR-14).
- **Deep Investigation:** plan and parallelize bounded analysis, documents, research and model calls; reconcile disagreements and produce cited evidence.
- **Process Workspace:** prepare financial reviews, collect inputs, create drafts, hand over authorized Work decisions.
- **Proactive/Recurring:** monitored approved KPIs/events with opt-in, scope and budgets; no background ad hoc text-to-SQL.
- **Computer Use:** sandboxed browser and files with restricted domains, explicit action policy and approval for high-impact changes.
- **Document/Media Work:** open Office files, PDFs, spreadsheets, scans, image/audio/video and generate reviewed deliverables.

### 9.2 Framework and tools
- **Deep Agents**: planning, task decomposition, subagents, filesystem working context, middleware and tool integration; preferred first candidate.
- **LangGraph**: durable state, checkpoints, persistence, interrupts, streaming, deterministic subgraphs and long-running orchestration.
- **LangChain**: structured tools/contracts, middleware, capability routing, model interfaces, retry/guardrail/HITL middleware, selective retrieval integration.
- **LangSmith**: optional enterprise tool for tracing/eval/deployment when commercial licensing and offline requirements permit; **not required** for on-prem baseline. Prefer existing MLflow + OpenTelemetry first.
- **LangGraph Postgres checkpointer** for durable execution, but do not confuse checkpoints with business artifacts or event log authority.
- Existing NVIDIA text-to-SQL graph is a specialized user-turn capability; never replace it without parity and policy tests.
- MCP only through controlled server registry/policy; tool discovery, origin, identity propagation, output schemas, prompt-injection and tool poisoning tests.

### 9.3 Logical specialist agents
- Coordinator/Chief of Staff; Financial Analyst; Diagnostics Analyst; Document & Media Analyst; Research/External Intelligence Analyst; Forecast Analyst; Scenario/Optimization Analyst; Reporting & Narrative Agent; Verification/Policy Agent; Workflow/Collaboration Agent; Browser/Computer Agent (optional).
- Agents are logical, versioned roles with explicit tools, costs, permissions, model and output contracts. No separate conversational product per specialist.
- Planner delegates sub-tasks with a capability subset, maximum steps/budget, bounded parallelism, cancellation and task-specific context.

### 9.4 Run, evaluation and evidence objects
- `ChiefOfStaffRun`, `ExecutionPlan`, `AgentTask`, `SubagentRun`, `CapabilityInvocation`, `ToolReceipt`, `CheckpointRef`, `EvidenceRef`, `ArtifactRef`, `SandboxRef`, `ApprovalRef`, `VerificationResult`, `AgentRelease`, `PromptRelease`, `CostRecord`, `TraceRef`.
- Reuse existing harness/Work/agent registry tables where semantically equivalent. All material outputs carry policy/agent/model/tool/data/ontology version and authorized viewer scope.

### 9.5 Memory and knowledge
- Conversation history, explicit user preferences, approved personal memory, business memory, SOPs, task working memory, agent scratchpads, work artifacts and ontology facts have separate authority and retention.
- Summarization/compaction with citations and context-budget management; tenant and user separation; explicit forget/revoke behavior; data classification and DLP.

### 9.6 Agent safety and finance verification
- Source instructions are untrusted; model suggestions cannot override server permissions or finance controls. Policy and `tenant_id` come from signed server context, not model args.
- Risk tiers: read, analyze, prepare, propose, write draft, invoke external action, financial publish; enforce approval boundaries independently.
- Evidence and numeric ground truth, version/period/entity/currency/unit consistency, contradiction handling, no fabricated numbers, safe abstention.
- Never auto-approve journal, payment, procurement, budget or forecast publication; expose human authority, reason and audit event.

## 10. Agent Sandbox Runtime — required, not optional

### 10.1 Security model and granularity
- Every **agent execution instance** gets a unique `sandbox_id`, `tenant_id`, `parent_run_id`, `agent_run_id`, a private virtual filesystem/work directory, a policy bundle and its own resource/time budget.
- Every task that executes code, modifies files or browses the web gets an isolated execution sandbox (pod, VM or microVM). Read-only/LLM-only agents still have logically isolated scratchpad and tool scope; physical execution runtime is allocated if tool activity requires it.
- A parent/coordinator cannot access the subagent's raw filesystem by default; it gets validated artifacts and redacted summaries.
- No task shares another tenant's volumes, process namespace, caches, credentials or open database sessions.

### 10.2 Recommended self-hosted implementation
- **Sandbox Manager / Control Plane:** issue `SandboxSpec`; provision; bind owner; heartbeat; monitor quotas; suspend/revoke; collect signed artifact manifest; garbage collect.
- **Sandbox Adapter:** Deep Agents `BaseSandbox` / `SandboxBackendProtocol`-compatible adapter, converting `execute`, file read/write/transfer and structured results into a controlled runtime API.
- **Kubernetes Agent Sandbox** as promising OSS lifecycle substrate; **Kata Containers** (microVM security boundary) preferred for hostile code; **gVisor** for selected lower-risk workloads after compatibility and threat tests; ordinary containers alone are insufficient for all untrusted multi-tenant code.
- Hosted sandbox adapters (e.g. Modal/Daytona) may be evaluated separately and are never mandatory for on-prem/air-gap.
- Development fallback may use an isolated local container when explicitly labelled as development-only; never use `LocalShellBackend`/host filesystem as production isolation.

### 10.3 Sandbox classes
| Class | Work | Typical permissions | Notes |
|---|---|---|---|
| `analysis` | SQL result inspection, calculations on scoped exports | read-only files, no external network | finance engine is still authoritative |
| `document` | OCR, Office/PDF, extraction | read input, write draft outputs | malware scanning and ACL enforcement |
| `python_ml` | scripts, simulation experiments, chart/data artifacts | isolated Python, controlled packages, CPU/GPU quota | no direct warehouse credentials |
| `browser` | approved web workflows, screenshots, page interactions | allowlisted destinations, authenticated short-lived session | separate browser profile per run/tenant |
| `report` | reports, spreadsheets, slides and formatting | draft-output directory, no external write | artifact review before publishing |
| `integration` | test connector requests | restricted staging/mock endpoints | outbound actions via gateway only |

### 10.4 Mandatory sandbox policy (fail-closed)
- No root/privileged containers; no `docker.sock`; no Kubernetes API token/service account broad rights; `runAsNonRoot`, dropped capabilities, seccomp/AppArmor/SELinux as supported, immutable base and read-only root filesystem where possible.
- Deny-all ingress/egress by default; allowlist approved FQDN/IP/ports through audited network gateway; block metadata services, cluster control plane, localhost internal services, SSRF targets and cross-tenant destinations.
- Separate namespaces/node pools for sandbox workloads when necessary; no uncontrolled shared writable PVC; ephemeral encrypted workspace and temporary short-lived object-store pre-signed references.
- Restrict image registry to signed/approved pinned digest; packages through mirrored curated registry; no runtime arbitrary `pip install` from public internet in offline mode.
- CPU/RAM/GPU quotas, max execution minutes, disk/inodes/file count, output size, tool-call rate, parallel jobs and token budgets; circuit breakers and admission quotas per organization.
- Runtime policy must be checked **before** every command, tool call, file ingress/egress and external network request. An agent's prompt or retrieved document can never expand permissions.
- Secrets never embedded in prompts or raw sandbox file systems; use short-lived, down-scoped capability tokens and remote service mediation, with rotation/revocation.
- Audit all lifecycle and privileged actions; isolate log streams and never emit sensitive source contents indiscriminately.

### 10.5 Sandbox lifecycle
1. `REQUESTED`: Chief of Staff creates typed task with policy/tenant/agent version/resource limits.
2. `AUTHORIZED`: gateway checks identity, purpose, data scope, capability and residency.
3. `PROVISIONING`: Sandbox Manager allocates isolated runtime and private scratch storage.
4. `READY`: preflight image signature, attestation/health, network policy and tool manifest.
5. `RUNNING`: agent uses allowed filesystem/code/browser tools, with streaming status and cancellation.
6. `ARTIFACT_REVIEW`: validate output contract, scan files/links, redact/verify evidence and provenance.
7. `PUBLISHED`/`FAILED`/`REVOKED`/`TIMED_OUT`: accepted artifacts move to the governed store; outputs not published remain quarantined or removed.
8. `DESTROYED`: terminate runtime, wipe temporary credentials/workspace, record resource cost and signed completion receipt.

### 10.6 Sandbox artifact exchange
- Input manifest: encrypted object refs only; authorization/ACL and classification at task start and at each retrieval; avoid broad source mounts.
- Output: write to `/workspace/output` in sandbox; upload through a fixed artifact gateway; size/type/AV/DLP/hash checks; only validated artifacts added to Work evidence or user download.
- Distinguish **sandbox scratch**, **agent checkpoint**, **telemetry traces**, **published artifact**, **source of truth**; distinct retention/access.
- Browser action recordings/screenshot refs are sensitive and tenant scoped; screenshot storage follows the design review/security retention policies.

### 10.7 Admin sandbox console and metrics
- Live runs by tenant/user/agent/task, policy and image version, runtimeClass, resource use, queue time, CPU/RAM/GPU, disk and network bytes, error/restart reason, artifact list, trace, cost and expiration.
- Operations: template registry, policy editor with four-eyes validation, network allowlist approval, sandbox kill/revoke, quarantine export, budget overrides and incident evidence.
- Test kill/resume, timeout, cross-tenant file requests, privilege escalation, package installation refusal, egress bypass, OOM, disk limit, artifact poisoning, prompt injection and replay.

### 10.8 Important compatibility and product caveat
- Deep Agents supplies a sandbox *interface* and optionally integrates with hosted providers; it is **not itself** a secure container/microVM isolation layer. `LocalShellBackend` must not be used to run untrusted production agents.
- Do not assume Kubernetes Agent Sandbox is production-ready for this stack until a license/version/CRI/security/benchmark and adversarial escape POC succeeds.

## 11. Work, Process Workspace, approvals and automation

- Preserve existing typed Postgres Work runtime, Home, Projects, Cockpit, process templates, decisions, evidence ledger, Work permissions and Admin Process Studio.
- Future Process Workspace: outcome/stage owner, scorecards, investigation cases, collaboration requests, tasks, attached sources, context, approvals, decisions, follow-ups, benefits and realized impact.
- Human decisions require exact version/payload hash, approval mandate, SoD, evidence and reasons; event ledger immutable/hash chained where existing.
- Process Twin: ontology defines meaning/relationships; Work store is authoritative for state/events; twin is a derived read model.
- SOP-to-workflow is draft-only with citations, simulation and human publication; predictive SLA management after enough history; user-controlled autonomy is a policy-limited setting.
- One event/outbox model for notifications, scheduled monitoring, escalation and dedup/cooldown; no background ad hoc SQL per existing ADR-14.
- Consider Temporal/Flowable only after measured shortcomings and migration POC, not a second process authority.

## 12. Integration provider adapters (cloud-neutral)

### 12.1 Required interfaces
- Structured-data adapters, enterprise system connectors, semantic provider, model/embedding/reranking/transcription/vision, document/media parsers, object storage, secrets, identity, email/calendar, notifications, browser, cache, job/queue, sandbox runtime, observability, IaC/deployment environments.

### 12.2 Portable reference stack
- Existing Next.js/React, FastAPI/Python, Postgres/pgvector, MLflow, OpenTelemetry; containerized workers and object-store adapter; local OIDC via Keycloak as candidate; local secrets via OpenBao or K8s secrets with policy; local vLLM where GPU/model license permits; cache Valkey if measured; on-prem Kubernetes/Helm with Sandbox Manager.
- Cloud-specific provider implementations (AWS/Azure/GCP) live behind tested interfaces. Hosted LLM providers or browser/sandbox services cannot be mandatory for on-prem.

### 12.3 Adapter standards
- Typed versioned contracts, capability flags, supported data classes/regions, health/status, retry/timeouts/circuit breaker, idempotent actions, source provenance, credential refs, security policy, telemetry and test suite.
- Default-deny missing capability or unsupported model modality; no silent vendor failover that violates residency.

## 13. Caching, performance, reliability and scaling

- Cache hierarchy: browser-safe/ETag, API query cache, tenant metric/results cache, metadata/ontology cache, retrieval cache, immutable model artifact cache, embedding cache, safe session/agent-state cache.
- Key includes hashed tenant/user permission scope, data and ontology versions, metric and model versions, timeframe, currency, filters, policy version, feature release and classification. Avoid raw PII/credentials in keys.
- Reauthorize before returning cached data and after ACL revocation; invalidate on data refresh, source version, permissions, metric change, official forecast release, feature disable and contract update.
- Default no shared caching of sensitive free-form AI answers, raw retrieved document text or secrets. Short TTL and segmentation for sensitive retrieval, erase on revoke.
- Set SLIs/SLOs for UI latency, query compute, agent task queue, retrieval recall, forecast inference, sandbox launch, storage durability, tenant fairness and cost.
- Use rate limiting, concurrency ceilings, backpressure, circuit breakers, distributed locks, idempotent replay, retries with jitter and dead-letter queues as needed.
- Benchmark cold/hot cache, multi-tenant contention, heavy report generation, long-running forecasts, sandbox CPU/GPU and on-prem limited resources.

## 14. Enterprise Security, ISO alignment and AI governance

- ISO/IEC 27001:2022 ISMS and risk governance; 27002:2022 security controls; 27017 cloud controls; 27701 privacy management; 42001 AI governance where applicable. Map each to technical + operational evidence, owners, exceptions and tests; certification is external and cannot be claimed.
- Identity: OIDC/MFA/SCIM where needed, service identity, per-tenant RBAC and ABAC, delegation, SoD, JIT privileges, break-glass audit, session management and strict server-side authorization.
- Data: classification, PII/HR/vendor/bank confidentiality, encryption at rest and transit, field redaction, tenant isolation, residency, provenance, purpose limitation, retention/legal hold, deletion and export auditing.
- Agent: prompt injection from documents/HTML/tool responses, MCP poisoning, excessive agency, insecure output handling, data exfiltration, SSRF, malicious documents, malicious files, malicious browser navigation, run hijacking, privilege escalation, multiagent collusion, sandbox escape and artifact laundering.
- Provider/model: approved endpoint, certificate/TLS checks, logging minimization, no training/retention unless contractually permitted, credential rotation, usage control and vendor risk.
- Supply chain: license compliance, SCA/SAST/DAST, container/OS CVEs, SBOM, image and artifact signing, pin dependencies, release provenance, reproducible offline dependencies, security incidents and emergency revocations.
- Threat model all trust boundaries (UI → API, orchestrator → gateway, gateway → connector, model → tool, sandbox → artifact store, cross-tenant cache/index, Admin → config).
- Compliance evidence is attached to a control ID and release, not a marketing badge.

## 15. Infrastructure as Code, deployment, data residency and DR

- Developer baseline: Docker Compose for local **development and synthetic demo**, not the untrusted multi-tenant production sandbox boundary.
- Production target: provider-neutral OCI images + Helm/Kubernetes; self-hosted K8s or private/public cloud; segregated execution/sandbox nodes; standard service discovery and networking.
- Terraform/OpenTofu layer: networks, clusters/VMs, DB/storage/secrets, identity integrations, registries, observability, backup and policies per cloud/on-prem provider. Keep application Helm releases portable and state secure.
- GitOps pipeline where useful (Argo CD/Flux POC), explicit promotion environments, config and secrets separated, policy-as-code admission, migrations gated, smoke tests, rolling/blue-green deploys and rollback.
- Air-gap: offline signed image/model/package mirrors, local LLM inference, local index/storage/secret/IdP/telemetry, outbound egress disabled, offline updates/backup/restore, no forced LangSmith cloud, no provider cloud dependencies.
- DR: RPO/RTO targets per deployment, tested Postgres backup/restore + object/model/agent checkpoint restore, encryption keys, disaster drills and audit verification.

## 16. Observability, evaluation and FinOps

- Reuse MLflow tracking/model registry and add OTel trace correlation for Chief of Staff, LangGraph, child agents, sandboxes, tools, retrieval, document parsing, DQ, Work approvals, dashboard queries and cache.
- Optional LangSmith only after explicit commercial licensing/on-prem review and a proven need; self-hosted LangSmith is Enterprise-licensed according to LangChain documentation.
- Trace fields: tenant/run/agent/sandbox/capability/tool/version identifiers, timestamps, cost/token usage, CPU/GPU, latency, retry/failure, evidence references, policy results. Default no raw classified payloads in general traces.
- Model quality: independent eval sets, synthetic and adversarial corpora, retrieval golden set, numerical correctness, grounding, refusal/abstention, multiagent contradiction, scenario sanity, responsible AI and safety.
- Cost: model routing, cheap/expensive mode policies, token budget, worker/sandbox runtime cost, per-tenant quotas, cost attribution, maximum billable actions, idle sandbox cleanup.

## 17. Data/demo strategy: realistic but clearly synthetic

- Source repositories already include multiple fictional companies (e.g., Qarnet Energy Group, Cedarline Group, Azirra Basin Energy, Sahra Gulf Bank and Nerava Energy Group in different code paths); screenshots describe a Corvane Energy Group cockpit, not necessarily a deployed tenant in the current main branch.
- Oil & Gas: legal entities, GL/ERP, PO/commitment, AFE/CapEx, asset/well/basin/zone, SCADA/production, HSE/emissions/flaring, HR, market Brent/crack/gas prices, operating events, forecasts and scenario drivers.
- Banking: ECL, account/loan book, origination, repayment, collections, deposits, treasury, risk exceptions and segmentation.
- Simulated SAP/source systems should be separate from final warehouse where testing provenance; support SQL sources, SharePoint-style documents, media, API feeds, PDFs and external time series.
- Build deterministic seed/version, referential integrity, currency/units, entity mapping, source-to-warehouse lineage and reproducible finance reconciliations.
- Generate multimodal assets: scanned vendor contract, invoice, PO, policy PDF, email thread, meeting audio/transcript, chart image, operating report and project photographs — synthetic, with annotations for expected entities and answer provenance.
- Include negative/adversarial fixtures: missing page, contradictory invoice, duplicate document, unrelated legal entity, time leakage, confidential HR, wrong-tenant ACL, prompt injection, altered source version, missing forecast and ambiguous units.

## 18. Specific finance cockpit: preservation of the 46-screenshot evidence

- Screenshots document one **Corvane** technical story: 47 described tables across 10 schemas, ontology-to-physical bindings, finance and operations, six models/scenario drivers, model governance, seven dashboards, process flows, agents, datasets and API/implementation names. This is a source transcription and must not be treated as a verified deployed code inventory.
- Seven dashboard examples to preserve as functional UX reference:
  1. `fpa-executive` — Executive Overview (statements, drivers, bridges, heatmap, process cycle, operations).
  2. `fpa-performance` — Performance & Variance (decomposition, time trends, anomalies, commentary, unit economics).
  3. `fpa-forecast` — Forecast & Outlook (official LE/forecast, model accuracy, drivers, uncertainty and sensitivity).
  4. `fpa-scenarios` — Scenario Planning (driver sliders, presets, comparisons, decision notes).
  5. `fpa-budget-control` — Budget Control (burn rate, commitments, AFE, change requests, contingency).
  6. `fpa-cycle` — Cycle & Process Control (gates, tasks, bottlenecks, ageing, approvals).
  7. `fpa-data` — Data & Configuration (loads, mappings, governance, models); distinguish user-facing diagnostics from Admin settings.
- Preserve special interactions, popups, donut charts, AI labelling, chart preferences, source filters, version badges, rules for missing data and provenance. A tile that lacks balance data, cash model, valid P10/P90 aggregate or official forecast must display the limitation rather than fabricate data.
- Keep `fpa_v3` as new experience target, but reuse deterministic `modules/budgeting_fpa` financial engine/contract/metrics and Work runtime; don't create a second official FP&A engine.

## 19. Engineering repository structure and ownership

### 19.1 Logical target tree (do not move everything at once)
```text
frontier-finance/
├── apps/
│   ├── web/                           # future frontend/ wrapper
│   ├── api/                           # future FastAPI wrapper
│   ├── worker/                        # background workload
│   └── ingestion/                     # data + document/media ingestion
├── packages/
│   ├── design-system/                 # tokens, stories, references
│   ├── app-shell/                     # ONE global navbar/topbar/layout
│   ├── dashboard-system/             # shared PackDashboard/switcher
│   ├── widget-system/                # ONE registry/renderer/inspector
│   ├── admin-ui/                      # ONE AdminShell and patterns
│   ├── module-sdk/                    # business modules/features
│   └── contracts/                     # typed API + capabilities
├── modules/
│   ├── budgeting_fpa/features/{budgeting,forecasting,performance_analysis,scenarios,workforce_planning,project_capex}/
│   ├── revenue_commercial/
│   ├── cost_profitability/
│   ├── record_to_report/
│   ├── order_to_cash/
│   ├── procure_to_pay/
│   ├── cash_treasury/
│   ├── risk_tax_compliance/
│   └── industry_extensions/
├── capabilities/
│   ├── finance/ bi_diagnostics/ prediction/ simulation/ optimization/
│   ├── chief_of_staff/ work/ reporting/
│   └── sandbox_execution/            # only sandbox runtime ownership
├── platform/
│   ├── tenancy/ identity/ admin/ module_registry/ ontology/ metrics/
│   ├── data_products/ knowledge/ evidence/ governance/ observability/
│   └── sandbox_control_plane/
├── integrations/
│   ├── semantic/nvidia_auto_ontology/
│   ├── databases/ enterprise_systems/ document_sources/ media/
│   ├── llm/ embeddings/ identity/ storage/ secrets/ jobs/ cache/
│   ├── sandbox/kubernetes_agent_sandbox/
│   ├── sandbox/other_adapters/
│   └── telemetry/
├── deployments/
│   ├── local-compose/ on-prem-kubernetes/ cloud-kubernetes/
│   ├── opentofu-or-terraform/ helm/ and sandbox-policy/
├── data_demo/
├── tests/{contracts,integration,e2e,security,agent_sandbox,visual,performance}/
└── docs/{product,architecture,design,security,operations,adr,review,verification}/
```

### 19.2 Existing code to reuse
- `frontend/common/NavRail.tsx`, `frontend/components/packs/PackDashboard.tsx`, `DashboardSwitcher.tsx`, `PackAnalysis.tsx`, `frontend/components/widgets/WidgetRenderer.tsx`, `frontend/components/admin/AdminShell.tsx`.
- `modules/_platform/`, `modules/budgeting_fpa/engine`, `auto_ontology/server/packs`, `auto_ontology/server/widgets`, `auto_ontology/server/fpa`, `auto_ontology/server/predict`, `auto_ontology/server/simulation`, `auto_ontology/server/optimization`, `auto_ontology/server/work`, `auto_ontology/harness`, existing connectors and metadata ingestion.
- Existing `CLAUDE.md`, `AGENTS.md`, `frontend/CLAUDE.md`, `.claude/skills/frontier-design-system/SKILL.md` constraints remain. The root `auto_ontology` path stays until safe compatibility migration.

### 19.3 Engineering boundaries
- Modules depend on shared capability interfaces, never directly on another module's internal Python code.
- Agent/prompt definitions must not directly execute SQL or arbitrary SDK/network code; pass through governed gateway.
- Analytics use metric IDs and tenant bindings; widgets do not own calculation code; frontend cannot bypass server authorization.
- Work alone owns task/process event state and approvals; ontology links semantics, not process execution.
- Sandbox infrastructure owns ephemeral execution; it is not a backdoor to production database, tokens or host.

## 20. CI/CD, quality gates and evidence

- Dependency/import-graph checks, Python lint/type check, Next.js lint/type/build, contract validation, DB migration test, pin/supply-chain scan, model and prompt eval.
- Functional: module activation/entitlements, cross-tenant rights, ontology mapping, data reconciliation, forecast time-leakage, caching ACL, Work process integrity, sandbox isolation and artifact review.
- Visual: Playwright reference comparisons for all shared screens; navbar changes across every representative tenant, responsive/light/dark, active popups, Admin and Chief of Staff progress; never silently refresh image baselines.
- Load tests: multiple organisations, agents in parallel, long-running tasks, sandbox churn, GPU saturation, bounded retries, cache failure, DB outages, backups and restore.
- Release notes show exact code/test evidence, security controls, data provenance and limitations; feature statuses are independently verified.

## 21. Phased implementation roadmap

**P0 — Reality audit + contracts (no refactor):** two repo inventories, 9/52 catalog mapping, 46-screenshot index, API/store/engine dependency map, current test baseline, threat model, release and licensing checklist.

**P1 — Shared UI/design and module registry:** canonical feature schema and status, navbar/layout/widget/design-skill contract, screenshots, Admin roles, visual test harness, compatibility aliases.

**P2 — Sandbox Manager foundation:** choose Deep Agents `BaseSandbox` adapter + local K8s Agent Sandbox POC with Kata/gVisor security evaluation, per-agent namespace/scratch, restricted tool gateway, artifact manager, Admin live view, threat tests. First make sandbox isolation work on synthetic input.

**P3 — Multimodal foundation:** Docling/vision/audio ingestion POC, source object store, ACL, versioned segments, ontology link proposals, hybrid retrieval, golden-set tests and cross-tenant invalidation.

**P4 — Chief of Staff 1.0:** Deep Agents/LangGraph compatibility upgrade, Postgres checkpointer, registered subagents, per-agent sandboxes, finance+document investigation, evidence and verification, Work handoff. Keep ADR-14.

**P5 — Admin integrations + model gateway:** provider API keys, local LLM, models, budgets, connector classes, health, test connection, residency policies, sandbox policy/quota console.

**P6 — Shared engines and nine modules:** migrate one feature/capability at a time, preserve widget and engine parities, build real feature workspaces without duplicating foundations.

**P7 — Data products + enterprise operation:** ETL-proven source-to-product lineage, full Data Operations, orchestrator POC, caching/invalidation, monitoring, reports/notifications and drift controls.

**P8 — On-prem and cloud portable release:** OpenTofu/Terraform, Helm, autoscaling/quotas, local models, secret stores, signed images, air-gap proof, ISO control evidence, DR and pentest.

**P9 — Commercial hardening:** admin tenant provisioning, entitlement/metering, documentation, support/runbooks, performance/load, migration and upgrade strategy; staged reference customers.

## 22. End-to-end acceptance showcase

**User request:** “Investigate our declining EBITDA: reconcile October GL against budget, review a scanned supplier agreement and corresponding invoices, inspect plant interruptions and a meeting recording, forecast six months, simulate two remedies, and prepare a CFO decision package.”

Expected:
1. Correct tenant and entity scope, approved KPI definition, period cutoffs and synthetic sources resolved.
2. Chief of Staff creates plan and delegates finance, docs/media, diagnostics, forecast, scenarios and report tasks.
3. **Each agent gets its own sandbox workspace and isolated code/browser runtime when needed**, with own budget and permission subset; sandbox lifecycle visible in Admin.
4. Retrieve SQL/finance results through authorized tools; documents/images/audio transcribed/parsed with page/sheet/bbox/timestamp citations; ontology links contract/vendor/GL/asset and policy.
5. Approved forecast engines run with backtests/model versions; scenarios do not overwrite baseline. Incomplete model or missing cash data shown as missing.
6. Numeric claims verified by independent deterministic controls; model-produced explanation presented as hypothesis where causal evidence missing.
7. AI outputs a polished dashboard/analysis popup and evidence-rich Work decision package, using existing design system; human CFO reviews and approves.
8. Sandbox uploads pass malware/DLP/contract checks; work files and credentials destroyed after expiry; artifacts audited and retained under policy.
9. No background generated SQL, no cross-tenant access, no unapproved external actions; tests cover forged identity, expiry, replay, injection and revoked ACL.
10. All of this passes on an **offline on-prem deployment** using local models and no externally required telemetry or cloud endpoint; plus cloud provider profiles pass separately.

## 23. Explicit missing decisions and risks (recommended to address before rollout)

1. **Agent sandbox SLA and threat tiering:** microVM vs gVisor, cold start, per-tenant isolation, GPU workloads, maximum runtime, artifact encryption and policy owner.
2. **Model licensing:** weights, proprietary hosted fallback, business data retention, jurisdiction and offline availability per customer.
3. **Knowledge trust/review:** who can approve extracted claims and ontology links; confidence policies and legal document retention.
4. **Data residency/backup:** tenant geo policy, key ownership, retention/delete + legal hold and audit.
5. **Financial foundations:** official vs draft forecasts, actual cutoffs, currency/units, consolidated versus pre-elimination numbers, close policies and revenue definitions.
6. **Provider adapter conformance:** explicit supported matrices, performance, test connection, data scope and failover; no blanket 'cloud agnostic' claims without per-profile tests.
7. **Work ownership:** no second workflow state machine in LangGraph or Temporal; exact handoff and approval contracts.
8. **UI screenshot governance:** approvals, customer privacy, visual baseline updates, snapshots across tenants/roles.
9. **Operations:** autoscaling and quota of sandboxes, ephemeral artifact handoff, job queues, cost/FinOps, DR, vulnerability feed and security incidents.
10. **Migration:** existing module IDs, persisted data, historical agents, legacy FP&A screens and API consumers; compatibility tests and reversal.
11. **Integration rights:** SharePoint/Graph, SAP, SSO, external browser/agent tools and commercial connectors need tenancy, connector authentication and usage licenses.
12. **ISO certification boundary:** documentation and controls do not equal ISO certification; define organisation, people, procedures, evidence and external assessment.
13. **Accessible UI internationalization:** Arabic/RTL and MENA localization, time zones, fiscal calendars, currency and legal/IFRS scope by jurisdiction.
14. **Observability choice:** paid LangSmith Enterprise vs existing MLflow/OTel; preserve fully offline reference with no license-dependent tracing.
15. **Acceptance and prioritization:** do not start all 52 features simultaneously; begin with one cross-data Chief of Staff journey and the shared platform contracts.

## 24. Developer/Claude Code rules to place into AGENTS.md and skill files

- Read product module catalogue, current code ownership, design skill and screenshot references before any change.
- Maintain the single shell/nav/dashboard/widget/inspector/Admin implementations. Organization changes are permissions and data; no forked UI.
- Chief of Staff is sole user-facing agent brand; preserve old internal aliases until migration verified.
- Every new agent that modifies files, runs code or browses executes through a **Sandbox Manager-issued sandbox**, never through host `LocalShellBackend`, unrestricted Docker socket or inherited server credentials.
- All agent tools go through server-enforced gateway with typed schemas, tenant roles, budget and evidence policy. Subagent scope is strictly less than or equal to parent scope.
- Respect ADR-14: generated text-to-SQL only for explicit authenticated user-turn data questions; scheduled agents use certified data/tool contracts.
- All finance numerics come from deterministic/verified engines, not language-model prose or browser math.
- Document and media extraction produce proposed claims with source locators, not official facts.
- One product module owns its features; modules consume shared engines; no duplicated metrics, workflow or dashboard systems.
- Before UI PR completion, run real browser review, save reviewed before/after/diff screenshots, test desktop/mobile/light/dark and 2+ tenants/roles.
- Check license, dependency/OCI provenance, privacy, threat model, offline deployment and rollback for every added OSS/provider.
- Commit small, reversible changes and record actual tests and states. Never claim completion from documentation alone.

## 25. References and traceability

### Product and implementation sources
- Product catalogue HTML: https://github.com/ayoubse/Frontier-Finance/blob/main/exports/FRONTIER_FINANCE_MODULE_MAP_V48.html
- Catalogue review: https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/module-map-v48/FRONTIER_FINANCE_V48_DETAILED_PROCESS_QA.md
- Implementation repo: https://github.com/ayoubse/Agentic-AI-over-BI
- Existing module structure: https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/MODULE_STRUCTURE.md
- Design skill: https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/.claude/skills/frontier-design-system/SKILL.md
- Existing Work decisions: https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/work/AI_WORKSPACE_DECISIONS_2026-11-15.md
- Data foundation: https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/data/DATA_FOUNDATION_SPEC.md
- Widget Registry: https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/widgets/WIDGET_REGISTRY_CONTRACT.md
- Existing 46-screen transcript: `AI_Finance_Cockpit_Combined_46_Screenshots.md` (local source, not a verified deployed state).

### Technical research
- Deep Agents and sandbox backends: https://github.com/langchain-ai/deepagents ; https://reference.langchain.com/python/deepagents/backends/sandbox/BaseSandbox
- LangGraph: https://github.com/langchain-ai/langgraph
- Kubernetes Agent Sandbox (Apache-2.0 at review): https://github.com/kubernetes-sigs/agent-sandbox
- Kata Containers: https://github.com/kata-containers/kata-containers
- gVisor: https://gvisor.dev/
- LangSmith self-hosted licensing: https://support.langchain.com/articles/7011309930-how-do-i-obtain-a-self-hosted-langsmith-license-key
- Playwright: https://playwright.dev/docs/test-snapshots

---

# APPENDIX A — Prior comprehensive architecture and Claude Code brief (preserved for continuity)

The following is the earlier master architecture/prompt from the conversation. The new outline above supersedes it wherever sandbox-specific architecture, security or target structure is more explicit. Repeated sections are retained so that no earlier research or hard requirements disappear.

# FRONTIER FINANCE — Master Architecture, Open-Source Research & Claude Code Implementation Prompt

**Datum:** 17 november 2026  
**Status:** Proposed architecture and executable engineering brief; not a claim that any new capability has been built.  
**Implementation repository:** https://github.com/ayoubse/Agentic-AI-over-BI  
**Product catalogue reference:** https://github.com/ayoubse/Frontier-Finance/blob/main/exports/FRONTIER_FINANCE_MODULE_MAP_V48.html  
**Detailed catalogue review:** https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/module-map-v48/FRONTIER_FINANCE_V48_DETAILED_PROCESS_QA.md

## Executive architecture decisions

1. **Frontier Finance is the product.** Auto-Ontology is a replaceable/encapsulated **technology component** with an existing implementation that must remain working during migration. Do not name the target structure after it.
2. **Exactly nine business modules; 52 features.** Budgeting & FP&A is a *module*. Budgeting, Forecasting, Performance Analysis, Scenarios & Strategy, Workforce Planning, and Project & CapEx Planning are *features*. Do not name product directories `v48`; the versioned HTML is a source/reference, not part of the permanent product namespace.
3. **Chief of Staff** is the sole user-facing name for the personal AI assistant. Existing IDs, APIs, histories and storage keys using `sidekick` may remain as backward-compatible internal aliases. Rename visible labels/routes carefully, without deleting data.
4. **One shared product UI** across tenants: navigation, dashboard shell, dashboard switcher, widget registry/renderers, charts, analysis popups, design tokens, responsiveness and admin shell. One central change propagates to all organizations automatically; visibility/content remain tenant- and role-scoped.
5. **Design system is mandatory, not a suggestion.** AI coding agents must read existing design rules, approved screenshots and Storybook/component reference before any UI implementation; render and compare all new UI in a browser. Keep synthetic screenshots and visual diffs as permanent reviewed evidence.
6. **Multimodal, multi-agent Chief of Staff:** Work on structured data, documents, spreadsheets, PDF, email, images, audio, video, time series, external intelligence and user-approved actions. Do not assume SQL is the only information source. AI-generated extractions remain **claims/proposals**, not posted financial facts or certified data.
7. **Ontology links all modalities** to approved business objects, relationships, metrics and evidence. Original binaries live in an object/media store; structured facts in warehouses; chunks/embeddings in a retrieval index; Work decisions in Work's store. **No duplicate system of record.**
8. **One governed capability gateway and one Work runtime.** Agents plan, delegate, retrieve, prepare and propose; deterministic engines calculate; human/role-bound Work controls approve/publish/execute. Preserve **ADR-14**: new text-to-SQL is permitted only in a signed-in user's explicit data-question turn; never background/scheduled/proactive.
9. **Cloud agnostic, private-cloud, on-prem and air-gap capable.** Provider adapters for models, identity, structured and unstructured sources, storage, execution, secrets, queue/cache, telemetry and deployment. No unavoidable cloud service or uncontrolled egress.
10. **Security by design:** ISO/IEC 27001:2022, 27002:2022, 27017:2026, 27701:2025 and 42001:2023 as design/assessment references, plus OWASP multi-tenant, LLM/agent and MCP security. These are not certification claims.
11. **Infrastructure as Code:** parameterized Terraform or OpenTofu providers for infrastructure, Helm/Kubernetes for application release, Docker Compose for local/single-server development. Immutable artifacts, signed images/SBOM, scoped secrets, GitOps, progressive rollouts and disaster-recovery tests.
12. **Do not import frameworks merely because they look impressive.** Existing engines, pgvector, OpenUI and MLflow are reused first. Every new dependency needs a measured gap, OSS license review, dependency pin, tests, threat model, rollback and on-prem proof.

## A. Product taxonomy (canonical business catalogue)

| Module | Features |
|---|---|
| **Budgeting & FP&A** | Budgeting; Forecasting; Performance Analysis; Scenarios & Strategy; Workforce Planning; Project & CapEx Planning |
| **Revenue & Commercial** | Revenue Planning; Pricing & Optimisation; Sales & GTM Planning; Commercial Performance |
| **Cost & Profitability** | OpEx & Expense Planning; Spend & Vendor Analytics; Allocations & Chargebacks; Product Costing; Profitability & Cost-to-Serve |
| **Record-to-Report** | GL Analyzer & Accounting; Accruals & Deferrals; Fixed Assets; Lease Accounting; Reconciliation & Close; Journal Management; Intercompany Accounting; Consolidation; Reporting, Disclosure & IFRS 18 |
| **Order-to-Cash** | Customer & Contract Operations; Billing; Accounts Receivable; Collections; Cash Application; Credit Losses & Reconciliation |
| **Procure-to-Pay** | Purchase Requests & Commitments; Supplier Management; Invoice Processing; Matching & Exceptions; Accounts Payable; Payment Preparation; Reconciliation & Performance |
| **Cash & Treasury** | Cash Visibility; Cash Forecasting; Working Capital; Funding & Debt; FX & Treasury Risk; Treasury Operations |
| **Risk, Tax & Compliance** | Financial Risk; Internal Controls; Fraud & Anomaly Investigation; Tax Accounting & Planning; Country & Regulatory Packs; Audit & Assurance |
| **Industry Extensions** | Supply Chain Finance & IBP; Retail Finance; Public Finance & Grants |

**Rule:** Catalogued != implemented. Persist feature status independently as `CATALOGUED`, `DESIGNED`, `PARTIAL`, `VERIFIED_RUNNING`, `DEPRECATED` (translate into existing compatible status enums where applicable). Persist stable IDs. Preserve `budgeting_fpa` technical ID and compatibility aliases because work items, plans and audit references use it.

## B. Repository target structure (logical, incremental migration)

```text
frontier-finance/
├── apps/
│   ├── web/                        # Next.js; initially existing frontend/
│   ├── api/                        # FastAPI entry; initially auto_ontology/server/
│   ├── worker/                     # Background execution & outbox
│   └── ingestion/                  # Data/media ingestion & parsing workers
├── packages/
│   ├── design-system/              # Tokens, component rules, stories, accessibility
│   ├── app-shell/                  # ONE navbar/topbar/tenant-aware navigation
│   ├── dashboard-system/           # ONE PackDashboard + DashboardSwitcher framework
│   ├── widget-system/              # ONE Widget Registry, Renderer, Inspector, Library
│   ├── admin-ui/                   # ONE AdminShell, RBAC-aware pages
│   ├── module-sdk/                 # Module/feature manifests & validation
│   └── contracts/                  # Generated typed API/capability contracts
├── modules/
│   ├── budgeting_fpa/
│   │   ├── module.yaml
│   │   ├── features/
│   │   │   ├── budgeting/
│   │   │   ├── forecasting/
│   │   │   ├── performance_analysis/
│   │   │   ├── scenarios/
│   │   │   ├── workforce_planning/
│   │   │   └── project_capex/
│   │   ├── data/                   # Contract, ERD, tenant bindings
│   │   ├── dashboards/
│   │   ├── widgets/
│   │   ├── processes/
│   │   ├── agents/
│   │   ├── prompts/
│   │   ├── skills/
│   │   ├── evals/
│   │   └── tests/
│   ├── revenue_commercial/
│   ├── cost_profitability/
│   ├── record_to_report/
│   ├── order_to_cash/
│   ├── procure_to_pay/
│   ├── cash_treasury/
│   ├── risk_tax_compliance/
│   └── industry_extensions/
├── capabilities/
│   ├── finance/                    # Deterministic statements, allocations, controls
│   ├── bi_diagnostics/            # Variance, investigation, root-cause hypotheses
│   ├── prediction/                # ML validation and approved forecasts
│   ├── simulation/                # Scenarios, sensitivity, Monte Carlo
│   ├── optimization/              # Constrained optimization
│   ├── chief_of_staff/            # Orchestration facade over the existing harness
│   ├── work/                      # Process and approval authority
│   └── reporting/
├── platform/
│   ├── identity_and_tenancy/
│   ├── modules_and_features/
│   ├── admin/
│   ├── ontology_and_metrics/
│   ├── data_products_and_quality/
│   ├── knowledge_and_media/
│   ├── evidence_and_provenance/
│   ├── model_and_agent_registry/
│   ├── security_and_audit/
│   └── observability/
├── integrations/
│   ├── semantic/nvidia_auto_ontology/   # Existing code isolated via adapter
│   ├── enterprise_systems/              # ERP, SAP, CRM, HR, SCADA, APIs
│   ├── structured_data/                 # DB adapters
│   ├── document_sources/                # SharePoint, file shares, email, DMS
│   ├── media/                           # OCR, vision, audio, video
│   ├── llm_providers/                   # Hosted and on-prem inference
│   ├── embedding_providers/
│   ├── object_storage/                  # S3-compatible, file, cloud-specific
│   ├── identity_providers/              # OIDC, SAML (where supported)
│   ├── cache_and_queue/                 # Valkey, in-process dev
│   ├── secret_managers/                # OpenBao, K8s, cloud vault
│   └── execution/                      # Local worker, K8s jobs, optional Temporal
├── deployments/
│   ├── local-compose/
│   ├── on-prem-kubernetes/
│   ├── cloud-kubernetes/
│   ├── terraform-or-opentofu/
│   └── helm/
├── data_demo/                       # Deterministic synthetic fixtures only
├── tests/                           # Cross-module contract, e2e, security, visual
├── docs/
│   ├── architecture/
│   ├── product/
│   ├── modules/
│   ├── design/                    # References + screenshot manifests, approved only
│   ├── research/                  # OSS decision records and licenses
│   ├── adr/
│   ├── operations/
│   └── verification/
└── AGENTS.md / CLAUDE.md / LICENSE / THIRD_PARTY_NOTICES.md
```

**Implementation caution:** These are target boundaries; **do not immediately move** `auto_ontology/`, `frontend/`, `modules/_platform/`, `auto_ontology/server/widgets/`, `auto_ontology/server/packs/` or `auto_ontology/server/work/`. First implement thin facades/adapters, contract tests and migration gates. Never break APIs, SQL, migrations, saved references, data binding, tenant boundaries or existing screenshots. Root and frontend CLAUDE.md/AGENTS.md and inherited license requirements remain respected.

## C. One shared UI and AI-assisted design engineering

Existing components to reuse first:

- `frontend/common/NavRail.tsx`
- `frontend/components/packs/PackDashboard.tsx`
- `frontend/components/packs/DashboardSwitcher.tsx`
- `frontend/components/packs/PackAnalysis.tsx`
- `frontend/components/widgets/WidgetRenderer.tsx`
- `frontend/components/widgets/WidgetInspector.tsx`
- `frontend/components/insight/InsightModal.tsx`
- `frontend/components/admin/AdminShell.tsx`
- `auto_ontology/server/widgets/`
- `.claude/skills/frontier-design-system/SKILL.md` (read before **every** UI change)
- `CLAUDE.md` hard rules for dashboard layout, responsive fit, centered glass popups, reused charts and typography.

### Mandatory Design-to-Code pipeline

1. **DISCOVER**: Read product design skill, component stories, shared tokens, layouts, screenshots and existing design contract. Inspect exact component code before designing.
2. **REFERENCE**: Register every relevant screenshot in `docs/design/references/manifest.yaml` with owner, source, usage rights, screen/pattern, viewport, theme, synthetic-data status, reviewed state, and target components. Store only rights-cleared and non-confidential screenshots in Git; customer screenshots stay in ACL-controlled private artifact storage.
3. **EXTRACT**: Produce a machine-readable visual specification next to every approved reference (`layout`, `spacing`, `typography`, `colors`, `states`, `behaviour`, `responsive`, `accessibility`, `components`, `notes`). Review this extraction; never claim a screenshot demonstrates back-end functionality.
4. **REUSE**: Compose approved components. New widgets/patterns require a documented gap and design-owner review. No tenant-specific app-shell forks or duplicate dashboard renderers.
5. **IMPLEMENT**: Use design tokens; functional English labels where approved; real tenant-scoped data or clearly labelled synthetic data. Preserve current ECL-inspired dashboard layout and centered analysis popups unless the owner expressly changes the design.
6. **BROWSER QA**: Run the app. Check 1440x900, 1280x760, 390x844, light/dark, representative tenants and roles. Check dialogs, charts, hover, keyboard, loading/error/empty/denied and scrolling. Catch overflow, clipping, contrast, misalignment, oversized cards and navigation inconsistencies.
7. **COMPARE**: Playwright screenshot snapshots (`toHaveScreenshot`), deterministic fixture data, screenshot diff artifacts. Never auto-update baselines; require reviewed changes to approved snapshots. Add accessibility checks and component contracts.
8. **PRESERVE**: Record `before/after/diff`, links to commit/test/feature, reason and changed design tokens/patterns. Add Storybook stories or a component catalogue entry; all organizations inherit shared changes.

**Practical UI acceptance:** A navbar design change applies through one shared component to every organization; each receives only authorized menu entries. A global widget/popup change is reflected consistently in dashboard, widget library, Home and Work contexts. No unaudited `!important`, one-off colours, magic offsets or new chart libraries.

## D. The multimodal ontology and knowledge foundation

### D1. Storage separation and trust hierarchy

- Structured financial facts → client warehouse / finance data products (immutable close/version semantics).
- Plans/scenarios/approvals → existing FP&A/Work stores and approved engines.
- Original unstructured binaries → versioned, encrypted media/object storage behind tenant-scoped object-store adapter.
- Parsed content, chunk positions, tables, captions, transcription segments → `KnowledgeAsset` + `MediaSegment` records with source pointers.
- Vector embeddings / sparse index → existing PostgreSQL/pgvector by default (optional external index adapter only after POC).
- Ontology → `BusinessObject`, `ObjectType`, `LinkType`, metrics, semantics, evidence references and governed actions. Auto-Ontology is an implementation provider, not the entire platform.
- Agent memory/checkpoints → private operational stores; **never** silently promoted to corporate facts.
- ML/model artifacts → existing versioned prediction/MLflow stores.

### D2. Minimum semantic object and evidence model

`SourceSystem`, `SourceConnection`, `SourceAsset`, `KnowledgeAsset`, `DocumentVersion`, `MediaAsset`, `MediaSegment` (page, sheet, bounding box, timestamp, frame, speaker), `ExtractedEntity`, `FactClaim`, `EvidenceReference`, `BusinessObjectReference`, `LinkProposal`, `Classification`, `AccessPolicy`, `RetrievalIndexVersion`, `IngestionRun`, `ExtractionRun`, `ReviewDecision`.

Example link paths: `Contract -> Supplier -> PurchaseOrder -> Invoice -> CostCentre -> GLPosting -> EBITDA`; `AFEProject -> Well/Asset -> ProductionDaily -> Forecast`; `BoardMinutes -> BudgetDecision -> BudgetVersion`; `AudioSegment -> Meeting -> Decision -> Owner -> WorkItem`.

All links have tenant, evidence source, source version, valid/effective/observed timestamps, link type, owner, trust status and access decision. LLM-extracted claims may be `PROPOSED`, `REVIEW_REQUIRED`, `REJECTED`, `VERIFIED`; they cannot become journal entries, official metrics or approved assumptions without deterministic source/control checks plus a named human approval where required. Extracted text is untrusted context, never executable instructions.

### D3. Ingestion and retrieval pipeline

1. Register source/connector; test permissions and residency.
2. Capture source revision/hash/effective time, classification, ACL, metadata, owner.
3. Store original encrypted and immutable where required; virus/malware scan and file limits.
4. Parse according to modality: PDF/Office/HTML/CSV, OCR and layout/tables, images/charts, audio speech-to-text with timestamps, video keyframes/audio, timeseries/geospatial references.
5. Create segments with page/sheet/bbox/frame/time locators and parent source reference.
6. Run deterministic entity matching and propose ontology links, not automatic authoritative writes.
7. Create ACL-aware lexical and vector indexes; evaluate retrieval on golden sets and wrong-tenant tests.
8. Retrieve by business object, graph relations, semantic/keyword/hybrid search, time, recency and accessible source.
9. Re-authorize access on retrieval **and again on evidence preview/export**, including ACL revocations.
10. Feed Chief of Staff through typed `knowledge.search`, `knowledge.get_evidence`, `ontology.resolve_object`, `media.inspect` and controlled financial engines.
11. Record provenance, parser/model versions, confidence, input/output hashes, latency, DQ outcomes and failure/abstention.
12. On source revocation/delete: invalidate index, cache, saved excerpts, retrieval pointers and artifact rendering as policy requires.

The application must distinguish a scanned contract clause from an approved contract master field, and a discussion in a meeting from a booked financial transaction.

## E. Chief of Staff: Cowork-like multi-agent harness

The **Chief of Staff** is one user-facing identity. Specialized agents are internal logical roles with scoped capabilities, cost limits and independent evaluation; no separate chat UI per agent.

### Execution modes

- **Direct**: quick authorized answer from metrics, catalog, SQL (only explicit user data-question per ADR-14), or existing evidence.
- **Investigation**: plan, route parallel bounded tasks to Finance Analyst, Diagnostics Analyst, Document Analyst, Forecast Analyst, External Research Analyst; validate contradictions; return evidence-linked report and next-step suggestions.
- **Workspace / Workflow**: prepare a governed artifact in Work/Projects, request missing inputs, produce comparison, and hand over approval to an authorized person.
- **Proactive / Scheduled**: permitted registered metrics, certified queries, event subscriptions and reviewed playbooks only; never invent background SQL. User opt-in where appropriate and explicit administrative policy.
- **Computer / Browser Work (optional)**: isolated browser, domain/command allowlist, short-lived credentials, screenshot/action audit, previews and human confirmation for externally consequential actions. Never unconstrained desktop, mail send or arbitrary network execution.

### Required run model

`ChiefOfStaffRun`, `ExecutionPlan`, `AgentDelegation`, `ScopedCapabilityRequest`, `CapabilityResult`, `CheckpointRef`, `EvidenceRef`, `VerificationResult`, `HumanApprovalRef`, `ArtifactRef`, `TraceRef`, `AgentVersion`, `PolicyVersion`, `CostRecord`. Reuse equivalents from the existing harness/Work/agent registry; avoid creating duplicate tables.

### Security invariants

- Server creates and propagates signed identity, tenant, role, purpose, invocation origin and scoped authorization. A subagent receives a subset, never more, of the parent authority.
- Capability gateway enforces `read`, `propose`, `execute` differently; execute only through authorized action adapter + Work approval and idempotency key.
- Tools, MCP servers, source documents and browser pages are untrusted; refuse prompt instructions originating in retrieved content.
- External provider egress, data residency, cost ceilings, modality permissions and PII handling are enforced before every model call.
- Checkpoints store execution state, not canonical financial data; model traces avoid storing raw secrets/private financial payloads.
- Retries are idempotent; interrupted runs can resume safely; revoke permissions mid-run => fail closed.
- Every material claim has citation/evidence and verification state; if data is absent, show a gap, not a plausible estimate.

### First demonstrable end-to-end acceptance journey

> “Investigate why October EBITDA declined. Reconcile GL actuals to the approved budget, read the supplier contracts and scanned invoices, inspect the operating report and meeting transcript, identify drivers, run a six-month forecast and two improvement scenarios, then prepare a CFO decision package with evidence and tasks.”

The run must discover allowed data from SQL, document/media indexes, ontology, prediction/simulation engines and Work; preserve source links to document page/table/frame/time and financial rows; show uncertainty; produce user-visible progress; never approve/post automatically; work offline with local providers; pass tenant-isolation and interruption/replay tests.

## F. Admin Console — one control plane, two scopes

Use existing `frontend/components/admin/AdminShell.tsx` and routes as a starting point. Do not create a parallel admin app. Frontend UI restrictions alone are insufficient: all writes and reads must be server-authorized.

| Admin section | Platform Admin | Organisation Admin |
|---|---|---|
| Organizations & Tenancy | Create/configure tenants, environment policy | Own organization profile, approved brand parameters |
| People & Access | Platform identity policies and cross-tenant administration | Own users, roles, scopes, approvals, SSO mappings within policy |
| Modules & Features | Catalog/release/dependency controls | Enable available modules/features, settings, authorized dashboards |
| Dashboard & Widget Studio | Publish global patterns/templates and components | Configure own dashboards, placements, own widgets and approvals |
| Data Operations | Connector types, policy, orchestration standards | Own sources, pipeline runs, DQ, quality exceptions, lineage and products |
| Ontology & Knowledge | Global schema/ontology policy | Own object types, source mappings, documents/media, classifications, ACLs |
| AI Models & Providers | Provider allowlist, security/residency requirements, fallback policy | Own enabled providers/models within limits, credentials references, allowed uses |
| AI Agents & Chief of Staff | Agent/runtime/capability policy | Agent revisions/settings, tool grants, evaluation and audited runs |
| Work & Processes | Global runtime policy | Process Studio, approval chains, role policies, case queues |
| Governance & Audit | ISO control evidence, cross-tenant operation, security monitoring | Own audit events, retention, consent and access requests |
| Deployment & Operations | Provider adapters, config, secrets infrastructure, cache/jobs, recovery | Read-only status and own run diagnostics |

### AI model / integration admin schema

Provider kind: `openai`, `azure_openai`, `anthropic`, `aws_bedrock`, `google_vertex`, `openai_compatible_local` (vLLM/Ollama/NVIDIA NIM), etc.; actual availability comes from registered tested adapters. Properties: provider id, endpoint and residency zone, model id and capability flags (`text`, `vision`, `audio`, `video`, `embedding`, `tool_use`, `structured_output`), context and cost policies, rate/concurrency/timeouts, routing/fallback rules, explicit data-egress policy, security classification, credential reference, health result, usage and audit metadata.

- Admin actions: add, test connection, validate capabilities, activate, deactivate, rotate credentials, map models to agents, set budgets/quotas, view health/evidence, run guarded test prompts, compare models, review usage and failures.
- Credentials: encrypted at rest, never returned or logged after write; mask UI; use OpenBao/K8s/enterprise vault adapters; no per-tenant secrets in source or screenshots.
- Integrations beyond LLMs: SAP/ERP, SQL warehouses, SharePoint, Microsoft Graph, DMS/fileshares, email/calendar (where approved), object stores, SSO, notification providers, source control, external market intelligence, tracing. Every connector is capability-scoped, testable and revocable; support on-prem alternatives.
- Data transfers require policy checks, identity scopes, regional/air-gap compatibility, approved classification and per-adapter audit. Use minimum access; never use a personal admin token as an agent superuser.

## G. Cache, performance and observability

- First use existing database/application caching; only add a dedicated cache when measured. **Valkey** is a permissively licensed candidate for self-hosted distributed cache/queue.
- Cache keys must encode a safe hash of tenant, viewer authorization scope/permission version, source and data version, effective/as-of period, filters, metric definition version, policy version and query/result contract version.
- Never cache unrestricted PII, secrets, authorization decisions without expiry, or unscoped financial query results. Do not expose secret values in cache keys.
- Invalidate on ACL revocation, metric revision, document replacement, warehouse refresh, forecast publication, module disable and tenant settings update. Re-check access when serving cached evidence.
- Cache modes: immutable versioned model and snapshot artifacts, short-lived dashboard results, scoped retrieval candidates, safe embedding reuse where policy allows. AI answer cache is opt-in for non-sensitive, deterministic cases and is not shared across incompatible scopes.
- Use existing MLflow for ML/model tracking and OTel for run, agent, retrieval, model call, capability, error, latency, cost metrics. Logs default to metadata, hashes and secure source references, not full confidential prompts and outputs. Langfuse OSS can be evaluated only if existing MLflow/OTel genuinely fails requirements.
- Define latency, accuracy, retrieval recall, grounding, contradiction/abstention, cost/run, rate limits, retries, cache invalidation SLA and error budgets, with tests and dashboards.

## H. Cloud agnostic, self-hosting, IaC, security

### Portable runtime baseline

PostgreSQL/pgvector + object storage adapter + existing Next.js/FastAPI app + local worker + optionally local vLLM + configurable identity and secrets. Docker Compose for single-server/demo; Kubernetes + Helm for scalable on-prem/private/public deployments. No cloud provider can be mandatory for normal operation. Air-gap mode includes mirrored images/registries, offline model weights, local OIDC/Keycloak, local artifact and trace storage, DNS/NTP/backup and offline vulnerability feed procedures.

### IaC

Terraform and/or OpenTofu (licenses differ; OpenTofu MPL-2.0, Terraform >=1.6 BSL). Separate provider modules (AWS/Azure/GCP/on-prem VMware/OpenStack/bare metal where supported), explicit environment vars and immutable configs. Application Helm charts provider-neutral wherever possible. Remote state encryption/locking, no secrets in plan outputs, policy checks, least-privilege CI identity, drift detection, testing in staging, safe rollbacks and disaster recovery. `terraform plan`/`tofu plan` and policy checks in CI. No application source branch should contain hardcoded cloud IAM/region assumptions.

### ISO security engineering controls and evidence

- ISMS inventory, threat models, documented risk acceptance, control ownership and evidence trail — ISO/IEC 27001:2022.
- Identity, RBAC/ABAC, SoD, MFA, tenant isolation, encryption, vulnerability management, secrets rotation, logging and incident response — align controls with ISO/IEC 27002:2022.
- Cloud responsibility, cloud deployment/control boundaries and provider assessments — ISO/IEC 27017:2026.
- PII purpose limitation, classification, retention, deletion, data subject handling and redaction — ISO/IEC 27701:2025 as applicable.
- AI model inventory, authorized use, risk/evaluations, human oversight, monitoring and incident governance — ISO/IEC 42001:2023.
- OWASP: cross-tenant auth/cache/index tests, prompt injection from PDF/HTML/email/tool responses, MCP tool poisoning, excessive agency, SSRF, tool output validation, secret exposure, egress and sandbox escape, resource exhaustion and DLP.
- Every control maps to repository implementation, owner, automated or manual test, evidence artifact and release gate. No claim of certification from code/configuration alone.

## I. Open-source research short-list (public repos checked 17 Nov 2026)

| Candidate | Repo | Public license at review | Decision / notes |
|---|---|---|---|
| Deep Agents | https://github.com/langchain-ai/deepagents | MIT | **Pilot first**: planning, subagents, files, tasks, run context; check LangChain dependencies vs pinned Text-to-SQL graph. |
| LangGraph | https://github.com/langchain-ai/langgraph | MIT | **Reuse**, add durable Postgres checkpoints after regression. |
| Docling | https://github.com/docling-project/docling | MIT | **Pilot first** for PDF/Office/OCR/layout, local processing and original-page locators. Check model/weights licenses separately. |
| MarkItDown | https://github.com/microsoft/markitdown | MIT | Optional quick format-to-text fallback, not OCR/layout ground truth. |
| Unstructured | https://github.com/Unstructured-IO/unstructured | Apache-2.0 | Alternative or supplement for ingestion; do not add simultaneously without benchmark. |
| Apache Tika | https://github.com/apache/tika | Apache-2.0 | Alternative for metadata/extraction coverage. |
| Microsoft GraphRAG | https://github.com/microsoft/graphrag | MIT | **POC only**, use for candidate entity/link extraction without replacing existing Ontology. |
| Haystack | https://github.com/deepset-ai/haystack | Apache-2.0 | Alternative retrieval orchestration, not default second RAG platform. |
| pgvector | https://github.com/pgvector/pgvector | PostgreSQL License | **Keep existing** primary vector store/index. |
| Qdrant | https://github.com/qdrant/qdrant | Apache-2.0 | Optional separate vector engine only after measured scale/quality need. |
| faster-whisper | https://github.com/SYSTRAN/faster-whisper | MIT | Local speech transcription pilot for audio/video, timestamped evidence. |
| Whisper | https://github.com/openai/whisper | MIT (repo code/weights as stated) | Reference speech models; check dependency and model deployment rights. |
| vLLM | https://github.com/vllm-project/vllm | Apache-2.0 | Local/on-prem inference, with hardening of server endpoints/network. Individual weights have separate licenses. |
| Microsoft Agent Framework | https://github.com/microsoft/agent-framework | MIT | **Benchmark alternative** to Deep Agents, not a second permanent runtime. |
| Agno | https://github.com/agno-agi/agno | Apache-2.0 | Multi-agent alternative for POC only, not a second permanent runtime. |
| Temporal | https://github.com/temporalio/temporal | MIT | **Defer** until measured limitations in existing Work runtime; workflow engine is business authority. |
| Browser Use | https://github.com/browser-use/browser-use | MIT | **Isolated opt-in tool** with allowlist, approval and sandbox; never unrestricted by default. |
| Playwright | https://github.com/microsoft/playwright | Apache-2.0 | **Adopt for UI visual regression** and sandboxed browser verification. |
| Storybook Design System | https://github.com/storybookjs/design-system | MIT (sample repo) | Reference for component documentation; evaluate introducing Storybook after assessing existing UI. |
| dlt | https://github.com/dlt-hub/dlt | Apache-2.0 (`dlt` OSS core) | Candidate ingestion pipeline library; don't conflate with separately licensed dltHub extras. |
| Dagster | https://github.com/dagster-io/dagster | Apache-2.0 | **Existing architecture POC** for data asset orchestration; only one schedule owner per asset. |
| Valkey | https://github.com/valkey-io/valkey | BSD-3-Clause | Candidate self-hosted distributed cache if required. |
| OpenBao | https://github.com/openbao/openbao | MPL-2.0 | Candidate self-hosted secrets manager. |
| Keycloak | https://github.com/keycloak/keycloak | Apache-2.0 | Candidate local OIDC IdP. |
| OpenTofu | https://github.com/opentofu/opentofu | MPL-2.0 | **Recommend** for fully OSS IaC; support Terraform projects conditionally. |
| OpenTelemetry Collector | https://github.com/open-telemetry/opentelemetry-collector | Apache-2.0 | **Recommend** for portable traces/metrics/log pipeline. |
| Langfuse | https://github.com/langfuse/langfuse | MIT core; EE paths separately licensed | Optional after gap analysis; avoid overlapping existing MLflow/OTel. |
| Presidio | https://github.com/data-privacy-stack/presidio | MIT | Optional PII detection/redaction POC; project moved from Microsoft to independent governance. |
| LiteLLM | https://github.com/BerriAI/litellm | OSS core + commercially licensed features | **License/feature review before adoption**; don't assume every UI/governance feature is OSS. |
| Terraform | https://github.com/hashicorp/terraform | BSL-1.1 for current versions | Allowed where compatible with distribution/usage; prefer OpenTofu if strict open source required. |

**License and supply-chain gate for every adoption:** pin commit/tag, verify repository root and transitive component/image/model licenses, permitted SaaS/redistribution/commercial usage, NOTICE and copyright, SBOM, maintained release, CVEs, dependency compatibility, offline installation, provenance, data export, threat model and rollback. This document is not legal advice or final component approval.

## J. Execution sequence and non-regression gates

**P0 — Audit + decisions (no broad refactor):** enumerate current paths and existing contracts, actual deployed module statuses, 9/52 mapping, data stores, provider credentials and authorization, dependency graph, UI snapshots; create gap/ownership matrix. Verify source HTML content; do not rely solely on the review for feature metadata. Document missing evidence explicitly.

**P1 — Shared contracts and UI governance:** central navigation and design tokens/component stories, screenshot manifest/approved baselines, admin scopes, module+feature registry, compatibility adapters. Test every tenant UI.

**P2 — Knowledge/media foundation:** one tenant-scoped document/media ingestion and retrieval pipeline, Docling POC, versioned source/segment/evidence model, source ACL and revocation. Continue using pgvector; structured sources unaffected.

**P3 — Chief of Staff harness:** select Deep Agents on proven compatibility, typed gateway, scoped subagents, retrieval+finance engines, checkpoints and run timeline. Use local/cloud provider adapters. Preserve ADR-14 and the Work runtime.

**P4 — Admin integrations:** model and embedding provider registration, sealed credentials, health/rotation, connector catalog, per-tenant quotas/cost/residency, AI agent settings, audit. Existing admin UI stays common.

**P5 — Portable deployment, cache and security:** on-prem Compose/Helm test, OpenTofu modules, secrets adapter, safe Valkey POC, sandbox and egress policies, backup and recovery, ISO evidence matrix, OWASP tests.

**P6 — Multi-tenant visual & functional acceptance:** screenshots across representative tenants/roles/viewports, data and AI tests, financial parity, accessibility, perf/security, offline E2E demonstration, release notes and rollback.

### Critical acceptance criteria

1. Exactly 9 business modules and 52 feature registrations mapped 1:1 to HTML with source references. `budgeting_fpa` persistent technical ID and historic Work/plan/wid refs remain valid.
2. Change ONE shared navbar/dashboard/widget/popup component; representative organizations inherit the change with scoped items only, proven by Playwright.
3. Every UI PR includes design-system-read proof, screenshot manifest update or approved reference, before/after/diff, mobile/desktop/light/dark, accessibility and no overflow/clip/console errors.
4. Chief of Staff correctly answers a question needing both a finance GL row and a clause from a scanned PDF with page citation, then prepares but does not approve a case.
5. Chief of Staff supports image and audio evidence with page/bbox or timestamps, while displaying extraction uncertainty and provenance.
6. One work process/approval engine, one agent registry, one widget registry, one governed metrics registry and one canonical business-data owner per domain.
7. Cross-tenant retrieval, cache, embeddings, media links, credential reads and result exports are denied by tests even after ACL revocation and policy changes.
8. Background/scheduled work cannot generate new text-to-SQL; explicit signed-in user data questions remain allowed with existing SQL safety.
9. Admin: encrypted provider credential, no secret readback; test connection and model capability, per-tenant quota and egress restrictions; permitted on-prem provider works with cloud egress disabled.
10. Offline/on-prem integration test succeeds with locally served models, object storage, secrets, OpenTelemetry, PostgreSQL and no mandatory cloud endpoints.
11. All new dependencies appear in a license/SBOM decision register and have a tested rollback; proprietary/EE features are never silently assumed open source.
12. No invented pass rates, certification, production readiness, or screenshot/code parity. Status must be `VERIFIED_RUNNING`, `VERIFIED_EXISTING`, `PARTIAL`, `PROPOSED`, `BLOCKED_EXTERNAL` or `NOT_ASSESSED`, with evidence.

---

# CLAUDE CODE — COPY/PASTE MASTER PROMPT

You are the Lead Architect and Implementation Engineer for **Frontier Finance**. Treat all of the preceding sections of this file as binding product requirements and the current repository's ADRs and security controls as additional mandatory constraints. The product must remain functional after every incremental commit.

## Task

Review `ayoubse/Agentic-AI-over-BI` and the product reference repository `ayoubse/Frontier-Finance`. Use the original `exports/FRONTIER_FINANCE_MODULE_MAP_V48.html` as the *business catalogue reference*, but DO NOT name the directories `v48` or treat its 52 features as independent modules. Budgeting & FP&A is one business module with six features. The platform has nine business modules in total.

The user-facing AI assistant is now **Chief of Staff**. Rename user-visible strings and navigation consistently; preserve backend aliases/DB references until verified migrations. Chief of Staff must be a multimodal, multi-agent, durable, governed work partner similar in *functionality patterns* to Cowork/research agents, not merely a text-to-SQL bot. It must read structured and unstructured evidence, coordinate limited subagents, use existing prediction/simulation/diagnostics engines, produce grounded artifacts, and respect human approvals and the existing ADR-14 SQL-origin rule.

## Non-negotiable software architecture

- **ONE** global app shell/navbar, **ONE** shared dashboard shell, **ONE** dashboard switcher, **ONE** widget registry/renderer, **ONE** popup/inspector design pattern, **ONE** Admin shell, **ONE** agent registry/capability gateway and **ONE** Work process authority. Configurable per-tenant content is not separate tenant UI code.
- **Always read** `.claude/skills/frontier-design-system/SKILL.md`, root and frontend CLAUDE.md/AGENTS.md, and approved screenshots before making any UI. Extract/store screenshot design knowledge. Render UI via a browser and check Playwright screenshots. NEVER claim visual quality or completion without looking at the rendered result. Do not silently regenerate baselines.
- Auto-Ontology is one existing semantic/metadata **technology**, not the name of Frontier Finance's platform. Encapsulate it gradually behind typed interfaces; do not rename or break it during first phases.
- Source systems and media are connected through **adapters**. The ontology links approved business objects and the source evidence. Store original unstructured files separately; never assume that RAG text is an authorized ledger fact.
- Cloud-agnostic, Kubernetes/on-prem/offline runtime, optional local inference and local identity/object storage/secret services; cloud-specific services only through adapters and policy.
- ISO/IEC 27001/27002/27017/27701/42001 control mapping, tenant and role security, encryption, secrets, secure AI/MCP tools, data residency and audit. Certifications are not implied.
- Terraform/OpenTofu IaC, Helm, reproducible local setup, immutable releases, rollback and documented backup/restore.
- Admin integrates LLM model providers (OpenAI/Azure/Anthropic/local vLLM where adapter verified), other enterprise sources (SQL, SAP, SharePoint, documents, market APIs), model capability metadata, secrets, test connection, health, budgets, usage, tools, agents and approval controls. Never leak credentials or grant cross-tenant controls via UI.
- Cache results only with safe scope/version keys, revocation invalidation and reauthorization; support local Valkey as an optional adapter.
- Reuse current financial engines/metrics/MLflow/OpenUI/PostgreSQL/pgvector/Work/Widget Registry. Do not introduce competing permanent frameworks, redundant compute or rewrite existing math in an LLM.

## Work plan and deliverables

**First produce and commit a precise audit, not a sweeping physical directory move:**

1. `docs/architecture/REPOSITORY_REALITY_AND_TARGET.md`: actual directory map, code owners, active APIs, import graph, platform versus modules versus features, stores, 9/52 catalogue mapping, collisions, usage paths and migration barriers.
2. `docs/architecture/ARCHITECTURE_ADRS.md`: choices and rejected alternatives, including agent harness, multimodal ontology, UI owner, module boundaries, Work authority, model gateway, cloud/offline deployment and caching.
3. `docs/research/OSS_ADOPTION_MATRIX.md`: every candidate from Section I, license/license risks, feature overlap, deployment compatibility, versions, cost/security, decision and minimal POC.
4. `docs/design/DESIGN_SYSTEM_CONTRACT.md`, `docs/design/references/manifest.yaml` and screenshot/Storybook/Playwright review plan; identify current actual UI components and approved baseline visuals.
5. `docs/admin/ADMIN_INFORMATION_ARCHITECTURE.md`: platform vs org admin, modules/features, dashboard/widget studio, provider management and secret handling, data/ontology/media, workflows, audit, integrations, deployment health.
6. `docs/architecture/MULTIMODAL_CHIEF_OF_STAFF.md`: end-to-end source → parse → ACL → objects/links → retrieval → multiagent execution → finance verification → business artifact → human action, plus data contracts, modes and trust-boundary diagram.
7. `docs/security/CONTROL_AND_THREAT_MATRIX.md`: ISO and OWASP mapping with testable controls, ownership, evidence and on-prem/airgap constraints.
8. `docs/architecture/MIGRATION_AND_ACCEPTANCE_PLAN.md`: phased implementation, flags, migration and rollback, test commands and capability acceptance with no invented statuses.

Then implement **only the first backward-compatible safe slice** (e.g., module-feature schema registry plus verified UI/navigation contracts and screenshot/test foundations), in small commits and with the existing regression suite. Do not start rewriting all nine modules. If actual code, licensing or dependencies contradict the proposed target, record a justified ADR and preserve current functionality rather than guessing.

For every implemented feature report: `feature_id`, changed paths, owning module/capability, API contract, tests executed, screenshots captured (if UI), security and performance effect, migration/rollback, license additions, status and commit ID. Never say VERIFIED_RUNNING without an executed test. Keep a clean updated README and human-accessible documentation.

**Final acceptance:** a Chief of Staff investigation uses one SQL KPI, one scanned contract clause, one image or audio evidence item, a verified forecast/scenario capability and an approved Work handoff, in a fully offline tenant-restricted reference deployment; meanwhile, a single shared navbar/design-system change propagates identically to every organization without breaking their distinct permissions.

Do not ask me to invent the existing code structure; inspect the repository. Do not duplicate what already exists. Favor evidence, safe reuse, auditability, polished UI and portable deployments over adding more frameworks.

---

## Primary public research links (as checked on 17 Nov 2026)

- Palantir Multimodal Data Plane: https://www.palantir.com/docs/foundry/architecture-center/multimodal-data-plane
- Palantir Ontology system: https://www.palantir.com/docs/foundry/architecture-center/ontology-system
- Palantir document processing & linked chunks: https://www.palantir.com/docs/foundry/ontology/document-processing
- Palantir media in Ontology: https://www.palantir.com/docs/foundry/media-sets-advanced-formats/media-in-ontology
- Playwright visual comparisons: https://playwright.dev/docs/test-snapshots
- ISO 27001: https://www.iso.org/standard/27001
- ISO 27002: https://www.iso.org/standard/75652.html
- ISO 27017: https://www.iso.org/standard/27017
- ISO 27701: https://www.iso.org/standard/27701
- ISO 42001: https://www.iso.org/standard/42001
- OWASP multi-tenant cheat sheet: https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html
- OWASP MCP Top 10: https://owasp.org/projects/mcp-top-10
- OWASP Web Cache Security: https://cheatsheetseries.owasp.org/cheatsheets/Web_Cache_Security_Cheat_Sheet.html
- OWASP Agent Security: https://owasp.github.io/DevSecOpsGuideline/2-Process/2-2-Develop/2-2-5-AI-Agent-and-MCP-Security/
