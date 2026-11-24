# Target Processing — contract (Step 06)

Status: implemented on branch `feat/pp-targets` (13 Nov 2026), behind `FF_TARGETS_V1` (on by default).
Spec: `FRONTIER_FINANCE_STEP_06_TARGET_PROCESSING_SPEC_REVIEWED_v1.md`; engine-reuse prompt E (TargetPackage /
TargetVersion, Target Advisor). Test evidence: [TARGET_TEST_REPORT.md](TARGET_TEST_REPORT.md); per-slice and per-test
status: [TARGET_CLOSURE.md](TARGET_CLOSURE.md).

**Owner decision (13 Nov 2026) — overrides spec §12.1 ("W01 retains six business stages G1–G6"):** the target-setting
process has **three steps**, built from the specs, not the legacy six-stage W01 copy. The six-stage
`pp_w01_annual_budget` is removed from the module and retired on live organisations (§6). Budget submissions,
consolidation, approval and publication (Steps 07+) get their own process later; nothing here approves a budget.

A **target package** is the governed answer to *what the FY2027 targets are, on which accepted baseline, how they split
over the business units, and what exactly the Head of FP&A approved*. Every change is an immutable revision with a
canonical content hash; the G1 decision binds that hash.

## 1. The process — `pp_targets_fy` (`modules/budgeting_fpa/processes/PP_targets_fy.yaml`)

Module `budgeting_fpa` (data binding), `template_key: W01` (the annual budget cycle it opens), `artifact_kind:
target_package`, startable by the Head of FP&A and the FP&A analyst, offered by the canonical project wizard as
**"Annual budget — Set financial targets"** (default project name "Annual budget FY2027 — Set financial targets").
Only Work's supported step types are used (`work/templates.py SUPPORTED`).

| Stage | Steps (type) | Owner | Server checks |
|---|---|---|---|
| 1 Analyze performance & baseline | `baseline` HUMAN_FORM (form `targets-baseline`) → `baseline_check` SYSTEM_VALIDATE | FP&A analyst | form gate `tp_baseline_accepted`; checks `fpa_cutoff_closed`, `tp_baseline_accepted` |
| 2 Define financial targets | `define` HUMAN_FORM (form `targets-define`) → `targets_check` SYSTEM_VALIDATE | FP&A analyst | form gate `tp_package_submitted` (a checkbox alone never passes); checks `tp_package_submitted`, `tp_calendar_complete`, `tp_metrics_complete`, `tp_allocation_ties`, `tp_no_missing_as_zero` |
| 3 Review & approve targets | `approve` HUMAN_APPROVAL, gate **G1 "Financial targets approved"**, post-gate review required, rework → `define` | Head of FP&A, `exclude: submitters` | step gate `tp_candidate_exact`; G1 controls (all hard): `fpa_cutoff_closed`, `tp_baseline_accepted`, `tp_candidate_exact`, `tp_calendar_complete`, `tp_metrics_complete`, `tp_allocation_ties`, `tp_no_missing_as_zero`, `tp_approver_independent`, `tp_financial_validation_policy` |

Stage 1 reuses the Step 05 baseline package (prepare → certify → accept, `auto_ontology/server/baseline/`): the
certification and acceptance are the baseline service's own Work tasks (no duplicate template step). Routes at G1:
`approve` → END, `send_back` → `define` (rework).

## 2. Code

| Path | Role |
|---|---|
| `auto_ontology/server/targets/definitions.py` | Target catalog (aliases over registered metrics): `REV_FY`, `EBITDA_FY` (signed children), `OPEX_FY` (optional, positive spend), `CAPEX_FY`, `CASH_YE` (closing stock), `EBITDA_MARGIN` (derived, never set). Aggregation `SUM_FLOW` / `LAST_STOCK` / `WEIGHTED_RATIO`. |
| `targets/calc.py` | Pure `Decimal`: money to the cent (missing ≠ zero), Jan–Dec FY calendar with the bridge listed, comparisons (growth only on a positive full-year base; YTD never annual growth), margin from totals, allocation through `engine/budget.spread` (largest remainder, stable key order), controls TP-H01…H13 + advisories TP-A01…A04. |
| `targets/store.py` | Append-only tables in `platform_store` (§4). |
| `targets/service.py` | create, read, revisions, targets/allocation/assumption saves, scenario/optimization attach, rebase, calculate, submit-to-G1, the G1 candidate, decision guard and `on_g1_passed`, decision brief, audit, Project Space references, the Task Cockpit approval view. |
| `targets/checks.py` | The `tp_*` Work gate checks (hard, fail closed) and the G1 decision guard registration. |
| `targets/router.py` | `/api/targets/v1/*` (§3). |
| `targets/agent.py`, `modules/budgeting_fpa/prompts/ff_targets_*.md` | Step 06 prompts as drafts (§7). |
| `targets/flags.py` | `FF_TARGETS_V1`, `FF_TARGETS_REQUIRE_FINANCIAL_VALIDATION`, the policy hashed into every revision. |
| `widgets/providers/targets.py` | PLAN-01 Target Comparison, PLAN-04 Target Allocation. |
| `frontend/components/targets/TargetPanel.tsx`, `frontend/types/targets.ts` | Project Space card, Target Studio, G1 approval card, widget inspector. |
| `frontend/app/api/targets/[[...path]]/route.ts` | Next relay to the API. |
| `auto_ontology/server/projects/retire_pp_w01.py` | Retirement of the six-stage template (§6). |

