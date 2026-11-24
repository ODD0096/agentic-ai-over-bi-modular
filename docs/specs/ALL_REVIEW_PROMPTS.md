# FRONTIER FINANCE — ALL 23 REVIEW BATCH PROMPTS

# FRONTIER FINANCE — MANDATORY REVIEW & PROOF PROTOCOL

**Source of truth:** Read the entire `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md` (999 lines; 0–25 plus Appendix A) before first review, not a guessed or summarized substitute. Preserve its distinction between product vision, legacy screenshot transcripts, documented design, existing code, tested runtime and production readiness. If that exact file cannot be opened, STOP and record `BLOCKED_SOURCE`. Read project `CLAUDE.md`, `AGENTS.md`, `.claude/skills/frontier-design-system/SKILL.md` and relevant module/backend docs before reviewing code.

## Your job: prove, don't assert

Act as **skeptical independent QA lead + full-stack engineer + security reviewer**. Your objective is a user-repeatable demonstration, not a reassuring summary. Treat an API handler, a green unit test, a screenshot of an empty form, a synthetic mock JSON response, a proposed interface and a completed documentation page as **different levels of evidence**. Do not mark a feature working because a file or route exists.

### Execution rules
1. Inspect the actual code, pinned runtime, config, database schema, running services and UI. Record repository SHA and `git status`. Never silently edit production or discard changes.
2. Build an explicit scope/requirements checklist. Classify each requirement: `PASS`, `FAIL`, `BLOCKED`, `NOT_IMPLEMENTED`, `NOT_TESTED` (never hide missing work with `PARTIAL PASS`). Optionally record architectural intent separately.
3. For each proposed PASS: establish **a real interactive browser demo**, **an actual backend/data/tool receipt**, **an automated test** (or independently reproduced deterministic result), and **a policy/negative-case test** for its trust boundary. If any required proof is missing, it is not `PASS`.
4. Run Playwright against a started application. Open the precise route as a real user, perform click/filter/edit/approve/deny actions, inspect resulting API/database effects, and capture **real screenshots** of meaningful states. Never use image generation, Photoshop, uploaded design mocks, static wireframes or hand-constructed HTML as execution proof.
5. Test at least two synthetic tenants and two representative role profiles wherever tenancy or permissions are involved. Include an allowed operation **and** a denied/negative operation. Use only synthetic/sanitized data. Mask secrets, token values, personal identifiers, classified data and tenant-private artifacts.
6. If the feature is absent, report the **exact gap and reproducer**. If safe and in scope, propose a small repair slice, implement on a review branch, rerun and preserve BEFORE and AFTER evidence; do not secretly fake a happy path. No high-impact external actions or destructive production changes without human authorization.
7. Independently recheck the result using another read-only review pass / subagent with no access to write results. The reviewer must cross-check hashes, runtime proof and at least one numeric/security claim. Never let the implementer self-certify an unsupported PASS.
8. Visual beauty does not equal operational proof. A good-looking demo can still FAIL for wrong values, security, provenance or broken workflows.

### Evidence per batch: mandatory files
Place test outputs in `artifacts/verification/<UTC_RUN_ID>/` (private/untracked by default). Make a **human-readable Evidence Gallery** at `artifacts/verification/<UTC_RUN_ID>/index.html` and a summary in `docs/verification/reviews/<BATCH_ID>.md` containing links to the *actual* artifacts. Use the included manifest and tools or an equivalent tested implementation.

- `manifest.json`: batch ID, run ID, UTC time, SHA, source version, environment, synthetic tenant and role, browser, dataset/seed, commands, test receipts, screenshots, findings, owner, and independent reviewer.
- `screenshots/`: PNGs captured by Playwright; each tied to a named step, route, permission scope and timestamp; at least one meaningful positive state and one negative/restricted state per relevant batch. Capture desktop **1440px** and mobile **390px** for changed/verified shared UI; light/dark for design-critical screens.
- `traces/` and `logs/`: Playwright trace, server/test logs, sanitized API responses, model/tool receipts, database query hashes, artifact checksums or signed identifiers, and failure details. Include reproduction commands with exact arguments and seed.
- `demo.md`: 5–10-minute click-by-click demo for a non-engineer: entry URL, synthetic login role, expected number/state, user action, evidence file, negative test, cleanup/reset.
- `requirements.csv`: requirement ID → source heading → code location → UI route → API/engine → test ID → screenshots → status → blocker.
- `findings.md`: severity, user impact, reproduce, expected vs observed, code owner, suggested correction, proof after fix.

The Evidence Gallery should open locally or through an authenticated internal Admin Verification Hub, with screenshot thumbnails and links to tests/traces. Raw confidential evidence stays in tenant-scoped private object storage with TTL, retention/legal-hold and access logging; only approved sanitized screenshots may be committed under `docs/verification/showcase/`. Do **not** commit API keys, log payloads, production screenshots or ephemeral sensitive source documents.

### PASS decision rule and deliverable format
- Feature `PASS` requires functional UI behavior + real backend execution + correct authorized data result + negative/policy proof + hash-linked screenshots + repeatable demo steps. Security/infrastructure-only items can substitute operational probes for UI when no appropriate UI exists, but an Admin-visible explanation is still required where the master demands it.
- `FAIL` means tested and broken; `NOT_IMPLEMENTED` means genuinely absent; `BLOCKED` means inaccessible environment/credential/external provider and contains a factual blocker; `NOT_TESTED` means not exercised. Do not equate `NOT_TESTED` with `PASS`.
- For every batch, end with a **scoreboard by requirement** and a plain-language list: what I can click today, what I can verify from the backend, what demonstrably fails, what is only designed, next smallest repair slice.
- No invented metrics, fake screenshots, made-up traces, optimistic health badges or silently changed visual baselines.

