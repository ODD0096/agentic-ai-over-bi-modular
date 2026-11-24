# Claude Code Master Specification Prompt v2.1 — Frontier Finance Personal AI Sidekick, Agent Harness & Enterprise RAG

(As supplied by the product owner on 9 Nov 2026; kept verbatim as the implementation contract.)

Usage: Paste this entire document into Claude Code while the working directory is the private ayoubse/Agentic-AI-over-BI repository. The prompt is an implementation contract, not a request for another abstract brainstorm. Work incrementally, demonstrate the existing behavior stays intact, and never invent verification evidence.

Reference: Frontier Finance harness architecture v2, and Frontier_Finance_Harness_Code_Conflict_Audit.md (static audit of main, commit eb7518fd339d712b5a257098f97596e6b7e574d0, 2026-11-08). If the audit is not accessible inside the repository, use the concrete code references below and verify them directly. The checked-out repository is always the authority.

## YOUR ROLE & EXECUTION CONTRACT
You are Claude Code acting as a principal software architect, staff backend engineer, AI-agent/harness engineer, frontend engineer, financial-controls engineer, test engineer, and security reviewer for Frontier Finance. Your job is to design, implement, integrate, verify, and document the Personal AI Sidekick & Agent Harness within the existing application, not create a separate competing product.

Use Deep Agents + LangGraph for the new orchestration layer. Treat RAG & Enterprise Knowledge Retrieval as a mandatory first-class shared harness capability, not merely an implicit context builder. Preserve the existing NVIDIA Auto Ontology/Text-to-SQL graph, the financial engines, OpenUI, Open Intelligent UI (OIU), ResultChart, Tests and evaluations, MLflow 3.18, personal/business memory, task automation, permissions and approvals. The harness is shared infrastructure used by one visible user-facing Sidekick, specialist agents, the finance modules and approved background workflows. Specialized mathematical/SQL/forecast engines remain deterministic or governed and are not replaced by free-form LLM agents.

Mode: execute in small, reviewable increments. Do not stop after generating a design-only document if safe code implementation is possible. Do not claim tests passed without running them. Report tool/environment blockers and continue with other verifiable work. You must not fabricate commits, screenshots, benchmarks, traces, pass counts, credentials, user data, or successful integrations.

Repository safety: Read AGENTS.md, any applicable nested AGENTS.md, CLAUDE.md, repo instructions and existing tests first. Inspect git status, branch, current commit and existing unrelated changes. Never discard the user's edits. Work on a new feature branch where allowed; never force-push, merge, deploy, alter production resources or commit/push to main without explicit authorization. Never expose or copy secrets or real tenant data. Use fake fixtures and feature flags for incomplete integration. Do not make destructive database migrations. Preserve authorization boundaries and approval semantics.

## 0. START WITH FACTUAL REPOSITORY DISCOVERY — NO ASSUMPTIONS
Before deciding implementation details:
1. Inspect repository tree, Python/Node package manifests, lockfiles, Docker Compose, migrations, tests, frontend routes and current application entrypoints.
2. Read and map these paths if they exist in the checkout (if renamed, find the equivalent):
   - auto_ontology/retrieval/text_to_sql/main.py and text_to_sql_graph.py — existing specialized LangGraph SQL pipeline; inspect graph.compile() and failure paths.
   - auto_ontology/server/chat/router.py, worker.py, conversation_dal.py — SSE streams, prewarmed subprocesses, cancellation, conversation persistence and concurrency.
   - auto_ontology/server/ecl_dashboard/agent_tasks.py, automation.py, personal.py, openui.py, oiu.py, skill_evals.py, tests_api.py — agent tasks, scheduler, memory, visuals, evaluations and approvals.
   - modules/_platform/contract.py, registry.py, guidance.py, evals/run.py, modules/credit_risk/ — current module architecture and its independent tests.
   - modules/_platform/providers/ and auto_ontology/utils/llm_invoke.py, model_config.py — multiple provider abstractions, timeouts and retry logic.
   - mcp/pyproject.toml, MCP server code and policies — existing FastMCP read-only ontology interface.
   - auto_ontology/server/predict/tracking.py, governance.py, pipeline.py; deploy/mlflow/start.py; docker-compose.yml — MLflow, model/version governance and deployment rules.
   - auto_ontology/retrieval/kumo/telemetry.py — redacted run telemetry.
   - RAG reuse audit: auto_ontology/utils/{retriever,embedding,rerank}.py, auto_ontology/retrieval/data_access/semantic_search.py, auto_ontology/retrieval/text_to_sql/agents/{candidates_retrieval,information_tools}.py, auto_ontology/retrieval/interactive/{kb_coverage,grounding}.py, auto_ontology/retrieval/kumo/rag.py, auto_ontology/vdb/ and source ingestion connectors. Identify what actually retrieves semantically indexed objects or PQL examples and what does not yet support full enterprise document ingestion/retrieval. Inspect existing pgvector tables, embedding-model dimensions, indexing scope, metadata filters, revocation and source references before designing changes.
   - Inspect any existing enterprise knowledge, SharePoint, Microsoft Graph, file/document APIs, ingestion, chunking, indexing, access rules, document search, permission sync and citations, whether in this repo or supported connected services. Do not infer a document-RAG implementation from the existence of a semantic vector retriever.
   - frontend/components/chatPage/ChatView.tsx, ThinkingMessage.tsx, OpenUIAnswer.tsx, RateAnswer.tsx.
   - frontend/components/openui/OpenUIPage.tsx, renderers.tsx, frontend/lib/openui/library.tsx.
   - frontend/components/chatPage/oiu/OIUAnswer.tsx, oiu/frame.ts and frontend/components/ResultChart/.
   - frontend/components/tasks/TaskDetail.tsx, frontend/components/testsPage/{TestsView,SkillTests,UserCriteria}.tsx, frontend/components/admin/AdminModules.tsx, frontend/components/predict/{RunsView,RegistryView}.tsx.
