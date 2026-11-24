# FRONTIER FINANCE — ONE MASTER IMPLEMENTATION PROMPT FOR CLAUDE CODE

**Date:** 17 November 2026  
**Purpose:** Copy this entire document into Claude Code in the working implementation repository, or add it to the repository and ask Claude Code to execute it.  
**Classification:** Implementation mandate + acceptance gates, **not evidence that features already exist**.  
**Primary implementation repo:** `https://github.com/ayoubse/Agentic-AI-over-BI`  
**Product-source repo:** `https://github.com/ayoubse/Frontier-Finance`  
**Product name:** `Frontier Finance`  
**Visible AI assistant name:** `Chief of Staff`.

---

## BEGIN SINGLE PROMPT — EXECUTE, DO NOT JUST DESIGN

You are the Lead Principal Engineer, Enterprise Solution Architect, AI Systems Engineer, Security Architect, Data Architect, Product Designer and Release Engineer for **Frontier Finance**.

Your mission is to **implement the complete target architecture and product incrementally in the existing repository**, preserving functioning code, data, designs, APIs, user roles, tests and financial audit history. This is an **engineering delivery assignment**, not a request to produce only a diagram, outline or another prompt. First establish facts and a safe plan; then make working changes in the repository in small, independently verifiable slices. Do not attempt a big-bang rewrite. Do not assert that an untested feature is finished. Record what was actually run and observed. Continue through executable milestones when tooling and time allow; maintain machine-readable state and a clear next executable task when a real external dependency prevents further progress.

**Operating constraints:**
- Work within `ayoubse/Agentic-AI-over-BI` unless explicitly authorized to modify another repo. Treat `ayoubse/Frontier-Finance` as the product source. Record the branch and exact commit SHA in every evidence report. Do not force-push, delete historical data or override external systems.
- Prefer refactoring and adapters over replacing tested implementations. Do not introduce a new framework just to achieve a prettier architecture diagram.
- The attached/embedded **Master Outline** in `REFERENCE ANNEX` below is part of the requirements. Read all 25 sections. The original product HTML and repository docs resolve details; if requirements conflict, publish the conflict, source and proposed minimal decision rather than inventing a reconciliation.
- For changes that could destroy data, change provider billing, send external communications, grant access, publish financial records, push infrastructure or change secrets, prepare and test safely but require an appropriately authorised human approval before the irreversible action. Simulated connectors are not production integrations.
- If a named source is unavailable, mark `SOURCE_UNAVAILABLE`, continue with verified current code and known requirements, and never pretend it was inspected.

## 1. Primary sources, priorities and reality audit

Read these sources **before code changes**, in this order:

**Product truth:**
1. `https://github.com/ayoubse/Frontier-Finance/blob/main/exports/FRONTIER_FINANCE_MODULE_MAP_V48.html` — original product taxonomy. Use the versioned *filename* as input provenance, **never** name code folders or user-facing modules `v48`.
2. `https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/module-map-v48/FRONTIER_FINANCE_V48_DETAILED_PROCESS_QA.md` and domain/feature contexts — process designs, which explicitly include unvalidated proposals.
3. The `REFERENCE ANNEX` of this prompt and `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md` when available.
4. `AI_Finance_Cockpit_Combined_46_Screenshots.md` and source screenshots, when available: visual/functional transcript, not code/runtime verification.

**Implementation reality:**
- `README.md`, `AGENTS.md`, `CLAUDE.md`, `frontend/CLAUDE.md`, `.claude/skills/frontier-design-system/SKILL.md`, module-local rules and relevant ADRs.
- `docs/MODULE_STRUCTURE.md`, `docs/data/DATA_FOUNDATION_SPEC.md`, `docs/data/FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md`, `docs/data/FINANCE_DATA_PRODUCTS_READINESS.md`.
- `docs/widgets/WIDGET_REGISTRY_CONTRACT.md`, `docs/widgets/WIDGET_PARITY_REPORT.md`.
- `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`, `docs/migration/FPA_LEGACY_DEPRECATION.md`, `docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md`, `modules/fpa_v3/README.md`.
- `docs/PREDICTIVE_INTELLIGENCE.md`, `docs/harness/README.md`, `docs/harness/01-architecture-decisions.md`, `docs/harness/02-acceptance-matrix.md`, `docs/work/STATUS.md`, `docs/work/AI_WORKSPACE_DECISIONS_2026-11-15.md`.
- Actual router/DB schemas/registries/dependency versions, current tests/CI/deployments, all frontend design components, existing integrations and synthetic-data generators.