Shared platform changes: `work/decisions.py` (`expected_candidate_hash` → 409 `STALE_CANDIDATE`; module decision
guards; acknowledgements and the confirmed hash in the decision manifest), `work/gate_review.py`
(`register_decision_guard`), `work/gates.py` (provider `targets.checks`), `work/router.py` (two optional body fields),
`work/templates.py` (`startable()` carries `template_key`), `work/permissions.py` (`fpa:target:prepare` for the analyst
and the Head), `fpa/controls.py` (candidate and on-passed delegate a `target_package`), `fpa/workspaces.py` (artifact
`target_package`, `PREFERRED = {"W01": "pp_targets_fy"}`, only human steps planned), `projects/service.py`
(deliverable, closure needs an approved target set, artifact references), `projects/setup.py` (publishes
`pp_targets_fy`), widget schema value class `APPROVED_TARGET`.

## 3. API (`/api/targets/v1`, organisation and person from the signed identity; bodies forbid extra fields)

| Method | Path | Notes |
|---|---|---|
| GET | `/state` · `/definitions?fiscal_year=` · `/latest` | flag and policy; catalog + allocation methods; newest approved else newest package the reader may see |
| GET | `/projects/{pid}` | Project Space card: package (if any), baseline gate, `can_create` |
| GET | `/projects/{pid}/activity` | the project's target ledger events |
| POST | `/packages` | `{project_id, idempotency_key}` — needs an accepted, current baseline (422 `NO_ACCEPTED_BASELINE`, 409 `STALE_BASELINE`); one package per project and FY (`existing: true`) |
| GET | `/packages/{id}` · `/revisions` · `/revisions/{n}` | latest view with comparisons, controls, actions; revision list; exact revision |
| POST | `/packages/{id}/targets:preview` · `targets:save` | `{expected_revision, targets:[{metric_id, value, rationale?, zero_reason?}], reason, idempotency_key}` |
| POST | `/packages/{id}/allocations:preview` · `allocations:save` | `{expected_revision, metric_id, method, weights?, amounts?, exclusions?, adjustment?, rationale?}` |
| POST | `/packages/{id}/assumptions:save` | typed DRIVER (unit required) / POLICY / NOTE; impact `NO_CAUSAL_MODEL` |
| POST | `/packages/{id}/calculate` | stores a calculation run on the latest revision (no new revision) |
| POST | `/packages/{id}/scenario:attach` · `optimization:attach` · `rebase` | a current what-if run of the same FY; an independently verified, fresh option; a newer accepted baseline |
| GET | `/packages/{id}/validation` · `/decision-brief` · `/audit` | latest controls; deterministic G1 brief; package events |
| POST | `/packages/{id}/submit-to-g1` | `{expected_revision, expected_content_hash, note, idempotency_key}` — re-runs the controls (424 `FINANCE_CONTROL_FAILED`), freezes the revision, submits the Work `define` step |
| GET | `/approvals/{work_item_id}` | Task Cockpit G1 card (`applies: false` for any other item) |
| GET | `/approved/{process_id}` | the G1-approved target set only after a passed G1 (409 `NOT_APPROVED`) |
| POST | `/agents/prompt-drafts` | administrators: the six Step 06 drafts |

There is **no approval endpoint**: G1 is `POST /api/work/items/{id}/decision` with `option_key`, `rationale`,
`expected_work_item_version`, **`expected_candidate_hash`** and **`acknowledgements`**. For the target G1's approving
route the guard requires the hash (428 `CANDIDATE_HASH_REQUIRED`), refuses a different one (409 `STALE_CANDIDATE`), an
approver who wrote or submitted any revision (403 `SEGREGATION_OF_DUTIES`) and missing acknowledgements (422
`QUALIFICATIONS_NOT_ACKNOWLEDGED`: `ytd_only_baseline`, `not_financially_validated`, `group_is_sum_of_entities`).
Sending back is always possible.