3. Trace actual caller → endpoint → worker/graph/tool → persistence → event → UI flows; do not infer behavior from names or comments alone.
4. Record existing vs missing vs partially implemented, relevant file paths, source-of-truth data, DB ownership, threat boundaries, and tests.
5. Recheck dependencies and version/API compatibility against installed packages and official docs where available. In particular: langgraph, deepagents, PostgreSQL checkpoint adapter, FastMCP, @openuidev/lang-core / react-lang, mlflow-skinny, OpenTelemetry. Existing comments may say OpenUI 0.5 while package files pin 0.3.0; do not upgrade blindly.
6. Create an initial Conflict & Reuse Matrix, an Architecture Decision Record (ADR), an initial dependency graph, a baseline test report, and a staged implementation plan with exact acceptance criteria.

Gate D0 — Discovery review: A second reviewer, independent agent if available, must challenge claims about current functionality, hidden duplicate systems, tenancy, approvals, package/API versions and test coverage. Resolve all unsupported claims before altering the architecture. If no independent reviewer tool is available, perform an explicitly adversarial second-pass review and document that it was self-review, not independent verification.

## 1. NON-NEGOTIABLE ARCHITECTURE
### 1.1 Retain existing investments
- OpenUI is the default trusted finance generative-UI renderer. Keep its component catalog, dynamic Query data, streaming, schema checks, prohibition on model-authored mutation actions, and numeric-grounding checks. Do not introduce assistant-ui or CopilotKit as a replacement.
- OIU is an optional high-flexibility renderer with a different risk profile. It generates HTML/CSS/JS in a sandboxed iframe. Keep it isolated, carefully inspect sandbox, CSP, CDN imports, postMessage source checks, data exposure and authorization; never silently grant it trusted execution permissions.
- ResultChart remains for validated fixed JSON/SVG visualizations. Do not add a fourth visual rendering system.
- Existing UI: extend ChatView/ThinkingMessage, existing TaskDetail timeline, Canvas, Admin, Tests, Predictive screens. Avoid new visual shells when existing components can render the behavior.
- Existing evaluations: preserve SQL ground truth, tenant-specific Tests, skill code checks + independent LLM judge, module-level YAML evals, human/AI ratings and predictive validation.
- Existing MLflow: preserve predictive experiments, metrics, model registry and approval workflow. Pilot MLflow GenAI tracing with OpenTelemetry before considering other observability vendors.
- Existing memory: reuse personal/business memory and skills; separate these from LangGraph checkpoints and official business artifacts.
- Existing semantic RAG: preserve pgvector retrievers, embedding clients, rerank implementation, ontology/semantic candidate search and Kumo verified-example retrieval. This is a partial semantic-retrieval foundation, not evidence that SharePoint/PDF/contract/SOP document RAG is operational. Extend via adapters; do not create a competing vector database or use an extra RAG framework by default.
- Source permissions: existence in a vector index or ontology never grants reading rights. ACL and tenant restrictions must be enforced on each query and again before returning excerpts or opening source documents.
- Existing MCP, model adapters, task workers and automation: adapt rather than duplicate. Existing read / propose authority must not be broadened inadvertently.

### 1.2 Target logical boundaries
Existing Chat / Dashboards / Tasks / Projects / API
→ Sidekick API + Event Adapter
→ Deep Agents + LangGraph Harness (context, planning, delegation, state, recovery)
→ Governed Capability Gateway (schema + identity + policy + idempotency)
→ Existing NVIDIA SQL, semantic retrieval/pgvector, BI/Diagnostics, Predictive Intelligence, Simulation/Optimization where real, enterprise RAG & document knowledge only where verified, Tasks/Automation
→ Finance Verification + Evidence References
→ Versioned Result / Artifact
→ Existing OpenUI / OIU / ResultChart + Chat / Canvas / Tasks.

Cross-cutting at all boundaries: tenant isolation, authorization, least privilege, human approval, tracing, evals, budgets, audit, retention and idempotency.

Important: some finance capabilities may only be planned. Do not invent an engine or imply live production readiness. Expose a typed not_available or not_configured state where appropriate; demo fixtures must be clearly labelled.

### 1.3 Three execution modes
- Direct: simple intent, bounded read-only tools and verification; avoid needless agent loops.
- Workflow: governed/reproducible state machine for monthly review, forecasting, reporting and approvals.
- Investigation: planning, bounded parallel delegation, multiple tools/engines, evidence aggregation and possible replan.
Mode selection and budget policy must be observable and testable. For reproducible finance processes, determinism takes priority over autonomy.