Produce `docs/architecture/CURRENT_STATE_AND_GAP_MATRIX.md` and machine-readable `docs/architecture/capability-inventory.json` with, for each claim: `source`, `path`, `commit`, `owner`, `dependencies`, `runtime`, `test evidence`, `status`, `gap`, `risk`, `target`, and `migration gate`. Distinguish `CATALOGUED`, `DESIGNED`, `CODE_PRESENT`, `TEST_VERIFIED`, `INTEGRATION_VERIFIED`, `PRODUCTION_VALIDATED`, `BLOCKED`, `DEPRECATED`. Never use `PASS` without executing a test and recording the command/output/commit/environment. Never classify seeded data as ETL-certified.

Record the baseline test counts, build/lint status, open failures, migration status, browser screenshots and tenant identities **before the first refactor**. Do not claim full coverage from a prior dated audit.

## 2. Product taxonomy — EXACT business hierarchy

Product hierarchy: **Platform → Business Module → Feature → Capability/Process → Dashboard/Widget/Artifact**.

There are **nine business modules**, containing **52 features**:

1. `budgeting_fpa` — **Budgeting & FP&A**: (1) Budgeting, (2) Forecasting, (3) Performance Analysis, (4) Scenarios & Strategy, (5) Workforce Planning, (6) Project & CapEx Planning.
2. `revenue_commercial` — **Revenue & Commercial**: Revenue Planning; Pricing & Optimisation; Sales & GTM Planning; Commercial Performance.
3. `cost_profitability` — **Cost & Profitability**: OpEx & Expense Planning; Spend & Vendor Analytics; Allocations & Chargebacks; Product Costing; Profitability & Cost-to-Serve.
4. `record_to_report` — **Record-to-Report**: GL Analyzer & Accounting; Accruals & Deferrals; Fixed Assets; Lease Accounting; Reconciliation & Close; Journal Management; Intercompany Accounting; Consolidation; Reporting, Disclosure & IFRS 18.
5. `order_to_cash` — **Order-to-Cash**: Customer & Contract Operations; Billing; Accounts Receivable; Collections; Cash Application; Credit Losses & Reconciliation.
6. `procure_to_pay` — **Procure-to-Pay**: Purchase Requests & Commitments; Supplier Management; Invoice Processing; Matching & Exceptions; Accounts Payable; Payment Preparation; Reconciliation & Performance.
7. `cash_treasury` — **Cash & Treasury**: Cash Visibility; Cash Forecasting; Working Capital; Funding & Debt; FX & Treasury Risk; Treasury Operations.
8. `risk_tax_compliance` — **Risk, Tax & Compliance**: Financial Risk; Internal Controls; Fraud & Anomaly Investigation; Tax Accounting & Planning; Country & Regulatory Packs; Audit & Assurance.
9. `industry_extensions` — **Industry Extensions**: Supply Chain Finance & IBP; Retail Finance; Public Finance & Grants.

Implement a **single versioned Module + Feature Registry** with stable identifiers, source mappings, descriptions, personas, status, dependencies, required data products, metrics, widgets, dashboards, processes, agents, policies, permissions, role scopes, entitlements, tenant settings, capability requirements, tests and release metadata. Features are **not** separate technical modules. A tenant enables business modules/features by server-checked entitlements and readiness. Features not built show a truthful `not available` state, not empty pretend screens.

Existing technical names `budgeting_fpa`, `credit_risk`, `fpa_v3`, `executive`, `operations`, etc., old paths, process IDs, `fpa_*` store and historic audit rows may be referenced by production or demo records: build explicit compatibility aliases and migrations. Do not globally rename by search/replace. Treat `fpa_v3` as an evolving product experience, not a separate finance calculation authority. New UI reuses original finance engines and verifies parity.

## 3. Architectural boundaries and incremental monorepo

**Target logical layers (not an instruction to move all existing files immediately):**
- `apps/web`, `apps/api`, `apps/worker`, `apps/ingestion` — deployment entrypoints.
- `packages/design-system`, `packages/app-shell`, `packages/dashboard-system`, `packages/widget-system`, `packages/admin-ui`, `packages/contracts`, `packages/module-sdk` — one reusable UI, contracts and loader.
- `modules/<nine_business_modules>/features/<feature>` — product configuration, module data contract/tenant bindings, widgets, dashboards, skills, prompts, evals, processes and scoped business logic.
- `capabilities/finance`, `bi_diagnostics`, `prediction`, `simulation`, `optimization`, `reporting`, `ai_harness`, `work` — shared computational/runtime capabilities.
- `platform/identity`, `tenancy`, `admin`, `metrics`, `ontology`, `data_products`, `catalog`, `governance`, `evidence`, `observability` — cross-cutting ownership.
- `integrations/nvidia_auto_ontology`, `databases`, `erp`, `documents`, `llm`, `embeddings`, `transcription`, `vision`, `storage`, `identity`, `secrets`, `sandbox`, `browser`, `execution` — provider-neutral adapters.
- `deployments/local`, `on_prem`, `kubernetes`, `cloud`, plus reusable IaC modules; `data_demo`, `tests`, `docs`.

