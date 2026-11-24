# Decision Optimization Engine — implementation contract (spec 02)

Status: 13 Nov 2026, branch `feat/pp-optimization` (from `feat/pp-w01` `10fdb987`). Implements the P0 slices O1–O6 of
`FRONTIER_FINANCE_DECISION_OPTIMIZATION_ENGINE_SPEC_02_REVIEWED_v1.md` as far as the closure table says
([OPTIMIZATION_CLOSURE.md](OPTIMIZATION_CLOSURE.md)); commands and counts: [OPTIMIZATION_TEST_REPORT.md](OPTIMIZATION_TEST_REPORT.md).

**An optimization result is a proposal.** Every option carries `is_official: false`; nothing here writes actuals, plan
values, approved targets, budgets or forecasts. The P0 capability is a **bounded liquidity decision**: keep every
entity at or above its cash floor (and the group facility within its cap) with two levers — capex deferral and
discretionary opex reduction — on a pinned baseline. It is not a universal optimizer.

## 1. Where it lives

| Part | Path | Role |
|---|---|---|
| Kernel (hardened, reused) | `modules/budgeting_fpa/engine/optimize.py` | Finite-difference LP surrogate on the three-statement engine, HiGHS via scipy, engine re-run, truthful statuses |
| Registry | `auto_ontology/server/optimization/registry.py` | Objectives, levers, constraints with maturity (P0 offered, P1 `NOT_ENABLED` with its gate) |
| Eligibility register | `auto_ontology/server/optimization/eligibility.py` | Approved discretionary / deferrable amounts per entity and months, four-eyes |
| Façade | `auto_ontology/server/optimization/service.py` | Validation, immutable problem revisions, bounded solves with alternatives, reads, Work hand-over, decision |
| Verifier | `auto_ontology/server/optimization/verifier.py` | Independent rebuild + engine re-run + control table + receipt |
| Agent pack, prompts | `auto_ontology/server/optimization/agent.py`, `modules/budgeting_fpa/prompts/ff_optimization_*.md` | Deterministic advisor pack (no model); three spec prompts as draft revisions |
| API | `auto_ontology/server/optimization/router.py` | `/api/optimization/v1/*` (organisation scope dependency) |
| Browser relay | `frontend/app/api/optimization/[[...path]]/route.ts` | Next route relaying `/api/optimization/*` to the API (without it every call is a 404 in the browser) |
| Store | `auto_ontology/server/optimization/store.py` | Additive, append-only platform-store tables (no Alembic) |
| Flags | `auto_ontology/server/optimization/flags.py` | `FF_OPTIMIZATION_{V1,SOLVE,SUBMIT,WIDGETS}_ENABLED`, P1 switches off |
| Widgets | `auto_ontology/server/widgets/providers/optimization.py`, `widgets/templates/canonical.yaml` | OPT-01…OPT-05, AIOPT-01 |
| UI | `frontend/components/optimization/{OptimizationPanel,InspectorExtra}.tsx`, `frontend/types/optimization.ts` | Optimization Inspector in the widget pop-up |
| Legacy compatibility | `auto_ontology/server/fpa/scenarios.py::optimise`, `POST /api/fpa/scenarios/optimize` | Same kernel; needs `fpa:optimization:solve`, explicit entities, group scope; `decision_eligible: false` |

## 2. Kernel semantics (slice O1, spec §1.3)