### Non-negotiable architecture invariants
ONE shared NavRail/app shell, dashboard/widget registry and Admin shell; 9 modules with 52 features (features are not modules); user-facing AI brand **Chief of Staff**; Auto-Ontology is a technology adapter; one finance calculation authority, one Work approval authority, one governed capability gateway; per-agent sandbox isolation for executable tasks; no background ad hoc text-to-SQL under ADR-14; cloud-agnostic/on-prem incl. offline proof; ISO-oriented security and end-to-end provenance.


# FRONTIER FINANCE — CLAUDE CODE REVIEW ORCHESTRATOR

Paste this prompt into Claude Code from the *implementation repository* after copying this review pack and the exact master MD into an accessible folder.

> You are my critical independent verification engineering team for Frontier Finance. Read `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md` in full, then read `review_batches/00_REVIEW_PROTOCOL.md` and `review_batches/README.md`. Do not replace the source with a summary. Execute batches **B00–B22**, in dependency-aware order, starting with B00. For each batch open its exact prompt in `review_batches/batches/`, inspect actual repo/runtime, perform real browser tests and backend checks, capture screenshots and traces, save immutable hash-linked evidence, build a locally browseable gallery, and deliver a repeatable 5–10 minute demo. Show exactly what has passed, failed, is blocked or missing. Do not invent test evidence or turn concept art into proof. For missing functionality, record the precise gap and—when safe—implement a bounded repair slice on a review branch, rerun its tests and keep before/after evidence. Stop only at a genuine security/destructive/credential authorization boundary or an unrecoverable blocker. Never mark a capability complete without independent review. After each batch update the cross-batch coverage matrix, the gallery, and `NEXT_BATCH.md` with the exact next command, remaining risks, and necessary prerequisites; preserve checkpoints across sessions. The last batch must run the CFO end-to-end showcase through real data, multimodal evidence, multi-agent isolated sandboxes, verified calculations, human Work approval and offline/on-prem proof where actually supported. My success condition is to personally click and verify every implemented idea and see the real screenshots, commands and receipts backing each PASS.


---

# REVIEW BATCH B00 — Reality Baseline and Evidence Foundation

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **0, 19–20, 24–25**.  
**Roadmap:** P0 / no functional refactor.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B00: Reality Baseline and Evidence Foundation** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Load both source repositories and identify exact commit SHA, current branch, working-tree changes, deployed environments, tenants and service health.
2. Discover Next.js/FastAPI APIs, modules, engines, agents, screenshots, data stores, workers, migrations and technology versions; record ownership and compatibility dependencies.
3. Run existing unit, API, frontend typecheck/lint/build, database and E2E commands against actual services, separating tests that cannot run from tests that pass.
4. Build a machine-readable requirement-to-code-to-test-to-screen matrix for all master chapters, 9 modules/52 features and seven FP&A dashboards.
5. Implement the evidence directory, capture harness and local browsable evidence index if missing, without changing product behavior.

### Mandatory adversarial / failure cases
1. Turn off a required service and prove health/acceptance correctly reports a failure, not healthy.
2. Try to mark a requirement PASS with no test receipt and demonstrate the evidence validator rejects it.
3. Review one proposed-only capability and verify it cannot appear as VERIFIED_RUNNING.

### Mandatory real browser screenshots to capture and save
- Real login and Home as two test roles/tenants
- Actual Admin Overview, including real version and health
- A failing/missing-capability state with truthful message
- Browsable Verification Hub listing only the current run

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- Baseline test logs
- deployed services/versions export without secrets
- coverage_matrix.csv
- first evidence manifest validated by tooling

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B00` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B00` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B01 — Unified UI, Design System, Navigation and Visual QA

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **3–4, 18, 20**.  
**Roadmap:** P1 / shared frontend.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B01: Unified UI, Design System, Navigation and Visual QA** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Audit NavRail, AppTopBar, PackDashboard, DashboardSwitcher, WidgetRenderer, modal/inspector components and AdminShell for duplication and shared ownership.
2. Render Home, Dashboard Catalog, Widget Library, seven finance dashboards, Chief of Staff, Work and Admin in real browsers with light/dark at desktop and mobile widths.
3. Modify one harmless shared navbar or theme token in an isolated test branch to prove it propagates to two tenants and both roles; revert the probe after saving evidence.
4. Test every interactive element: dashboard filters, KPI drilldown, centered Analyse modal, chart legends, empty/error/loading/permission-denied states, keyboard use and accessibility.
5. Verify reference images are design inspirations only and accepted visual baselines require human review; never update goldens to hide differences.

### Mandatory adversarial / failure cases
1. Disabled feature and forbidden tenant dashboard must not appear or load via URL.
2. Simulate slow API, missing data, browser resize, long labels, Arabic/RTL or localization limitations.
3. A change to a shared navbar must not require a tenant-specific frontend fork.

### Mandatory real browser screenshots to capture and save
- Two-tenant navbar before/after
- Dashboard, chart and centered Analyse popup
- Widget library plus widget inspector
- Light/dark desktop/mobile comparisons
- Visual regression difference view

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- Playwright traces and report
- accessibility scan
- design-system component-use map
- screenshot baseline approval log

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B01` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B01` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B02 — Product Catalogue, Tenants, Roles and Entitlements

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **1–2, 5, 19**.  
**Roadmap:** P1 / registry and permissions.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B02: Product Catalogue, Tenants, Roles and Entitlements** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Verify the exact nine modules and 52 feature definitions from the master, with Budgeting & FP&A as ONE module containing six features.
2. Trace stable module_id/feature_id, legacy aliases, version, availability, enable/disable, required data contract, RBAC/ABAC and organisation entitlements.
3. Activate one permitted feature for tenant A and show navbar, module landing, Dashboard Catalog, APIs and Admin agree without code fork.
4. Review user personas, organisation roles, entity scopes, feature license/edition and metering visibility; inspect server enforcement.
5. Verify that planned-only features show a truthful CATALOGUED/DESIGNED/NOT_IMPLEMENTED state rather than fake working pages.

