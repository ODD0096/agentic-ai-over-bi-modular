# Target Processing — closure (Step 06)

Branch `feat/pp-targets` (from `feat/pp-baseline` `de2b47e8`), 13 Nov 2026. Contract:
[TARGET_CONTRACT.md](TARGET_CONTRACT.md); test commands and counts: [TARGET_TEST_REPORT.md](TARGET_TEST_REPORT.md).
Status words: **BUILT** (code + passing test in this branch), **PARTIAL** (built with a stated limit), **NOT BUILT**.
Nothing here was run against a live database, a browser or a model; `RUNTIME_VERIFIED` is limited to the throw-away
PostgreSQL test database and the loaded Qarnet demo warehouse (read-only).

## Owner decision applied

| Decision | Where |
|---|---|
| Target setting = 3 steps (Analyze performance & baseline · Define financial targets · Review & approve targets), not the six-stage W01 copy (overrides spec §12.1) | `PP_targets_fy.yaml`; `test_tp_happy_path_three_steps…`, `test_p4t01…` |
| The wizard offers it for "Annual budget FY2027 — Set financial targets" | `projects/setup.py`, `fpa/workspaces.PREFERRED`, `ProjectWizard.tsx` default name |
| Six-stage `pp_w01_annual_budget` removed from the module; governed retirement + restore for live organisations (not run here) | `PP01_annual_budget.yaml` deleted; `projects/retire_pp_w01.py`; `test_retire_pp_w01_*` |
| Steps 07+ not modelled | template ends after G1; `next_if_approved` says so |

## Slices (spec §16)

| PR / slice | Status | Evidence |
|---|---|---|
| P0 fix-first (predecessor review IDs) | NOT BUILT here | Predecessor remediation is tracked in the Step 01–05 closures; this branch builds on Step 05 as committed |
| P1 metric catalog, fiscal calendar, typed source refs, use class | BUILT | `definitions.py`, `calc.calendar`; `test_tp004_tp005…`, `test_catalog_semantics` |
| P2 versioned package/revision, canonical hash, append-only, RBAC/tenant negatives | BUILT | `store.py`, `service.py`; `test_tp049_tp050…`, `test_http_contract…`, `test_tp044_tp046_tp047…` |
| P3 Decimal calculations, allocation, reconciliation, controls | BUILT | `calc.py` via `engine/budget.spread`; `test_tp019…`, `test_tp024…`, `test_tp025…`, `test_tp026…`, `test_controls…` |
| P4 driver assumptions + statements-engine evaluation | PARTIAL | typed assumptions recorded as `NO_CAUSAL_MODEL` (no numeric impact claimed); financial evaluation reads the simulation baseline / attached run coverage (Qarnet: 10 of 12 months → `NOT_FULLY_MODELLED`); the targets themselves are not pushed through the statements engine |
| P5 scenario / optimization attach (flag-governed) | PARTIAL | `scenario:attach`, `optimization:attach` validate freshness, FY and verification; refusals tested via controls; no end-to-end attach test with a frozen FY2027 simulation run in this branch |
| P6 3-step template, exact candidate hash, post-gate review, approved target set | BUILT | `checks.py`, `work/decisions.py` guard, `fpa/controls.py` delegation, `on_g1_passed`; `test_tp051_tp052…`, `test_tp057…`, `test_tp059…`, `test_tp055…` |
| P7 Target Studio + widgets + inspectors | BUILT (no browser run) | `TargetPanel.tsx`, PLAN-01/PLAN-04; `test_tp071_tp074…`; tsc/eslint/prettier clean |
| P8 prompts and evals | PARTIAL | six drafts + tool policy + no-SQL/no-approval tests; no model evaluation run |
| P9 outbox handover, BU tasks, ontology, `fpa_target` projection | NOT BUILT | Steps 07+ own the submissions process; `fpa_target` is not written |
| P10 legacy route cutover | NOT BUILT (owner sequence) | the six-stage template retirement is built; screen cutover is Step 04/05's flag |

## Spec tests (§17) — status in this branch

