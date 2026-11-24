# Work platform: what is built, how to use it, and what is open

Branch `feat/work-cockpit`. Spec: [HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md](HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md) (v1.2).
Decisions: [ADR-WORK.md](ADR-WORK.md).

## V3.1 Harness upgrade integration — preserve Work as business process owner

The [planned Agent Harness V3.1 upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) **does not replace the Work Engine**. Module Workspaces (particularly Budgeting & FP&A WS1–WS9) own process creation, assigned role/actor, stage transitions, approvals, published state and durable results. The Chief of Staff is a **contextual assistant** that can read/prepare/investigate, and must not approve or start a restricted Workspace workflow through a generic chat shortcut. Actual Work decisions, evidence and process state remain stored in the Work database; verified approved business objects/values are projected into Company Brain for authorized reads.

**Product roadmap:** [root ROADMAP.md](../../ROADMAP.md) engine-first, then Work/AI integration. The V3 targets also require durable task progress and cross-screen notifications plus per-conversation artifact links; an existing Work step/checkpoint is **not by itself proof** of that new UX. CFO/Org Admin get enabled module navigation only; stage approvals and sensitive data are still guarded. Historic test/evidence below retain their original dates.


## Where things are

| Part | Code |
|---|---|
| Store, ledger, triggers | `auto_ontology/server/work/store.py` (database `platform_store`) |
| Work items, states, assignment, comments, snooze | `work/items.py` |
| Legacy agent tasks and automation approvals in the same list | `work/adapters.py` (read-only) |
| Authority (business roles → permissions) | `work/permissions.py`, Admin → Work roles |
| Process templates: validation, simulation, versions | `work/templates.py`, Admin → Processes |
| Registered checks and gates | `work/gates.py` |
| Process runtime and its worker | `work/runtime.py` (started with the API) |
| Agent pre-work (decision packages) | `work/prework.py`, prompts in `work/prompts/` and `modules/<id>/prompts/work_prepare.md` |
| Evidence references, re-checks, previews | `work/evidence.py` |
| Related documents (the governed document index) | `work/documents.py` |
| Decisions, manifests, dossier export | `work/decisions.py` |
| Context assembly and the task Sidekick | `work/context.py` |
| Policies (agent mode, evidence baseline) | `work/policies.py`, Admin → Work policies |
| Home, projects, monitor | `work/home.py`, Admin → Work monitor |
| HTTP API | `work/router.py` (`/api/home`, `/api/work`, `/api/processes`, `/api/projects`, `/api/evidence`, `/api/decisions`, `/api/admin/processes`, `/api/admin/work-*`) |
| Module templates | `modules/credit_risk/processes/ecl_exception_review.yaml`, `modules/operations/processes/maintenance_exception_review.yaml` |
| Screens | `frontend/components/work/` (Home, Work board, Cockpit, item page, projects, processes) and `components/work/admin/` |

## How to try it

1. As an organisation administrator: Admin → **Work roles**: give colleagues business roles (an administrator never
   grants one to themselves). For the ECL review: a risk manager, a credit-risk analyst or CFO to start it, a CFO to
   approve, a financial controller for data exceptions.
2. Admin → **Processes**: adopt a module template, open it, **Simulate** a scenario, then **Publish** with a reason.
3. As a person with a role that may start it: **Projects → Start a process**, fill in the setup form.
4. The person who gets the decision step sees it in **Home**, **Work** and the **Cockpit**: the agent's package, the
   options, Context / Evidence / Related documents / Audit trail, **Discuss with AI**, and **Confirm decision**.
5. `FRONTIER_HOME_COCKPIT=1` makes Home the start page for everyone who is not an administrator; `/home` works anyway.

## Acceptance criteria (spec §15, §20)

Automated: `auto_ontology/server/work/tests/test_work_platform.py` (28 tests on a throw-away PostgreSQL database);
the test names list the criteria they prove. Browser checks are recorded in the commit that adds the screens.