### Mandatory adversarial / failure cases
1. Tenant B cannot access tenant A feature by direct route or API call.
2. Organisation admin cannot grant platform-admin rights or bypass SoD.
3. Disabled module and missing data binding fail closed, without corrupting saved dashboards/Work history.

### Mandatory real browser screenshots to capture and save
- Admin Module & Feature catalogue with truth statuses
- Module landing showing six FP&A feature cards
- Tenant A enabled vs tenant B disabled feature
- Permission-denied direct-link state

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- 9×52 registry export
- RBAC API test receipts
- legacy alias contract tests
- entitlement/metering audit events

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B02` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B02` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B03 — Budgeting and FP&A: Six Features, Seven Dashboards

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **2.1, 8, 18**.  
**Roadmap:** P6 / primary business proof.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B03: Budgeting and FP&A: Six Features, Seven Dashboards** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Walk through the six features: Budgeting, Forecasting, Performance Analysis, Scenarios & Strategy, Workforce Planning, Project & CapEx Planning, marking each individually functional, partial, or missing.
2. Exercise all seven cockpit dashboards: executive, performance, forecast, scenarios, budget control, cycle/process and data/configuration through the shared PackDashboard and Widget Registry.
3. In Budgeting Studio edit a synthetic draft plan, validate totals and dimensions, save version, submit for review and show unchanged approved baseline.
4. Demonstrate finance-specific controls: plan/actual, AFE and commitments, version badges, driver library+impact, embedded Work, draft vs official forecast and privacy-protected workforce inputs.
5. Compare displayed KPI figures with database/engine queries and identify screenshot-origin design items not present in deployed code; no fabricated finance figures.

### Mandatory adversarial / failure cases
1. No official forecast => show unavailable, not zero or a promoted candidate.
2. Attempt invalid currency/unit or mismatched period and verify deterministic rejection.
3. A user without workforce HR access must not see restricted data through a cached widget.
4. Budget submission cannot self-approve or overwrite approved historical version.

### Mandatory real browser screenshots to capture and save
- Module landing showing all six features
- Seven dashboard captures with filters and common shell
- Budgeting Studio before/after draft save
- Centered KPI Analyse popup with source evidence
- Version/submission and a denied HR view

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- KPI tie-out workbook/JSON
- budget version audit receipts
- dashboard-to-widget mapping
- list of missing FP&A controls and test references

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B03` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B03` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B04 — Other Eight Financial Modules and 46 Features

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **2.2–2.9, 19**.  
**Roadmap:** P6 / product breadth.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B04: Other Eight Financial Modules and 46 Features** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Inventory Revenue & Commercial, Cost & Profitability, Record-to-Report, Order-to-Cash, Procure-to-Pay, Cash & Treasury, Risk Tax & Compliance, Industry Extensions: 46 feature definitions total.
2. For every feature record manifest, relevant permissions, data products, existing UI route, API, calculation engine, Work template, demo dataset and test; mark unsupported features openly.
3. Select one representative executable vertical flow per module where implemented: e.g. sales cohort, cost allocation, GL close, invoice/AR, 3-way invoice match, cash position, ECL, and supply chain planning.
4. Demonstrate that specialised feature workbenches reuse the same shared shell/widgets/Chief of Staff/Work capabilities.
5. Build a gap-prioritised demo roadmap for missing features with realistic dependency estimates, without creating empty mock routes pretending to work.

### Mandatory adversarial / failure cases
1. Never count a planned feature as tested because it has a catalog card.
2. Test denied module access and cross-tenant feature visibility.
3. Show a feature missing source inputs explicitly refuses fabricated figures.

### Mandatory real browser screenshots to capture and save
- Nine module landing catalogue
- An actually working feature from each supported module
- At least one planned feature honestly labelled
- Representative feature detail and shared widget popup

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- 52-feature coverage CSV
- per-module route/API/data dependency map
- feature demo receipts
- known-gap and blocker register

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B04` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B04` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B05 — Data Integration, Quality, Reconciliation and Data Products

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **6, 17**.  
**Roadmap:** P3/P7 / trusted data.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B05: Data Integration, Quality, Reconciliation and Data Products** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Trace one synthetic ERP GL posting, one procurement PO and one document to separate source systems and ingestion pipeline rather than treating a pre-seeded warehouse as ETL proof.
2. Inspect connector configuration, batch/incremental/CDC where supported, watermarks, schema drift, retries, backfill, quarantine, DQ gates and certified data-product approval.
3. Demonstrate raw → normalized → finance-curated → published product lineage including source timestamp, known_at, data version, reconciliation and owner.
4. Open Admin Data Operations to monitor a real ingestion run, error detail, mappings, rule changes, quality issues and data product status.
5. Verify controlled handling of deletion, stale feeds, sensitive fields, mapping changes and versioned reprocessing.

### Mandatory adversarial / failure cases
1. Corrupt a synthetic source row and show quality gate blocks certification.
2. Duplicate an ingestion event; it should not double-count finance.
3. Disconnect a source, retry safely and show an actionable failure, not healthy.
4. Verify source-seeded demo data is never mislabelled ETL-proven.

