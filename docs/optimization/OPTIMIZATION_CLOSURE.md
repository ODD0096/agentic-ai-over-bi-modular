# Decision Optimization Engine — closure per slice and per test (spec 02)

13 Nov 2026, branch `feat/pp-optimization`. Statuses: **FIXED_TESTED** (code + an executed test, named),
**VERIFIED_EXISTING** (already present, regression green), **PARTIAL** (what is and is not covered, said), **DEFERRED**
(with its gate), **BLOCKED** (with evidence). Nothing below is a release approval: spec §18.2 NO-GO conditions stand
until O7–O9 and the release evidence exist. Commands and counts: [OPTIMIZATION_TEST_REPORT.md](OPTIMIZATION_TEST_REPORT.md).

Owner decision recorded here: the four P0 switches (`FF_OPTIMIZATION_{V1,SOLVE,SUBMIT,WIDGETS}_ENABLED`) default **on**
in this build so the Head of FP&A can review the capability (the owner approved building it); spec §16.1 recommends
off — setting them to `0` restores that and is tested (503 / NOT_READY). P1 switches stay off.

## 1. Slices (spec §16)

| Slice | Status | Evidence / gate |
|---|---|---|
| O0 Preflight | **DEFERRED** (gate: an independent re-audit of `docs/review-fix/REVIEW_CLOSURE_MATRIX_01_04.md` and `docs/scenario/SCENARIO_CLOSURE.md` before release) | Not re-audited here; the prerequisite suites are green (simulation, widgets, work, projects, ai_governance, packs, metrics — test report §2). PRE-06: Qarnet has no released FY2026 outlook (`NO_MODEL`) → official target-linked optimization is blocked by design (`BLOCKED_MISSING_BRIDGE`); only provisional experiments run |
| O1 Correct existing kernel | **FIXED_TESTED** | `engine/optimize.py`; `engine/tests/test_optimize.py` (13 tests: OPT-R01…R08, R14, R16) |
| O2 Governed problem contracts | **FIXED_TESTED** | `optimization/{registry,eligibility,service}.py`; immutable revisions; pinned baseline + hash + eligibility version; FY2027 horizon truth; `tests/test_flow.py` |
| O3 Independent verifier | **FIXED_TESTED** | `optimization/verifier.py`; receipts per option; `test_max_net_cash_options_are_independently_verified` |
| O4 Execution & candidate options | **PARTIAL** | Synchronous bounded solves, idempotency, tenant lock and hourly quota, alternatives, dedup and dominance: FIXED_TESTED. **DEFERRED**: asynchronous worker, durable QUEUED state, `POST /runs/{id}/cancel` (gate: a technical worker POC on the platform; the kernel already takes a cancel callable — tested) |
| O5 Work & AI adapter | **PARTIAL** | Submission to the decision owner as a Work task, recorded decision with re-verification, SoD, Project Space references and timeline, deterministic advisor pack, three prompts as drafts: FIXED_TESTED (`tests/test_work_security.py`). **DEFERRED**: the advisor agent runtime (P1, `draft`); attaching the option to the W01 G1 form — **BLOCKED** on Target Processing (the G1 form has no structured target artifact; spec §11.1) |
| O6 Widget Library & UI | **PARTIAL** | Six registry widgets FIXED_TESTED (`tests/test_widgets.py`, closed-set widget tests updated); Optimization Inspector built (tsc, eslint, prettier pass). **DEFERRED**: browser captures light/dark at 1440/390 and keyboard/ARIA checks (gate: no dev servers or Docker in this task; screenshot list in the test report §5) |
| O7 Ontology & refresh | **DEFERRED** (gate: Ontology/Metric registry adapter) | No ontology links are written; widget caches key on run/decision/eligibility versions (tested stale marking) |
| O8 Legacy cutover | **DEFERRED** (gate: parity + business sign-off + rollback rehearsal) | The legacy endpoint stays (hardened, `decision_eligible: false`); the legacy `ScenariosTab` dialog now gets a typed 422 (its body sends `true` for each lever — it was a 500 before). No screen removed |
| O9 Release evidence | **DEFERRED** | SBOM, staging E2E, load, signed review; HiGHS bundled-notice check OPEN (licence register §3) |

## 2. §1.3 risks