| Criteria | How it is met | Proof |
|---|---|---|
| AC-01 Home, admin console kept, flag | `/home`; `/` redirect only with `FRONTIER_HOME_COCKPIT=1` | browser |
| AC-02 board across modules | one read model of canonical and legacy work, module labels | browser |
| AC-03/04/28/29/58 Cockpit navigation | prev/next, arrows, swipe only navigate; one item; keyboard; phone panels | browser |
| AC-05/06/07/08 options, split view, third option, explicit confirm | option cards, Sidekick 60/40, alternatives as drafts, rationale + confirm | browser, tests |
| AC-09/21/40 one decision, one manifest | idempotency key, append-only record, hashed manifest | tests |
| AC-10/11/14/16 runtime | role assignment, failed check routes to the controller, waits survive restart, pinned versions | tests |
| AC-12/13/24/52 ownership | assignment history; agent runs never write owner or state; failed runs leave the task | tests |
| AC-15/32/49 legacy | `/tasks` and `/automations` unchanged; adapters read them once, read-only | tests, browser |
| AC-17/37/43/54 isolation and access | composite tenant keys, 404 across organisations, document ACL re-checked on every read | tests |
| AC-18/19/56 authority and SoD | Work roles on the server; `chat:use` grants nothing; `exclude` rules | tests |
| AC-20/38 versions and staleness | 409 on a stale item version or changed sources | tests |
| AC-22/25/44 agent tools and injection | no SQL; owner's document access; suspected injections never become evidence | tests |
| AC-23/39 missing evidence | evidence gates; "cannot recommend yet"; request evidence; escalate | tests, browser |
| AC-26/53 retries | outbox jobs idempotent; a duplicate delivery changes nothing | tests |
| AC-27/41 audit | append-only, hash-chained ledger; human, agent and system actors apart | tests |
| AC-30/50 template validation | graph, roles, checks, forms, unsafe loops | tests |
| AC-33/34/35/36 the four tabs | Context, Evidence (claims re-checked), Related documents (current/outdated/restricted, verified or only relevant), Audit trail | tests, browser |
| AC-42 dossier export | permission-gated, redacted, logged | tests |
| AC-46 admin policies and simulation | Work policies (versioned, only tighten), template simulation | tests, browser |
| AC-47 bank ECL and Azirra maintenance | two module templates validated and run end to end on generic fixtures | tests |
| AC-48/31 governed figures | figures only from dashboard rows and approved forecasts; strict grounding check on every figure | tests |
| AC-57 forms | rjsf in the browser, the same schema checked on the server | tests |
| AC-59 telemetry is not audit | no telemetry added; the ledger is the audit | by design |
| AC-60 licences | MIT / Apache-2.0 packages, pinned in the lock file (ADR §3) | lock file |

## Browser check (11–12 Nov 2026, Azirra, the running app)

One maintenance exception review run end to end through the screens, with three demo people holding Work roles:

1. The administrator granted a role in Admin → Work roles (a reason is asked), adopted the module template, ran a
   simulation and published it; version 2 followed (form field order) while nothing ran on version 1.
2. Maya (maintenance engineer) started the process from its setup form; the data check passed, the baseline
   evidence was gathered, and the decision went to Leena (operations manager).
3. The first agent run failed (the module provider did not send the AI proxy's token, fixed); the Cockpit showed
   "cannot recommend yet" with the process routes still available. Prepared again: 7 facts verified against the
   dashboards and documents, the requester's cost estimate flagged as unsupported, and the evidence gate refused
   the decision with that reason. With the setup recorded as the requester's own statement, the package verified.
4. The data version changed meanwhile: the Cockpit marked the sources changed and asked to prepare again first.
5. "Discuss with AI" opened the Sidekick beside the item; its answer cited evidence that opens the source.
6. Leena chose "inspect further" with a rationale: one decision record, a hashed manifest (10 claims, 10 sources);
   the inspection form went to Maya, was checked in the browser and on the server, and was submitted.
7. Round 2 came back to Leena with Maya's inspection as evidence; "repair now" sent the process through the cost
   gate, which failed (420,000 USD above the 250,000 USD authority) and routed it to Hala (CFO) for approval.
8. Hala approved; the process completed; the audit trail shows people, agents and the system apart; the dossier
   export matched its hash with the ledger chain intact; Maya's export was refused (no export right).
9. Home (four-column cockpit), Projects (workspace cards with stage lines), Work and the Cockpit have no
   horizontal scroll at 375 px.

## UI review (12 Nov 2026, after the owner's notes)

- The Cockpit is a pop-up over the page it is opened from (Home, Work, task and insight cards), after the reference
  decision dialog of the mock-up (`mockup/web/src/screen/overlays.tsx`): an eyebrow with what is decided and who
  decides, the step as title and the process under it, previous/next, Discuss with AI (widens the pop-up), close.
  Focus stays inside, Escape closes, focus returns; on a phone it is a full-height sheet. `?cockpit=<item>` keeps it
  open across a reload; `/work/cockpit` opens it over Work.
- A confirmed decision shows the server's confirmation (record id, time, next step) with Next item and Close; checks
  carry ✓ / ! as in the reference; long fact lists fold after five; Home's insight in focus shows four facts.
- Home is the first item of the sidebar. The dashboard figures on Home are one "Headline figures" card.
- A dashboard figure is stale only when the figure itself changed, not when the catalogue was pulled again (a re-pull
  marked every package stale within minutes).
- The Work board's six columns fit a laptop screen.

## Open (not built in this slice)

- **AC-61**: the Temporal vs Flowable POC (ADR-WORK-001) before customer-configurable processes at production scale.
- Step types `HUMAN_GRID`, `SYSTEM_ACTION`, `PARALLEL_SPLIT`/`JOIN`, `TIMER`/`WAIT_EVENT`, `SUBPROCESS`, `PUBLISH`:
  publishing a template that uses one is refused until they exist.
- Budgeting & Analysis and new bank or Azirra seed data (ADR-WORK-010, deferred by the spec).
- Calendar view of Work; saved filters; bulk triage.
- Notifications beyond in-app (email, Teams); document upload with malware scanning; per-passage locators beyond the
  index's anchors; hash-chain checkpoints signed outside the database.
- Typed response models in the OpenAPI description (requests are typed; responses are plain JSON).
- Migrations: the Work tables are created at run time like the other stores (review spec 4.2).