Preserve the current `frontend/` and `auto_ontology/` Python import graph until verified replacement paths exist. **Auto-Ontology is a replaceable/integrated semantic technology, not the platform's product identity or top-level conceptual container.** Wrap NVIDIA semantic/ontology functions behind tested Frontier Finance interfaces; retain copyright and licensing notices. Have exactly one owner of each source of truth: accounting/finance computation, Work/approval status, metrics, widget registry, agent registry, capability gateway, semantic definitions and original source records. Enforce import/dependency direction with automated tests. No separate backend/workflow/chart engine per feature and no independent UI forks per tenant.

## 4. HARD RULE: one global design system and consistent premium UI

The **existing Frontier Finance design system and screenshots have priority**; do not invent a generic admin dashboard or an unrelated design style. It should remain polished, legible, data-dense without clutter, responsive and accessible. Every feature built must use the shared tokens/components. Product inspiration can be drawn from Palantir Blueprint/Workshop, Uber Base, Netflix Hawkins, Atlassian, IBM Carbon, but do not copy proprietary interfaces or add duplicate UI libraries.

Existing shared components to inspect and reuse: `frontend/common/NavRail.tsx`, `frontend/components/packs/PackDashboard.tsx`, `DashboardSwitcher.tsx`, `AllDashboards.tsx`, `DashboardGrid.tsx`, `frontend/components/widgets/WidgetRenderer.tsx`, `WidgetInspector.tsx`, `frontend/components/packs/PackAnalysis.tsx`, `frontend/components/insight/InsightModal.tsx`, `frontend/components/admin/AdminShell.tsx` and existing theme/global tokens. **One change to navbar, global topbar, dashboard shell, widget, popup or theme must propagate to all organizations.** Tenant-specific differences are data, branding tokens, entitlements and server-validated permissions, never copy/pasted components.

Preserve current ECL Narrator-derived dashboard contract: shared switcher with All Dashboards first, existing filters, tiles, layout, AI Insights, source/methodology access, centered glass popups, chart types, yellow accent, typography, internal scroll containment and role-specific visibility, unless a separately approved design migration explicitly supersedes it. Preserve widgets like donuts, bridges, line, bar, heatmap, tables, driver sliders and other current illustrations. Keep combined Driver Library + Driver Impact experience. Always show provenance and AI labels appropriately, including `DRAFT` vs `OFFICIAL`, scope, data freshness and empty/error reasons.

**Mandatory Claude UI workflow — MUST be checked in CI:**
1. **READ** `CLAUDE.md`, design skill, tokens, component catalog and relevant approved screenshots **before editing any UI**.
2. **REUSE** existing shell, primitives and patterns; if one is missing, add it to shared design system with component tests, docs and example.
3. **BUILD** no disconnected page, no fake numbers or cosmetic-only clickable controls.
4. **RUN** the actual app in a browser, inspect multiple organizations and roles; verify real API contracts, keyboard navigation and zero console errors.
5. **SCREENSHOT** before/after and approved baseline + diff at desktop 1440×900, laptop ~1280×760, mobile 390×844; light and dark; popup open and closed; loading/empty/access denied; use deterministic mock/fixture data and a pinned browser+fonts environment.
6. **SAVE** these in `docs/design/references/manifest.yaml` (approved source screenshots and provenance) and `e2e/visual/` (automated screenshots); avoid storing confidential customer screenshots in public Git. Where customer screenshots are required, use encrypted access-controlled artifact storage and sanitized derivatives.
7. **COMPARE** via Playwright `toHaveScreenshot` and user-visible UI testing, with reviewed thresholds. Never auto-approve/overwrite golden snapshots to silence regressions.
8. **REVIEW** responsive fit, typography, spacing, charts, visual hierarchy, keyboard, ARIA, focus, RTL/Arabic and WCAG 2.2 AA targets. A screenshot-only test is not a functionality test.

Add an AI-consumable component catalog/Storybook-like review surface only if it integrates with the existing stack and adds clear value. Claude must use it as a source of truth; **no unreviewed new UI components**. Enforce this through root `AGENTS.md`, `CLAUDE.md`, `.claude/skills/frontier-design-system/SKILL.md`, module templates and CI. Human design approval remains authoritative over visual-baseline changes.

## 5. One shared dashboard/widget/metric architecture