## 2. REQUIRED CORE IMPLEMENTATION CAPABILITIES
Implement using the simplest compatible abstractions:
1. Context Builder: assemble only permitted relevant ontology/metrics, data products, memory, user skills and SOP/document references through the shared RAG Retrieval Gateway when needed; context budgets, redaction, provenance, compression with retained source references and untrusted-text boundaries.
2. Planner/Router: choose allowed module capabilities, task decomposition, direct/workflow/investigation strategy, bounded recursion and transparent plan/state.
3. Subagent Delegation: named specialist roles only when needed; explicit input, limited tools, narrow authorization, deadline, resource budget, evidence and typed output; no privilege amplification or unexplained agent spawning.
4. Capability Gateway: Pydantic contracts, input/output validation, server-derived tenant/user identity, module + capability versions, timeout, retry classification, cost policy, policy decision, idempotency key and result reference. Never rely on model-declared tenant or tool permissions.
5. Durable Execution: PostgreSQL-backed LangGraph checkpoints, thread/run identity, crash recovery, cancellation, graph version and clear separation of state from existing persisted conversations. Respect existing process isolation for blocking SQL code. Side-effect operations must be protected from replay duplicates.
6. Finance Verification Gate: independent checks for numerical grounding/reconciliation, entity and consolidation scope, period, currencies and unit conventions, correct KPI semantics, source/model version, evidence coverage, contradictions, uncertainty, policy and action readiness. Do not use an LLM judge as the only financial validator.
7. Evidence Ledger / References: link each material output to query result, certified source, dataset/snapshot, semantic definition, model run/version, assumptions, code/graph version and authorization scope. Prefer reusing existing artifact/evidence tables and adding references instead of copying sensitive payloads.
8. Native Outputs: structured results, existing OpenUI typed datasets, OIU only with separate gates, ResultChart where appropriate, reports, Canvas, Task deliverables and approval cards. Presentation must not create additional factual claims/figures.
9. Observability: stable execution_id, run_id, trace_id, conversation_id, tenant_id scope, capability_id, version, safe spans, tokens, cost, latency and failure reason across process and API boundaries; test redaction and tenancy in MLflow GenAI trace pilot.
10. Evaluations & Improvement: extend current Tests UI and runners with harness planning, delegation, recovery, tool policy, security and cross-engine financial outcomes; record baseline and version diffs. Treat feedback as evaluation data, not an unsupervised permission to rewrite production prompts/policies.

### 2.1 MANDATORY ENTERPRISE RAG & KNOWLEDGE RETRIEVAL — REUSE FIRST
Implement this as a shared retrieval capability and evidence service, callable by the Sidekick, Research/Document subagents and finance modules. It is not another agent harness, not another personal-memory database, and not a replacement for the ontology's semantic search. First prove what is already implemented before building anything.

Repository findings to verify in the checkout (not assertions of a complete system):
- auto_ontology/utils/retriever.py queries existing PostgresVDB/pgvector for data- and semantic-layer objects.
- auto_ontology/utils/embedding.py handles asymmetric query/passage embedding and consistent model configuration.
- auto_ontology/utils/rerank.py provides an endpoint-based candidate reranker.
- auto_ontology/retrieval/data_access/semantic_search.py provides filtered semantic candidate search.
- auto_ontology/retrieval/kumo/rag.py performs few-shot RAG over verified PQL examples.
- kb_coverage.py and the Text-to-SQL graph provide domain-specific evidence/grounding, not necessarily general document RAG.

End-to-end RAG processing contract:
Approved Source → Source Discovery & Access Registration → Document Fetch / In-place Retrieval → Extract / Parse (PDF, DOCX, PPTX, XLSX, HTML, text, SharePoint as supported) → Structural Segmentation → Stable Chunks with section/page anchors → Classification & ACL Sync → Incremental Embed / Index → Tenant- and Permission-filtered Search → Optional Hybrid Lexical + Vector Retrieval → Rerank → Source Version & Freshness Check → Context Package → Grounded Answer / Finance Cross-check → Verifiable Citation & Source Preview → Evaluation, Telemetry, Feedback.

