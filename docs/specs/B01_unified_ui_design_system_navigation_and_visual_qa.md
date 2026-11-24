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