| Risk | Rule now in `optimize.py` |
|---|---|
| OPT-R01 | every lever names `entities`; no all-entities default (`SCOPE_REQUIRED`); an eligibility row of an entity outside the lever is `SCOPE_DENIED` |
| OPT-R02 | `mode` required; `defer` moves every unit to `period + defer_months`; a destination after the last modelled month is refused (`DEFERRED_OUTSIDE_HORIZON`) — never silently dropped; `apply_levers` refuses it again |
| OPT-R03 | `cancel` needs `cancellation_authorized: true` (`CANCEL_NOT_AUTHORIZED`); the governed service does not offer it (P1 flag) |
| OPT-R04 | `opex_cut` needs `max_cut` (the evidenced discretionary amount per entity-month); a bare `max_cut_pct` is `UNVERIFIED_LEVER_ELIGIBILITY` |
| OPT-R05 | caller EBITDA coefficients refused (`UNAPPROVED_COEFFICIENTS`); `min_ebitda_disruption` measures |ΔEBITDA| over the reporting months on the engine; the reported objective is recomputed from the re-run |
| OPT-R06/R07 | `solver_status` (`OPTIMAL_SURROGATE`, `INFEASIBLE_SURROGATE`, `TIME_LIMIT`, `UNBOUNDED`, `ERROR`, `CANCELED`), `verification_status`, `optimality_claim` (`SURROGATE_OPTIMUM_FINANCE_VERIFIED` at best, never global), `outcome` (`VERIFIED_FEASIBLE`, `NO_ACTION_REQUIRED`, `NO_FEASIBLE_IN_SURROGATE` "not a proof that no plan exists", `NO_VERIFIED_CANDIDATE`) |
| OPT-R08 | ≤ `MAX_LEVERS` (600) lever values, ≤ `max_evaluations` (5,000) engine runs per solve, wall-clock checked inside the finite-difference loop, `cancel` callable |
| OPT-R14 | `solver_build` (scipy, numpy, HiGHS-as-bundled, python, platform) on every result |
| OPT-R15 | a time limit / evaluation limit / cancellation returns `NO_VERIFIED_CANDIDATE` and `verified_incumbent: null` (no unverified incumbent) |
| OPT-R16 | a base that already satisfies every constraint returns `NO_ACTION_REQUIRED` with no lever and no saving (except for `max_net_cash_end`, which asks for more) |
| near-miss | when a re-run misses the floor, the surrogate's floors are tightened by the observed miss before re-linearising; the true floor stays the test (disclosed in the explanation) |

Objectives: `min_intervention_amount` (alias `min_intervention`; a weighted quantity of currency units moved, **not**
an economic cost), `min_ebitda_disruption` (alias `min_ebitda_loss`), `max_net_cash_end` (group cash − facility at
the last modelled month). The LP's own figure is reported beside the verified one (`objective_parity`).

## 3. Baseline, horizon and source data (spec §4)

- A problem names `baseline_id` **and** `expected_base_hash` (`BASELINE_REQUIRED` otherwise). The input is the
  baseline's frozen engine input (`fpa_simulation_baseline.engine_input`, hash re-checked), optionally with a pinned
  scenario revision's deltas (`scenario_ref {scenario_id, revision}`; a revision of another baseline is 409
  `NOT_COMPARABLE`). Never the working plan.
- **Qarnet today:** baseline `QUALIFIED`, basis `QUALIFIED_PLANNING_BRIDGE`, calculated 2026-11 … 2027-10 (12 months),
  FY2027 covered Jan–Oct (10 of 12), Nov–Dec 2027 unavailable. The validation therefore says: blocker
  `BLOCKED_MISSING_BRIDGE` unless the person confirms a provisional experiment (`accept_provisional_bridge`), then
  warning `PROVISIONAL_BRIDGE_NOT_OFFICIAL` and the label "Conditional — provisional bridge"; warning
  `FY_PARTIAL_COVERAGE`; constraints checked through Oct 2027; the cash objective read at Oct 2027; nothing
  extrapolated. Levers move FY reported months only (Jan–Oct 2027; never closed or bridge months: `OUT_OF_HORIZON`).
  A capex deferral is offered only for months whose destination is inside the modelled months (default periods are
  limited with warning `DEFERRAL_MONTHS_LIMITED`; explicit later months are a blocker `DEFERRED_OUTSIDE_HORIZON`).
- Group figures are the sum of the entities (no intercompany eliminations in the fixture): `GROUP_NOT_CERTIFIED`;
  the verifier's `FIN_GROUP_CONSOLIDATION` reads `NOT_CERTIFIED` (never PASS); no option can be official.