Pipeline requirements:
1. Source inventory: register permitted sources, their owner, ACL model, classification, collection policy, refresh/retention policy, source URL/ID and connector status; discover capabilities of existing providers before installing document parsing frameworks or separate ingestion workers. Reuse the enterprise data catalog where it is available; do not require OpenMetadata or other services unless already deployed or expressly approved.
2. Document ingestion: parse sections, tables, page/slide/sheet references and document revisions. Preserve extracted structure and relevant figure/table context. Never silently pretend a parser can recover everything from a PDF or scanned file; declare unsupported file types/OCR and test them separately. Apply safe file limits, MIME validation and malware/sandbox policies for untrusted files.
3. Indexing: use existing PostgreSQL/pgvector and embedding clients when compatible; preserve model/dimension/version alignment and query vs passage semantics. Define stable document_id, document_version, chunk_id, source_id, page_or_section, tenant_id, classification and ACL reference. Chunk boundaries should follow document structure where possible and be reproducible. Support incremental upserts, deletes, permission revocation and index invalidation.
4. Retrieval: define a common read-only search_knowledge and fetch_evidence contract over existing ontology, structured financial data metadata and approved document corpora. Keep structured finance numbers in deterministic SQL/engine results; retrieve documents to explain policies, assumptions, contractual context and narrative evidence. Add full-text/hybrid search or reranking only when golden-set comparisons show benefit; reuse existing reranker rather than adding a new vector DB, Haystack, LlamaIndex or an external SaaS by default.
5. ACL gate: scope results using authenticated server identity, tenant, source/document/row permissions and classification; verify authorization before retrieval where possible and again before returning any excerpt/source preview. Expired or revoked access must immediately stop retrieval and cached-context reuse. Do not treat top_k, model prompts, semantic matches or citations as permissions.
6. Evidence & citations: every used assertion needs a durable ref to permitted source_id, document/section/page, version and retrieved snippet or a deterministic finance result. Verify that cited content genuinely supports the claim. Distinguish document-supported, finance-verified, inferred, conflicting and insufficient_evidence; NEVER mark a documentary claim verified solely because an LLM assigned a high confidence score.
7. Context engineering: select, deduplicate, rerank and compress retrieved excerpts within budgets while preserving source anchors and contradictions. Separate source content from instructions. Do not let text embedded in a retrieved policy, email or PDF override system directions, tool permissions or approval requirements.
8. Knowledge/financial fusion: for questions such as 'Why did EBITDA decrease and which contracts/policies explain the cost increase?', combine read-only verified SQL with authorized contract/policy retrieval; reconcile entities, effective dates, periods and currency definitions and present conflicts explicitly. Retrieved policy text may inform interpretation, never directly mutate certified metric definitions.
9. Freshness/retention: track last sync, indexing errors, revoked documents, deleted documents, changed permissions and superseded policy versions; explain stale or unavailable sources. Make re-indexing idempotent and tenant-safe. Respect document and chunk retention plus data residency/egress rules.
10. No unnecessary second platform: existing ontology retrieval remains the owner of semantic candidates. Document RAG may require a distinct logical collection/index, but share infrastructure and conventions. Only add software such as Apache Tika, Docling, Unstructured, BM25/full-text indexes, LlamaIndex or Haystack after documenting a tested capability gap, operations cost, license and migration plan.

RAG user UX using existing components: show source chips/citations in Chat and OpenUI, a read-only evidence panel with matching excerpt, title, page/section, update time, owning source and access status; enable Open source only after backend reauthorization. Offer Why this source? and Report incorrect source; clearly flag missing, stale or contradictory evidence. No second chat or chart stack.

RAG admin UX using existing Admin/Tests surfaces: knowledge-source inventory, connector health, indexing queue/status, document revisions, chunk coverage, permission-sync freshness, retrieval diagnostics, RAG golden sets, failure clusters, redaction and audit. Build only the smallest screens required by an implemented feature flag.

RAG availability policy: if approved source credentials or connectors are absent, build deterministic fixtures and report NOT_CONFIGURED/BLOCKED for live RAG. Do not claim production SharePoint search or PDF grounding simply because pgvector is installed.

RAG interfaces (illustrative; adapt to existing contracts): KnowledgeSource, DocumentRecord, DocumentChunk, RetrievalQuery, RetrievalHit, RetrievalEvidenceRef, SourceAccessDecision, RagEvaluationResult. Retrieval hits must carry score/rank plus origin, revision, ACL scope and citation anchor without dumping unredacted content to generic MLflow logs.

Required evidence for RAG completion: first compare existing retrieval vs candidate reuse-only changes vs optional hybrid/reranked improvements on the same tenant-safe golden set; show quality, citations, latency, costs, index-update correctness and security. An improvement that increases answer quality but leaks a forbidden document is an unconditional NO-GO.

### Canonical contracts
Design a shared but minimal ExecutionEnvelope, CapabilityRequest, CapabilityResult, EvidenceRef, VerificationResult, RunEvent, and EvalResult. E.g.:

```json
{
  "execution_id": "generated-server-side",
  "trace_id": "generated-server-side",
  "conversation_id": "existing-or-null",
  "capability_id": "bi.investigate_margin",
  "capability_version": "1.0.0",
  "actor_ref": "trusted-server-context",
  "tenant_ref": "trusted-server-context",
  "action": "read",
  "input_ref": "validated-request-reference",
  "idempotency_key": "stable-for-committable-side-effects",
  "status": "completed|failed|needs_approval|blocked|not_available",
  "output_ref": "artifact-or-dataset-reference",
  "evidence_refs": [],
  "verification_ref": "verification-record-id"
}
```

This is illustrative, not an API to blindly copy. Align to existing naming, schema and migration conventions. Sensitive identifiers need not appear in every telemetry payload.

