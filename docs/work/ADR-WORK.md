# Work platform: Phase 0 audit and architecture decisions

The decision record for [the Human Cockpit & Agentic Work spec v1.2](HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md) (§16 Phase 0,
§17, §21.1). Written 11 Nov 2026 on branch `feat/work-cockpit`, cut from `feat/harness-sidekick-rag-d0` at `794214b9`
(which contains the spec's reviewed commit `2f74936e`). Every statement about existing code below was read in the code
at that commit.

> **Later architecture decision (21 November 2026):** [Harness V3.1 technical plan](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) and [current roadmap](../../ROADMAP.md) extend this **dated Work audit** without replacing the Work Engine. Structured Workspaces start, execute and approve business workflows; the Chief of Staff may only assist or make controlled proposals. Source Work/FP&A state is persisted and approved versioned outcomes are exposed through permission-filtered Company Brain. Keep original 11 November findings and decisions below unchanged as historical evidence; a V3 target is not a passing test.


## 1. Baseline audit

| Question (§16 Phase 0, §17) | What the code shows |
|---|---|
| Where do `agent_task` and `automation_task` live? | Database `ecl_narrator`, created at run time by `_ensure()` in `ecl_dashboard/agent_tasks.py` and `ecl_dashboard/automation.py` (`CREATE … IF NOT EXISTS`). Not under Alembic. Both carry `tenant_id` (added 8 Nov 2026). |
| What does Alembic manage? | Only the catalogue database's default schema (three revisions). Every other store (`platform_store`, `ecl_narrator`, `harness_rag`) is created at run time with additive `IF NOT EXISTS` DDL; review spec 4.2 is the open item to bring them under migrations. |
| Where are tenants, people and roles? | `platform_store`: `tenant`, `user_tenant` (tenancy.py). Login roles are Better Auth's `admin` / `viewer` only (`frontend/auth/auth-access.ts`). Business roles exist only for predictions: `pi_role` in `platform_store` (predict/governance.py). |
| Is there an append-only audit pattern? | Yes: `pi_audit`, `pi_forecast_value`, `pi_override` refuse UPDATE/DELETE with a trigger (predict/store.py). `automation_audit` and `agent_task_event` are append-only by convention only. |
| How does a route know its caller? | Signed identity on every request (identity.py, review spec 0.4); `scope.tenant_scope` resolves the organisation; `tests/test_route_coverage.py` fails on a route that does neither. The relay sends `x-ecl-admin` from the login role; the backend re-checks admins in the database (`tenancy.is_org_admin`). |
| Does the agent-task run keep the human owner? | No: `POST /agent-tasks/{id}/run` sets `assignee='agent'` (agent_tasks.py:976). |
| Is `/agent-tasks/{id}/approve` a finance gate? | No: it sets `status='done'` when in review, with no rationale, SoD, version check or evidence. |
| Which agent runtime runs? | The bounded step loop in `agent_tasks.py` (12 steps, tools allowed per person, advisory-lock worker) and the harness capability gateway (`auto_ontology/harness`). No Deep Agents, no LangGraph checkpointer for tasks; LangGraph is used only by the text-to-SQL agent of the chat. |
| Is there a document index with ACL? | Yes: schema `harness_rag` (harness/rag): `source`, `document` (version, effective date, status), `document_acl` (principals `tenant:*`, `user:<id>`, `role:admin`), `chunk` (pgvector `halfvec`, content hash, anchor). `search.fetch_chunk(ctx, id)` re-checks the ACL on every read; `screen.injection_suspect` marks suspect passages. |
| Text-to-SQL rule | ADR-14 / the owner's rule: a model writes SQL only for the person's own chat question about the data, never in background, scheduled or agent work (`text_sql_policy.py`, agent_tasks.py). |
| Home | `/` redirects admins to `/admin`, others to the dashboards (frontend/app/page.tsx). |

## 2. Decisions

### ADR-WORK-001: process engine. Status: MVP runtime accepted; the Temporal vs Flowable POC is still open

The spec does not let either engine be picked before a POC (§19.3, AC-61). It also wants a runtime in Phase 4. Decision:
the Phase 4 runtime is Frontier's own **typed, deterministic step engine on PostgreSQL** (§17 default: "typed,
deterministic step engine with outbox, durable waits, retries"), behind one interface (`work/runtime.py`:
`start`, `complete_step`, `decide`, `tick`). State, transitions, events and outbox rows commit in one transaction; a
worker with an advisory lock runs system and agent steps from the outbox; human steps wait as rows, so a wait survives
any restart. Supported step types: `START`, `END`, `HUMAN_FORM`, `HUMAN_REVIEW`, `HUMAN_DECISION`, `HUMAN_APPROVAL`,
`AGENT_PREPARE`, `SYSTEM_VALIDATE`, `GATE`. Publishing a template with another type is refused.

