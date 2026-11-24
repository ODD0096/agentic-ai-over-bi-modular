# Scenario Simulation Engine — closure (spec 01, slices SIM-A … SIM-I, acceptance SIM-01 … SIM-48)

Branch `feat/pp-scenario` (from `feat/pp-w01` `bb3d18b4`), 13 Nov 2026. Statuses: **FIXED_TESTED** (built, and a test
that was run proves it — file::test named), **PARTIAL_TESTED** (the part named is tested; the rest is stated),
**DEFERRED** (with the gate that releases it), **BLOCKED** (with the evidence), **N/A**. Tests: `auto_ontology/server/
simulation/tests/` (prefix `sim/`), commands and counts in [SCENARIO_TEST_REPORT.md](SCENARIO_TEST_REPORT.md).

**Release position (spec §17.2):** GO for bounded use behind `FF_SIMULATION_V1` on the review stack. NO-GO for any
claim of an approved FY2027 baseline or full-year FY2027 figures for Qarnet: the data is `DIRECT_WAREHOUSE_FIXTURE`, no
FY2026 outlook is released (`NO_MODEL`), and every forecast version stops at 2027-10 — so the baseline is
`QUALIFIED`/`PARTIAL` and full-year totals are `UNAVAILABLE` by design. Decision Optimization: not implemented.

## Slices

| Slice | Status | Evidence / what remains |
|---|---|---|
| PRE-0 Steps 01–04 carry-over | VERIFIED_EXISTING | Read `docs/review-fix/*` on the base branch; the façade reuses Step 02 registry, Step 03 prompt library/guards, Step 04 project visibility. Qarnet facts re-verified read-only on the live store (plans, driver coverage 2026-11…2027-10 ×4 drafts, pr-00018 workspace) and in tests on the seeded copy |
| SIM-A contract + entitlement | FIXED_TESTED | `/api/simulation/v1` with forbid-extra bodies, server identity only, typed errors; scope projection per reader. `sim/test_security.py` (13), `sim/test_drivers.py::test_sim11_sim12…` |
| SIM-B baseline resolver | FIXED_TESTED | `sim/test_baseline.py` (8): 14-month window, 12 reported months, BRIDGE_MISSING, partial coverage, no zero-fill, official basis needs both halves, frozen/append-only/idempotent, stale on source change |
| SIM-C bindings, units, profiles, revisions | FIXED_TESTED | `sim/test_drivers.py` (5), `sim/test_lifecycle.py::test_create_revise_conflict_and_history_sim22` |
| SIM-D what-if / stress / sensitivity | FIXED_TESTED | `sim/test_engine_parity.py`: parity with `scenario.preview`, `sensitivity.one_way`, `sensitivity.two_way`; independent revenue and finite-difference checks; stress as compositional previews |
| SIM-E Monte Carlo | PARTIAL_TESTED | Seeded replay, parity with `montecarlo.monte_carlo`, correlation validation, caps/quota/busy tested. **Synchronous bounded run**, no worker queue, no progress stream, no cancel: DEFERRED to a worker (gate: Work/Data-Ops worker with cancellation) |
| SIM-F results, hashes, audit, stale | FIXED_TESTED | `sim/test_lifecycle.py` (6), `sim/test_legacy_fixes.py` (3); ontology links not written (lineage reads "unknown", tested) |
| SIM-G widgets + inspector | PARTIAL_TESTED | Providers and registry: `sim/test_widgets.py` (5), widgets suite green. UI `SimulationPanel` type-checks and lints; **not seen in a browser by me** (no dev server per instructions) → integrator screenshots |
| SIM-H Scenario Challenger | FIXED_TESTED (deterministic) | `sim/test_agent.py` (2): draft prompt revision via the prompt library (admin only, not activated); deterministic challenge pack verified by `guards.verify_result`; a fabricated figure is caught. An LLM run of the agent is not built (agent stays draft/P1) |
| SIM-I security, flags, rollback | FIXED_TESTED | `sim/test_security.py`: tenant/BU/entity isolation, body authority, flag-off 503 with legacy services alive, no SQL/optimiser/approve routes; `sim/test_widgets.py::test_flag_off_rolls_back_to_not_ready` |

## Named defects (spec §1.1)