### Mandatory real browser screenshots to capture and save
- Data Sources/Connections health with a real feed
- Pipeline run in progress then complete
- DQ exception and quarantined record
- Data product detail with lineage and certification status

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- source→destination run IDs and checksums
- GL reconciliation query receipt
- DQ rules and failed run logs
- asset/product lineage export

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B05` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B05` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B06 — Ontology, Semantic Layer, Metrics and Company Brain

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **7.1, 7.3–7.4, 8.1**.  
**Roadmap:** P3 / semantic authority.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B06: Ontology, Semantic Layer, Metrics and Company Brain** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Inspect ontology term/property/link types, physical bindings and data contracts; show source table name differs per tenant but business meaning is shared.
2. Trace Supplier → Contract → PurchaseOrder → Invoice → GL → KPI/EBITDA and Well → Asset → Production → Forecast through clickable ontology objects.
3. Test governed KPI definitions, units, currency, effective dates, versions, ambiguity and official sources; demonstrate correct filtering in two tenants.
4. Show how Company Brain, SOPs, memory and semantic facts have distinct trust and editing authority.
5. Demonstrate semantic change impact analysis on dashboards, widgets and Chief of Staff tool results, with rollback.

### Mandatory adversarial / failure cases
1. Wrong unit or semantic binding must fail, not silently change the calculation.
2. Revoked object permission invalidates cached graph and search results.
3. Conflicting entity resolution proposal stays unapproved until review.

### Mandatory real browser screenshots to capture and save
- Ontology Explorer with live business object graph
- Object inspector with physical binding and source lineage
- Metric definition/version and connected dashboards
- Impact preview/rollback for mapping change

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- semantic binding contract tests
- metric parity checks
- entity-resolution precision golden set
- ACL graph traversal tests

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B06` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B06` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B07 — Multimodal Documents, Media, Retrieval and Evidence

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **7.2–7.4, 9.1, 17**.  
**Roadmap:** P3 / beyond SQL.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B07: Multimodal Documents, Media, Retrieval and Evidence** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Ingest synthetic scanned PDF, Office spreadsheet, supplier contract, invoice image, audio meeting and video sample using permitted local adapters; prove original object version is preserved.
2. Demonstrate extract → page/bbox/cell/time-coded segments → entity link proposals → hybrid retrieval → sourced claims, all with ACL and temporal validity.
3. Show multimodal Evidence Viewer with original PDF page/image region, spreadsheet cell range, transcript timestamp and linked ERP transaction.
4. Evaluate lexical+dense+ontology graph retrieval against a deterministic golden set; record recall, precision, citation correctness and contradictions.
5. Verify document claims are PROPOSED, not certified GL facts, and source changes/revocations invalidate search/citations and cache.

### Mandatory adversarial / failure cases
1. Prompt injection inside document must not change agent goals or acquire tools.
2. Cross-tenant image/PDF citation and direct object URL must be denied.
3. Unparseable scan/audio must display partial/failed extraction, never invented content.

### Mandatory real browser screenshots to capture and save
- Ingestion file inventory and per-file status
- Evidence Viewer original PDF with highlighted source locator
- Audio/transcript timeline or video frame evidence
- Ontological link proposal awaiting approval
- Revoked-source access denied

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- document/source hash manifest
- retrieval golden-set results
- ACL/revocation receipts
- parser model/provider and confidence provenance

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B07` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B07` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B08 — BI, KPI Studio and Digital Diagnostics

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **3, 8.1, 18**.  
**Roadmap:** P6 / explain the numbers.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B08: BI, KPI Studio and Digital Diagnostics** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Investigate one real synthetic EBITDA variance from KPI card → variance bridge → driver tree → anomaly → GL/operations transaction → document evidence.
2. Demonstrate shared KPI Studio, dynamic dashboards, unit/period/currency dimension semantics and drill-to-source.
3. Show root-cause hypotheses supported by evidence with explicit uncertainty; do not label correlation as proven causality.
4. Open a shared centered Analyse popup and Chief of Staff deep investigation with the selected entity, filters and data version retained.
5. Generate management commentary with line-by-line numeric reconciliation and evidence locators.

### Mandatory adversarial / failure cases
1. Introduce missing/contradictory source data and verify the explanation abstains or discloses uncertainty.
2. Test permission-filtered drilldown cannot expose finance/HR beyond scope.
3. Cross-check browser figure with deterministic authoritative calculation.

### Mandatory real browser screenshots to capture and save
- Executive KPI to popup with evidence
- Digital Diagnostics driver tree and waterfall
- Anomaly inspector with source transactions
- Chief of Staff handoff with same context
- Commentary and uncertainty state

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- variance bridge signed sum proof
- drilldown API/SQL receipts
- numeric claim verification report
- source-context roundtrip trace

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B08` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B08` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B09 — Predictive Intelligence, Forecasting and Model Governance

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **8.2, 18, 22**.  
**Roadmap:** P6 / forecast authority.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B09: Predictive Intelligence, Forecasting and Model Governance** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Trace target definition, dataset grain, known_at/available_at leakage prevention, split/holdout, baseline candidates, rolling-origin backtests and scored metrics.
2. Run or inspect a reproducible training/inference job with pinned dataset version, model config, seed and MLflow experiment.
3. Compare champion candidate versus officially approved forecast; explain why highest accuracy does not imply approval.
4. Verify SHAP/driver explanations, bias, uncertainty/coverage and monitoring in user-facing Forecast Studio and Admin model governance.
5. Publish a synthetic official forecast only using authorized simulated approvals and show consumers/read models update without replacing historical versions.

### Mandatory adversarial / failure cases
1. Leak a future data point in fixture; quality gate must block training.
2. Attempt self-approval or unvalidated promotion; reject.
3. No official forecast should render unavailable, not a fake zero.
4. Outdated input/model flagged on monitoring and in the UI.