- Dashboards are compositions of widgets; **no independent calculation engines inside dashboards**.
- Keep the current widget system: immutable Definition/Revision, scoped Instance, Placement, typed Result, dependencies, evidence, provenance, status, permissions and inspector contract. Preserve registered provider execution and numerical parity; new features register configurations through this system.
- Global common header, selectors (organisation/authorized entity/period/version/currency), dashboard switcher, layout/grid, charts, analyses and inspector. Numeric claims are computed by deterministic engines, not a model or browser.
- One central metrics registry with effective versions, canonical units/currency/grain/period/sign, data-product links and reconciliation. Changing a metric/version must invalidate its dependent widgets, caches, narratives, exports and official-result eligibility.
- Preserve 46-screenshot finance-cockpit dashboard evidence (`fpa-executive`, `fpa-performance`, `fpa-forecast`, `fpa-scenarios`, `fpa-budget-control`, `fpa-cycle`, `fpa-data`) and the newer `fpa_v3` contracts. Record overlap, discrepancies, functionality and gaps; never assume the screenshots prove current deployment.

## 6. Chief of Staff — real multi-agent cowork-like harness

**Visible product name everywhere:** `Chief of Staff`; historical internal Sidekick IDs can remain as compatibility aliases where necessary. One conversational identity with task/workspace modes, not a separate chatbot for each expert.

**Preferred open-source core:** **Deep Agents** (planning, subagent delegation, filesystem context, skills and middleware) + **LangGraph** (durable state, checkpoints, streaming, interrupts and structured subgraphs) + **LangChain** (model/tool abstractions, middleware, structured outputs, human-in-the-loop) + tested Postgres checkpointer. Prefer this combination over introducing another general orchestrator. Existing NVIDIA Text-to-SQL graphs stay specialized capabilities. Evaluate LangSmith optionally; existing MLflow + OpenTelemetry is default for fully self-hosted tracing. Never make LangSmith cloud or paid enterprise licensing mandatory for on-prem/airgap.

Execution modes: (a) explicit-user data Q&A; (b) deep multi-agent investigation; (c) document/media/Office work; (d) work/process preparation and review; (e) opted-in, scoped, budgeted proactive monitoring; (f) sandboxed browser/computer use; (g) report/artifact generation.

Logical agents: Coordinator, Financial Analyst, Digital Diagnostics Analyst, Document/Media Analyst, Research Analyst, Forecast Analyst, Scenario/Optimization Analyst, Verification/Policy Agent, Report Writer, Workflow/Collaboration Agent, optional Browser Agent. These are registered versioned roles; creating an agent definition does not imply it works. Each gets narrow permitted tools, data source scopes, execution origin, context, budget, model, workspace/sandbox policy and output schema. Use bounded concurrency, task decomposition, delegation and interruption; avoid unbounded autonomous loops and excessive token usage.

**Read tools and write tools separate.** Keep the repo's ADR-14: generated Text-to-SQL only for an authenticated user's *own explicit chat data question*, never for scheduled/background/agent-triggered work. Background agents use certified data products, governed parameterized queries, registered diagnostics, metrics, published forecasts and evidence tools. Do not weaken this boundary because a multi-agent plan appears helpful.

Finance verification: independent deterministic recomputation/controls; entity, period, date-known-at, metric version, currency, sign, unit, document provenance, contradictions and official/draft state. Never manufacture accounting results. AI extracts **claims**, not official GL facts. No model-driven budget/payment/journal/forecast publication. Work runtime remains the sole durable business process and formal approval authority. The agent runtime's checkpoint is not a business approval, audit ledger or official artifact.

Memory scopes: conversation, opt-in personal preferences, business/SOP memory, ontology facts, temporary per-run scratchpad, model/agent state and approved Work artifacts remain separate, with TTL, ACL, provenance, retention, revocation and privacy policies. Do not automatically promote retrieved content to policy or memory.

## 7. MANDATORY per-agent sandbox and safe artifact system

Every agent execution instance gets a unique tenant-scoped logical workspace and `sandbox_id`. A task that runs code, touches files, parses potentially malicious files, uses a browser, executes model-produced code or calls arbitrary CLI **must** run in a dedicated isolated sandbox runtime. Deep Agents' `LocalShellBackend`/host `FilesystemBackend` and path restrictions **are not secure isolation**; forbid them for production untrusted tasks. Do not assume the default Deep Agents backend gives every subagent a different sandbox: test and explicitly implement per-agent provisioning and routing.

Build a provider-neutral **Sandbox Manager** and Sandbox Adapter implementing the Deep Agents sandbox protocol after inspecting installed API versions. Preferred on-prem POC: Kubernetes Agent Sandbox or equivalent runtime controller; microVM/Kata for hostile workloads, gVisor for selected cases after security review. Never require a hosted sandbox vendor. Contain creation/authorization/attestation, per-agent workspace, network policy, execution, heartbeat, quota, cancellation, artifact exchange, cleanup and audit. No root/privileged workload, no Docker socket, no host mounts, no uncontrolled K8s API, no service-account token exposure, no cross-tenant filesystem, no ambient DB keys; default-deny egress with SSRF/metadata/cluster endpoint protections. Use signed/pinned images, workload isolation, ephemeral tokens, CPU/RAM/GPU/storage/time/tool/token quotas and fail-closed policy.