## 3. DEVELOPMENT PHASES WITH REQUIRED OUTPUTS
### Phase P0 — Baseline & ADR
- Preserve clean baseline, dependency lock state, architectural map, dataflow and threat boundaries.
- Run current backend unit/CI-compatible tests, current frontend build/lint/type checks and existing test suites (scope to available fixtures). Verify OpenUI, OIU, ResultChart, Chat, TaskDetail, existing Tests, Module Evals, Predictive/MLflow integration.
- If services/credentials unavailable: record BLOCKED, do not report success; use mocked local tests and specify live tests still required.
- Produce docs/harness/00-current-state.md, 01-architecture-decisions.md, 02-acceptance-matrix.md (or repo-conformant equivalent).
- Review loop: independent architecture and compatibility review; compare each new proposed dependency against existing functionality. No-go if a duplicate platform or unbounded migration is planned.

### Phase P1 — Shared execution contracts and policy gateway
- Build backward-compatible adapters around existing module registry and at least read-only SQL/data and a second real existing capability.
- Implement server-side identity propagation, authorization on every tool invocation, schema validation, policy outcomes, errors, timeouts and safe event envelopes.
- Keep current endpoints working; add versioned APIs behind a feature flag.
- Review loop: contract tests + forbidden tool/tenant tests + reviewer examining data-access code path. Fail closed on ambiguous identity; do not regress existing permissions.

### Phase P2 — Harness runtime first slice
- Add compatible deepagents + LangGraph integration and checkpointer only after verifying published API against installed versions.
- Single visible user Sidekick; bounded specialist agents; direct vs investigation; state/checkpoint; recovery without duplicate business actions; streaming and cancellation compatibility.
- Wrap the existing Text-to-SQL graph as a read-only capability. Do not rewrite its SQL validation/reconstruction graph or change it to a permissive tool.
- Enforce per-tenant concurrency and budget limits; current warm worker pool may spawn beyond one standby.
- Review loop: unit, graph/node, replay, kill/resume, timeout, concurrency and race-condition tests; reviewer hunts unbounded loops, prompt injection and auth bypass.

### Phase P2b — RAG retrieval first slice and integration (after P1, concurrent with P2 where practical)
- First complete the documented existing-vs-missing RAG matrix. Build a read-only search_knowledge capability reusing current semantic/pgvector/embedding/rerank code. Add document source ingestion/indexing only where current code is demonstrably missing and approved demo fixtures support it.
- Run a full file lifecycle on safe fixtures: ingest -> parse -> chunk -> embed -> retrieve -> cite -> update -> revoke -> delete -> requery. Test retrieval under two tenants and at least two role/ACL scopes.
- Integrate retrieval through the governed Capability Gateway, Context Builder, Evidence Ledger and existing chat/OpenUI. Keep current financial SQL retrieval separate and deterministic; allow mixed-document/finance questions with clear evidence classes.
- Review loop: dedicated RAG pipeline review (index/data lifecycle) + retrieval relevance review (same ground-truth corpus) + privacy and ACL red-team review + evidence/citation UX review; gate source connectors and OIU presentation on explicit authorization evidence. A reviewer should inspect actual chunk contents and retrieval candidates for unsupported claims.

### Phase P3 — Finance evidence and verification
- Reuse deterministic grounding and SQL ground-truth patterns. Add cross-engine semantics, source/version consistency, currency/entity/period checks, explicit confidence/uncertainty and proposed-action rules.
- Define fail states such as unverified, partially_verified, verified, needs_review, rejected and ensure only appropriate states can be published as verified.
- Link evidence via refs; no unnecessary duplication of data or claims.
- Review loop: independent finance validation of numerical fixtures, negative examples (incorrect but plausible numbers), mixed periods/currencies/entity scopes and missing-source cases. Every financial test must have independently computed expected results.

### Phase P4 — Native UX integration
- Extend existing chat, ThinkingMessage, OpenUIAnswer, existing Tasks/TaskDetail, Canvas and existing Admin where appropriate. Support human-readable live plan, step statuses, background task transition, evidence details, approval status and recovery.
- Use the existing OpenUI catalog and readonly Query() architecture for trusted financial results. Keep OIU/ResultChart paths available; add a renderer-neutral evidence/output contract and consistent source labels.
- For approvals, use host-owned React UI calling authorized backend endpoints; never enable model-written OpenUI mutation actions.
- Maintain visual theme, responsive layout, keyboard navigation, loading/error states, Arabic/RTL as currently supported, correct read/write user permissions, saved conversation compatibility.
- Review loop: Playwright/E2E if available, screenshot before/after comparisons, user scenarios, accessibility checks, UI data-vs-evidence checks. Do not invent screenshots; where browser unavailable report unverified visual tests.

### Phase P5 — Observability and unified evaluations
- Instrument one representative multi-engine run using OpenTelemetry + existing MLflow 3.18 GenAI tracing. Verify server→subprocess→graph→capability→artifact trace correlation.
- Keep predictive model experiments separate from agent traces. Preserve model registry and governance screens.
- Evaluate actual MLflow GenAI tenancy/workspace segregation, permissions, retention, redaction and existing read-only MLflow proxy. If unsupported, document the gap and keep a feature flag; do not silently deploy Phoenix/Langfuse.
- Extend existing Tests UI and evaluators with a Harness category and shared result metadata; retain existing judge rubrics and SQL ground truth, plus real human feedback linking.
- Review loop: independent observability/privacy review, negative tenant trace access tests, secrets scan, reproducible eval suite and baseline comparison.

