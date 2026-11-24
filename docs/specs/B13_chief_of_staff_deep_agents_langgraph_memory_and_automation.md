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
