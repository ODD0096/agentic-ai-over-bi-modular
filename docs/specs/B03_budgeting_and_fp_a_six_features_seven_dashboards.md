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