Still open, unchanged from the spec: the Temporal vs Flowable POC on the §19.3 scenario must be run and accepted
**before production-scale, customer-configurable long-running processes are enabled**. The runtime interface is the seam
where either engine replaces the MVP runtime; nothing above it knows which engine runs.

### ADR-WORK-002: one canonical work item; legacy tasks through read-only adapters. Accepted

New tables in `platform_store` (`work_*`, `process_*`, `decision_*`, `evidence_*`, `document_*`): next to tenants
and `pi_*`, the platform's governed store. Created with additive `IF NOT EXISTS` DDL, like every other run-time store,
until spec 4.2 brings the stores under migrations. `agent_task` and `automation_task` are not changed: adapters read
them (in `ecl_narrator`, a separate connection, never a cross-database join) into the same read model with namespaced
ids `legacy-agent:<id>` and `legacy-automation:<id>`. Legacy items keep their own actions (opened in `/tasks` or
`/automations`); the Work API refuses transitions and decisions on them (409). New work is created canonically only.

### ADR-WORK-003: human owner and agent run are separate. Accepted

`work_item.human_owner_id` is the accountable person; `agent_work_run` rows record agent work against the item and
never write the owner or the item's state. A failed run leaves the item as it was.

### ADR-WORK-004: process templates are versioned typed JSON. Accepted

A template version is a JSON definition (YAML in `modules/<id>/processes/` for module-provided templates), validated on
the server (graph, roles, routes, gates, forms, loops) and hashed (SHA-256 of the canonical JSON). A published
version is immutable (trigger); a process instance pins one version. Editing creates a new draft.

### ADR-WORK-005: one form renderer, rjsf. Accepted

`@rjsf/core` (Apache-2.0) renders step forms from JSON Schema; the server validates the same schema on submit, so a
widget cannot bypass validation. `jsonschema` is not installed in the API image, so the server validates a declared
subset (`work/forms.py`: `type`, `properties`, `required`, `enum`, `minimum`/`maximum`, `minLength`/`maxLength`,
`pattern`, `format: date`, `title`, `description`, `default`); publishing a template whose form uses another keyword is
refused, so the browser never accepts what the server cannot check. The browser uses the same subset
(`frontend/components/work/formValidator.ts`), not rjsf's Ajv validator: Ajv compiles each schema into code at run
time, which the app's content security policy (no `eval`, review spec 0.2) refuses.

### ADR-WORK-006: context and evidence in SQL; documents are references into `harness_rag`. Accepted

Evidence references, claim links, validation receipts and decision manifests are rows in `platform_store`. A document
reference points at `harness_rag.document` by (tenant, document id, version, content hash); content is never copied.
Every preview goes through `harness.rag.search.fetch_chunk`, which re-checks the ACL at that moment. No new vector
store; the existing pgvector index is reused.

### ADR-WORK-007: authorization. Accepted

Identity stays Better Auth + the signed identity. Work authority is a server-side permission set per person, in
`platform_store.work_role` (tenant, user, business role), with a fixed role → permission map in code
(`work/permissions.py`). Organisation administrators configure (templates, roles, policies) but hold no decision
authority unless they also hold a business role; `chat:use` grants nothing in Work (AC-18). No Cerbos/OPA yet (one
policy owner; the POC stays open in §21.1).

### ADR-WORK-008: agent runtime. Accepted

Agent pre-work (`AUTO_PREPARE`) is a new bounded executor in `work/prework.py` that reads only deterministic sources:
the organisation's dashboard figures (`workspace.facts`, with as-of and data version), approved forecasts, and
documents through the ACL-checked search, on behalf of the item's owner. It writes **no SQL** (ADR-14). A model only
drafts the package text and options; every figure it states is checked against the cited evidence with the strict
grounding check (`server/grounding.py`), and an unsupported fact is stored and shown as unsupported. No LangGraph or
Deep Agents added.

### ADR-WORK-009: the official audit. Accepted

`work_event` is the canonical append-only ledger (a trigger refuses UPDATE/DELETE), with a per-tenant hash chain
(each event stores the SHA-256 of its envelope and the previous hash), verifiable on export. A decision's record,
manifest, events, item update and outbox rows commit in one transaction or not at all. Telemetry is not audit.

### ADR-WORK-010: finance module rollout. Deferred, unchanged

Budgeting & Analysis and new bank or Azirra seed data wait for the owner's module specification. Tests use minimal
generic fixtures; the running demo gets no new seeded datasets.

## 3. Dependencies added (§19.7)

| Package | Version | Licence | Use |
|---|---|---|---|
| `@dnd-kit/core`, `@dnd-kit/sortable`, `@dnd-kit/utilities` | pinned in `frontend/pnpm-lock.yaml` | MIT | Work board drag between allowed columns |
| `@xyflow/react` | pinned in the lock file | MIT | Admin Process Studio graph |
| `@rjsf/core`, `@rjsf/utils` | pinned in the lock file | Apache-2.0 | step forms |

Excluded by default, as the spec says: n8n, Camunda 8, the Inngest server, immudb (BUSL), Langfuse EE features.
