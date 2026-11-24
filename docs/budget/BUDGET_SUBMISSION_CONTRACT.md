# Budget Development & Submission — contract (Step 07)

Status: implemented on branch `feat/pp-budget` (13 Nov 2026), behind `FF_BUDGET_SUBMISSIONS_V1` (on by default).
Spec: `FRONTIER_FINANCE_STEP_07_BUDGET_DEVELOPMENT_SUBMISSION_PROCESSING_SPEC_REVIEWED_v1.md` (§3–§10).
Test evidence: [BUDGET_SUBMISSION_TEST_REPORT.md](BUDGET_SUBMISSION_TEST_REPORT.md); per-slice status and what is not
built: [BUDGET_SUBMISSION_CLOSURE.md](BUDGET_SUBMISSION_CLOSURE.md).

**Owner decisions (13 Nov 2026):** Planning & Performance is rebuilt from the specs one process at a time. Step 07 has
its **own process template** `pp_budget_submissions_fy` (key `W01S`), modelled on spec §3.1 — never a copy of the
legacy W01–W07. It starts only from an **approved target set** (Step 06: a target revision
`APPROVED_FOR_BUDGET_SUBMISSIONS` after a passed G1 and its post-gate review). The wizard offers it as a separate
project type next to `pp_targets_fy` (W01), which stays.

A **budget cycle** is the governed answer to *which business units have prepared a valid budget against their
approved targets, which were accepted or individually waived (G2), and whether exactly that consolidated draft is
arithmetically and financially consistent (G3)*. Its outcome is a **reconciled draft** for the G4 challenge round —
never an approved or published budget (G5/G6 are a later process).

## 1. The process — `pp_budget_submissions_fy` (`modules/budgeting_fpa/processes/PP_budget_submissions_fy.yaml`)