- Covenant: Qarnet configures net debt / EBITDA ≤ 2.5, evaluated by `scenario.evaluate_constraints`; without a limit it
  reads `NOT_SET`, never PASS.
- Units: everything in the reporting currency's base units; tolerances in base units (0.01) and relative (1e-6); the
  UI formats only.

## 4. Lever eligibility register (OPT-R04, §8.1)

`fpa_opt_eligibility` rows: PROPOSE (`fpa:optimization:lever:propose` — analyst, Head of FP&A, budget owner with an
entity scope), APPROVE / REVOKE (`fpa:optimization:lever:approve` — Financial Controller; never the proposer:
`SEGREGATION_OF_DUTIES`; overlapping approved months: `OVERLAP`). A record: lever kind, entity, month range,
`max_amount_per_month` and/or `max_share_pct` of the planned value, basis (`DISCRETIONARY_UNCOMMITTED` for opex,
`CONTRACTUALLY_DEFERRABLE` for capex), label, evidence reference, reason. The register's version (hash of the approved
records) is pinned in each problem revision; a change makes runs on the old version `STALE_SOURCE_VERSION`. Entity-
months without an approved record never move (`UNVERIFIED_LEVER_ELIGIBILITY`: warning when some remain, blocker when
none). Evidence text is data: it never changes a constraint (OPT-050 test).

## 5. Problem, run and candidates (O2–O4)

`POST /problems/validate` (pure) → `POST /problems` (revision 1, only when not BLOCKED) → `POST
/problems/{id}/revisions` (`expected_revision`, 409 `REVISION_CONFLICT`) → `POST /problems/{id}/revisions/{rev}/runs`.

A solve re-checks at execution: permission, group scope, baseline staleness and hash, eligibility version (409
`STALE_SOURCE_VERSION`), the hourly quota (30 runs per organisation, 429 `QUOTA_EXCEEDED`) and one solve per
organisation at a time (429 `BUSY`). It runs the problem's objective and — by default — the two other P0 objectives on
the same frozen input, sharing the finite-difference linearisation. Candidates:

| Key | Meaning |
|---|---|
| `NO_ACTION` | the baseline (or pinned scenario) itself: `NO_ACTION_REQUIRED` when it passes every hard control, else `BLOCKED` with the failures |
| `MIN_INTERVENTION` | least levers moved |
| `PROTECT_OPERATING` | least EBITDA change (prefers deferral) |
| `MAX_NET_CASH` | most net cash at the last modelled month |

Each option is verified independently; identical lever sets are `DUPLICATE` (with `duplicate_of`); an option another
verified one beats or equals on all three objectives carries `dominated_by`. Run outcome: `NO_ACTION_REQUIRED` (the
asked objective needs nothing; alternatives stay visible, nothing can be submitted), `VERIFIED_CANDIDATES`, or the
primary's truthful failure (`NO_FEASIBLE_IN_SURROGATE`, …) with `business_eligibility` `BLOCKED_HARD_CONTROL`.
`business_eligibility`: `REVIEWABLE` | `QUALIFIED` (provisional bridge, partial year, group not certified — Qarnet) |
`BLOCKED_HARD_CONTROL` | `NOT_APPLICABLE`. On read, a run whose sources changed reads `STALE_SOURCE_VERSION` (the
recorded outcome stays in `recorded_outcome`).

## 6. Independent verification (O3, §6.4)