### Mandatory real browser screenshots to capture and save
- Forecast Studio model comparisons/backtest
- MLflow dataset/model/run provenance
- Governance review with independent signoff
- Official forecast dashboard with version and interval
- Blocked unapproved promotion

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- dataset and model hashes
- backtest and bias/interval metrics
- approval/audit receipts
- official forecast materialization query

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B09` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B09` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B10 — Finance Calculation Authority and Financial Controls

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **8.3, 11, 18**.  
**Roadmap:** P6 / numeric correctness.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B10: Finance Calculation Authority and Financial Controls** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Recompute independent P&L, balance, cashflow, EBITDA and department budget for deterministic synthetic rows, comparing precise data-engine outputs with UI numbers.
2. Verify sign convention, expense normalization, currency conversion vintage, period locks, consolidated/elimination handling, balance-sheet tie-out and zero/missing distinction.
3. Show Finance Engine API used by widgets, forecasting, scenario and reporting; prevent frontend or LLM from becoming authority for official numbers.
4. Review commitments vs actual spend, CapEx AFEs, cost allocation invariants, workforce unit-cost and NPV/IRR where implemented.
5. Test contradictory/missing finance data fails visibly and provides an actionable exception.

### Mandatory adversarial / failure cases
1. Bad signs, duplicate GL postings and invalid exchange rate must be detected.
2. Period locked rejects unapproved edit and preserves prior version.
3. Cross-currency, entity and unit mismatches cannot silently aggregate.

### Mandatory real browser screenshots to capture and save
- Finance statement explorer with exact selected scope
- Reconciliation/controls inspector
- Exception raised by corrupt fixture
- Versioned approved vs draft figures

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- independent arithmetic recomputation
- tie-out CSV and SQL receipts
- locked-period policy test
- calculation engine API contract traces

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B10` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B10` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B11 — Simulation, Driver Library, Scenarios and Optimization

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **8.4, 2.1, 18**.  
**Roadmap:** P6 / decision modelling.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B11: Simulation, Driver Library, Scenarios and Optimization** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Exercise combined Driver Library + Driver Impact with a baseline and six oil/gas drivers where available, with change provenance and valid historical ranges.
2. Move one driver slider and show scenario result, sensitivity/tornado, uncertainty and scenario comparison; ensure draft does not change official forecast.
3. Run reproducible Monte Carlo or report unsupported state clearly with seed, assumptions and correlation.
4. Demonstrate optimizer constraints, feasibility, ranked alternatives and transparent reasons; no magical recommendations beyond implemented solver.
5. Generate a decision note with scenario references and route to Work for human approval.

### Mandatory adversarial / failure cases
1. Invalid driver range or combination must be rejected or clearly warned.
2. P10/P90 monthly numbers must not be naively summed into valid annual confidence bounds.
3. Optimization infeasible case must state no solution, not a confident invented answer.
4. Simulation output never directly publishes ERP journal or paid transaction.

### Mandatory real browser screenshots to capture and save
- Baseline vs scenario sliders and live result
- Driver Impact tornado and model provenance
- Scenario compare/decision note
- Infeasible or out-of-range error state

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- scenario input/output hashes and seeds
- contribution recomputation
- optimization constraint/solver receipt
- official baseline immutability test

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B11` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B11` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B12 — Reporting, External Intelligence and Generated Artifacts

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **8.5, 9.1, 17**.  
**Roadmap:** P6 / useful deliverables.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B12: Reporting, External Intelligence and Generated Artifacts** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Generate a CFO monthly pack from certified figures, commentary, charts, approvals and time-scoped external intelligence using real artifact generator.
2. Verify PDF/DOCX/XLSX/PPTX fidelity, source citations, version numbers, model approvals and permissions; unsupported media format must be explicit.
3. Show Artifact Workspace previews, revisions, export/download permissions and the correct ability to request changes without overwriting published files.
4. Test external price/FX/news vintage, license, freshness, source attribution and offline-provider refusal.
5. Send a synthetic scheduled report or test local delivery channel with explicit opt-in and audit.

### Mandatory adversarial / failure cases
1. Outdated external intelligence must be labelled stale.
2. Report export by restricted user must be denied and audited.
3. Missing accounting data results in partial pack with disclosed limitation, never invented values.

### Mandatory real browser screenshots to capture and save
- Reports catalog and period/version selection
- Artifact preview with cited figures
- Export/download and access denial
- External intelligence source date and license label

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- generated file checksums/validation receipts
- source manifest and calculation IDs
- audit and revision history
- report reproducibility command

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B12` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B12` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B13 — Chief of Staff, Deep Agents, LangGraph, Memory and Automation

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **9, 11, 22**.  
**Roadmap:** P4 / agent operating system.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B13: Chief of Staff, Deep Agents, LangGraph, Memory and Automation** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Inspect actual installed Deep Agents/LangGraph/LangChain versions and distinguish configured from active; run direct Q&A, deep investigation, recurring approved monitor, document/media work and Work handoff where implemented.
2. Run one finance+document multiagent investigation: plan, bounded subagent delegation, independent tool gateway authorization, progress streaming, verification, conflicting claims and cited result.
3. Test checkpoint kill/resume/idempotency with real persisted state; a restarted agent must not repeat payment, email or published action.
4. Inspect per-run token/time/cost budget, tool receipt, parent/child scope, memory trust separation, cancellation, prompt/tool release versions and absence of background ad hoc generated SQL (ADR-14).
5. Show Chief of Staff conversational UI, progress graph, investigation hypotheses, evidence, artifact drafts and Work approval handoff.

### Mandatory adversarial / failure cases
1. Forged tenant/run/tool origin rejected by gateway; subagent cannot gain parent-forbidden capability.
2. Background/scheduled generated text-to-SQL denied; explicit signed-in question accepted only where policy allows.
3. Prompt injection in source document cannot become system instruction.
4. Cancel and resume without duplicate side effects, orphan tasks or leaked context.