Module `budgeting_fpa`, `template_key: W01S`, `artifact_kind: budget_cycle`, startable by the Head of FP&A and the
FP&A analyst, offered by the canonical wizard as **"Annual budget — Budget submissions"** (default name "Annual budget
FY2027 — Budget submissions"). Only Work's supported step types (`work/templates.py SUPPORTED`).

| Stage (spec §3.1) | Steps (type) | Owner | Server checks |
|---|---|---|---|
| Open the budget cycle (BD-01…04) | `open` HUMAN_FORM (`budget-open`) → `open_check` SYSTEM_VALIDATE | FP&A analyst | form gate `bs_cycle_open`; checks `bs_cycle_open`, `bs_targetset_approved`, `bs_calendar_complete`, `bs_owner_coverage` |
| Collect & review submissions (BD-05…13) | `collect` HUMAN_FORM (`budget-collect`) → `collect_check` SYSTEM_VALIDATE | FP&A analyst | form gate `bs_g2_manifest_frozen`; checks `bs_g2_manifest_frozen`, `bs_submission_coverage`, `bs_submission_hashes`, `bs_review_independence`, `bs_exception_policy` |
| G2 · Accept submissions (BD-14/15) | `g2` HUMAN_APPROVAL, gate **G2 "Budget submissions accepted"**, post-gate review required | Head of FP&A, `exclude: submitters` | hard controls `bs_targetset_approved`, `bs_owner_coverage`, `bs_submission_coverage`, `bs_submission_hashes`, `bs_review_independence`, `bs_exception_policy`, `bs_g2_candidate_exact`, `bs_g2_decider_independent`; routes `approve_submissions` → calculate, `send_back` → collect |
| Calculate & reconcile (BD-16…18) | `calculate` HUMAN_FORM (`budget-calculate`) → `calculate_check` SYSTEM_VALIDATE | FP&A analyst | form gate `bs_g3_run_current`; checks `bs_g3_run_current`, `bs_g3_full_calendar`, `bs_g3_account_hierarchy`, `bs_g3_line_arithmetic_tie`, `bs_g3_consolidation` |
| G3 · Financial consistency (BD-19/20) | `g3` HUMAN_APPROVAL, gate **G3 "Reconciled budget draft"**, post-gate review required, `independent_signoff` | Financial controller, `exclude: submitters` | hard controls `bs_g3_run_current`, `bs_g3_target_version_current`, `bs_g3_full_calendar`, `bs_g3_account_hierarchy`, `bs_g3_line_arithmetic_tie`, `bs_g3_consolidation`, `bs_g3_finance_input_binding`, `bs_g3_no_unauthorized_waiver`, `bs_g3_scope_coverage`, `bs_g3_controller_independent`; routes `confirm` → END, `send_back` → calculate |

The per-unit budget tasks are **Work items** (one per business unit, `work_item.impact.budget_cycle/budget_unit`,
`source_id budget:<cycle>:<bu>`), not a parallel process step (spec BD-P12/BD-R21). The approval steps carry no
step-level gate (a send-back is always possible); the approving routes are guarded by the module's decision guard.

## 2. Code

| Path | Role |
|---|---|
| `auto_ontology/server/budget/calc.py` | Pure `Decimal`: FY calendar (Jan–Dec, bridge listed apart), line-change validation against the registries, the engine's exact spread (`engine/budget.spread`), P&L summaries (§5.1), gaps (§5.3) with an engine cross-check (`reconcile_targets`), unit validation BV-H01…H06 + advisories, the G2 completion manifest, the G3 tie-outs. |
| `budget/store.py` | Append-only `finance_budget_*` tables in `platform_store` (§4). |
| `budget/service.py` | open cycle (tasks), owner writes (lines batch, spread, submit), FP&A review, exceptions, G2 manifest, G3 calculation, gate candidate, decision guard, `on_gate_passed`, views (cycle, submission editor, project card, task routing, approval card, reconciliation, audit), Project Space references. |
| `budget/checks.py` | The `bs_*` Work gate checks (hard, fail closed) and the G2/G3 decision guard registration. |
| `budget/router.py` | `/api/budget/v1/*` (§3). |
| `budget/agent.py`, `modules/budgeting_fpa/prompts/ff_budget_*.md` | The six Step 07 prompts as drafts (§7). |
| `budget/flags.py` | `FF_BUDGET_SUBMISSIONS_V1`, `FF_BUDGET_REQUIRE_THREE_STATEMENTS`, `FF_BUDGET_G3_STRICT_INDEPENDENCE`; the policy hashed into each cycle. |
| `widgets/providers/budget.py` | PLAN-05, PLAN-08, PLAN-09, CTRL-04 (§8). |
| `frontend/components/budget/BudgetPanel.tsx`, `frontend/types/budget.ts` | Project Space card, budget cycle pop-up, Budget Editor, Task Cockpit cards (unit task, cycle, G2/G3 approval), widget inspector. |
| `frontend/app/api/budget/[[...path]]/route.ts` | Next relay to the API. |

Shared platform changes: `work/permissions.py` (budget grants, §5), `work/gates.py` (provider `budget.checks`),
`fpa/controls.py` (candidate and on-passed delegate a `budget_cycle`), `fpa/workspaces.py` (key `W01S`, artifact
`budget_cycle`, its status), `projects/service.py` (`CANONICAL` W01/W01S, deliverable, wizard blocker without an
approved target set, closure needs a reconciled draft, artifact references), `projects/setup.py` (publishes both
templates), `widgets/providers/__init__.py`, `widgets/validators.py`, `widgets/templates/{canonical,reserved}.yaml`
(PLAN-05 left the reserved catalog), `__main__.py` (router), frontend `WorkFocus.tsx`, `ProjectSpace.tsx`,
`ProjectWizard.tsx`, `projects/api.ts`, `optimization/InspectorExtra.tsx`.

## 3. API (`/api/budget/v1`, organisation and person from the signed identity; bodies forbid extra fields)

| Method | Path | Notes |
|---|---|---|
| GET | `/state` · `/latest` | flags; the latest cycle the reader may see (null otherwise, no existence disclosure) |
| GET | `/projects/{pid}` | Project Space card: cycle summary (group readers) or the reader's own unit task; the target-set gate; `can_open` |
| GET | `/tasks/{work_item_id}` | which budget card a Task Cockpit item shows (`submission` / `cycle` / `approval`, else `applies: false`) |
| GET | `/approvals/{work_item_id}` | G2/G3 card: candidate and hash, four headline figures, controls, findings, routes from the template, acknowledgements |
| POST | `/cycles` | `{project_id, idempotency_key}` — needs an approved target set for the FY (423 `NO_APPROVED_TARGET`), an owner for every unit (409 `UNASSIGNED_BU`); once per process (`existing: true`); submits the `open` step when the caller owns it |
| GET | `/cycles/{id}` · `/reconciliation` · `/audit` | group readers only (403 for a unit-only scope) |
| POST | `/cycles/{id}/exceptions` | `{bu_id, reason_code, detail, evidence_refs?}` — one unit; an `amount` is refused (422 `NO_REPLACEMENT_AMOUNT`) |
| POST | `/cycles/{id}/exceptions/{eid}/decision` | `{decision: approve\|reject, reason}` — Head of FP&A, never the proposer (403 `SEGREGATION_OF_DUTIES`); hard reasons never approved (422 `HARD_CONTROL_NOT_WAIVABLE`) |
| POST | `/cycles/{id}/g2:prepare` | freezes the completion manifest (409 `BLOCKED_INCOMPLETE` with the manifest when incomplete), submits `collect` |
| POST | `/cycles/{id}/calculations` | the G3 run on exactly the G2-accepted manifest (423 before G2); hard failures → stored, 424 `HARD_CONTROL_FAILED`; else submits `calculate` |
| GET | `/submissions/{id}[?revision=n]` | Budget Editor: the owner (own unit) or a group reader; anyone else 404 |
| POST | `/submissions/{id}/lines:batch` | `{expected_revision, changes:[{cost_center_id, account_id, period, amount\|null}], reason, idempotency_key}` — atomic; 428 without `expected_revision`, 409 `STALE_REVISION`, 409 `SUBMITTED_LOCKED` / `ACCEPTED_IMMUTABLE`, 422 `SCOPE_CONFLICT` / `INVALID_ACCOUNT_PERIOD` / `UNSUPPORTED_SIGN` / `INVALID_AMOUNT` / `DUPLICATE_LINE` |
| POST | `/submissions/{id}/spread:preview` · `spread:apply` | `{cost_center_id, account_id, annual_amount, method: even\|weights, weights?}` — 12 months summing to the annual amount to the cent; apply = a lines batch |
| POST | `/submissions/{id}:submit` | `{expected_revision, expected_content_hash, rationale, idempotency_key}` — owner only; every hard validation must pass (422 `HARD_CONTROL_FAILED`) |
| POST | `/submissions/{id}:review` | `{decision: accept\|return\|request_evidence, expected_content_hash, reason}` — `budget:submission:review`, never the owner, an author or the submitter (403 `SEGREGATION_OF_DUTIES`) |
| POST | `/agents/prompt-drafts` | administrators: the six Step 07 drafts |

There is **no approval endpoint**: G2 and G3 are `POST /api/work/items/{id}/decision` with `option_key`, `rationale`,
`expected_work_item_version`, **`expected_candidate_hash`** and **`acknowledgements`**. For the approving routes the
guard requires the hash (428 `CANDIDATE_HASH_REQUIRED`), refuses a different one or one that no longer re-derives from
the rows (409 `STALE_CANDIDATE`), refuses a G2 decider who reviewed/submitted/owns a submission and a G3 controller who
reviewed or decided G2 (403 `SEGREGATION_OF_DUTIES`), a G3 run with hard failures (422) and missing acknowledgements
(422 `QUALIFICATIONS_NOT_ACKNOWLEDGED`: G2 `waived_units`, `gaps_to_target`; G3 `three_statements_not_verified`,
`controller_prepared_unit`, `draft_not_approved_budget`). Sending back is always possible. Errors carry `detail.code`
and a sentence; `NOT_ENABLED` 503, `SOURCE_UNAVAILABLE` 503.

## 4. Storage (`platform_store`, `CREATE TABLE IF NOT EXISTS`, tenant-keyed, append-only by trigger)

`finance_budget_cycle` (one per process; target package/revision/hash/decision, baseline, policy hash, content and
`content_hash`), `finance_budget_submission` (one per cycle and unit; owner, Work item), `finance_budget_revision`
(content, `content_hash`, `line_set_hash`), `finance_budget_line` (grain `(tenant, revision, cost centre, account,
period)`, entity/unit/line derived server-side, `numeric(18,2)`), `finance_budget_review` (SUBMITTED / ACCEPTED /
RETURNED / EVIDENCE_REQUESTED, once per kind per revision), `finance_budget_exception` + `_exception_decision`,
`finance_budget_g2_manifest`, `finance_budget_run`, `finance_budget_gate` (G2_ACCEPTED / RECONCILED_DRAFT bound to the
Work decision, the gate review and the candidate hash), `finance_budget_request` (idempotency). No Alembic revision.
The legacy `fpa_plan` / `fpa_budget_line` / `fpa_submission` / `fpa_target` are neither read as truth nor written.

**States are derived, never updated.** Unit: `NOT_STARTED` → `IN_PROGRESS` / `READY_TO_SUBMIT` → `SUBMITTED` →
`ACCEPTED`; `RETURNED` (a new revision follows; the old stays readable); `WAIVED_WITH_AUTHORIZED_EXCEPTION` (a valid,
approved, unexpired exception; never `ACCEPTED`). Cycle: `SUBMISSIONS_COLLECTING` → `G2_REVIEW` (a current frozen
manifest) → `G2_ACCEPTED` → `G3_REVIEW` (a submitted run) → `RECONCILED_DRAFT`. Work items follow (`IN_PROGRESS`,
`IN_REVIEW`, `COMPLETED`, back to `READY` on a return).

**Hashes.** Revision `content_hash` = canonical JSON of the revision content (cycle, unit, FY periods, target-set hash,
baseline, owner, lines, line-set hash). G2 candidate = the manifest's hash (expected, accepted with revision and
line-set hashes and reviewer, waived with exception and decision, target and cycle and policy hashes). G3 candidate =
hash of (manifest hash, accepted revisions and line sets, waivers, target hash, cycle hash, policy hash); the run also
stores `input_hash` and `result_hash`. The post-gate review re-resolves the candidate (`fpa/controls.candidate` →
`budget.service.candidate`): G2 phase until a `G2_ACCEPTED` row exists, then the G3 run on exactly that manifest — so
the review resolves the exact decided hash.