`verifier.verify` rebuilds the input from the immutable artifacts, applies the lever values with its own code, re-runs
the engine and returns a receipt (`verifier_version`, `verdict`, `hard_failures`, `qualifications`, `controls`,
`tolerances`, `input_hash`, `candidate_input_hash`, `output_hash`, `receipt_hash`). Controls: `BASE_INPUT_HASH`,
`FIN_TENANT_SCOPE`, `LEVER_BOUNDS`, `GOV_EVIDENCE_COMPLETE`, `FIN_CUTOFF_LOCK`, `OPS_PROTECTED_SPEND`,
`PLAN_CAPEX_TIMING`, `FIN_CASH_FLOOR`, `FIN_FACILITY_LIMIT`, `FIN_NO_UNFUNDED`, `FIN_STATEMENT_TIES`,
`FIN_COVENANT_LIMIT`, `OBJECTIVE_PARITY`, `KPI_PARITY`, `SOURCE_CURRENT` (HARD), `FIN_GROUP_CONSOLIDATION`,
`OPS_PRODUCTION_MIN` (qualifications). Submission and decision re-verify the exact candidate and compare the output
hash (`CANDIDATE_HASH_DRIFT`).

## 7. API (`/api/optimization/v1`)

| Method | Path | Authority | Writes |
|---|---|---|---|
| GET | `/state`, `/catalog` | `fpa:read` + `fpa:optimization:read` | — |
| GET | `/eligibility` | read (entity scope filters records) | — |
| POST | `/eligibility` | `fpa:optimization:lever:propose` + entity in scope | PROPOSE row + event (idempotent) |
| POST | `/eligibility/{id}/approve`, `/revoke` | `fpa:optimization:lever:approve`, not the proposer | APPROVE/REVOKE row + event |
| POST | `/problems/validate` | `fpa:optimization:problem:create` + group scope | — |
| POST | `/problems`, `/problems/{id}/revisions` | same | problem / revision + 2–3 events (idempotent) |
| GET | `/problems?project_id=`, `/problems/{id}/revisions/{rev}` | read + group scope | — |
| POST | `/problems/{id}/revisions/{rev}/runs` | `fpa:optimization:solve` + group scope, flag `solve` | run + candidates + events (idempotent) |
| GET | `/runs/{id}`, `/runs/{id}/verification`, `/candidates/{id}/evidence`, `/candidates/{id}/brief` | read + group scope | brief: one system ledger event |
| POST | `/candidates/{id}/compare` | read | — |
| POST | `/candidates/{id}/submit` | `fpa:optimization:submit`, flag `submit` | Work task for the decision owner + submission + events |
| POST | `/submissions/{id}/decision` | `fpa:optimization:approve`, not the submitter | decision + event |
| POST | `/agents/prompt-drafts` | organisation administrator | three draft prompt revisions |

Bodies forbid extra fields (`tenant_id`, `roles`, `official`, `sql`, expressions → 422). Mutations need an
`idempotency_key` (8–120): replay returns the first response (`replayed: true`); same key, different request → 409
`IDEMPOTENCY_CONFLICT`. Another organisation's ids → 404.

**Not built:** an asynchronous worker queue and `POST /runs/{id}/cancel` (solves are synchronous and bounded; the kernel
supports a cancel callable); downside stress of a chosen option as its own endpoint (pin a scenario revision instead).

## 8. Authority (§13.1)

| Grant | Head of FP&A | FP&A analyst | Financial controller | Budget owner | CFO / reviewer / treasury / auditor |
|---|---|---|---|---|---|
| `fpa:optimization:read` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `:problem:create`, `:solve`, `:submit` | ✓ | ✓ | — | — | — |
| `:lever:propose` | ✓ | ✓ | — (holds budget-owner role in the fixture) | ✓ | — |
| `:lever:approve` | — | — | ✓ | — | — |
| `:approve`, `:override:business` | ✓ | — | — | — | — |

P0 needs a group-wide FP&A scope for every problem and run (group cash floors and the group facility): an entity or
business-unit scope gets 403 `GROUP_SCOPE_REQUIRED`. Agents hold none of these grants.

## 9. Work hand-over and decision (O5, §11)