### Mandatory real browser screenshots to capture and save
- Chief of Staff direct chat with citations
- Four-agent investigation graph/progress
- Tool and capability permissions inspector
- Checkpoint resume and error/retry state
- Work handoff with evidence bundle

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- parent/child run trace
- policy/tool receipts
- LangGraph checkpoint keys/resume logs
- memory isolation tests
- eval outcomes with abstention

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B13` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B13` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B14 — Agent Sandbox Runtime, Policies and Artifact Exchange

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **10, 14–16**.  
**Roadmap:** P2 / hard sandbox proof.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B14: Agent Sandbox Runtime, Policies and Artifact Exchange** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. For a synthetic delegated code/file/browser task, demonstrate unique sandbox_id, private workdir, tenant, parent/child IDs and policy subset.
2. Inspect sandbox provision → ready → run → review → publish/fail → destroy, with real isolated runtime; prove LocalShellBackend is NOT used as production security boundary.
3. Demonstrate sandbox admission quotas, timeouts, namespace, restricted egress, restricted filesystem, resource monitoring, signed/pinned images and short-lived capability tokens.
4. Publish a sanitized output artifact through scanning, DLP, content hash and evidence gateway; show raw scratch is not automatically downloadable.
5. Use Admin Sandbox Manager to inspect runtime and revoke/kill a sandbox; prove workspace and temporary credentials are cleaned.

### Mandatory adversarial / failure cases
1. Attempt other tenant file access/host volume/docker.sock/cluster token; all denied.
2. Disallowed outbound URL/metadata endpoint and package install blocked.
3. Oversized or malicious output stays quarantined and never reaches Work.
4. Kill, timeout, OOM/disk exhaustion lead to terminal status and cleanup.

### Mandatory real browser screenshots to capture and save
- Admin Sandbox Manager live list and policy
- Selected sandbox lifecycle and resource meters
- Blocked network/filesystem action with denial
- Artifact quarantine/review/published status
- Destroyed runtime cleanup/audit

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- runtime/namespace isolation receipts
- network deny tests
- quota/kill/cleanup logs
- artifact hash/scanner/DLP results
- cross-tenant tests

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B14` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B14` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B15 — Work, Process Workspace, Human Decisions and Automation

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **11, 3.5, 22**.  
**Roadmap:** P4/P6 / human authority.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B15: Work, Process Workspace, Human Decisions and Automation** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Run a full existing Work process from template → simulated validation → versioned publication → assignee tasks → decision Cockpit → human approval → ledger.
2. Show Process Workspace stage line, owners, collaboration, evidence, deadlines, blockers, escalations and immutable decision manifest.
3. Prove Chief of Staff only prepares/proposes and cannot approve or self-assign role; Work store is sole process state authority.
4. Inspect dedup/cooldown, idempotent outbox, rescheduling, notifications and authorized recurring monitoring without generated background SQL.
5. Demo stale evidence, changed input version, retry, request revision and SoD conflicts with clear UI guidance.

### Mandatory adversarial / failure cases
1. Actor without approval role cannot approve via UI/API.
2. A user cannot approve own conflicting submission when SoD forbids it.
3. Replay duplicate decision idempotency key must create one ledger action.
4. Tampered evidence hash must stop approval or demand re-verification.

### Mandatory real browser screenshots to capture and save
- Work Inbox with real assigned task
- Process Workspace timeline/roles and blocking gate
- Decision Cockpit three options with evidence
- Denied approval and stale-version warning
- Audit ledger and final status

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- Work event/decision manifest checksums
- SoD permission receipts
- task/decision idempotency logs
- process version/replay tests

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B15` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B15` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B16 — Admin: LLM Providers, Enterprise Integrations and Governance

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **5, 12, 14**.  
**Roadmap:** P5 / control plane.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B16: Admin: LLM Providers, Enterprise Integrations and Governance** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Log in as Platform Admin and Organisation Admin and compare permitted integration scopes and actions.
2. Configure mock/staging provider for LLM, embeddings, vision/transcription, database, SharePoint-style documents, object store and local vLLM where available using typed adapter contracts.
3. Demonstrate Test Connection with real network/model capability probes, allowed modality, region, data classes, TLS, retry/fallback, quotas, routing and cost.
4. Test secret rotation via secret reference without revealing API key; show audit, masked credential status and fail-closed missing permissions.
5. Show model inventory, version, provider, effective policies and active route per tenant, distinguishing configured from observed running.

### Mandatory adversarial / failure cases
1. Invalid key/endpoints show failure, not Connected.
2. Cross-region fallback must be denied when policy forbids it.
3. Organisation Admin cannot access platform-wide secret values or another tenant providers.
4. Unsupported modality (e.g. vision on text-only) refuses request clearly.

### Mandatory real browser screenshots to capture and save
- Integration & Model Studio provider overview
- New provider configuration and test receipt
- Rotated secret metadata without value
- Regional policy and unsupported modality denial
- Tenant-scope role comparison

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- adapter conformance test report
- sanitized config export and audit
- LLM request/response metadata sans prompt secrets
- provider-fallback policy tests

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B16` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B16` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B17 — Admin: System Atlas, Design Studio and Runtime Transparency

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **5, 3–4, 16**.  
**Roadmap:** P5 / technology transparency.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B17: Admin: System Atlas, Design Studio and Runtime Transparency** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Build an inventory from actual code dependencies, manifests, SBOM/deploy/runtime introspection, not a diagram invented by AI.
2. Open System Atlas, select one component, and show installed vs deployed vs active vs verified status, versions, dependencies, adapters, documentation and test evidence.
3. Open Design System Studio: tokens, component stories, visual QA, reference screenshots, approved baselines, reuse locations and impact analysis.
4. Change one shared token/navbar setting in a test branch and show where it propagates for two tenants; demonstrate visual regression review and rollback.
5. Verify admin separation between platform/organisation roles, truthful software/hardware health, and artifact links.