| IDs | Status | Test |
|---|---|---|
| TP-001 | BUILT | `test_tp001_no_accepted_baseline_no_package` |
| TP-002 | BUILT | `test_http_contract…` (other organisation 403/404) |
| TP-003 | BUILT | `baseline_now`/`STALE` status, `tp_candidate_exact`; `test_tp057…` (changed candidate) |
| TP-004, TP-005 | BUILT | `test_tp004_tp005…` |
| TP-006 | PARTIAL | bridge months listed and never filled; the opening position is not projected (stated condition) |
| TP-007, TP-008 | BUILT | happy path + `test_tp008_tp018…` |
| TP-009 | BUILT | prior FY full year only from the baseline's `prior_fy` (all months closed) |
| TP-010 | NOT BUILT | no external series in target math |
| TP-011 | BUILT | `test_tp011…` |
| TP-012 | BUILT | decimal strings end to end, currency on every line |
| TP-013–TP-016 | BUILT | `test_tp015…`, comparisons tests (EBITDA signed, OPEX positive spend, cash stock) |
| TP-017 | PARTIAL | CAPEX as an annual flow; accrual/cash timing not modelled |
| TP-018–TP-028 | BUILT | `test_targets_calc.py` (TP-021 via unique-unit control and stable keys) |
| TP-029 | NOT BUILT | bottom-up submissions are Step 07+ |
| TP-030–TP-033 | PARTIAL | assumptions never claim a numeric impact (`NO_CAUSAL_MODEL`); unit required for drivers |
| TP-034–TP-037 | NOT BUILT | statements tie-outs remain the simulation engine's (spec 01) |
| TP-038–TP-040 | PARTIAL | attach refuses stale/other-FY runs; `SIMULATION_UNAVAILABLE` / `NOT_FULLY_MODELLED` states tested |
| TP-041–TP-043 | PARTIAL | only `VERIFIED` candidates without hard failures and fresh runs attach; no dedicated test |
| TP-044, TP-046, TP-047 | BUILT | `test_tp044_tp046_tp047…`, widget ACCESS_DENIED for a BU owner |
| TP-045 | BUILT | Head approves within the organisation; cross-tenant 404 |
| TP-048 | NOT BUILT | no HR detail enters the target package |
| TP-049–TP-053 | BUILT | `test_tp049…`, `test_tp051_tp052…`, happy path (budget plan untouched) |
| TP-054 | BUILT | G5/G6 untouched; template ends at G1 |
| TP-055, TP-056 | BUILT / PARTIAL | hard controls never overridable (all G1 controls hard); business override = Work's post-gate resolution for soft findings (none configured) |
| TP-057–TP-060 | BUILT | `test_tp057…`, `test_tp059…`, `test_tp051…` (retry = same decision) |
| TP-061, TP-062 | NOT BUILT | no downstream BU tasks (Step 07+) |
| TP-063 | BUILT (Step 04) | closure needs an approved target set; Audit & outcomes default after close |
| TP-064–TP-070 | PARTIAL | tool policy, no SQL, no approval tool, drafts only, brief routes = template routes; no model evals |
| TP-071–TP-074 | BUILT | `test_tp071_tp074…` |
| TP-075 | PARTIAL | compact studio in a pop-up; not browser-verified |
| TP-076–TP-079 | NOT BUILT / PARTIAL | deep-link cutover is Step 04/05's; `FF_TARGETS_V1` rollback tested (`test_flag_off…`); no `fpa_target` projection |
| TP-080 | BUILT | this table |

## Review findings (§18) addressed in code

TP-R02 (checkbox ≠ target set: form gate `tp_package_submitted`), R03 (Jan–Dec calendar), R04 (YTD qualified, never
annual growth), R05 (management roll-up stated; no eliminations claimed), R06 (hash-pinned candidate, SoD, hard
controls), R08 (unavailable states; no fake simulation), R09/R12/R13/R21 (scope checks; stocks/ratios not split;
signed EBITDA), R10 (canonical package, `fpa_target` untouched), R17 (`APPROVED_FOR_BUDGET_SUBMISSIONS` ≠ budget),
R18 (routes from the template), R20 (agents propose only), R26 (missing ≠ zero). Open: R01 (fix-first), R07/R14/R22
(statements and driver physics), R16, R19 (outbox handover), R24/R25 (no dependency added; cutover later).

## Shared files touched

`auto_ontology/server/__main__.py`, `work/{decisions,gate_review,gates,router,templates,permissions}.py`,
`fpa/{controls,workspaces}.py`, `projects/{service,setup}.py`, `projects/tests/test_project_creation.py` (Step 04 tests
follow the 3-step template), `widgets/{schemas,validators}.py`, `widgets/providers/__init__.py`,
`widgets/templates/canonical.yaml` (PLAN-01/04 published), `widgets/tests/{test_contract,test_security}.py`,
`frontend/components/{projects/ProjectSpace,projects/ProjectWizard,work/WorkFocus,work/NewWorkflowWizard,work/api,
optimization/InspectorExtra,widgets/WidgetStatus}.tsx|ts`, `frontend/types/widgets.ts`, docs
`projects/PROJECT_CREATION_CONTRACT.md`, `migration/FPA_LEGACY_DEPRECATION.md`, `agents/AGENT_REGISTRY_CONTRACT.md`,
`widgets/WIDGET_REGISTRY_CONTRACT.md`. Module: `PP01_annual_budget.yaml` deleted.