| Risk | Status | Test |
|---|---|---|
| OPT-R01 all-entities default | FIXED_TESTED | `test_OPT_R01_no_all_entities_default`, `test_opt003_…` (SCOPE_REQUIRED), legacy façade `SCOPE_REQUIRED` |
| OPT-R02 deferral outside horizon | FIXED_TESTED | `test_OPT_R02_*`, `test_opt021_*` |
| OPT-R03 cancel ≠ defer | FIXED_TESTED | `test_OPT_R03_*`, `test_opt016_*` (capex_cancel `LEVER_NOT_ENABLED`) |
| OPT-R04 unclassified opex | FIXED_TESTED | `test_OPT_R04_*`, eligibility register tests |
| OPT-R05 caller coefficients | FIXED_TESTED | `test_OPT_R05_*` |
| OPT-R06 surrogate vs global | FIXED_TESTED | `test_FIN09_feasible_*`, run `optimality_claim` |
| OPT-R07 surrogate infeasibility | FIXED_TESTED | `test_FIN09_infeasible_*` |
| OPT-R08 resource bounds | PARTIAL | evaluation/time/cancel bounds tested; async queue DEFERRED (O4) |
| OPT-R09 permission | FIXED_TESTED | `test_opt_r09_*` (treasury had `fpa:scenario:preview`, now 403) |
| OPT-R10 mutable working plan | FIXED_TESTED | pinned baseline + hash (`test_opt003_*`); legacy endpoint marked not decision-eligible |
| OPT-R11 eliminations | FIXED_TESTED | `FIN_GROUP_CONSOLIDATION` = NOT_CERTIFIED, business eligibility QUALIFIED |
| OPT-R12 one candidate | FIXED_TESTED | `test_opt048_*` (three verified options, dominance checked) |
| OPT-R13 approval path | PARTIAL | submit → decision owner → recorded decision FIXED_TESTED; W01 G1 attachment BLOCKED (Target Processing) |
| OPT-R14 solver build | FIXED_TESTED (recorded per run); exact bundled HiGHS notice OPEN | licence register §3 |
| OPT-R15 time limit incumbent | FIXED_TESTED | `test_OPT_R08_*` (`verified_incumbent: null`) |
| OPT-R16 no action | FIXED_TESTED | `test_OPT_R16_*`, `test_opt034_*` |

## 3. Acceptance matrix (spec §17)