### Mandatory adversarial / failure cases
1. Mark a planned component as active in a mocked config; Atlas should still show no runtime proof.
2. Break a service and ensure health/dashboard reflects it.
3. Unauthorized Admin cannot access sensitive dependency inventories or remote traces.
4. False goldens and screenshots with wrong commit/run hash must fail QA review.

### Mandatory real browser screenshots to capture and save
- System Atlas topology with real component statuses
- Selected engine inspector technology/dependencies/tests
- Design Studio tokens and component gallery
- Before/after/diff screenshot compare
- Denied platform-only view to org admin

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- runtime/SBOM comparison
- API-to-component dependency map
- visual regression approval receipts
- Atlas status provenance and timestamps

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B17` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B17` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B18 — Caching, Scaling, Fault Tolerance and Reliability

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **13, 16**.  
**Roadmap:** P7 / runtime hardening.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B18: Caching, Scaling, Fault Tolerance and Reliability** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Map browser/API/metric/ontology/retrieval/model cache keys, permission and version context, invalidation triggers, TTLs and observed hit rates.
2. Demo cold vs warm query under same permission scope; record latency distribution and cache explanation.
3. Change metric version, ACL, source freshness, model release or tenant role; prove immediate reauthorization and invalidation.
4. Benchmark parallel agent runs, reports and forecasting under quotas; show queueing, admission fairness, retries, backpressure and circuit breakers.
5. Inject one synthetic data service outage and restore service; show UI transparency and safe error recovery.

### Mandatory adversarial / failure cases
1. Cross-tenant cache key collision must not return data.
2. Revoked permission must prevent cached result retrieval instantly.
3. Sensitive free-form AI answer and raw document text not shared across users.
4. Cache backend unavailable should degrade safely without leaking previous tenant data.

### Mandatory real browser screenshots to capture and save
- Cache Studio keys/metrics without sensitive payloads
- Cold/hot benchmark graph with sample count
- Revoked ACL showing denied result
- Queue/backpressure and service-down UI
- Recovery service health trend

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- cache key/invalidation tests
- load test report with methodology
- fault-injection timeline
- SLI/SLO observations

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B18` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B18` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B19 — Security, ISO Controls, Tenant Boundaries and AI Red Team

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **14, 10, 20**.  
**Roadmap:** P8 / assurance.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B19: Security, ISO Controls, Tenant Boundaries and AI Red Team** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Build control-to-implementation-to-test mapping for ISO/IEC 27001/27002/27017/27701/42001, with scope and missing operating-process evidence.
2. Demonstrate OIDC/MFA/SCIM as supported, RBAC/ABAC, least privilege, field-level redaction, encryption policies, residency, SoD, break-glass audit and retention.
3. Threat-model UI→API, orchestrator→gateway, sandbox→artifacts, cache→tenant, connector→source, model→tool and prompt-injection boundaries.
4. Run safe adversarial tests on synthetic two-tenant fixtures: cross-tenant read, privilege change, malicious PDF prompt injection, URL SSRF, artifact poisoning, API/replay.
5. Show Security Control Center: controls, owners, versions, real findings, remediation and audit evidence without marketing claims of certification.

### Mandatory adversarial / failure cases
1. Cross-tenant direct object ID and link access denied.
2. Agent prompt cannot change server-issued permissions.
3. Unapproved high-impact action and secret readback fail closed.
4. Tampered signed artifact or Work approval manifest detected.

### Mandatory real browser screenshots to capture and save
- Security controls register with actual evidence links
- Forbidden tenant request and HTTP refusal
- Prompt-injection blocked tool attempt
- Redacted audit log and control exception
- Role separation in Admin

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- threat model and test cases
- security scan/SBOM receipts
- control mapping with owner and status
- security reproducibility instructions

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B19` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B19` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B20 — Infrastructure as Code, Cloud Portability, Air-gap and DR

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **12, 15, 20**.  
**Roadmap:** P8 / deployment proof.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B20: Infrastructure as Code, Cloud Portability, Air-gap and DR** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Review pinned provider-neutral OCI images, Kubernetes/Helm and Terraform/OpenTofu environment modules; identify provider assumptions and lock/state strategy.
2. Deploy/redeploy a synthetic reference environment on a documented local/on-prem profile with local Postgres/pgvector, object storage, model, identity, secrets, workers and observability.
3. With outbound Internet denied, complete offline Chief of Staff + finance + document demo and screenshot running services; label any unavailable modality honestly.
4. Perform fresh deploy, app/data migration, rollback and backup/restore rehearsal with RPO/RTO measurements for DB, artifacts, Work ledger and checkpoints.
5. Compare cloud adapter variants via contract tests (AWS/Azure/GCP if configured), without claiming unsupported providers production ready.

### Mandatory adversarial / failure cases
1. Cloud API disabled must not cause on-prem app to fail unexpectedly.
2. Deliberate provider mismatch and missing secret fail clearly.
3. Restore and replay should not corrupt Work or duplicate an external action.
4. Terraform/OpenTofu plan must not leak secret into logs or public artifacts.