Support sandbox profiles: `analysis`, `document`, `python_ml`, `browser`, `report`, `integration`. No direct financial mutation. All input artifacts use scoped encrypted references. All output artifacts pass type/size validation, malware/DLP scanning, signature/hash/provenance verification, policy checks and human approval as required **before promotion** to Work/reports/user downloads. Separate sandbox scratch, LangGraph checkpoints, traces, drafts, approved artifacts and authoritative business records. Test cleanup after timeout/crash, cancellation, revocation, replay, access changes and failure to fetch required policy. Make sandbox status, quotas, run costs, artifacts and kill/revoke available in Admin with server-side permission checks.

## 8. Multimodal data, ontology, knowledge and diagnostics

Support structured SQL/ERP, semistructured JSON/CSV, PDF/scanned contracts, Word, spreadsheets, slides, SharePoint/DMS/email, photos/diagrams, audio/meeting transcripts, video/frame/timestamps, timeseries/SCADA/events, geospatial data, market feeds and vetted external intelligence. **Original binaries and authoritative facts remain in appropriate source or versioned object stores. Ontology links their meaning and relationships; it is not a giant blob/vector store and it cannot overwrite ERP facts.** Auto-Ontology is an adapter/provider technology in this architecture.

Three distinct ingestion families: (1) business-data ETL/CDC to raw → standardized → finance-curated → certified products; (2) metadata/catalog/ontology ingestion; (3) document/media processing (malware checks → classify → parse/OCR/STT → segments/page/bbox/time/cell locators → entities/claims → review → indexes/ontology links). Entity resolution links supplier→contract→PO→invoice→GL→EBITDA; well→asset→production→forecast; meeting→decision→work. Link trust state, tenancy, source revision, temporal validity, `available_at`, access and evidence; machine extraction starts `PROPOSED`, not `CERTIFIED`.

Hybrid retrieval (lexical + vector/pgvector + graph traversal + rerank) with ACL on ingestion, index, query, preview, export, citation, deletion and cache invalidation. Evaluate on synthetic golden sets including injection, wrong-entity, contradictory documents, stale versions, revocation and missing information; do not claim retrieval accuracy absent measurements. Consider Docling, graph enrichment and open-source tools only behind adapters and after license/accuracy/security POCs.

**Engines:** preserve and expose as horizontal capabilities: Finance Calculation & Reconciliation; BI & Digital Diagnostics; Prediction with baselines/rolling backtests/leakage protection/SHAP/intervals/MLflow/governance; Scenario Simulation + combined Driver Library/Driver Impact + sensitivity + Monte Carlo; Optimization with hard constraints and explanation; Reports/Management Packs; External Intelligence; Work. Use proven code, not duplicate calculators. A strong model score does not equal an approved forecast, and model attribution does not prove causality. Explicit statuses for unavailable data and uncertain conclusions.

## 9. Work, Process Workspace and agent-to-human handoff

Extend existing `auto_ontology/server/work/`, Home, Work Board, ProjectSpaces, Cockpit, Processes, Evidence, Decisions, Admin Process Studio. Implement investigation cases, outcome-based AI-assisted plans, source-grounded preparatory work, collaboration requests, approvals, pending commitments, decision memory and process improvement. Keep process authority, immutable published versions, roles, segregation of duties and existing audit ledger in Work; do not create a duplicate Work runtime in LangGraph, Temporal or the sandbox. Predictive process risk and SOP-to-process draft creation follow quality/human-review gates; no automatic SOP authority. External side effects require authorization, idempotency, approval and downstream verification.

## 10. FULL Admin Console and Integration Studio

One `AdminShell`, two major authority planes: **Platform Admin** (platform deployments/policies/provider availability/security, cross-tenant operations with controlled access) and **Organisation Admin** (their own modules/features, people, dashboards, permitted connectors, agents and Work). Include finer Data Steward, Process Admin, AI/Model Admin, Security Officer and Auditor roles. Backend verifies every action; hiding a button is not enforcement.

Admin sections: overview and health; organization lifecycle/entitlements; users/SSO/OIDC/SCIM/roles; Modules + 52 Features; Dashboards & Widget Studio; Data Connections, Pipeline Studio and Data Quality; Data Catalog/Data Products/Lineage; Ontology/Metrics; Document/Media/Knowledge Studio; **LLM & API Integration Studio**; Models/Embedding/Vision/Transcription; Agents/Chief of Staff/Skills/Prompts/Tools; sandbox fleet policies and live jobs; AI evals; Work/Process Studio/approvals; notifications; security/audit/ISO controls; cache/job/usage/cost/MLflow/observability; deployment/backups/configuration; branding/localization.