Errors (typed `detail.code`): `ACCESS_DENIED`, `SCOPE_GRANULARITY`, `NOT_FOUND`, `NOT_A_TARGET_PROJECT`,
`STALE_REVISION`, `IDEMPOTENCY_KEY_REUSED`, `SUBMITTED_LOCKED`, `APPROVED_IMMUTABLE`, `BASELINE_SUPERSEDED`,
`UNKNOWN_METRIC`, `DERIVED_METRIC`, `INVALID_AMOUNT`, `ZERO_NOT_ATTESTED`, `NON_ADDITIVE_ALLOCATION`,
`MIXED_SIGN_REFERENCE`, `ALLOCATION_DOES_NOT_TIE`, `INVALID_WEIGHT`, `UNKNOWN_SCOPE`, `MISSING_REFERENCE`,
`SCENARIO_STALE`, `SCENARIO_PERIOD_MISMATCH`, `OPTIMIZATION_NOT_VERIFIED`, `OPTIMIZATION_STALE`,
`WORK_ROUTE_CONFLICT`, `FINANCE_CONTROL_FAILED` (424), `NOT_APPROVED`, `NOT_ENABLED` (503),
`SOURCE_TEMPORARILY_UNAVAILABLE` (503).

## 4. Storage (`platform_store`, `CREATE TABLE IF NOT EXISTS`, tenant-keyed, append-only by trigger)

`fpa_target_package` (one per project+FY; pinned baseline at creation), `fpa_target_revision` (canonical content and
`content_hash`, baseline/calendar/scope/metric-set/policy hashes), `fpa_target_line` (normalised rows, key `(tenant,
revision, metric, scope_kind, entity, bu, period)`, `numeric(18,2)`, `MISSING` ≠ zero), `fpa_target_calc_run`,
`fpa_target_decision` (`SUBMITTED_TO_G1`, `APPROVED_FOR_BUDGET_SUBMISSIONS`; one per kind per revision),
`fpa_target_approval_link` (revision ↔ Work decision, gate review, manifest hash, decider), `fpa_target_request`
(idempotency). No Alembic revision; the legacy `fpa_target` is neither read as truth nor written.

**Content hash** = canonical JSON (sorted keys, Decimals as strings) over tenant, package, revision number, project,
process, template version, FY, currency, calendar, baseline reference (id, hash, use class, accepted decision, source
hash, missing months), bridge, scope, metric-set hash, policy (+hash), targets, allocations, assumptions, scenario and
optimization references, conditions. No clock, no actor, no display state.

**Status** (derived, never by updating a row): `DRAFT` → `CALCULATED` (hard failures) / `READY_FOR_REVIEW` →
`SUBMITTED_TO_G1` → `APPROVED_FOR_BUDGET_SUBMISSIONS`; `RETURNED_FOR_REWORK` (Work entered `define` again after the
submission: G1 or post-gate send-back), `SUPERSEDED` (a later revision), `STALE` (the pinned baseline is no longer the
accepted, current one — rebase). Saves are refused while a revision is with G1 (`SUBMITTED_LOCKED`) and after approval
(`APPROVED_IMMUTABLE`).

## 5. Figures, allocation, controls

* Calendar: reported target months exactly Jan–Dec FY; calculation window cutoff+1 … Dec FY; Qarnet bridge Nov–Dec
  2026 listed in `bridge_ref` (`NOT_MODELLED`), never filled.
