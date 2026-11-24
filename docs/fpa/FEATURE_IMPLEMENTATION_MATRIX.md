# Feature implementation matrix — Budgeting & FP&A (spec v2.0)

Every row says where the feature lives, what proves it, and its status. Statuses (spec A3):

* **VERIFIED_RUNNING** — built on this branch, exercised by an automated test and/or in the running app (Docker stack,
  12 Nov 2026), with the proof named.
* **VERIFIED_EXISTING** — already in the repository before this branch, reused and checked here.
* **PARTIAL** — built, but part of the spec's behaviour is missing (the gap is named).
* **PROPOSED** — not built; the design or the next step is named.
* **BLOCKED_EXTERNAL** — needs something outside the repository (a source, a licence, an account).
* **NOT_ASSESSED** — not checked.

Test commands: `docs/fpa/RUN_AND_VERIFY.md` §5. Screenshots: `docs/fpa/screens/<screen>.<viewport>.png` (viewports
`d1440` 1440×900, `t1024` 1024×768, `m390` 390×844), produced by the Playwright run in `docs/fpa/UI_VISUAL_QA.md`.
Commit: the commits on branch `feat/budgeting-fpa` (git log).

Abbreviations: `WR` = `auto_ontology/server/work/`, `FP` = `auto_ontology/server/fpa/`, `MOD` =
`modules/budgeting_fpa/`, `FE` = `frontend/components/fpa/`.

## V3.1 status clarification — existing proofs are dated

This matrix preserves **12 November 2026** tests and screenshot evidence for the original FP&A spec. Those historical `VERIFIED_RUNNING` labels **do not certify** the [Harness V3.1 upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md), the [new FP&A nine-Workspace journey contract](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md), or the independent 20 November finance reviews. [Root ROADMAP.md](../../ROADMAP.md) now prioritizes Variance P0/P1, then Predictive and FP&A Financial Forecasting P0/P1. A future row is considered upgraded only when tested against exact entity/period/KPI/version/scope, Company Brain access and real Work approval. Do not replace prior evidence; add new revision-linked results to the [Implementation Ledger](../architecture/IMPLEMENTATION_LEDGER.md).


## 1. The spec's acceptance matrix (P4)