| Defect | Status | Test |
|---|---|---|
| Saved branch silently reruns on the current working plan | FIXED_TESTED (legacy and façade) | `sim/test_legacy_fixes.py::test_sim19_legacy_saved_branch_refuses_a_changed_base`, `sim/test_lifecycle.py::test_sim19_sim44…` |
| Comparison keyed by scenario name | FIXED_TESTED | `sim/test_legacy_fixes.py::test_sim21…`, `sim/test_lifecycle.py::test_sim21…` |
| Monte Carlo summary `probability_floor_breach` vs engine `prob_cash_floor_breach` | FIXED_TESTED | `sim/test_legacy_fixes.py::test_sim25…`, `sim/test_engine_parity.py::test_parity_monte_carlo_and_sim23…` |
| Newest draft treated as baseline | FIXED_TESTED | the façade never picks a version (`candidates` has no default); `test_sim01_sim02…` |
| 12-month horizon truncates FY2027 | FIXED_TESTED | `test_sim03_sim15_complete_fy_has_14_calculated_and_12_reported_months` |

## Acceptance tests SIM-01 … SIM-48

| ID | Status | Evidence |
|---|---|---|
| SIM-01 Source inventory | PARTIAL_TESTED | cutoff, closed/open periods, candidate coverage read through the live binding (`test_sim01_sim02…`); no full schema inventory in this step (Step 01 evidence stands) |
| SIM-02 Actual cutoff | FIXED_TESTED | `test_sim01_sim02…`: closed 2025-01…2026-10, nothing after marked closed |
| SIM-03 FY27 horizon | FIXED_TESTED | `test_sim03_sim05…` (Qarnet partial, labelled) and `test_sim03_sim15…` (complete case: 14 calculated, 12 reported) |
| SIM-04 Bridge missing | FIXED_TESTED | `test_sim04_bridge_missing…` |
| SIM-05 Bridge status | FIXED_TESTED | label "Working estimate · Not approved", "not an official FY2026 outlook" (`test_sim03_sim05…`) |
| SIM-06 Official forecast semantics | FIXED_TESTED | `test_sim06_official_basis…`: approved outlook row without an official PI run stays a bridge |
| SIM-07 Input immutability | FIXED_TESTED | `test_sim07_baseline_is_frozen…` (driver values unchanged; baseline UPDATE refused) |
| SIM-08 Closed months | FIXED_TESTED | `test_sim08_closed_and_out_of_window_months_are_refused` |
| SIM-09 Unsupported driver | FIXED_TESTED | `test_sim09_only_engine_bound_drivers_claim_impact` |
| SIM-10 Driver unit | FIXED_TESTED | `test_sim10_units_methods_ranges_and_finite_values` |
| SIM-11 Entity scope | FIXED_TESTED | `test_sim11_entity_scope_sees_its_entity_only`, `test_sim11_sim12…` |
| SIM-12 Group scope | FIXED_TESTED | group-wide needs group scope; `group_wide` in revision and ledger payload |
| SIM-13 Finance input | FIXED_TESTED | `test_sim13_missing_inputs_block…` (missing driver month, no opening BS, missing policy) |
| SIM-14 Revenue impact | FIXED_TESTED | `test_sim14_sim16…` independent volume × price × −10 % |
| SIM-15 FY27 aggregation | FIXED_TESTED | `test_sim03_sim15…` flows over FY months only, stock = Dec 2027 |
| SIM-16 P&L/BS/CF ties | FIXED_TESTED | engine checks PASS within 0.01 (`test_sim14_sim16…`, baseline checks) |
| SIM-17 Consolidation | BLOCKED | the model builder sets no intercompany elimination rule (`fpa/model.build_input`: `eliminations=[]`; only the cash-pool elimination is modelled). Disclosed as a baseline limitation; a verified elimination policy is a Data/Finance decision |
| SIM-18 Constraint breach | FIXED_TESTED | `test_sim18_a_valid_simulation_can_be_infeasible` |
| SIM-19 Saved base hash | FIXED_TESTED | see defects |
| SIM-20 Explicit rebase | FIXED_TESTED | `test_sim20_explicit_rebase…` |
| SIM-21 Duplicate names | FIXED_TESTED | see defects |
| SIM-22 Parallel revisions | FIXED_TESTED | `test_create_revise_conflict_and_history_sim22` |
| SIM-23 Replays | FIXED_TESTED | same seed/config/input → same result hash; other seed differs |
| SIM-24 MC correlation | FIXED_TESTED | `test_sim24_correlation_validation_reports_the_method` |
| SIM-25 MC summary | FIXED_TESTED | see defects |
| SIM-26 MC interpretation | FIXED_TESTED | result `interpretation`; UI label "not confidence intervals" |
| SIM-27 Iteration quotas | PARTIAL_TESTED | cap, runtime budget, hourly tenant budget, one-per-tenant lock tested (`test_sim27…`); memory budget and fair scheduling across workers DEFERRED with the worker |
| SIM-28 Cancel/retry | PARTIAL_TESTED | retry = same run, one ledger event (`test_sim28…`); cancel DEFERRED (no async runner) |
| SIM-29 One-way sensitivity | FIXED_TESTED | `test_sim29…` engine parity + finite difference |
| SIM-30 Two-way sensitivity | FIXED_TESTED | `test_sim30…` 11×11 cap, interaction term = +1 % of revenue |
| SIM-31 Scenario narration | FIXED_TESTED (deterministic) | `test_sim31…`: every claim VERIFIED_CALCULATION against engine evidence; a fabricated figure is UNSUPPORTED. LLM narration not built |
| SIM-32 Prompt injection | PARTIAL_TESTED | injected text in reasons cannot widen scope or select/approve (`test_sim32…`); no LLM path exists to inject into |
| SIM-33 Chat SQL rule | FIXED_TESTED | the package has no SQL tool / harness import; the agent has no SQL capability (`test_sim33_sim34_sim46…`) |
| SIM-34 Decision routes | FIXED_TESTED | no approve/publish route; selection is CANDIDATE with `is_approved_target: false`; agent authority read/propose |
| SIM-35 Head override | DEFERRED | Target Processing spec (W01 target gate); Work's existing override rules unchanged |
| SIM-36 Project audit | FIXED_TESTED | `test_sim36_sim43…`: human/system actors, run/revision/baseline refs, chain verified, Project Space reference and timeline |
| SIM-37 Ontology lineage | PARTIAL_TESTED | versioned ids and hashes everywhere; ontology links not written and shown as "unknown" (tested) |
| SIM-38 Widget parity | FIXED_TESTED | `test_sim38_plan03_equals_the_comparison_service`; providers compute nothing of their own |
| SIM-39 Widget auth | FIXED_TESTED | `test_sim39_access_is_checked_on_every_read_even_from_the_cache`, HTTP cross-tenant test |
| SIM-40 Dashboard density | N/A | no dashboard was added or changed (widget-first) |
| SIM-41 Legacy links | DEFERRED | the legacy Scenarios/Drivers screens stay off (`FF_LEGACY_FPA_UI`); their `/api/fpa` services work (`test_flag_off…` calls one); redirects of `?tab=scenarios` belong to the migration step |
| SIM-42 Legacy Work | FIXED_TESTED | `modules/budgeting_fpa/tests` and `work/tests` green on this branch (report) |
| SIM-43 Timeout/downstream | FIXED_TESTED | a BLOCKED run cannot be selected (`test_sim36_sim43…`); no run publishes, triggers a task or refreshes an official dashboard |
| SIM-44 Data changes | FIXED_TESTED | `test_sim44…`, `test_sim19_sim44…` |
| SIM-45 External repo/license | FIXED_TESTED | no dependency added: `git diff bb3d18b4 -- pyproject.toml uv.lock frontend/package.json frontend/pnpm-lock.yaml` is empty; numpy/scipy already present. Nothing to add to `docs/fpa/OPEN_SOURCE_LICENSE_REGISTER.md` |
| SIM-46 No optimisation claim | FIXED_TESTED | no optimiser route in `/api/simulation/v1`; the inspector has no optimisation control |
| SIM-47 Real user browser | DEFERRED | not run by me (no dev server allowed in this task); routes and states to capture are in the final report / test report |
| SIM-48 Regression | FIXED_TESTED | see [SCENARIO_TEST_REPORT.md](SCENARIO_TEST_REPORT.md) |