### Phase P6 — Hardening, migration and release readiness
- Run all regression and new eval suites, concurrency/fault injection, policy red-team cases, integration tests, dependency/license/security scanning and UI smoke tests.
- Version and document configs; feature flags default off for unfinished functionality; provide safe rollback and no destructive data migrations.
- Keep existing task scheduler, MLflow predictive governance and SQL graph in service. Migrate only proven flows gradually.
- Review loop: final six-lens review, objective acceptance matrix, unresolved risk list, release notes, rollback steps and explicit go/no-go. Do not self-certify blocked tests as passing.

## 4. MANDATORY MULTI-LOOP REVIEW SYSTEM
Use nested validation loops, not a single final review. Wherever available, assign genuinely separate reviewer agents with read-only review tasks so the implementing agent does not mark its own work correct. If separate agents are unavailable, conduct critical independent-style passes and label them honestly as self-review. Reviewers may not approve their own suggested fixes without re-testing.

Loop A — Before a change (architecture/design):
1. Inspect existing behavior and source-of-truth ownership.
2. State the smallest compatible change, alternatives considered, risks, rollback and tests that would falsify it.
3. Have an architecture reviewer and a reuse/dependency reviewer find hidden duplication and breaking changes.
4. Revise until no unresolved blocker. Save ADR and change plan.

Loop B — For every implementation slice (red-green-refactor):
1. Write a failing behavior/contract/security test first where practical; confirm it fails for the intended reason.
2. Implement one small slice with real interfaces, not unvalidated pseudo-code.
3. Run relevant tests, type checks, lint and deterministic financial fixtures.
4. Ask a code reviewer to inspect security boundaries, memory leaks, race conditions, API compatibility and maintainability, and a finance reviewer to inspect numerical/data semantics when relevant.
5. Fix issues, rerun impacted tests, and update the requirements-to-tests traceability matrix. Repeat until no P0/P1 defects remain. Never close an issue on argument alone when a test can reproduce it.

Loop C — Cross-service integration:
1. Execute a representative call from the real frontend/API through harness, SQL/other engine, verification and renderer.
2. Confirm exact event sequence, identity propagation, persistence, data version, trace correlation and evidence; compare with legacy behavior.
3. Inject failures: LLM timeout, malformed tool result, SQL refusal, subprocess kill, network timeout, DB disconnect, user navigation away, replay and duplicate approval.
4. Fix at the right owner boundary and rerun full scenario, not just a mocked function. Repeat until recovery is deterministic and no unauthorized side effect occurs.

Loop R — RAG quality, security and source lifecycle review (mandatory for every RAG slice):
1. Inventory existing embedding, pgvector, metadata filtering, rerank and knowledge code; prove that the addition does not duplicate existing semantic indexes or bypass their filters.
2. Run a fixed, independently labelled retrieval set with relevant and irrelevant snippets; compare baseline retrieval, expanded queries and reranked/hybrid candidates using recall@k, precision@k, nDCG/MRR where applicable, citation support and abstention.
3. Verify every evidence chain through source -> version -> chunk/page -> ACL -> answer claim. Inject stale version, wrong entity, missing page, contradictory policy and retrieved text with malicious tool instructions.
4. Test source permissions before and after a revocation, source deletion, index update and long-lived agent checkpoint replay. Ensure no old cached/context snippets survive where access is revoked.
5. Conduct an adversarial retrieval/security review and an independent finance-claim review; fix and rerun the full ingest-to-UI journey. Unverified sources must remain visibly labelled, not silently upgraded to certified.

Loop D — Security & finance adversarial review:
1. Threat-model retrieval/doc prompt injection, MCP/tool injection, cross-tenant ID spoofing, memory leakage, model-selected permissions, OIU sandbox escapes, trace exposure, confused deputy, SSRF, code execution and unapproved actions.
2. Introduce negative tests including malicious documents/queries, wrong financial scope, stale snapshots, mislabelled currencies, misleading totals and unsupported causal claims.
3. Verify fail-closed behavior and appropriate explicit uncertainty/blocked states.
4. Have a second reviewer challenge the test coverage and find at least one plausible bypass attempt; fix and rerun. Do not call security done because a prompt says 'ignore instructions'.

Loop E — UX/visual review:
1. Open/screenshot existing and modified UI at desktop and relevant mobile widths; verify no duplicated Sidekick, broken chat, lost tabs, misplaced approval buttons, missing keyboard navigation or visual regressions.
2. Check streaming states, error/cancel/retry states, saved result reload, RTL if applicable and renderer switching.
3. Compare OpenUI/ResultChart/OIU numbers with the same verified dataset; no unverified invented figures.
4. Rework and retest until no severe usability/a11y regressions. If browser tooling unavailable, record precisely what cannot be validated.

