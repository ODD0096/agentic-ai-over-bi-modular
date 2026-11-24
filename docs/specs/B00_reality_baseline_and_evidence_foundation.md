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
