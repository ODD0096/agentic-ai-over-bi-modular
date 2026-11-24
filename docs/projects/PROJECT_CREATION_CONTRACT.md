# Project creation & work assignment — the contract (Step 04, W01 first)

Status: 13 Nov 2026, branch `feat/pp-projects`. Spec: `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`
(owner's folder). First process: **W01 · Annual budget** for Qarnet Energy Group (`qarnet_energy_group`). Test evidence:
[STEP04_TEST_REPORT.md](STEP04_TEST_REPORT.md).

## 1. One creation path

```
Projects → + New ProjectSpace ─┐
/projects?new=W01&fiscal_year= ├─► ProjectWizard (5 screens, glass Dialog) ─► POST /api/projects/plan (read only, repeated)
generic wizard picks an FP&A   ┘                                           └─► POST /api/projects/create-from-template
template (hand-over, it closes)                                                 │ one transaction:
                                                                                ├ fpa/workspaces.write(): work_project,
                                                                                │   fpa_workspace, artifact link,
                                                                                │   runtime.begin() (pinned version,
                                                                                │   first step activated)
                                                                                ├ work_project_request (key + hash)
                                                                                └ work_event: project_lead_assigned,
                                                                                  project_created_from_template
```

* `fpa/workspaces.write()` is the only writer; the legacy `/api/fpa/workspaces` route and the facade both call it. No
  second orchestration exists. A generic `POST /processes` of an FP&A template stays refused (409).
* With `FF_LEGACY_FPA_UI` off (the default) the legacy wizard is not rendered; the canonical wizard is the only one.
  With it on, the legacy wizard and the old project page return unchanged (rollback).
* The canonical wizard starts **W01** only (`service.CANONICAL`). **Since Step 06 (owner decision 13 Nov 2026) W01
  is the 3-step target-setting process `pp_targets_fy`** ("Annual budget — Set financial targets",
  `modules/budgeting_fpa/processes/PP_targets_fy.yaml`: Analyze performance & baseline → Define financial targets →
  Review & approve targets, gate G1; see [docs/targets/TARGET_CONTRACT.md](../targets/TARGET_CONTRACT.md)). The
  six-stage copy `pp_w01_annual_budget` (PP01, gates G1–G6) is removed from the module and retired on organisations
  that published it (`projects/retire_pp_w01.py`). Module id `budgeting_fpa` (data binding) and `template_key: W01`
  stay. A legacy `fpa_*` template is never started by the facade (422 `NOT_CONFIGURED`), even when still active;
  `workspaces.published()` prefers `pp_*` for a key and, among those, `PREFERRED["W01"] = pp_targets_fy`. The wizard
  plans only human steps (system validations run on their own).
* **Budget submissions (Step 07, 13 Nov 2026):** a second canonical project type, key `W01S`, template
  `pp_budget_submissions_fy` (open → collect → G2 → calculate → G3; artifact `budget_cycle`), next to W01. The plan
  blocks it (`kind: input`) while no target set of the fiscal year is approved at G1; see
  [docs/budget/BUDGET_SUBMISSION_CONTRACT.md](../budget/BUDGET_SUBMISSION_CONTRACT.md). `projects.setup` publishes
  both templates.
* **Setup step (per organisation, once):** an organisation administrator publishes the template through Work's own
  flow (`templates.adopt` → `templates.publish`, audited `template_published`): `POST /api/projects/setup/templates`
  or `uv run python -m auto_ontology.server.projects.setup <tenant_id> <admin_user_id>`. Idempotent. Until then the
  wizard shows W01 as `NOT_CONFIGURED` with that hint. The live Qarnet/Cedarline databases were **not** touched by
  this branch: the integrator runs the setup step there.
* Old deep links `/projects?new=W01&fiscal_year=…` open the canonical wizard on the rebuilt template.

## 2. API (all under `/api`, organisation and person from the signed session)

| Endpoint | Purpose | Errors |
|---|---|---|
| `GET /projects/templates` | templates + `can_start`, `code` (`NOT_AUTHORIZED`, `NOT_CONFIGURED`, `MISSING_ELIGIBLE_ROLES`), stages, gates, deliverable | — (no writes) |
| `POST /projects/plan` | template version/hash, organisation (server-resolved), entities the caller covers, closed periods, currency, `readiness` (two policies), stages with `candidates`, `ineligible` (+why), `suggested_owner` (+why, basis refs), `owner` (explicit only), `assignment` (`person`/`queue`/`nobody`), `due`, `due_at` (tz-aware), conflicts; `lead`; `calendar`; `blocking_errors` (`input`/`data`/`scope`/`assignment`/`deadline`); `advisory_warnings`; `ai_suggestions` (off); `on_create`; `plan_hash`; `ready_to_create` | 403 no `fpa:workspace:create` / no scope / module off; 422 `NOT_CONFIGURED`; 404 |
| `POST /projects/create-from-template` | plan fields + `template_version_id`, `plan_hash`, `accept_plan: true`, `idempotency_key` | 403 `ACCESS_DENIED`; 409 `TEMPLATE_CHANGED`, `SCOPE_CHANGED`, `PLAN_CHANGED`, `IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY`; 422 `INVALID_ASSIGNMENT`, `DATA_NOT_READY`, `INVALID_SUGGESTION`, `MISSING_INPUT` |
| `GET /projects/{id}/space` | project (lead, creator), `lifecycle`, pinned process, stage line, workspace (scope, cutoff, artifact), `data_review_required`, `certification`, blockers, next task, `tabs`, `default_tab`, `read_only`, `can_close` | 404 (also cross-tenant) |
| `GET /projects/{id}/people` | per step: planned owner/due, `eligible_now` (re-checked), items (owner or queue, state, blocked reason, agent run, assignment history), post-gate reviews, agents | 404 |
| `GET /projects/{id}/artifacts` | `budget_plan` (status, hash, approved/published), `financial_baseline` and `target_package` as labelled empty slots, `data_product_version` refs from the Step 01 report, `review_manifest`, `decision_manifest` | 404 |
| `GET /projects/{id}/timeline?kind=business\|agent\|all&cursor&limit≤100` | ledger events newest first, keyset cursor, actor type/name/role, `ledger` = verified/failed/unavailable per event, chain verdict | 404 |
| `GET /projects/{id}/outcomes` | Audit & outcomes: final outcome, closure manifest, milestones (unrecorded ones labelled), decisions (send-backs), agent runs (model, prompt hash), failures/overrides, `No downstream usage recorded`, export not available | 404 |
| `POST /projects/setup/templates` | adopt + publish the `pp_*` templates (Work checks `process:configure`, `process:publish`) | 403 |
| `POST /projects/{id}/close` | `{reason}`; lead or `fpa:gate:approve:any` only | 403; 409 `CLOSURE_BLOCKED`, `ALREADY_CLOSED` |

Request schemas forbid unknown fields: a body carrying `tenant_id` (or any other authority field) is a 422.
`/projects/templates` is mounted before the Work router so it is never read as a project id.

## 3. Eligibility — exact scope (S04-R4-01, R4-09)

`fpa/eligibility.py`, `POLICY = exact_scope_v1`. A step's scope is the workspace's entities (every W01 step is
entity-wide). A person may own it when they are a member, hold the step's role, are not excluded by SoD (`started_by`,
`submitters`) and their `fpa_scope` is `all` or names **every** entity. A business-unit or cost-centre grant never
covers an entity-wide step. Checked at:

| Moment | Where | On failure |
|---|---|---|
| plan | `workspaces.plan` → candidates / `ineligible` with why | hard conflict, not `ready_to_create` |
| create | `service.create` re-plans | 409 `SCOPE_CHANGED` (scope) / 422 `INVALID_ASSIGNMENT` (role, SoD) — nothing written |
| step activation | `runtime.resolve_assignee` → `work/scope_guard.py` | planned owner: item `BLOCKED` + `assignment_revalidation_failed` event, never a silent swap; role queues narrowed to exact scope |
| evidence read | `prework.run` (on-behalf-of owner), `prework.package_view` (viewer) | run FAILED "nothing was read"; package hidden (`scope_denied`) or `STALE` |

The creator of a W01 also needs scope on every entity (`UNIT_STARTABLE = W03, W05` keep the unit-owner start).
Agent runs pin agent, provider, model, prompt sha256, evidence hash and the revalidation in `agent_run_pinned`.

## 4. Project lead (S04-R4-14)

Implemented, not hidden. `project_lead` must be a member holding `head_fpa`, `fpa_analyst` or `cfo` whose scope covers
every entity. Default: the eligible Head of FP&A (`default_head_of_fpa`), else the creator (`default_creator`), said so.
Stored as `work_project.owner_id`; the creator stays `work_project.created_by`; event `project_lead_assigned` records
lead, creator, source and policy. Naming a lead other than oneself does not need `work:assign`: eligibility is the
check and the assignment is audited.

## 5. Readiness — start vs certification (S04-R4-02, R4-15, R4-03)

`projects/readiness.py`, from live rows (`fpa/data.read` through the binding) and the Step 01 report
(`docs/data/evidence/step01_readiness_<tenant>.json`):

| State | When |
|---|---|
| `MISSING` | no rows (or the warehouse is not connected) |
| `STALE` | the report checked another cutoff than the books' current one |
| `BLOCKED` | a hard data-quality check other than provenance failed |
| `NOT_VERIFIED` | rows present, checks pass, but not certified (Qarnet today: provenance `warehouse-seeded`, DQ-18 FAILED, products `candidate` with 0 approvals) — also when no report exists |
| `VERIFIED_READY` | only a `certified` product with named approvals and DQ-18 PASS (never today) |
| `PARTIAL` | reserved (not produced yet) |