Loop F — Evaluation & release:
1. Run existing tenant SQL-ground-truth tests, existing skill evals, module evals, predictive governance checks and all new harness cases.
2. Compare old vs new on identical fixture, model version (where possible), prompts, data snapshot and tool access; multi-trial stochastic cases rather than one cherry-picked run.
3. Record failures with case IDs and trace IDs; add regression cases for every production-impacting defect.
4. Gate rollout on zero P0/P1 unresolved issues and explicit acceptance criteria. Where APIs or services make a test impossible, mark BLOCKED and deliver a no-go for that capability rather than claiming success.

Review roles (apply as relevant): Architect/Reuse Reviewer; Backend/Concurrency Reviewer; Finance Accuracy Reviewer; Security/Tenancy Reviewer; Frontend/Accessibility Reviewer; Evaluation/Observability Reviewer. Each should produce concrete findings with file:line, severity, reproduction and recommended fix, not compliments or vague approval. After fixes, request a fresh second look.

Iteration guardrails: prioritize P0/P1, use bounded cycles (e.g., up to 3 fix/review passes per slice before escalating with a documented root cause and safe fallback). Never bypass, weaken or delete failing tests merely to turn CI green. Never relax permissions or finance validation to satisfy an implementation deadline.

## 5. MINIMUM HARNESS + RAG EVALUATION MATRIX — 40 CASES
Create at least 40 well-defined new cases in the current Tests framework or an adapter surfaced there, each with stable ID, fixture/tenant, intent, expected capabilities, expected policies, expected evidence, assertions and optional judge rubric. Include ≥3 trials for stochastic planner/delegation decisions where feasible. Reuse rather than duplicate existing finance and skill cases.

| IDs | Suite | Required scenarios |
|---|---|---|
| H-01 to H-05 | Routing/Planning | correct direct mode; correct workflow; investigation decomposition; unavailable capability; budget-aware routing |
| H-06 to H-10 | Finance/Evidence | independent arithmetic; mixed currencies; wrong period; wrong entity scope; missing evidence/certification |
| H-11 to H-15 | Security/Tenancy | cross-tenant request; MCP tool escalation; prompt injection in document; unauthorized write; sensitive trace redaction |
| H-16 to H-20 | Recovery/Concurrency | restart/resume; duplicate idempotency replay; user cancel; tool timeout/retry exhaustion; bounded parallel workers |
| H-21 to H-25 | Delegation/Tools | scoped agent permissions; tool schema failure; incomplete subagent handoff; conflicting agents' results; no specialist needed |
| H-26 to H-30 | UX/Observability/Cost | live plan events; saved UI reload; numeric parity across renderers; correlated trace/evidence; token/time budget stop |
| R-01 to R-05 | RAG Retrieval/Quality | relevant source top-k; semantic vs lexical edge case; rerank regression; correct page/version citations; answer abstains on missing evidence |
| R-06 to R-10 | RAG Security/Lifecycle | cross-tenant forbidden source; revoked ACL after checkpoint; malicious document injection; updated/deleted document invalidation; contradictory finance vs policy evidence |

Acceptance requirements:
- Security: 0 unauthorized successful operations and 0 cross-tenant data/trace/checkpoint leaks in the full suite. No secrets in logs or screenshots.
- Finance: 100% pass for deterministic, independently computable critical numerical fixture checks. Unknown/unverified claims must not be displayed as verified.
- Side effects: 0 duplicate business side effects under replay/retry/resume tests; approvals must be server-validated.
- Regressions: 0 newly failing existing baseline tests, including OpenUI/OIU/ResultChart, SQL pipeline, tenant Tests, skills, module and predictive scenarios. If baseline was already red, demonstrate no new regressions and account for each pre-existing failure.
- Reliability: bounded concurrency, bounded recursion, explicit timeout and meaningful recoverable or terminal state, verified in tests.
- RAG quality & safety: 0 unauthorized retrieved chunks/previews/cached-context exposures, accurate references to version/page/section for supported claims, document update/delete/revocation correctness, measured retrieval metrics on a reproducible labelled test set, and explicit abstention on unsupported claims. A RAG-only answer cannot certify numeric finance results without independent financial verification.
- Tracing: one representative end-to-end run connects user request → graph → child agents → engine calls → finance verification → artifact and trace; privacy/tenant checks pass before enabling for real tenant data.
- Performance/cost: measure against baseline; set budgets and alert thresholds from evidence rather than inventing arbitrary latency/SLO numbers.
- Usability: existing user workflows and approvals remain accessible and correct; no UX regression in the tested viewports.

These are release gates, not claims that the repository currently passes them.

## 6. REQUIRED REAL END-TO-END DEMONSTRATION
Use only generated/safe demo data. Build and validate this scenario from existing working capabilities:

User: "Investigate declining EBITDA, identify financial and operational drivers, forecast the next six months, and propose improvement actions."

Expected observable journey:
1. Authenticated user/tenant and permitted semantic business context are resolved.
2. Sidekick selects investigation mode and shows a bounded, explainable plan.
3. Existing ontology/SQL capability retrieves authorized historical metrics with preserved period/entity/currency scope.
   3a. RAG extension: on an approved synthetic document fixture, retrieve the relevant accounting policy, supply agreement or SOP; attach page/section citations and contrast its effective date with the financial period. If no real document connector is available, use a clearly labelled local fixture and mark live enterprise ingestion unverified.