* Comparisons per target: FY-1 approved budget (full year; growth if positive), FY-2 actual (full year from the
  accepted baseline's `prior_fy`; growth if positive), FY-1 YTD actual (context only, `comparable_as_annual: false`),
  FY-1 full year (`DATA_MISSING` while no outlook is released), earlier FY draft targets (`REFERENCE`, the legacy five
  EBITDA targets read only). Closing cash vs the cash position at the cutoff (difference, no growth). CAPEX: no
  certifiable prior figure (`DATA_MISSING`). EBITDA margin = EBITDA ÷ revenue from totals.
* Allocation (additive flows only): `PRIOR_YTD_SHARE` (shares of the closed YTD actuals per unit; a unit with postings
  but none on a line has a source-attested zero; mixed signs refused), `EQUAL`, `MANUAL_WEIGHTS` (sum exactly 1),
  `MANUAL_AMOUNTS` (signed for EBITDA; must tie exactly). Eligible units are server-derived from the package's entities;
  exclusions need a reason; a group adjustment needs a reason and a source; no plug is ever added. A changed group
  target leaves the earlier allocation stale until allocated again (TP-H08).
* Controls: TP-H01 baseline accepted and current; H02 scope; H03 cutoff closed, FY has no closed month; H04 calendar;
  H05 definitions/units/currency; H06 unique units (group = sum of legal entities, no eliminations); H07 mandatory
  targets (revenue, EBITDA, closing cash, CAPEX); H08 allocation ties; H09 content hash; H10 financial feasibility —
  hard only when `FF_TARGETS_REQUIRE_FINANCIAL_VALIDATION=1`, else advisory; H11 no missing as zero; H12 SoD (at G1);
  H13 attached scenario/optimization current. Advisory: A01 YTD-only baseline, A02 growth band vs prior budget (25%),
  A03 manual/equal allocations, A04 assumptions without engine link.
* Financial evaluation: `FINANCIALLY_VERIFIED` only with an attached, current scenario run covering all twelve FY
  months with valid engine checks; otherwise `NOT_FULLY_MODELLED` (Qarnet: the FY2027 simulation covers Jan–Oct 2027,
  10 of 12 months) or `SIMULATION_UNAVAILABLE` (no simulation baseline frozen). With the policy flag off (default) a
  package may go to G1 with that stated as a condition the Head acknowledges.

## 6. Retirement of `pp_w01_annual_budget` (live organisations; not run by this branch)

`auto_ontology/server/projects/retire_pp_w01.py`, same pattern as `fpa/retire_legacy.py`:

```
uv run python -m auto_ontology.server.projects.retire_pp_w01 plan    <tenant>
uv run python -m auto_ontology.server.projects.retire_pp_w01 retire  <tenant> [<admin user id>] "<reason ≥10 chars>"
uv run python -m auto_ontology.server.projects.retire_pp_w01 restore <tenant> [<admin user id>] "<reason>" [<run id>]
```

Retire: `templates.retire` (Work), running processes → `cancelled`, their open items and the open items of their
projects → `CANCELED`, their FP&A workspaces and ProjectSpaces → `retired`, ledger events `work_item_canceled`,
`process_cancelled`, `pp_w01_retired`; the exact prior state in `fpa_pp_w01_retirement` (append-only). Restore puts
every row back (`pp_w01_restored`). Needs `process:publish` (an organisation administrator). Qarnet's project on it is
pr-00018.

Setup of the new template on an organisation (idempotent, Work's own adopt → publish, audited):
`uv run python -m auto_ontology.server.projects.setup <tenant> <admin user id>` (or `POST /api/projects/setup/templates`).

## 7. Agents and prompts

`POST /api/targets/v1/agents/prompt-drafts` (administrators) drafts: the reviewed §10.3 Target Advisor text as a new
draft revision of `budgeting_fpa/ff_target_advisor` (agent `ff.fpa.target_advisor`, status `draft`), and
`ff_targets_allocation_challenge`, `ff_targets_strategy_challenge`, `ff_targets_g1_decision_preparer`,
`ff_targets_g1_final_review`, `ff_targets_handover` (§10.4–10.8; the G1 texts name the 3-step process). Activation
stays with the prompt library (evaluation, four eyes). Tool policy: `targets.definitions/package/validation/
decision_brief`, `baseline.metrics`, `fpa.scenario_preview`, `work.get_allowed_routes`, `agent.output_proposal`; no
approve/save/submit tool; `data.sql_read` excluded and `text_sql_policy.require("agent_task")` refuses. The G1 brief in
this slice is deterministic (`recommendation: null`); no model runs at runtime here.

## 8. Widgets and UI

* PLAN-01 Target Comparison (bars; filter `comparison` budget|prior_year; inspector `target_inspector`) and PLAN-04
  Target Allocation (bars; filter `kpi` revenue|ebitda|capex; inspector `allocation_inspector`) — published, provider
  kind `derived_server_result`, value class `DRAFT` (proposed) or `APPROVED_TARGET` (G1), YTD/bridge/financial
  qualifications as limitations, scope re-checked on every read (BU-only reader: ACCESS_DENIED).
* Project Space → Overview → **Financial targets FY2027** card (target-setting projects): status, "Set financial
  targets" (preparers, once the baseline is accepted), "Open target studio".
* Target Studio (centered glass Dialog): Targets · Allocation · Assumptions · Controls & evidence · Revisions & G1.
* Task Cockpit: the G1 approval card (exact revision and hash, headline targets with their basis, findings, blockers,
  acknowledgements, rationale, the template's two routes).

## 9. Not built here (see closure)

Ontology links, event-driven widget refresh, `fpa_target` compatibility projection and the BU-owner handover tasks
(P9; now the Step 07 process `pp_budget_submissions_fy`, docs/budget/), Target Studio placement under a Planning dashboard route (the studio opens from the project and
the widget pop-ups), live-model prompt evaluations, statements-engine evaluation of the targets themselves (the
engine evaluates attached scenario runs), consolidation with eliminations, multi-currency.