`submit` re-verifies, then creates a `task` work item (module `budgeting_fpa`, the run's project, labels
`optimization`, `draft proposal`) owned by the decision owner (the first Head of FP&A who is not the submitter; none →
409 `NO_INDEPENDENT_DECIDER`), with the deterministic brief as its description and the candidate/receipt hashes in
`impact`; a notification; events `task_created`, `optimization_candidate_submitted_for_review`. The decision
(`ACCEPT_AS_TARGET_INPUT` | `REQUEST_REVISION` | `REJECT`, reason ≥ 10) is recorded by the owner (never the
submitter), after re-verification of the exact candidate: a failed hard control or stale source is 409 and
`override_hard_controls` is 403 `HARD_CONTROL_NOT_OVERRIDABLE`; a qualified option needs `acknowledge_qualifications`
and `fpa:optimization:override:business` (recorded `business_override: true`). The result is never an approved target,
budget or forecast (`is_approved_target: false`); a W01 target proposal still passes the W01 G1 gate. A structured
target artifact in the G1 form does not exist yet — a **Target Processing integration blocker** (spec §11.1).

Project Space: Artifacts & Evidence lists each submitted option (`optimization_candidate`, hash, decision state);
the timeline's business events include `optimization_problem_created`, `optimization_run_completed|failed|timed_out`,
`optimization_candidate_submitted_for_review`, `optimization_decision_recorded`. The full ledger also has
`optimization_problem_revision_created`, `optimization_problem_validated` (system), `optimization_candidate_verified|blocked`
(system `optimization.verifier`), `optimization_lever_eligibility_*`, `optimization_advice_prepared`.

## 10. Agents and prompts (§10)

Logical agent `ff.fpa.optimization_advisor` (draft, P1, read/propose, decision-critical, output
`ff.fpa.OptimizationAdvice.v1`, prompt `budgeting_fpa/ff_optimization_advisor`, candidate prompts
`ff_optimization_challenge`, `ff_optimization_decision_brief`). `POST /agents/prompt-drafts` creates the three spec
prompts as **draft** revisions in the existing prompt library (activation keeps its evaluation and four-eyes rules).
`GET /candidates/{id}/brief` is the deterministic pack: evidence items per verified figure, claims citing them, checked
by `ai_governance.guards.verify_result`; `recommendation_or_null` is always null (abstention while qualified); no
model runs; no Text-to-SQL, raw SQL or provider SDK in the package (tested).

## 11. Widgets and UI (O6, §9)

| Widget | Provider | Shows |
|---|---|---|
| OPT-01 Decision Trade-offs | `optimization.tradeoffs` | no action + options: net cash at the last modelled month, EBITDA change, levers moved, status |
| OPT-02 Constraint Headroom | `optimization.headroom` | lowest headroom above the floor per entity (name), option vs no action |
| OPT-03 Intervention Mix | `optimization.mix` | lever amounts per entity and lever (bars; deferrals and reductions not summed into one figure) |
| OPT-04 Optimization Impact | `optimization.impact` | group KPI rows (window label), no action / option / change |
| OPT-05 Optimization Evidence | `optimization.evidence` | the verification receipt control by control |
| AIOPT-01 AI Decision Advisor (spec AI-OPT-01) | `optimization.advisor` | ≤ 3 evidenced implications from the deterministic pack (writes nothing on refresh) |

All read the latest run's stored, verified figures (no formula of their own), re-check access on every read, mark a
stale run `STALE`, and are `SIMULATION`/`CALCULATED`. The **Optimization Inspector** opens in the same centered glass
pop-up (inspector id `optimization_inspector`) and, via **Optimize**, under Scenario Comparison (PLAN-03) and Driver
Library (PLAN-02).

## 12. Rollback

`FF_OPTIMIZATION_V1_ENABLED=0` → every `/api/optimization/v1` route answers 503 `NOT_ENABLED`, the widgets NOT_READY;
`FF_OPTIMIZATION_SOLVE_ENABLED=0` / `SUBMIT` / `WIDGETS` switch one capability. Data and the ledger stay. Reverting the
branch leaves the additive tables in place; the kernel change is reverted with it (the legacy endpoint then has its old
semantics back).