| ID | What | Proof (test / screen) | Result | Status |
|---|---|---|---|---|
| UI-01 | Dashboards opens the Overview first | `frontend/app/dashboards/page.tsx` renders the shared `PackDashboard`; the first dashboard of an FP&A organisation is `fpa-overview` (`FP/tiles.py`, ADR-FPA-014); `test_catalog_lists_the_fpa_dashboards_with_their_currency` | rail link goes to `/dashboards` = FP&A overview | VERIFIED_RUNNING |
| UI-02 | four overview tiles open the right dashboard | The FP&A overview is a platform dashboard: KPI strip + three tiles read from the same views as the dashboards they summarise; the switcher opens each dashboard (`test_a_figure_is_a_row_of_the_fpa_view`) | same numbers on the overview and the dashboard | VERIFIED_RUNNING (the overview's tiles are charts, not four link cards: owner's request for the platform dashboard look, 12 Nov) |
| UI-03 | ← / → and tab strip, non-circular | Replaced on the owner's request (12 Nov) by the platform's dashboard switcher (`packs/DashboardSwitcher.tsx`), the same toggle every organisation has; it wraps around at the ends | the switcher on top of every FP&A dashboard | PARTIAL (wraps around; the spec's stop-at-the-end rule would have to change the switcher for all organisations) |
| UI-04 | arrow keys never switch dashboards from a slider | `DashboardSwitcher.tsx` handles ArrowLeft/Right only on its own `nav` (`onKeyDown` there, not on the page) | by construction; no automated keyboard test | PARTIAL (no e2e keyboard test) |
| UI-05 | one / zero visible dashboards, no fallback | `test_ui05_ov02_dashboards_follow_roles_and_settings` | pass | VERIFIED_RUNNING |
| UI-06 | Home blocks (prioritization, projects, insights, cards, tasks) | `WR/home.py` `fpa` block, `frontend/components/work/HomeCockpit.tsx` (`FpaPrioritization`, `FpaFocus`, `FpaCards`, `HeadQueueTile`); screen `home.*` | renders with the FP&A blocks | VERIFIED_RUNNING |
| UI-07 | cockpit donut/bar from the same filtered data | `FP/home.py` cockpit computed from `variance.view` cases and the plan | same case counts as Actuals & Variance | PARTIAL (no automated equality test) |
| UI-08 | Planning tabs exactly Budget/Forecast/Scenarios/Workforce/Drivers | `FE/planning/PlanningDashboard.tsx`; screens `planning-*.*` | five tabs | VERIFIED_RUNNING |
| UI-09 | one combined Drivers tab (register + impact test) | `FE/planning/DriversTab.tsx`; no separate Driver Impact tab | as specified | VERIFIED_RUNNING |
| UI-10 | Forecast widget sub-tabs Forecast/Drivers/Model on one exact run | `FE/planning/ForecastTab.tsx` reuses `components/predict/ForecastWidget` + `DriversTab`; `FP/forecast.py` binds only official runs | the demo organisations have no approved model run, so the tab shows the honest empty state | PARTIAL (no official run for the demo tenants) |
| UI-11 | analyse pop-up keeps the filter, same chart, evidence, actions | Every FP&A tile has the platform's ✦ Analyse pop-up (`PackAnalysis.tsx` `AnalyseModal`, `packs/insights.py`), stored per tile, period and reader scope (`test_stored_analyses_are_keyed_by_the_readers_scope`); the variance case drawer + `POST /api/fpa/variance/{id}/explain` stays under the tiles | opens with the tile's own chart, findings, actions and evidence | VERIFIED_RUNNING |
| UI-12 | deep links to entity, period, project, case, version | `?tab=` per Planning tab, `/projects/{id}`, `?new=W0x` wizard, variance case id in the drawer | tab, project, wizard links work; entity/period are not carried in the URL | PARTIAL |
| UI-13 | responsive 1440/1366/1024/768/390, no clipping | Playwright run at 1440, 1024, 390 (`UI_VISUAL_QA.md`): 56 captures, 0 console/page errors, 0 page overflow; clipping check 0 clipped elements, sideways scrolling only in tables, tab strips and the stage line | pass at the three widths checked; 1366 and 768 not captured | VERIFIED_RUNNING (3 of 5 widths) |
| WS-01 | project cards with 4/5/6 stages, owners, blocker | `WR/runtime.py` `stages()`, `frontend/components/work/Stages.tsx`; `test_stage_line_groups_steps_and_shows_the_review_mark`; screen `projects.*` | W01 6, W02 5, W06 4, W05 5 stages; W05 card shows its blocker | VERIFIED_RUNNING |
| WS-02 | wizard offers 7 types (6 fixed + peer optional) with their stage counts | `FP/workspaces.py` `catalog`; `test_ws02_ws03_ws04_the_wizard_plans_from_real_people`; `test_module_contract_and_templates` | 6/5/4/5/5/4/4 | VERIFIED_RUNNING |
| WS-03 | fiscal year / cutoff valid or a concrete blocker | `workspaces.plan` (closed cutoff required for every template) | open cutoff refused with the reason | VERIFIED_RUNNING |
| WS-04 | owner suggestions only from real authorised people, with rationale and opt-out | `workspaces.plan` (role grants, `fpa_scope`, BU ownership, workload, evidence refs); same test | pass | VERIFIED_RUNNING |
| WS-05 | deadlines respect upstream gates and the review buffer | `test_ws05_a_deadline_before_its_dependency_is_a_conflict` | pass | VERIFIED_RUNNING |
| WS-06 | create twice / retry → exactly one workspace, all-or-nothing | `test_ws06_ws07_create_once_and_reference_the_plan` | pass | VERIFIED_RUNNING |
| WS-07 | a workspace references the plan, holds no finance copy | same test (`fpa_workspace.artifact` is a reference) | pass | VERIFIED_RUNNING |
| GATE-01 | a human approval waits for the final review | `test_gate01_a_human_approval_waits_for_the_final_review` | pass | VERIFIED_RUNNING |
| GATE-02 | the next stage only after the policy result | `test_gate02_pass_moves_on_only_after_the_policy` | pass | VERIFIED_RUNNING |
| GATE-03 | advisory → Head accepts / sends back / overrides with a reason | `test_gate03_an_advisory_waits_for_the_head`; demo: Cedarline W01 G1, G2 accepted by the Head | pass | VERIFIED_RUNNING |
| GATE-04 | hard finance control fails, agent says pass → still blocked | `test_gate04_a_hallucinated_pass_does_not_beat_a_hard_control` | pass | VERIFIED_RUNNING |
| GATE-05 | Head overrides a business finding: decision + review + audit on the exact hash | `test_gate05_the_head_overrides_a_business_blocker_with_a_reason`, `test_an_override_clears_a_failing_business_control_but_never_a_hard_one`; demo: Cedarline W01 G3 | pass | VERIFIED_RUNNING |
| GATE-06 | Head tries a hard control / other tenant / SoD → refused with the reason | `test_gate06_segregation_of_duties_binds_the_head_too`, `test_sec04_…` (cross-tenant), override test above (hard) | pass | VERIFIED_RUNNING |
| GATE-07 | source/model changed after sign-off → stale, re-review | `test_gate07_a_version_change_before_the_review_makes_it_stale` | pass | VERIFIED_RUNNING |
| GATE-08 | agent timeout/crash → no fake pass, no double events | `test_gate08_an_outage_is_never_a_pass_and_retries_are_idempotent` | pass | VERIFIED_RUNNING |
| GATE-09 | published hash/totals equal the approved ones | `test_gate09_publish_verification_compares_hashes` | pass | VERIFIED_RUNNING |
| FIN-01 | a scenario never changes closed months | `test_fin01_fin02_downside_breaches_the_floor_and_never_touches_closed_months`; engine `test_scenario.py` | pass | VERIFIED_RUNNING |
| FIN-02 | DSO up → AR, collections, cash bridge, facility consistent | same platform test; engine `test_driver_bridges_recomputed_independently` | pass | VERIFIED_RUNNING |
| FIN-03 | P&L/BS/CF tie out, no hidden plug | `test_FIN03_three_statements_tie_out_every_period`, `test_FIN03_unfunded_shortfall_is_visible_never_plugged`, `test_fin03_fin05_the_working_forecast_ties_out` (real Cedarline data); in the app every run shows its checks (`bs balances PASS`, `cash ties PASS` …) | pass | VERIFIED_RUNNING |
| FIN-04 | PR → PO → GL partial match without double counting | `test_fin04_commitments_are_never_counted_twice`; engine `test_budget.py` | pass | VERIFIED_RUNNING |
| FIN-05 | FTE opening + movements = closing; cost/cash timing | `test_FIN05_fte_rollforward_and_bonus_accrual_vs_payment`, `MOD/engine/tests/test_workforce.py` | pass | VERIFIED_RUNNING |
| FIN-06 | stored 80/95 bands, sample/horizon in model details | existing Predictive Intelligence (`ForecastWidget`); no official run for the demo tenants | not demonstrable on the demo tenants | NOT_ASSESSED |
| FIN-07 | no SHAP what-if causal claim | existing `components/predict/DriversTab` wording reused; FP&A agents' prompts separate computed contributions from hypotheses | by construction | PARTIAL (no automated test) |
| FIN-08 | Monte Carlo: same seed and config → same numbers | `test_FIN08_same_seed_and_config_give_identical_results`, `test_FIN08_different_seeds_differ_but_agree_within_tolerance` | pass | VERIFIED_RUNNING |
| FIN-09 | infeasible optimisation is shown, never relaxed | `test_FIN09_infeasible_is_reported_never_relaxed`, `test_FIN09_feasible_solution_is_verified_by_an_engine_rerun` | pass | VERIFIED_RUNNING |
| PEER-01 | XBRL fact → tile with filing id, tag, context, reviewer | `test_peer01_every_real_kpi_carries_accn_tag_and_period`, `test_peer01_peer04_real_facts_carry_their_filing_and_small_samples_have_no_percentiles`; screen `peer-benchmarking.*` | pass | VERIFIED_RUNNING |
| PEER-02 | PDF-parsed fact with page source and human validation | not built (no PDF extraction) | — | PROPOSED |
| PEER-03 | mismatched EBITDA excluded or reviewed, never pooled silently | `test_peer03_mismatched_ebitda_is_excluded_with_its_reason`, `test_peer03_fiscal_year_end_more_than_three_months_apart_is_excluded`, `test_real_and_synthetic_rows_are_never_pooled` | pass | VERIFIED_RUNNING |
| PEER-04 | 2 valid peers with minimum 3 → no percentile | `test_peer04_two_valid_peers_with_minimum_three_gives_no_percentile` | pass | VERIFIED_RUNNING |
| PEER-05 | amended filing: old snapshot kept, new flagged | `test_peer05_amended_filing_is_a_new_vintage_and_the_old_one_is_kept`, `test_peer05_real_amendments_keep_the_prior_vintage`, `test_peer05_peer06_review_publish_and_a_changed_fact_makes_the_snapshot_stale` | pass | VERIFIED_RUNNING |
| PEER-06 | no redistribution of source documents | settings `allow_export_of_original_documents: Literal[False]`; fact evidence carries "link only" export policy (same test) | pass; no export of peer documents exists | VERIFIED_RUNNING |
| SEC-01 | unauthorised cost centre → denied in API, widget, agent | `test_sec01_an_owner_sees_and_edits_only_their_scope`; `FP/scope.py` (missing scope = deny) | pass for API and views; export and agent paths reuse the same scoped readers, not separately tested | PARTIAL |
| SEC-02 | module off for organisation A only | `test_sec02_module_off_for_one_organisation_only` | pass | VERIFIED_RUNNING |
| SEC-03 | Admin without the Head grant cannot sign off | `test_sec03_an_admin_without_the_head_grant_decides_nothing` | pass | VERIFIED_RUNNING |
| SEC-04 | Head decides every business gate of their own organisation only | `test_sec04_the_head_decides_any_business_gate_of_their_own_organisation` | pass | VERIFIED_RUNNING |
| REG-01 | existing executive / credit-risk views unaffected | whole backend suite (`.parity/runtests.sh`), see §4 | see §4 | VERIFIED_RUNNING (with the noted environment failures) |
| REG-02 | Predictive WidgetStudio keeps working with the new placements | `auto_ontology/server/predict/tests` + `packs/tests/test_library.py` (67 + 6 pass); placements added to `predict/insights.py` `WidgetIn` and `WidgetStudio.tsx` | pass | VERIFIED_RUNNING |

## 2. Features by spec section

| Spec | Feature | Where | Proof | Status |
|---|---|---|---|---|
| A1/B3/B4 | one module `budgeting_fpa`, tenant-configurable, on/off per organisation | `MOD/module.yaml` (`screens: stateful`), `FP/admin.py` (`set_enabled`, append-only `fpa_module_state`), `packs/admin.py` | `test_sec02_…`, `test_admin_checks_pass_on_the_demo_and_needs_setup_elsewhere` | VERIFIED_RUNNING |
| B1 | platform touched only where needed (typed config, routes, gate hook, widget placements, audit) | `_existing_to_new_contract_map.md` | review | VERIFIED_RUNNING |
| C2/C3 | Dashboard Overview, navigation, context | The platform dashboard page (ADR-FPA-014): `FP/tiles.py` provider dashboards, `PackDashboard` switcher, header line "Actuals to … · forecast … · currency"; `FP/overview.py` decides who sees which dashboard | UI-01..05 | VERIFIED_RUNNING (switcher wraps: see UI-03) |
| C3 | "Customize (if allowed)" on the Overview | — | — | PROPOSED (display order is set in Admin → FP&A settings `general.dashboard_order`) |
| C4 | Home / cockpit kept and enriched | `HomeCockpit.tsx` FP&A blocks, `FP/home.py` | screen `home.*` | VERIFIED_RUNNING |
| D2.1 | Budget: lines, owner submissions, gaps to target, reconciliation, spread, edit in scope | `FP/plans.py`, `FE/planning/BudgetTab.tsx` | `test_sec01_…`; screens `planning-budget.*`, `modal-reconciliation.*` | VERIFIED_RUNNING |
| D2.1 | "Challenge owner" action | — | — | PROPOSED (FP&A returns a submission with a note instead) |
| D2.1–D4 | "Link to <workflow>" actions | `FE/ui.tsx` `WorkspaceLink`: opens the newest workspace of that template, else starts the wizard | browser QA | VERIFIED_RUNNING |
| D2.2 | Forecast: 3-statement forecast per entity/group, mini-inspectors, forecast quality | `FP/model.py`, `FE/planning/ForecastTab.tsx` | `test_fin03_fin05_…`; screen `planning-forecast.*` | VERIFIED_RUNNING |
| D2.3 | Scenarios: presets, sliders, preview, save, sensitivity, two-way, Monte Carlo, optimiser, compare | `FP/scenarios.py`, `FE/planning/ScenariosTab.tsx` | engine tests; browser QA (−10 % volume → EBITDA −5,153k, all checks PASS); screens `planning-scenarios.*`, `modal-sensitivity.*`, `modal-monte-carlo.*` | VERIFIED_RUNNING |
| D2.4 | Workforce: FTE roll-forward, hires/exits, cost and cash timing, HR detail only for HR | `FP/workforce.py`, `MOD/engine/workforce.py`, `FE/planning/WorkforceTab.tsx` | FIN-05; `fpa_hr_privacy` control; screen `planning-workforce.*` | VERIFIED_RUNNING |
| D2.5 | Drivers: register + impact test + record change | `FP/scenarios.py` `drivers_view`, `driver_test`, `driver_record`; `FE/planning/DriversTab.tsx` | screen `planning-drivers.*`; drivers the engine does not read are marked and not testable | VERIFIED_RUNNING |
| D3 | Budget Control: available per code, PR→PO→GR→invoice, exceptions, transfer request into W03 | `FP/control.py`, `FE/BudgetControl.tsx` | FIN-04; screens `budget-control.*`, `modal-budget-transfer.*` | VERIFIED_RUNNING |
| D4 | Actuals & Variance: actual vs budget vs last year, EBITDA bridge, material variance cases, explanations | `FP/variance.py`, `FE/ActualsVariance.tsx` | `test_variances_are_cases_with_owners_and_the_bridge_adds_up`; screen `actuals-variance.*` | VERIFIED_RUNNING |
| D4 | forecast series in the variance view | — | — | PROPOSED |
| D5/K | Peer Benchmarking: SEC-real peers (not reviewed) vs synthetic set, review, snapshot | `FP/peers.py`, `MOD/peers/`, `FE/PeerBenchmarking.tsx` | PEER-01..06; screen `peer-benchmarking.*` | VERIFIED_RUNNING |
| E3 | the uniform analysis pop-up | `FE/ui.tsx` `Dialog` (focus trap, Escape, focus return), tile `onOpen` | screens `modal-*` | VERIFIED_RUNNING |
| E4 | forecast widget placements (planning.forecast, cockpit, workspace.forecast_cycle) | `predict/insights.py` `WidgetIn`, `WidgetStudio.tsx`, settings `forecasting.widget_placements` | REG-02 | PARTIAL (placements accepted; no official run for the demo tenants to show) |
| F1/F2 | Projects cards with stage line and gate marks; workspace detail with stages, versions, reviews | `frontend/components/work/Projects.tsx`, `Stages.tsx`, `FE/WorkspacePanel.tsx` | WS-01; screens `projects.*`, `workspace-w01.*` | VERIFIED_RUNNING |
| F3 | W01–W07 with 6/5/4/5/5/4/4 stages, gates and controls | `MOD/processes/W0*.yaml`, `FP/controls.py` (25 checks) | `test_module_contract_and_templates`; demo story ran every listed gate for real | VERIFIED_RUNNING |
| F4 | no forced gate per click | gates only at stage ends; edits are free inside a stage | review | VERIFIED_RUNNING |
| G1–G4 | mandatory post-gate final agent review, server policy decides, review drawer | `WR/gate_review.py`, `WR/prompts/gate_review.md`, `FE/WorkspacePanel.tsx` | GATE-01..09; demo reviews by the live model; screen `modal-gate-review.*` | VERIFIED_RUNNING |
| H1–H3 | FP&A Head super-approver with hard limits; resource authorisation | `WR/permissions.py`, `WR/decisions.py` `super_approver`, `WR/items.py` | SEC-03/04, GATE-06 | VERIFIED_RUNNING |
| I1–I4 | New Workspace Wizard, 5 steps, atomic create | `FE/Wizard.tsx`, `FP/workspaces.py` | WS-02..07; screen `wizard-step1.*` | VERIFIED_RUNNING |
| I3 | AI suggestion of extra tasks in the wizard | — | — | PROPOSED (owners are suggested by rules with evidence) |
| J1/J2 | Admin FP&A settings: typed, versioned, fixed policies not switchable; module checks; data scopes | `FP/settings.py`, `FP/admin.py`, `frontend/components/admin/AdminFpa.tsx` | `test_settings_are_typed_versioned_and_policy_fixed`; screen `admin-fpa-settings.*` | VERIFIED_RUNNING |
| K2 | SEC EDGAR XBRL ingestion of real filings | `MOD/peers/sec.py`, fixtures `MOD/peers/fixtures/sec_real/` (9 issuers) | `peers/tests/test_sec.py` | VERIFIED_RUNNING |
| K2 | ESEF / PDF / MENA filings | — | — | PROPOSED / BLOCKED_EXTERNAL (no licensed MENA source in the repository) |
| L2 C01 / M05-F01 | scenario branching on an immutable base, hashed | `scenarios.save` (`ScenarioBranch` hash, base hash, stale when the base changes) | `MOD/engine/tests/test_scenario.py` | VERIFIED_RUNNING |
| L2 C02 / M05-F02 | one-way / two-way sensitivity, deterministic | `MOD/engine/sensitivity.py` | `test_sensitivity.py` | VERIFIED_RUNNING |
| L2 C02 / M05-F03 | Monte Carlo with seed, distributions, correlation, convergence | `MOD/engine/montecarlo.py` | FIN-08, `test_correlation_*` | VERIFIED_RUNNING |
| L2 C03 | integrated P&L/BS/CF impact, working capital, cash pool, facility | `MOD/engine/statements.py` | `test_statements.py` (17) incl. cash pool | VERIFIED_RUNNING |
| L2 C04 / M05-F04 | constraints and optimisation (LP, HiGHS), infeasible shown | `MOD/engine/optimize.py` | FIN-09 | VERIFIED_RUNNING |
| M05-F05 | external driver binding with lag/transform | driver register has `exposure` and `source`; market series in the warehouse | — | PARTIAL (no lag/transform binding) |
| M05-F06 | news/global risk scenarios | — | — | PROPOSED |
| M05-F07 | deep investigation trees | — | — | PROPOSED |
| M05-F08 | scenario comparison and ranking | `scenarios.compare` | engine tests | VERIFIED_RUNNING |
| M05-F09 | trigger thresholds / hysteresis | variance materiality (Admin) opens one case per key | `test_variances_are_cases_…` | PARTIAL (no cooldown/hysteresis) |
| M05-F10 | decision and outcome learning | — | — | PROPOSED |
| L4 | Predictive Intelligence integration (official runs only) | `FP/forecast.py` | — | PARTIAL (no official run for the demo tenants) |
| L7 / O2 | agents read, verify, propose only; HR detail never in a prompt | `MOD/agents/*`, `packs/library.py` tools (`authority` read/propose), `fpa_hr_privacy` control | `test_library.py`; review | VERIFIED_RUNNING |
| M6 | demo companies Cedarline Group (EUR) and Qarnet Energy Group (AED), synthetic, labelled | `tenancy.py` SEED, `MOD/data/fixtures/generate.py`, `scripts/fpa_demo_setup.py` | `test_data_contract.py` (18); banner on every screen | VERIFIED_RUNNING |
| M6 | warehouses read through a read-only role, never the superuser | `scripts/fpa_readonly_roles.sh` (`ro_cedarline_group`, `ro_qarnet_energy_group`, not superuser) | role check in `SECURITY_AND_GOVERNANCE_TEST_REPORT.md` | VERIFIED_RUNNING |
| N | open-source and data licence register | `OPEN_SOURCE_LICENSE_REGISTER.md` | — | VERIFIED_RUNNING |
| N | SBOM export | — | — | PROPOSED |
| O4 | XLSX/PPTX management packs, Arabic pack | — | — | PROPOSED |
| — | holiday calendar for deadlines | deadlines use working days | — | PROPOSED |

## 3. Test totals (12 Nov 2026, Docker stack)

| Suite | Result |
|---|---|
| Engine (`MOD/engine/tests`) | 104 passed |
| Peers (`MOD/peers/tests`) | 53 passed |
| Data contract (`MOD/tests/test_data_contract.py`) | 18 passed |
| FP&A platform (`MOD/tests/test_fpa_platform.py`, real Cedarline warehouse) | 17 passed |
| Work incl. post-gate review (`WR/tests`) | 43 passed (14 gate-review tests) |
| Library + Predictive Intelligence | 67 passed (library 6 of them) |
| Web app | `tsc --noEmit` clean, `eslint` clean on the changed folders, production build passes |

## 4. Whole backend suite (regression)

Final run on the finished code, alone, with the stack running (`.parity/runtests.sh`): **3,680 passed, 1 failed, 141
skipped** (before this branch: 3,474 passed, 1 failed). The one failure,
`harness/tests/test_capabilities.py::test_smuggled_text_stays_a_string_in_postgres`, failed before this branch too.

An earlier run the same night had 4 more failures in `predict/tests/test_forecast_writer_role.py` with *"remaining
connection slots are reserved for roles with the SUPERUSER attribute"*: PostgreSQL (`max_connections` 100) was full
while the stack was restarting under memory pressure from a web build. They pass on their own and in the final run. The
two new warehouses do add connection pools, so a busy stack needs more headroom than before.