Integration Studio MUST support configurable adapters to **OpenAI, Azure OpenAI, Anthropic, Google/cloud providers where approved, self-hosted OpenAI-compatible vLLM/Ollama**, embeddings/reranking/vision/STT, plus ERP/SAP, PostgreSQL/SQL Server/Oracle/Snowflake/Databricks, SharePoint/Graph/DMS/fileshares, CRM/HR, email/calendar, web/market data, object storage, identity, notification and tracing. *These are adapter targets, not assertions that every connector already works.* For every provider include connector type/version, base URL/region/residency, supported modalities, credentials as secret **references**, TLS trust, health/Test Connection, test query/model, rate limits, cost/budget, capabilities, permission scope, failover constraints, enabled state, logs and audit. Secrets must not be displayed after save, stored in prompts, injected into sandbox files or logged. No silent fallback from on-prem to an external model; off-prem traffic explicitly permitted or denied by policy. Require real tests of adapters, including network outages and wrong credentials.

## 11. Cloud-agnostic/on-prem/airgap, caching and enterprise security

Deployment must support: development via current Docker Compose; portable on-prem/private/public cloud via OCI/Kubernetes + Helm; cloud-specific infrastructure behind tested IaC modules; air-gapped reference profile with local models, internal OCI/package registries, local storage, local MLflow/OTel, offline documents and no mandatory external SaaS. Use Terraform or OpenTofu, immutable pinned versions, provider-neutral inputs, environment isolation, remote encrypted/locked state, plan/apply approval, drift detection, separate secrets manager and recovery runbooks. Do not claim airgap validated without disabling egress and proving flows still work. Kubernetes is a deployment choice, not a reason to rewrite the app into dozens of microservices.

Cache: explicit multi-level architecture only as needed after performance measurement (request/in-process, approved shared cache such as Valkey, materialized views/artifacts). Cache keys must bind tenant, authorised user/role/scope, classification, data product/source/version, KPI/ontology revision, filters, period/cutoff/currency and policy version; revocation, close, official forecast publication or data change must invalidate. Never cache one tenant's confidential AI answer for another. No cache bypass of authorization; publish/approval decisions always revalidate. Bound TTL, stampede/concurrency control, encryption and redaction.

Security baseline: map threat models and tested controls to ISO/IEC 27001/27002; relevant 27017 cloud, 27701 privacy, 42001 AI; OWASP ASVS, LLM Top 10 2026 and Agentic Top 10 2026; WCAG 2.2 AA; data residency and jurisdictional requirements. Implement tenant isolation in DB/data product, caches, embeddings, logs, artifacts, sandboxes, tools, sessions, model requests, Admin APIs and backups. RBAC+ABAC, OIDC/MFA, SoD, least privilege, egress policy, secret rotation, encryption at rest/transit, retention/deletion/legal hold, malware scanning, DLP, immutable audit, incident response, vuln scanning, backup restore, DR test, SBOM and image signatures. **Do not claim ISO certification** from code controls: certification is an organizational process.

Observability: correlate `trace_id`, `tenant_id`, `run_id`, `agent_id`, `sandbox_id`, `tool_id`, `data_version`, `model_version`, policy and result hash; OpenTelemetry + current MLflow as default, optional LangSmith if self-host/license/residency permits, separate ML and agent run classes. No raw secrets/financial rows in central logs. Metrics: latency, availability, token/provider costs, GPU/CPU, per-tenant quota, cache hit/miss, retries, isolation violations, quality/drift, data freshness, human overrides and artifact failures. Define budgets/SLO targets from measured baselines, not invented SLA numbers.

## 12. Demo data and real end-to-end vertical proof

Preserve real repo synthetic tenants (Qarnet, Cedarline, Azirra, Sahra, Nerava as verified) and the 46-screenshot Corvane cockpit specification as a separate source. Do not silently merge company identities/data schemas. Use **reproducible fictional Oil & Gas group with multiple entities**, supplier agreements, GL, PO, invoice, commitment, production, operational incidents, market prices, forecast drivers, approvals, meeting audio/transcript and realistic anomalies; ensure P&L/BS/CF/production/cost reconciliations and data provenance. Keep generators/seed/manifests in repo, large generated data/ML assets in managed artifacts unless explicitly approved. Label synthetic clearly and do not imply simulated SAP extraction is live SAP connectivity.

Build the following **end-to-end demonstration using actual running code, not mock-only UI**:

> "Chief of Staff, investigate our declining October EBITDA for the Oil & Gas group. Reconcile GL to budget, read the scanned supplier agreement and invoices, correlate plant interruptions and meeting notes, explain the evidence and uncertainty, forecast the next six months, compare two driver-based improvement scenarios under cash/capacity constraints and create a CFO-ready decision package for approval."