**Start policy** `initiate_with_data_review` (default): `MISSING`/`STALE`/`BLOCKED` block initiation; `NOT_VERIFIED`
allows it and marks the project **Data review required** (`setup.data_review_required`, shown in the Project Space).
`FF_PROJECT_START_REQUIRE_VERIFIED=1` makes `NOT_VERIFIED` block initiation too (production path).
**Certification** is separate: `BLOCKED` while `finance.actuals` / `finance.balance_snapshot` are uncertified, DQ-18 is
not PASS or no FY2026 full-year outlook is released. `readiness.require_certified(tenant, "baseline_signoff" |
"target_approval")` raises 422 `NOT_CERTIFIED` — the blocking contract Step 05/06 call before an official action.
G1 stays **"Cycle scope ready"** (hard control `fpa_cutoff_closed`); it is not an approved target set; the Project
Space shows `target_package` as "No approved target set". The W01 template is unchanged.

## 6. Idempotency (S04-R4-05)

`workspaces.canonical_request()` drops authority/transport fields (`idempotency_key`, `tenant_id`, `user_id`,
`created_by`, …), trims strings, drops empties, sorts scalar lists and keys; `request_hash = sha256:` of it. Facade:
`work_project_request (tenant_id, idempotency_key)` primary key, append-only trigger. Same key + same hash + same
person → the first ids (`replayed: true`); otherwise 409 with nothing written. Concurrent double clicks wait on
`pg_advisory_xact_lock(project_create:<tenant>:<key>)` and replay. The legacy `/api/fpa/workspaces` create compares
the hash of the stored `wizard.request` the same way.

## 7. Deadlines (S04-R4-07)

Suggested dates: the template's `due_in_days` (+ review buffer on gates) in working days Monday–Friday from today;
**holidays are not considered** (no holiday calendar is connected) and the wizard says so. A chosen day becomes
`<day>T18:00` in the organisation's time zone (`profile.timezone`, else the Step 04 default `Asia/Dubai` for Qarnet,
`Europe/Amsterdam` for Cedarline, else UTC — never the browser's) → stored as an ISO instant with offset in
`setup._plan.steps[k].due_at`; the runtime stores it as `timestamptz`. Past dates and a date before the previous step
are hard conflicts; weekends are advisory.

## 8. Lifecycle and closure (S04-R4-06)

`service.lifecycle` from rows: `completed` only when `work_project.status = completed`, which only
`POST /projects/{id}/close` sets after the closure policy: every process terminal and none suspended, the W01
`budget_plan` **published**, no open post-gate review. Otherwise the precise state: `blocked` (suspended),
`awaiting_human_gate`, `postgate_agent_review`, `needs_rework`, `approved_pending_publish`, `active`,
`process_complete_pending` ("budget is draft, not published"), `ready_to_close`. Closing writes `project_closed` with
an outcome manifest (artifact ref, status, frozen hash, processes) and its hash; nothing is edited.

## 9. Audit-first completed view (S04-R4-12)

Completed → default tab **Audit & outcomes**, other tabs read-only. Only ledger events, decision records, gate reviews,
agent runs and plan rows are shown. Milestones (§2.4 of the spec) without a record say **Not recorded**;
publication without a `published_at` says **No publication recorded**; downstream handover always says **No downstream
usage recorded** (no consumer events exist). The chain is re-verified on read; a broken link marks events after it
`failed`. Export is labelled not available.

## 10. Known limitations — stated, not hidden

* **Parallel budget-owner submissions are unsupported (S04-R4-10).** The Work template validator rejects
  `PARALLEL_SPLIT`, `JOIN`, `SUBPROCESS`, `WAIT_EVENT` (`work/templates.py` `LATER`). W01 `collect` is one step owned
  by the FP&A analyst; individual BU owner tasks need a later, explicit runtime/subprocess design. Nothing here claims
  parallel collection.
* **No new workflow/BPMN library (S04-R4-11).** Reused: the Work runtime, `StageLine`, the shared glass `Dialog`.
  `@xyflow/react`, `@dnd-kit`, RJSF stay installed and unused by this slice; no dependency was added.
* AI task suggestions (prompt G) are **off**: `plan.ai_suggestions.available = false`; `create` refuses any
  `accepted_suggestions` (422 `INVALID_SUGGESTION`). The deterministic plan is complete without them.
* The time zone default is code (`service.DEFAULT_TZ`) until the organisation profile carries `timezone`.
* Old project page and `WorkspacePanel` deep links to `/dashboards/planning?tab=…` are kept but only reachable with
  `FF_LEGACY_FPA_UI=1` (S04-R4-13); the Project Space links no planning dashboard (none is built for P&P yet).
