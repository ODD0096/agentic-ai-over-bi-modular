# Variance Engine — code review & improvement backlog

| Field | Value |
| --- | --- |
| Reviewed at (UTC) | **2026-11-20 16:55:09 UTC** |
| Luxembourg time | **2026-11-20 17:55:09 CET (Europe/Luxembourg)** |
| Repository | [ayoubse/Agentic-AI-over-BI](https://github.com/ayoubse/Agentic-AI-over-BI) |
| Code baseline | [`fabda8f2e2db1b20f248f680ea7e24fdba37d10e`](https://github.com/ayoubse/Agentic-AI-over-BI/commit/fabda8f2e2db1b20f248f680ea7e24fdba37d10e) (`main` at review) |
| Status | **OPEN — static code review; fixes proposed, not implemented** |
| Validation | Source inspection and external documentation review; **no database, API, unit or E2E tests run in this review** |
| Scope | Budgeting & FP&A — Actuals & Variance; Performance & Variance; Upstream Variance Investigation; Variance & Commentary Agent; data contracts, demo generator and QA |

> **Scope of claims:** "Confirmed in code" means the cited source contains the behavior, **not** that a production dataset has demonstrated a particular wrong number. "Conditional" means the failure depends on filters, data, configuration or date. "Proposed" means no implementation is claimed. Earlier verification documents and E2E scripts are evidence of previous work, **not** tests executed for this review.

## Linked implementation / engine entry points

- [Classical variance engine — `auto_ontology/server/fpa/variance.py`](../../auto_ontology/server/fpa/variance.py): monthly BU × P&L variances, materiality and `fpa_variance_case`.
- [Deterministic budget engine — `modules/budgeting_fpa/engine/budget.py`](../../modules/budgeting_fpa/engine/budget.py): `materiality`, variance bridge and financial arithmetic.
- [SQL cockpit — `modules/budgeting_fpa/dashboards/fpa-performance.yaml`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml): KPI, variance tree, driver waterfalls, investigation, commentary.
- [Cockpit data binding](../../modules/budgeting_fpa/data/bindings/corvane_energy_group.yaml) and [module manifest](../../modules/budgeting_fpa/module.yaml): logical data contract, filters, periods, forecast selection.
- [Frontend investigation](../../frontend/components/packs/VarianceInvestigation.tsx) and [variance visualizations](../../frontend/components/packs/charts.tsx).
- [Dashboard pack loader](../../auto_ontology/server/packs/dashboards.py) and [AI Insights](../../auto_ontology/server/packs/insights.py).
- [Variance & Commentary Agent](../../auto_ontology/harness/sidekick/team.py), [Chief of Staff](../../auto_ontology/harness/sidekick/agent.py) and [demo dataset generator](../../dev_tools/gen_corvane_fpa.py).
- [Cockpit structural tests](../../modules/budgeting_fpa/tests/test_cockpit_dashboards.py) and [investigation E2E test](../../e2e/tests/variance-investigation.spec.ts).

## 1. Executive assessment

The repository contains **two complementary but not unified variance paths**:

1. **Ledger / Actuals & Variance:** `variance.py` aggregates closed P&L actuals and an approved budget, evaluates percentage **AND** absolute materiality (via `budget.materiality`), opens scoped variance cases and records human explanations with version checking and an audit event.
2. **Corvane cockpit / Performance & Variance:** per-tile SQL calculates GL/budget/forecast comparisons, financial hierarchy, price-volume-cost residual bridges, Upstream field investigation, exceptions and existing commentary. The frontend renders trees and waterfalls. AI Insights drafts tile narrative; Chief of Staff can delegate method-specific variance questions to `variance_commentary`.

**Assessment:** the UI and two calculation foundations exist, but **do not yet constitute one reconciled, version-governed, evidence-backed variance engine**. Correctness / scope / missing-data issues take precedence over richer AI features.

## 2. Current calculation and workflow, step by step

1. **Data scope:** the cockpit binds `erp_fin.gl_line`, `erp_fin.plan_line`, `erp_fin.plan_version`, `ops.production_monthly`, `mkt.cost_index_monthly`, `fpa_store.variance_commentary` and `flagged_posting` through the tenant binding. Shared `cc`, `gl`, `pl`, `ver` CTEs select entity/region and version; `asof` follows latest GL period.
2. **Baseline:** EBITDA and P&L contribution amounts are profit-signed. For matching scope and period, `variance = actual - comparison`. The cockpit supports latest-month and period KPIs.
3. **Hierarchy:** `fpa-performance.yaml:tree` groups by legal entity, cost centre and GL account; the UI can switch metric and baseline (Budget / Prior year / Forecast). Operational asset volumes and EBITDA margin are additional metrics.
4. **Bridges:** `decomp` explains the last month by P&L line. `drivers` uses a segment-level volume ratio, residual revenue price/margin, cost-index inflation, other Opex and cost of sales. The **named price/margin and other Opex portions are residual attributions**, not independently established causes.
5. **Field investigation:** the KPI for last-month budget variance opens `investigation` (Upstream field price, volume, lifting cost and residual, plus trend and metric comparisons).
6. **Materiality & commentary:** the Corvane KPI counts existing `variance_commentary` drivers with `abs(amount_usd_m) > 5` and non-accepted material entries; this is *not* a scan of every GL variance. The ledger engine uses its separate configurable, two-threshold materiality rule.
7. **AI & decisions:** `packs/insights.py` drafts evidence-linked tile narrative and flags unsupported numbers; Chief of Staff can call the `variance_commentary` agent. The agent proposes, but does not approve or post. The ledger `explain` API records a human explanation; the cockpit commentary store is a separate path.

**Known fixture snapshot:** the 20 Nov demo verification documents 13 October commentary drivers, 12 above USD 5m and 4 without accepted commentary; the Upstream investigation verification shows October budget 1,252.5, price +90.6, volume -16.0, lifting -54.5, other -0.7, actual 1,271.9 USD m. These are historical **fixture/verification claims** and are not runtime revalidated in this review.

## 3. P0 — correctness and architecture defects

| ID | Finding / code evidence | Why it matters | Required fix & acceptance |
| --- | --- | --- | --- |
| **VE-P0-01** | [`fpa-performance.yaml`, `investigation` → `km`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml): `(SELECT sum(va) FROM vol)` and `sum(vp)` aggregate **all** `production_monthly` assets, not Upstream `f` fields, while the result is labelled `Production · kboe` and divides Upstream Opex to compute lifting cost. [`ASSETS` fixture](../../dev_tools/gen_corvane_fpa.py) has kboe/d, kbbl/d, ML and MMscfd. **Confirmed code / wrong metric when mixed assets present.** | Different units are added and lifting cost/boe may be materially distorted. | Filter volume to the same Upstream fields and scope as EBITDA; normalize rates to monthly physical quantities before summing; assert units and reconcile each asset. |
| **VE-P0-02** | [`_folder_pack`](../../auto_ontology/server/packs/dashboards.py) stores a single `part` from `dashes[0]` for the entire module and builds shared CTEs/periods once per module, although [`budgeting_fpa/module.yaml`](../../modules/budgeting_fpa/module.yaml) exposes both `ledger` and `cockpit`. **Confirmed design hazard; conditional on binding both parts.** | SQL cockpit dashboards may inherit ledger configuration or vice versa. | Build one compiled pack context **per module part** (binding, CTEs, periods, filters, dashboard), then compose safely; add a tenant with both parts to integration tests. |
| **VE-P0-03** | [`charts.tsx` `VarianceTree`](../../frontend/components/packs/charts.tsx) maps `value: r[cmp] ?? r.value`. The SQL intentionally has `vs_forecast = NULL` for asset volumes. **Confirmed.** | Selecting `vs Forecast` can silently show the `vs Budget` value. | Render `Not available` for missing comparison; disable unsupported metric/baseline pairs, never silently substitute. |
| **VE-P0-04** | [`fpa-performance.yaml` `rk`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) ranks GL accounts using `abs(act - bud)` even after the user selects `vs Forecast` or `vs Prior year`. **Confirmed.** | The four shown GL accounts need not be the material ones for the selected baseline. | Rank by chosen baseline, or send all eligible rows to a client-side selector; show `Other accounts` so the tree ties out. |
| **VE-P0-05** | [`fpa-performance.yaml` shared `gl/pl` vs `drivers.v`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml): GL is filtered through `cc`, but production volume ratios are not consistently filtered by `:region`. Commentary, anomaly counts and AI acceptance are filtered by entity but not region. **Confirmed inconsistent scopes.** | A selected region may show another region's volume cause or unscoped exception totals. | Define one canonical scope (tenant/entity/region/period/version) and apply it to each input or mark an input explicitly `group-wide only`; E2E cross-filter tie-out. |
| **VE-P0-06** | The [group KPI](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) `Actual vs budget, last month` opens an [Upstream-only investigation](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml). **Confirmed semantic mismatch in group/default scope.** | The opened analysis can explain only a subset of the KPI variance. | Make the popup title/scope explicit and provide a group→segment→field drilldown, or open an investigation that matches the KPI scope. |
| **VE-P0-07** | [`fpa-performance.yaml` `x0`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) uses `coalesce(py.py,0)`, `coalesce(pv.fc,0)` for comparisons, masking missing rows as zero. **Confirmed.** | Newly added entities or missing plan values can generate spurious variances. | Track comparison coverage separately; represent missing baseline as NULL / unavailable, permit real zero only with a valid row. |
| **VE-P0-08** | [`investigation.y`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) defines `other = (e_a-e_b)-price-volume-lifting`, then [`VarianceInvestigation.tsx`](../../frontend/components/packs/VarianceInvestigation.tsx) checks that those terms equal actual, treating missing bridge values as zero. **Confirmed.** | `Calculation reconciled` is partly guaranteed by the residual formula, not proof of completeness or causality. | Split independent GL reconciliation, source completeness, driver arithmetic and evidence validation into four separate statuses; fail closed on unknown inputs. |

## 4. P1 — controls, methodology and maintainability

| ID | Finding / evidence | Improvement / definition of done |
| --- | --- | --- |
| **VE-P1-01** | [`module.yaml`](../../modules/budgeting_fpa/module.yaml) chooses `ver.le` by latest `status_date`, without requiring `published`; the [Investigation](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) uses `le_prev` for `vs Forecast`. | Explicit `comparison_version_id`, status, effective time and approved/published policy; the same comparison in every tile and narrative. |
| **VE-P1-02** | [`fpa-performance.yaml` `drivers.ci`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) can produce a NULL inflation contribution with no index data; [`WaterfallColumns`](../../frontend/components/packs/charts.tsx) renders missing values as 0. | Reject incomplete bridges or show `Unavailable`; never turn unknown into zero. |
| **VE-P1-03** | Cockpit materiality is a static `abs(amount_usd_m) > 5` check on *existing commentary*; [`variance.py`](../../auto_ontology/server/fpa/variance.py) applies configurable percentage **AND** absolute thresholds per BU/P&L. | One versioned materiality policy and independent detection of all eligible variances; commentary coverage reported separately. |
| **VE-P1-04** | [`dev_tools/gen_corvane_fpa.py`](../../dev_tools/gen_corvane_fpa.py) generates the October commentary records and pre-seeded `flagged_posting` anomalies with risks. [Dashboard labels](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) attribute anomalies to an agent. | Do not imply demo-seeded flags were detected live by AI. Add provenance: `seeded / rule / model / human`, run-ID, evidence and model version. Generate cases for new periods from actual source records. |
| **VE-P1-05** | [`variance.refresh_cases`](../../auto_ontology/server/fpa/variance.py) inserts `fpa_variance_case` using `ON CONFLICT ... DO NOTHING`, without updating stored figures when a new source vintage changes the same key. | Keep immutable historical case versions with source snapshot hash; create a revision or mark the prior case stale. Preserve human explanations as history. |
| **VE-P1-06** | [`packs/insights.py`](../../auto_ontology/server/packs/insights.py) can return stored text when the tile shape matches, even if the row hash has changed. The UI warns `data_changed` but displays the old analysis until refresh. | For a material finance narrative, invalidate or mark visibly `STALE — not for sign-off`; regeneration / reapproval bound to data snapshot. |
| **VE-P1-07** | [`fpa-performance.yaml` `va`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) averages rate-based monthly volumes by period count, not production days; not all metric names specify whether they are monthly averages, physical quantities or ownership-adjusted production. | Metric definitions with units, rate-vs-quantity, ownership/JV basis and day weighting; test February/partial periods. |
| **VE-P1-08** | [`fpa-performance.yaml` `drivers`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) calls the residual revenue variance `Price and margin`, and operational cost residual `Other Opex`. | Distinguish actual measured price/rate/mix/efficiency/timing drivers from *unattributed residual*; show methods and coverage. |
| **VE-P1-09** | [`test_cockpit_dashboards.py`](../../modules/budgeting_fpa/tests/test_cockpit_dashboards.py) checks existence of SQL tokens rather than numerical truth; its `test_financial_statements_compare_and_carry_cash_flow_after_tax` still expects `cashflow` and `funding` after they were removed from [`fpa-statements.yaml`](../../modules/budgeting_fpa/dashboards/fpa-statements.yaml). | Fix the stale test and add executable SQL golden cases, contract tests, no-data tests, per-dimension tie-outs and E2E comparisons. No claim of passing in this review. |
| **VE-P1-10** | [`fpa-performance.yaml` `drivers_ai`](../../modules/budgeting_fpa/dashboards/fpa-performance.yaml) queries `mkt`, `daily_feed` and `fpa_series` source tables directly instead of exclusively through the portable binding entities. | Declare optional source contracts and compile references per tenant; mark unsupported analyses as unavailable, not empty or invented. |
| **VE-P1-11** | The variance tree shows only four GL accounts/cost centre; the [waterfall component](../../frontend/components/packs/charts.tsx) allocates display rounding remainder to the largest driver. | Expose `Other GL accounts` with tie-out; display exact values in drilldown and handle rounding as a disclosed, separate display-only adjustment. |

## 5. Target state (proposal, not implemented)

Use a **single deterministic variance calculation contract** shared by ledger dashboards, Corvane cockpit, agents and approval flows. Preserve the existing Python arithmetic and the SQL operational depth; do **not** duplicate the engine into the LLM or browser.

Suggested minimum result fields:

```text
VarianceResult(
  tenant_id, metric_id, entity_id, region_id, asset_id?,
  period_start, period_end, period_status,
  actual_snapshot_id, comparison_type, comparison_version_id, comparison_status,
  actual, comparison, variance, variance_pct?, currency, unit, sign_convention,
  materiality_policy_version, materiality_status,
  source_coverage, gl_reconciliation, driver_reconciliation,
  drivers[{name, method, value, unit, evidence_refs, is_residual}],
  unexplained_residual, evidence_refs,
  commentary_case_id?, commentary_status?, owner?, approval_version?
)
```

Required processing stages:

1. **Trusted baseline:** source version / data snapshot, approved budget, period close, scoped entity/region/asset and semantic measure definitions.
2. **Variance detection:** deterministic absolute and relative materiality, with threshold version and all eligible GL/operational variances.
3. **Driver decomposition:** signed, unit-consistent contributions; time/rate normalization; price, volume, mix, inflation, efficiency, timing and FX only **where source data permits**; explicit residual.
4. **Independent validation:** (a) data completeness, (b) GL/financial reconciliation, (c) driver arithmetic, (d) documented causal/evidence support. These are distinct statuses.
5. **AI-supported diagnostics:** model receives `VarianceResult` and source facts; distinguishes `calculated fact`, `supported explanation`, `hypothesis`, quotes evidence; cannot silently author financial formulas.
6. **Human commentary and decision:** workflow links the result to owner, snapshots, reviews, timestamps, approver, reason, trace; no autonomous posting or approval.
7. **Variance → forecast / action:** governed proposal to latest estimate/scenario and follow-up task (no change to official numbers without approval).

## 6. Priority implementation plan and exit checks

| Phase | IDs | Exit gate |
| --- | --- | --- |
| **P0 correctness** | VE-P0-01 … VE-P0-08 | All scalar calculations match independent reference queries; group/entity/region invariants; no mixed units, NULL→0 comparisons or mismatch in drilldown scope. |
| **P1 governance + data** | VE-P1-01 … VE-P1-11 | One consistent policy, explicit version/provenance, immutable cases with revisions, stale narrative blocked from sign-off and robust numerical regression tests. |
| **P2 product capabilities** | Unified result, diagnostic engine, evidence workflow, variance-to-forecast, action tracking | End-to-end scenario: source change → detected variance → explained drivers → reviewed commentary → forecast proposal and audit trail. |

Suggested regression tests (to implement and run):

- `test_variance_tree_comparison_missing_forecast_is_unavailable`
- `test_variance_tree_top_accounts_re_rank_by_selected_baseline`
- `test_upstream_investigation_excludes_refinery_retail_gas_units`
- `test_region_filter_applies_to_gl_operational_driver_and_commentary`
- `test_kpi_to_investigation_matches_metric_period_and_scope`
- `test_multi_part_ledger_and_cockpit_bindings`
- `test_no_source_row_is_not_a_true_zero`
- `test_driver_bridge_ties_out_to_independent_gl_without_fake_success`
- `test_materiality_policy_consistent_across_engines`
- `test_variance_case_revised_source_vintage_preserves_history`
- `test_ai_commentary_stale_after_data_version_change`
- `test_cockpit_sql_executes_on_actual_corvane_fixture`

**Verification protocol:** run targeted Python and Playwright tests against a disposable database; test fixture values and edge cases; inspect the rendered UI at group, region, entity and field granularity; store command, commit SHA, output, dataset snapshot ID and screenshots under `docs/verification/`. Update this review only with actually executed evidence.

## 7. External best-practice references (consulted 20 Nov 2026)

These are **design references, not validation of this repository**:

- [SAP Help — Production Variance Analysis](https://help.sap.com/docs/r/2754875d2d2a403f95e58a41a9c7d6de/2202/en-US/2bd0078d722d10148699b0ace2794ae5.html): separate price/consumption/efficiency-like sources of variance and avoid relying on offsetting totals.
- [Anaplan — Variance reports with versions](https://help.anaplan.com/variance-reports-with-versions-bd3ad610-2ea4-4bb2-aa87-d0fb0b73a475): explicit Actual/Budget/Variance/Variance % versions and comparisons.
- [Oracle Narrative Reporting — AI Features](https://docs.oracle.com/en/cloud/saas/enterprise-performance-management-common/epmai/ai_features_for_narrative_reporting.html): grounded report and point-of-view questions, management narrative capabilities.
- [Oracle Reporting — POV-based Notes](https://docs.oracle.com/en/cloud/saas/planning-budgeting-cloud/rep-tutorial-overview/index.html): commentary connected to report dimensions / point of view.
- [dbt — Data tests](https://docs.getdbt.com/docs/build/data-tests): `unique`, `not_null`, `accepted_values`, `relationships` plus custom financial tie-out assertions.
- [Great Expectations — GX overview](https://docs.greatexpectations.io/docs/core/introduction/gx_overview/): repeatable validation, checkpoints, results and pipeline actions.

## 8. Review control

- **Owner:** Frontier Finance — FP&A / Variance Engine.
- **Finding status:** open for triage, not automatically confirmed fixed.
- **Review baseline:** `fabda8f`; changes after this commit require a new verification run / follow-up review.
- **Not performed:** code changes to calculation behavior; database execution; CI run; acceptance of AI output; approval of any forecast or financial record.
- **Links:** [FP&A technical design](../fpa/DESIGN.md) · [FP&A feature matrix](../fpa/FEATURE_IMPLEMENTATION_MATRIX.md) · [Implementation ledger](../architecture/IMPLEMENTATION_LEDGER.md).

## 9. FF-V-00 reproduction evidence (22 Nov 2026, base `3e7f3038`, fixture 1.5.0) — findings stay OPEN

Executed on PostgreSQL 17 in a throw-away database seeded from the Halvard fixture (`dev_tools/fixtures/ff_v00/`), the
cockpit SQL composed exactly as the app composes it; each case is an `xfail(strict=True)` in
`modules/budgeting_fpa/tests/test_ff_v00_cockpit_sql.py`. Evidence: [FF-V-00 verification](../verification/2026-11-22-ff-v00-baseline/README.md).

| ID | FF-V-00 result | Observed vs independent golden |
|---|---|---|
| VE-P0-01 | **REPRODUCED** | November Upstream production 4,950 / 4,890 kboe (every asset added) vs 450 / 450; lifting cost 10.10 / 9.41 vs 111.11 / 102.22 USD/boe |
| VE-P0-04 | **REPRODUCED** | CC-RF1 account 5400 (largest vs-forecast variance, +10) absent from the tree; only accounts ranked by actual−budget shown |
| VE-P0-05 | **REPRODUCED** | Region South: investigation production 4,950 kboe vs 150 (F2 only) |
| VE-P0-07 | **REPRODUCED** | CC-RT1 vs forecast 10.0 and HDN 8.0 from a missing forecast row read as 0 (neither forecast has retail rows); golden: unavailable |
| VE-P0-02 | **REPRODUCED, latent in configuration** | `_folder_pack` takes one part from the first dashboard: with a ledger-part SQL dashboard listed first, the cockpit tiles lose the cockpit CTEs (`test_ff_v00_goldens.py`); today every SQL dashboard is a cockpit one, so no screen shows it yet |
| VE-P0-03, -06, -08 | NOT RUN in FF-V-00 | frontend / scope semantics (M1 E2E with Halvard data in the app) |
| VE-P1-01 | **OWNER DECISION 22 Nov 2026, REPRODUCED** | compare with the last approved forecast, shown as 'Last Approved Forecast (Sept)': the tree reads the October working draft (HUP −1 instead of −4, CC-HQ 0 instead of −5), the investigation the approved one (102 vs the tree's 104), and the version is shown as 'Forecast LE-10 (working) · last published LE-09' |
| VE-P1-09 | REPRODUCED (baseline) | `test_financial_statements_compare_and_carry_cash_flow_after_tax` fails on the untouched base (StopIteration) |

## 10. M1 FF-V-01 — scope and units (22 Nov 2026, branch `feat/ff-v-01-scope-units`) — CODE_COMPLETE, in review

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P0-01 | **FIXED (in review)** | `investigation.vol` reads only the Upstream fields in scope (`asset_id IN f`); the M0 strict xfails now pass on PostgreSQL: Halvard November 450 / 450 kboe, 111.11 / 102.22 USD/boe; Corvane 47,841 → 13,341 kboe, 10.42 → 37.36 USD/boe |
| VE-P0-05 | **FIXED (in review)** | production follows entity and region through the scoped fields (Halvard South 150 / 180 kboe); the volume driver filters its assets by entity and region and maps segments by `legal_entity.segment` (was Corvane entity codes): Halvard South volume −10 (G11); sources without a region (commentary, flagged postings, AI acceptance) stay group-wide and every KPI and card item says "· all regions" |
| VE-P0-06 | **FIXED (in review)** — option "make the popup scope explicit" | the investigation returns the KPI's scope (`part='scope'`: all segments in the filter, Upstream fields) and the side panel opens with "Group EBITDA … vs budget = Upstream fields …, other segments …"; test: the 'all segments' gap equals the KPI that opens the pop-up (Halvard −3 = −1 + −2; South −12 = −12 + 0). A group → segment → field drilldown remains a possible later enhancement |

Evidence: [verification](../verification/2026-11-22-ff-v01-scope-units/README.md) (before/after, business review) and the
Implementation Ledger. VE-P0-02 (latent), -03, -04, -07, -08 remain OPEN for FF-V-02 / FF-V-03.

## 11. M1 FF-V-02 — comparisons and missing figures (22 Nov 2026, branch `feat/ff-v-02-comparators`) — CODE_COMPLETE, in review

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P0-03 | **FIXED (in review)** | `VarianceTree` takes the chosen comparison only (`varianceTree.ts` `rowsForComparison`, vitest); a missing value shows "No forecast" / "Partial · x of y lines", never another comparison (Corvane production vs Forecast: −11.7 kboe/d → "No forecast") |
| VE-P0-04 | **FIXED (in review)** | per comparison the four largest accounts per cost centre (`rb`/`rp`/`rf`, `show_vs_*`) and one "Other accounts (n)" row per comparison; tests: G12 ranking, tie-out cost centre = shown accounts + Other for budget, prior year and forecast |
| VE-P0-07 | **FIXED (in review)** | no `coalesce(…, 0)` on comparisons; null-propagating sums; `miss_vs_*` and `n_lines` per node; M0 strict xfail now passes (Halvard CC-RT1 and HDN vs forecast unavailable, 2 of 8 lines missing) |

Evidence: [verification](../verification/2026-11-22-ff-v02-comparators/README.md) and the Implementation Ledger. Open:
VE-P0-02 (latent), -06 drilldown option, -08 → FF-V-03; VE-P1-01 (one published forecast) → M2.

## 12. M1 FF-V-03 — honest checks (22 Nov 2026, branch `feat/ff-v-03-checks`) — RELEASED (PR #24)

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P0-08 | **FIXED (released)** | "Calculation reconciled" replaced by four separately graded checks that fail closed (`varianceChecks.ts`, vitest): field coverage (`check` row: fields in scope vs fields with actual, budget and volume, the left-out fields named), an independent ledger tie (GL and budget of the same fields summed apart from the bridge), the bridge arithmetic (shown only when it fails, since it holds by construction) and the explanation (Other against the organisation's `materiality_pct` of the budget). DB test: with Brask's production removed the checks show 1 of 2 fields and an off-GL difference while the old arithmetic still balances |
| VE-P0-02 | **FIXED (released)** | `_folder_pack` builds one context per (module, contract part): each dashboard gets its own part's settings and shared CTEs; the as-of date comes from the first part that states one. The M0 strict xfail passes and now also asserts the ledger tile gets no cockpit CTEs |

Evidence: [verification](../verification/2026-11-22-ff-v03-checks/README.md) and the Implementation Ledger. Open: VE-P0-06
drilldown option and the AI headline's own figures → FF-V-04; VE-P1-01 → M2.

## 13. M1 FF-V-04 — one variance contract (22 Nov 2026, branch `feat/ff-v-04-contract`) — RELEASED (PR #25)

| Item | Status | Fix and evidence |
|---|---|---|
| Single variance contract (§"single deterministic variance calculation contract") | **BUILT (in review)** | `fpa/variance_contract.py` `VarianceResult` (`fpa.variance/1`): metric, unit, favourable direction, scope, period, comparison + plan version and status, coverage, residual, checks, evidence (row refs, data version, calculation hash); read only from the dashboard's tiles through the pack engine, no arithmetic of its own; `GET /api/fpa/variance/result`. DB tests: every contract variance equals its tree row, KPI and investigation row (Halvard fixture); region filter; HDN "Partial · 6 of 8 lines" |
| Agents compute their own variances | **FIXED (in review)** | `variance.read` capability (read, cockpit organisations only) and tool `read_variance`; the Variance & Commentary agent reads it first and is told never to compute a variance and to name the version; workspace evidence (`work/evidence.py`) cites the contract's statements, re-checked as dashboard figures |
| Screen and contract grade the checks alike | **TESTED** | one case file (`varianceChecks.cases.json`) run by vitest and pytest |
| VE-P1-11 waterfall rounding plug | **FIXED (in review)** | `waterfall.ts`: no rounding rest moved into a step; one decimal when whole numbers do not foot (Price +92 → +90.6) |
| VE-P1-02 missing waterfall step drawn as 0 | **FIXED (in review)** | "n/a", no bar, "Incomplete bridge" note |
| Work widget budget = actual on a missing variance | **FIXED (in review)** | `fpa_cockpit.run_contribution` fails closed with a `NO_BUDGET` finding |

Correction of §12's business note: the AI headline's "price gains of 90.65" was the bridge's figure (90.647); the bar's
"+92" was the rounding plug (VE-P1-11). Open → M2: VE-P1-01 (Last Approved Forecast; the contract states LE-10
*working*), VE-P1-08 ("Other" → "Unexplained"), one precision for AI text and KPIs, an Upstream entity ↔ fields line.

## 14. M2 FF-V-05 — comparison governance (22 Nov 2026, branch `feat/ff-v-05-comparison`) — RELEASED (PR #26)

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P1-01 | **FIXED (in review)** | `ver.laf` (newest published/approved/locked latest estimate) and `vname.laf` ("Last Approved Forecast (<month approved>)") in the module's shared CTEs; tree and investigation compare with it; Forecast badge and variance contract name it. The four M0 strict xfails pass (HUP −4, CC-HQ genuine 0.0 → −5, one forecast per screen 102, the user-facing name) |
| VE-P1-03 | **PARTLY FIXED (in review)** | absolute materiality is the Admin setting `materiality_abs_usd_m` (unit amount) in every cockpit count and label; DB test with 8/3/1.5 m rows at thresholds 5 and 2. Open → FF-V-08: % AND absolute against independently detected variances |
| VE-P1-05 | → FF-V-08 | case revisions belong to the WS4 case workflow |

Risk recorded: the shared CTE block is composed into every tile; three tiles are ~220 characters under the 20,000
read-only guard (guarded by `test_every_tile_fits_the_read_only_guard_once_composed`).

## 15. M2 FF-V-06 — measured drivers and rests (22 Nov 2026, branch `feat/ff-v-06-drivers`) — RELEASED (PR #27)

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P1-08 | **FIXED (in review)** | driver bridge: "Other Opex (unexplained)" with `kind = residual` (price and margin stays a driver: the price/volume split, as in the investigation); investigation "Other" → "Unexplained" (`residual`); `waterfall.ts` `isStep`, grey rest bars and note; contract `Step.kind` adds `residual`, `Bridge.residual` from it. Tests: `test_ve_p1_08_the_driver_bridge_marks_its_rests`, vitest residual |
| VE-P1-02 | **FIXED (in review)** | no cost index → cost inflation NULL ("n/a"), the Opex rest takes the whole Opex gap; `test_ve_p1_02_an_unavailable_cost_index_is_not_a_zero_driver` (with FF-V-04's "n/a" in the chart) |
| VE-P1-07 | **FIXED (in review)** for the tree | tree volumes weigh months by days (`sum(volume × days) / sum(days)`; ML stays a monthly quantity); `test_ve_p1_07_tree_volumes_weigh_each_month_by_its_days` (6.082 vs 6.0). The driver bridge and the investigation already used days. Not done: JV basis and production-day (uptime) weighting — data contract |
| VE-P1-10 | → later | portable source bindings for `drivers_ai`; not needed for the M2 exit |

## 16. M2 FF-V-07 — AI integrity (22 Nov 2026, branch `feat/ff-v-07-ai-integrity`) — RELEASED (PR #28)

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P1-06 | **FIXED (in review)** | `packs/insights._stored`: an analysis whose tile version changed is regraded against the tile's current evidence and returned `stale: true, for_signoff: false`; fresh analyses `for_signoff` = grounded; `PackAnalysis.tsx` shows "Out of date … Not for sign-off" under the headline. Tests: `test_a_stored_analysis_of_changed_figures_is_stale_and_checked_against_the_tile_now`, `…unchanged_figures_can_be_signed_off` |
| VE-P1-04 | **FIXED (in review)** for the screens | anomaly tile and KPI no longer attribute flagged postings to an agent or AI ("Suggested fixes accepted"; "not recorded"); `test_ve_p1_04_flagged_postings_are_not_presented_as_found_by_ai`. Open: a detection-provenance column (seeded / rule / model / human) in the data contract |

## 17. M2 FF-V-08a — versioned variance cases (22 Nov 2026, branch `feat/ff-v-08a-variance-cases`) — RELEASED (PR #29)

| ID | Status | Fix and evidence |
|---|---|---|
| VE-P1-05 | **FIXED (in review)** for the cockpit | `fpa/variance_cases.py`: a case per entity × P&L line (last closed month vs the budget version, the dashboard's shared CTEs); `source_hash` per revision; `fpa_variance_case_rev` append-only; a changed source writes the next revision and keeps an earlier explanation as stale. Tests: `test_fpa_variance_cases.py` (rules, store on a throw-away DB, append-only), `test_ff_v08_case_lines_add_up_to_the_trees_entities` |
| VE-P1-03 | **FIXED (in review)** for the cases | material = amount **and** share of budget, from the organisation's policy (never a person's); the reason states both tests |

## 18. M2 FF-V-08b — the WS4 case review (22 Nov 2026, branch `feat/ff-v-08b-case-review`) — RELEASED (PR #30)

`fpa/variance_cases.py` `detail` / `act`: drivers from the variance tree (cost centres of the entity × line), review
steps `reasons` (supported / unexplained, note required for unexplained to accept), `commentary` (text + sources, for
the current revision), `ask_owner` / `owner_answer` (only the asked budget owner), `accept` (G1, `head_fpa`, never the
commentary's author, refused on stale / missing note / unanswered owner) and `return` (reason); `expected_version`
optimistic lock; one audit event per step; `allowed` per person. `POST /api/fpa/variance/cases/{id}/review`.
Tests: `test_the_ws4_review_runs_from_reasons_to_acceptance_with_each_person_in_their_place`,
`test_the_head_never_accepts_their_own_commentary_nor_one_of_earlier_figures`. M2 exit: KPI → scoped drivers → mark
supported/unexplained → request human input → reviewed commentary → accepted, versioned case — done in the cockpit;
retrieval from Company Brain / Chief of Staff is FF-V-09.

## 19. M2 FF-V-09 — certified variance facts (22 Nov 2026, branch `feat/ff-v-09-brain-case`) — CODE_COMPLETE, in review

`auto_ontology/server/brain/facts.py` (new): `brain_fact` (tenant-keyed, one row per approved source version),
`project_variance_case` (only a case accepted on its current revision; idempotent; audit event), `variance_facts`
(CERTIFIED / STALE / PROJECTION_PENDING read against the source case; a pending projection is written on the next
read; empty for a person without the module), `fact` (404 without access). `brain/router.py`: `GET /api/brain/facts`,
`/facts/{id}`. G1 projects after the approval commits (the approval stands if projection fails). `variance.read`
returns certified cases and labels open ones as drafts; the Variance & Commentary agent may draft, never accept.
Tests: `test_an_accepted_case_is_a_certified_brain_fact_for_those_with_the_module`,
`test_a_failed_projection_reads_as_pending_and_is_written_on_the_next_read`. **M2 exit:** KPI → scoped drivers →
supported/unexplained → human input → reviewed commentary → accepted versioned case retrievable from Company Brain and
the Chief of Staff, no agent approval — met in the cockpit.