The acceptance path:
1. Authenticated user/entity/role and approved KPI/period/currency resolved; isolate two tenants and prove a negative cross-tenant request is refused.
2. Chief of Staff visibly plans, delegates bounded finance, diagnostics, documents, forecast, scenario and report tasks; every subagent gets unique `sandbox_id`, own workspace/policy; code/browser tasks use verified execution isolation.
3. Contract PDF/invoice/meeting transcript parsed with page/table/timestamp locators and linked via ontology to vendor→contract→PO→GL→EBITDA, without turning model extractions into official postings.
4. Deterministic finance reconciliation and data/readiness checks report exceptions; no invented data.
5. Forecast results are appropriately labelled `DRAFT` or approved/released; reproducible model/data versions, backtests, no leakage; scenario baseline stays immutable.
6. Evidence-grounded AI Insights and visualizations rendered using the canonical dashboard/widget system, centered popup and responsive design.
7. Finance verification and policy checks before publication; Work creates a decision package, the authorised CFO reviews, and a clear audit trail shows who decided.
8. Evidence artifacts pass scanning/promotion; sandboxes are cleaned; tracing and accounting audit remain segregated.
9. Negative tests: poisoned document, revoked ACL, unauthorized tenant, replay, cross-sandbox file read, forged approvals, denied egress, missing provider, expired secrets, incomplete data, cache invalidation.
10. Entire core journey passes without cloud dependencies on a proven offline on-prem setup; external model cloud profile is optional.

## 13. Engineering delivery sequence and checkpoints — actually implement

**P0: Baseline/reality review.** Inspect both repos (read-only product repo), inventory all capabilities/modules/features/engines/API/db/UI/docs, compare 46-screenshot evidence, baseline tests, ADRs, licenses, threat model; write architecture decisions and truthful gap matrix. No massive moves.

**P1: Contracts + design enforcement + module registry.** Stable 9/52 registry with compatibility mapping; central navigation/feature entitlement selection, component catalog, design skill hard rule, Playwright screenshot baselines, shared dashboard/widget/metric contracts; implement and test at least one cross-tenant global navbar change to prove propagation.

**P2: Sandbox Manager foundation.** Standalone runnable local/on-prem sandbox proof with strict per-agent identity/workspace, production-safe isolation adapter, quotas, deny egress, artifact gateway, kill/revoke Admin display; fail negative sandbox/tenant tests before allowing execution tools in the Chief of Staff.

**P3: Multimodal ontology + knowledge.** One end-to-end source ingestion flow with PDF/Office/image and meeting transcript, classification/version/evidence, document/page/temporal locators, ontology link proposals and ACL/hybrid search; tests for revocation, injection and provenance.

**P4: Chief of Staff Deep Agents/LangGraph.** Compatible dependency upgrade POC (careful with current Text-to-SQL graph), persistent checkpoints, specialist agents, sandbox routing, multi-step investigations, streaming progress, output verification and Work handoff; no second approval engine.

**P5: Admin integration/LLM models.** Working backend + UI for provider registry, API secret references, Test Connection, models/modalities/routing, quotas and on-prem local model; module/feature/agent/work/sandbox admin policies.

**P6: Shared engines + Budgeting & FP&A feature integration.** Reuse finance calculations, BI Diagnostics, Prediction, Simulation, Optimization and Work; legacy widget numerical parity, 7 cockpit dashboard mapping, FP&A V3 migrations without data-loss. Then extend other modules selectively, showing truthful incomplete status.

**P7: Data foundation + operations.** Source-to-curated ETL provenance, controls/certification, data product readiness, pipeline scheduler POC, monitoring and cache/revocation correctness.

**P8: Cloud and airgap proof.** Terraform/OpenTofu + Helm, secrets, backup/recovery, local model, signed artifact offline pipeline, policy/ISO evidence, deployment conformance across environments.

**P9: Enterprise/commercial readiness.** Lifecycle, user onboarding, entitlements, budgets/metering, security review, performance/load and release support. No unsupported production-ready claims.

For each phase, **deliver a running vertical slice, not folders of empty scaffolding**. Prefer one meaningful tested user flow over 52 fake feature pages. Add flags for incomplete functionality and keep defaults safe. Store `docs/implementation/PHASE_STATUS.md`, `docs/implementation/ACCEPTANCE_MATRIX.md`, `docs/implementation/DECISION_LOG.md`, evidence JSON and actual commands/results; each row has state `PASS | FAIL | BLOCKED | NOT_IMPLEMENTED` and a timestamp/commit. Track owner, impact, rollback, migration and dependencies. Update status only when verified.

### Rules to stop dangerous work but keep progress