## 5. Authority (spec §7.4)

`budget_owner`: `budget:submission:edit`, `budget:submission:submit`, `budget:exception:propose` — and only on the unit
they are the ERP-named owner of (server-derived; client owner fields are not accepted). `fpa_analyst`:
`budget:cycle:prepare`, `budget:submission:review`, `budget:exception:propose`, `budget:calculation:run`. `head_fpa`:
prepare, propose, `budget:exception:decide`, calculation. `financial_controller`: `budget:calculation:run` (reads;
the run itself is the analyst's step). Reading needs `fpa:read`; cycle-level views need a scope over every entity of
the cycle. A reviewer is never the owner, an author or the submitter; the G2 decider never reviewed/submitted/owns; the
G3 controller never reviewed or decided G2; a controller who submitted a unit acknowledges it (hard with
`FF_BUDGET_G3_STRICT_INDEPENDENCE=1`).

## 6. Figures

* Calendar: budget months exactly Jan–Dec FY; bridge months (Qarnet Nov–Dec 2026) listed, never budgeted or summed.
* Lines: P&L accounts on the unit lines revenue, cost of sales, personnel, other operating costs, depreciation
  (interest and tax are group lines); revenue ≥ 0, costs ≤ 0; every line with a value needs all 12 months (an explicit
  zero counts, missing ≠ zero); periods outside the FY (closed or bridge) are refused.
* Spread: the engine's largest-remainder spread, re-checked in Decimal (Σ months = annual to the cent, no plug).
* Gaps: per unit and target metric (REV_FY, EBITDA_FY from the approved allocation), `gap = bottom-up − target`;
  ON_TARGET within the policy materiality (5 %); no submission → no gap (None); CAPEX targets shown, not compared (no
  CAPEX schedule collected in this release). G3 keeps the submitted-scope comparison apart from targets without a
  submission.
* G3 run: unique leaf grain, tie-outs account → unit → entity → group and per unit to the cent, monthly P&L, full FY,
  no closed month, waivers valid, engine parity of the gaps. Balance sheet and cash flow: `UNVERIFIABLE` (no published
  budget-to-driver mapping) — `budget_g3_finance_input_binding` is `NOT_APPLICABLE` with the reason (never PASS), hard
  FAIL when `FF_BUDGET_REQUIRE_THREE_STATEMENTS=1`. Run status `CALCULATED_WITH_LIMITATIONS` or `FAILED`; never
  `VERIFIED`. The working forecast is never read.

## 7. Agents and prompts

`POST /api/budget/v1/agents/prompt-drafts` (administrators) drafts `budgeting_fpa/ff_budget_owner_guide`,
`ff_budget_submission_challenger`, `ff_budget_g2_preparer`, `ff_budget_g3_finance_narrator`, `ff_budget_g3_work_preparer`,
`ff_budget_g3_final_review` (spec §9.3–9.8 text). Activation stays with the prompt library. Tool policy: read and
propose only (`budget.cycle/submission/reconciliation/spread_preview/approval_view`, `targets.package`,
`work.get_allowed_routes`, `agent.output_proposal`); forbidden: every budget writer, `work.decide`, `data.sql_read`.
`text_sql_policy.require("agent_task")` refuses. No model runs at runtime in this slice; the G2/G3 briefs are
deterministic (`recommendation: null`).

## 8. Widgets and UI

* PLAN-05 Submission Gap (bars; filter `kpi` ebitda|revenue), PLAN-08 Budget vs Approved Targets (bars; G3 run),
  PLAN-09 Monthly Budget Phasing (bars; filter `kpi`), CTRL-04 Budget Validation (table) — published, provider kind
  `derived_server_result`, inspector `budget_inspector` (the budget cycle pop-up). Value classes DRAFT (budget),
  APPROVED_TARGET (targets), CALCULATED (controls). Scope re-checked on every read: a unit-only reader gets
  ACCESS_DENIED with no figure.
* Project Space → Overview → **Budget submissions FY2027** card (budget projects; the baseline card is not shown there):
  status and counts, "Open the budget cycle" (analyst, once a target set is approved), "Open budget cycle", "Open my
  budget" for a unit owner.
* Budget cycle (centered glass Dialog): Business units · Exceptions · G2 & G3.
* Budget Editor (centered glass Dialog): four headline figures, Budget lines (12-month grid, add a line by annual amount
  spread Jan–Dec), Checks & submit (owner submit with rationale; FP&A accept / return / request evidence), Revisions.
* Task Cockpit: the unit task opens the Budget Editor; the analyst's steps open the budget cycle; G2/G3 approval card
  (exact hash, headline figures, controls, findings, acknowledgements, rationale, the template's routes); the
  post-gate result is handled by the existing `FinalReviewCard`.

## 9. Publishing the template on an organisation

`uv run python -m auto_ontology.server.projects.setup <tenant> <admin user id>` (idempotent; publishes every
`PP_TEMPLATES` entry the organisation does not have active: `pp_targets_fy` and `pp_budget_submissions_fy`), or
`POST /api/projects/setup/templates` as an administrator.
