# Harness, Sidekick and enterprise RAG

## Current direction — Harness V3.1 is an upgrade **planned on top of this working V2 baseline**

**Technical documentation index:** [Architecture & Engineering](../architecture/README.md). **Read [Harness V3.1 Technical Upgrade Contract](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) before starting new Harness work.** The historical [v2.1 Sidekick/RAG spec](SPEC-v2.1-sidekick-harness-rag.md), ADRs and the dated acceptance reports below remain preserved as evidence of the **earlier** implementation, **not** proof of V3.1 readiness.

V3.1 retains Deep Agents, LangGraph, Postgres checkpointing, Gateway, signed-user/tenant policy, existing RAG, finance engines, Work Engine and the **Claude Opus 5.5** designed-deck runner. The target adds `DIRECT`/`AI_FUNCTION`/`WORKFLOW`/`AGENT` resolution, approved on-demand skills/tools, Company Brain certified business-value reads, user/module permissions (including CFO/Org Admin module-access rules), flexible human interaction, long-running tasks, notifications, artifacts per conversation, memory lifecycle and end-to-end finance/agent evals. The **Budgeting & FP&A Workspace owns WS1–WS9 workflows and approvals**, not the chatbot.

**Roadmap:** [root ROADMAP.md](../../ROADMAP.md) starts with Variance Engine then Predictive and financial Three-Statement Forecasting. **Primary verification:** [V3 eval plan](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md). Neither document changes runtime behavior without a tested implementation.


The implementation contract is `SPEC-v2.1-sidekick-harness-rag.md` (product owner, 9 Nov 2026, verbatim).

| Doc | What |
|---|---|
| `00-current-state.md` | discovery: traced flows, semantic RAG vs document RAG verdict, reuse matrix, dependencies, baseline, pre-existing risks |
| `01-architecture-decisions.md` | ADR-01..16, Gate D0 review record |
| `02-acceptance-matrix.md` | staged plan, requirement → test → result, review loops, open risks, phase verdict |
| `03-synthetic-corpus.md` | the synthetic document corpus per tenant: what exists and why (generated from the manifests) |
| `results/golden-2026-11-09.json` | retrieval golden set with the local embedder (base fixtures) |
| `results/golden-2026-11-09-corpus.json` | the same, on the full corpus (slice 4) |

## Slice 1 in one paragraph

`auto_ontology/harness/` adds a governed Capability Gateway (server-side identity, strict inputs, read-only policy,
timeouts, per-tenant limits, a payload-free call ledger) with four read capabilities: `data.sql_read`,
`ontology.search`, `knowledge.search`, `knowledge.fetch_evidence`. Document knowledge (`harness/rag/`) indexes synthetic
fixtures in schema `harness_rag` with the app's own embedder, filters tenant + ACL inside the ranking SQL and
re-authorizes every excerpt. No UI, no agent runtime yet.

## Slice 2: SQL only for the user's own chat question about the data (ADR-14)

`data.sql_read` runs only inside a chat turn the gateway opened (`Gateway.open_turn`) for a message the signed-in
user sent about the data, until the turn is closed; every other caller (direct API, proactive, background,
scheduled, tile analysis, refresh, other agents) is refused before anything is touched. See ADR-14.

## Slice 3: Finance Verification Gate (ADR-15)

`finance.verify` checks figure claims against this run's own query results — recomputed in Decimal, traced to a
plain table, entity, period, currency, KPI formula, database snapshot, cited passages, consistency — and returns
`verified` / `partially_verified` / `unverified` / `needs_review` / `rejected`. Only `verified` may be shown as
verified (`verify.assert_label`). No language model takes part.

## Slice 4: synthetic document corpus (ADR-16)

31 fictional documents for Azirra Basin Energy and Sahra Gulf Bank (policies, contracts, SOPs, committee packs,
board and budget papers, registers, memos) in Markdown, HTML, CSV and — rendered at load time — DOCX, XLSX, PPTX and
PDF, with every adversarial case the spec asks for. Every warehouse figure in them is listed with its SQL in
`rag/fixtures/corpus_<tenant>.json` and checked against the live warehouse. Catalogue: `03-synthetic-corpus.md`
(regenerate with `python scripts/harness_corpus_catalog.py`).

## Spec 2.1: one execution path, shared state

Every query of a chat data turn runs through `Gateway.invoke("data.sql_read")` (the chat worker gets the turn the chat
route opened). Turns, call budgets, the organisation's running-call slots and propose idempotency live in the harness
schema (`turn`, `slot_lease`, `idempotency`, every row with an expiry; `harness/state.py`), so all processes and
servers share them. Documents and definitions return a typed outcome (`server/chat/outcome.py`).

## Switch on (local)

```
FRONTIER_HARNESS_ENABLED=1            # /api/harness/v1/* exists (404 otherwise)
FRONTIER_HARNESS_RAG_ENABLED=1        # knowledge.* capabilities (not_configured otherwise)
FRONTIER_HARNESS_RAG_MIN_SIMILARITY   # optional, default 0.62 (bge-small-local)
FRONTIER_HARNESS_CALLS_PER_TURN       # optional, default 24 data.sql_read calls per chat turn
FRONTIER_HARNESS_POOL_MAX             # optional, default 8 connections per process to the harness store
python -m auto_ontology.harness.rag.fixtures load     # synthetic documents for the two demo tenants
```

## Test

```
docker run --rm -u root --network auto-ontology_default --env-file <POSTGRES_* env> -e HARNESS_REQUIRE_PG=1 \
  -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python <app image with pytest> -m pytest -q auto_ontology/harness
python -m auto_ontology.harness.rag.golden --out docs/harness/results/golden-<date>.json   # needs the embedder
scripts/harness_smoke.py                                                                    # see its docstring
```

## Roll back

1. Unset `FRONTIER_HARNESS_ENABLED` (instant; every harness route answers 404, nothing else changes).
2. Optional data removal: `DROP SCHEMA harness_rag CASCADE` (only the harness uses it).
3. Code removal: revert the branch's commits; the only edits outside `auto_ontology/harness/` are the router mount in
   `server/__main__.py`, a docstring line in `alembic/env.py`, `scripts/harness_smoke.py` and the regenerated OpenAPI spec.