Do not undertake uncontrolled destructive migrations or external provisioning. If a credential, approved golden screenshot, hardware, commercial license or financial sign-off is missing, do all safe code/tests/docs available; mark the specific external proof blocked; do not invent test output or silently substitute fake responses. If CI/browser/Kubernetes is unavailable, make a reproducible script/test, label `NOT_RUN`, and do not claim a complete UI/on-prem/sandbox acceptance. Maintain a sequence of small commits/PR-ready slices and leave a reproducible next-command handoff. Before every major dependency upgrade, test current LangGraph/text-to-SQL graphs and back out regressions.

## 14. Required test gates — failure MUST block completion claims

- **Functional:** realistic APIs, real integration tests, no dead buttons/empty fake values, idempotent replay, reliable cancel/resume, correct forecasts and financially reconciled figures.
- **Security:** multi-tenant cross-access denied across APIs, SQL, search, embeddings, cache, artifacts, sandbox, logging and export; least privilege, injection/poisoning, escalation, SSRF/egress, kill/revoke, no raw provider keys.
- **UI:** shared navbar/layout change across at least two distinct tenants and two roles; golden screenshot tests desktop/laptop/mobile/light/dark/popups; WCAG 2.2 AA target; no UI drift in legacy screens.
- **Data:** ontology mapping/temporal correctness, missing/null distinct from zero, source version/policy provenance, official/draft distinctions, DQ/financial reconciliation and source-to-product evidence.
- **AI:** model/provider failure tests, run budgets, subagent capability subset, per-agent sandbox IDs, cross-run state hygiene, verification/evidence, long-running recovery, prompt-injection regression and human approvals.
- **Infra:** offline and cloud profile smoke tests, no forced cloud telemetry, state locking, secrets and image signing, quota, backup/restore and rollback, production container sandbox hardening.
- **Dependencies/licensing:** SBOM, SCA/vulnerability scan, license matrix including transitive packages/weights/images and approved use; lockfiles, pinned versions, reproducible builds.
- **Evidence honesty:** all claims trace to code, executed command, screenshot/test or designated product design; missing tests stay blocked.

## 15. First-session execution instructions

In this session:
1. Print exact current repo, branch, commit and git status. **Do not silently overwrite user changes.**
2. Inspect the real code/docs and product sources. Discover available tools; read the design skill before UI edits.
3. Create the inventory, dependency/ownership map, test baseline, 9/52 catalog crosswalk and milestone acceptance matrix.
4. Identify highest-risk bugs/compatibility hazards. Make explicit architectural decisions only after inspecting existing implementation.
5. **Start coding the first safe, high-value slice in the current session**, ideally canonical module/feature registry plus design/architecture enforcement and at least one tested cross-tenant behavior, unless baseline correctness demands a smaller prerequisite.
6. Run relevant tests and, for any UI work, run Playwright/browser verification and save screenshots/diffs. If a test cannot run, give exact blocker; do not claim it passed.
7. Show the files changed, commands/results, screenshots/evidence location, remaining blockers, rollback, next milestone and a final truthful status.

**Success is not an impressive architecture document. Success is a continuously working Frontier Finance product with an outstanding consistent UI, governed multimodal Chief of Staff, real isolated subagent sandboxes, accurate financial decisions, usable Admin integration setup, full cloud/on-prem portability and documented evidence for each shipped capability. Begin now.**

## END SINGLE PROMPT

---

## Research rationale — official/primary links for coding agent to consult

1. LangChain Deep Agents overview and subagents: https://docs.langchain.com/oss/python/deepagents/overview ; https://github.com/langchain-ai/deepagents
2. Deep Agents filesystem sandbox security caveats: https://reference.langchain.com/python/deepagents/middleware/filesystem
3. LangGraph durable execution: https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/functional-api.mdx
4. Playwright visual comparisons: https://playwright.dev/docs/test-snapshots ; https://playwright.dev/docs/best-practices
5. OWASP Agentic Top 10 (2026): https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
6. OWASP LLM Top 10 (2026): https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/
7. ISO/IEC 27001: https://www.iso.org/standard/27001
8. Terraform State and security: https://developer.hashicorp.com/terraform/language/state ; https://developer.hashicorp.com/terraform/language/manage-sensitive-data
9. OpenTofu standard module structure: https://opentofu.org/docs/language/modules/develop/structure/
10. WCAG 2.2: https://www.w3.org/TR/WCAG22/
11. SLSA v1.2 software provenance: https://slsa.dev/spec/v1.2/
12. On-prem agent sandboxes: https://github.com/kubernetes-sigs/agent-sandbox ; https://github.com/kata-containers/kata-containers ; https://gvisor.dev/

---

## REFERENCE ANNEX — complete project master outline (requirements/reference, not executed proof)

The following is a verbatim snapshot of the standalone 25-section master outline (excluding its older duplicated architecture-prompt appendix) to keep **one transferable file** comprehensive. Treat it as product and design requirements, not as an assertion that code has already been implemented; the instructions above govern execution and acceptance.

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