| ID | Status | Evidence |
|---|---|---|
| OPT-001 | DEFERRED | O0 gate |
| OPT-002 | VERIFIED_EXISTING | simulation suite green; Qarnet baseline QUALIFIED/PARTIAL drives the blockers and labels here |
| OPT-003 | FIXED_TESTED | `test_opt003_explicit_baseline_and_hash_are_mandatory` |
| OPT-004 | FIXED_TESTED | `test_opt004_opt005_opt006_*` (calc 2026-11…2027-10, FY Jan–Oct, Nov–Dec missing) |
| OPT-005 | FIXED_TESTED | same (`BLOCKED_MISSING_BRIDGE`) |
| OPT-006 | FIXED_TESTED | same (`Conditional — provisional bridge`) |
| OPT-007 | FIXED_TESTED | `test_opt007_opt056_*` (eligibility change → STALE, 409; old run unchanged; append-only trigger) — the baseline-source path is the same code (`baseline_stale`) and is covered by the simulation suite |
| OPT-008 | FIXED_TESTED | kernel `test_OPT_R02_…moves_every_unit`; verifier `FIN_CUTOFF_LOCK` PASS |
| OPT-009 | FIXED_TESTED | `FIN_GROUP_CONSOLIDATION` NOT_CERTIFIED |
| OPT-010 | PARTIAL | all arithmetic and tolerances in base units (asserted); there is no millions input path to compare |
| OPT-011 | FIXED_TESTED | `test_opt011_opt012_opt013_*` (other organisation → 404) |
| OPT-012 | FIXED_TESTED (by denial) | entity and BU scopes read no optimization figure at all (403), so no difference attack exists in P0 |
| OPT-013 | FIXED_TESTED | `SCOPE_REQUIRED` service + kernel |
| OPT-014 | PARTIAL | authority, scope and sources re-checked on the solve request itself; no queue (DEFERRED with O4) |
| OPT-015 | FIXED_TESTED | `test_opt015_*` (no sql_read / text_to_sql / tenantdb.query / harness / provider SDK in the package) |
| OPT-016 | FIXED_TESTED | `test_opt016_opt017_opt018_*` |
| OPT-017 | PARTIAL | `UNBOUND_LEVER` blocker implemented; every Qarnet entity binds `other_opex`, so not exercised |
| OPT-018 | FIXED_TESTED | eligibility gating + `OPS_PROTECTED_SPEND` |
| OPT-019 | FIXED_TESTED | kernel `max_cut` bound; verifier `LEVER_BOUNDS` |
| OPT-020 | FIXED_TESTED | kernel total-capex preservation; verifier `PLAN_CAPEX_TIMING` |
| OPT-021 | FIXED_TESTED | kernel + service |
| OPT-022 | FIXED_TESTED | kernel `CANCEL_NOT_AUTHORIZED`; service `LEVER_NOT_ENABLED` |
| OPT-023 | FIXED_TESTED | plan fingerprint unchanged by a solve |
| OPT-024…027 | FIXED_TESTED | verifier controls PASS for verified options; NO_ACTION under the downside BLOCKED on `FIN_CASH_FLOOR` |
| OPT-028 | PARTIAL | mapping NOT_SET ≠ PASS implemented; Qarnet configures a covenant (2.5), so NOT_SET is not exercised end to end |
| OPT-029 | FIXED_TESTED | `KPI_PARITY` against the independent re-run |
| OPT-030 | FIXED_TESTED | objective label "not an economic cost" |
| OPT-031 | FIXED_TESTED | `test_OPT_R05_*` |
| OPT-032 | FIXED_TESTED | `test_max_net_cash_end_is_the_verified_end_cash_net_of_facility` |
| OPT-033 | FIXED_TESTED (by refusal) | no weights or mixed units accepted in the governed API (extra fields 422) |
| OPT-034 | FIXED_TESTED | kernel + `test_opt034_opt047_*` |
| OPT-035 | FIXED_TESTED | kernel re-application by hand |
| OPT-036 | FIXED_TESTED | kernel infeasible case |
| OPT-037 | FIXED_TESTED | `SURROGATE_OPTIMUM_FINANCE_VERIFIED` |
| OPT-038 | FIXED_TESTED | "not a proof" |
| OPT-039 | FIXED_TESTED | a failing re-run never becomes VERIFIED (status from the verifier verdict; NO_ACTION BLOCKED) |
| OPT-040 | FIXED_TESTED | same run id and values on replay; order independence |
| OPT-041 | FIXED_TESTED | `test_problem_validation` |
| OPT-042 | FIXED_TESTED | `test_OPT_R08_*` |
| OPT-043 | PARTIAL | bounded rounds/evaluations and cancel tested; queue retry under load DEFERRED |
| OPT-044 | FIXED_TESTED | `test_opt044_*` (two threads, one run, one event) |
| OPT-045 | FIXED_TESTED | all receipts share one input hash |
| OPT-046 | FIXED_TESTED | duplicates + dominance checked against the KPI vectors |
| OPT-047 | FIXED_TESTED | no submission when no action is required or not verified |
| OPT-048 | PARTIAL | optimisation on a pinned downside scenario revision tested (`test_opt048_*`); stressing a chosen option under another scenario is not a separate endpoint (DEFERRED) |
| OPT-049 | FIXED_TESTED | no model computes; advisor draft read/propose |
| OPT-050 | FIXED_TESTED | malicious evidence text changes nothing |
| OPT-051 | FIXED_TESTED | `UNKNOWN_ROUTE`; brief names only the three routes |
| OPT-052 | FIXED_TESTED | every claim VERIFIED_CALCULATION by the guard |
| OPT-053 | PARTIAL | drafts with sha256 (tested); per-run prompt pinning applies when the agent runs (P1) |
| OPT-054 | FIXED_TESTED | analyst 403; Head decides |
| OPT-055 | FIXED_TESTED | `HARD_CONTROL_NOT_OVERRIDABLE`; SoD |
| OPT-056 | FIXED_TESTED | stale submit 409; decision re-verifies the exact hash |
| OPT-057 | FIXED_TESTED | `is_approved_target: false`; plans unchanged |
| OPT-058 | FIXED_TESTED | replay + `ALREADY_DECIDED` |
| OPT-059 | FIXED_TESTED | widgets equal the run's stored figures |
| OPT-060 | VERIFIED (inspection) | no new dashboard or route; widgets + inspector only |
| OPT-061 | FIXED_TESTED | access re-checked per read; stale marking |
| OPT-062 | DEFERRED | O7 |
| OPT-063 | FIXED_TESTED | every widget `SIMULATION`, "not an approved target" limitation |
| OPT-064 | FIXED_TESTED | project timeline + artifacts + receipts reconstruct the decision |
| OPT-065 | VERIFIED_EXISTING | work + projects suites green; no W01–W07 data touched |
| OPT-066 | DEFERRED | O8 |
| OPT-067 | BLOCKED (for release) | the installed scipy wheel carries no separate HiGHS notice (licence register §3); SBOM not produced |
| OPT-068 | see test report §2 | |
| OPT-069 | DEFERRED | browser captures and a11y run (no dev servers in this task) |
| OPT-070 | FIXED_TESTED | labels "Verified feasible option", never "official"/"global" |