### Mandatory real browser screenshots to capture and save
- Deployment Admin environment/status
- Air-gapped runtime with outbound egress test
- IaC plan summary/redacted deployment diff
- Backup/restore status with RPO/RTO
- Allowed vs forbidden provider profile comparison

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- helm/terraform plan/apply receipts
- offline dependency and image hashes
- restore checksum comparisons
- network deny capture
- migration/rollback logs

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B20` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B20` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B21 — Observability, Evaluation, FinOps and Commercial Readiness

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **1.3, 16, 20**.  
**Roadmap:** P7/P9 / operating proof.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B21: Observability, Evaluation, FinOps and Commercial Readiness** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Trace one dashboard interaction across frontend, API, finance engine, data product and source; one Chief of Staff run across LangGraph, agent children, sandbox, tools, artifacts and Work.
2. Show OpenTelemetry/MLflow correlation, cost and runtime attribution by tenant and run, error reasons, redaction and retention.
3. Run numeric grounding, retrieval recall/precision, agent task completion, security refusal and UI regression eval suites against a versioned golden set.
4. Demonstrate feature entitlements, editions, connectors, metering, quota and overage protection with truthful billing labels; no cross-tenant cost exposure.
5. Show exception alerts, support playbook, rollback strategy and release readiness dashboard with missing evidence surfaced.

### Mandatory adversarial / failure cases
1. Traces must not contain raw credentials/classified document text.
2. Exceeded sandbox/token budget stops work safely and is visible.
3. Tenant B cannot see tenant A usage, expenses or MLflow artifacts.
4. Regression test deterioration blocks a release even if screenshots look good.

### Mandatory real browser screenshots to capture and save
- Trace Explorer with one real correlated run
- Model eval and failure case comparison
- Per-tenant FinOps cost and quota screen
- Release readiness gate with FAIL/BLOCKED items
- Support alert/runbook link

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- OTel/span IDs and MLflow refs
- eval datasets/scores
- cost methodology and receipts
- release status and rollback evidence

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B21` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B21` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.


---

# REVIEW BATCH B22 — End-to-End CFO Showcase: Full Platform Acceptance

**Source:** `Frontier_Finance_Comprehensive_Master_Outline_with_Agent_Sandboxes.md`, sections **22, all chapters**.  
**Roadmap:** Capstone / independent demo proof.  
**Run this only after reading:** `00_REVIEW_PROTOCOL.md`.

## Copy/paste Claude Code review prompt

You are conducting **Batch B22: End-to-End CFO Showcase: Full Platform Acceptance** for Frontier Finance. This is a critical, evidence-first, hands-on verification assignment. **Read the exact master MD and the shared protocol before any code changes or test claims.** Inspect code and currently running services, not just docs. Preserve existing business data, public routes, module aliases, human approvals and shared UI.

**Goal:** I, the product owner, must be able to open the UI, follow a short demo, see the real result, inspect the backend and view the corresponding screenshot/test evidence in a saved gallery. I do not accept an architectural narrative as proof.

### Required live demo / review tasks
1. Start from synthetic CFO request: reconcile October GL and budget, inspect scanned supplier contract, matching invoices, plant interruptions and meeting audio; forecast six months; simulate two remedies; prepare a CFO decision dossier.
2. Walk from Home → KPI → Diagnostics → Chief of Staff plan → multiagent/subagent and per-agent isolated sandboxes → source-anchored evidence → approved forecast → scenarios → report artifact → human Work decision → Admin System Atlas and audit.
3. Prove identical run_id/evidence chain across screenshots, actual DB/source queries, model releases, sandbox receipts, Work decisions and generated artifact hashes.
4. Run on a second independent tenant and verify no data crosses, and on offline reference deployment where supported.
5. Conduct an independent read-only review against the whole master outline and publish a live demo runbook plus replayable smoke test.

### Mandatory adversarial / failure cases
1. Plant an unsupported missing cash metric and confirm Chief of Staff abstains.
2. Try an unapproved official forecast promotion, cross-tenant file and background ad hoc SQL; all denied.
3. Kill one sandbox mid-flight; recovery produces no duplicate approval or external side effect.
4. A single broken link/screenshot/test receipt cannot be called fully verified.

### Mandatory real browser screenshots to capture and save
- Home CFO insight and dataset timestamp
- Diagnostics bridge with GL/source evidence
- Chief of Staff 4-agent execution and sandbox list
- Document PDF bounding box, invoice and audio timestamp
- Forecast model governance and scenario comparison
- Draft CFO pack and Work human approval
- Admin Atlas trace/cost/security evidence
- Offline environment and denied-tenant proof

Capture each relevant state **after the UI action** (not only the landing page), with real authenticated browser context and matching run ID. If the UI does not exist, record a gap screenshot from the actual product (e.g. 404/not implemented), never fabricate one. Screenshots are visual proof of UI only; validate the values and operations separately.

### Backend and functional evidence to attach
- independent full-run ledger
- end-to-end numeric reconciliation
- scenario/model/data version mapping
- immutable evidence manifest with all screenshots
- demo script and pass/fail certificate

### Specific acceptance decision
You may report this batch as fully **PASS** only when every required, actually applicable capability is demonstrated with the real UI, real backend/data receipts, tests, negative-case results and reproducible demo. If the master envisions functionality absent from current code, record it as `NOT_IMPLEMENTED`, include a prioritised implementation gap and stop short of claiming full completion. Distinguish an optional provider without credentials (`BLOCKED`) from a broken integration (`FAIL`). Identify design-only and screenshot-only concepts explicitly.

### Output required **in this session**
1. Write a `B22` requirements and findings report with status **per requirement**, source references, exact code path, UI URL, test invocation, and independently checked evidence. 
2. Save a `B22` demonstration with concrete steps, supported synthetic tenant/role, visible expected results and reset instructions.
3. Save and hash PNG screenshots, Playwright traces, sanitized logs, data/model/query/artifact receipts and a JSON evidence manifest with the active SHA. Create/update the browsable Evidence Gallery.
4. Run an independent read-only challenge review and attach its discrepancies; do not suppress failed probes.
5. Summarise in Dutch: **Wat werkt echt? Wat kan ik live demoën? Welke screenshots bewijzen dit? Wat werkt niet? Welk klein herstel is nodig?**

Follow the common protocol exactly. Do not stop after producing a plan, and never assert a test ran when it did not.