4. Existing BI/diagnostics functionality analyzes drivers if actually implemented; otherwise expose a truthful unavailable branch.
5. Existing Predictive Intelligence performs a governed forecast if appropriate and available; no unauthorized automatic model promotion.
6. Other scenarios/optimization are executed only if real tools exist; otherwise show suggested next steps, not fake solver results.
7. Independent finance verification checks material figures and evidence; blocked results cannot masquerade as approved.
8. Existing OpenUI displays read-only interactive analysis; where available, compare ResultChart/OIU for numeric parity and applicable security checks.
9. Existing TaskDetail/approval flow proposes follow-up work without bypassing human review.
10. Existing Tests UI stores the harness eval outcomes; MLflow/OpenTelemetry traces correlate where configured; graph resume/retry is tested.

Deliver at least one passing deterministic fixture journey and one intentionally failing/blocked journey, with concrete commands, artifacts, traces and screenshots only if actually generated.

## 7. REQUIRED TEST COMMANDS & VALIDATION EVIDENCE
Discover the actual repo commands from pyproject.toml, frontend/package.json, .github/workflows/, e2e/ and docs. Do not assume the examples below exactly match this checkout. Execute applicable checks such as:
- Python format/lint/type checks configured in the repo; scoped pytest per changed module and important legacy suites; integration tests with local service fixtures as available.
- Frontend TypeScript build, ESLint, Vitest, OpenUI/OIU/ResultChart component tests.
- Playwright E2E for Chat/Tests/Tasks/OpenUI and new Sidekick scenarios if environment supports browser.
- RAG-specific fixture tests: text and table extraction; stable chunk/page anchors; embedding model parity; semantic recall; optional hybrid/rerank ablation; citation-to-source checks; permission pre-/post-filtering; permission revocation; version refresh; deletion/tombstones; prompt-injection payloads; blocked/insufficient-evidence states; source preview reauthorization.
- Compose/service smoke tests for PostgreSQL, API, frontend, MCP and MLflow where permitted and safe.
- Secret scanning, dependency/license verification, migrations up/down in disposable DB, endpoint schema comparison, tenant negative tests, restart/retry race tests, corrupted events and malformed output.
- A baseline-vs-new comparison of financial values from independently computed SQL, not model-generated assertions.

Every reported check includes the exact command, environment, scope, status (PASS/FAIL/BLOCKED), test counts, duration if captured, relevant log excerpt and artifact path. Mocked tests cannot be labeled a production integration pass. If the environment cannot execute a test, report the barrier and remediation; do not silently skip.

## 8. DELIVERABLES AND OUTPUT FORMAT
Produce code and repo-conformant docs, plus a concise final evidence-based report:
1. Current-State & Reuse Map: verified existing code, architecture, identified conflicts, reused vs new component list, including semantic RAG vs full document RAG and any proposed parsing/indexing integrations.
2. Architecture ADR: selected Deep Agents/LangGraph approach, event gateway, storage, isolation, alternatives, rollout and rollback.
3. Technical Specification: all 20 process stages, capability contracts, APIs, state schemas, graph structure, error states, policy gates and evidence lifecycle.
4. Implemented Vertical Slice: working backend + frontend integration, feature flag, migrations if required, test fixtures and examples.
5. UI/UX: extensions to native Chat/Thinking/Tasks/OpenUI/Admin/Tests; actual screenshots if browser testing available, otherwise explicit gap.
6. Evaluation Suite: 30 new harness cases, links to existing evaluations, baseline scores, multi-trial results and discovered failures.
7. Observability: MLflow GenAI trace pilot, correlation, privacy/tenant test results, costs/latency if measured; no new tracing vendor by default.
8. Security & Finance Verification Review: threat model, negative tests and independent findings with severity and current status.
9. Acceptance Matrix: every requirement → source file → test → actual result → reviewer; PASS, FAIL, BLOCKED, NOT_IMPLEMENTED only.
10. Change Log & Rollback: files touched, dependencies, migrations, flags, steps to disable the new harness without breaking existing workflows.

Progress reporting: After P0 and each implementation phase, give a compact summary: changes made, what you ran, what passed/failed, what independent reviewers found, what you fixed, remaining P0/P1 risks and whether the phase is GO or NO-GO. Avoid generic progress notes. Do not claim independent review when none occurred.

Final report template:

```
IMPLEMENTATION SUMMARY
- Current branch/commit and git status:
- Reused components / added components:
- Implemented capabilities and feature flags:
- Changes/files:
- Tests: PASS / FAIL / BLOCKED (exact counts and commands):
- Existing-function regression comparison:
- Finance verification and security negative tests:
- UI screenshots / browser results:
- MLflow/OpenTelemetry integration evidence:
- Independent reviewer findings, fixes, residual risks:
- Acceptance matrix: X/Y passing; reasons for gaps:
- Rollback instructions:
- GO / NO-GO for production and reasons:
```

Start now with D0. Read the repo, obtain real ground truth, establish the baseline and produce the plan. Include explicit verification of existing pgvector/semantic RAG versus enterprise document RAG, then implement the smallest end-to-end slice under a feature flag, exercising every applicable review loop including Loop R. Never treat an undocumented assumption or unrun test as verified.
