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
